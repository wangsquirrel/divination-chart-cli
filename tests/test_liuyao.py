"""Public factories, detail selection and CLI/JSON parity for six-line casts."""

import json
from datetime import datetime

import pytest
from divicast.sixline import DivinatorySymbol, MonthDay, SixLineReport
from jsonschema import Draft202012Validator

from divination_chart_cli.cli import _invoke
from divination_chart_cli.schema import describe

AT = "--at 2026-07-19T16:30"
RECORD = "--month-day 卯 丙辰"
CORE = Draft202012Validator(describe("liuyao", full=True))
REPORT = Draft202012Validator(SixLineReport.json_schema())


def cast(args):
    return json.loads(_invoke(["liuyao", *args.split()]))


@pytest.mark.parametrize(
    "params,source",
    [
        ("--lines 6 7 8 9 6 7", "line_values"),
        ("--coin-counts 3 2 1 0 3 2 --coin-side text", "coin_counts"),
        ("--coin-counts 0 1 2 3 0 1 --coin-side back", "coin_counts"),
        ("--origin 未济 --moving 5 1 4", "hexagram"),
        ("--origin 火水未济 --variant 风泽中孚", "hexagrams"),
    ],
)
def test_lines_come_from_the_declared_method(params, source):
    full = cast(f"{AT} {params} --full")
    core = cast(f"{AT} {params}")
    REPORT.validate(full)
    CORE.validate(core)
    assert full["casting"]["input_format"] == source
    assert core["line_values"] == [6, 7, 8, 9, 6, 7] == full["line_values"]
    assert core["moving_positions"] == [1, 4, 5]
    assert core["lines"][1]["variant"]["source"] == "之卦静爻同位"
    assert [c["position"] for c in core["changes"]] == core["moving_positions"]
    assert "relations.pairs" in core["meta"]["additional_details"]
    assert "pairs" not in core["relations"] and len(full["relations"]["pairs"]) == 15


def test_face_counts_zero_and_three_are_opposites():
    for side, name in [("text", "坤为地"), ("back", "乾为天")]:
        assert cast(f"{AT} --coin-counts 3 3 3 3 3 3 --coin-side {side}")["origin"]["full_name"] == name


@pytest.mark.parametrize(
    "args,source",
    [
        ("--random coins", "random_three_coins"),
        ("--random yarrow", "random_yarrow"),
        ("--numbers 3 5", "numbers"),
        ("--numbers 3 5 12", "numbers"),
        ("--numbers 3 5 --add-hour", "numbers"),
        ("--time-method meihua", "meihua_time"),
        ("--time-method gregorian", "gregorian_time"),
        ("--origin 乾", "hexagram"),
    ],
)
def test_other_casts(args, source):
    data = cast(f"{AT} {args}")
    CORE.validate(data)
    assert data["casting"]["input_format"] == source
    assert ("meihua" in data) == (source == "meihua_time")
    assert sum(x["is_changed"] for x in data["lines"]) == len(data["changes"])
    if args == "--origin 乾":
        assert data["changes"] == [] and not data["moving_positions"]


@pytest.mark.parametrize(
    "selector,source",
    [("origin:1", "本爻"), ("hidden:2", "伏神"), ("transformed:1", "化爻"), ("element:木", None)],
)
def test_partial_date_does_not_make_up_birth_or_hour(selector, source):
    c = DivinatorySymbol.from_hexagrams("遁", "同人", month_day=MonthDay("卯", "丙辰"))
    data = cast(f"{RECORD} --origin 遁 --variant 同人 --yongshen {selector}")
    CORE.validate(data)
    assert data["calendar"]["pillar_source"] == "month_day"
    assert data["calendar"]["cast_at"] is data["calendar"]["hour"] is None
    assert data["lines"][1]["origin"]["fushen"]["ganzhi"] == "甲寅"
    if source:
        assert data["yongshen"]["selected"]["source"] == source
    else:
        assert data["yongshen"]["selected"] is None
    assert cast(f"{RECORD} --origin 遁 --variant 同人 --full") == c.report().to_dict()


def test_explicit_time_and_rules():
    chart = DivinatorySymbol.from_coin_counts(
        [3, 2, 1, 0, 3, 2], coin_side="text", now=datetime(2026, 7, 19, 16, 30)
    )
    assert cast(f"{AT} --coin-counts 3 2 1 0 3 2 --coin-side text --full") == chart.report().to_dict()
    result = cast(
        "--at 2026-09-16T23:00 --origin 乾 --day-rollover 00:00 --tianyi geng_chou_wei --yangren after_lu --earth-growth fire"
    )
    assert result["calendar"]["day"] == "癸巳"
    assert result["rules"] == {
        "day_rollover": "00:00",
        "tianyi": "geng_chou_wei",
        "yangren": "after_lu",
        "earth_growth": "fire",
    }
    assert cast("--at 2026-09-16T23:00 --origin 乾")["calendar"]["day"] == "甲午"
    provided = cast(f"{AT} --origin 乾 --pillars 甲子 丁卯 丙辰 庚子")
    assert provided["calendar"]["pillar_source"] == "provided"
    assert provided["calendar"]["solar_month"] is None


@pytest.mark.parametrize(
    "args",
    [
        "--origin 乾",
        f"{AT} --origin 乾 --moving 2 2",
        f"{AT} --origin 乾 --moving 1 --variant 姤",
        f"{AT} --lines 7 7 7 7 7 7 --coin-side back",
        f"{AT} --origin 乾 --yongshen transformed:2",
        f"{AT} --numbers 1 2 3 --add-hour",
        f"{AT} --numbers 0 3",
        f"{AT} --origin 乾 --add-hour",
        f"{AT} {RECORD} --origin 乾",
        f"{RECORD} --time-method meihua",
        f"{RECORD} --numbers 4 6 --add-hour",
        f"{AT} --coin-counts 0 0 4 3 1 2 --coin-side text",
        f"{AT} --li 7 7 7 7 7 7",
        f"{AT} --origin 乾 --yongshen hidden:1",
        f"{AT} --origin 乾 --variant 不存在",
    ],
)
def test_invalid_combinations(args):
    with pytest.raises(ValueError):
        cast(args)


def test_random_missing_transformation_keeps_cast(monkeypatch):
    monkeypatch.setattr("divicast.sixline.casting.random.randrange", lambda n: 1)
    with pytest.raises(ValueError, match="--lines 7 7 7 7 7 7"):
        cast(f"{AT} --random coins --yongshen transformed:1")


def test_random_clock_source():
    assert cast("--at now --random coins")["calendar"]["time_basis"] == "system_clock_utc8"
