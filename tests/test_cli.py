"""The process contract, including machine-readable help and offline report reads."""

import json
import os
import subprocess
import sys

import pytest
from jsonschema import Draft202012Validator

from divination_chart_cli import __version__, cli
from divination_chart_cli.schema import describe
from divination_chart_cli.storage import read_document
from divination_chart_cli.views import QueryError

BIRTH = "bazi --birth 1990-08-15T14:00 --gender male"
CAST = "liuyao --month-day 卯 丙辰 --origin 遁 --variant 同人"


def run(command, stdin=None):
    return subprocess.run(
        [sys.executable, "-B", "-m", "divination_chart_cli.cli", *command.split()],
        capture_output=True,
        text=True,
        input=stdin,
        check=False,
    )


def success(command, stdin=None):
    result = run(command, stdin)
    assert result.returncode == 0, result.stderr
    assert not result.stderr
    return json.loads(result.stdout)


@pytest.mark.parametrize("cmd", ["bazi", "liuyao", "show", "schema"])
def test_compact_help_and_machine_readable_help(cmd):
    short = cli._invoke([cmd, "--help"])
    long = cli._invoke([cmd, "--help", "--all"])
    help_info = json.loads(cli._invoke([cmd, "--help", "--json"]))
    assert len(short.splitlines()) < 60
    assert help_info["description"] in short
    assert all(opt["flags"][0] in short for opt in help_info["options"])
    if cmd in ("bazi", "liuyao"):
        assert len(long) > len(short)
        assert "geng_yin_wu" in long and "geng_chou_wei" in long


def test_help_version_and_entry_points():
    info = success("--version")
    assert info["cli_version"] == __version__
    assert info["library_version"].startswith("0.3.")
    assert set(success("--help --json")["commands"]) == {"bazi", "liuyao", "show", "schema"}
    help_text = run("bazi --help luck-start-method").stdout
    assert "traditional_double_hours" in help_text and "--minggua" not in help_text
    assert "字面" in run("liuyao --help coin-side").stdout


def test_read_only_commands_skip_chart_imports(tmp_path):
    # Use a fresh process, independently of the modules pytest has already imported.
    path = tmp_path / "static.json"
    path.write_text(
        cli._invoke(["liuyao", "--month-day", "卯", "丙辰", "--origin", "乾", "--full"]), encoding="utf-8"
    )
    script = """
import sys
before = set(sys.modules)
from divination_chart_cli.cli import _invoke
for command in ("--version", "--help", "bazi --help --all", "liuyao --help --json",
                "show --help", "schema --help"):
    _invoke(command.split())
assert "pydantic" not in set(sys.modules) - before
_invoke(["schema", "bazi", "--kind", "report", "--section", "rules"])
_invoke(["show", sys.argv[1], "--list"])
assert _invoke(["show", sys.argv[1], "--select", "changes.position"]) == '{"changes":[]}'
assert not {"divicast", "tyme4py", "fastmcp", "divination_chart_cli.charts"}.intersection(set(sys.modules) - before)
"""
    subprocess.run([sys.executable, "-B", "-c", script, str(path)], check=True)


@pytest.mark.parametrize("system", ["bazi", "liuyao"])
def test_help_rules_match_request_model(system):
    help_data = json.loads(cli._invoke([system, "--help", "--all", "--json"]))
    options = {o["flags"][0]: o for o in help_data["options"]}
    rules = describe(system, "input", "rules")["fields"]
    assert {flag for flag, o in options.items() if o["group"] == "Rules"} == {
        "--" + name.replace("_", "-") for name in rules
    }
    for name, rule in rules.items():
        option = options["--" + name.replace("_", "-")]
        assert option["choices"] == rule["enum"] + (["off"] if rule.get("nullable") else [])
        assert option["default"] == (rule["default"] if rule["default"] is not None else "off")
    if system == "bazi":
        levels = describe(system, "input", "query.relations_through")["enum"]
        assert options["--relations-through"]["choices"] == levels


