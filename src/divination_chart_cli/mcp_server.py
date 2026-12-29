"""Optional MCP entry point. File operations and argparse chart flags stay in the CLI."""

import argparse
from collections.abc import Sequence
from typing import Any, Literal
from zoneinfo import ZoneInfoNotFoundError

from pydantic import StrictBool, StrictInt, ValidationError

from . import __version__
from .query import query_result
from .requests import BaziQuery, BaziRequest, LiuyaoRequest, Selector, request_error
from .schema import SchemaKind, describe
from .storage import json_text
from .views import QueryError


def create_server():
    from fastmcp import FastMCP
    from fastmcp.exceptions import ToolError
    from fastmcp.exceptions import ValidationError as ToolValidationError
    from fastmcp.tools import FunctionTool, ToolResult

    class ChartTool(FunctionTool):
        async def run(self, arguments: dict[str, Any]) -> ToolResult:
            # FastMCP otherwise logs the original input on validation failures, before
            # control reaches the tool function. Keep its generated schema and validate once.
            try:
                return await super().run(arguments)
            except (ToolValidationError, ValidationError) as exc:
                cause = exc if isinstance(exc, ValidationError) else exc.__cause__
                error = (
                    request_error(cause)
                    if isinstance(cause, ValidationError)
                    else QueryError("INVALID_ARGUMENT", "工具参数无效")
                )
                raise ToolError(json_text({"error": error.details()})) from None

    server = FastMCP(
        "Divicast CLI",
        version=__version__,
        dereference_schemas=False,
        instructions="排盘默认返回 Core 和 replay。用 select 按层级取多个字段。replay 只能整体选取，原样传给同名工具的 request 继续查询。随机卦只起一次。",
    )

    def run(
        request: BaziRequest | LiuyaoRequest | dict[str, Any],
        full: bool,
        line: int | None = None,
        listing: bool = False,
        section: str | None = None,
        select: list[str] | None = None,
        query: BaziQuery | None = None,
        yongshen: str | None = None,
    ) -> dict[str, Any]:
        try:
            if isinstance(request, BaziRequest) and query is not None:
                request = request.for_replay(query)
            if isinstance(request, LiuyaoRequest) and yongshen is not None:
                request = request.for_replay(yongshen)
            with query_result(
                request,
                full=full,
                section_path=section,
                line=line,
                listing=listing,
                select=select,
                structured=True,
            ) as (result, _):
                return result
        except QueryError as exc:
            raise ToolError(json_text({"error": exc.details()})) from exc
        except ValidationError as exc:
            raise ToolError(json_text({"error": request_error(exc).details()})) from None
        except (ValueError, ZoneInfoNotFoundError, OverflowError, ImportError) as exc:
            code = "DEPENDENCY_ERROR" if isinstance(exc, ImportError) else "INVALID_ARGUMENT"
            raise ToolError(json_text({"error": {"code": code, "message": str(exc)}})) from exc

    def bazi(
        request: BaziRequest,
        full: StrictBool = False,
        section: str | None = None,
        select: list[str] | None = None,
        query: BaziQuery | None = None,
    ) -> dict[str, Any]:
        """按出生信息排盘，query.flow_years 可比较多年。复用 replay 时用外层 query 替换原查询。select 保留层级。"""
        return run(request, full, section=section, select=select, query=query)

    def liuyao(
        request: LiuyaoRequest,
        full: StrictBool = False,
        line: StrictInt | None = None,
        section: str | None = None,
        select: list[str] | None = None,
        yongshen: Selector | None = None,
    ) -> dict[str, Any]:
        """仅 random 随机起卦。line 取爻位 1–6。复用 replay 时可另传 yongshen。局部随机结果也保留 replay。"""
        return run(request, full, line, section=section, select=select, yongshen=yongshen)

    def show(
        report: dict[str, Any],
        section: str | None = None,
        line: StrictInt | None = None,
        listing: StrictBool = False,
        select: list[str] | None = None,
        full: StrictBool = False,
    ) -> dict[str, Any]:
        """查阅完整报告 JSON，无文件访问或重算。listing 列章节，line 取单爻，select 从 Core 或完整数据选字段。"""
        return run(report, full, line, listing, section=section, select=select)

    def schema(
        system: Literal["bazi", "liuyao"],
        kind: SchemaKind = "core",
        section: str | None = None,
        full: StrictBool = False,
    ) -> dict[str, Any]:
        """查看 input 请求、core 视图或 report 报告字段。section 指定字段路径，full 返回 JSON Schema。"""
        try:
            return describe(system, kind, section, full)
        except QueryError as exc:
            raise ToolError(json_text({"error": exc.details()})) from exc

    for fn in (bazi, liuyao, show, schema):
        server.add_tool(ChartTool.from_function(fn))
    return server


def main(argv: Sequence[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="divination-chart-mcp", description="启动八字与六爻 MCP 服务")
    p.add_argument(
        "--transport", choices=("stdio", "streamable-http", "sse"), default="stdio", help="默认 stdio"
    )
    p.add_argument("--host", default="127.0.0.1", help="HTTP 监听地址，默认仅本机")
    p.add_argument("--port", default=8000, type=int, help="HTTP 端口，默认 8000")
    args = p.parse_args(argv)
    try:
        server = create_server()
    except ModuleNotFoundError as exc:
        if exc.name == "fastmcp":
            p.error("请安装 divination-chart-cli[mcp] 或使用 uv run --extra mcp divination-chart-mcp")
        raise
    if args.transport == "stdio":
        server.run(transport="stdio", show_banner=False)
    else:
        server.run(transport=args.transport, host=args.host, port=args.port, show_banner=False)


if __name__ == "__main__":
    main()
