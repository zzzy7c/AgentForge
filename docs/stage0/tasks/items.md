# 列表长度参数校验

离线 Issue 输入（尚未创建 GitHub Issue）：GET /items 的 limit 仅允许 1—100（含边界）。
-1、0、101 必须返回 422；1、100 返回 200 及对应长度的列表；默认 10。
仅允许修改 app.py；独立断言为 tests/acceptance/test_items.py。
