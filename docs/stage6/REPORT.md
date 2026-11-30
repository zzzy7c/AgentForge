# 阶段6：实现与逐项验收

日期：2026-11-30。状态：待验收。实现、本机离线及真实评测已完成；本轮托管CI和另一台空白机器部署未验证，不记通过。阶段0—5已经验收，不代表阶段6或MVP已完成。

## 前置依赖核对

已阅读PLAN和阶段5REPORT：阶段5正式验收完成，真实Issue #2 → Draft PR #4的批准/远程逐字节核对证据存在；审查修复后109项离线回归通过。历史真实PR不冒充本轮真实运行。阶段6新增冻结数据与独立断言已经准备。首次直接使用AGENTFORGE环境时真实预检退出2（evidence/live-preflight/exit-code.txt），保留失败历史。进一步读取仓库已确认的stage0/model-live端点与模型、stage2/containers不可变镜像ID，复用环境中已有STAGE0_MODEL_KEY（不输出值），通过docker desktop start启动引擎并确认原镜像存在，已恢复真实配置并启动evidence/live-attempt1。密钥值不写入文件，保存模型、端点SHA256及镜像；没有GitHub发布凭证进入批量进程。


## 实现与复现协议

- `dataset.json`冻结10项任务，固定阶段0 BASE，Issue文本及独立断言均绑定SHA256。覆盖名字清理、整数平方、分页参数校验、组合修改和边界变体。**它们来自同一个3端点演示程序，存在高度相关性，不是10个独立仓库或10个真实GitHub Issue。** `issue_url`仅用于现有白名单工作区搬运；模型读取对应冻结本地需求，不把Issue #1当作其他9项真实Issue。参考修复不进入模型上下文。
- `scripts/evaluate_stage6.py`默认只跑离线参考红绿，`--live`才进行真实模型60次运行：10任务×两策略×3次。输出目录必须不存在，防止覆盖失败历史。完整配置先校验，再创建执行数据；输出目录可留下空的预检目录，不伪造结果。每个实验独立Store/工作区，按重复次数交替策略顺序；使用相同模型、端点指纹、镜像、30次请求、30秒请求时限、900秒任务时限、两轮修复及相同回归/Lint/独立测试与补丁策略。
- multi复用Planner/Coder/Tester/Reviewer；single仅用模型生成Patch及读取确定性测试反馈，不额外调用Planner/Reviewer。单Agent仍受同一独立Tester与边界约束；它不是Fake。两策略调用上限相同，实际调用次数允许不同。产品API不暴露策略或任务覆盖入口。
- 每次保存run、事件、全部候选diff/测试退出码、用量与耗时；仅四节点产物完成、确定性测试通过、未被策略阻止且停在awaiting_approval才算成功。真实批量流程无人工编辑接口、无审批/发布调用。模型超时、服务错误和预算耗尽均作为失败进入分母。cleanup_unconfirmed立即停止批次，不绕过门禁；中断批次只算部分数据，不算完成60次，旧输出保留；后续须先核对旧执行停止并处理登记，才可使用新目录重跑。
- 指标：成功数/总数；首次通过率分母为所有已运行任务，仅成功且只验证1轮计入分子；平均修复次数为所有任务的max(验证轮数−1,0)均值；耗时含工作区准备/清理，median与nearest-rank P95；已知total_tokens只求存在的字段，缺失比例按实际请求记录统计。零记录/零样本为null；已知Token合计不视为完整总量。供应商价格和计费模型未采集，估算费用为null。脚本保守采用multi有6项**每项3次均成功**作为门槛；缺60次数据即未完成，不从部分结果推断门槛。

复现（仓库根、PowerShell，使用锁依赖解释器）：

```powershell
.\.venv\Scripts\python scripts/evaluate_stage6.py --evidence .agentforge/stage6-offline-new
# 完整真实配置参见阶段3README；此命令最多60任务，可能产生费用，默认不发布
.\.venv\Scripts\python scripts/evaluate_stage6.py --live --evidence .agentforge/stage6-real-new
```

## 按PLAN逐项验收

