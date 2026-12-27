"""Console adapter. Emit one JSON document or a structured error on stderr."""

from __future__ import annotations

import sys
from collections.abc import Sequence
from dataclasses import fields
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

from divicast import __version__ as library_version
from divicast.birth_chart import BirthChartRules
from divicast.sixline import SixLineRules
from pydantic import ValidationError

from . import __version__
from .charts import report_data
from .options import COMMANDS, format_help, help_data, parser
from .requests import BaziRequest, LiuyaoRequest, RandomCast, request_error
from .schema import describe
from .storage import json_text, read_document, save_report
from .views import Document, QueryError, select


def _take(args: Document, *keys: str) -> Document:
    return {k: args.pop(k) for k in keys if k in args}


def _require(args: Document, key: str) -> None:
    if key not in args:
        raise QueryError("MISSING_ARGUMENT", f"请提供 --{key.replace('_', '-')}", key)


def _casting(args: Document) -> Document:
    methods = [k for k in ("lines", "coin_counts", "origin", "numbers", "time_method", "random") if k in args]
    if len(methods) != 1:
        raise QueryError(
            "CONFLICTING_ARGUMENTS" if methods else "MISSING_ARGUMENT",
            "必须明确选择一种起卦方式",
            "casting",
            "查看 liuyao --help",
        )
    name = methods[0]
    value = args.pop(name)
    if name == "origin":
        return dict(method="hexagram", origin=value, **_take(args, "variant", "moving"))
    if name == "coin_counts":
        _require(args, "coin_side")
        return {"method": name, "values": value, "coin_side": args.pop("coin_side")}
    if name == "numbers":
        return dict(method=name, values=value, **_take(args, "add_hour"))
    if name == "lines":
        return {"method": name, "values": value}
    return {"method": "time" if name == "time_method" else "random", "kind": value}


def _request(cmd: str, args: Document) -> Document:
    if "input" in args:
        if len(args) != 1:
            raise QueryError(
                "CONFLICTING_ARGUMENTS",
                "--input 只能与输出选项组合",
                "input",
                "请在请求 JSON 中指定查询参数。查阅已保存的完整报告请用 show FILE。",
            )
        data = read_document(args["input"])
        if "schema_version" in data and "library_version" in data:
            raise QueryError(
                "INVALID_ARGUMENT",
                "--input 需要起盘请求，收到的是报告",
                "input",
                "用 show FILE 查阅原报告。补算其他内容时请用原始输入和规则发起新请求。",
            )
        if isinstance(data.get("meta"), dict) and data["meta"].get("view") == "core":
            raise QueryError(
                "INVALID_ARGUMENT",
                "--input 需要起盘请求，收到的是 Core 视图",
                "input",
                "用 show FILE 查阅 --save 或 --full 生成的完整报告。",
            )
        return data

    rule_type = BirthChartRules if cmd == "bazi" else SixLineRules
    rules = {
        k: None if v == "off" else v for k, v in _take(args, *(f.name for f in fields(rule_type))).items()
    }
    clock = _take(args, "timezone", "day_hour_basis", "longitude", "fold")
    if cmd == "bazi":
        _require(args, "birth")
        _require(args, "gender")
        if "relations_through" in args and "at" not in args:
            raise QueryError("MISSING_ARGUMENT", "--relations-through 必须与 --at 同时使用", "at")
        birth = dict(at=args.pop("birth"), gender=args.pop("gender"), **clock)
        query = dict(
            target_at=args.pop("at", None),
            cycle_count=args.pop("cycles", None),
            include_analysis=args.pop("analysis", False),
            **_take(args, "flow_year", "relations_through"),
        )
        request = {"birth": birth, "rules": rules, "query": query}
    else:
        casting = _casting(args)
        if "month_day" in args and (clock or "at" in args or "pillars" in args):
            raise QueryError("CONFLICTING_ARGUMENTS", "月日古例与时间、时区及四柱互斥", "month_day")
        if "month_day" not in args:
            _require(args, "at")
        clock.update(_take(args, "at", "month_day", "pillars"))
        request = dict(time=clock, casting=casting, rules=rules, **_take(args, "yongshen"))
    if args:
        key = next(iter(args))
        raise QueryError("CONFLICTING_ARGUMENTS", f"--{key.replace('_', '-')} 与当前输入不匹配", key)
    return request


