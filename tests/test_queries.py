"""Compare projections with the actual single-year results, including transfer instants."""

import json

import pytest
from divicast.birth_chart import BirthChart
from jsonschema import Draft202012Validator

from divination_chart_cli.cli import _invoke
from divination_chart_cli.schema import describe
from divination_chart_cli.views import QueryError

BASE = "bazi --birth 1990-08-15T14:30 --gender male --timezone Asia/Shanghai"
CAST = "liuyao --month-day 卯 丙辰 --origin 遁 --variant 同人"


def call(cmd):
    return json.loads(_invoke(cmd.split()))


def test_year_ranges_use_one_chart_and_preserve_every_segment(monkeypatch):
    builds = []
    factory = BirthChart.from_local_time

    def counted(*args, **kwargs):
        builds.append(args[0])
        return factory(*args, **kwargs)

    years = [2011, 2012, 2013, 2014, 2015, 2017, *range(2019, 2027), *range(2028, 2036)]
    with monkeypatch.context() as patch:
        patch.setattr(BirthChart, "from_local_time", counted)
        batch = call(BASE + " --flow-years 2028-2035 2011-2015 2017 2019-2026 2012 2028")
    assert len(builds) == 1
    assert batch["replay"]["query"] == {"flow_years": years}
    assert "period" not in batch and "periods" in batch["meta"]["available_sections"]
    assert "periods.months" in batch["meta"]["additional_details"]
    assert len(batch["periods"]) == len(years)
    for year, item in zip(years, batch["periods"], strict=True):
        single = call(f"{BASE} --flow-year {year}")
        assert batch["natal"] == single["natal"]
        assert item == {key: value for key, value in single["period"].items() if key != "months"}
    segments = batch["periods"][years.index(2028)]["segments"]
    assert [s["major_cycle"]["pillar"]["ganzhi"] for s in segments] == ["丁亥", "戊子"]
    assert segments[0]["end_at"] == segments[1]["start_at"] == "2028-07-06T04:26:00+08:00"
    assert batch == json.loads(_invoke(["bazi", "--from-replay", json.dumps(batch["replay"])]))
    Draft202012Validator(describe("bazi", "core", full=True)).validate(batch)


def test_year_and_query_replacement():
    cmd = BASE + " --cycles 4 --at 2027-01-08T10:30 --flow-years 2027 --analysis"
    data = call(cmd)
    assert data["flow"]["flow_year"] == 2026
    assert data["periods"][0]["annual"]["year"] == 2027
    assert "heuristic_analysis" in data and len(data["luck"]["major_cycles"]) == 4
    payload = json.dumps(data["replay"])
    detail = json.loads(_invoke(["bazi", "--from-replay", payload, "--flow-year", "2027"]))
    assert set(detail) == {"meta", "replay", "birth", "rules", "natal", "period"}
    assert len(detail["period"]["months"]) == 12
    comparison = json.loads(
        _invoke(["bazi", "--from-replay", json.dumps(detail["replay"]), "--flow-years", "2028-2029"])
    )
    assert comparison["replay"]["query"] == {"flow_years": [2028, 2029]}
    assert "period" not in comparison


@pytest.mark.parametrize(
    "args",
    [
        "--flow-years 2031-2030",
        "--flow-years 1-999999999999",
        "--flow-years 2024.5",
        "--flow-years 2027 1988",
        "--flow-years 2027 --flow-year 2028",
        "--flow-years 0",
        "--flow-years 2028 --full",
        "--flow-years 9999",
    ],
)
def test_bad_years_do_not_produce_partial_results(args):
    with pytest.raises(ValueError):
        call(f"{BASE} {args}")


def test_multi_year_is_a_query_not_a_single_report(tmp_path):
    path = tmp_path / "chart.json"
    with pytest.raises(QueryError, match="多流年"):
        call(f"{BASE} --flow-years 2027-2028 --save {path}")
    assert not path.exists()
    result = call(BASE + " --flow-years 2027 --full --select periods")
    assert result == {"periods": [call(BASE + " --flow-year 2027 --full")["period"]]}


