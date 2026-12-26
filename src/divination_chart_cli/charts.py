"""Build a requested report once. CLI and MCP use the same entry points."""

from datetime import UTC, datetime, timedelta, timezone
from typing import Any

from divicast.birth_chart import BirthChart, BirthChartReport, Gender
from divicast.entities.ganzhi import SixtyJiazi
from divicast.entities.pillars import FourPillars
from divicast.entities.wuxing import Wuxing
from divicast.sixline import DivinatorySymbol, LineInHexagram, MonthDay, SixLineReport, TimeContext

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

UTC8 = timezone(timedelta(hours=8))
Report = BirthChartReport | SixLineReport


def _moment(value: str, zone: str | None) -> datetime:
    if value == "now":
        return datetime.now(UTC) if zone else datetime.now(UTC8).replace(tzinfo=None)
    result = parse_time(value)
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


def generate_bazi(request: BaziRequest) -> BirthChartReport:
    birth, query = request.birth, request.query
    gender = Gender.Male if birth.gender == "male" else Gender.Female
    dt = _moment(birth.at, birth.timezone)
    if birth.timezone:
        chart = BirthChart.from_local_time(dt, gender, **_clock_options(birth), rules=request.rules)
    else:
        chart = BirthChart.from_normalized_time(dt, gender, rules=request.rules)
    target = None
    if query.target_at is not None:
        target = _moment(query.target_at, birth.timezone)
        if birth.timezone and target.tzinfo is None:
            # Resolve in the birth zone. A repeated target hour needs an explicit offset.
            target = TimeContext.from_local_time(target, timezone=birth.timezone).instant_utc
    return chart.report(
        target_dt=target,
        cycle_count=query.cycle_count,
        flow_year=query.flow_year,
        relations_through=query.relations_through,
        include_analysis=query.include_analysis,
    )


def _calendar(clock: CastTime | MonthDayInput) -> dict[str, Any]:
    if isinstance(clock, MonthDayInput):
        return {"month_day": MonthDay(*clock.month_day)}
    dt = _moment(clock.at, clock.timezone)
    if clock.timezone:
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


def generate_liuyao(request: LiuyaoRequest) -> SixLineReport:
    chart = _cast(request)
    if not request.yongshen:
        return chart.report()
    try:
        selected = _select(chart, request.yongshen)
    except ValueError as exc:
        if not isinstance(request.casting, RandomCast):
            raise
        # An unavailable hidden/transformed line is known only after the random step.
        values = " ".join(map(str, chart.line_values))
        when = chart.cast_at.isoformat() if chart.cast_at else str(chart.month_day)
        raise ValueError(f"{exc}。已起卦，勿重摇。复用原时刻 {when} 和规则，改用 --lines {values}") from exc
    return chart.report(yongshen=selected)
