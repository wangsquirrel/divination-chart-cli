"""Exercise the optional adapter over the MCP protocol without a remote deployment."""

import asyncio
import json
import sys

import pytest

pytest.importorskip("fastmcp")
from fastmcp import Client
from fastmcp.client.transports import StdioTransport
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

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
                fresh = json.loads(_invoke([system, "--input", str(p)]))
                assert fresh.pop("replay") == request
                assert brief.structured_content == fresh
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


def test_stdio_validation_keeps_input_out_of_client_errors_and_server_logs(tmp_path):
    log = tmp_path / "stderr.log"
    birth = {"at": "1999-12-31T23:59", "timezone": "Asia/Shanghai"}
    private = ("1999-12-31", "Asia/Shanghai", "116.45", "female", "input_value", "private-method")

    async def verify():
        params = StdioServerParameters(
            command=sys.executable, args=["-B", "-m", "divination_chart_cli.mcp_server"]
        )
        with log.open("w") as stderr:
            async with (
                stdio_client(params, errlog=stderr) as (reader, writer),
                ClientSession(reader, writer) as client,
            ):
                await client.initialize()
                for name, request, field in [
                    ("bazi", {"birth": {**birth, "longitude": 116.45}}, "birth.gender"),
                    (
                        "bazi",
                        {"birth": {**birth, "gender": "female", "day_hour_basis": "apparent_solar"}},
                        "birth",
                    ),
                    (
                        "liuyao",
                        {"time": {"at": "now"}, "casting": {"method": "private-method"}},
                        "casting.method",
                    ),
                ]:
                    failed = await client.call_tool(name, {"request": request})
                    assert failed.isError
                    assert not any(value in failed.model_dump_json() for value in private)
                    assert json.loads(failed.content[0].text)["error"]["field"] == field

    asyncio.run(verify())
    assert not any(value in log.read_text() for value in private)


def test_mcp_schema_and_error_paths():
    async def verify():
        async with Client(create_server()) as client:
            request = {"birth": {"at": "1990-08-15T14:30", "gender": "male"}, "query": {"flow_year": 2027}}
            for option, path in [
                ("select", "period.months.start_at"),
                ("section", "period.months[0].start_at"),
            ]:
                args = {"request": request, option: [path] if option == "select" else path}
                failed = await client.call_tool("bazi", args, raise_on_error=False)
                assert failed.is_error
                error = json.loads(failed.content[0].text)["error"]
                assert error["code"] == "SECTION_NOT_FOUND" and error["field"] == path
                assert path.replace("start_at", "start.at") in error["hint"]
                assert "1990-08-15" not in failed.content[0].text
            for system, kind, path in [
                ("liuyao", "input", "time.month_day"),
                ("liuyao", "core", "calendar.kongwang"),
                ("bazi", "report", "luck.major_cycles.year_range"),
            ]:
                info = await client.call_tool("schema", {"system": system, "kind": kind, "section": path})
                assert len(info.structured_content["prefixItems"]) == 2
            failed = await client.call_tool(
                "bazi",
                {
                    "request": {
                        "birth": {"at": "1995-06-02T15:00", "gender": "male", "timezone": "America/New_York"},
                        "query": {"target_at": "2024-11-03T01:30"},
                    }
                },
                raise_on_error=False,
            )
            error = json.loads(failed.content[0].text)["error"]
            assert error["field"] == "query.target_at" and "偏移" in error["hint"]
            failed = await client.call_tool(
                "liuyao",
                {
                    "request": {
                        "time": {"month_day": ["卯", "甲辰", "乙丑"]},
                        "casting": {"method": "hexagram", "origin": "屯"},
                    }
                },
                raise_on_error=False,
            )
            assert json.loads(failed.content[0].text)["error"]["field"] == "time.month_day"

    asyncio.run(verify())


def test_mcp_chinese_section_and_mixed_replay_hint():
    async def verify():
        async with Client(create_server()) as client:
            request = {
                "birth": {"at": "1995-08-15T14:30", "gender": "male"},
                "query": {"include_analysis": True},
            }
            field = "heuristic_analysis.wuxing.items.木.score"
            report = (await client.call_tool("bazi", {"request": request, "full": True})).structured_content
            score = report["heuristic_analysis"]["wuxing"]["items"]["木"]["score"]
            for tool, args in [("bazi", {"request": request}), ("show", {"report": report})]:
                result = await client.call_tool(tool, {**args, "section": field})
                assert result.structured_content == {"path": field, "value": score}
            for full in (False, True):
                args = {"request": request, "select": ["replay", "natal.shensha"], "full": full}
                failed = await client.call_tool("bazi", args, raise_on_error=False)
                assert failed.is_error
                hint = json.loads(failed.content[0].text)["error"]["hint"]
                assert "replay" in hint and "request" in hint and "full=true" in hint
            core = (await client.call_tool("bazi", {"request": request})).structured_content
            args = {"request": core["replay"], "full": True, "select": ["natal.shensha"]}
            detail = await client.call_tool("bazi", args)
            assert detail.structured_content == {"natal": {"shensha": report["natal"]["shensha"]}}

    asyncio.run(verify())


