"""Schemas for requests and reports, plus a projection using the same keys as Core."""

from __future__ import annotations

import json
from collections.abc import Iterator
from copy import deepcopy
from functools import lru_cache
from importlib.util import find_spec
from pathlib import Path
from typing import Any, Literal

from .views import CORE, Document, QueryError, Selection, System, field_hint, system_of

SchemaKind = Literal["input", "core", "report"]
_DESCRIPTIONS = {
    "birth": "出生时间、性别及时间依据",
    "lunar_date": "指定时区时按东八区历法时间显示。出生时柱见 natal.pillars.hour.ganzhi，流时柱见 flow.pillars.hour.ganzhi。",
    "start_age": "起运表龄，按年份编号计算。实际交运时刻见 start_at。",
    "start_offset": "出生到起运的折算间隔，与表龄 start_age 分开读取。",
    "rules": "本盘实际计算规则",
    "natal": "原局四柱、月令、五行、通根与干支关系",
    "flow": "指定时刻的岁运及动态关系",
    "period": "立春流年、交运分段和十二节月",
    "periods": "按立春年排序的年度摘要，保留交运分段和逐段关系。流月详情用单年查询。",
    "replay": "可直接重放的精简请求。只在新排盘时返回，时间和卦象已固定。",
    "luck": "起运与大运表",
    "heuristic_analysis": "显式请求的启发式分析，仅供参考",
    "casting": "卦象输入来源与取数依据",
    "line_values": "六个标准爻值，从初到上",
    "origin": "本卦或本爻",
    "variant": "之卦或其同位爻，只有明动时为化爻",
    "lines": "从初爻到上爻的六个位置",
    "changes": "仅明动，按 position 对应 lines",
    "calendar": "起卦时间、干支、月建、日辰和旬空",
    "shensha": "神煞依据及命中",
    "relations": "关系和参与位置",
    "yongshen": "显式指定的用神和衍生关系",
    "position": "传统爻位，初爻为 1",
    "is_changed": "是否明动",
    "fushen": "伏神，无则为 null",
    "flying_to_hidden": "飞神对同位伏神的作用",
    "liushen": "六神",
    "line_type": "老少阴阳",
    "value": "标准爻值或关系参与值",
    "meta": "视图版本、数据来源与可查询章节",
    "additional_details": "完整报告的部分详情入口。嵌套字段请查 report 结构。",
    "subject_position": "世爻",
    "object_position": "应爻",
    "moving_positions": "明动爻位",
    "major_cycle": "目标时刻生效的大运",
    "query": "要计算的附加章节",
    "time": "指定时刻或仅提供月支和日柱",
    "pillars": "按年、月、日、时排列的四柱",
}


def _resolve(node: Document, defs: Document) -> Document:
    if "$ref" in node:
        target = defs[node["$ref"].rsplit("/", 1)[-1]]
        return (
            target
            | {k: v for k, v in node.items() if k not in ("$ref", "properties")}
            | (
                {"allOf": [*target.get("allOf", []), {"properties": node["properties"]}]}
                if "properties" in node
                else {}
            )
        )
    return node


def _project_schema(node: Document, mask: Selection | None, defs: Document, name: str = "") -> Document:
    if mask is None:
        return node
    spec = _resolve(node, defs)
    if "anyOf" in spec:
        return spec | {"anyOf": [_project_schema(part, mask, defs, name) for part in spec["anyOf"]]}
    if spec.get("type") == "array":
        if "prefixItems" in spec:
            return spec | {
                "prefixItems": [_project_schema(item, mask, defs, name) for item in spec["prefixItems"]]
            }
        return spec | {"items": _project_schema(spec["items"], mask, defs, name)}
    if spec.get("type") == "null":
        return spec
    properties = {
        key: _project_schema(spec["properties"][key], child, defs, key) for key, child in mask.items()
    }
    if spec.get("title") == "PillarDetails":
        spec = spec | {"description": "单柱摘要，十神以原局日主为参照。完整单柱见 report。"}
    if spec.get("title") == "BranchRelation" and name in ("month", "day", "back"):
        direction = {"month": "月建对爻", "day": "日辰对爻", "back": "化爻对本爻"}[name]
        desc = f"{direction}的作用。生克从作用方读取，“被生”表示作用方受生。"
        spec = spec | {"description": desc}
        properties["element"] = properties["element"] | {"description": desc}
    return spec | {
        "properties": properties,
        "required": [k for k in spec.get("required", []) if k in properties],
    }


