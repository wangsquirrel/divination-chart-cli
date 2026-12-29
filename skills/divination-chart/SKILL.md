---
name: divination-chart
description: 使用 Divicast CLI 或 MCP 排八字、查原局大运流年、起六爻、核对铜钱记录、读取已有盘面 JSON，并按用户问题解读。适用于排盘、解盘、起卦、解卦和复核已有结果。
---

# 用 Divicast 获取盘面

先区分新排盘、查阅旧结果和继续计算。只追问会影响结果且缺失的输入。

| 任务 | 命令 | 按需参考 |
|---|---|---|
| 出生信息、原局、大运、流年 | `bazi` | [八字](references/bazi.md) |
| 铜钱、爻值、卦名、古例、起卦 | `liuyao` | [六爻](references/liuyao.md) |
| 已有报告、单爻或字段 | `show` | 按盘种查字段说明 |
| 确认请求、视图或字段 | `schema` | `--kind input`、`core` 或 `report` |

## 调用

先用 `divination-chart-cli --version` 核对 Core 视图版本 `view_version` 为 `1.1`。仓库内用 `uv run divination-chart-cli`。未安装 CLI 时，可把下文命令前缀换成 `uvx --from git+https://github.com/wangsquirrel/divination-chart-cli@<ref> divination-chart-cli`，将 `<ref>` 换成安装本 Skill 的同一提交或标签。

```sh
divination-chart-cli bazi --birth 1995-08-15T14:30 --gender male --timezone Asia/Shanghai --at now
divination-chart-cli liuyao --at 2026-07-19T16:30 --timezone Asia/Shanghai --lines 6 7 8 9 6 7
```

不确定参数时查 `bazi --help` 或 `liuyao --help`。单查一个参数用 `bazi --help luck-start-method`，枚举详情用 `--help --all`，机器读取用 `--help --json`。

## 按需取数

用户给出地点和当地钟表时间时，用 `--timezone` 指定当地时区，让程序处理时差和历史夏令时。仅当时间已换算为排盘时间时才省略时区。`now` 未指定时区时取北京时间。时间不精确且可能跨日、时辰或交节时，保留不确定性。

首次排盘默认取 Core，保留顶层 `replay`。后续无需存文件，随机卦不得重摇。`meta.available_sections` 列出已计算章节，`meta.additional_details` 提示部分详情入口。完整字段路径见 `schema <盘种> --kind report`。

| 需要的结果 | 参数 |
|---|---|
| 一个或多个 Core 字段，保留层级 | `--select PATH...` |
| 一个或多个完整字段，保留层级 | `--full --select PATH...` |
| 单个完整字段的值 | `--section PATH` |
| 六爻单爻及实际动化，初爻为 1 | `--line N` |

`--select` 遍历数组时省略下标，`--section` 定位具体元素时下标从 0 开始。随机起卦时，局部盘面结果也附带 `replay`。`null` 表示未知或不适用，空数组表示没有对应项。

- 继续计算用原盘种的 `--from-replay JSON`，只传完整的 `replay` 值。排盘时 `replay` 只能整体选取，`--section replay` 直接输出该值，`--select replay` 保留外层键。可用 `--from-replay -` 从标准输入读取，避免将出生信息写入命令历史。
- 只改输出字段时沿用原 `replay`。变更查询范围、重新指定 `--at now` 或更换用神后，若还要追问本轮结果，保留本轮的新 `replay`。可用 `--select replay ...` 显式取回。`--full --select` 不能选入 `replay`，需固定当前时刻时先取 Core 再重放查详情。
- 核对首次起卦过程、时间来源或跨版本结果时，保留完整报告（`--save FILE` 或 `--full`）。用 `show FILE --list` 查看存档章节，`show` 不接受 Core 或请求 JSON。完整报告和 `show` 结果均不含 `replay`。跨会话补算需另留 `replay` 或能复现原盘的输入。
- 只采用退出码为 0 的结果。失败时检查 stderr 的错误码和提示。有 `error.replay` 表示已起卦，用它继续查询。

使用 MCP 时，将 `replay` 原样传给同名工具的 `request`，另传 `query` 替换八字查询，或传 `yongshen` 更换六爻用神。`select` 接收路径数组。`show` 只接受完整报告对象，不读取本地文件。

## 如何回答

围绕用户的问题说明主要判断、依据和不确定性。区分原始记录、程序计算的盘面事实与自己的推断。默认无需评分或固定流派，避免仅凭单个神煞、关系或评分下结论。无需粘贴整份 JSON，也不要把术数推断表述为确定事实。

用户要求盲断或验证过往经历时，若已知相关背景，说明这些信息可能影响判断。将已知经历和从盘面推断的内容分开，不能把已知信息算作预测命中。

用户反馈实际经历后，对照原判断说明哪些符合、哪些有偏差、哪些还无法验证。判断有误就明确更正，不用已知结果改写先前的预测。
