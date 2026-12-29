"""Discover named paths from each published schema, independently of the query code."""

import json

import pytest
from divicast.birth_chart import BirthChartReport
from divicast.sixline import SixLineReport
from jsonschema import Draft202012Validator

from divination_chart_cli.cli import _invoke
from divination_chart_cli.schema import describe
from divination_chart_cli.views import QueryError


@pytest.mark.parametrize("system,model", [("bazi", BirthChartReport), ("liuyao", SixLineReport)])
def test_bundled_schema_matches_runtime_model_after_core_projection(system, model):
    describe(system, "core", full=True)
    assert describe(system, "report", full=True) == model.json_schema()


def paths_in(spec):
    def walk(node, path, parents):
        if path:
            yield ".".join(path)
        ref = node.get("$ref")
        if ref and ref not in parents:
            yield from walk(spec["$defs"][ref.rsplit("/", 1)[1]], path, parents | {ref})
        for key, child in node.get("properties", {}).items():
            yield from walk(child, (*path, key), parents)
        if isinstance(node.get("items"), dict):
            yield from walk(node["items"], path, parents)
        for child in node.get("anyOf", []):
            yield from walk(child, path, parents)
        for tag, target in node.get("discriminator", {}).get("mapping", {}).items():
            yield from walk({"$ref": target}, (*path, tag), parents)

    return set(walk(spec, (), set()))


@pytest.mark.parametrize("system", ["bazi", "liuyao"])
@pytest.mark.parametrize("kind", ["input", "core", "report"])
def test_every_public_path_supports_overview_and_full_schema(system, kind):
    spec = describe(system, kind, full=True)
    paths = paths_in(spec)
    assert paths.issuperset(spec["properties"])
    for path in sorted(paths):
        summary = describe(system, kind, path)
        assert summary["path"] == path
        Draft202012Validator.check_schema(describe(system, kind, path, full=True))


@pytest.mark.parametrize(
    "system,kind,path,types",
    [
        ("liuyao", "input", "time.month_day", ["string"] * 2),
        ("liuyao", "input", "time.pillars", ["string"] * 4),
        ("liuyao", "core", "calendar.kongwang", ["string"] * 2),
        ("liuyao", "report", "intervening_positions", ["integer"] * 2),
        ("bazi", "core", "natal.pillars.day.xun_void", ["string"] * 2),
        ("bazi", "report", "luck.major_cycles.age_range", ["integer"] * 2),
    ],
)
def test_fixed_tuple_preserves_arity_and_item_types(system, kind, path, types):
    summary = json.loads(_invoke(["schema", system, "--kind", kind, "--section", path]))
    assert summary["minItems"] == summary["maxItems"] == len(types)
    assert [item["type"] for item in summary["prefixItems"]] == types
    with pytest.raises(QueryError) as failure:
        describe(system, kind, path + ".invalid")
    assert failure.value.code == "SECTION_NOT_FOUND"


def test_descriptions_match_the_selected_view():
    path = "flow.major_cycle.pillar"
    brief = describe("bazi", "core", path)
    assert "摘要" in brief["description"] and set(brief["fields"]) == {"ganzhi", "ten_god"}
    assert "nayin" in describe("bazi", "report", path)["fields"]
    assert "东八区" in describe("bazi", "core", "birth.lunar_date")["description"]
    assert "表龄" in describe("bazi", "core", "luck.start.start_age")["description"]
    for field, source in [
        ("lines.origin.month", "月建"),
        ("lines.variant.day", "日辰"),
        ("changes.back", "化爻"),
    ]:
        assert source in describe("liuyao", "core", field)["description"]
        assert source in describe("liuyao", "core", field + ".element")["description"]


def test_replay_is_a_deterministic_input_and_does_not_change_report_schemas():
    for system in ("bazi", "liuyao"):
        report = describe(system, "report", full=True)
        assert "replay" not in report["properties"] and "periods" not in report["properties"]
        # Input rules may be partial. The full set must still be present in the Core output.
        output = describe(system, "core", "rules")["fields"]
        replay = describe(system, "core", "replay.rules")["fields"]
        assert output.keys() == replay.keys()
        assert all(f["required"] for f in output.values())
        assert all(not f["required"] for f in replay.values())
    bazi = Draft202012Validator(describe("bazi", "core", "replay", full=True))
    birth = {"at": "1995-08-15T14:30", "gender": "male"}
    assert bazi.is_valid({"birth": birth, "rules": {"minggua": None}, "query": {"flow_years": [2027]}})
    assert not bazi.is_valid({"birth": birth, "query": {"flow_year": 2028, "flow_years": [2027]}})
    assert not bazi.is_valid({"birth": birth, "query": {"target_at": "now"}})
    liuyao = Draft202012Validator(describe("liuyao", "core", "replay", full=True))
    lines = {"method": "lines", "values": [6, 7, 8, 9, 6, 7]}
    assert not liuyao.is_valid({"time": {"at": "now"}, "casting": lines})
    assert not liuyao.is_valid(
        {"time": {"month_day": ["卯", "丙辰"]}, "casting": {"method": "random", "kind": "coins"}}
    )
    assert "random" not in describe("liuyao", "core", "replay.casting")["methods"]
    assert "random" in describe("liuyao", "input", "casting")["methods"]
    assert "months" not in describe("bazi", "core", "periods")["fields"]
    assert "months" in describe("bazi", "core", "period")["fields"]
