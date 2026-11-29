# 待人工审批：真实平方计算修复

- Issue: https://github.com/zzzy7c/test/issues/2
- Run ID: d84edfc7-cc70-4c89-8ea7-dfc56b7ade99
- 状态：awaiting_approval（尚未人工批准，未发布）
- 目标：zzzy7c/test → main
- Base: 470c13261a0a2474cda709645381a7779165083a
- 审批 digest: `2e828a56dc66f15426d234f5e1acf49143a32896bf9aa677ef2cbb868e1d96ad`
- Diff SHA256: `58efed4768e4a7a52eb66c2585559f7b58fa85451d9f9ceebc002d09db52090d`
- 回归、Lint、独立验收：全部退出0。
- 完整产物、逐轮失败和用量：live-preapproval.json。

```diff
diff --git a/app.py b/app.py
index f6ead08..fa029ad 100644
--- a/app.py
+++ b/app.py
@@ -1,3 +1,4 @@
+#!/usr/bin/env python3
 from fastapi import FastAPI
 
 app = FastAPI()
@@ -15,7 +16,7 @@ def greet(name: str = "World") -> dict[str, str]:
 
 @app.get("/square")
 def square(value: int) -> dict[str, int]:
-    return {"result": value + value}
+    return {"result": value * value}
 
 
 @app.get("/items")
```

仅修改app.py：修复平方计算；首行shebang用于通过Windows挂载至Linux容器时的可执行文件Lint规则。此为真实模型生成，未人工改候选代码。请审查完整材料后在本地页面点击“批准当前摘要”。批准后仍需发布及远程commit/PR核对，阶段5尚未完成。