def _run(cmd: str, args: Document) -> str:
    pretty = args.pop("pretty", False)
    if cmd == "schema":
        _require(args, "system")
        return json_text(
            describe(args["system"], args.get("kind", "core"), args.get("section"), args.get("full", False)),
            pretty,
        )
    opts = _take(args, "full", "section", "line", "list")
    if len(opts) > 1:
        raise QueryError("CONFLICTING_ARGUMENTS", "--full、--section、--line 和 --list 互斥")
    filename = args.pop("save", None)
    if filename is not None:
        if not filename or filename == "-":
            raise QueryError("INVALID_ARGUMENT", "--save 需要文件名", "save")
        if Path(filename).exists():
            raise QueryError("FILE_EXISTS", "目标已存在，请换用新文件名", "save")
    request: BaziRequest | LiuyaoRequest | Document
    if cmd == "show":
        _require(args, "file")
        request = read_document(args["file"])
    else:
        model = BaziRequest if cmd == "bazi" else LiuyaoRequest
        request = model.model_validate(_request(cmd, args))
        if (
            isinstance(request, LiuyaoRequest)
            and isinstance(request.casting, RandomCast)
            and ("section" in opts or "line" in opts)
            and filename is None
        ):
            raise QueryError(
                "MISSING_ARGUMENT",
                "随机起卦只取局部结果时须保存原盘，尚未起卦",
                "save",
                "加 --save FILE，或去掉 --section / --line 取得包含六值和时间的盘面",
            )
    with report_data(request) as data:
        view = select(
            data,
            full=opts.get("full", False),
            path=opts.get("section"),
            line=opts.get("line"),
            listing=opts.get("list", False),
            saved_to=filename,
        )
        text = json_text(view, pretty)
        if filename:
            save_report(filename, data)
        return text


def _invoke(argv: list[str]) -> str:
    command = argv.pop(0) if argv and argv[0] in COMMANDS else ""
    p = parser(command)
    seen = set()
    for word in argv:
        flag = word.split("=", 1)[0]
        if flag.startswith("--") and flag in seen:
            raise QueryError("CONFLICTING_ARGUMENTS", f"请勿重复提供 {flag}", flag[2:].replace("-", "_"))
        seen.add(flag)
    args = vars(p.parse_args(argv))
    if "help" in args or (not command and not args):
        topic = args.get("help", "")
        expanded = bool(topic or args.get("all"))
        info = help_data(p, command, topic, expanded)
        return json_text(info, True) if args.get("json") else format_help(info, expanded)
    if "json" in args or "all" in args:
        raise QueryError("INVALID_ARGUMENT", "--json 和 --all 仅用于 --help，排盘默认输出 JSON")
    if "version" in args:
        return json_text(
            {
                "cli_version": __version__,
                "library_version": library_version,
                "report_versions": {"bazi": "1.0", "liuyao": "1.0"},
                "view_version": "1.0",
            }
        )
    return _run(command, args)


def main(argv: Sequence[str] | None = None) -> int:
    try:
        text = _invoke(list(sys.argv[1:] if argv is None else argv))
        print(text)
        return 0
    except QueryError as exc:
        error = exc
    except ValidationError as exc:
        error = request_error(exc)
    except (ValueError, ZoneInfoNotFoundError, OverflowError) as exc:
        error = QueryError("INVALID_ARGUMENT", str(exc))
    except (OSError, ImportError) as exc:
        code = "IO_ERROR" if isinstance(exc, OSError) else "DEPENDENCY_ERROR"
        print(json_text({"error": {"code": code, "message": str(exc)}}), file=sys.stderr)
        return 1
    except Exception as exc:  # noqa: BLE001 - console boundary
        # Preserve the machine-readable error channel even for an unexpected library failure.
        print(
            json_text(
                {"error": {"code": "COMPUTATION_ERROR", "message": str(exc), "type": type(exc).__name__}}
            ),
            file=sys.stderr,
        )
        return 1
    print(json_text({"error": error.details()}), file=sys.stderr)
    return 1 if error.code == "IO_ERROR" else 2


if __name__ == "__main__":
    sys.exit(main())
