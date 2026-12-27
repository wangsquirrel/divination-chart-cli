---
name: divination-chart
description: 使用 Divicast CLI 或 MCP 排八字、查原局大运流年、起六爻、核对铜钱记录、读取已有盘面 JSON，并按用户问题解读。适用于排盘、解盘、起卦、解卦和复核已有结果。
---

# 用 Divicast 获取盘面

先判断用户要排新盘、查看已有盘面，还是补算另一个时期。已有完整报告时先复用。只追问会影响结果且缺失的输入。

| 任务 | 命令 | 按需参考 |
|---|---|---|
| 出生信息、原局、大运、流年 | `bazi` | [八字](references/bazi.md) |
| 铜钱、爻值、卦名、古例、起卦 | `liuyao` | [六爻](references/liuyao.md) |
| 已有报告、单爻或字段 | `show` | 按盘种查字段说明 |
| 确认请求、视图或字段 | `schema` | `--kind input`、`core` 或 `report` |

## 调用

本指南对应 `divination-chart-cli` 0.3.x 和 `divicast` 0.3.x。首次使用先检查 `divination-chart-cli --version`。仓库内开发使用 `uv run divination-chart-cli`。独立安装可用 `uvx --from git+https://github.com/wangsquirrel/divination-chart-cli@<ref> divination-chart-cli`，将 `<ref>` 换成安装本 Skill 的同一提交或标签。版本不符时说明问题，勿猜测旧参数含义。

```sh
divination-chart-cli bazi --birth 1995-08-15T14:30 --gender male --timezone Asia/Shanghai --at now
divination-chart-cli liuyao --at 2026-07-19T16:30 --timezone Asia/Shanghai --lines 6 7 8 9 6 7
```

不确定参数时查 `bazi --help` 或 `liuyao --help`。单查一个参数用 `bazi --help luck-start-method`，枚举详情用 `--help --all`，机器读取用 `--help --json`。

## 按需取数

1. 用户给出地点和当地钟表时间时，用 `--timezone` 指定当地时区，让程序处理时差和历史夏令时。仅当时间已换算为排盘时间时才省略时区，避免重复换算。`now` 未指定时区时取北京时间。时间不精确且可能跨日、时辰或交节时，保留不确定性。
2. 先看默认的 Core。预计用户会继续查询同一盘面，或本次要随机起卦时，首次排盘加 `--save FILE`，用独立文件名保存完整报告。不要在共享位置长期保存出生信息。
3. `meta.available_sections` 列出已计算章节，`meta.additional_details` 只列部分详情入口。用 `show FILE --list`、`show FILE --section natal.shensha` 或 `show FILE --line 2` 查原盘。查完整字段用 `schema liuyao --kind report --section lines.origin`，查结构时省略数组下标。
4. `show` 只读 `--save` 或 `--full` 生成的完整报告，不能传 Core 或 `--input` 的请求 JSON。Core 省略的字段先查存档，未计算的时段用原始输入和规则补算。读取旧盘不得重摇。`null` 表示未知或不适用，空数组表示没有对应项。
5. 只采用退出码为 0 的 JSON。错误时根据 stderr 的 `error.code`、`field`、`message` 核对输入。若有 `error.replay`，将该对象作为六爻请求复用本次爻值。不要为绕过错误改用随机方式。

使用 MCP 时，`request` 对应 CLI 的 `--input` 请求。已知所需字段时直接传 `section` 或 `line`。要保存原盘，首次用 `full=true`，由客户端保留完整对象。`show(report=...)` 每次都要传回整份报告，不能传本地路径。随机卦的局部结果附 `replay`，追问时将其作为 `request`，勿重摇或重新取 `now`。

## 如何回答

围绕用户的问题说明主要判断、依据和不确定性。区分原始记录、程序计算的盘面事实与自己的推断。默认无需评分或固定流派，避免仅凭单个神煞、关系或评分下结论。无需粘贴整份 JSON，也不要把术数推断表述为确定事实。

用户反馈实际经历后，对照原判断说明哪些符合、哪些有偏差、哪些还无法验证。判断有误就明确更正，不用已知结果改写先前的预测。
