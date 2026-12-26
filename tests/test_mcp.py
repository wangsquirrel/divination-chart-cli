"""Exercise the optional adapter over the MCP protocol without a remote deployment."""

import asyncio
import json
import sys

import pytest

pytest.importorskip("fastmcp")
from fastmcp import Client
from fastmcp.client.transports import StdioTransport

from divination_chart_cli.cli import _invoke
from divination_chart_cli.mcp_server import create_server


def test_mcp_and_cli_share_output(tmp_path):
    async def verify():
        async with Client(create_server()) as client:
            tools = {tool.name: tool for tool in await client.list_tools()}
            assert set(tools) == {"bazi", "liuyao", "show", "schema"}
            assert all("save" not in tool.inputSchema["properties"] for tool in tools.values())
            for system, request in [
                (
                    "bazi",
                    {
                        "birth": {"at": "1990-08-15T14:00", "gender": "male"},
                        "query": {"target_at": "2026-07-19T00:00", "cycle_count": 3, "flow_year": 2026},
                    },
                ),
                (
                    "liuyao",
                    {
                        "time": {"month_day": ["卯", "丙辰"]},
                        "casting": {"method": "hexagram", "origin": "遁", "variant": "同人"},
                        "yongshen": "hidden:2",
                    },
                ),
            ]:
                p = tmp_path / f"{system}.json"
                p.write_text(json.dumps(request))
                for full in (False, True):
                    args = [system, "--input", str(p)] + (["--full"] if full else [])
                    response = await client.call_tool(system, {"request": request, "full": full})
                    data = response.structured_content
                    assert json.loads(_invoke(args)) == data
                    assert data == json.loads(response.content[0].text)
                    assert response.data == data
                brief = await client.call_tool("show", {"report": data})
                assert brief.structured_content == json.loads(_invoke([system, "--input", str(p)]))
                path = "flow.target_at" if system == "bazi" else "lines[1].origin.fushen.ganzhi"
                expected = "2026-07-19T00:00:00" if system == "bazi" else "甲寅"
                for tool, params in [(system, {"request": request}), ("show", {"report": data})]:
                    fragment = await client.call_tool(tool, {**params, "section": path})
                    assert fragment.structured_content == {"path": path, "value": expected}
            line = await client.call_tool("show", {"report": data, "line": 2})
            assert line.structured_content["change"] is None
            result = await client.call_tool("schema", {"system": "liuyao", "section": "lines"})
            assert result.structured_content == json.loads(
                _invoke(["schema", "liuyao", "--section", "lines"])
            )

    asyncio.run(verify())


def test_bad_mcp_arguments_do_not_trigger_random_cast(monkeypatch):
    from divicast.sixline import DivinatorySymbol

    called = []
    monkeypatch.setattr(DivinatorySymbol, "cast_random", lambda **kwargs: called.append(kwargs))
    random = {"time": {"at": "now"}, "casting": {"method": "random", "kind": "coins"}}

    async def verify():
        async with Client(create_server()) as client:
            for tool, params in [
                ("liuyao", {"request": {"time": {"at": "now"}, "lines": [7] * 6}}),
                ("liuyao", {"request": random, "lines": [7] * 6}),
                ("liuyao", {"request": {**random, "unexpected": True}}),
                ("liuyao", {"request": random, "full": True, "line": 1}),
                ("liuyao", {"request": {**random, "rules": {"day_rolLover": "00:00"}}}),
                (
                    "liuyao",
                    {
                        "request": {
                            "time": {"at": "now"},
                            "casting": {"method": "coin_counts", "values": [1] * 6},
                        }
                    },
                ),
                ("show", {"report": "/tmp/not-a-report"}),
                (
                    "bazi",
                    {
                        "request": {
                            "birth": {"at": "1990-08-15T14:00", "gender": "female"},
                            "query": {"target_at": "2026"},
                        }
                    },
                ),
            ]:
                res = await client.call_tool(tool, params, raise_on_error=False)
                assert res.is_error

    asyncio.run(verify())
    assert not called


def test_stdio_entry_point_and_asgi():
    from divination_chart_cli.asgi import app

    assert callable(app)

    async def verify():
        transport = StdioTransport(
            command=sys.executable, args=["-B", "-m", "divination_chart_cli.mcp_server"]
        )
        async with Client(transport) as client:
            assert {t.name for t in await client.list_tools()} == {"bazi", "liuyao", "show", "schema"}
            result = await client.call_tool(
                "liuyao",
                {
                    "request": {
                        "time": {"at": "2026-07-19T16:30"},
                        "casting": {
                            "method": "coin_counts",
                            "values": [3, 2, 1, 0, 3, 2],
                            "coin_side": "text",
                        },
                    }
                },
            )
            assert result.structured_content["line_values"] == [6, 7, 8, 9, 6, 7]

    asyncio.run(verify())


def test_mcp_preserves_random_draw_when_requested_line_is_static(monkeypatch):
    monkeypatch.setattr("divicast.sixline.casting.random.randrange", lambda n: 1)

    async def verify():
        async with Client(create_server()) as client:
            request = {
                "time": {"at": "now"},
                "casting": {"method": "random", "kind": "coins"},
                "yongshen": "transformed:1",
            }
            failed = await client.call_tool("liuyao", {"request": request}, raise_on_error=False)
            assert failed.is_error
            error = json.loads(failed.content[0].text)["error"]
            replay = error["replay"]
            assert "yongshen" not in replay
            assert replay["casting"] == {"method": "lines", "values": [7] * 6}
            assert replay["time"]["at"] != "now"
            result = await client.call_tool("liuyao", {"request": replay})
            assert result.structured_content["line_values"] == [7] * 6
            assert result.structured_content["calendar"]["cast_at"] == replay["time"]["at"]

    asyncio.run(verify())
