# 六爻调用指南

先确认卦象的来源和装盘时间，两者分别指定。使用用户的原始时间，不能照搬示例日期。没有记录时，只有用户明确要求起卦才使用随机方式。

## 如何选输入

| 已知信息 | 参数 |
|---|---|
| 六个标准爻值 | `--lines 6 7 8 9 6 7` |
| 传统铜钱字面数 | `--coin-counts 3 2 1 0 3 2 --coin-side text` |
| 传统铜钱背面数 | `--coin-counts 0 1 2 3 0 1 --coin-side back` |
| 本卦加动位或之卦 | `--origin 乾 --moving 1 3` 或 `--origin 遁 --variant 同人` |
| 报数 | `--numbers 3 5`，加时支用 `--add-hour`，独立动数用 `--numbers 3 5 12` |
| 用时间取卦象 | `--time-method meihua`（东八区农历）或 `gregorian`（公历数字） |
| 明确请求随机起卦 | `--random coins` 或 `--random yarrow` |

前面三种示例为同一卦，均从初爻到上爻。6 老阴动、7 少阳静、8 少阴静、9 老阳动。字面数用 9 减枚数，背面数用 6 加枚数。用户只给六个 0–3 数字时，先问计数面、记录来源和排列顺序。不要把历史编码或不明的现代硬币正反面当成传统字面。

## 如何取数

```sh
divination-chart-cli liuyao --at 2026-07-19T16:30 --timezone Asia/Shanghai --lines 6 7 8 9 6 7
divination-chart-cli liuyao --from-replay '{"time":{"at":"2026-07-19T16:30","timezone":"Asia/Shanghai"},"casting":{"method":"lines","values":[6,7,8,9,6,7]}}' --line 3
```

- 先核对 `casting`、`line_values`、`calendar` 和 `rules`。默认 23 点换日。交节附近应提供分秒，时区和真太阳时参数见 `liuyao --help --all`。
- `origin` 是本卦，`variant` 是完整之卦。世应和动位见 `subject_position`、`object_position`、`moving_positions`。爻位从 1 起，初爻在 `lines[0]`。
- `lines[].origin.fushen` 是伏神，`flying_to_hidden` 从飞神指向伏神。只有 `is_changed=true` 的同位爻才是实际化爻，回头关系在 `changes[].back`，方向为化爻对本爻。日冲不能直接当作暗动。
- 爻内 `month`、`day` 分别从月建、日辰看对爻的作用。例如 `day.element=被生` 表示爻生日辰。查 `--line N` 可见 `source` 和 `target`，横看六爻用 `--select lines.position lines.origin.relative lines.origin.ganzhi`。
- 问题决定如何选用。可显式传 `--yongshen origin:3`、`transformed:1`、`hidden:2` 或 `element:木`。按五行取用时 `selected` 为空。取用、旺衰与应期需要结合对象和时限判断。

仅记月支和日柱时，使用 `--month-day`。下例的初爻化卯与二爻伏寅须分开识别。

```sh
divination-chart-cli liuyao --month-day 卯 丙辰 --origin 遁 --variant 同人 --yongshen hidden:2
```

同一问题只摇一次。随机卦的 `replay` 固定实际时间依据和六值，局部查询也会返回。追问时只传 `--from-replay JSON`，可加 `--yongshen origin:3` 重新取用。原始摇卦过程需查首次结果，重放显示为指定六值。