def test_select_multiple_fields_including_nested_arrays():
    cmd = BASE + " --flow-years 2027 2028"
    actual = call(
        cmd
        + " --select periods.annual.year periods.annual.pillar.ganzhi periods.segments.major_cycle.pillar.ganzhi"
    )
    assert actual == {
        "periods": [
            {
                "annual": {"year": 2027, "pillar": {"ganzhi": "丁未"}},
                "segments": [{"major_cycle": {"pillar": {"ganzhi": "丁亥"}}}],
            },
            {
                "annual": {"year": 2028, "pillar": {"ganzhi": "戊申"}},
                "segments": [
                    {"major_cycle": {"pillar": {"ganzhi": "丁亥"}}},
                    {"major_cycle": {"pillar": {"ganzhi": "戊子"}}},
                ],
            },
        ]
    }
    assert call(cmd + " --section periods[1].annual.pillar.ganzhi") == "戊申"
    with pytest.raises(QueryError) as error:
        call(cmd + " --select periods.months")
    assert "--full" in error.value.hint
    months = call(cmd + " --full --select periods.months.pillar.ganzhi")
    assert [len(p["months"]) for p in months["periods"]] == [12, 12]


def test_core_and_full_selections_do_not_change_the_saved_file(tmp_path):
    path = tmp_path / "s.json"
    selected = call(f"{BASE} --flow-year 2026 --select period.annual period.segments --save {path}")
    report = json.loads(path.read_text())
    assert len(report["period"]["months"]) == 12 and "replay" not in report
    assert set(selected) == {"period"}
    assert set(selected["period"]) == {"annual", "segments"}
    assert set(selected["period"]["annual"]["pillar"]) == {"ganzhi", "ten_god"}
    assert selected == call(f"show {path} --select period.annual period.segments")
    assert call(f"show {path} --full --select period.annual") == {
        "period": {"annual": report["period"]["annual"]}
    }
    for paths in ("natal.pillars.month natal.pillars", "natal.pillars natal.pillars.month"):
        assert call(f"show {path} --select {paths}") == {"natal": {"pillars": call(BASE)["natal"]["pillars"]}}
    assert call(f"show {path} --section period.annual") == report["period"]["annual"]


def test_null_and_empty_values_keep_their_positions():
    partial = call(CAST + " --select lines.position lines.origin.fushen.ganzhi calendar.year")
    assert partial["calendar"] == {"year": None}
    lines = partial["lines"]
    assert [x["position"] for x in lines] == list(range(1, 7))
    assert lines[0]["origin"]["fushen"] == {"ganzhi": "甲子"}
    assert lines[1]["origin"]["fushen"] == {"ganzhi": "甲寅"}
    assert all(row["origin"]["fushen"] is None for row in lines[2:])
    assert call("liuyao --month-day 卯 丙辰 --origin 乾 --select changes.position") == {"changes": []}
    assert call(BASE + " --at 1988-01-01T10:00 --select flow.major_cycle.pillar") == {
        "flow": {"major_cycle": None}
    }


@pytest.mark.parametrize(
    "cmd,code",
    [
        (BASE + " --select natal.unknown", "SECTION_NOT_FOUND"),
        (BASE + " --select flow.target_at", "SECTION_NOT_REQUESTED"),
        (BASE + " --select natal.shensha", "SECTION_NOT_FOUND"),
        (BASE + " --select natal --section birth", "CONFLICTING_ARGUMENTS"),
        (CAST + " --select lines[1].position", "INVALID_PATH"),
        (CAST + " --select lines.*", "INVALID_PATH"),
        (CAST + " --select lines.position --line 1", "CONFLICTING_ARGUMENTS"),
        ("liuyao --month-day 卯 丙辰 --origin 乾 --select changes.not_a_field", "SECTION_NOT_FOUND"),
    ],
)
def test_invalid_paths_are_not_silently_ignored(cmd, code):
    with pytest.raises(QueryError) as error:
        call(cmd)
    assert error.value.code == code


@pytest.mark.parametrize(
    "cmd,bad,valid",
    [
        (BASE + " --flow-year 2027 --select", "period.months.start_at", "period.months.start.at"),
        (BASE + " --flow-year 2027 --section", "period.months[2].end_at", "period.months[2].end.at"),
        (BASE + " --flow-year 2027 --select", "period.segments.start.at", "period.segments.start_at"),
        (BASE + " --flow-years 2027 2028 --full --select", "periods.months.end_at", "periods.months.end.at"),
        (CAST + " --select", "lines.origin.ganzh", "lines.origin.ganzhi"),
        ("liuyao --month-day 卯 丙辰 --origin 乾 --select", "changes.postion", "changes.position"),
        ("schema bazi --kind report --section", "period.months.start_at", "period.months.start.at"),
    ],
)
def test_field_hints_preserve_the_requested_path(cmd, bad, valid):
    with pytest.raises(QueryError) as error:
        call(f"{cmd} {bad}")
    assert error.value.code == "SECTION_NOT_FOUND"
    assert error.value.field == bad
    assert valid in error.value.hint
    assert call(f"{cmd} {valid}") is not None


