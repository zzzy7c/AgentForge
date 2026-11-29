# 阶段2使用与验收

当前实现仅接入阶段0冻结的 `zzzy7c/test` 三个 Issue 与 bundle，不访问远程仓库、不调用真实模型、不发布。默认 Worker 仍为阶段1 Fake；配置镜像后，在 Fake 图之前运行真实容器基线，结束后保存 Diff 事件并清理工作树。Fake 节点仍有 simulated 标识，其 awaiting_approval 不代表真实修复通过。

准备依赖镜像（联网安装与执行分离）：

```powershell
docker build -f docker/stage2/Dockerfile -t agentforge-stage2:1 .
$env:AGENTFORGE_TOOL_IMAGE = docker image inspect agentforge-stage2:1 --format '{{.Id}}'
.\.agentforge\stage1-clean\Scripts\python -m agentforge.worker
```

只接受不可变 sha256 image ID。宿主 Python 依赖继续使用 requirements-stage1.lock；镜像依赖来自 requirements-stage0.lock，基础镜像固定 digest。Linux 镜像安装可行不等于支持 Linux 宿主 Worker。

显式验收入口（需 Docker；不加入无网络默认 pytest）：

```powershell
.\.agentforge\stage1-clean\Scripts\python scripts/verify_stage2.py
.\.agentforge\stage1-clean\Scripts\python scripts/verify_stage2_faults.py
.\.agentforge\stage1-clean\Scripts\python scripts/verify_stage2_symlinks.py
.\.agentforge\stage1-clean\Scripts\python scripts/verify_stage1.py --evidence docs/stage2/evidence/regression
```

工作副本位于数据目录 tools/managed.git，独立 detached worktree 位于 tools/worktrees/<run_id>，base SHA 固定。工具只允许读取 app.py/test_regression.py，修改 app.py；使用单一精确文本替换，不接收 Shell、任意 Git 补丁或验证命令。搜索为有限文本搜索。未来扩展仓库必须由受信配置扩展白名单，不让模型修改。

容器只读挂载任务目录，非 root，禁网、只读根、cap-drop ALL/no-new-privileges，CPU=1、内存/交换上限256m、PID上限64。/tmp 为32m noexec tmpfs。回归和 Lint 命令固定；运行期不安装依赖。镜像准备有网络，测试运行无网络。

工具时限最多120秒，监督循环检查取消/总截止/租约。rm --force 停止容器 cgroup；查询确认容器不存在后才删除活动登记。登记在 create 前写入，因此 Worker 被杀后新 Worker 先回收登记容器，再领取任务。不删除 worker.lock。无法确认停止时保留登记，任务 needs_attention，新领取前持续拒绝执行；Docker 恢复后重启 Worker 可重新核对。不要人工删 active-container.json 绕过此保护。

报告保存为业务事件（baseline_result、tool_stopped、workspace_diff、workspace_cleaned）；现有 API 可查询。日志最多末尾200行/64KiB，Docker 日志驱动上限1MiB；Diff 含基线和SHA256。Worker 结果提交沿用租约校验。托管CI未运行；Docker故障测试须显式执行。

符号链接验收需要当前Windows允许创建符号链接（本机通过开启开发者模式解决1314）。显式脚本遇到权限不足直接失败，不能计作通过；实际补验结果见 evidence/symlinks.json。阶段2已完成验收，其他未测平台与强化故障边界见 REPORT.md。

审查修复后，遗留登记检查不依赖 AGENTFORGE_TOOL_IMAGE，即使删除该配置也不能绕过回收。创建/启动/查询/日志命令前后检查取消，create期间取消后不再start；执行期CLI每次最多2秒并共享工具总deadline，移除与停止确认共享6秒清理预算。SQLite guard锁等待最多0.5秒。Docker不可用时保留登记，不能把超时当作已停止。
