# 阶段1修改检查记录

日期：2026-11-29；环境：当前 Windows / Python 3.12 虚拟环境。

## 已通过

- `python -m pytest -q`：15 passed，含阶段0既有单元测试与阶段1的5项测试。
- `python -m ruff check .`：通过。
- `python -m ruff format --check .`：28文件通过。
- `python -m mypy agentforge scripts fixtures/demo/app.py tests/unit`：16源文件通过。
- `python -m pip check`：无依赖冲突。
- `python -m compileall -q agentforge`：后端字节码编译通过。
- `git diff --check`：通过。

以上 Python 命令均使用仓库 `.venv/Scripts/python` 执行。没有前端代码、package.json 或应用打包配置，因此没有前端构建与页面可视检查；字节码编译不代表可分发包构建。

## 实际进程与 HTTP 检查

通过临时目录、随机本机端口启动真正的 Uvicorn API 与 Worker 子进程，使用 HTTPX 请求检查，无模型/GitHub 凭证。临时注入 Slow Fake Provider，停留在 coder 节点，以便观察心跳与争抢；测试租约缩短为2秒，生产默认仍为30秒。

1. HTTP 提交两个 Issue，返回不同任务ID。一个 Worker 在 coder 执行时启动第二个 Worker，持续超过测试租约仍只有首个任务 running，第二个保持 queued。
2. 强杀正在 coder 节点中的 Worker。竞争 Worker 识别租约过期，将首项置 needs_attention，并处理队列中的第二项至 awaiting_approval。
3. HTTP 显式恢复首项，最终 awaiting_approval；planner/coder/tester/reviewer 完成事件各一次、产物共4份。强杀前仅有 planner 产物。
4. 强杀并重启 API，任务状态与完整事件内容保持一致。
5. 非法恢复返回409、非法URL返回422；停止 Worker 后排队任务可通过 HTTP 立即取消。

所有启动的子进程已退出，临时数据库已清理。检查驱动与机器结果留在忽略目录 `.agentforge/review_check.py`、`.agentforge/review-results.json`，不作为版本化验收工具；本记录保存实际观察结果。

## 遗留问题与未检查范围

- 低优先级可诊断性问题：节点边界超时抛出 `Stopped("task_timeout")`，但 Worker 统一只保存异常类型，任务错误会显示 `Stopped`。不会错误进入审批，但无法从错误字段区分超时与租约失效。后续宜保存受控错误码，避免直接持久化可能含密钥的异常文本。
- 超时/取消只在节点边界生效；活着但永久阻塞的 Provider 会继续持有全局文件锁。当前 Fake 立即返回，受限工具的硬超时终止属于后续阶段，不应据此承诺任意工具可取消。
- 未在全新虚拟环境重装锁文件，未在 Linux 或无网络 CI 实跑；pip check 仅证明当前环境依赖一致。
- 真实 HTTP 演练未覆盖运行中取消（已由单元测试覆盖）、全部崩溃窗口、数据库磁盘故障或大规模争抢压力。进程故障演练使用缩短租约，未等待默认30秒配置。
- 本轮未重跑阶段0红绿验证、Docker、真实模型/GitHub 探针；这些功能未被本轮改动。未访问或发布远程仓库。
- 未建立前端、独立安装包构建或 CI 配置；本阶段不需要页面验收。

未发现阻塞当前离线主流程的问题。阶段1仍保留“待验收”，本轮检查记录不替代全部阶段验收结论。

后续规划（2026-11-29）：上述遗留事项已分配到 [补充验收计划](ACCEPTANCE.md) 与 PLAN.md 对应阶段。本检查记录保留原始实测结论；新增验收用例、错误分类和有界停止要求尚未实现或运行，不回填为已通过。

## 建议 Git 提交说明

`feat: 实现阶段1任务 API、持久化与离线工作流`

建议正文：新增 SQLite 任务/事件/产物与 LangGraph checkpoint；加入独立 Worker、单任务互斥、租约心跳、节点幂等及取消恢复；提供离线 Fake Provider、测试、锁文件和启动文档。记录15项测试与双 Worker/强杀恢复检查结果，阶段状态保持待验收。

后续闭环：阶段1现已完成实现补齐与逐项验收，见 [正式验收报告](REPORT.md)。本文件保留早期检查的历史结论，不代表当前完成状态。
