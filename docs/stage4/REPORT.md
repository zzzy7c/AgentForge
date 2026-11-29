# 阶段4逐项验收报告

日期：2026-11-29。状态：已完成（阶段4五项标准均有实现与验收证据）。

前置依赖已满足：阶段3 REPORT.md 已完成，最终83项离线测试/静态/依赖检查证据可读取，live.json记录真实greet闭环停审批前。初次验收未重跑付费模型、Docker120秒演练或GitHub写操作；后续真实页面模型/Docker闭环及验证分支推送/托管CI结果见补验段，不把旧证据描述为本轮结果。

交付：React/TypeScript/Vite同源页面、任务提交/列表/详情轮询、文本事件/产物展示、取消/恢复、SQLite审批记录、产物摘要绑定及本地来源校验。Python依赖锁不变，前端新增精确版本及package-lock。批准保持awaiting_approval；没有发布器，阶段5未开始。

| 阶段4标准 | 实际结果与证据 |
| --- | --- |
| 页面提交、状态/原因、退出码/Diff/耗时/用量、刷新及API重启历史 | 浏览器提交与取消、持久任务详情及刷新审批通过，evidence/browser.json；原结构化产物按节点展示，真实产物中的base_sha、diff、checks.exit_code及model_usage可文本查看；Fake明确未执行测试/未知用量。API重新实例化读取批准由test_approval_binding_and_restart覆盖；实际API进程重启历史由完整回归的阶段1进程用例覆盖。初次验收未从页面发起真实付费模型；后续补验结果见下文 |
| 明确目标/base/内容/验证、拒绝不发布、产物变化批准失效 | 页面显示Issue目标仓库/main、逐节点材料及摘要；真实base在产物内，Fake无base不伪造。浏览器批准/拒绝通过，拒绝后cancelled；test_stage4验证数据库产物修改后review不返回旧批准、旧摘要提交409、API重建批准仍在。摘要在事务内覆盖Issue和整组产物（含base、Diff及验证），不单独信任已有sha列。没有任何发布入口 |
| 中断可恢复或取消、边界不重做、外部不确定提示人工处理 | 浏览器第二例从needs_attention点击恢复后queued且planner证据保留；fixture构造持久中断，不冒充浏览器OS强杀。完整回归中的test_kill_at_deterministic_boundary实际启动并强制终止Worker子进程，覆盖before_commit、after_business、after_checkpoint、before_finish四个边界，恢复后核对事件/产物不重复；本轮86项pytest整体通过包含了这四个参数化案例（执行定义见tests/unit/test_stage1_process.py，基线逐项记录见docs/stage1/REPORT.md及docs/stage1/evidence，阶段3复验记录见docs/stage3/evidence/regression）。这不是本轮新增的四项独立人工演练。不确定清理新增API409测试，页面解释人工核对，真实中断不可自动重放 |
| HTML按文本、长日志限制、前端类型/构建 | 实际Chromium注入script与50000字符日志，window无脚本执行、显示截断标记、审批仍可操作；两个浏览器用例通过并留page.png。React文本插值，不用dangerouslySetInnerHTML；每区24000字符/420px滚动，事件最多100条。npm run build内含tsc --noEmit，通过，evidence/frontend-build.txt |
| 本机服务与本地来源校验 | 浏览器fixture和文档入口均127.0.0.1；Host只允许loopback及端口（testserver仅TestClient客户端）；Origin存在则精确同源，跨站Fetch拒绝。新增测试拒绝恶意Origin/Host/null/cross-site，允许本地同源。不是用户认证或OS网络隔离；不宣称手工绑定0.0.0.0仍安全 |

## 检查与失败记录

首次npm前缀调用在当前Windows封装下未进入frontend，调整为显式工作目录安装成功。首次浏览器启动时Chromium尚在下载，失败；下载完成后重跑通过。首次完整回归5失败/77通过/4错误：Store层过早拒绝恢复改变原阶段3测试的内部调用，固定8000端口限制使既有动态端口进程fixture无法访问。改为API层阻止人工盲目恢复、Worker继续原有门禁，并允许loopback动态端口；补齐新增测试的严格类型标注。保留evidence/first-regression-failure.txt，不将此轮记通过。修复后完整复验通过：86项默认测试；Ruff check/format、mypy（35源文件）、pip check、compileall、Python外网阻断均退出0，证据evidence/regression/summary.json，来源哈希匹配本轮源码。阶段4测试与阶段3故障回归组合定向复跑34项通过；完整验收含既有测试共86项。

## 边界与未测

初次验收仅Windows宿主、本机Chromium验证；后续Firefox/WebKit、窄屏、真实页面与远程CI的补验结果见下文。手机真机和Linux宿主仍未测。浏览器fixture使用Fake和临时业务库，不访问用户真实数据；初次验收真实模型+Docker证据沿用阶段3；补验增加本轮页面真实闭环。未实现发布，未创建PR。API重建持久化测试不冒充断电测试；已有进程回归覆盖进程重启。日志显示截断且任务只列最近100项，完整历史可用分页API；超大百万行日志压力、数据库损坏未测。未声称浏览器的来源限制能够防止同机恶意程序。


## 四项补充验证（2026-11-29）

此前“本轮未验证”描述针对初次验收，以下补验结果更新其范围：

