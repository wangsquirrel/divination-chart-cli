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

## 无状态地继续查询

`bazi` 和 `liuyao` 默认返回 Core 1.1，顶层 `replay` 是同一盘种可再次使用的精简请求。每条命令独立运行，无需服务器会话或存档。只将 `replay` 的值传给原命令的 `--from-replay JSON`。

```sh
uv run divination-chart-cli bazi --birth 1995-08-15T14:30 --gender male --timezone Asia/Shanghai
uv run divination-chart-cli bazi --from-replay '{"birth":{"at":"1995-08-15T14:30","gender":"male","timezone":"Asia/Shanghai"}}' --flow-years 2021 2026-2028
uv run divination-chart-cli liuyao --at now --random coins --section replay | uv run divination-chart-cli liuyao --from-replay - --line 2
```

- 不加新查询参数时，按原请求计算。八字追加 `--at`、`--cycles`、`--flow-year`、`--flow-years`、`--relations-through` 或 `--analysis` 会整体替换原查询，六爻可用 `--yongshen` 更换用神。只调整输出选项会保留原查询。
- 重放不能附加出生、时间依据、起卦方法或规则等参数。动态时刻已固定，随机卦转成当次实际六值。原请求中的非随机方法保留。重放对象中出现 `now` 或随机方法会报错。
- 重放省略默认值，显式关闭原本启用的规则会保留 `null`。复现以相同库版本、时区数据和默认规则为前提。要保留原始记录请保存单盘报告。
- `replay` 可能含出生信息。可用 `--from-replay -` 通过标准输入传入该对象，避免在命令行和历史中暴露资料。

## 选择字段和查阅存档

```sh
uv run divination-chart-cli liuyao --at now --random coins --save cast.json
uv run divination-chart-cli show cast.json --list
uv run divination-chart-cli show cast.json --line 2
uv run divination-chart-cli show cast.json --section relations.pairs
```

| 选择 | 结果 |
|---|---|
| 默认 | `meta` 标识盘种、视图版本和来源版本。`available_sections` 列出已计算章节，`additional_details` 提供部分详情入口。 |
| `--full` | 单盘返回 divicast 标准报告 1.0，保留全部已请求字段和有意义的 null。报告不含 CLI 的 `meta` 或 `replay`。 |
| `--section PATH` | 取一个完整字段的原始值，如 `natal.shensha`、`'lines[1].origin.fushen'`。支持中文键，如启用 `--analysis` 后可取 `heuristic_analysis.wuxing.items.木.score`。数组下标从 0 开始。排盘时 `--section replay` 单独输出请求。 |
| `--select PATH...` | 从 Core 选一个或多个字段，始终保留层级。数组省略下标，如 `--select lines.position lines.origin.ganzhi`。顺序、空数组和 null 保持不变。 |
| `--full --select PATH...` | 从完整数据选取字段，如 `--full --select natal.shensha natal.taiyuan`。 |
| `--line N` | 六爻爻位从 1 开始。返回完整 `line` 和本位实际 `change`。静爻的 `change` 为空。 |
| `--save FILE` | 额外保存同一次计算的完整报告。文件须不存在，默认无长期缓存。 |
| `--pretty` | 缩进显示，不改变返回的数据。 |

`--section`、`--select`、`--line` 和 `--list` 互斥，其中只有 `--select` 可以与 `--full` 组合。局部查询通常只返回所选内容，需要同时保留重放依据可用 `--select replay natal.pillars`。

排盘时只能整体选取 `replay`。CLI 和 MCP 都会拒绝 `replay.birth` 等子路径，以免重放时丢失非默认规则或查询范围。仅查看出生时间可用 `--select birth.at`。查询结构时仍可用 `schema bazi --section replay.birth`。

同时需要重放请求和完整报告专有字段时，先取本次查询的 `replay`，再将其值传给同一盘种的 `--from-replay - --full --select`，只列详情字段。MCP 将该值传给 `request`，设置 `full=true`，用 `select` 选择详情。随机起卦后若错误已附 `error.replay`，直接复用该值，勿重摇。

`show FILE` 读取完整存档，`show -` 从 stdin 读取。只按序列化 Schema 校验和选取 JSON，不重新排盘，也不从报告反推 `replay`。未请求的章节返回 `SECTION_NOT_REQUESTED`。

## 选择起盘方式

