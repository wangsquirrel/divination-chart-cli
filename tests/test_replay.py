"""A replay is a plain deterministic request, independent of the previous process."""

import json
from io import StringIO

import pytest
from jsonschema import Draft202012Validator

from divination_chart_cli.cli import _invoke
from divination_chart_cli.schema import describe
from divination_chart_cli.views import QueryError

BAZI = "bazi --birth 1995-08-15T14:30 --gender male --timezone Asia/Shanghai"


def replay(system, payload, extra=""):
    args = [system, "--from-replay", json.dumps(payload, ensure_ascii=False), *extra.split()]
    return json.loads(_invoke(args))


@pytest.mark.parametrize(
    "cmd",
    [
        BAZI + " --at now --cycles 3 --flow-year 2027 --analysis",
        BAZI + " --at 2027-02-01T01:12 --relations-through flow_day --minggua off --day-rollover 23:00",
        "bazi --birth 2024-11-03T01:30 --gender female --timezone America/New_York --fold 0 --at now",
        "bazi --birth 2024-11-03T01:30 --gender female --timezone America/New_York --fold 1 --at 2025-11-02T01:30-05:00",
        "bazi --birth 1990-08-15T14:00 --gender male --at now --cycles 2",
        "liuyao --month-day 卯 丙辰 --origin 遁 --variant 同人 --yongshen hidden:2",
        "liuyao --at 2026-05-18T23:25 --timezone Asia/Shanghai --coin-counts 1 3 2 0 2 1 --coin-side back",
        "liuyao --at 2026-05-18T23:25 --pillars 甲子 丁卯 丙辰 庚子 --lines 7 9 8 6 8 7 --yongshen transformed:2",
        "liuyao --at 2026-05-18T23:25 --numbers 4 7 --add-hour --day-rollover 00:00",
        "liuyao --at now --time-method meihua",
        "liuyao --at now --time-method gregorian --timezone Asia/Shanghai",
    ],
)
def test_repeated_replay_is_stable(cmd, monkeypatch):
    system = cmd.split()[0]
    original = json.loads(_invoke(cmd.split()))
    payload = original["replay"]
    assert not ({"system", "meta", "replay"} & payload.keys())
    assert '"now"' not in json.dumps(payload)
    Draft202012Validator(describe(system, "core", full=True)).validate(original)
    Draft202012Validator(describe(system, "input", full=True)).validate(payload)
    assert replay(system, payload) == original
    monkeypatch.setattr("sys.stdin", StringIO(json.dumps(payload)))
    assert json.loads(_invoke([system, "--input", "-"])) == original


@pytest.mark.parametrize(
    "cmd,path,value,partial",
    [
        (
            (
                "bazi --birth 1995-08-15T23:30 --gender male --timezone Asia/Shanghai "
                "--day-rollover 23:00 --flow-years 2027-2028"
            ),
            "natal.pillars.day.ganzhi",
            "己卯",
            "replay.birth",
        ),
        (
            "liuyao --at 2026-09-16T23:00 --origin 乾 --day-rollover 00:00",
            "calendar.day",
            "癸巳",
            "replay.time replay.casting",
        ),
    ],
)
def test_projected_replay_keeps_rules_and_query(cmd, path, value, partial):
    system, *args = cmd.split()
    original = json.loads(_invoke([system, *args]))
    selected = json.loads(_invoke([system, *args, "--select", "replay", path]))
    payload = selected["replay"]
    assert payload == original["replay"] == json.loads(_invoke([system, *args, "--section", "replay"]))
    assert replay(system, payload) == original
    assert replay(system, payload, f"--section {path}") == value
    for paths in (partial, f"replay {partial}", f"{partial} replay"):
        with pytest.raises(QueryError) as exc:
            _invoke([system, *args, "--select", path, *paths.split()])
        assert exc.value.code == "INVALID_PATH"
        assert exc.value.field == partial.split()[0]
        assert "--select replay" in exc.value.hint


def test_replay_omits_defaults_but_keeps_explicit_null_and_replaces_query():
    cmd = BAZI + " --minggua off --minggong off --month-commander off --day-rollover 00:00"
    data = json.loads(
        _invoke((cmd + " --cycles 8 --at now --analysis --relations-through flow_month").split())
    )
    payload = data["replay"]
    assert payload["rules"] == {"minggua": None, "minggong": None}
    assert payload["query"] == {
        "cycle_count": 8,
        "target_at": data["flow"]["target_at"],
        "include_analysis": True,
    }
    assert replay("bazi", payload, "--section flow.target_at") == data["flow"]["target_at"]
    new = replay("bazi", payload, "--flow-year 2032")
    assert new["replay"]["query"] == {"flow_year": 2032}
    assert new["rules"] == data["rules"]
    assert not ({"flow", "luck", "heuristic_analysis"} & new.keys())
    assert replay("bazi", new["replay"], "--full") == json.loads(
        _invoke((cmd + " --flow-year 2032 --full").split())
    )


