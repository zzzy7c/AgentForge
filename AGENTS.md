# AGENTS.md

## 项目说明

- 项目目录名为 `AgentForge`。
- 当前已包含 Git 元数据，origin 为 `https://github.com/zzzy7c/AgentForge.git`。
- 阶段0包含 `fixtures/demo` 演示源码、`tests/acceptance` 独立行为测试、`tests/unit` 协议模拟测试及 `scripts` 验证工具；阶段1新增 `agentforge` 平台 API 与离线 Worker（已验收）；阶段4新增本地React页面。
- 项目目标是构建一个 Agent 软件工程平台，将 GitHub Issue 转化为经过测试、审查并可生成 Pull Request 的代码变更。
- 阶段0验收与遗留问题见 `docs/stage0/REPORT.md`；阶段1已于2026-11-29验收完成，见 `docs/stage1/REPORT.md`；阶段2已于2026-11-29完成验收，阶段3已完成验收，阶段4已于2026-11-29完成，报告见 docs/stage4/REPORT.md；阶段5已于2026-11-29完成验收，阶段6已于2026-11-30在报告限定范围内完成验收。

## 开发约束

- 仅依据仓库中已确认的配置、文档和脚本执行开发与验证。
- 不要臆造尚未建立的目录结构、依赖、环境变量或运行命令。
- 新增工具链或约定时，同步更新本文件中的对应说明。
- Commit message 的 `type` 使用英文，描述使用中文，专业名词除外；例如：`chore: 添加项目 agent 使用指南`。

## 已验证的常用命令

- 环境：Python 3.12.7、Node.js 22.22.2、npm 10.9.7、Git 2.54.0.windows.1；Python 包精确版本见 `requirements-stage0.lock`（当前 Windows/Python 3.12 验证）。
- PowerShell 下使用 `.\.venv\Scripts\python`；环境通过 `python -m venv .venv` 建立，依赖由 `python -m pip install fastapi httpx pytest ruff mypy` 安装后冻结。重建使用 `-m pip install -r requirements-stage0.lock`，不再无版本升级。
- `.\.venv\Scripts\python scripts/verify_stage0.py`：基线回归及三项独立测试的红绿验证，产物写入 `docs/stage0/evidence`。
- `.\.venv\Scripts\python -m pytest -q`：离线协议/错误分类测试。默认不收集故意失败的演示验收测试；这些由上面的红绿验证器执行。
- `.\.venv\Scripts\python -m ruff check .` 和 `-m ruff format --check .`。
- `.\.venv\Scripts\python -m mypy scripts fixtures/demo/app.py tests/unit`。
- `.\.venv\Scripts\python -m pip check`。
- `scripts/probe_model.py` 是阶段0的 OpenAI-compatible Chat Completions 协议探针，不代表已接通任何供应商。配置 `STAGE0_MODEL_URL`（含 API 前缀）、`STAGE0_MODEL_NAME`、`STAGE0_MODEL_KEY` 后执行；缺配置退出2。2026-11-29 已验证该端点的 gpt-6.1-sol 结构化输出及工具调用往返，证据见 `docs/stage0/evidence/model-live.json`。
- `scripts/probe_docker.ps1` 为中文/空格路径挂载读写探针，使用专用 `.stage0` 路径；结果见阶段0报告。

- 阶段0已于2026-11-29验收完成；专用演示仓库 `https://github.com/zzzy7c/test`，目标 `main`，三个 Issue URL 见任务清单。
- `.\.venv\Scripts\python scripts/publish_stage0.py`：仅发布用户已授权的固定演示基线及3个 Issue，需当前进程 `GH_TOKEN`；不同远程基线拒绝覆盖，推送前核对 bundle SHA，重复执行分页按标记复用 Issue，不创建 PR；两个验证/发布脚本禁止 Python 优化模式（-O）。
- 用户级环境变量不会自动出现在已运行的进程中；PowerShell 使用 `[Environment]::GetEnvironmentVariable(变量名,'User')` 读取后赋给相应 `$env:` 变量，不输出密钥值。

## 阶段1新增约定（已验收）

