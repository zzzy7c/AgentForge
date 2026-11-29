# 阶段0验收记录

首次验收：2026-11-28；补充真实验收：2026-11-29。范围严格限于环境验证、演示任务冻结及协议探针。

## 现状核对

开始时只有 AGENTS.md、未跟踪的 docs/PLAN.md 和 Git 元数据，没有业务代码或依赖。
规划对此描述基本准确；AGENTS.md 的“无 Git 元数据”已纠正。保留原有规划，未开始阶段1。

## 工具及锁定决定

实测 Python 3.12.7、Node.js v22.22.2、npm 10.9.7、Git 2.54.0.windows.1、Docker Client/Server 29.8.1；WSL 默认 Ubuntu、版本2。
`py`、`gh` 不可用，验证不依赖它们。Docker 初次连接失败，启动已安装的 Docker Desktop 后引擎可用。

Python 使用仓库 `.venv`，安装 FastAPI/HTTPX/pytest/Ruff/mypy 并冻结全部传递依赖到 `requirements-stage0.lock`。
已验证 FastAPI 0.165.0、Pydantic 2.14.4、HTTPX 0.29.0、pytest 9.2.0、Ruff 0.17.6、mypy 2.4.1。
这是当前 Windows/Python 3.12 的精确版本快照，不是跨平台哈希锁；Linux 依赖兼容性未宣称通过。
Node 暂无应用或依赖；React/Vite/TypeScript 与 LangGraph 兼容性留到对应阶段，未虚构锁版本。
容器探针固定 Python 3.12.7 镜像标签，并将实际 digest 写入 docker.json；依赖测试暂在宿主虚拟环境执行。

## 逐项验收

