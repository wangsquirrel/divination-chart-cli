"""Shared, strict inputs for flags, JSON and MCP. No presentation or file paths."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Annotated, Literal, Self

from divicast.birth_chart import BirthChartRules, DayHourBasis, RelationScope
from divicast.sixline import SixLineRules
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StrictBool,
    StrictInt,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_core import PydanticCustomError

from .views import QueryError

TIME_FORMAT = (
    r"[0-9]{4}-[0-9]{2}-[0-9]{2}[T ][0-9]{2}:[0-9]{2}(:[0-9]{2}(\.[0-9]{1,6})?)?(Z|[+-][0-9]{2}:[0-9]{2})?"
)
Timestamp = Annotated[str, Field(pattern=f"^{TIME_FORMAT}$")]
Moment = Timestamp | Literal["now"]
Positive = Annotated[StrictInt, Field(gt=0)]
Position = Annotated[StrictInt, Field(ge=1, le=6)]
Year = Annotated[StrictInt, Field(ge=1, le=9998)]


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, allow_inf_nan=False)


class Clock(Request):
    timezone: str | None = Field(default=None, min_length=1, description="IANA 时区，省略表示已归一化")
    day_hour_basis: DayHourBasis = DayHourBasis.CIVIL
    longitude: Annotated[float, Field(strict=True, ge=-180, le=180)] | None = None
    fold: Annotated[StrictInt, Field(ge=0, le=1)] | None = None

    @model_validator(mode="after")
    def check_options(self) -> Self:
        if not self.timezone and (
            self.longitude is not None or self.fold is not None or self.day_hour_basis != DayHourBasis.CIVIL
        ):
            raise ValueError("经度、fold 和真太阳时需要 timezone")
        if self.day_hour_basis == DayHourBasis.APPARENT_SOLAR and self.longitude is None:
            raise ValueError("真太阳时需要 longitude")
        return self


class Birth(Clock):
    at: Timestamp = Field(description="公历出生时间 YYYY-MM-DDTHH:MM[:SS]")
    gender: Literal["male", "female"]


class BaziQuery(Request):
    model_config = ConfigDict(
        json_schema_extra={
            "not": {
                "required": ["flow_year", "flow_years"],
                "properties": {"flow_year": {"type": "integer"}, "flow_years": {"type": "array"}},
            }
        }
    )
    target_at: Moment | None = Field(default=None, description="查询时点，now 表示当前瞬间")
    cycle_count: Positive | None = None
    flow_year: Year | None = Field(default=None, description="单个立春年，含十二节月")
    flow_years: tuple[Year, ...] | None = Field(
        default=None, min_length=1, description="多个立春年，整数数组，按年去重升序，与 flow_year 互斥"
    )
    relations_through: RelationScope | None = Field(
        default=None, description="动态关系截止层级，需指定 target_at"
    )
    include_analysis: StrictBool = False

    @field_validator("flow_years")
    @classmethod
    def ordered_years(cls, years: tuple[int, ...] | None) -> tuple[int, ...] | None:
        return tuple(sorted(set(years))) if years is not None else None

    @model_validator(mode="after")
    def check_scope(self) -> Self:
        if self.flow_year is not None and self.flow_years is not None:
            raise PydanticCustomError("conflicting_flow_years", "flow_year 与 flow_years 互斥")
        if self.relations_through is not None and self.target_at is None:
            raise PydanticCustomError("missing_target_at", "relations_through 需要同时指定 target_at")
        return self


class BaziRequest(Request):
    """出生信息必填，按需查询时点、大运表、完整流年和启发式分析。"""

    birth: Birth
    rules: BirthChartRules = Field(default_factory=BirthChartRules)
    query: BaziQuery = Field(default_factory=BaziQuery)

    def for_replay(self, query: BaziQuery | None = None) -> Self:
        if self.query.target_at == "now":
            raise QueryError("INVALID_ARGUMENT", "replay 需要确定的查询时刻，不能包含 now", "query.target_at")
        return self if query is None else self.model_copy(update={"query": query})


class CastTime(Clock):
    at: Moment = Field(description="起卦记录的实际时间或 now")
    pillars: tuple[str, str, str, str] | None = Field(
        default=None, description="已知年、月、日、时四柱。at 仅为记录时间"
    )

    @model_validator(mode="after")
    def check_pillars(self) -> Self:
        if self.pillars is not None and (self.timezone or self.at == "now"):
            raise ValueError("外部四柱需要明确的无时区记录时间")
        return self


class MonthDayInput(Request):
    month_day: tuple[str, str] = Field(description='仅知月支和日柱，如 ["卯", "丙辰"]')


class Lines(Request):
    method: Literal["lines"]
    values: tuple[Annotated[StrictInt, Field(ge=6, le=9)], ...] = Field(
        min_length=6, max_length=6, description="从初到上的标准爻值 6、7、8、9"
    )


class CoinCounts(Request):
    method: Literal["coin_counts"]
    values: tuple[Annotated[StrictInt, Field(ge=0, le=3)], ...] = Field(min_length=6, max_length=6)
    coin_side: Literal["text", "back"] = Field(description="text 字面，back 背面")


class Hexagrams(Request):
    method: Literal["hexagram"]
    origin: str = Field(min_length=1)
    moving: tuple[Position, ...] | None = Field(default=None, min_length=1, max_length=6)
    variant: str | None = Field(default=None, min_length=1)

    @model_validator(mode="after")
    def check_variant(self) -> Self:
        if self.moving is not None and self.variant is not None:
            raise ValueError("moving 与 variant 互斥")
        return self


class Numbers(Request):
    method: Literal["numbers"]
    values: tuple[Positive, ...] = Field(
        min_length=2, max_length=3, description="上卦数、下卦数和可选的独立动数"
    )
    add_hour: StrictBool = False

    @model_validator(mode="after")
    def check_moving(self) -> Self:
        if self.add_hour and len(self.values) == 3:
            raise ValueError("第三个动数与 add_hour 互斥")
        return self


class RandomCast(Request):
    method: Literal["random"]
    kind: Literal["coins", "yarrow"] = Field(description="明确请求随机三钱或蓍草模拟")


class TimeCast(Request):
    method: Literal["time"]
    kind: Literal["meihua", "gregorian"]


Casting = Annotated[
    Lines | CoinCounts | Hexagrams | Numbers | RandomCast | TimeCast, Field(discriminator="method")
]
Selector = Annotated[str, Field(pattern=r"^(element:[木火土金水]|(origin|transformed|hidden):[1-6])$")]


class LiuyaoRequest(Request):
    """时间依据和卦象来源分别指定。只有 random 方法随机起卦。"""

    time: CastTime | MonthDayInput
    casting: Casting
    rules: SixLineRules = Field(default_factory=SixLineRules)
    yongshen: Selector | None = Field(
        default=None, description="element:木 或 origin/hidden/transformed:爻位"
    )

    @field_validator("time", mode="before")
    @classmethod
    def select_clock(cls, value: object) -> CastTime | MonthDayInput:
        # Validate only the supplied form. A bad month/day pair must never request a timestamp.
        if isinstance(value, (CastTime, MonthDayInput)):
            return value
        if isinstance(value, dict) and "month_day" in value:
            return MonthDayInput.model_validate(value)
        return CastTime.model_validate(value)

    @model_validator(mode="after")
    def check_calendar(self) -> Self:
        partial = isinstance(self.time, MonthDayInput)
        provided = isinstance(self.time, CastTime) and self.time.pillars is not None
        if isinstance(self.casting, TimeCast) and (partial or provided):
            raise ValueError("时间起卦需要 at，不能同时提供月日或外部四柱")
        if partial and isinstance(self.casting, Numbers) and self.casting.add_hour:
            raise ValueError("报数加时需要时柱，不能只提供月日")
        return self

    def for_replay(self, yongshen: str | None = None) -> Self:
        if isinstance(self.casting, RandomCast):
            raise QueryError("INVALID_ARGUMENT", "replay 必须包含确定的卦象，不能重新随机起卦", "casting")
        if isinstance(self.time, CastTime) and self.time.at == "now":
            raise QueryError("INVALID_ARGUMENT", "replay 需要实际起卦时刻，不能包含 now", "time.at")
        if yongshen is None:
            return self
        return self.model_validate({**self.model_dump(), "yongshen": yongshen})


def request_error(exc: ValidationError) -> QueryError:
    """Expose request paths and constraints, never the raw Pydantic input or context."""
    issue = exc.errors(include_input=False, include_url=False, include_context=False)[0]
    loc = list(issue["loc"])
    if loc[:1] == ["request"] and len(loc) > 1:
        loc.pop(0)
    if loc[:1] == ["casting"] and len(loc) > 1:
        loc.pop(1)  # Pydantic inserts the selected discriminator value in the path.
    if loc and loc[-1] in ("constrained-str", "literal['now']"):
        loc.pop()
    field = ".".join(map(str, loc))
    kind = issue["type"]
    if kind == "conflicting_flow_years":
        return QueryError("CONFLICTING_ARGUMENTS", issue["msg"], "query.flow_years")
    if kind == "missing_target_at":
        return QueryError("MISSING_ARGUMENT", issue["msg"], "query.target_at")
    if kind == "model_type":
        return QueryError("INVALID_ARGUMENT", "该字段需要 JSON 对象", field or None)
    if kind in ("union_tag_invalid", "union_tag_not_found"):
        # union_tag_invalid includes the supplied discriminator even when include_input is false.
        return QueryError(
            "MISSING_ARGUMENT" if kind == "union_tag_not_found" else "INVALID_ARGUMENT",
            "请选择有效的起卦方式",
            "casting.method",
            "查看 schema liuyao --kind input --section casting",
        )
    if field.startswith("time.month_day") and kind in ("missing", "too_long", "tuple_type"):
        return QueryError("INVALID_ARGUMENT", "月日记录须为月支、日柱两个值", "time.month_day")
    if kind in ("missing", "missing_argument", "missing_keyword_only_argument"):
        return QueryError("MISSING_ARGUMENT", "缺少必填参数", field or None)
    if field in ("birth.at", "query.target_at", "time.at"):
        suffix = "" if field == "birth.at" else " 或 now"
        return QueryError("INVALID_ARGUMENT", f"时间格式应为 YYYY-MM-DDTHH:MM[:SS]{suffix}", field)
    return QueryError("INVALID_ARGUMENT", issue["msg"].removeprefix("Value error, "), field or None)


def parse_time(value: str) -> datetime:
    if not re.fullmatch(TIME_FORMAT, value):
        raise ValueError("时间格式应为 YYYY-MM-DDTHH:MM[:SS]")
    if value[-6:-5] in ("+", "-") and value[-3:-2] == ":" and int(value[-2:]) >= 60:
        raise ValueError("时区偏移的分钟必须在 0 到 59 之间")
    try:
        return datetime.fromisoformat(value)
    except ValueError as exc:
        raise ValueError("日期或时间无效，请核对年月日、时分秒和 UTC 偏移") from exc
