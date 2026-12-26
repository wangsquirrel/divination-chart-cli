# 测试分工

```sh
uv sync --locked --dev
uv run --no-sync python -m pytest
uv sync --locked --dev --all-extras
uv run --no-sync python -m pytest
```

第一组验证基本安装，MCP 和真太阳时用例按依赖跳过。第二组验证所有扩展，包括独立 stdio 子进程。

- `test_cli.py` 覆盖真实进程的帮助、输入、错误、文件、存档复用和 Schema。
- `test_bazi.py`、`test_liuyao.py` 检查实际工厂调用、逐盘规则、原始报告与 Core 选择。
- `test_mcp.py` 通过客户端检查两种入口输出、无效参数拒绝和随机起卦边界。
- `skill_cases/` 保存人工场景。不要把验收条件作为用户提问的一部分。

历法和排盘算法的独立基准由 divicast 库维护。此处只固定少量可核对的代表盘，验证应用层传参和输出，不复制算法表。
