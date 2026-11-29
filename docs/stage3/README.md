# 阶段3使用说明

默认仍为 Fake。宿主依赖沿用 requirements-stage1.lock，不新增依赖。

真实模式使用以下进程环境变量（不要把密钥写入文件）：

- `AGENTFORGE_PROVIDER=chat_completions`
- `AGENTFORGE_MODEL_URL`：含 API 前缀的 URL，例如阶段0已验证端点。
- `AGENTFORGE_MODEL_MODEL`：模型标识。
- `AGENTFORGE_MODEL_KEY`：凭证。
- `AGENTFORGE_TOOL_IMAGE`：阶段2本地不可变镜像 ID。

按阶段1启动 API 和 Worker；提交的 URL 必须是三个冻结 Issue 之一。读取阶段0冻结的 Issue 快照，不在线刷新 Issue。显式真实验收：`python scripts/verify_stage3_live.py`；离线完整检查：`python scripts/verify_stage1.py --evidence docs/stage3/evidence/regression`。使用项目解释器。

模型输出为 Plan/Patch/Review；仅允许替换 app.py，测试固定由受信 Tester 执行。独立断言从平台目录读取并核对冻结 SHA256，作为固定 Python 参数传入只读 Linux 容器，模型没有测试文件写工具。每轮回归、Lint、独立断言全通过且审查批准才成功；最多初次加两轮修复。事件保存每轮 diff/验证/审查和模型 usage（缺失为 null）。

每请求连接5秒、读取20秒、监督总时限30秒；最多3次瞬时错误尝试，单任务最多30次实际请求，每响应最多128KiB，上下文48KB，输出2000 token。取消/截止/租约每50ms轮询；终止并 join 本地请求子进程，不能确认时 cleanup_unconfirmed。不能撤销供应商已受理计算及费用。400统一保守归为 model_context，不能据此确定供应商实际拒绝原因。失败不持久化原始HTTP异常或响应体。

真实流程中断后不自动重放外部模型请求：已绑定真实 Provider 或已有 agent_started 的恢复运行以 model_interrupted 失败，保留事件供检查。成功四节点结果才进入审批。页面、发布及真实流程细粒度恢复属于后续工作；不要把阶段1 Fake checkpoint 的恢复能力理解为真实补丁重放。

补丁正向语法限制：保留模块初始化、函数签名及路由；仅允许纯返回表达式、对自身参数的局部赋值，以及 `name.strip`、`list`、`range`，items 默认值可使用固定 `Query(10, ge=1, le=100)`。这限定了三个冻结任务的实现方式，不是通用 Python Agent，也不声称静态规则可以隔离任意恶意代码。

`active-model.json` 在请求进程启动前以独占方式创建，确认退出后删除。OS 终止异常、终止后仍存活、启动结果不确定或 Worker 崩溃都会保留登记。所有 Worker 领取任务前均检查它，即使移除真实模型配置也不能绕过。残留登记需要人工核对本机执行进程是否已停止后处理，不能直接删除以恢复排队；目前不自动猜测并终止旧 PID。OS 冻结及供应商端计算不属于本地10秒退出承诺。

新增 `scripts/stage3_worker_fixture.py` 为私有离线进程验收驱动，不给产品 API 暴露故障开关。阶段3 HTTP 联调使用独立 Uvicorn API、Worker 子进程和 loopback 模型服务；Tester 在该离线驱动中模拟。真实 Docker Tester 证据另见 live.json，不将两类结果混同。总截止用例在确认首请求到达后将业务库 deadline 缩短，避免机器启动速度影响测试目标。


审查修复后的恢复约定：Worker 在任何工作区、模型或图节点执行前持久化 `provider_bound` 事件及 Run.provider。已有绑定的 Fake 任务不能切换成真实模式；真实任务无论当前环境选择什么模式，都不能在恢复时降级为 Fake 或自动重放。兼容已有数据：没有 provider_bound 的历史任务也根据 Run.provider、agent_started 和已有产物判定执行历史。未开始的 queued 任务仍在首次领取执行时选择模式。

持有 worker.lock 后发现 active-model.json 残留时，先将业务库 running 任务转为 needs_attention / cleanup_unconfirmed，清空 owner/lease，保留取消请求，再拒绝领取新任务。单任务约定下这就是可能仍有模型请求的运行任务；即使租约尚未到期，也不能误报仍由正常 Worker 执行。重复启动不重复产生中断事件，登记不会删除。此状态更新不代表旧请求进程已被确认停止，人工核对要求保持不变。
