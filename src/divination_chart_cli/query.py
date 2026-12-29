"""Shared query and output choices for the CLI and MCP."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager, nullcontext
from typing import TYPE_CHECKING, Any

from .schema import describe, validate_saved
from .views import (
    Document,
    MissingField,
    QueryError,
    Selection,
    inventory,
    line_details,
    project,
    section,
    system_of,
    valid_field_name,
)

if TYPE_CHECKING:
    from .requests import BaziRequest, LiuyaoRequest


def _mask(paths: Sequence[str]) -> Selection:
    """Build a projection tree. Selecting a parent covers its children."""
    result: Selection = {}
    if not paths:
        raise QueryError("INVALID_PATH", "请指定至少一个字段", "select")
    for path in paths:
        parts = path.split(".")
        if not all(valid_field_name(key) for key in parts):
            raise QueryError("INVALID_PATH", "字段用点号分隔，数组省略下标，如 lines.origin", path)
        parent = result
        for key in parts[:-1]:
            branch = parent.setdefault(key, {})
            if branch is None:
                break
            parent = branch
        else:
            parent[parts[-1]] = None
    return result


def _check_path(data: Document, path: str, full: bool) -> None:
    """Validate against real fields, falling back to schema for nulls and empty arrays."""
    item: Any = data
    parts = path.split(".")
    for i, key in enumerate(parts):
        if isinstance(item, list):
            item = next((v for v in item if v is not None), None)
        if item is None:
            describe(system_of(data), "report" if full else "core", path, for_select=True)
            return
        if not isinstance(item, dict):
            raise QueryError("SECTION_NOT_FOUND", "当前结果中没有该字段", path)
        if key not in item:
            raise MissingField(parts, i, item)
        item = item[key]


def _replay_detail_hint(*, drawn: bool) -> str:
    source = (
        "直接复用 error.replay，勿重摇"
        if drawn
        else "先用 --section replay 取得本次查询的 replay，已有本次对象可跳过"
    )
    return (
        f"{source}。通过标准输入传给 --from-replay - --full --select，只选详情，不再选 replay。"
        "MCP 用该对象作为 request，传 full=true，select 只列详情字段"
    )


def _project_paths(
    view: Document, report: Document, paths: Sequence[str], mask: Selection, *, drawn: bool
) -> Document:
    for path in paths:
        try:
            _check_path(view, path, view is report)
        except QueryError as exc:
            if view is report or exc.code != "SECTION_NOT_FOUND":
                raise
            full_hint = (
                _replay_detail_hint(drawn=drawn)
                if drawn or "replay" in mask
                else "使用 --full --select，MCP 传 full=true 和 select"
            )
            try:
                _check_path(report, path, True)
            except QueryError as detail:
                if (
                    isinstance(exc, MissingField)
                    and isinstance(detail, MissingField)
                    and detail.depth > exc.depth
                ):
                    detail.hint = f"{full_hint}。{detail.hint}" if detail.hint else full_hint
                    raise
                raise exc from None
            raise QueryError("SECTION_NOT_FOUND", "该字段只在完整数据中可用", path, full_hint) from exc
    return project(view, mask)


@contextmanager
def query_result(
    request: BaziRequest | LiuyaoRequest | Document,
    *,
    full: bool = False,
    section_path: str | None = None,
    select: Sequence[str] | None = None,
    line: int | None = None,
    listing: bool = False,
    saved_to: str | None = None,
    structured: bool = False,
) -> Iterator[tuple[Any, Document]]:
    """Check options before any draw. Keep post-draw selection and saving inside report_data."""
    if sum((listing, section_path is not None, line is not None, select is not None)) > 1 or (
        full and (listing or section_path is not None or line is not None)
    ):
        raise QueryError("CONFLICTING_ARGUMENTS", "section、select、line、list 互斥，full 只可与 select 组合")
    if line is not None and (type(line) is not int or not 1 <= line <= 6):
        raise QueryError("INVALID_ARGUMENT", "爻位必须在 1–6", "line")
    mask = _mask(select) if select is not None else None
    source: AbstractContextManager[Document]
    if isinstance(request, dict):
        validate_saved(request)
        source = nullcontext(request)
        random = False
    else:
        from .charts import replay_request, report_data
        from .requests import BaziRequest, LiuyaoRequest, RandomCast

        if (
            isinstance(request, BaziRequest)
            and request.query.flow_years
            and (saved_to is not None or (full and select is None))
        ):
            raise QueryError(
                "CONFLICTING_ARGUMENTS",
                "多流年查询没有单盘标准报告",
                "flow_years",
                "用 --full --select periods 取全部详情，单年存档用 --flow-year YEAR --save FILE",
            )
        # A partial request can still validate but silently fall back to different rules.
        paths = (section_path,) if section_path is not None else select or ()
        for path in paths:
            if path.startswith(("replay.", "replay[")):
                raise QueryError(
                    "INVALID_PATH",
                    "replay 只能整体选取，裁剪可能丢失计算规则或查询范围",
                    path,
                    '用 --select replay 或 --section replay，MCP 传 select=["replay"] 或 section="replay"',
                )
            if full and path == "replay":
                hint = (
                    _replay_detail_hint(drawn=False) if len(paths) > 1 else "去掉 --full，MCP 传 full=false"
                )
                raise QueryError("SECTION_NOT_FOUND", "完整报告不含 replay", path, hint)
        source = report_data(request)
        random = isinstance(request, LiuyaoRequest) and isinstance(request.casting, RandomCast)
    with source as report:
        replay = None if isinstance(request, dict) else replay_request(request, report)
        result: Any
        if listing:
            result = inventory(report)
        elif line is not None:
            result = line_details(report, line)
        elif section_path == "replay" and replay is not None:
            # Allow one calculation to feed --from-replay - directly, even for a random cast.
            result = {"path": "replay", "value": replay} if structured else replay
        elif section_path is not None:
            value = section(report, section_path)
            result = {"path": section_path, "value": value} if structured or random else value
        else:
            if full:
                result = report
            else:
                from .core import core

                result = core(report, saved_to, replay)
            if select is not None and mask is not None:
                result = _project_paths(result, report, select, mask, drawn=random)
        if (
            random
            and section_path != "replay"
            and (section_path is not None or line is not None or select is not None)
        ):
            result["replay"] = replay
        yield result, report