def test_process_reports_and_precise_target(tmp_path):
    path = tmp_path / "original.json"
    data = success(BIRTH + f" --at 2026-07-19T00:00 --save {path} --pretty")
    assert data["meta"]["saved_to"] == str(path)
    assert data["flow"]["target_at"] == "2026-07-19T00:00:00"
    assert "heuristic_analysis" not in data
    assert "natal.shensha" in data["meta"]["additional_details"]
    assert "shensha" not in data["natal"]
    if os.name == "posix":
        assert not path.stat().st_mode & 0o077
    text = path.read_text()
    doc = json.loads(text)
    assert "meta" not in doc and "replay" not in doc
    assert doc["birth"]["time_context"] is None
    assert success("show - --full", text) == doc
    assert success(f"show {path} --section natal.shensha") == doc["natal"]["shensha"]
    assert success(f"show {path} --section natal.minggong") == doc["natal"]["minggong"]
    assert success(f"show {path} --section birth.time_context") is None
    assert "flow" in success(f"show {path} --list")["available_sections"]
    fresh = success(BIRTH + " --at 2026-07-19T00:00")
    assert fresh.pop("replay") == data["replay"]
    assert success(f"show {path}") == fresh
    for options, code in [
        (BIRTH + f" --save {path}", "FILE_EXISTS"),
        (f"show {path} --section period", "SECTION_NOT_REQUESTED"),
        (f"show {path} --section natal.bogus", "SECTION_NOT_FOUND"),
    ]:
        result = run(options)
        assert result.returncode == 2 and not result.stdout
        assert json.loads(result.stderr)["error"]["code"] == code
        assert path.read_text() == text


@pytest.mark.parametrize(
    "args,stdin",
    [
        ("liuyao --at now", None),
        ("liuyao --at now --random coins --lines 6 7 8 6 7 8", None),
        ("liuyao --at now --coin-counts 0 0 1 2 1 1", None),
        ("liuyao --at now --yaogua 0 1 2 3 0 1", None),
        (
            "liuyao --input -",
            '{"time":{"at":"now"},"casting":{"method":"random","kind":"coins","lines":[7,7,7,7,7,7]}}',
        ),
        ("bazi --input -", '{"birth":{},"birth":{}}'),
        ("bazi --input - --gender male", "{}"),
        ("show -", '{"meta":{"system":"liuyao"}}'),
        ("show -", '{"natal":{},"schema_version":"1.0"}'),
        ("show -", "not JSON"),
        ("bazi --birth 2025-02-29T10:00 --gender male", None),
        ("bazi --birth 1990-08-15T14:00", None),
        (BIRTH + " --at 2026-01-01", None),
        (BIRTH + " --timezone BAD_ZONE", None),
        (BIRTH + " --relations-through flow_hour", None),
        (CAST + " --line 7", None),
        (CAST + " --section lines[6]", None),
        (CAST + " --section origin.full_name[0]", None),
        ("unknown", None),
    ],
)
def test_user_errors_do_not_contaminate_stdout(args, stdin):
    result = run(args, stdin)
    assert result.returncode == 2
    assert not result.stdout
    assert json.loads(result.stderr)["error"]["code"]
    assert "Traceback" not in result.stderr


def test_input_and_output_documents_differ():
    req = {"birth": {"at": "1990-08-15T14:00", "gender": "male"}, "query": {"cycle_count": 2}}
    report = success("bazi --input - --full", json.dumps(req))
    assert report == success(BIRTH + " --cycles 2 --full")
    for data in (report, success(BIRTH)):
        result = run("bazi --input -", json.dumps(data))
        assert result.returncode == 2 and not result.stdout
        error = json.loads(result.stderr)["error"]
        assert error["field"] == "input" and "show" in error["hint"]
        assert "gender" not in result.stderr
    assert run("show -", json.dumps(req)).returncode == 2


