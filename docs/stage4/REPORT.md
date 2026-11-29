# 阶段4逐项验收报告

日期：2026-11-29。状态：已完成（阶段4五项标准均有实现与验收证据）。

前置依赖已满足：阶段3 REPORT.md 已完成，最终83项离线测试/静态/依赖检查证据可读取，live.json记录真实greet闭环停审批前。此次未重跑付费模型、Docker120秒演练或GitHub写操作，不把旧证据描述为本轮结果。

交付：React/TypeScript/Vite同源页面、任务提交/列表/详情轮询、文本事件/产物展示、取消/恢复、SQLite审批记录、产物摘要绑定及本地来源校验。Python依赖锁不变，前端新增精确版本及package-lock。批准保持awaiting_approval；没有发布器，阶段5未开始。

| 阶段4标准 | 实际结果与证据 |
| --- | --- |
| 页面提交、状态/原因、退出码/Diff/耗时/用量、刷新及API重启历史 | 浏览器提交与取消、持久任务详情及刷新审批通过，evidence/browser.json；原结构化产物按节点展示，真实产物中的base_sha、diff、checks.exit_code及model_usage可文本查看；Fake明确未执行测试/未知用量。API重新实例化读取批准由test_approval_binding_and_restart覆盖；实际API进程重启历史由完整回归的阶段1进程用例覆盖。本轮未从页面发起真实付费模型任务，不据此声称浏览器到真实模型端到端已验 |
| 明确目标/base/内容/验证、拒绝不发布、产物变化批准失效 | 页面显示Issue目标仓库/main、逐节点材料及摘要；真实base在产物内，Fake无base不伪造。浏览器批准/拒绝通过，拒绝后cancelled；test_stage4验证数据库产物修改后review不返回旧批准、旧摘要提交409、API重建批准仍在。摘要在事务内覆盖Issue和整组产物（含base、Diff及验证），不单独信任已有sha列。没有任何发布入口 |
| 中断可恢复或取消、边界不重做、外部不确定提示人工处理 | 浏览器第二例从needs_attention点击恢复后queued且planner证据保留；fixture构造持久中断，不冒充浏览器OS强杀。完整回归中的test_kill_at_deterministic_boundary实际启动并强制终止Worker子进程，覆盖before_commit、after_business、after_checkpoint、before_finish四个边界，恢复后核对事件/产物不重复；本轮86项pytest整体通过包含了这四个参数化案例（执行定义见tests/unit/test_stage1_process.py，基线逐项记录见docs/stage1/REPORT.md及docs/stage1/evidence，阶段3复验记录见docs/stage3/evidence/regression）。这不是本轮新增的四项独立人工演练。不确定清理新增API409测试，页面解释人工核对，真实中断不可自动重放 |
| HTML按文本、长日志限制、前端类型/构建 | 实际Chromium注入script与50000字符日志，window无脚本执行、显示截断标记、审批仍可操作；两个浏览器用例通过并留page.png。React文本插值，不用dangerouslySetInnerHTML；每区24000字符/420px滚动，事件最多100条。npm run build内含tsc --noEmit，通过，evidence/frontend-build.txt |
| 本机服务与本地来源校验 | 浏览器fixture和文档入口均127.0.0.1；Host只允许loopback及端口（testserver仅TestClient客户端）；Origin存在则精确同源，跨站Fetch拒绝。新增测试拒绝恶意Origin/Host/null/cross-site，允许本地同源。不是用户认证或OS网络隔离；不宣称手工绑定0.0.0.0仍安全 |

## 检查与失败记录

首次npm前缀调用在当前Windows封装下未进入frontend，调整为显式工作目录安装成功。首次浏览器启动时Chromium尚在下载，失败；下载完成后重跑通过。首次完整回归5失败/77通过/4错误：Store层过早拒绝恢复改变原阶段3测试的内部调用，固定8000端口限制使既有动态端口进程fixture无法访问。改为API层阻止人工盲目恢复、Worker继续原有门禁，并允许loopback动态端口；补齐新增测试的严格类型标注。保留evidence/first-regression-failure.txt，不将此轮记通过。修复后完整复验通过：86项默认测试；Ruff check/format、mypy（35源文件）、pip check、compileall、Python外网阻断均退出0，证据evidence/regression/summary.json，来源哈希匹配本轮源码。阶段4测试与阶段3故障回归组合定向复跑34项通过；完整验收含既有测试共86项。

## 边界与未测

仅Windows宿主、本机Chromium验证；未测Firefox/WebKit、手机真机、Linux宿主、远程托管CI。浏览器fixture使用Fake和临时业务库，不访问用户真实数据；真实模型+Docker证据沿用阶段3，不等价本轮页面真实闭环。未实现发布，未创建PR。API重建持久化测试不冒充断电测试；已有进程回归覆盖进程重启。日志显示截断且任务只列最近100项，完整历史可用分页API；超大百万行日志压力、数据库损坏未测。未声称浏览器的来源限制能够防止同机恶意程序。
