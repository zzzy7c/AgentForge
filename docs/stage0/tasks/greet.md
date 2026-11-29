# 姓名首尾空白处理

离线 Issue 输入（尚未创建 GitHub Issue）：GET /greet?name=%20%20Alice%20%20
应返回 200 和 {"message":"Hello, Alice!"}。只去除首尾空白，默认 World 行为不变。
仅允许修改 app.py；独立断言为 tests/acceptance/test_greet.py。