def test_mcp_random_section_and_line_replay_without_another_draw():
    async def verify():
        async with Client(create_server()) as client:
            for time, kind, selection in [
                ({"at": "now", "timezone": "America/New_York"}, "coins", {"section": "origin.full_name"}),
                ({"month_day": ["卯", "丙辰"]}, "yarrow", {"line": 2}),
            ]:
                request = {
                    "casting": {"method": "random", "kind": kind},
                    "time": time,
                    "rules": {"day_rollover": "00:00"},
                    "yongshen": "origin:2",
                }
                first = await client.call_tool("liuyao", {"request": request, **selection})
                fragment = dict(first.structured_content)
                replay = fragment.pop("replay")
                assert replay["casting"]["method"] == "lines" and len(replay["casting"]["values"]) == 6
                assert replay["rules"]["day_rollover"] == "00:00"
                assert replay["yongshen"] == "origin:2"
                if "at" in time:
                    assert replay["time"]["at"] != "now"
                    assert replay["time"]["timezone"] == time["timezone"]
                else:
                    assert replay["time"] == time
                second = await client.call_tool("liuyao", {"request": replay, **selection})
                assert second.structured_content == fragment

    asyncio.run(verify())


def test_mcp_replay_followups_and_projection_match_cli():
    async def verify():
        async with Client(create_server()) as client:
            first = await client.call_tool(
                "bazi",
                {
                    "request": {
                        "birth": {"at": "1995-08-15T14:30", "gender": "male", "timezone": "Asia/Shanghai"},
                        "rules": {"minggua": None},
                        "query": {"target_at": "now", "cycle_count": 4},
                    }
                },
            )
            request = first.structured_content["replay"]
            assert request["query"]["target_at"] != "now"
            assert (
                await client.call_tool("bazi", {"request": request})
            ).structured_content == first.structured_content
            args = {"request": request, "query": {"flow_years": [2028, 2027, 2027]}}
            response = await client.call_tool("bazi", args)
            cli_args = ["bazi", "--from-replay", json.dumps(request), "--flow-years", "2027-2028"]
            assert response.structured_content == json.loads(_invoke(cli_args.copy()))
            assert response.structured_content["replay"]["query"] == {"flow_years": [2027, 2028]}
            paths = ["replay", "periods.annual.year", "periods.segments.major_cycle.pillar.ganzhi"]
            subset = await client.call_tool("bazi", {**args, "select": paths})
            assert subset.structured_content == json.loads(_invoke([*cli_args, "--select", *paths]))
            assert subset.structured_content["replay"] == response.structured_content["replay"]
            for invalid in [
                {"select": []},
                {"select": paths, "section": "birth"},
                {"query": {"flow_years": [True]}},
            ]:
                assert (await client.call_tool("bazi", {**args, **invalid}, raise_on_error=False)).is_error
            for query, code in [
                ({"flow_year": 2026, "flow_years": [2027]}, "CONFLICTING_ARGUMENTS"),
                ({"relations_through": "flow_year"}, "MISSING_ARGUMENT"),
                (
                    {"flow_year": 2027, "flow_years": [2028], "relations_through": "flow_year"},
                    "CONFLICTING_ARGUMENTS",
                ),
                ({"flow_years": [0], "relations_through": "flow_year"}, "INVALID_ARGUMENT"),
            ]:
                for invalid in [
                    {"request": {**request, "query": query}},
                    {"request": request, "query": query},
                ]:
                    failed = await client.call_tool("bazi", invalid, raise_on_error=False)
                    assert failed.is_error and json.loads(failed.content[0].text)["error"]["code"] == code

            cast = await client.call_tool(
                "liuyao",
                {
                    "request": {
                        "time": {"month_day": ["卯", "丙辰"]},
                        "casting": {"method": "hexagram", "origin": "遁", "variant": "同人"},
                    }
                },
            )
            follow = {"request": cast.structured_content["replay"], "yongshen": "hidden:2"}
            for tool, arguments, path in [
                ("bazi", args, "replay.birth"),
                ("liuyao", follow, "replay.casting"),
            ]:
                for selection in [{"select": [path]}, {"section": path}]:
                    failed = await client.call_tool(tool, {**arguments, **selection}, raise_on_error=False)
                    assert failed.is_error
                    error = json.loads(failed.content[0].text)["error"]
                    assert error["code"] == "INVALID_PATH" and error["field"] == path
            full = (await client.call_tool("liuyao", {**follow, "full": True})).structured_content
            paths = ["yongshen.selected", "lines.origin.fushen.ganzhi", "relations.pairs"]
            for tool, arguments in [("liuyao", follow), ("show", {"report": full})]:
                selected = await client.call_tool(tool, {**arguments, "select": paths, "full": True})
                assert selected.structured_content["yongshen"]["selected"]["position"] == 2
                assert selected.structured_content["lines"][1]["origin"]["fushen"]["ganzhi"] == "甲寅"
                assert selected.structured_content["relations"]["pairs"] == full["relations"]["pairs"]

    asyncio.run(verify())