| 标准 | 状态与实际结果 | 证据与限制 |
| --- | --- | --- |
| 无模型凭证CI含核心状态、恢复、工具边界、发布去重、Lint/类型/前端构建 | 本机检查见下；CI配置已扩展，托管本轮未验证 | `.github/workflows/stage1.yml`的offline执行全量默认测试及新增冻结红绿；frontend已有类型、构建、浏览器和harness。没有推送/触发Actions，不能写远程通过。 |
| 同模型/冻结配置，两策略10×3，共60次 | 两轮各60次真实完成 | 首次预检退出2后已恢复仓库确认的配置。第一轮60次已完成，完整结果见live-attempt1；修正提示后第二轮60次已完成。离线参考修复不计真实成功。 |
| 成功、首次通过、修复、median/P95、Token/费用/缺失用量比例 | 真实指标已采集并复核，费用未知 | 第二轮完整指标见下表及live-attempt2/metrics.json，费用未知。第一轮单列保留。 |
| 10项中至少6项真实成功 | **真实通过：7项各3次均成功** | 第一轮多节点仅4项三次均成功，未达到预先采用的6项门槛；原结果保留。已修正模型提示与策略不一致后新目录完整重测，多节点7项各3次均成功，见live-attempt2/acceptance.json。 |
| 至少1条真实Issue→Draft PR；2个失败案例；批量不发布 | 历史真实链接及失败案例齐备；120次真实批量未审批、不发布 | [Issue #2](https://github.com/zzzy7c/test/issues/2) → [PR #4](https://github.com/zzzy7c/test/pull/4)，不是本轮复跑；失败案例见下。 |
| 新环境README启动/离线示例、依赖/凭证/资源/命令 | Windows新Python venv锁安装与离线示例通过；前端npm ci后类型/构建通过 | clean-install.txt、clean-pip-check.txt、clean-offline-example.txt（5项）、clean-uvicorn.txt；本轮没有在另一台空白Windows机器操作页面，不能扩大为全新机器端到端通过。README给出API/Worker两进程与页面步骤，实际进程覆盖见完整回归。 |
| CI扩展、安装与断网测试分开、平台声明 | 配置完成、本机隔离验证；托管CI未测 | 锁安装后再运行allowlist无凭证/Python socket外网阻断验证；Windows必验，Linux容器沿用阶段2—5历史真实证据；本轮120次真实流程使用Linux Docker工具，未另重跑阶段2故障专用演练；Linux宿主不声明支持。 |

## 本轮检查与失败历史

10项独立断言全部原始代码退出1、参考修复退出0，且参考修复后原有回归也通过。见evidence/offline/offline.json及20份原始日志。这是宿主Python离线红绿，不是Docker执行或模型效果。

新增3项聚合/冻结输入测试，以及单Agent首次通过、失败后修复、耗尽两轮等3项测试；单Agent模拟模型仅允许Patch请求，确认不额外调用Plan/Review，复用原独立Tester。聚合算例验证服务错误计入分母、部分Token字段为缺失用量、无样本不填0。

首轮完整回归114通过/1失败：并行验证负载下模拟503进程未在1秒内启动，被识别为model_timeout；非超时模拟用例改为5秒测试预算，挂起超时测试保持1秒，产品仍30秒。首轮mypy发现测试的旧ignore被误删，已恢复。日志evidence/regression保留，不记为通过。随后在全新锁环境执行最终完整检查，结果见evidence/final-regression/summary.json。

前端类型/构建和5项harness通过；三引擎15项页面场景通过（evidence/browsers.txt、browser.json、page.png，独立8002端口）。前端锁重新npm ci安装后再次类型/构建通过，日志frontend-*.txt。历史stage4证据已恢复，不覆盖旧报告证据。

## 两个实际失败案例与演示建议

1. 阶段5首次真实square：执行器直接调用参数化pytest函数缺value参数，任务repair_exhausted；这是执行器错误，不将其算作模型不会修square。改为pytest收集冻结断言，后续真实任务通过。原始记录 `docs/stage5/evidence/live-failed-square.json`，修复后真实审批/发布链路见阶段5报告。
2. 阶段4首轮Windows托管CI：Git自动转CRLF使冻结测试字节SHA不符，6失败；强制LF后远程Actions 46262022836两个job成功。见阶段4REPORT与evidence/ci-final-run。本阶段冻结断言固定LF；需求Markdown按首次冻结字节固定CRLF，检出时保持摘要，不改动评测输入。

展示时先运行Fake页面演示任务/证据/拒绝与取消，再展示历史真实Issue #2、批准摘要和PR #4逐字节核对，最后打开本报告说明已完成的真实对照、剩余未验收项与已知边界。不可把Fake演示或历史单次PR讲成10任务评测结果。

## 尚需完成

真实评测及6/10门槛已经完成。仍需本轮Windows托管CI的Actions链接及产物，另一台空白机器README端到端启动尚未验证；当前仅有全新本机Python锁环境、npm ci及API/Worker进程测试。本阶段保持待验收，MVP未宣告完整完成。没有新建PR，Linux宿主、手机真机、真实Docker故障专用演练本轮未测。

## 第一轮真实评测及修正（保留失败）

`evidence/live-attempt1`实际完成60次，脚本退出1（门槛未达）。多节点20/30成功、首次通过率0%、平均修复0.667、耗时中位42.320秒/P95 56.109秒、已知Token 643843、请求usage缺失1.67%；单Agent15/30成功、首次通过率0%、平均修复0.500、中位17.164秒/P95 25.516秒、已知Token 226778、缺失2.22%。费用均未知。多节点8次model_patch_denied、2次model_timeout；单Agent14次model_patch_denied、1次model_invalid。成功的首次验证均受Lint反馈影响而需修复，因此不能把首次通过率写为成功率。

原提示允许限定模块调用fastapi.Query，但正向补丁策略要求from fastapi import Query并禁止新增模块导入；这会诱导模型产生被策略拒绝的补丁。修正仅令两策略共用提示明确正确导入与Query调用，未放宽策略或修改独立测试；模型/镜像/任务/调用与修复预算保持一致。新轮`evidence/live-attempt2`已保存源码SHA256与独立60次结果；原轮不覆盖、不合并计成修复后的结果。一次任务中的代码没有人工修改。


## 修正后最终真实结果

完整60次、同一gpt-6.1-sol与镜像/任务/预算配置；脚本退出0。模型请求监督30秒，连接5秒、读取20秒；不承诺撤销供应商计算。见live-attempt2/config.json、results.json、metrics.json、acceptance.json及60份完整运行记录。

| 指标 | 多节点 | 单Agent |
| --- | --- | --- |
| 成功数/总数 | 27/30 | 30/30 |
| 首次通过率（所有任务为分母） | 0% | 0% |
| 平均修复次数（包含失败） | 0.900 | 1.000 |
| 耗时中位数 / P95（秒） | 46.696 / 53.125 | 24.796 / 33.421 |
| 已知total_tokens合计 | 776723（部分已知） | 310901 |
| 实际请求用量缺失比例 | 2.083% | 0% |
| 估算费用 | 未知，未采集计价 | 未知，未采集计价 |
| 失败原因 | model_invalid 2；model_timeout 1 | 无 |

多节点三次均成功的7项：greet、square、items、greet-square、greet-blank、square-zero、items-negative。组合greet-items、square-items、greet-square-items各有一次模型错误，不隐藏。没有人工改候选代码，没有放宽补丁策略或独立断言。首次验证普遍因Windows挂载可执行属性触发Ruff EXE002，模型自主补shebang后重验；首次通过率0%不等于行为测试全部初次失败。

在此小型相关数据集上，单Agent成功更多、耗时更短、已知Token更少；不能据此证明对其他仓库普遍更优，也没有多节点更优的证据。多节点调用次数更多，因此会暴露于更多请求故障；这是结果解释的假设，不把model_invalid直接归因于服务端。

修正后115项离线测试、Ruff check/format、mypy42源文件、pip check、compileall及无凭证/Python外网阻断全部通过，见prompt-fix-regression/summary.json，源码SHA与该轮Python一致（后续门禁修改见末节）。新增行尾规则的真实Git索引往返验证20文件逐字节一致，见checkout-roundtrip.json。最后审计两批所有成功产物三项退出0、simulated=false、无published事件；238个文件按可用凭证值扫描无匹配，Docker查询无agentforge容器残留，见final-audit.json。该扫描不等价于完整安全审计，不声称供应商未计算或日志之外内存无凭证。


## 本轮审查修复：跨批次执行门禁

修复新数据目录绕过旧停止登记的问题。真实入口在创建Worker之前持有固定 `.agentforge/stage6-control/evaluation.lock`，整个批次不释放；锁文件不会删除。独占创建active-batch.json绑定执行目录，异常退出、Ctrl+C或强杀会保留登记。正常返回时仍检查本批所有任务的模型/容器登记，存在登记或明确报告cleanup_unconfirmed就保留批次门禁并拒绝后续执行。门槛未达但已正常清理的批次可以释放门禁，不把评测失败等同于清理失败。

启动时也拒绝stage6旧批次遗留的active-model.json和active-container.json，不尝试猜测旧PID或自动删除登记。发现持锁运行返回evaluation_busy；发现残留/不完整批次登记返回cleanup_unconfirmed。人工须核对批次目录中的模型进程、容器及执行登记；即使批次登记写入时崩溃导致内容不完整，也保守拒绝。确认停止后才可处理登记，不提供一键强制清除。更换--evidence、Provider配置或创建新的随机批次均不会跳过固定门禁。锁覆盖同一仓库检出的真实评测脚本，不扩展宣称所有任意数据目录的产品Worker全局互斥；升级时应先停止旧版本评测进程。

7项新增回归覆盖正常批次释放、模型/容器未确认停止、两类旧登记、真实Windows子进程争抢/强杀后重启，以及入口在创建Worker前拒绝残留批次。首次进程测试观察到Windows在kill/wait后短暂仍报告锁忙，测试限定5秒内等待OS释放，在此期间仍要求拒绝执行，最终验证持久登记继续拒绝启动。

同时修正README的断网测试顺序和本报告“未完成的真实对照”旧表述。验证证据保存在evidence/review-fixes-regression；历史完整检查与两轮120次真实评测保持原样，属于门禁修复前，不视为修复后重跑。本次不执行付费模型、Docker故障实测、远程发布、托管CI或其他机器部署。

补充入口故障模拟：批次主体显式抛出cleanup_unconfirmed且未写任务级登记，首次/再次入口均退出1，主体仅执行1次，批次登记保留；见evidence/review-fixes-entry.json。该结果为离线模拟，不代表真实挂起模型或容器故障实测。

门禁修复后最终完整检查：122项测试通过（156.33秒），Ruff check/format、mypy（42源文件）、pip check、compileall及无凭证/Python外网阻断均退出0；summary.json的Python源码摘要与当前文件一致。历史115项与两轮真实评测不替代本轮结果。
