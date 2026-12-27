# 八字调用指南

先确认公历出生时间、性别及时间口径。缺少时辰时不要补成零点。`male` 为男，`female` 为女。

```sh
divination-chart-cli bazi --birth 1995-08-15T14:30 --gender male --timezone Asia/Shanghai --at now --save birth.json
divination-chart-cli show birth.json --section flow.major_cycle
```

## 按问题选择参数

| 需求 | 参数 | 主要路径 |
|---|---|---|
| 原局 | 仅传出生信息 | `birth`、`rules`、`natal` |
| 当前或指定时刻 | `--at now` 或 `--at 2026-07-19T16:00` | `flow.phase`、`flow.major_cycle`、`flow.pillars` |
| 多步大运 | `--cycles 8` | `luck.start`、`luck.major_cycles` |
| 完整立春流年 | `--flow-year 2026` | `period.annual`、`period.segments`、`period.months` |
| 至流日的动态关系 | `--at TIME --relations-through flow_day` | `flow.relations.events` |
| 需要库内的评分或候选格局 | 显式加 `--analysis` | `heuristic_analysis.geju.candidate` 与 `basis` |

三种时间查询可以组合。看一个时点无需先请求整张大运表。公历年初可能尚未到立春，查“当前流年”应先看 `flow.flow_year`。年内可能交运，按 `flow.major_cycle` 或 `period.segments` 的起止时刻判断，区间含起点、不含终点。流月边界看 `period.months[].start.at`。

## 时间与规则

- 默认零点换日，子初换日传 `--day-rollover 23:00`。选择起运、命宫等取法前先查对应选项的帮助，不推测用户流派。
- 真太阳时用 `--timezone Asia/Shanghai --longitude 116.4074 --day-hour-basis apparent_solar`，需要 solar-time 扩展。年月柱按东八区交节瞬间判断，真太阳时影响日、时柱。使用近似经度且校正后接近换日或时辰边界时，先核对出生地点和时间。
- 指定时区时，`birth.lunar_date` 中的时辰按东八区历法时间显示。排盘时柱取 `natal.pillars.hour.ganzhi`，可对照 `birth.time_context.pillar_clock` 核实。
- `luck.start.start_age` 是按年份编号计算的表龄，`start_offset` 是起运折算间隔。实际起运时刻看 `luck.start.start_at`。
- 夏令时重复的出生时刻用 `--fold 0` 或 `--fold 1`，不清楚时询问。目标时间有歧义时给出偏移，如 `2024-11-03T01:30:00-04:00`。

## 读取与解释

- 四柱用 `natal.pillars.{year,month,day,hour}.ganzhi`。月支藏干、十神和星运看对应柱的 `hidden_stems`、`ten_god`、`day_master_stage`。对照 `natal.solar_month`、`roots`、`elements` 和 `relations`。
- 需要命宫、胎元、神煞或完整单柱时，用 `show birth.json --section natal.pillars.month` 等查询。只看某项也可以在起盘命令上直接用 `--section`。
- 干支组合不等同于合化。启发式分值只反映库的权重，不能当作置信度或直接替代解读。根据用户要求再说明取法及分歧。
