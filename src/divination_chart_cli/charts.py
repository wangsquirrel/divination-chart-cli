"""Build a requested report once. CLI and MCP use the same entry points."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from divicast.birth_chart import BirthChart, Gender
from divicast.entities.ganzhi import SixtyJiazi
from divicast.entities.pillars import FourPillars
from divicast.entities.wuxing import Wuxing
from divicast.sixline import DivinatorySymbol, LineInHexagram, MonthDay, TimeContext

from .requests import (
    BaziRequest,
    CastTime,
    Clock,
    CoinCounts,
    Hexagrams,
    Lines,
    LiuyaoRequest,
    MonthDayInput,
    Numbers,
    RandomCast,
    TimeCast,
    parse_time,
)
from .schema import validate_saved
from .views import Document, QueryError

UTC8 = timezone(timedelta(hours=8))


def _moment(value: str, zone: str | None, field: str) -> datetime:
    if value == "now":
        return datetime.now(UTC) if zone else datetime.now(UTC8).replace(tzinfo=None)
    try:
        result = parse_time(value)
    except ValueError as exc:
        flag = "--birth" if field == "birth.at" else "--at"
        raise QueryError("INVALID_ARGUMENT", str(exc), field, f"请检查 CLI 参数 {flag}") from exc
    if not zone and result.tzinfo is not None:
        raise ValueError("带偏移的时间需要 timezone，不能直接移除偏移")
    return result


def _clock_options(clock: Clock) -> dict[str, Any]:
    return {
        "timezone": clock.timezone,
        "day_hour_basis": clock.day_hour_basis,
        "longitude": clock.longitude,
        "fold": clock.fold,
    }


@contextmanager
def _clock_errors(field: str) -> Iterator[None]:
    """Map divicast's local-clock errors to the field that resolves this instant."""
    try:
        yield
    except ValueError as exc:
        if str(exc).startswith("ambiguous local time:"):
            hint = (
                "请在目标时间中指定 UTC 偏移，如 2024-11-03T01:30:00-04:00"
                if field == "query.target_at"
                else "用 fold 选择第一次（0）或第二次（1），CLI 使用 --fold"
            )
            raise QueryError("AMBIGUOUS_LOCAL_TIME", "该时间在当地出现两次", field, hint) from exc
        if str(exc) == "nonexistent local time":
            raise QueryError("NONEXISTENT_LOCAL_TIME", "该时间在当地不存在，请核对时区和时间", field) from exc
        raise


def generate_bazi(request: BaziRequest) -> Document:
    birth, query = request.birth, request.query
    gender = Gender.Male if birth.gender == "male" else Gender.Female
    dt = _moment(birth.at, birth.timezone, "birth.at")
    if birth.timezone:
        with _clock_errors("birth.at"):
            chart = BirthChart.from_local_time(dt, gender, **_clock_options(birth), rules=request.rules)
    else:
        chart = BirthChart.from_normalized_time(dt, gender, rules=request.rules)
    target = None
    if query.target_at is not None:
        target = _moment(query.target_at, birth.timezone, "query.target_at")
        if birth.timezone and target.tzinfo is None:
            # Resolve in the birth zone. A repeated target hour needs an explicit offset.
            with _clock_errors("query.target_at"):
                target = TimeContext.from_local_time(target, timezone=birth.timezone).instant_utc
    report = chart.report(
        target_dt=target,
        cycle_count=query.cycle_count,
        flow_year=query.flow_year,
        relations_through=query.relations_through,
        include_analysis=query.include_analysis,
    ).to_dict()
    if query.flow_years:
        # Keep one chart and its cached timeline. Each period owns its real transfer
        # boundaries and relations, even when adjacent years share a major cycle.
        timeline = chart.luck
        if query.flow_years[0] < timeline.birth_flow_year:
            raise QueryError("INVALID_ARGUMENT", "查询年份不能早于出生所在的立春年", "query.flow_years")
        report["periods"] = [timeline.period(year).to_dict() for year in query.flow_years]
    return report


def _calendar(clock: CastTime | MonthDayInput) -> dict[str, Any]:
    if isinstance(clock, MonthDayInput):
        return {"month_day": MonthDay(*clock.month_day)}
    dt = _moment(clock.at, clock.timezone, "time.at")
    if clock.timezone:
        with _clock_errors("time.at"):
            return {"now": TimeContext.from_local_time(dt, **_clock_options(clock))}
    if clock.pillars is not None:
        return {"now": dt, "bazi": FourPillars(*(SixtyJiazi.parse(p) for p in clock.pillars))}
    return {"now": dt}


