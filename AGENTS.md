# Divicast CLI 仓库约定

- 本项目使用公开的 PyPI divicast 0.3.x。CLI 与 MCP 独立启动，共用请求、工厂调用和字段视图。禁止把本机路径写进包依赖或锁文件。
- `requests.py` 校验调用协议，`charts.py` 选择 divicast 公开工厂和规则，`views.py` 选择字段，`schema.py` 从模型和同一份字段选择生成结构。排盘规则与历法算法留在 divicast。
- `cli.py` 处理命令行和 JSON 文件，`options.py` 维护参数及简短帮助。成功时 stdout 只输出单份结果，错误 JSON 写入 stderr。MCP 在 `mcp_server.py` 中注册工具，不允许远程访问本机文件。FastMCP 和真太阳时依赖分别属于可选扩展。
- 保留完整报告的有意义空值，默认仅返回 Core。只有显式 random 才随机起卦。show 只查阅完整 JSON，不从报告反序列化排盘对象，不从存档重算。
- 修改参数或视图时同步更新 README、Skill、类型说明与契约测试。Skill 保留调用场景、字段路径和解释边界，长篇方法资料不随通用 Skill 加载。
- 版本由 pyproject.toml 管理。使用 `uv sync --locked --dev --all-extras` 和 `uv run --no-sync python -m pytest` 验证。普通 CLI 还需在未安装扩展的隔离环境中验证。不要在未获明确授权时推送、发布或更改部署。