def test_solar_time_replay_keeps_longitude_and_resolution():
    pytest.importorskip("astronomy")
    data = json.loads(
        _invoke((BAZI + " --longitude 104.06 --day-hour-basis apparent_solar --at now").split())
    )
    assert data["replay"]["birth"]["longitude"] == 104.06
    assert replay("bazi", data["replay"]) == data


@pytest.mark.parametrize("kind", ["coins", "yarrow"])
@pytest.mark.parametrize(
    "selection", ["", "--section origin.full_name", "--line 3", "--select lines.position origin"]
)
def test_random_draw_only_once_and_no_default_storage(tmp_path, monkeypatch, kind, selection):
    monkeypatch.chdir(tmp_path)
    data = json.loads(_invoke(f"liuyao --at now --random {kind} --day-rollover 00:00 {selection}".split()))
    payload = data.pop("replay")
    assert payload["casting"]["method"] == "lines"
    assert len(payload["casting"]["values"]) == 6
    assert payload["time"]["at"] != "now"
    assert payload["rules"] == {"day_rollover": "00:00"}

    def forbid(*args, **kwargs):
        raise AssertionError("replay must not draw again")

    monkeypatch.setattr("divicast.sixline.casting.random.randrange", forbid)
    repeated = replay("liuyao", payload)
    assert repeated["replay"] == payload
    assert repeated["calendar"]["cast_at"] == payload["time"]["at"]
    if selection.startswith("--section"):
        assert data == {"path": "origin.full_name", "value": repeated["origin"]["full_name"]}
    elif selection:
        assert replay("liuyao", payload, selection) == data
    else:
        assert data["line_values"] == repeated["line_values"]
        assert data["lines"] == repeated["lines"] and data["changes"] == repeated["changes"]
    assert list(tmp_path.iterdir()) == []


def test_yongshen_can_change_without_losing_the_original_method():
    data = json.loads(
        _invoke(
            [
                "liuyao",
                "--month-day",
                "卯",
                "丙辰",
                "--origin",
                "遁",
                "--variant",
                "同人",
                "--yongshen",
                "hidden:2",
            ]
        )
    )
    changed = replay("liuyao", data["replay"], "--yongshen transformed:1")
    assert changed["replay"] == {**data["replay"], "yongshen": "transformed:1"}
    assert changed["yongshen"]["selected"]["source"] == "化爻"
    assert changed["calendar"] == data["calendar"] and changed["casting"] == data["casting"]


@pytest.mark.parametrize(
    "invalid",
    [
        '{"replay":{}}',
        '{"time":{"at":"now"},"casting":{"method":"lines","values":[7,9,8,6,8,7]}}',
        '{"time":{"at":"2026-01-01T00:00"},"casting":{"method":"random","kind":"coins"}}',
        '{"time":{},"time":{},"casting":{}}',
        "[]",
        "bad-json",
        "chart.json",
    ],
)
def test_replay_rejects_non_deterministic_or_non_request_values(invalid, monkeypatch):
    def forbid(*args, **kwargs):
        raise AssertionError("invalid request reached the factory")

    monkeypatch.setattr("divination_chart_cli.charts._cast", forbid)
    with pytest.raises(ValueError):
        _invoke(["liuyao", "--from-replay", invalid])


@pytest.mark.parametrize(
    "extra",
    [
        "--timezone UTC",
        "--birth 1995-01-01T00:00",
        "--gender female",
        "--day-rollover 23:00",
        "--longitude 90",
        "--input -",
        "--fold 1",
        "--luck-start-method lunar_minutes",
    ],
)
def test_bazi_replay_locks_birth_and_rules(extra):
    payload = json.loads(_invoke(BAZI.split()))["replay"]
    with pytest.raises(QueryError, match="--from-replay"):
        replay("bazi", payload, extra)


def test_wrong_system_changing_clock_and_overriding_cast_are_rejected():
    birth = json.loads(_invoke(BAZI.split()))["replay"]
    with pytest.raises(ValueError):
        replay("liuyao", birth)
    with pytest.raises(QueryError, match="now"):
        replay("bazi", {**birth, "query": {"target_at": "now"}})
    cast = json.loads(_invoke(["liuyao", "--month-day", "卯", "丙辰", "--origin", "遁"]))["replay"]
    with pytest.raises(ValueError):
        replay("bazi", cast)
    for flag in ("--at now", "--random coins", "--origin 乾", "--day-rollover 00:00"):
        with pytest.raises(QueryError):
            replay("liuyao", cast, flag)
