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
- `test_replay.py` 验证重放的确定性、精简规则和可替换的查询范围。覆盖特殊时刻、六爻起卦来源和随机卦不重摇。
- `test_queries.py` 对比同一命盘的多流年和各次单年查询，检查交运边界、嵌套数组和保留空值的字段选择。
- `test_schema.py` 遍历两种盘的 input、core、report 结构，检查简要查询、完整子 Schema 和定长数组。
- `test_mcp.py` 通过客户端检查两种入口输出、随机卦局部查询和复用，并验证校验错误与服务端日志不含原始出生信息。
- `skill_cases/` 保存人工场景。不要把验收条件作为用户提问的一部分。

历法和排盘算法的独立基准由 divicast 库维护。此处只固定少量可核对的代表盘，验证应用层传参和输出，不复制算法表。
