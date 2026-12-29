"""One field selection for CLI, MCP and saved reports. Never calculate from JSON."""

from __future__ import annotations

import re
from typing import Any, Literal

VIEW_VERSION: Literal["1.1"] = "1.1"

type Document = dict[str, Any]
type System = Literal["bazi", "liuyao"]
type Selection = dict[str, Selection | None]


def fields(names: str, **children: Selection) -> Selection:
    """A leaf keeps the source value, including null. Arrays keep every position."""
    return dict.fromkeys(names.split()) | children


_PILLAR = fields("ganzhi ten_god gan_element zhi_element day_master_stage self_stage hidden_stems xun_void")
_BRIEF = fields("ganzhi ten_god")
_MAJOR = fields("number start_at end_at", pillar=_BRIEF)
_YEAR = fields(
    "start_at end_at",
    annual=fields("year", pillar=_BRIEF, minor=_BRIEF),
    segments=fields("start_at end_at phase relations", major_cycle=_MAJOR),
)
_BAZI = fields(
    "birth rules heuristic_analysis",
    natal=fields(
        "day_master solar_month elements relations",
        pillars=dict.fromkeys(("year", "month", "day", "hour"), _PILLAR),
        roots=fields("stem_position stem branch_position branch exact", hidden=fields("stem role")),
    ),
    luck=fields("start", major_cycles=_MAJOR),
    flow=fields(
        "target_at time_context flow_year phase relations",
        major_cycle=_MAJOR,
        minor=_BRIEF,
        pillars=dict.fromkeys(("year", "month", "day", "hour"), _BRIEF),
    ),
    period=_YEAR | {"months": fields("index start end", pillar=_BRIEF)},
    periods=_YEAR,
)
_DAY = fields("element same combine clash")
_LINE = fields("source ganzhi zhi wuxing relative is_void is_month_break is_day_clash", month=_DAY, day=_DAY)
_HEXAGRAM = fields("full_name palace palace_wuxing stage types relative_palace")
_LIUYAO = fields(
    "casting line_values meihua rules calendar subject_position object_position intervening_positions "
    "moving_positions missing_relatives transformed_missing_relatives yongshen",
    origin=_HEXAGRAM,
    variant=_HEXAGRAM,
    lines=fields(
        "position value line_type liushen is_changed flying_to_hidden",
        origin=fields("is_subject is_object", fushen=fields("source_hexagram") | _LINE) | _LINE,
        variant=_LINE,
    ),
    changes=fields(
        "position origin_point transformed_point progression stage fanyin fuyin",
        back=fields("element clash combine"),
    ),
    relations=fields("groups lower upper fanyin fuyin"),
)
CORE: dict[System, Selection] = {"bazi": _BAZI, "liuyao": _LIUYAO}


class QueryError(ValueError):
    def __init__(
        self,
        code: str,
        message: str,
        field: str | None = None,
        hint: str | None = None,
        *,
        replay: Document | None = None,
    ):
        super().__init__(message)
        self.code, self.field, self.hint = code, field, hint
        self.replay = replay

    def details(self) -> Document:
        return {
            k: v
            for k, v in {
                "code": self.code,
                "message": str(self),
                "field": self.field,
                "hint": self.hint,
                "replay": self.replay,
            }.items()
            if v is not None
        }


def system_of(report: Document) -> System:
    if "natal" in report and "lines" not in report:
        return "bazi"
    if "lines" in report and "natal" not in report:
        return "liuyao"
    raise QueryError("INVALID_REPORT", "需要完整标准报告，请使用 --save 保存原盘。")


def project(value: Any, mask: Selection | None) -> Any:
    if mask is None or value is None:
        return value
    if isinstance(value, list):
        return [project(row, mask) for row in value]
    return {key: project(value[key], child) for key, child in mask.items() if key in value}


def inventory(report: Document) -> Document:
    system = system_of(report)
    mask = CORE[system]
    sections = [k for k in report if k not in ("schema_version", "library_version")]
    extra = []
    for key in sections:
        if key == "periods":
            extra.append("periods.months")
        elif key not in mask:
            extra.append(key)
        elif isinstance(report[key], dict) and (children := mask[key]) is not None:
            extra.extend(f"{key}.{prop}" for prop in report[key] if prop not in children)
    return {
        "system": system,
        "source_schema_version": report["schema_version"],
        "library_version": report["library_version"],
        "available_sections": sections,
        "additional_details": extra,
    }