- 后端位于 `agentforge`，启动、接口、数据与恢复约定见 `docs/stage1/README.md`。
- 完整依赖锁为 `requirements-stage1.lock`；新增 LangGraph、SQLite checkpointer、Uvicorn，阶段0锁保持原样。
- API 启动入口：`python -m uvicorn agentforge.api:create_app --factory --host 127.0.0.1 --port 8000`；Worker：`python -m agentforge.worker`。这些入口已在当前 Windows 环境完成启动及 HTTP 联调检查，记录见 `docs/stage1/REVIEW.md`；完整阶段验收已完成，记录见 `docs/stage1/REPORT.md`。
- 两进程共用 `AGENTFORGE_DATA_DIR`（默认当前目录 `.agentforge`）；业务库与 checkpoint 库分离，Worker 文件锁不能在运行中删除。仅支持本机磁盘上的单任务执行。
- 阶段1默认运行 Provider 为离线 Fake；阶段3新增可选真实 Provider，配置与边界见下文。
- 阶段1测试代码为 `tests/unit/test_stage1.py`，实现轮未执行测试；后续检查已运行默认 pytest（15通过）、Ruff check/format、含 `agentforge` 的 mypy（16源文件）、pip check、字节码编译及实际双 Worker/强杀恢复检查。未跑真实模型/GitHub 或跨平台验收。
- 遗留补齐规划与新增验收标准见 `docs/stage1/ACCEPTANCE.md` 和 `docs/PLAN.md`；阶段1补充用例已完成验收，正式结果见 `docs/stage1/REPORT.md`。阶段2负责工具硬终止，阶段3负责模型请求有界退出；当前进展见各阶段报告。

## 阶段1验收工具约定

- `scripts/verify_stage1.py` 使用当前解释器执行离线测试、Ruff、mypy、pip check、依赖快照及字节码编译，默认证据输出到 `docs/stage1/evidence`；禁止 Python 优化模式。
- 新增 `tests/unit/test_stage1_faults.py`、`tests/unit/test_stage1_process.py`；默认 pytest 包括真实 HTTP、进程强杀与默认30秒租约演练，运行约2分钟。
- `scripts/stage1_worker_fixture.py` 是私有测试驱动，不向平台 API 暴露故障开关。`tests/offline/sitecustomize.py` 仅用于 Python 子进程的 socket/DNS 外连阻断，允许 loopback；不代表 OS 防火墙或原生程序沙箱。
- 验收器使用子进程环境允许列表移除凭证；`STAGE1_EVIDENCE_DIR` 是测试产物路径，`--evidence` 可设置验收输出目录，不属于业务配置。
- `.github/workflows/stage1.yml` 为最小 Windows/Python 3.12 离线 CI；远程运行未触发时不能声称托管 CI 通过。
- `.agentforge` 存放本机运行数据及隔离环境，已从 Git 和 Ruff 扫描中排除；不要把环境或数据库作为正式验收证据提交。

- 已验证完整验收命令：`.\.agentforge\stage1-clean\Scripts\python scripts/verify_stage1.py`（隔离环境先按 `requirements-stage1.lock` 安装）。当前 Windows/Python 3.12.7：30项测试通过、Ruff检查/35文件格式通过、mypy 21源文件通过、pip check/字节码编译通过；无阶段1阻塞项。阶段2实现与验收状态见 docs/stage2/REPORT.md。

## 阶段2新增约定（已验收）

