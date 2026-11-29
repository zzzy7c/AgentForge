# AGENTS.md

## 项目说明

- 项目目录名为 `AgentForge`。
- 当前已包含 Git 元数据，origin 为 `https://github.com/zzzy7c/AgentForge.git`。
- 阶段0包含 `fixtures/demo` 演示源码、`tests/acceptance` 独立行为测试、`tests/unit` 协议模拟测试及 `scripts` 验证工具；尚未实现平台 API、Worker 或页面。
- 项目目标是构建一个 Agent 软件工程平台，将 GitHub Issue 转化为经过测试、审查并可生成 Pull Request 的代码变更。
- 阶段0验收与遗留问题见 `docs/stage0/REPORT.md`；后续阶段尚未开始。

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
