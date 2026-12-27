# Divicast CLI

用 [divicast](https://github.com/wangsquirrel/divicast) 排八字和六爻。CLI 和 MCP 使用同一份请求模型、排盘实现与输出视图，分别启动。Python 3.12+，应用版本 0.3.0，依赖 PyPI 的 `divicast>=0.3.0,<0.4.0`。

## 快速使用

在仓库根目录执行以下命令。安装后可直接用 `divination-chart-cli`，也可以用 `uvx --from . divination-chart-cli` 一次性运行。

```sh
uv sync --locked
uv run divination-chart-cli --help
uv run divination-chart-cli bazi --birth 1995-08-15T14:30 --gender male --timezone Asia/Shanghai --at now
uv run divination-chart-cli liuyao --at 2026-07-19T16:30 --timezone Asia/Shanghai --lines 6 7 8 9 6 7
```

本版重新设计了命令与 JSON。请同步更新 [Skill](skills/divination-chart/SKILL.md)。旧命令的分散日期参数、数字性别、`--yaogua` 和 `sixline` 别名均不再使用。0–3 记录必须先核实来源和计数面，不能直接当作标准爻值。旧版说明留在 [历史资料](docs/archive/0.2/README.md)。

## 先取核心数据，再读细节

```sh
uv run divination-chart-cli liuyao --at now --random coins --save cast.json
uv run divination-chart-cli show cast.json --list
uv run divination-chart-cli show cast.json --line 2
uv run divination-chart-cli show cast.json --section relations.pairs
```

| 选择 | 结果 |
|---|---|
| 默认 | Core 1.0。保留原报告的字段路径，`meta` 标识盘种、视图版本和来源版本。`available_sections` 列出已计算章节，`additional_details` 提供部分详情入口。 |
| `--full` | divicast 标准报告 1.0，保留全部已请求字段和有意义的 null。 |
| `--section PATH` | 从完整报告里选一个 JSON 值，例如 `natal.shensha`、`'lines[1].origin.fushen'`。数组下标从 0 开始。 |
| `--line N` | 六爻爻位从 1 开始。返回完整 `line` 和本位实际 `change`。静爻的 `change` 为空。 |
| `--save FILE` | 额外保存同一次计算的完整报告。文件须不存在，默认无长期缓存。 |
| `--pretty` | 缩进显示，不改变返回的数据。 |

`--full`、`--section`、`--line` 互斥。`show FILE` 读取完整存档，`show -` 从 stdin 读取。只按序列化 Schema 校验和选取 JSON，不恢复对象，不重新排盘。Core 不能替代完整存档。缺失查询章节会返回 `SECTION_NOT_REQUESTED`，需要补算时用原输入创建新请求。复查随机盘请保留原报告，重用原时间、规则和 `line_values`。

## 选择起盘方式

```sh
uv run divination-chart-cli bazi --birth 1995-08-15T14:30 --gender male --timezone Asia/Shanghai --cycles 3 --flow-year 2026
uv run divination-chart-cli bazi --birth 1995-08-15T14:30 --gender female --timezone Asia/Shanghai --at 2026-07-19T00:00
uv run divination-chart-cli liuyao --month-day 卯 丙辰 --origin 遁 --variant 同人 --yongshen hidden:2
uv run divination-chart-cli liuyao --at now --coin-counts 3 2 1 0 3 2 --coin-side text
```

八字默认仅原局。用 `--at` 查生效运程，用 `--cycles` 展开大运，用 `--flow-year` 查立春至次年立春的分段和节月。只有 `--analysis` 会附加启发式评分和格局候选。

六爻必须明确选择起卦方式。时间用于装盘，只有 `--time-method` 会用时间本身取卦。铜钱计数和标准爻值都从初爻到上爻排列。

随机起卦只取单爻或字段时必须加 `--save FILE`。缺少保存位置会在起卦前返回错误。此规则也适用于 JSON 请求。Core 和完整报告本身包含六个爻值与时间依据，可直接取得。

当地钟表时间请配合 `--timezone` 指定 IANA 时区，由程序处理时差和历史夏令时。带偏移的输入按对应瞬间转换。已换算为排盘时间的输入可省略时区，程序会直接使用该时间，`now` 则取 UTC+8。夏令时回拨时，重复的出生或起卦时刻用 `--fold` 指明，重复的目标时刻用显式 UTC 偏移。真太阳时需安装 `solar-time` 扩展并给出时区和经度。

```sh
uv run --extra solar-time divination-chart-cli bazi --birth 1995-08-15T14:30 --gender male --timezone Asia/Shanghai --longitude 116.4074 --day-hour-basis apparent_solar
```

## 发现参数和字段

```sh
uv run divination-chart-cli --version
uv run divination-chart-cli bazi --help luck-start-method
uv run divination-chart-cli liuyao --help --all
uv run divination-chart-cli liuyao --help --json
uv run divination-chart-cli schema bazi --kind input --section rules
uv run divination-chart-cli schema liuyao --section lines
uv run divination-chart-cli schema bazi --kind report --section natal.shensha
uv run divination-chart-cli schema bazi --kind report --full
```

帮助介绍如何调用命令。`schema` 默认展示 Core 字段概览。完整字段用 `--kind report`，请求参数用 `--kind input`。查询数组结构用 `lines.origin`，读取报告中的值用 `'lines[1].origin'`。查询某种起卦输入用 `--kind input --section casting.coin_counts`。完整输入 Schema 描述静态约束，跨参数条件还会在接收请求时校验。

## JSON 请求

`--input FILE` 或 `--input -` 可搭配输出选项，不混用其他起盘参数。MCP 的 `request` 直接接收同一对象。规则关闭值在 CLI 写作 `off`，JSON 中使用 `null`。

```json
{"birth":{"at":"1995-08-15T14:30","gender":"male","timezone":"Asia/Shanghai"},"rules":{"day_rollover":"00:00"},"query":{"target_at":"2026-07-19T00:00","cycle_count":3}}
```

```json
{"time":{"month_day":["卯","丙辰"]},"casting":{"method":"hexagram","origin":"遁","variant":"同人"},"yongshen":"hidden:2"}
```

```sh
echo '{"time":{"at":"now"},"casting":{"method":"random","kind":"coins"}}' | uv run divination-chart-cli liuyao --input -
```

排盘和查阅成功时 stdout 只输出一个 JSON 值。失败时 stdout 为空，stderr 返回含 `error.code` 和 `error.message` 的 JSON，适用时附带 `field` 或 `hint`。错误输入返回 2，文件、依赖和运行错误返回 1。

随机起卦完成后，若所选用神或字段不存在，或保存失败，错误中的 `error.replay` 可直接传给 `liuyao --input -` 或 MCP 的 `request`。它保留原时间、规则和六个爻值，去掉无效用神，按已知爻值重新装盘。请保留原起卦方式记录，勿再次随机起卦。

## MCP

普通安装不加载 FastMCP。使用 `mcp` 扩展启动独立入口，默认 stdio，HTTP 默认仅监听本机。

```sh
uv run --extra mcp divination-chart-mcp
uv run --extra mcp divination-chart-mcp --transport streamable-http --port 8000
uv run --extra mcp divination-chart-mcp --transport sse
```

ASGI 入口为 `divination_chart_cli.asgi:app`。提供 `bazi`、`liuyao`、`show` 和 `schema` 工具。排盘默认返回 Core，`full=true` 返回标准报告。客户端保留完整对象后可传给 `show(report=...)`，每次查阅需回传完整报告。服务端不保存盘面或读取客户端路径。

只查一项时，可在排盘请求中直接指定 `section`，返回 `{"path": ..., "value": ...}`，或用 `line` 查询六爻。随机起卦的这两种局部结果额外包含 `replay`，将它传给 `liuyao` 的 `request` 即可按原时刻和爻值继续查询。要保留完整的铜钱或蓍草来源记录，请首次请求完整报告。

## Skill 与验证

使用 [Skill](skills/divination-chart/SKILL.md) 及其引用的两份指南，安装时保持目录完整，并选用与 CLI 一致的仓库提交。独立运行可用 `uvx --from git+https://github.com/wangsquirrel/divination-chart-cli@<ref> divination-chart-cli`，将 `<ref>` 替换成实际发布的版本标签或提交号。仅本地修改时请用仓库路径验证。

[测试分工与命令](tests/README.md)涵盖 CLI、MCP、输入和输出的一致性。
