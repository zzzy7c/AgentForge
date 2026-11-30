# AgentForge

本机单用户 Agent 软件工程演示平台：将白名单 GitHub Issue 转为通过独立测试、经人工审批后可发布的 Draft PR。阶段0—6已在既定演示范围内完成验收：真实评测多节点7/10项三次均成功，提交16e3979的Windows托管CI通过，用户另机离线启动及API重启持久化证据通过。另机自动化命令输出未完整留存，相关检查单独引用同提交CI；完整证据和限制见[阶段6报告](docs/stage6/REPORT.md)。

真实历史交付：[Issue #2](https://github.com/zzzy7c/test/issues/2) → [Draft PR #4](https://github.com/zzzy7c/test/pull/4)。同一批准补丁与远程提交的核对见 [阶段5报告](docs/stage5/REPORT.md)。批量评测不创建PR。

## 本机启动（PowerShell）

支持已验证的 Windows/Python 3.12.7、Node 22.22.2、npm 10.9.7、Git 2.54。Linux仅为Docker工具执行环境；未验证Linux宿主Worker。离线示例不需要Docker、模型或GitHub凭证。

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-stage1.lock
cd frontend
npm ci
npm run check
npm run build
cd ..
$env:AGENTFORGE_PROVIDER = 'fake'
$env:AGENTFORGE_DATA_DIR = "$PWD/.agentforge/local-demo"
.\.venv\Scripts\python -m uvicorn agentforge.api:create_app --factory --host 127.0.0.1 --port 8000
```

另一PowerShell窗口设置相同的 `AGENTFORGE_DATA_DIR` 和 `AGENTFORGE_PROVIDER=fake`，不配置 `AGENTFORGE_TOOL_IMAGE`，运行 `.\.venv\Scripts\python -m agentforge.worker`。访问 http://127.0.0.1:8000，提交 `https://github.com/zzzy7c/test/issues/1`。Fake材料明确标注模拟，停在审批前，不能用于真实发布。关机前Ctrl+C退出两个进程；不要删除锁或执行登记绕过恢复检查。

新环境最小离线示例验证：`.\.venv\Scripts\python -m pytest -q tests/unit/test_stage1.py`。完整无凭证/Python外网阻断检查：`.\.venv\Scripts\python scripts/verify_stage1.py --evidence .agentforge/local-checks`。依赖安装完成后，在外网阻断条件下测试；Python审计钩子不等于OS防火墙。

## 执行与边界

```mermaid
flowchart LR
  UI[React本机页面] --> API[FastAPI / SQLite业务库]
  API --> W[单Worker / OS锁与租约]
  W --> P[Planner → Coder → Tester → Reviewer]
  P --> D[受限Docker工具 / 固定独立断言]
  P --> A[等待绑定摘要的人工审批]
  A --> PUB[独立发布器 → GitHub Draft PR]
```

LangGraph checkpoint与业务库分离。真实模型请求有持久登记和可终止子进程；无法确认停止即阻止后续执行。仅可修改固定基线的 `app.py`，正向语法策略限制代码形态；不是任意仓库或恶意代码执行平台。工具执行关闭网络、非root、只读挂载，1 CPU/256MiB/64进程、单命令120秒；任务900秒、30次模型调用、最多两轮修复。预算不是费用上限，缺失usage记未知。

真实配置和镜像准备见 [阶段2](docs/stage2/README.md)、[阶段3](docs/stage3/README.md)。模型使用 `AGENTFORGE_PROVIDER=chat_completions` 与 `AGENTFORGE_MODEL_URL/MODEL/KEY`；工具使用不可变 `AGENTFORGE_TOOL_IMAGE=sha256:...`。发布仅API进程设置 `GH_TOKEN`，建议仅演示仓库Contents/PR写权限；不向Worker、模型或容器传Token。批准与发布分开，不自动合并或写main。

## 评测、失败与交付

[阶段6协议与逐项验收](docs/stage6/REPORT.md)记录10项相关任务的局限、两策略预算、指标定义及未测项。离线红绿入口：`.\.venv\Scripts\python scripts/evaluate_stage6.py --evidence .agentforge/eval-offline`。真实60次付费运行需完整真实配置，使用 `--live`；输出目录必须不存在，重复实验保留旧证据。所有真实批次共用 `.agentforge/stage6-control/evaluation.lock` 和 `active-batch.json`；并发运行或残留登记会阻止新批次。中断后先人工核对旧模型进程和容器已停止，再处理登记；不能通过新输出目录或删除锁绕过核对。

两个实际失败案例：阶段5首次square因执行器直接调用参数化pytest函数失败，改用pytest收集后复验；阶段4首轮托管CI因Windows CRLF改变冻结断言SHA失败，以.gitattributes强制LF后复验。原因、原始失败记录及修复边界见 [阶段5报告](docs/stage5/REPORT.md) 与 [阶段4报告](docs/stage4/REPORT.md)。这些案例说明执行器和环境同样影响结果，不以模型审查代替独立测试。

GitHub Actions的Windows任务先安装锁依赖，再运行无凭证的状态/恢复/工具边界/发布去重测试、Ruff、mypy及前端类型/构建/浏览器检查。阶段6新增冻结红绿检查；提交16e3979的[托管运行46385460814](https://github.com/zzzy7c/AgentForge/actions/runs/46385460814)两个job均通过：122项后端测试、10项冻结红绿、前端类型/构建、15项浏览器及5项harness。下载证据与剩余未验收范围见阶段6报告。
