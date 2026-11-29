# 阶段5实现与验收报告

日期：2026-11-29。状态：已完成（PLAN五项标准按真实链路与明确要求的模拟故障分别验收）；阶段6保持待开始。

## 前置依赖

已阅读 PLAN 与阶段4报告；阶段4已完成，审查后87项离线测试、5项harness及12项浏览器证据存在。旧真实模型与托管CI证据不被视为新脚本复验。GitHub只读预检 HTTP 200，确认 zzzy7c/test、main及账号 push 权限（evidence/github-preflight.json）；远程main SHA与冻结BASE相同；未试写默认分支，未输出凭证。此前预检仅只读；后续真实发布已确认本次凭证可创建tree/commit/专用引用及Draft PR，详见下文。

## 交付

新增 agentforge/publisher.py、publish API、页面发布/核对入口与10项确定性用例。发布再次绑定全部产物摘要、基线和三项测试退出码；拒绝模拟材料、取消任务、缺少批准、变更后的旧批准。持久记录分支/commit/PR；未知结果停止并支持显式远程核对。分支冲突不覆盖。无需新增依赖。说明见 README.md。

## 按 PLAN 逐项验收

| 标准 | 实际结果 | 证据/边界 |
| --- | --- | --- |
| 真实 Issue 经人工批准生成 Draft PR，含 Issue/方案/测试/限制 | **真实通过** | Issue #2 → run d84edfc7-cc70-4c89-8ea7-dfc56b7ade99 → 页面批准与聊天确认 → [Draft PR #4](https://github.com/zzzy7c/test/pull/4)。审批与正文分别存human-approval.json、remote-pr.json；5次真实模型调用、Docker三项验证退出0。 |
| commit 与测试/批准补丁一致，无 force push/main 写入/合并 | **真实通过** | commit 0800d48c0fd765fbd146a506155168211904ea61，父节点BASE，单提交仅改app.py；下载远程文件与按批准Diff重建的文件逐字节相等，Diff一致；main仍为BASE，PR open/draft/unmerged。remote-verification.json、remote-commit.json、remote-comparison.json。 |
| main前移暂停，不自动rebase | **模拟通过；远程故意前移未测** | test_base_move_and_stale_approval：不匹配基线时零远程写入，needs_attention/publication_base_moved。代码真实发布前两次核对main；未实际移动远程main。 |
| 分支发布成功超时、PR成功响应丢失，恢复不重复 | **按标准模拟通过；真实重复调用通过** | test_reconcile_lost_response覆盖两种成功后丢响应，第二次复用，1个引用及1个PR；远程实际发布后再次调用返回同一commit/PR，远程查询仅1个PR。未真实断网/强杀发布进程。 |
| 401/403/限流不成功、凭证隔离、重复批准不重复发布 | **错误模拟通过；真实授权/重复发布通过** | MockTransport覆盖401/403/429/500且伪Token不进入错误；来源/批准门禁通过。真实API进程仅配置GH_TOKEN、准备Worker未配置GH_TOKEN，工具环境允许列表不传凭证，模型请求只含任务材料；两项实际凭证值扫描证据无匹配（credential-scan.json）。真实重复发布结果publication-repeat.json。未故意触发GitHub限流、未检查容器进程内存。 |

## 检查记录

新增10项测试实际通过。首轮完整检查为95项（新增8项），Ruff check/format、mypy38源文件、pip check、compileall与Python外网阻断均通过，见 evidence/regression。补入2项来源/批准/分支冲突回归后最终97项测试通过（约150秒）；Ruff check/format、mypy38源文件、pip check、compileall与Python外网阻断全部退出0，见 evidence/final-regression/summary.json。

前端类型检查与构建通过；harness 5项通过，证据harness-review-fixes.json；三浏览器12项最终通过，见browsers-final.log、browser.json、page.png。首轮6失败/6通过，原因是测试仍断言旧的“等待阶段5发布器”文案；同步断言后复验通过。失败日志browsers.log保留；中间一次命令在frontend误用了根目录解释器相对路径，编辑未执行，后续已在仓库根正确执行，未把该轮记为通过。浏览器本轮覆盖既有页面回归，不证明真实发布按钮端到端。

## 未测与边界

真实断网/发布进程强杀、故意移动远程main、远程401/403/限流、容器进程内存检查、本轮托管CI、Linux宿主、并发管理员移动main均未验证；表中相关结果严格限定为模拟。GitHub跨请求无事务，main核对与创建PR之间存在竞争窗口。真实发布调用由本聊天授权后通过产品HTTP API执行，未验证人工点击发布按钮端到端；既有三浏览器结果仅覆盖页面回归。阶段6尚未实施，本阶段完成不代表整个MVP完成。

## 真实任务准备与人工审批交接

准备阶段：用户授权准备真实任务并自行审查批准。以下记录为发布前历史快照；最终批准与发布结果见本报告末尾。