def _cast(request: LiuyaoRequest) -> DivinatorySymbol:
    casting = request.casting
    time = request.time
    if (
        isinstance(time, CastTime)
        and time.at == "now"
        and not time.timezone
        and not isinstance(casting, TimeCast)
    ):
        # Leave the system UTC+8 clock to the factory so time_basis records its provenance.
        context: dict[str, Any] = {}
    else:
        context = _calendar(time)
    context["rules"] = request.rules
    if isinstance(casting, Lines):
        return DivinatorySymbol.from_line_values(casting.values, **context)
    if isinstance(casting, CoinCounts):
        return DivinatorySymbol.from_coin_counts(casting.values, coin_side=casting.coin_side, **context)
    if isinstance(casting, Hexagrams):
        if casting.variant is not None:
            return DivinatorySymbol.from_hexagrams(casting.origin, casting.variant, **context)
        return DivinatorySymbol.from_hexagram(casting.origin, moving_lines=casting.moving or (), **context)
    if isinstance(casting, Numbers):
        upper, lower, *third = casting.values
        return DivinatorySymbol.from_numbers(
            upper, lower, moving_number=third[0] if third else None, add_hour=casting.add_hour, **context
        )
    if isinstance(casting, TimeCast):
        factory = (
            DivinatorySymbol.from_meihua_time
            if casting.kind == "meihua"
            else DivinatorySymbol.from_gregorian_time
        )
        return factory(**context)
    if isinstance(casting, RandomCast):
        draw = DivinatorySymbol.cast_random if casting.kind == "coins" else DivinatorySymbol.cast_yarrow
        return draw(**context)
    raise ValueError("未指定有效的起卦方式")


def _select(chart: DivinatorySymbol, selector: str) -> Wuxing | LineInHexagram:
    source, name = selector.split(":")
    if source == "element":
        return Wuxing[name]
    line = chart.line(int(name))
    if source == "origin":
        return line.origin
    match = line.transformed if source == "transformed" else line.origin.fushen
    if match is None:
        raise ValueError(f"本盘没有对应的化爻或伏神 {selector}")
    return match


def _liuyao_replay(
    request: LiuyaoRequest, values: Sequence[int], cast_at: str | None, *, keep_yongshen: bool = True
) -> Document:
    replay = request.model_dump(mode="json", exclude_defaults=True)
    if isinstance(request.casting, RandomCast):
        replay["casting"] = {"method": "lines", "values": list(values)}
    if replay["time"].get("at") == "now":
        replay["time"]["at"] = cast_at
    if not keep_yongshen:
        replay.pop("yongshen", None)
    return replay


def replay_request(request: BaziRequest | LiuyaoRequest, report: Document) -> Document:
    """Serialize the actual request. Omit defaults, but keep explicit rule overrides, including null."""
    if isinstance(request, LiuyaoRequest):
        return _liuyao_replay(request, report["line_values"], report["calendar"]["cast_at"])
    replay = request.model_dump(mode="json", exclude_defaults=True)
    if request.query.target_at == "now":
        replay["query"]["target_at"] = report["flow"]["target_at"]
    if request.query.relations_through == "flow_month":
        replay["query"].pop("relations_through")
    return replay


@contextmanager
def report_data(request: BaziRequest | LiuyaoRequest | Document) -> Iterator[Document]:
    """Keep the draw available until the requested view and save have succeeded."""
    if isinstance(request, dict):
        validate_saved(request)
        yield request
        return
    if isinstance(request, BaziRequest):
        yield generate_bazi(request)
        return

    chart = _cast(request)
    selected = None
    try:
        if request.yongshen:
            selected = _select(chart, request.yongshen)
        yield chart.report(yongshen=selected).to_dict()
    except (ValueError, OSError) as exc:
        if not isinstance(request.casting, RandomCast):
            raise
        replay = _liuyao_replay(
            request,
            chart.line_values,
            chart.cast_at.isoformat() if chart.cast_at is not None else None,
            keep_yongshen=selected is not None,
        )
        if isinstance(exc, QueryError):
            error = exc
        elif isinstance(exc, OSError):
            error = QueryError("IO_ERROR", str(exc), "save")
        else:
            error = QueryError("INVALID_ARGUMENT", str(exc))
        values = " ".join(map(str, chart.line_values))
        raise QueryError(
            error.code,
            f"{error}。已起卦，勿重摇。用 error.replay 复用本次结果（--lines {values}）",
            error.field,
            error.hint,
            replay=replay,
        ) from exc