| 项目 | 实际结果与证据 |
| --- | --- |
| 真实模型页面闭环 | 通过。最终构建使用Chromium从页面提交冻结greet Issue，独立真实API/Worker、gpt-6.1-sol及不可变阶段2镜像完成四节点，5次模型请求，base SHA为470c13261a0a2474cda709645381a7779165083a；回归/Lint/独立验收退出码均0，Reviewer批准，Diff 368字符。浏览器批准后终止API进程树、确认8001端口关闭、以新PID启动API并刷新，审批摘要相同。live-page.json保存Run ID、材料、事件、用量、验证结果、摘要和两次API PID；live-browser.json记录浏览器运行，live-page.png为执行期间截图；随后只读重启同一真实任务数据库并补拍live-restored.png，已目视核对真实材料、用量及批准状态。未推送演示补丁或创建PR |
| 真实材料与长Diff/日志展示 | 通过。真实任务页面核对base、Diff、退出码；用量独立展示。额外采用阶段3历史真实材料加各50KB合成Diff/日志后缀，默认显示截断标记，点击展开完整产物后浏览器可读到末尾DIFF_END/LOG_END，之后才点击审批。历史回放及合成压力数据不记为新真实模型结果；三浏览器均通过，见browser.json |
| Windows托管CI | 通过，第二次实际Actions运行的offline与frontend job均success；链接及提交见下方远程CI记录。offline job继续完整Python离线验收，frontend job锁安装、类型检查、构建及三浏览器场景。未把本机通过当作托管通过 |
| Firefox/WebKit与窄屏 | 本机通过。Chromium、Firefox、WebKit各4项，共12项全部通过，含390×844单列布局、审批/拒绝/取消/刷新、中断恢复和完整材料展开。证据browser.json。窄屏是桌面浏览器视口模拟，不宣称手机真机或Safari发行版已测 |

补验失败记录：首轮跨浏览器因共享夹具状态而4失败/5通过，修复为逐场景重置及按任务ID选择；长材料新窗口在WebKit被来源校验拒绝，改用页面内展开，并保持原来源校验。首轮真实脚本有重复变量声明（未发请求），随后有异步读取任务ID过早导致失败（核对仅创建queued记录，无模型请求/登记）；改为等待ID写入。初步真实成功后加强Windows进程树停止及端口关闭确认，再按最终页面重新运行通过。没有把这些失败记录为成功，也未删除任何active-model.json绕过门禁。

仅展示层、私有验收脚本与CI配置增加；产品后端执行逻辑不变。本次最终本机完整Python回归86项及全部静态/依赖/编译/外网阻断检查通过，来源哈希与当前Python源码一致，见evidence/regression/summary.json；前端检查/构建及12项浏览器用例已通过。凭证值扫描未发现密钥进入本轮文本证据，运行结束无AgentForge容器或active-model.json残留。Linux宿主、手机真机、Firefox/WebKit真实付费模型闭环、OS断电仍未验证。


托管CI首次运行：https://github.com/zzzy7c/AgentForge/actions/runs/46261614142 。前端job成功；后端6失败/80通过，原因是Windows检出将冻结独立断言转成CRLF，触发baseline_mismatch，未绕过校验。新增.gitattributes只固定tests/acceptance/*.py为LF，Git中的三份文件原始字节SHA均与tasks.json一致。已在专用codex/stage4-validation-20261129分支提交修复并推送复验，main和本地暂存区未改；首轮元数据ci-first-run.json及下载的ci-run/stage1-evidence保留失败。最终CI状态以ci.json及下方记录为准。


### 托管CI最终结果

- **通过**：[Actions 46262022836](https://github.com/zzzy7c/AgentForge/actions/runs/46262022836)，对应专用分支 `codex/stage4-validation-20261129` 的提交 `563e8e216b54d13ffd032dcac49b3536964d3cf7`；两个Windows job均success。元数据与逐步结果保存在evidence/ci.json，下载产物保存在evidence/ci-final-run；首次失败仍保留ci-first-run.json和ci-run。
- 补验结束当时的实现、前端测试、真实验收脚本和工作流与托管验证快照一致；后续审查修复见下文，旧CI不覆盖新脚本；后续报告、截图及证据更新留在当前工作区。本地main及暂存区未提交这些修改，远程main未修改；没有创建或合并PR。专用分支为真实CI验证快照，并非自动发布演示补丁。
- 最终支持范围：Windows宿主、三种Playwright桌面浏览器及390×844模拟视口。真实付费页面闭环在Chromium执行，Firefox/WebKit运行确定性页面测试与历史真实材料展示；不将后两者写为真实模型端到端。Linux宿主、手机真机、Safari发行版及OS断电仍未测。


## 真实验收脚本审查修复（2026-11-29）

修复两项问题：固定8001端口已有服务时原启动检测可能接受错误服务；后端完成时页面2秒轮询可能尚未刷新，原单次innerText断言存在竞争。

- 启动前检查端口空闲；启动/重启后按本次随机实例标识校验私有identity响应，另核对API子进程存活，外来服务响应或启动失败直接停止，验证前不启动Worker或提交任务。身份路由只在私有验收入口注册，产品API保持404。
- 提取可复用的页面等待：等待awaiting_approval、base/Diff/退出码/用量及按钮就绪，再等待绘制帧后截图和审批。
- 离线验收脚本回归5项已通过，覆盖占用端口时零请求/零写入、检查后的外来响应仅GET即拒绝、启动子进程退出时拒绝成功响应、合法标识与活子进程、状态/材料/用量分批延迟更新。证据harness-review-fixes.json。私有identity及产品404的Python回归也通过；三浏览器12项、前端类型检查/构建通过。
- 本次未重跑付费模型或托管CI；旧live-page.json/live-browser.json和Actions 46262022836均对应审查前脚本，不能描述为本次修复后的真实端到端或远程CI验证。新增的离线harness命令已纳入工作流供后续运行。当前完整Python检查另存review-fixes-regression，不覆盖原补验记录。

本次修复后完整离线复验：87项默认Python测试通过，Ruff check/format、mypy（36源文件）、pip check、compileall及Python外网阻断全部退出0；证据review-fixes-regression/summary.json，来源哈希已核对。脚本/配置来源另存review-fixes-source.json。
