# Divicast CLI 仓库约定

- 本项目使用公开的 PyPI divicast 0.3.x。CLI 与 MCP 独立启动，共用请求、工厂调用和字段视图。禁止把本机路径写进包依赖或锁文件。
- `requests.py` 校验调用协议，`charts.py` 选择 divicast 公开工厂和规则，`query.py` 统一处理 CLI 和 MCP 查询，`views.py` 定义字段选择，`core.py` 组装 Core 视图。排盘规则与历法算法留在 divicast。
- `schema.py` 从 divicast 随包发布的报告 Schema 读取规则选项和存档结构，结合请求模型和字段选择生成 Core Schema。版本、帮助和存档查询应避免加载排盘模块。升级依赖时核对随包 Schema、运行时报告模型及帮助中的枚举和默认值。
- `cli.py` 处理命令行和 JSON 文件，`options.py` 维护参数及简短帮助。成功时 stdout 只输出单份结果，错误 JSON 写入 stderr。MCP 在 `mcp_server.py` 中注册工具，不允许远程访问本机文件。FastMCP 和真太阳时依赖分别属于可选扩展。
- 各次调用无状态。新盘 Core 中的 `replay` 可直接作为原盘种的请求，省略默认值，保留有意义的 null，固定动态时间和随机结果。重放用原子命令的 `--from-replay`，只替换查询范围或用神。只有显式 random 才随机起卦。
- `show` 只查阅标准报告 JSON，不反序列化或重算。多流年用同一命盘逐年调用 `chart.luck.period`，保留每个分段的关系。多流年摘要不作为单盘标准报告保存。
- 修改参数或视图时同步更新 README、Skill、类型说明与契约测试。Skill 保留调用场景、字段路径和解释边界，长篇方法资料不随通用 Skill 加载。
- 版本由 pyproject.toml 管理。使用 `uv sync --locked --dev --all-extras` 和 `uv run --no-sync python -m pytest` 验证。普通 CLI 还需在未安装扩展的隔离环境中验证。不要在未获明确授权时推送、发布或更改部署。
