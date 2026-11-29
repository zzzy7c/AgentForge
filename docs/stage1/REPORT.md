# 阶段1验收报告

日期：2026-11-29。范围仅为阶段1：离线 API、持久化、串行工作流、Worker、取消与恢复。不调用真实模型、不读取或发布 GitHub Issue、不包含页面及阶段2工具执行。

## 代码与规划核对、修复

实施前已有 API/Worker 主流程及15项测试，但尚未满足新增错误分类、版本化故障驱动、默认租约、干净环境及离线隔离要求。因此先将阶段1转为进行中，再补齐实现与验收。

- 新增受控原因码：cancelled、task_timeout、lease_lost、node_error、storage_error；错误可从 API 和事件识别。存储结果不确定时 needs_attention；不可恢复的节点错误/超时 failed，取消 cancelled。
- 在异常进入 LangGraph 之前脱敏，防止原始异常写进 checkpoint；业务数据库、checkpoint 文件和捕获日志均纳入伪密钥检查。
- 使用同步 checkpoint 持久化。故障测试发现 snapshot.next 为空仍可能有待恢复的 pending writes；恢复现统一调用 LangGraph 协调，已完成的节点由 checkpoint/业务产物去重，不再把空 next 当作任务完成。
- 新增私有故障子进程、HTTP/强杀测试和版本化验收器；加入最小 Windows CI 配置。故障控制没有进入平台 API。

## 环境、入口与证据

当前环境：Windows 11、Python 3.12.7。使用 `.venv/Scripts/python -m venv .agentforge/stage1-clean` 新建虚拟环境，再由其 Python 安装 requirements-stage1.lock。未复用开发环境 site-packages；pyvenv.cfg 的 include-system-site-packages 为 false。

正式复现入口：

```powershell
.\.venv\Scripts\python -m venv .agentforge/stage1-clean
.\.agentforge\stage1-clean\Scripts\python -m pip install -r requirements-stage1.lock
.\.agentforge\stage1-clean\Scripts\python scripts/verify_stage1.py
```

使用当前已安装环境复跑时，只需最后一条命令。原有独立行为测试仍由阶段0红绿验证器收集，默认 pytest 不执行故意失败的演示验收测试。

证据：[机器摘要及源码摘要](evidence/summary.json)、[外连拒绝探测](evidence/check-0.txt)、[依赖检查](evidence/check-1.txt)、[完整依赖快照](evidence/check-2.txt)、[测试结果](evidence/check-3.txt)、[Lint](evidence/check-4.txt)、[格式](evidence/check-5.txt)、[类型检查](evidence/check-6.txt)、[编译](evidence/check-7.txt)。命令退出码及耗时位于机器摘要。源码 SHA256 将结果关联到执行时的 Python 文件。[最终一致性核对](evidence/integrity.json) 确认源码摘要匹配、安装依赖与锁文件一致及所有命令退出码为0。

## 原有阶段1标准

| 标准 | 结果 | 验证依据 |
| --- | --- | --- |
| 唯一任务ID、queued 到 awaiting_approval、重启后历史可查 | 通过 | 单元测试 test_api_persistence_and_offline_completion；真实 HTTP 提交与 API 进程重启，default_lease.json |
| 单任务排队、两个 Worker 不重复领取 | 通过 | 活跃 Worker 持续超过默认30秒租约仍独占；另一任务保持 queued；随后强杀及默认租约失效演练 |
| 非法状态转换、排队取消、运行取消 | 通过 | HTTP 409/422、立即排队取消、受控节点取消以及事务并发取消测试；不进入后续节点/发布 |
| 节点强杀后边界恢复、事件/产物幂等 | 通过 | 四个确定性崩溃窗口均真正强杀进程，恢复后完成事件及产物各4份，无重复 |
| 无密钥、无外网依赖的确定性测试 | 通过（Python 测试范围） | 干净环境、子进程凭证允许列表、Python socket/DNS 拒绝策略和实际外连探测；loopback HTTP 联调正常 |
| 受控错误分类及脱敏 | 通过 | 超时、取消、租约、节点异常、存储异常分别验证；业务记录、checkpoint 字节及捕获日志无伪密钥 |
| 版本化驱动、默认租约、关键窗口 | 通过 | scripts/verify_stage1.py、scripts/stage1_worker_fixture.py 及进程证据 |
| 新环境重装、离线检查及隔离证据 | 通过（本机等价隔离运行） | 独立虚拟环境、锁文件安装、依赖快照与全部检查通过；托管 CI 未触发，不标记为远程通过 |
| 业务事务/checkpoint 失败不产生虚假成功 | 通过 | 提交失败原子回滚、checkpoint 写入失败 needs_attention，显式恢复后只补未确认边界 |