@pytest.mark.parametrize(
    "args,field,expected",
    [
        ("bazi --birth 2025-02-29T10:00 --gender male", "birth.at", "--birth"),
        (BIRTH + " --at 2026-02-30T10:00", "query.target_at", "--at"),
        ("liuyao --at 2026-02-30T10:00 --origin 乾", "time.at", "--at"),
        (BIRTH + " --relations-through flow_year", "at", "--relations-through"),
        (CAST + " --section lines.origin", "lines.origin", "lines[0].origin"),
    ],
)
def test_error_points_to_actionable_input(args, field, expected, capsys):
    assert cli.main(args.split()) == 2
    result = capsys.readouterr()
    assert not result.out
    error = json.loads(result.err)["error"]
    assert error["field"] == field
    assert expected in error["message"] + error.get("hint", "")


def test_missing_file_is_io_error(tmp_path):
    r = run(f"show {tmp_path / 'missing.json'}")
    assert r.returncode == 1 and not r.stdout
    assert json.loads(r.stderr)["error"]["code"] == "IO_ERROR"


def test_cli_schema():
    view = success("schema liuyao --section lines")
    assert "is_changed" in view["fields"]
    assert view["maxItems"] == 6
    for system in ("bazi", "liuyao"):
        for kind in ("input", "core", "report"):
            spec = describe(system, kind, full=True)
            Draft202012Validator.check_schema(spec)
    spec = success("schema bazi --kind report --section natal.pillars.month --full")
    Draft202012Validator(spec).validate(success(BIRTH + " --section natal.pillars.month"))
    assert (
        success("schema liuyao --kind input --section casting.coin_counts")["fields"]["values"]["minItems"]
        == 6
    )


def test_repeated_random_read_uses_saved_report(tmp_path, monkeypatch):
    path = tmp_path / "snapshot.json"
    data = success(f"liuyao --at now --random coins --save {path}")
    doc = read_document(str(path))
    assert data["line_values"] == doc["line_values"]

    def forbid(*args):
        raise AssertionError("show calculated a new chart")

    monkeypatch.setattr("divination_chart_cli.charts._cast", forbid)
    for i in range(1, 7):
        row = json.loads(cli._invoke(["show", str(path), "--line", str(i)]))
        assert row["line"] == doc["lines"][i - 1]
        assert row["change"] == next((x for x in doc["changes"] if x["position"] == i), None)
    with pytest.raises(QueryError):
        cli._invoke(["show", str(path), "--section", "__class__"])


def test_failure_channels_and_no_implicit_draw(monkeypatch, capsys):
    def fail(*args):
        raise RuntimeError("example failure")

    monkeypatch.setattr("divination_chart_cli.charts.generate_bazi", fail)
    assert cli.main(BIRTH.split()) == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert json.loads(captured.err)["error"]["code"] == "COMPUTATION_ERROR"


@pytest.mark.parametrize(
    "opts",
    [
        "liuyao --at now --random coins --random yarrow",
        "liuyao --at now --random coins --origin 乾",
        "liuyao --at now --random coins --line 1 --full",
        "liuyao --at now --random coins --line 1 --select lines",
        "liuyao --at now --random coins --section origin.full_name --select origin",
        "liuyao --at now --random coins --select replay.casting.values",
        "liuyao --at now --random coins --section replay.time",
        "liuyao --at now --random coins --full --select replay",
        "liuyao --at now --random coins --coin-side back",
        "liuyao --at now --random coins --numbers 1 2",
    ],
)
def test_invalid_request_is_rejected_before_draw(opts, monkeypatch):
    from divicast.sixline import DivinatorySymbol

    def forbid(**kwargs):
        raise AssertionError("invalid request reached random draw")

    monkeypatch.setattr(DivinatorySymbol, "cast_random", forbid)
    with pytest.raises(QueryError):
        cli._invoke(opts.split())


