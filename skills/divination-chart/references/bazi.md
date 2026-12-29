# 八字调用指南

先确认公历出生时间、性别及时间口径。缺少时辰时不要补成零点。`male` 为男，`female` 为女。

```sh
divination-chart-cli bazi --birth 1995-08-15T14:30 --gender male --timezone Asia/Shanghai
divination-chart-cli bazi --from-replay '{"birth":{"at":"1995-08-15T14:30","gender":"male","timezone":"Asia/Shanghai"}}' --flow-years 2021 2026-2028
```

直接重放沿用出生信息、规则和原查询。只改输出选项时计算范围不变。追加查询参数会整体替换原 `query`。例如，原查询含 `--at now --cycles 8`，重放时只加 `--analysis` 会取消时点和大运表查询。若要保留两者，用 `--at` 传上轮的 `replay.query.target_at`，并带上 `--cycles 8 --analysis`。再次用 `--at now` 会更新时刻。

## 按问题选择参数

| 需求 | 参数 | 主要路径 |
|---|---|---|
| 原局 | 仅传出生信息 | `birth`、`rules`、`natal` |
| 当前或指定时刻 | `--at now` 或 `--at 2026-07-19T16:00` | `flow.phase`、`flow.major_cycle`、`flow.pillars` |
| 多步大运 | `--cycles 8` | `luck.start`、`luck.major_cycles` |
| 完整立春流年 | `--flow-year 2026` | `period.annual`、`period.segments`、`period.months` |
| 比较多个年份 | `--flow-years 2021 2026-2028` | `periods[].annual`、`periods[].segments` |
| 至流日的动态关系 | `--at TIME --relations-through flow_day` | `flow.relations.events` |
| 需要库内的评分或候选格局 | 显式加 `--analysis` | `heuristic_analysis.geju.candidate` 与 `basis`。中文键可直接查，如 `--section heuristic_analysis.wuxing.items.木.score` |

单年和多年二选一，均可组合时点和大运查询。比较时用 `--select replay periods.annual.year periods.annual.pillar periods.segments`。深入某年可用 `--flow-year 2028 --select replay period.months`，后续查该年时沿用这次返回的 `replay`。

年内可能交运，逐段核对起止时间和 `relations.events`。看 `participants[].position` 是否包含 `flow_year`，区分流年直接参与的关系与该段大运背景。加入流年后，完整三合可能取代原先单列的拱合或半合。

跨年比较各月干支和起止时间，用 `--flow-years 2026 2028 --full --select periods.annual.year periods.months.pillar.ganzhi periods.months.start.at periods.months.end.at`。多年查询不支持单独的 `--full` 或 `--save`。查流月字段结构时用单数路径 `schema bazi --kind report --section period.months`。

公历年初可能尚未到立春，查“当前流年”应先看 `flow.flow_year`。按 `flow.major_cycle` 或 `period.segments` 的起止时刻判断大运，区间含起点、不含终点。流月边界看 `period.months[].start.at`。

## 时间与规则

- 默认零点换日，子初换日传 `--day-rollover 23:00`。选择起运、命宫等取法前先查对应选项的帮助，不推测用户流派。
- 真太阳时用 `--timezone Asia/Shanghai --longitude 116.4074 --day-hour-basis apparent_solar`，需要 solar-time 扩展。年月柱按东八区交节瞬间判断，真太阳时影响日、时柱。使用近似经度且校正后接近换日或时辰边界时，先核对出生地点和时间。
- 指定时区时，`birth.lunar_date` 中的时辰按东八区历法时间显示。排盘时柱取 `natal.pillars.hour.ganzhi`，可对照 `birth.time_context.pillar_clock` 核实。
- `luck.start.start_age` 是按年份编号计算的表龄，`start_offset` 是起运折算间隔。实际起运时刻看 `luck.start.start_at`。
- 夏令时重复的出生时刻用 `--fold 0` 或 `--fold 1`，不清楚时询问。目标时间有歧义时给出偏移，如 `2024-11-03T01:30:00-04:00`。

## 读取与解释

- 四柱用 `natal.pillars.{year,month,day,hour}.ganzhi`。月支藏干、十神和星运看对应柱的 `hidden_stems`、`ten_god`、`day_master_stage`。对照 `natal.solar_month`、`roots`、`elements` 和 `relations`。
- 需要命宫、胎元和神煞时，用 `--full --select natal.minggong natal.taiyuan natal.shensha`。只查完整月柱可用 `--section natal.pillars.month`。
- 按参与柱位核对关系。同字出现在不同柱位时，同类组合会分别列出，不能按条数叠加力量或判断吉凶。同一对地支可能同时有合、破等关系，需分别说明。有合不代表已经合化。
- 先依据盘面独立判断，需要复核时再用 `--analysis`。若旺衰、喜忌或格局候选与判断有重要分歧，核对双方的取法和依据，说明分歧所在。分值只反映库的权重，不能当作置信度或据此裁定取舍。
