"""One field selection for CLI, MCP and saved reports. Never calculate from JSON."""

from __future__ import annotations

import re
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

type Document = dict[str, Any]
type System = Literal["bazi", "liuyao"]
type Selection = dict[str, Selection | None]


def fields(names: str, **children: Selection) -> Selection:
    """A leaf keeps the source value, including null. Arrays keep every position."""
    return dict.fromkeys(names.split()) | children


_PILLAR = fields("ganzhi ten_god gan_element zhi_element day_master_stage self_stage hidden_stems xun_void")
_BRIEF = fields("ganzhi ten_god")
_MAJOR = fields("number start_at end_at", pillar=_BRIEF)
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
    period=fields(
        "start_at end_at",
        annual=fields("year", pillar=_BRIEF, minor=_BRIEF),
        segments=fields("start_at end_at phase relations", major_cycle=_MAJOR),
        months=fields("index start end", pillar=_BRIEF),
    ),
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


class ViewMeta(BaseModel):
    model_config = ConfigDict(extra="forbid")
    system: System
    view: Literal["core"]
    view_version: Literal["1.0"]
    source_schema_version: str
    library_version: str
    available_sections: list[str]
    additional_details: list[str]
    saved_to: str | None = None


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


def _project(value: Any, mask: Selection | None) -> Any:
    if mask is None or value is None:
        return value
    if isinstance(value, list):
        return [_project(row, mask) for row in value]
    return {key: _project(value[key], child) for key, child in mask.items() if key in value}


def inventory(report: Document) -> Document:
    system = system_of(report)
    mask = CORE[system]
    sections = [k for k in report if k not in ("schema_version", "library_version")]
    extra = []
    for key in sections:
        if key not in mask:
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


def core(report: Document, saved_to: str | None = None) -> Document:
    meta = ViewMeta(**inventory(report), view="core", view_version="1.0", saved_to=saved_to)
    return {"meta": meta.model_dump(exclude_none=True), **_project(report, CORE[meta.system])}


_MISSING = {
    "luck": "bazi --cycles N",
    "flow": "bazi --at TIME",
    "period": "bazi --flow-year YEAR",
    "heuristic_analysis": "bazi --analysis",
    "yongshen": "liuyao --yongshen SELECTOR",
    "meihua": "liuyao --time-method meihua",
}
_PATH = re.compile(r"[a-z][a-z_0-9]*(?:\[[0-9]{1,8}\])?(?:\.[a-z][a-z_0-9]*(?:\[[0-9]{1,8}\])?)*")


def section(report: Document, path: str) -> Any:
    if not _PATH.fullmatch(path):
        raise QueryError("INVALID_PATH", "路径使用点号和从 0 开始的数组下标", path)
    item: Any = report
    parts = path.split(".")
    for i, token in enumerate(parts):
        key, _, index = token.partition("[")
        if item is report and key not in report and key in _MISSING and key in CORE[system_of(report)]:
            raise QueryError(
                "SECTION_NOT_REQUESTED",
                "当前报告未包含该章节",
                key,
                f"新计算时使用 {_MISSING[key]}" + ("，复用原爻值、时间和规则" if key == "yongshen" else ""),
            )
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


def select(
    report: Document,
    *,
    full: bool = False,
    path: str | None = None,
    line: int | None = None,
    listing: bool = False,
    saved_to: str | None = None,
) -> Any:
    if sum((full, path is not None, line is not None, listing)) > 1:
        raise QueryError("CONFLICTING_ARGUMENTS", "full、section、line、list 只能选一项")
    if full:
        return report
    if listing:
        return inventory(report)
    if path is not None:
        return section(report, path)
    if line is not None:
        if system_of(report) != "liuyao" or type(line) is not int or not 1 <= line <= 6:
            raise QueryError("INVALID_ARGUMENT", "line 只接受六爻爻位 1–6", "line")
        row = report["lines"][line - 1]
        if row["position"] != line:
            raise QueryError("INVALID_REPORT", "报告中的爻位顺序不正确")
        change = next((x for x in report["changes"] if x["position"] == line), None)
        return {"line": row, "change": change}
    return core(report, saved_to)
