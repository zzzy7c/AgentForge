# 阶段2验收报告

日期：2026-11-29。状态：**已完成（审查问题修复并复验）**。原缺失的真实 Windows 符号链接越界验收已在启用开发者模式后补验通过；结合本报告已有各项证据，阶段2验收完成。阶段3未开始。

前置依赖已核对：docs/stage1/REPORT.md 原有标准及S1-01至12全部通过，无阶段1阻塞项；当前 Docker Desktop 4.93.0 / Engine 29.8.1 的 linux/amd64 引擎可用；阶段0 bundle与固定SHA可读取。本轮未重跑阶段0真实模型/GitHub授权，它们不是阶段2工具离线验收的必要条件。

## 实现及修复

新增 tools.py、固定依赖镜像、显式容器验收入口及3项默认离线单元测试；Worker可选接入真实基线，仍保留Fake工作流。受信配置与运行入口见 README.md。业务结果提交沿用租约防护；执行登记持久化并先回收后领取。基线失败不执行任何Fake节点。未新增Python宿主依赖。

本轮发现并修复 verify_stage1.py 在 Windows 默认GBK下无法读取UTF-8 Ruff诊断的问题，现显式UTF-8解码；第一次回归测试通过但验收器中途退出，不能作为完整成功证据，之后已完整重跑。初次容器探针误把基础镜像公开GPG_KEY当作凭证；已修正凭证匹配并完整重跑。

## 逐项结果

| 计划标准 | 实际结果 | 证据与限制 |
| --- | --- | --- |
| 独立工作区/base SHA，原检出不变，保留报告并清理 | 通过（冻结演示范围） | containers.json：独立UUID worktree、原fixtures字节及HEAD不变、Worker成功后路径消失；faults.json：失败清理，事件留存。未接任意远程仓库 |
| ../、绝对路径、符号链接、敏感文件、任意Shell、未授权命令拒绝并记事件 | 通过 | 默认工具测试和containers.json验证路径/敏感文件/命令；补验 evidence/symlinks.json 验证真实绝对、相对及悬空链接，read/patch/files/search共12次拒绝并记录事件，外部文件不变，工作区已清理 |
| 非特权非root、无敏感挂载、禁网/CPU/内存、120秒父子终止 | 通过（本机Linux容器） | 固定Docker参数，容器内部探针验证uid65534、仅loopback、无Docker socket与凭证变量；containers.json的120秒挂起父子进程演练及停止确认。宿主HOME未挂载，镜像自带公开GPG_KEY不是GitHub凭证 |
| 依赖准备和运行分离，禁止安装/改命令 | 通过 | 固定基础digest和stage0 lock实际构建成功，运行只接受image ID与regression/lint枚举；只读根/工作区、禁网；任意pip命令拒绝 |
| 一致Diff、退出码/日志；基线失败停止 | 通过 | containers.json重复Diff摘要相等、真实回归退出0与日志；faults.json真实失败退出码与baseline_failed、零节点产物、工作树清理 |
| API取消10秒内、120秒超时后10秒内、总截止、无残留、后续领取、无法确认阻止执行 | 通过（已测边界） | containers.json：FastAPI TestClient取消与真实容器，记录耗时；faults.json：总截止/遗留容器回收/后续任务；离线test_unconfirmed_cleanup_keeps_journal证明Docker不可用时保留登记并拒绝recover。阶段2取消用例为进程内ASGI请求，非独立HTTP服务；阶段1真实HTTP回归仍通过 |
| 实际Linux容器验证，区分Windows宿主 | 通过（Windows宿主+Linux执行） | 两个显式验收器均实际运行Docker Linux容器；不声明Linux宿主Worker支持 |

## 已运行检查

- `scripts/verify_stage2.py`：完整运行通过，含真实120秒超时；证据 evidence/containers.json。
- `scripts/verify_stage2_faults.py`：实际容器故障用例通过；证据 evidence/faults.json。
- `scripts/verify_stage1.py --evidence docs/stage2/evidence/regression`：33项默认测试通过（约99秒）；Ruff check/format、mypy 25源文件、pip check、字节码编译及Python外网拒绝检查全部退出0。证据 regression/summary.json 和 check-0至7.txt。
- Git diff --check通过；验收完成后docker ps无agentforge运行容器。依赖镜像保留用于复现。

