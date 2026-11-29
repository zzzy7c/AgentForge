# 阶段1：离线任务生命周期

2026-11-29 阶段1已完成验收：30项测试及静态检查通过，包含真实 API/Worker、默认租约、四个强杀窗口、存储故障与离线隔离验证。详见 [正式报告](REPORT.md) 和 [机器证据](evidence/summary.json)。[早期检查记录](REVIEW.md) 保留实现阶段的历史结论。

## 与阶段0的核对

实施前仓库只有阶段0的 fixtures、测试和脚本，与 PLAN.md 一致。沿用 Python 3.12、FastAPI/Pydantic、状态名称；新增 LangGraph、SQLite checkpointer 和 Uvicorn。阶段0锁文件保持原样，阶段1完整依赖冻结到 requirements-stage1.lock，当前安装目标为 Windows/Python 3.12，未宣称跨平台运行通过。

## 两进程启动（当前 Windows 环境已启动验证）

在仓库根目录使用 PowerShell，两个终端必须指向相同的绝对数据目录：

```powershell
.\.venv\Scripts\python -m pip install -r requirements-stage1.lock
$env:AGENTFORGE_DATA_DIR = Join-Path (Get-Location) '.agentforge'
.\.venv\Scripts\python -m uvicorn agentforge.api:create_app --factory --host 127.0.0.1 --port 8000
```

第二个终端：

```powershell
$env:AGENTFORGE_DATA_DIR = Join-Path (Get-Location) '.agentforge'
.\.venv\Scripts\python -m agentforge.worker
```

默认数据目录为当前工作目录下 `.agentforge`；唯一环境配置为 `AGENTFORGE_DATA_DIR`。API 不运行任务，Worker 不提供 HTTP 服务。不需要模型或 GitHub 密钥。勿删除正在使用的 worker.lock，数据目录仅支持本机磁盘，不支持多主机共享。

提交示例：

```powershell
$run = Invoke-RestMethod http://127.0.0.1:8000/runs -Method Post -ContentType 'application/json' -Body '{"issue_url":"https://github.com/zzzy7c/test/issues/1"}'
Invoke-RestMethod "http://127.0.0.1:8000/runs/$($run.id)"
```

## 接口与数据

| 接口 | 行为 |
| --- | --- |
| POST /runs | 提交 Issue URL，201 返回 Run 与唯一 ID |
| GET /runs?limit=100&offset=0 | 分页查询任务 |
| GET /runs/{id} | 当前业务状态 |
| GET /runs/{id}/events?after=0&limit=100 | 按任务递增序号分页查询事件 |
| GET /runs/{id}/artifacts | 四个节点的结构化模拟结果与 SHA256 |
| POST /runs/{id}/cancel | 排队/等待审批/中断立即取消，运行中请求取消 |
| POST /runs/{id}/resume | 仅 needs_attention 可重新排队 |

非法转换返回409，未知任务404，输入校验失败422。没有任意状态修改、审批或发布接口。URL 仅作离线输入保存，不请求 GitHub，不固定或伪造真实 base SHA/Issue 快照。

`business.sqlite3` 中 runs 是状态事实来源，events 按 run_id + seq 唯一，artifacts 按 run_id + node 唯一。节点结果及完成事件在同一事务写入。`checkpoints.sqlite3` 单独保存 LangGraph 进度，thread_id 为 run_id。Fake Provider 串行执行 planner → coder → tester → reviewer，停在 awaiting_approval；所有结果明确标记 simulated，usage 为未知，不生成真实 Diff、执行测试或发布。

## 互斥、取消与恢复

Worker 持有跨进程 OS 文件锁后才能领取任务及读写 checkpoint；SQLite BEGIN IMMEDIATE、唯一运行索引和 owner/租约条件共同保护业务状态。默认心跳间隔10秒、租约30秒、轮询1秒、单次执行预算900秒；可由代码内 Settings 显式传入。实时仍存活但阻塞的 Worker 保留文件锁，其他 Worker 不会强抢执行；当前 Fake 节点立即返回，未来外部工具必须自行实现超时终止。

