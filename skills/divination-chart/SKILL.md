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
divination-chart-cli bazi --birth 1990-08-15T14:30 --gender male --at now
divination-chart-cli liuyao --at 2026-07-19T16:30 --lines 6 7 8 9 6 7
```

不确定参数时查 `bazi --help` 或 `liuyao --help`。单查一个参数用 `bazi --help luck-start-method`，枚举详情用 `--help --all`，机器读取用 `--help --json`。

## 按需取数

1. 先取默认的 Core，核对输入、规则和时间。无时区的显式时间按已归一化的钟面处理，`now` 未指定时区时按北京时间。用户只说“大约”且可能跨日、时辰或交节，保留不确定性。
2. 需要追问或随机起卦时，首次命令附加 `--save FILE`，使用本次任务独有的新文件名。stdout 仍是 Core，文件为同一次计算的完整报告。不要在共享位置长期保存出生信息。
3. `meta.available_sections` 列出已计算章节，`meta.additional_details` 只列部分详情入口。用 `show FILE --list`、`show FILE --section natal.shensha` 或 `show FILE --line 2` 查原盘。查完整字段用 `schema liuyao --kind report --section lines.origin`，查结构时省略数组下标。
4. 省略的章节可能未请求或已裁剪，`null` 表示未知或不适用，空数组表示没有对应项。缺少新的查询时段须重新发起计算。读取旧盘不得重摇。
5. 只采用退出码为 0 的 JSON。错误时根据 stderr 的 `error.code`、`field`、`message` 核对输入。若有 `error.replay`，将该对象作为六爻请求复用本次爻值。不要为绕过错误改用随机方式。

使用 MCP 时，`request` 对应 CLI 的 `--input` 请求。已知所需字段时直接传 `section` 或 `line`。要保存原盘，首次用 `full=true`，由客户端保留完整对象。`show(report=...)` 每次都要传回整份报告，不能传本地路径。随机卦的局部结果附 `replay`，追问时将其作为 `request`，勿重摇或重新取 `now`。

## 如何回答

按用户问题选择关键盘面事实，说明推断依据与不确定性。区分原始记录、库计算的关系和自己的解释。默认无需评分或固定的解读流派。无需粘贴整份 JSON，也不要把术数推断表述为确定事实。