def test_saved_schema_and_cli_choices_are_discoverable():
    assert describe("liuyao", "input", "time.at")["alternatives"]
    assert "month_day" in describe("liuyao", "input", "time")["variants"]["MonthDayInput"]
    args = json.loads(cli._invoke(["bazi", "--help", "--json"]))
    gender = next(x for x in args["options"] if "--gender" in x["flags"])
    assert gender["choices"] == ["male", "female"] and gender["required_unless"] == [
        "--input",
        "--from-replay",
    ]
    rule = json.loads(cli._invoke(["bazi", "--help", "month-commander", "--json"]))["options"][0]
    assert rule["default"] == "off" and "san_ming_tong_hui" in rule["choice_help"]
    assert "off" in rule["choices"]
    assert describe("bazi", "report", "rules")["fields"]["day_rollover"]["default"] == "00:00"
    assert describe("liuyao", "report", "rules")["fields"]["day_rollover"]["default"] == "23:00"


@pytest.mark.parametrize(
    "flags,query,code",
    [
        (
            "--flow-year 2028 --flow-years 2027 2029",
            {"flow_year": 2028, "flow_years": [2027, 2029]},
            "CONFLICTING_ARGUMENTS",
        ),
        ("--relations-through flow_year", {"relations_through": "flow_year"}, "MISSING_ARGUMENT"),
        (
            "--flow-year 2027 --flow-years 2028 --relations-through flow_year",
            {"flow_year": 2027, "flow_years": [2028], "relations_through": "flow_year"},
            "CONFLICTING_ARGUMENTS",
        ),
        (
            "--relations-through flow_year --flow-years 0",
            {"relations_through": "flow_year", "flow_years": [0]},
            "INVALID_ARGUMENT",
        ),
    ],
)
def test_bazi_scope_errors_match_across_flags_json_and_replay(flags, query, code, capsys, monkeypatch):
    from io import StringIO

    payload = {"birth": {"at": "1990-08-15T14:00", "gender": "male"}}
    invalid = json.dumps({**payload, "query": query})
    monkeypatch.setattr("sys.stdin", StringIO(invalid))
    for args in [
        [*BIRTH.split(), *flags.split()],
        ["bazi", "--input", "-"],
        ["bazi", "--from-replay", invalid],
        ["bazi", "--from-replay", json.dumps(payload), *flags.split()],
    ]:
        assert cli.main(args) == 2
        result = capsys.readouterr()
        assert not result.out and "1990-08-15" not in result.err
        assert json.loads(result.err)["error"]["code"] == code


def test_schema_help_and_section_discovery():
    help_info = json.loads(cli._invoke(["schema", "--help", "--json"]))
    for example in help_info["examples"]:
        assert json.loads(cli._invoke(example.split()[1:]))
    assert "natal.pillars.month" in cli._invoke(["schema", "--help", "section"])
    assert describe("bazi", "core", "natal.pillars.month")["fields"]
    with pytest.raises(QueryError) as error:
        describe("bazi", "core", "natal.shensha")
    assert "--kind report" in error.value.hint
    with pytest.raises(QueryError) as error:
        describe("liuyao", "core", "lines[0].origin")
    assert "lines.origin" in error.value.hint
    assert "casting." in describe("liuyao", "input", "casting")["hint"]
    assert "replay" in cli._invoke(["liuyao", "--help", "random"])


def test_random_failed_section_can_be_replayed_with_actual_instant(tmp_path):
    path = tmp_path / "cast.json"
    failure = run(
        "liuyao --at now --timezone Asia/Shanghai --random coins --day-rollover 00:00 "
        f"--yongshen origin:2 --section changes[6] --save {path}"
    )
    assert failure.returncode == 2 and failure.stdout == ""
    assert not path.exists()
    error = json.loads(failure.stderr)["error"]
    assert error["code"] == "SECTION_NOT_FOUND"
    request = error["replay"]
    assert request["time"]["at"].endswith("+08:00")
    assert request["casting"]["method"] == "lines"
    replayed = success("liuyao --input -", json.dumps(request))
    assert replayed["calendar"]["cast_at"] == request["time"]["at"]
    assert replayed["line_values"] == request["casting"]["values"]
    assert replayed["rules"]["day_rollover"] == "00:00"
    assert "yongshen" in replayed