def _with_definitions(spec: Document, defs: Document) -> Document:
    """Keep only reachable definitions when selecting a subtree or projecting a view."""
    used: Document = {}

    def visit(obj: Any) -> None:
        if isinstance(obj, dict):
            if "$ref" in obj:
                key = obj["$ref"].rsplit("/", 1)[-1]
                if key not in used:
                    used[key] = defs[key]
                    visit(used[key])
            for v in obj.values():
                visit(v)
        elif isinstance(obj, list):
            for v in obj:
                visit(v)

    visit(spec)
    return spec | ({"$defs": used} if used else {})


@lru_cache(maxsize=2)
def _report_schema(system: System) -> Document:
    """Read divicast's published schema without importing its chart engines."""
    package = find_spec("divicast")
    if package and package.origin:
        folder = "birth_chart" if system == "bazi" else "sixline"
        path = Path(package.origin).parent / folder / "schema.json"
        if path.is_file():
            return json.loads(path.read_bytes())

    # Non-filesystem installs can still supply the same schema through the public API.
    from divicast.birth_chart import BirthChartReport
    from divicast.sixline import SixLineReport

    return (BirthChartReport if system == "bazi" else SixLineReport).json_schema()


def _replay_schema(system: System, request: Document, defs: Document) -> Document:
    # Input rules have defaults; report rules are required. Never let their $defs collide.
    inputs = request.pop("$defs")
    if system == "bazi":
        instant = inputs["BaziQuery"]["properties"]["target_at"]
    else:
        instant = inputs["CastTime"]["properties"]["at"]
        casting = request["properties"]["casting"]
        random = casting["discriminator"]["mapping"].pop("random")
        casting["oneOf"] = [v for v in casting["oneOf"] if v.get("$ref") != random]
    instant["anyOf"] = [v for v in instant["anyOf"] if v.get("const") != "now"]
    instant["description"] = "本次实际时刻"
    defs.update({f"Replay{k}": v for k, v in inputs.items()})
    request["description"] = _DESCRIPTIONS["replay"]
    return request


@lru_cache(maxsize=2)
def _core_fields(system: System) -> Document:
    """Report fields alone suffice to check a path through nulls or empty arrays in a saved chart."""
    raw = deepcopy(_report_schema(system))
    if system == "bazi":
        raw["properties"]["periods"] = {
            "type": "array",
            "items": raw["properties"]["period"],
            "minItems": 1,
        }
        raw.setdefault("allOf", []).append({"not": {"required": ["period", "periods"]}})
    return _project_schema(raw, CORE[system], raw["$defs"])


@lru_cache(maxsize=6)
def _schema(system: System, kind: SchemaKind) -> Document:
    if kind == "report":
        return _report_schema(system)

    from .requests import BaziRequest, LiuyaoRequest

    model = BaziRequest if system == "bazi" else LiuyaoRequest
    if kind == "input":
        return model.model_json_schema()

    from .core import ViewMeta

    core = deepcopy(_core_fields(system))
    defs = core.pop("$defs")
    meta = ViewMeta.model_json_schema(mode="serialization")
    defs.update(meta.pop("$defs", {}))
    meta["properties"]["system"] = {"const": system}
    request = model.model_json_schema(ref_template="#/$defs/Replay{model}")
    core["properties"] = {"meta": meta, "replay": _replay_schema(system, request, defs), **core["properties"]}
    core["required"].append("meta")
    core["title"] = system + " core"
    core["description"] = "排盘的精简视图附 replay。只读存档时仅展示报告中已有的数据。"
    return _with_definitions(core, defs)


def _unwrap(node: Document, defs: Document) -> Document:
    node = _resolve(node, defs)
    if "anyOf" in node:
        options = [x for x in node["anyOf"] if x.get("type") != "null"]
        if len(options) == 1:
            return _unwrap(options[0], defs)
    return node


def rule_options(system: System) -> Iterator[tuple[str, list[str], str | None, bool]]:
    """Expose complete rule enums and defaults, without the overview's enum size limit."""
    spec = _report_schema(system)
    defs = spec["$defs"]
    rules = _resolve(spec["properties"]["rules"], defs)
    for name, node in rules["properties"].items():
        nullable = any(item.get("type") == "null" for item in node.get("anyOf", []))
        yield name, list(_unwrap(node, defs)["enum"]), node["default"], nullable