- 工具实现 agentforge/tools.py；固定阶段0 bundle 和三个 Issue 白名单，只读两个源码/测试文件，仅允许修改 app.py。
- 依赖镜像 docker/stage2/Dockerfile，宿主沿用 requirements-stage1.lock，镜像沿用 requirements-stage0.lock。
- AGENTFORGE_TOOL_IMAGE 设置为本地不可变 sha256 镜像 ID 时，Worker 启用真实基线预检；默认仍为 Fake，阶段3可另行显式启用真实节点。详见 docs/stage2/README.md 和 docs/stage3/README.md。
- tools/active-container.json 为持久执行登记，不能人工删除绕过回收确认；worker.lock 约定不变。
- 显式 Docker 验收入口 scripts/verify_stage2.py（含真实120秒超时）、scripts/verify_stage2_faults.py；默认 pytest 新增3项受限工具测试，不要求Docker。
- Windows真实符号链接越界验收已在开启开发者模式后通过：`python scripts/verify_stage2_symlinks.py`（使用项目解释器），绝对/相对/悬空链接共12次操作均拒绝并记录事件；证据 docs/stage2/evidence/symlinks.json。该显式入口缺权限直接失败，不属于默认无权限CI测试。阶段2已完成，不宣称Linux宿主Worker支持。

- 阶段2审查修复：遗留容器回收独立于镜像配置；执行期Docker CLI最多2秒且受工具总deadline限制，创建期间停止请求阻止start，清理共享6秒预算，guard锁等待0.5秒；新增6项回归及无镜像实际容器回收用例。详见 docs/stage2/REPORT.md 审查修复记录。

## 阶段3新增约定（已验收）

- 新增 agentforge/model.py、agent.py 和 tests/unit/test_stage3.py。默认仍Fake；真实模式配置、请求上限及保守恢复策略见 docs/stage3/README.md，不新增依赖。
- scripts/verify_stage3_live.py 验证greet真实闭环、不发布；已实际停审批前。完整离线检查沿用 scripts/verify_stage1.py --evidence docs/stage3/evidence/regression。
- 新增正向补丁策略 agentforge/policy.py、HTTP/进程验收与 scripts/stage3_worker_fixture.py 私有测试驱动；逐项结果和未测边界见 docs/stage3/REPORT.md。
- active-model.json 为请求执行持久门禁；无法确认退出时所有Worker拒绝领取，包括移除真实配置后。不能直接删除绕过停止核对。

- 补齐后完整离线验收已实际通过：74项测试、Ruff check/format、mypy（33源文件）、pip check、compileall及Python外网阻断。真实greet经过两轮修复后停审批前；独立HTTP取消/总截止与排队继续通过，证据见 docs/stage3/evidence。未触发托管CI，不声明Linux宿主或任意Python代码支持。

- 阶段3恢复审查修复：执行前持久绑定Provider，真实中断任务不得通过移除配置降级Fake；已有Fake执行也不得切换真实。残留active-model.json时先将running转needs_attention/cleanup_unconfirmed并撤销owner/lease，再拒绝领取；保留登记和取消标志。新增9项回归，实际复验结果见阶段3REPORT及evidence/regression/summary.json。

- 本次恢复修复后完整复验：83项默认测试、Ruff check/format、mypy（33源文件）、pip check、compileall及Python外网阻断全部通过；evidence/regression/summary.json对应当前源码。真实模型本轮未重跑，沿用已有真实证据。

## 阶段4新增约定

- frontend 为 React/TypeScript/Vite，精确直接依赖及传递依赖见 package.json/package-lock.json；构建产物与 node_modules 不提交。
- 在frontend目录执行 npm ci、npm run check、npm run build；构建后API同源提供页面，仍用 --host 127.0.0.1 --port 8000 启动。不启用跨域开发服务。
- 新增review/decision API及业务库approvals表，摘要绑定全部产物；批准只记录决定，不发布，拒绝取消。阶段5必须再次验证当前摘要。
- 恢复接口拒绝真实执行和cleanup_unconfirmed；不能删除执行登记绕过人工核对。页面显示截断标记，分页与限制见 docs/stage4/README.md。
- frontend目录 npx playwright install chromium 后 npx playwright test：临时本机8000端口浏览器验收，使用scripts/stage4_browser_fixture.py，不接触业务库。证据 docs/stage4/evidence；完整后端检查沿用 verify_stage1.py --evidence docs/stage4/evidence/regression。86项测试及前端构建/两项浏览器测试已通过，报告列明未测范围。