| 规划标准 | 实际结果 | 证据 |
| --- | --- | --- |
| 工具版本与锁定、中文/空格路径挂载读写 | 通过；宿主写入、容器读取并写回、宿主校验均通过 | 本节、requirements-stage0.lock、evidence/docker.json、scripts/probe_docker.ps1 |
| 3任务固定基线、Issue、行为及红绿验证 | 通过；3项真实 Issue 已创建，固定基线及红绿测试均核对通过 | evidence/tasks.json、tasks/*.md、evidence/*.txt、evidence/*.patch |
| 真实模型调用及503/超时/认证错误模拟 | 通过；6项模拟测试、真实结构化输出及工具调用往返均通过 | tests/unit/test_model_probe.py、scripts/probe_model.py、evidence/model-live.json |
| 演示仓库读写权限和 Draft PR 目标 | 通过；zzzy7c/test 认证读取、推送基线及创建3个 Issue；Draft PR 目标 main | evidence/github.json |

固定演示基线为 `470c13261a0a2474cda709645381a7779165083a`，保存在独立 Git bundle，三项任务共用同一基线。
可用 `git clone --branch main docs/stage0/evidence/demo-baseline.bundle .stage0/demo` 恢复（目标需尚不存在，bundle 未包含 HEAD，需显式指定 main）。
只有 app.py、test_regression.py 属于演示仓库，平台持有独立验收测试；参考修复在临时副本执行，没有修改原始基线。
每个任务仅允许修改 app.py，允许范围最多1文件/300行，不允许改测试或验证配置。
`greet`：修复前1失败，修复后2通过；`square`：修复前2失败2通过，修复后4通过；`items`：修复前3失败3通过，修复后6通过。
基线回归1通过。任务清单记录测试 SHA256，patch 与完整失败/通过输出已保留。

## 可复现命令及结果

从仓库根目录执行（PowerShell）：

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-stage0.lock
.\.venv\Scripts\python scripts/verify_stage0.py
.\.venv\Scripts\python -m pytest -q
.\.venv\Scripts\python -m ruff check .
.\.venv\Scripts\python -m ruff format --check .
.\.venv\Scripts\python -m mypy scripts fixtures/demo/app.py tests/unit
.\.venv\Scripts\python -m pip check
./scripts/probe_docker.ps1
.\.venv\Scripts\python scripts/probe_model.py
```

11月29日重验：验证器 exit0、pytest 6通过、Ruff check/format通过、mypy 6文件通过、pip check 无冲突。Docker 中文/空格路径读写复验通过，镜像 digest 未变化。
演示 TestClient 测试各产生1条 StarletteDeprecationWarning：HTTPX 接入将来弃用，当前兼容且全部通过；保留警告，未通过过滤隐藏。未来升级时重新验证，当前阶段不扩大依赖范围。
模型探针缺少配置时 exit2，输出固定分类、不打印凭证；离线测试包含503、401、403、429、超时及结构化输出/工具结果回传模拟。
模拟超时使用 HTTPX MockTransport 抛出 ReadTimeout，不代表真实服务已完成超时测试。
11月28日未执行远程写入；11月29日根据用户明确授权推送基线并创建3个 Issue，未创建 PR、未修改用户全局 Git 配置。

## 真实验收结果（2026-11-29）

状态：**已完成**。阶段0四项验收标准均已通过，未开始阶段1。

- 模型：`https://ai.8888.name/v1`，`gpt-6.1-sol`；真实 JSON Schema 输出及工具调用、执行本地 echo、结果回传、最终响应均通过。无代码工作流介入，工具只处理 `ok=true`。证据为 evidence/model-live.json；密钥未写入文件。
- 用户授权的专用演示仓库：https://github.com/zzzy7c/test；认证 GET 200，push 权限已确认，实际普通推送成功，未使用 force push。推送前仓库无分支；推送后 main 的 SHA 与冻结基线一致。后续 Draft PR 目标明确为 `zzzy7c/test:main`，阶段0未创建 PR。
- Issue：https://github.com/zzzy7c/test/issues/1 （greet）、https://github.com/zzzy7c/test/issues/2 （square）、https://github.com/zzzy7c/test/issues/3 （items）。各自记录输入、预期行为、固定 SHA 和允许范围；任务清单保存对应 URL 及独立测试摘要。
- 发布命令：在当前进程中读取 `GH_TOKEN` 后运行 `.\.venv\Scripts\python scripts/publish_stage0.py`。脚本仅针对已授权固定仓库及 SHA，已有分支不匹配则拒绝覆盖，Issue 使用唯一标记恢复；重复运行核查结果见 evidence/github.json。
- 凭证存放在用户级环境变量，当前 PowerShell 需要显式读取：`$env:GH_TOKEN = [Environment]::GetEnvironmentVariable('GH_TOKEN','User')`；模型密钥同理读取 `STAGE0_MODEL_KEY`，另设 `STAGE0_MODEL_URL` 和 `STAGE0_MODEL_NAME` 后运行原探针。凭证值不打印、不保存到产物。
- 修正 bundle 恢复命令的 `--branch main`；修正离线重验覆盖真实 Issue URL 的问题：相同基线重验保留 URL，基线变化则清空关联。

## 遗留问题与边界

无阻塞阶段0验收的遗留项。真实模型探针仅证明本次该模型/端点协议兼容，不证明长期稳定或平台工作流已实现。
保留前述 TestClient 弃用警告和 Windows 依赖快照的跨平台限制；LangGraph、前端依赖与容器内完整依赖安装留待对应阶段。
阶段1—6仍为待开始；真实 Draft PR 属于阶段5。

## 本轮修改复核（2026-11-29）

审查后修正以下问题：发布前校验 bundle 检出的 HEAD 必须等于已授权固定 SHA，且任务清单必须是该基线的三项任务；Issue 查重读取分页并排除 PR，超过探针上限则拒绝继续；发布和红绿验证脚本拒绝 Python 优化模式，避免 assert 校验被跳过。
新增4项离线回归，覆盖错误 bundle SHA、第二页已有 Issue 及两个脚本的优化模式拒绝。

最终结果：pytest **10通过**；三项红绿验证通过且保留原 Issue URL；Ruff check/format通过；mypy **7文件通过**；pip check、compileall、git diff --check通过。Docker 中文/空格路径读写再次通过。GitHub 本次仅作认证只读复查：main SHA、3个 Issue（无重复）、独立测试 SHA256 均匹配。
本次未重复调用真实模型、未重新执行远程发布；真实模型及普通推送证据沿用同日已验收记录。新增发布防护使用离线 Git 仓库和 HTTPX MockTransport 测试，没有通过远程写入验证错误分支。
没有平台页面、package.json 或打包入口，故前端构建、浏览器主流程和应用包构建不适用；compileall 仅验证 Python 编译，不代表产品构建。
尚未在全新虚拟环境从锁文件重装，也未验证 Linux 完整依赖安装、真实模型长期稳定性或并发发布。阶段0发布器面向单次串行探针，不承诺阶段5的并发/超时副作用去重。