```sh
uv run divination-chart-cli bazi --birth 1995-08-15T14:30 --gender male --timezone Asia/Shanghai --cycles 3 --flow-year 2026
uv run divination-chart-cli bazi --birth 1995-08-15T14:30 --gender female --timezone Asia/Shanghai --at 2026-07-19T00:00
uv run divination-chart-cli liuyao --month-day 卯 丙辰 --origin 遁 --variant 同人 --yongshen hidden:2
uv run divination-chart-cli liuyao --at now --coin-counts 3 2 1 0 3 2 --coin-side text
```

八字默认仅原局。用 `--at` 查生效运程，用 `--cycles` 展开大运。只有 `--analysis` 会附加启发式评分和格局候选。

| 年度查询 | 结果 |
|---|---|
| `--flow-year 2027` | `period` 从立春到下一立春，含交运分段和十二节月。 |
| `--flow-years 2021 2026-2028` | `periods` 按年份去重升序，范围含首尾。只起一次盘，逐年保留干支、十神、各交运分段及关系。单个年份也返回数组。 |

两者互斥，都能与时点和大运组合。按年份比较时可用 `--select periods.annual.year periods.annual.pillar periods.segments`。多流年查询不生成单盘存档，不支持 `--save` 或单独的 `--full`。用 `--full --select periods.months` 查看各年十二节月，或重放后指定 `--flow-year YEAR` 细查一年。

六爻必须明确选择起卦方式。时间用于装盘，只有 `--time-method` 会用时间本身取卦。铜钱计数和标准爻值都从初爻到上爻排列。

随机起卦时，`--line` 和 `--select` 的结果也附 `replay`，`--section` 查询盘面字段时返回 `path`、`value` 和 `replay`。无需强制保存。若需保留摇卦来源或蓍草操作记录，可在首次起卦时加 `--save FILE`。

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

`--input FILE` 或 `--input -` 读取新请求，只可搭配输出选项。MCP 的 `request` 直接接收同一对象。多流年在 JSON 中写作 `"flow_years": [2026, 2027]`，放在 `query` 内。规则关闭值在 CLI 写作 `off`，JSON 中使用 `null`。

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

字段名有误时，CLI 和 MCP 在 `error.hint` 中提示相近路径或当前层级的可用字段，保留原查询路径供核对。比如流月起点用 `period.months.start.at`，交运分段起点用 `period.segments.start_at`。请核对后重新查询，程序不会自动替换字段。

随机起卦完成后，若所选用神或字段不存在，或保存失败，错误中的 `error.replay` 可直接传给 `liuyao --from-replay` 或 MCP 的 `request`。它保留原时间、非默认规则和六个爻值，去掉无效用神，按已知爻值重新装盘。勿再次随机起卦。

## MCP

普通安装不加载 FastMCP。使用 `mcp` 扩展启动独立入口，默认 stdio，HTTP 默认仅监听本机。

```sh
uv run --extra mcp divination-chart-mcp
uv run --extra mcp divination-chart-mcp --transport streamable-http --port 8000
uv run --extra mcp divination-chart-mcp --transport sse
```

ASGI 入口为 `divination_chart_cli.asgi:app`。提供 `bazi`、`liuyao`、`show` 和 `schema` 工具。排盘默认返回 Core，`full=true` 返回标准报告。客户端保留完整对象后可传给 `show(report=...)`，每次查阅需回传完整报告。服务端不保存盘面或读取客户端路径。

重放时将 `replay` 作为 `request`。追加查询时，八字在 `request` 同级传 `query` 替换原查询，六爻可传 `yongshen`。用 `section` 获取 `{"path": ..., "value": ...}`，用 `line` 查询六爻，用 `select` 传字段路径数组。与 CLI 一样，`full=true` 可搭配 `select` 从完整数据选字段。

## Skill 与验证

使用 [Skill](skills/divination-chart/SKILL.md) 及其引用的两份指南，安装时保持目录完整，并选用与 CLI 一致的仓库提交。独立运行可用 `uvx --from git+https://github.com/wangsquirrel/divination-chart-cli@<ref> divination-chart-cli`，将 `<ref>` 替换成实际发布的版本标签或提交号。仅本地修改时请用仓库路径验证。

[测试分工与命令](tests/README.md)涵盖 CLI、MCP、输入和输出的一致性。