def test_random_partial_json_input_can_replay_with_or_without_save(tmp_path):
    request = json.dumps({"time": {"at": "now"}, "casting": {"method": "random", "kind": "yarrow"}})
    args = "liuyao --input - --line 3"
    first = success(args, request)
    replay = first.pop("replay")
    assert success("liuyao --from-replay - --line 3", json.dumps(replay)) == first
    path = tmp_path / "chart.json"
    result = success(f"{args} --save {path}", request)
    assert result.pop("replay")["casting"]["values"] == read_document(str(path))["line_values"]
    assert result == success(f"show {path} --line 3")
    assert read_document(str(path))["casting"]["input_format"] == "random_yarrow"


def test_replay_value_crosses_processes_with_no_report_file():
    original = success(BIRTH + " --at now --cycles 3")
    value = json.dumps(original["replay"])
    assert success("bazi --from-replay -", value) == original
    follow = success("bazi --from-replay - --flow-years 2026-2027 2021 --select periods.annual.year", value)
    assert follow == {"periods": [{"annual": {"year": n}} for n in [2021, 2026, 2027]]}
    request = success("liuyao --at now --random coins --section replay")
    result = success("liuyao --from-replay - --yongshen origin:3", json.dumps(request))
    assert result["replay"] == {**request, "yongshen": "origin:3"}
    assert result["line_values"] == request["casting"]["values"]


@pytest.mark.parametrize(
    "time,field",
    [
        ({"month_day": ["卯", "甲辰", "乙丑"]}, "time.month_day"),
        ({"month_day": ["卯"]}, "time.month_day"),
        ({"at": "bad time"}, "time.at"),
    ],
)
def test_json_errors_use_the_supplied_clock(time, field):
    data = {"time": time, "casting": {"method": "hexagram", "origin": "屯"}}
    result = run("liuyao --input -", json.dumps(data))
    assert result.returncode == 2
    error = json.loads(result.stderr)["error"]
    assert error["field"] == field and error["code"] == "INVALID_ARGUMENT"
    assert "function-after" not in result.stderr


def test_ambiguous_target_needs_offset_not_birth_fold():
    args = BIRTH + " --timezone America/New_York --at 2024-11-03T01:30"
    error = json.loads(run(args).stderr)["error"]
    assert error["field"] == "query.target_at" and error["code"] == "AMBIGUOUS_LOCAL_TIME"
    assert "偏移" in error["hint"] and "fold" not in str(error)
    for offset, instant in [("-04:00", "05:30"), ("-05:00", "06:30")]:
        assert (
            success(f"{args}{offset} --section flow.time_context.instant_utc") == f"2024-11-03T{instant}:00Z"
        )
    for cmd, field in [
        ("bazi --birth 2024-11-03T01:30 --gender male", "birth.at"),
        ("liuyao --at 2024-11-03T01:30 --origin 乾", "time.at"),
    ]:
        error = json.loads(run(f"{cmd} --timezone America/New_York").stderr)["error"]
        assert error["field"] == field and "--fold" in error["hint"]


def test_failed_save_after_random_keeps_month_day(tmp_path):
    path = tmp_path / "missing" / "cast.json"
    failure = run(f"liuyao --month-day 卯 丙辰 --random yarrow --save {path}")
    assert failure.returncode == 1 and not path.exists() and failure.stdout == ""
    error = json.loads(failure.stderr)["error"]
    assert error["code"] == "IO_ERROR"
    request = error["replay"]
    assert request["time"] == {"month_day": ["卯", "丙辰"]}
    replayed = success("liuyao --input -", json.dumps(request))
    assert replayed["calendar"]["cast_at"] is None
    assert replayed["line_values"] == request["casting"]["values"]
