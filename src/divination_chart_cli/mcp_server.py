"""Optional MCP entry point. File operations and argparse chart flags stay in the CLI."""

import argparse
from collections.abc import Sequence
from typing import Any, Literal
from zoneinfo import ZoneInfoNotFoundError

from pydantic import StrictBool, StrictInt, ValidationError

from . import __version__
from .charts import replay_request, report_data
from .requests import BaziRequest, LiuyaoRequest, RandomCast, request_error
from .schema import SchemaKind, describe
from .storage import json_text
from .views import QueryError, select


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
        instructions="默认返回精简 JSON。已知字段可直接用 section。查阅原盘用 full=true 保留完整报告并传给 show。随机卦局部结果可用 replay 复用，勿重摇。",
    )

    def run(
        request: BaziRequest | LiuyaoRequest | dict[str, Any],
        full: bool,
        line: int | None = None,
        listing: bool = False,
        section: str | None = None,
    ) -> dict[str, Any]:
        try:
            if sum((full, listing, section is not None, line is not None)) > 1:
                raise QueryError("CONFLICTING_ARGUMENTS", "full、section、line、listing 只能选一项")
            if line is not None and not 1 <= line <= 6:
                raise QueryError("INVALID_ARGUMENT", "爻位必须在 1–6", "line")
            with report_data(request) as data:
                result = select(data, full=full, path=section, line=line, listing=listing)
            # MCP structured content has an object at its root, including for scalar selections.
            if section is not None:
                result = {"path": section, "value": result}
            if (
                isinstance(request, LiuyaoRequest)
                and isinstance(request.casting, RandomCast)
                and (section is not None or line is not None)
            ):
                result["replay"] = replay_request(request, data["line_values"], data["calendar"]["cast_at"])
            return result
        except QueryError as exc:
            raise ToolError(json_text({"error": exc.details()})) from exc
        except ValidationError as exc:
            raise ToolError(json_text({"error": request_error(exc).details()})) from None
        except (ValueError, ZoneInfoNotFoundError, OverflowError, ImportError) as exc:
            code = "DEPENDENCY_ERROR" if isinstance(exc, ImportError) else "INVALID_ARGUMENT"
            raise ToolError(json_text({"error": {"code": code, "message": str(exc)}})) from exc

    def bazi(request: BaziRequest, full: StrictBool = False, section: str | None = None) -> dict[str, Any]:
        """按出生时间和性别排八字。query 可选时点、大运步数、立春年与启发式分析，full 保留全部已请求字段。"""
        return run(request, full, section=section)

    def liuyao(
        request: LiuyaoRequest,
        full: StrictBool = False,
        line: StrictInt | None = None,
        section: str | None = None,
    ) -> dict[str, Any]:
        """按指定方法排六爻，只有 random 随机起卦。full 返回标准报告，line 取爻位 1–6。随机局部结果附 replay，可作为后续 request。"""
        return run(request, full, line, section=section)

    def show(
        report: dict[str, Any],
        section: str | None = None,
        line: StrictInt | None = None,
        listing: StrictBool = False,
    ) -> dict[str, Any]:
        """查阅调用方持有的完整报告 JSON，无文件访问。listing 列章节，line 取单爻，section 返回 path 和 value。"""
        return run(report, False, line, listing, section)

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