首个square真实任务 e4a8a754-82a3-4903-9862-74fcc014858a 失败（repair_exhausted）；原执行器直接调用pytest参数化函数，缺value参数，实际不是补丁行为断言失败。完整事件与候选保留evidence/live-failed-square.json。修复agentforge/agent.py：冻结测试SHA校验保持，改由pytest在容器临时目录收集执行，支持参数化/fixture。新增正反回归验证3项全部通过及2失败1通过，不绕过独立断言。Windows容器挂载使app.py被Lint视为可执行，模型自主加入shebang后通过EXE002，没有人工修改候选代码。

新真实任务 d84edfc7-cc70-4c89-8ea7-dfc56b7ade99：Issue #2，5次模型请求，初轮lint失败后第二轮回归/Lint/独立验收退出码均0，独立pytest 3 passed（保留FastAPI TestClient弃用警告），Reviewer approved，状态awaiting_approval、approval=null。完整记录evidence/live-preapproval.json，待审摘要及Diff见evidence/REVIEW.md与approved-candidate.diff。审批digest为2e828a56dc66f15426d234f5e1acf49143a32896bf9aa677ef2cbb868e1d96ad。API以独立stage5-live数据目录在127.0.0.1:8000提供页面；实例信息live-api-session.json；API不继承模型凭证，Worker准备进程未配置GH_TOKEN。用户可点击批准当前摘要；未经用户批准不发布。

新增scripts/prepare_stage5_live.py为显式付费真实准备入口，执行一次Worker并导出证据，绝不自动批准。脚本依赖阶段3已配置的模型/镜像环境变量。新增用例后完整离线98项、Ruff、mypy39源文件、pip check、编译与外网阻断全部通过，见evidence/live-preparation-regression/summary.json。本轮未重跑浏览器或托管CI。当时尚未人工批准；后续真实发布结果见下文。


## 人工批准后的实际发布与远程核对

用户在本地页面批准上述digest，并在本聊天确认“批准了”；发布器读取当前approval（actor=local-user、digest完全一致）后才执行。批准记录human-approval.json保留数据库时间戳与聊天确认，不把Reviewer批准当成人工审批。

产品POST /runs/{id}/publish返回HTTP 200，任务completed。实际创建专用分支agentforge/d84edfc7-cc70-4c89-8ea7-dfc56b7ade99-2e828a56dc66，提交0800d48c0fd765fbd146a506155168211904ea61，Draft PR https://github.com/zzzy7c/test/pull/4 。重复POST仍返回该结果，published事件仅一次。远程API只读核对：一个PR、一个提交、父节点为冻结BASE、main未变、仅app.py改变，远程文件与重建批准补丁逐字节相等。最终文件SHA256为0cb6c1755968b4e37d9138f64a740d06546e5506e318945a4fe0cdc7cd12a039。

证据：publication-response.json、publication-repeat.json、remote-verification.json、remote-pr.json、remote-commit.json、remote-comparison.json、live-postpublication.json。live-preapproval.json与REVIEW.md继续保留审批前快照，不覆盖成发布后材料。本次只进行HTTP发布和只读核对、文档更新，没有修改已批准候选代码；因此沿用当前源码对应98项完整回归，不宣称重新运行模型/浏览器/托管CI。API继续供本机查看历史，未合并PR。


## 本轮审查修复（2026-11-29）

修复三项已复现问题：发布器未检查残留执行登记；publishing在API中断后无页面核对入口并阻塞队列；真实准备脚本缺配置时运行Fake却返回成功。

- 发布持有worker.lock后先检查active-model.json，存在即沿用Worker的隔离处理并返回cleanup_unconfirmed，不删除登记；再复用ContainerRunner.recover，停止无法确认时拒绝发布。门禁在读取发布缓存及全部远程请求之前，因此重复调用也不能绕过。测试覆盖模型登记、非法容器登记和回收无法确认，均零远程写入。
- publishing任务页面显示中断提示并启用发布/核对按钮。底层仍需锁及当前批准摘要；旧执行者存活持锁时拒绝，锁释放后查询既有分支/PR。API回归在远程副作用成功后注入SystemExit，保留publishing，再通过产品HTTP接口复用同一结果；这是进程退出窗口模拟，不是OS强杀实测。浏览器新增Mock响应场景验证按钮与状态刷新，三个引擎均通过。
- 准备脚本写入前验证Provider、三项模型配置、镜像ID，缺项退出2且旧证据不变、不建数据目录；完成后核对真实Provider及四项非模拟产物，模拟结果退出1。回归逐项覆盖缺配置及伪造完成状态。

验证首轮发现脚本report异构字典导致mypy错误，已改用类型化artifacts列表。浏览器首次因真实工作台占用8000而拒绝启动（review-fixes-browsers.log），未复用真实服务；新增私有测试端口配置后在8002独立夹具运行。类型检查/构建通过，三浏览器15项通过，证据review-fixes-browsers-final.log、review-fixes-browser.json、review-fixes-page.png。历史阶段4证据保持原样。

最终109项测试通过，Ruff check/format、mypy39源文件、pip check、编译和Python外网阻断全部通过；证据review-fixes-final-regression/summary.json；中间检查保存在review-fixes-regression。未重跑真实模型、Docker实际回收、远程发布、托管CI或OS强杀；原真实PR #4及审批记录继续保留为修复前真实链路证据，不冒充修复后真实复跑。本轮没有变更已发布补丁或main。