- 阶段4补验：frontend目录 npm run test:browsers 使用Chromium/Firefox/WebKit共12项场景（先 npx playwright install chromium firefox webkit），包含390×844视口与历史真实材料加合成长日志压力；私有reset/recorded路由只在测试脚本注册。
- frontend目录 npm run test:live 显式运行真实模型页面验收，使用阶段3配置、独立8001端口和stage4-live-*数据目录；API进程树停止并确认端口关闭后再启动核对审批。默认CI不运行付费模型。
- 页面支持展开完整节点产物，用量单独展示；stage1.yml新增Windows前端job，实际托管运行结果见docs/stage4/evidence/ci.json及REPORT，不以本机结果替代。

- `.gitattributes` 强制 tests/acceptance/*.py 按LF检出：这些冻结独立断言按字节SHA256校验，Windows托管检出不能转换为CRLF。首次远程CI由此失败，复验记录见阶段4报告。

- 阶段4四项补验已实跑：真实greet页面闭环5次模型调用、Docker三项验证退出0、批准后实际API重启摘要一致；本机三浏览器12项通过，Windows托管Actions 46262022836的offline/frontend job均成功。首轮远程6失败由冻结断言检出CRLF触发，已固定LF复验；证据见docs/stage4/REPORT.md和evidence/ci-final-run。Linux宿主与手机真机仍未验。

- 真实页面验收修复：test:live先检查8001端口，再通过私有scripts.stage4_live_api入口的随机实例标识确认服务归属；产品API没有identity路由。npm run test:harness为5项无模型离线回归，已加入前端CI步骤；最新修复的检查记录见stage4/REPORT末尾，不将旧真实模型/CI记录视为修复后重跑。

- 上述脚本修复后完整离线复验87项测试、Ruff、mypy（36源文件）、依赖/编译/外网阻断均通过；5项harness及12项浏览器通过，证据stage4/evidence/review-fixes-regression。修复后未重跑付费模型/托管CI。

## 阶段5新增约定（已验收）

- 发布器 agentforge/publisher.py；POST /runs/{id}/publish 需当前digest及approved=true，页面有独立发布/核对按钮；批准本身不发布。
- API进程显式配置GH_TOKEN，建议仅演示仓库Contents/PR写权限；不向Worker/容器/模型传Token。GitHub Git Database API创建提交和专用引用，不调用带凭证Git CLI。
- publications表登记摘要/分支/commit/PR；与Worker共用worker.lock。结果不确定needs_attention，通过publish核对远程结果，不删登记、不强推、不直接写main。
- 本轮新增10项离线测试通过，完整检查及逐项验收见docs/stage5/REPORT.md；前端check/build、5项harness、三浏览器12项通过。后续真实发布验收结果见下文。

- 阶段5真实准备：scripts/prepare_stage5_live.py只运行真实任务并导出材料、不审批不发布。首次square暴露参数化测试调用缺陷，agent.py改为容器pytest收集冻结测试；新增正反回归后完整98项离线检查通过。新真实square任务三项验证通过、5次模型请求，停awaiting_approval，证据docs/stage5/evidence/live-preapproval.json与REVIEW.md；此为审批前快照，后续已批准并发布，见下文。

- 阶段5真实验收完成：页面人工批准+聊天确认后通过产品publish API创建 https://github.com/zzzy7c/test/pull/4 ，commit 0800d48c0fd765fbd146a506155168211904ea61；远程app.py逐字节与批准补丁一致，main未变，重复POST复用同一PR。审批/发布/核对证据见docs/stage5/evidence，正式逐项结论见REPORT.md。故障丢响应、默认分支前移及认证/限流为模拟，不宣称真实断网/强杀/托管CI复验。阶段6实现已交付、待最终交付验收，不自动合并PR。

- 阶段5审查修复：发布取得worker.lock后先检查active-model.json并复用容器回收门禁；未确认停止时拒绝全部远程写入。publishing任务可从页面发起核对；真实准备脚本写入前验证完整真实配置，结束核对非模拟产物。私有浏览器夹具支持AGENTFORGE_BROWSER_TEST_PORT（默认8000，本轮8002），三浏览器15项通过；完整109项测试、Ruff、mypy39源文件、依赖/编译/外网阻断通过，证据见stage5/evidence/review-fixes-final-regression，不将旧真实PR当作修复后复跑。


## 阶段6新增约定（已验收，证据边界见报告）

- 冻结数据 docs/stage6/dataset.json：10项来自同一演示程序的相关本地任务；issue_url仅复用白名单工作区，不代表10个真实Issue。需求和独立断言均绑定SHA256，冻结断言*.py强制LF、需求*.md强制CRLF，保持冻结字节。
- agentforge/evaluation.py聚合指标；scripts/evaluate_stage6.py默认离线红绿，显式--live才运行10任务×两策略×3次真实模型，必须完整阶段3配置。两策略同模型/工具/预算，single仅模型Patch+确定性Tester；API不开放任务覆盖/策略选择。
- 已验证离线命令：`.\.venv\Scripts\python scripts/evaluate_stage6.py --evidence docs/stage6/evidence/offline`。输出目录必须不存在；真实批量默认不审批、不发布，缺配置退出2，不降级Fake；cleanup_unconfirmed停止批次。
- 新Windows锁环境、前端check/build、harness及三浏览器本机证据见docs/stage6/REPORT.md；完整最终结果见evidence/final-regression。首次完整检查失败保留evidence/regression。本轮未触发托管CI。首轮60次门槛未达（4项三次均成功），修正Query提示/策略不一致后完整60次：多节点27/30、单Agent30/30成功，多节点7项三次均成功，真实6/10门槛通过。全部原始记录保留，不混合两轮；真实工具在Linux Docker运行，无发布。修正后完整115项检查通过，见evidence/prompt-fix-regression。托管CI/另一台空白机器部署尚未验证，阶段6/MVP保持待最终验收。

- 阶段6审查修复：真实评测共用固定 `.agentforge/stage6-control/evaluation.lock`，启动Worker前以独占方式创建active-batch.json；正常结束且无模型/容器登记才移除批次登记。异常、强杀、cleanup_unconfirmed均保留门禁，换证据目录不能绕过；历史stage6批次执行登记同样拒绝启动。不得删除锁或未核对执行停止就删除登记。此门禁约束同一检出目录的评测脚本，不宣称跨检出目录或任意数据目录的产品Worker全局互斥。
- 本次新增跨进程争抢/强杀后重启、未确认停止、旧版本登记、产品评测入口拒绝及正常批次释放的离线回归；实际检查与限制见docs/stage6/REPORT.md末尾。本轮不重跑付费模型、远程发布或托管CI，原120次真实证据属于门禁修复前。

- 上述门禁修复最终完整离线复验122项测试、Ruff check/format、mypy42源文件、依赖/编译/Python外网阻断全部通过，证据docs/stage6/evidence/review-fixes-regression/summary.json对应当前Python；未重跑付费模型、浏览器、托管CI。

- 阶段6托管CI补验（2026-11-30）：用户推送16e3979fa6cee6d633e5f168938b539dd5ec1229，Actions 46385460814首次运行offline/frontend两个job均成功。Windows Server 2025/Python3.12.10：122项测试、Ruff/mypy/依赖/编译及Python外网阻断、10项冻结红绿、前端类型/构建、三浏览器15项和harness5项通过。实际下载日志/产物及源码行尾核对见docs/stage6/evidence/ci-run-46385460814。此结果补齐此前“未触发托管CI”的历史状态；另一台空白机器README完整部署仍未验证，阶段6保持待最终验收。本次仅更新文档/证据，未重跑模型或发布PR。

- 阶段6最终另机验收（2026-11-30）：用户提供提交16e3979的另机transcript及3张截图，页面Fake任务到awaiting_approval、API进程重启后同一任务及材料保留。版本由用户确认。初次npm.ps1执行策略报错及后续自动化命令输出缺失均保留，不标另机测试/构建逐项通过；用户同意跳过补录，相应自动化结果引用同提交托管CI。证据docs/stage6/evidence/new-windows-deployment，正式结论见REPORT末节。阶段6及MVP在既定演示范围内完成验收，历史待验收描述保留为当时状态；未测边界不因此变为通过。