def _brief(name: str, node: Document, defs: Document) -> Document:
    shape = _unwrap(node, defs)
    result: Document = {
        k: shape[k]
        for k in ("type", "enum", "const", "minimum", "maximum", "minItems", "maxItems")
        if k in shape
    }
    if len(result.get("enum", [])) > 12:
        result["enum_count"] = len(result.pop("enum"))
    if "default" in node:
        result["default"] = node["default"]
    if "anyOf" in node and any(x.get("type") == "null" for x in node["anyOf"]):
        result["nullable"] = True
    if "discriminator" in shape:
        result["methods"] = list(shape["discriminator"]["mapping"])
    if "prefixItems" in shape:
        result["prefixItems"] = [_brief("", item, defs) for item in shape["prefixItems"]]
    if "anyOf" in shape:
        alternatives = [_resolve(s, defs) for s in shape["anyOf"] if s.get("type") != "null"]
        result["alternatives"] = [s.get("title", s.get("const", s.get("type"))) for s in alternatives]
    desc = node.get("description") or _DESCRIPTIONS.get(name) or shape.get("description")
    if desc:
        result["description"] = desc
    return result


def describe(
    system: System,
    kind: SchemaKind = "core",
    path: str | None = None,
    full: bool = False,
    *,
    for_select: bool = False,
) -> Document:
    if kind == "core" and path and path.partition(".")[0] in CORE[system]:
        root = _core_fields(system)
    else:
        root = _schema(system, kind)
    defs = root.get("$defs", {})
    if not path and full:
        return deepcopy(root)
    node = root
    if path is not None:
        parts = path.split(".")
        for i, name in enumerate(parts):
            # Each detailed periods[] item uses the single-year report schema. Keep the user's path in errors.
            if for_select and system == "bazi" and kind == "report" and i == 0 and name == "periods":
                name = "period"
            parent = _unwrap(node, defs)
            if parent.get("type") == "array":
                if not isinstance(parent.get("items"), dict):
                    raise QueryError("SECTION_NOT_FOUND", "该数组没有可按名称查询的子字段", path)
                parent = _unwrap(parent["items"], defs)
            if "anyOf" in parent:
                choices = [_resolve(opt, defs) for opt in parent["anyOf"]]
                parent = next((c for c in choices if name in c.get("properties", {})), parent)
            if name in parent.get("properties", {}):
                node = parent["properties"][name]
            elif name in parent.get("discriminator", {}).get("mapping", {}):
                node = {"$ref": parent["discriminator"]["mapping"][name]}
            else:
                hint = None
                if "[" in path:
                    hint = "查询结构时省略数组下标，如 lines.origin"
                elif not for_select and system == "bazi" and parts[0] == "periods":
                    hint = "多流年的单项详情见 schema bazi --kind report --section period"
                else:
                    fields = {
                        key: _unwrap(prop, defs).get("properties", {})
                        for key, prop in parent.get("properties", {}).items()
                    }
                    hint = field_hint(parts, i, fields)
                    if kind == "core" and not for_select:
                        report_hint = "查询完整报告结构用 --kind report，MCP 传 kind=report"
                        hint = f"{hint}。{report_hint}" if hint else report_hint
                raise QueryError("SECTION_NOT_FOUND", "该结构未定义指定字段", path, hint)
    if full:
        return deepcopy(_with_definitions(node, defs))
    shape = _unwrap(node, defs)
    if shape.get("type") == "array" and isinstance(shape.get("items"), dict):
        shape = _unwrap(shape["items"], defs)
    result = {
        "system": system,
        "kind": kind,
        "path": path or "$",
        **_brief((path or "").split(".")[-1], node, defs),
    }
    if "methods" in result and path:
        result["hint"] = f"在路径后加方法名查询字段，如 {path}.{result['methods'][0]}"
    if "anyOf" in shape and not "properties" in shape:
        # Document fields of both the timed and the month/day input branches.
        variants = [_resolve(alt, defs) for alt in shape["anyOf"]]
        result["variants"] = {
            item["title"]: {
                k: dict(_brief(k, v, defs), required=k in item.get("required", []))
                for k, v in item["properties"].items()
            }
            for item in variants
            if "properties" in item and "title" in item
        }
        if not result["variants"]:
            result.pop("variants")
    if "properties" in shape:
        result["fields"] = {
            k: dict(_brief(k, v, defs), required=k in shape.get("required", []))
            for k, v in shape["properties"].items()
        }
    return result


def validate_saved(report: Document) -> None:
    from jsonschema import Draft202012Validator

    if not isinstance(report, dict) or "meta" in report:
        raise QueryError("INVALID_REPORT", "show 需要 --save 或 --full 生成的完整报告")
    system = system_of(report)
    spec = _schema(system, "report")
    if report.get("schema_version") != spec["properties"]["schema_version"]["const"]:
        raise QueryError("UNSUPPORTED_SCHEMA", "未知报告版本", "schema_version")
    error = next(Draft202012Validator(spec).iter_errors(report), None)
    if error is not None:
        raise QueryError("INVALID_REPORT", "存档不符合完整报告结构", error.json_path)