def test_missing_field_lists_names_without_data_or_guessed_results(tmp_path):
    saved = tmp_path / "report.json"
    call(f"{BASE} --flow-year 2027 --save {saved}")
    for cmd in (BASE + " --flow-year 2027", f"show {saved}"):
        with pytest.raises(QueryError) as error:
            call(cmd + " --select period.months.relations")
        hint = error.value.hint
        assert "period.months" in hint and "pillar" in hint
        assert "1990" not in hint and "Asia/Shanghai" not in hint
        with pytest.raises(QueryError) as error:
            call(cmd + " --select natal.shensha")
        assert "--full --select" in error.value.hint


def test_multi_year_detail_hint_explains_both_view_and_field():
    with pytest.raises(QueryError) as error:
        call(BASE + " --flow-years 2027 2028 --select periods.months.start_at")
    assert "--full --select" in error.value.hint
    assert "periods.months.start.at" in error.value.hint


@pytest.mark.parametrize(
    "cmd,paths",
    [
        (BASE, "replay natal.shensha"),
        (BASE + " --flow-years 2027 2028", "periods.months.start.at replay"),
        (CAST, "relations.pairs replay"),
    ],
)
def test_mixed_replay_and_details_hint_gives_a_working_two_step_query(cmd, paths):
    for mode in ("--select", "--full --select"):
        with pytest.raises(QueryError) as error:
            call(f"{cmd} {mode} {paths}")
        assert error.value.code == "SECTION_NOT_FOUND"
        hint = error.value.hint
        assert "--section replay" in hint and "--from-replay - --full --select" in hint
        assert "request" in hint and "full=true" in hint
    payload = call(f"{cmd} --section replay")
    detail = next(p for p in paths.split() if p != "replay")
    result = _invoke([cmd.split()[0], "--from-replay", json.dumps(payload), "--full", "--select", detail])
    assert json.loads(result) == call(f"{cmd} --full --select {detail}")


def test_mixed_replay_preserves_the_nested_correction():
    with pytest.raises(QueryError) as error:
        call(BASE + " --flow-years 2027 2028 --select replay periods.months.start_at")
    assert "--from-replay" in error.value.hint and "periods.months.start.at" in error.value.hint


def test_random_detail_hint_reuses_the_draw(monkeypatch):
    with pytest.raises(QueryError) as error:
        call("liuyao --at now --random coins --select replay relations.pairs")
    assert "error.replay" in error.value.hint and "--section replay" not in error.value.hint
    payload = error.value.replay
    assert payload["casting"]["method"] == "lines"
    monkeypatch.setattr("divicast.sixline.DivinatorySymbol.cast_random", lambda **kw: pytest.fail("redraw"))
    args = ["liuyao", "--from-replay", json.dumps(payload), "--full", "--select"]
    result = json.loads(_invoke([*args, "relations.pairs", "line_values", "calendar.cast_at"]))
    assert result["line_values"] == payload["casting"]["values"]
    assert result["calendar"]["cast_at"] == payload["time"]["at"]
    assert len(result["relations"]["pairs"]) == 15


def test_chinese_section_keys_match_selection_and_saved_data(tmp_path):
    path = tmp_path / "chart.json"
    cmd = BASE + " --analysis"
    data = call(f"{cmd} --save {path}")
    for field in (
        "wuxing.items.木",
        "wuxing.items.金.score",
        "ten_god.scores.比肩",
        "ten_god.family_scores.印星",
    ):
        key = "heuristic_analysis." + field
        expected = data
        selected = call(f"{cmd} --select {key}")
        for part in key.split("."):
            expected, selected = expected[part], selected[part]
        assert call(f"{cmd} --section {key}") == call(f"show {path} --section {key}") == selected == expected


@pytest.mark.parametrize(
    "path", ["_private", "木.__class__", "木.", "木..金", "木[-1]", "木[0][1]", "木[123456789]"]
)
def test_section_rejects_invalid_paths_even_after_a_chinese_key(path):
    with pytest.raises(QueryError) as error:
        call(f"{BASE} --analysis --section heuristic_analysis.wuxing.items.{path}")
    assert error.value.code == "INVALID_PATH"


@pytest.mark.parametrize("mode", ["--select", "--full --select"])
def test_multi_year_schema_fallback_preserves_plural_path(mode):
    # Before the first major cycle, the actual value is null and the schema supplies the field names.
    cmd = f"{BASE} --flow-years 1991 {mode} periods.segments.major_cycle"
    assert call(cmd + ".start_at")["periods"][0]["segments"][0]["major_cycle"] is None
    with pytest.raises(QueryError) as error:
        call(cmd + ".stat_at")
    assert error.value.field == "periods.segments.major_cycle.stat_at"
    assert "periods.segments.major_cycle.start_at" in error.value.hint