终止 Worker 后由另一个/重启的 Worker 在租约到期后识别中断，将任务置 needs_attention（已有取消请求则 cancelled），不会自动重跑。显式 resume 后从 checkpoint 的待执行节点继续；若在业务提交后、checkpoint 提交前崩溃，节点重放复用业务产物，不重复完成事件。最后 checkpoint 完成而业务尚未完成的情况只补业务最终状态。取消、超时与租约检查在节点执行前后进行；取消请求后的节点结果不会提交，也不会进入下一节点。failed/cancelled 终态不能恢复；可重新提交新任务。

## 错误原因与存储故障

`Run.error` 与终态事件保存受控原因码：`cancelled`、`task_timeout`、`lease_lost`、`node_error`、`storage_error`。超时/普通节点异常进入 failed，取消进入 cancelled，存储写入结果不确定进入 needs_attention；租约失效在 Worker 退出并释放文件锁后由后继 Worker 识别。失去所有权的旧 Worker 不能提交结果。

Provider/节点异常在进入 LangGraph 前即被替换为受控文本，防止 checkpoint 存入原始异常。checkpoint 写入失败后的恢复总是交给 LangGraph 协调 pending writes，不以 snapshot.next 为空判定整个任务已经完成。checkpoint 使用同步持久化边界。

## 测试与验收入口

遗留补齐的责任阶段、用例与通过条件见 [补充验收计划](ACCEPTANCE.md) 和 [总规划](../PLAN.md)。阶段1用例现已逐项验收通过，结果见正式报告；阶段2、3承接项仍为后续计划。

已提供 tests/unit/test_stage1.py，覆盖离线生命周期、持久化、排队、非法状态、取消、租约恢复、产物幂等和文件锁互斥。后续检查已实际运行双 Worker 互斥和节点强杀/重启演练；剩余范围见检查记录，不能以同进程测试代替所有进程故障证据。

```powershell
.\.venv\Scripts\python -m pytest -q tests/unit/test_stage1.py
```

LangGraph 用法依据官方 [StateGraph.compile](https://reference.langchain.com/python/langgraph/graph/state/StateGraph/compile) 与 [SqliteSaver](https://reference.langchain.com/python/langgraph.checkpoint.sqlite/SqliteSaver)；当前锁版本下单元测试和实际进程流程通过；跨环境兼容性未验证。


版本化验收入口（依赖安装与离线运行分开）：

```powershell
.\.venv\Scripts\python -m venv .agentforge/stage1-clean
.\.agentforge\stage1-clean\Scripts\python -m pip install -r requirements-stage1.lock
.\.agentforge\stage1-clean\Scripts\python scripts/verify_stage1.py
```

验收器在子进程启动时载入 `tests/offline/sitecustomize.py`，通过 Python audit hooks 拒绝非 loopback 的 socket/DNS 操作，并实际尝试外连确认阻断生效；HTTP API/Worker 仍可通过本机 loopback 联调。子进程环境采用允许列表，不传入模型/GitHub 凭证。此为本阶段 Python 进程的离线测试约束，不是系统防火墙或原生程序沙箱。

`scripts/stage1_worker_fixture.py` 为私有测试子进程：可控停在四个崩溃窗口后由测试父进程强杀，控制入口不进入正常 API/Worker。`STAGE1_EVIDENCE_DIR` 仅用于测试输出；验收器 `--evidence` 可指定证据目录，默认 `docs/stage1/evidence`。测试进程和等待均有时间上限，结束后清理。默认 pytest 含真实子进程与30秒租约用例，完整运行约2分钟。

`.github/workflows/stage1.yml` 采用 Windows/Python 3.12，安装阶段1锁文件后执行同一验收器并上传证据。托管 Actions 是否通过需以远程实际运行结果为准。
