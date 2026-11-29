# 修复平方计算

离线 Issue 输入（尚未创建 GitHub Issue）：GET /square?value=5 错误返回 10。
应返回 25；-3 返回 9，0 返回 0，原有 value=2 行为保留。
仅允许修改 app.py；独立断言为 tests/acceptance/test_square.py。
