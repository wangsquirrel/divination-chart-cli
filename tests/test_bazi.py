import json
from datetime import datetime

import pytest
from divicast.birth_chart import BirthChart, Gender
from jsonschema import Draft202012Validator

from divination_chart_cli.cli import _invoke
from divination_chart_cli.schema import describe

BASE = "bazi --birth 1990-08-15T14:00 --gender male"
CORE = Draft202012Validator(describe("bazi", full=True))


def chart(options=""):
    return json.loads(_invoke((BASE + " " + options).split()))


def test_natal_only_and_explicit_heuristics():
    data = chart()
    CORE.validate(data)
    assert set(data) == {"meta", "replay", "birth", "rules", "natal"}
    assert data["replay"] == {"birth": {"at": "1990-08-15T14:00", "gender": "male"}}
    assert data["natal"]["pillars"]["month"]["ganzhi"] == "甲申"
    assert data["natal"]["day_master"] == "壬"
    assert data["rules"]["day_rollover"] == "00:00"
    full = chart("--full")
    assert full == BirthChart.from_normalized_time(datetime(1990, 8, 15, 14), Gender.Male).report().to_dict()
    assert "heuristic_analysis" not in full
    assert "natal.shensha" in data["meta"]["additional_details"]
    assert chart("--analysis --section heuristic_analysis.geju.basis")
    assert chart("--section natal.shensha") == full["natal"]["shensha"]


def test_shanghai_summer_time_changes_luck_boundary_even_when_pillars_match():
    # The same digits denote two different times. Shanghai observed UTC+9 in August 1990.
    normalized = chart("--cycles 2 --at 2008-07-03T16:56:00")
    local = chart("--timezone Asia/Shanghai --cycles 2 --at 2008-07-03T16:56:00")
    assert local["birth"]["at"] == "1990-08-15T14:00:00+09:00"
    assert local["birth"]["time_context"]["calendar_at"] == "1990-08-15T13:00:00+08:00"
    assert local["natal"]["pillars"] == normalized["natal"]["pillars"]
    assert normalized["luck"]["start"]["start_at"] == "1998-07-03T16:56:00"
    assert local["luck"]["start"]["start_at"] == "1998-07-08T15:56:00+08:00"
    assert normalized["flow"]["major_cycle"]["pillar"]["ganzhi"] == "丙戌"
    assert local["flow"]["major_cycle"]["pillar"]["ganzhi"] == "乙酉"
    after = chart("--timezone Asia/Shanghai --at 2008-07-08T15:56:00")
    assert after["flow"]["major_cycle"]["pillar"]["ganzhi"] == "丙戌"


def test_independent_flow_and_period_selection():
    before = chart("--at 2008-07-03T16:55:59")
    after = chart("--at 2008-07-03T16:56:00")
    assert before["flow"]["major_cycle"]["pillar"]["ganzhi"] == "乙酉"
    assert after["flow"]["major_cycle"]["pillar"]["ganzhi"] == "丙戌"
    assert "luck" not in before and "period" not in before
    assert chart("--at 2026-01-15T12:00")["flow"]["flow_year"] == 2025
    result = chart(
        "--at 2026-07-19T16:00 --cycles 3 --flow-year 2008 --relations-through flow_hour --analysis"
    )
    CORE.validate(result)
    assert len(result["period"]["segments"]) == 2
    assert len(result["period"]["months"]) == 12
    assert len(result["luck"]["major_cycles"]) == 3
    assert result["flow"]["relations"]["through"] == "flow_hour"
    assert result["flow"]["flow_year"] == 2026
    assert result["period"]["annual"]["year"] == 2008
    assert chart("--at 1989-07-01T00:00")["flow"]["major_cycle"] is None


def test_january_transfer_within_same_flow_year_and_month():
    args = ["bazi", "--birth", "1995-08-15T14:30", "--gender", "male", "--timezone", "Asia/Shanghai"]
    before = json.loads(_invoke([*args, "--at", "2028-01-18T19:01:59", "--flow-year", "2027"]))
    at_transfer = json.loads(_invoke([*args, "--at", "2028-01-18T19:02:00", "--flow-year", "2028"]))

    for flow, cycle in [(before["flow"], "辛巳"), (at_transfer["flow"], "庚辰")]:
        assert flow["flow_year"] == 2027
        assert flow["pillars"]["year"]["ganzhi"] == "丁未"
        assert flow["pillars"]["month"]["ganzhi"] == "癸丑"
        assert flow["major_cycle"]["pillar"]["ganzhi"] == cycle

    first, second = before["period"]["segments"]
    boundary = "2028-01-18T19:02:00+08:00"
    assert first["end_at"] == second["start_at"] == boundary
    assert first["major_cycle"] == before["flow"]["major_cycle"]
    assert second["major_cycle"] == at_transfer["flow"]["major_cycle"]
    last_month = before["period"]["months"][-1]
    assert last_month["pillar"]["ganzhi"] == "癸丑"
    start = datetime.fromisoformat(last_month["start"]["at"])
    end = datetime.fromisoformat(last_month["end"]["at"])
    assert start < datetime.fromisoformat(boundary) < end
    (next_segment,) = at_transfer["period"]["segments"]
    assert second["end_at"] == next_segment["start_at"] == last_month["end"]["at"]
    assert next_segment["major_cycle"] == second["major_cycle"]


def test_rule_choices_and_disabled_options():
    args = (
        "--minggong off --minggua off --taiyuan before_300_days --tianyi geng_yin_wu "
        "--season earth_last_18_days --life-stage five_elements --day-rollover 23:00 "
        "--minor-fortune fixed_start --month-commander san_ming_tong_hui "
        "--sanqi consecutive_forward --luck-start-method lunar_minutes"
    )
    full = chart(args + " --full")
    assert full["rules"]["minggua"] is full["natal"]["minggong"] is None
    assert full["rules"]["month_commander"] == "san_ming_tong_hui"
    assert full["rules"]["minor_fortune"] == "fixed_start"
    CORE.validate(chart(args))


def test_local_instants_and_dst():
    opts = "--timezone America/New_York --at 2026-07-19T00:00"
    assert chart(opts)["flow"]["target_at"].endswith("-04:00")

    def local(fold):
        return json.loads(
            _invoke(("bazi --birth 2024-11-03T01:30 --gender female " + opts + " " + fold).split())
        )

    with pytest.raises(ValueError):
        local("")
    assert (
        local("--fold 0")["birth"]["time_context"]["instant_utc"]
        != local("--fold 1")["birth"]["time_context"]["instant_utc"]
    )
    with pytest.raises(ValueError):
        chart("--at 2026-07-19T00:00:00+08:00")
    with pytest.raises(ValueError):
        chart("--day-hour-basis apparent_solar")
    with pytest.raises(ValueError):
        chart("--cycles 0")


def test_optional_solar_time():
    pytest.importorskip("astronomy")
    data = chart("--timezone Asia/Shanghai --day-hour-basis apparent_solar --longitude 87.62")
    assert data["birth"]["time_context"]["day_hour_basis"] == "apparent_solar"