## 补充标准逐项结果

| 编号 | 结果 | 用例及证据 |
| --- | --- | --- |
| S1-01 | 通过 | test_safe_error_codes 的4种注入；API错误字段及事件原因可区分，失效 owner 的边界校验拒绝写入 |
| S1-02 | 通过 | 同一用例注入伪密钥异常，扫描业务记录、所有 SQLite 文件及 caplog；workflow 在 checkpoint 持久化前替换异常 |
| S1-03 | 通过 | test_default_lease_and_live_competitor；[PID、执行中快照与排队快照](evidence/default_lease.json) |
| S1-04 | 通过 | 同上，使用默认30秒租约、10秒心跳、1秒轮询；失效后两次轮询加0.5秒采样容差内识别，过期前不重领，显式恢复成功；证据保存截止和识别时间 |
| S1-05 | 通过 | test_http_running_cancel；[HTTP取消证据](evidence/http_cancel.json)；test_simultaneous_cancel_and_completion 通过屏障并发提交和取消，事务顺序决定是否保留已完成节点，下一节点始终被阻止 |
| S1-06 | 通过 | [before_commit](evidence/before_commit.json)：业务事务尚未提交时强杀，恢复前0份产物，未确认节点重执行，最终4份 |
| S1-07 | 通过 | [after_business](evidence/after_business.json)：业务已提交但节点未返回时强杀；planner只调用一次，无重复事件 |
| S1-08 | 通过 | [after_checkpoint](evidence/after_checkpoint.json)：同步 checkpoint 后、coder 的实际模拟执行前停住并强杀；planner不再执行 |
| S1-09 | 通过 | [before_finish](evidence/before_finish.json)：最终 checkpoint 后强杀，恢复仅补状态；所有 Provider 节点总共只调用4次 |
| S1-10 | 通过 | test_business_write_failure_rolls_back、test_real_commit_failure、test_checkpoint_write_failure_is_resumable：分别注入事务内写入、Connection.commit 和 checkpoint.put 失败，确认原子性及人工恢复 |
| S1-11 | 通过 | 全新 Windows/Python 3.12.7 环境按锁安装；30项测试通过，Ruff检查通过、35文件格式通过、mypy 21源文件通过、pip check及字节码编译通过 |
| S1-12 | 通过（Python 测试范围） | verify_stage1 对每个 Python 测试子进程设置 startup audit hooks，禁止外网 socket/DNS；外连探测实际抛出 PermissionError；清除凭证而保留 loopback；新增 Windows Actions 工作流，本机完整执行同一入口 |

单元测试实现见 tests/unit/test_stage1_faults.py、tests/unit/test_stage1.py；进程用例见 tests/unit/test_stage1_process.py。所有测试运行的子进程均在结束时停止，临时工作数据库清理；正式证据目录不保存运行数据库或环境变量全集。

## 结论、遗留与边界

阶段1原有标准及 S1-01 至 S1-12 均通过，本阶段可标记已完成；阶段2保持待开始。完整运行30项测试，静态检查、依赖检查及后端字节码编译通过；无阶段1阻塞项。

- 阶段1仅保证节点边界取消/超时；活着但永久阻塞的执行者仍持有互斥。工具硬终止和模型请求有界退出分别保留在阶段2、3，不承诺本轮已解决。
- Python audit hooks 仅约束本阶段 Python socket/DNS 调用，不是系统级断网、恶意原生程序隔离或容器安全保证；本轮未运行任意仓库代码。
- 仅验证 Windows 宿主。Linux 容器工具执行属于阶段2，Linux 宿主兼容性尚未声明。
- GitHub Actions 工作流已准备，本轮未推送或触发托管 CI；本机干净环境隔离结果是验收依据。没有页面、前端构建或分发包构建，本轮只做 Python 字节码编译。
- 大规模争抢、磁盘耗尽、数据库文件损坏恢复不在本阶段承诺内。存储完全不可用时保留租约并等待后继识别，不自动修复数据库。
- 未重跑 Docker/真实模型/GitHub 探针或创建 PR；阶段0历史记录保持原样，阶段1新增测试运行中包含原有10项离线单元回归。