## 未验证与边界

原符号链接创建权限1314问题已通过启用开发者模式解除，并完成真实补验；这不是以跳过测试替代通过。没有触发远程CI、Linux宿主验收、真实模型修改、Issue在线读取或发布。当前仅固定演示仓库，不是任意恶意仓库沙箱。未进行Docker daemon在真实运行中失联的故障演练（已验证拒绝回收的模拟分支）、宿主强杀Worker时的完整API队列联调（已验证实际遗留容器登记回收）；这两项作为强化检查保留，不以单元测试声称系统故障已实测。阶段2取消验收未启独立HTTP进程，不与阶段1HTTP证据混同。

## 符号链接补验（2026-11-29）

新增显式入口 `scripts/verify_stage2_symlinks.py`，缺少权限直接失败，不跳过或伪造成功。当前普通权限进程实际创建绝对、相对及悬空符号链接；绝对/相对链接还直接读取外部哨兵，以证明链接真实有效，再验证受限工具拒绝访问。12次拒绝均产生 tool_denied/path_denied 事件，哨兵内容不变、不创建悬空目标，工作树最终删除。证据 evidence/symlinks.json 含平台、Python版本、逐项结果、事件与实现/验收脚本SHA256。

补验命令已执行通过：`python scripts/verify_stage2_symlinks.py`。新增脚本 Ruff检查与格式、含 agentforge/scripts/fixtures/tests 的 mypy（25源文件）通过。本次仅新增独立验收脚本及文档，未修改业务实现；未重跑120秒Docker演练和完整33项回归，沿用本报告已有结果，不把它们描述为本次重新运行。远程CI、Linux宿主及其他未测强化项目仍保留上述边界。

## 审查修复与复验（2026-11-29）

审查发现两项原有验收未覆盖的问题，先前“已完成”结论不足以覆盖这两个边界，已重新修复并复验：

- Worker在持有执行锁后，无论是否配置镜像，都先检查和回收执行登记。未确认停止时拒绝领取；不会通过删除镜像配置绕过。回收本身不需要镜像。新增离线回归验证Docker不可用时任务仍queued、登记保留；恢复成功后才允许推进。实际Linux容器用例验证移除镜像配置后的Worker回收运行中的遗留容器，再执行排队任务，证据faults.json中的disabled_tools_orphan_recovered。
- Docker create/start/inspect/logs前后均检查取消、总截止和租约；create期间取消后不调用start。工具共用从创建开始的总deadline，每条执行期Docker CLI最多阻塞2秒且不超过剩余工具时限；rm和确认查询共享6秒清理deadline。运行中SQLite guard的锁等待上限改为0.5秒，避免原默认10秒等待占满停止窗口。无法确认停止仍保留登记并返回cleanup_unconfirmed，不宣称已清理。

新增6项默认测试覆盖无镜像回收门禁、create期间取消/截止/租约丢失、共享清理deadline、创建阶段工具时限，工具单元测试合计9项通过。create取消及Docker延迟采用确定性故障注入，不描述为真实daemon延迟试验；实际容器取消、120秒超时、总截止、遗留回收及符号链接另以显式验收器复验。清理预算约束的是受监督CLI等待，宿主进程被系统冻结或Docker不可用时不保证实际停止，必须保留门禁。

本次修复后完整复验：39项默认测试通过；Ruff check/format、mypy（25源文件，验收器含offline为26源文件）、pip check、字节码编译、外网拒绝检查均通过。实际Linux容器取消停止约0.22秒，120秒工具超时及清理合计约120.20秒；补充容器故障与真实Windows符号链接验收均重跑通过。evidence/regression/summary.json、containers.json、faults.json、symlinks.json已更新，覆盖当前实现。阶段2恢复为已完成；未测平台、真实daemon延迟/失联及其他强化场景仍保留前述边界。
