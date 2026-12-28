"""Storage belongs to the CLI. A saved report is a JSON document, never a request."""

import json
import os
import sys
from pathlib import Path
from typing import Any

from .views import Document, QueryError


def json_text(data: Any, pretty: bool = False) -> str:
    return json.dumps(
        data,
        ensure_ascii=False,
        allow_nan=False,
        indent=2 if pretty else None,
        separators=None if pretty else (",", ":"),
    )


def _unique(items: list[tuple[str, Any]]) -> Document:
    obj: Document = {}
    for key, value in items:
        if key in obj:
            raise QueryError("INVALID_JSON", "JSON 字段重复", key)
        obj[key] = value
    return obj


def _invalid_constant(raw: str) -> None:
    raise QueryError("INVALID_JSON", f"JSON 不支持 {raw}")


def read_document(filename: str) -> Document:
    try:
        content = sys.stdin.read() if filename == "-" else Path(filename).read_text(encoding="utf-8")
    except UnicodeError as exc:
        raise QueryError("INVALID_JSON", "需要有效的 UTF-8 JSON 文档") from exc
    return parse_document(content)


def parse_document(content: str) -> Document:
    try:
        data = json.loads(content, object_pairs_hook=_unique, parse_constant=_invalid_constant)
    except (json.JSONDecodeError, UnicodeError, RecursionError) as exc:
        raise QueryError("INVALID_JSON", "需要有效的 UTF-8 JSON 文档") from exc
    if not isinstance(data, dict):
        raise QueryError("INVALID_JSON", "输入必须是一个 JSON 对象")
    return data


def save_report(filename: str, report: Document) -> None:
    # Exclusive creation avoids replacing existing user data, even for concurrent calls.
    text = json_text(report) + "\n"
    try:
        fd = os.open(filename, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError as exc:
        raise QueryError("FILE_EXISTS", "目标已存在，请换用新文件名", "save") from exc
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(text)
    except OSError:
        Path(filename).unlink(missing_ok=True)
        raise