_MISSING = {
    "luck": "bazi --cycles N",
    "flow": "bazi --at TIME",
    "period": "bazi --flow-year YEAR",
    "periods": "bazi --flow-years YEARS...",
    "heuristic_analysis": "bazi --analysis",
    "yongshen": "liuyao --yongshen SELECTOR",
    "meihua": "liuyao --time-method meihua",
}


def valid_field_name(name: str) -> bool:
    return name.isidentifier() and not name.startswith("_")


def _valid_section_token(token: str) -> bool:
    key, bracket, index = token.partition("[")
    return valid_field_name(key) and (not bracket or re.fullmatch(r"[0-9]{1,8}\]", index) is not None)


def field_hint(parts: list[str], i: int, available: Document) -> str | None:
    """Suggest only known names at the first missing step, never values or an unchecked suffix."""
    from difflib import get_close_matches

    if not available:
        return None
    key = parts[i].partition("[")[0]
    parent = ".".join(parts[:i])
    prefix = parent + "." if parent else ""
    # A joined name (start_at) and a nested path (start.at) are easy to confuse.
    for name, child in available.items():
        if isinstance(child, dict) and key.startswith(name + "_"):
            tail = key.removeprefix(name + "_")
            if tail in child:
                return f"请检查字段路径，可用 {prefix}{name}.{tail}"
    joined = "_".join(parts[i : i + 2])
    if joined in available:
        return f"请检查字段路径，可用 {prefix}{joined}"
    matches = get_close_matches(key, available, n=2, cutoff=0.8)
    if len(matches) == 1:
        return f"请检查字段名，当前层级有 {prefix}{matches[0]}"
    names = "、".join(list(available)[:6])
    return f"{parent or '顶层'} 可用字段包括 {names}"


class MissingField(QueryError):
    """Keep the matched depth internal so a deeper report hint can take precedence over Core."""

    def __init__(self, parts: list[str], depth: int, item: Document):
        self.depth = depth
        key = parts[depth].partition("[")[0]
        if depth == 0 and key in _MISSING and key in CORE[system_of(item)]:
            super().__init__(
                "SECTION_NOT_REQUESTED",
                "当前报告未包含该章节",
                key,
                f"新计算时使用 {_MISSING[key]}" + ("，复用原爻值、时间和规则" if key == "yongshen" else ""),
            )
        else:
            super().__init__(
                "SECTION_NOT_FOUND", "当前结果中没有该字段", ".".join(parts), field_hint(parts, depth, item)
            )


def section(report: Document, path: str) -> Any:
    parts = path.split(".")
    if not all(_valid_section_token(token) for token in parts):
        raise QueryError("INVALID_PATH", "路径使用点号和从 0 开始的数组下标", path)
    item: Any = report
    for i, token in enumerate(parts):
        key, _, index = token.partition("[")
        if isinstance(item, dict) and key not in item:
            raise MissingField(parts, i, item)
        try:
            item = item[key]
            if index:
                if not isinstance(item, list):
                    raise QueryError("INVALID_PATH", "只有数组字段可以使用下标", path)
                item = item[int(index[:-1])]
            elif isinstance(item, list) and i + 1 < len(parts):
                prefix = ".".join(parts[: i + 1])
                if not item:
                    raise QueryError(
                        "SECTION_NOT_FOUND", f"{prefix} 是空数组，当前报告没有可查询的元素", path
                    )
                example = f"{prefix}[0]"
                if isinstance(item[0], dict) and parts[i + 1].partition("[")[0] in item[0]:
                    example += "." + ".".join(parts[i + 1 :])
                raise QueryError("INVALID_PATH", f"{prefix} 是数组，请指定下标", path, f"例如 '{example}'")
        except (TypeError, KeyError, IndexError) as exc:
            raise QueryError("SECTION_NOT_FOUND", "该路径在当前报告中不存在", path) from exc
    return item


def line_details(report: Document, line: int) -> Document:
    if system_of(report) != "liuyao":
        raise QueryError("INVALID_ARGUMENT", "仅六爻支持按爻位查询", "line")
    row = report["lines"][line - 1]
    if row["position"] != line:
        raise QueryError("INVALID_REPORT", "报告中的爻位顺序不正确")
    change = next((x for x in report["changes"] if x["position"] == line), None)
    return {"line": row, "change": change}
