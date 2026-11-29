# 阶段4：本地页面与审批

前置核对：阶段3 REPORT.md 已验收，regression/summary.json 83项测试及全部检查退出0；沿用其API、事件、四节点产物和恢复边界。阶段4不增加Python依赖。

## 启动

在 frontend 目录执行 `npm ci`、`npm run build`；然后在仓库根目录分别启动：

```
.\.venv\Scripts\python -m uvicorn agentforge.api:create_app --factory --host 127.0.0.1 --port 8000
.\.venv\Scripts\python -m agentforge.worker
```

打开 http://127.0.0.1:8000。先构建再启动API；API仅在发现frontend/dist时挂载页面。页面与API同源，不启用跨域开发服务器。两进程共用原有AGENTFORGE_DATA_DIR。默认Fake明确标为模拟，不声称测试或模型成功；真实模式继续依照阶段3README配置。

## 审批与恢复

GET /runs/{id}/review 返回整组产物及摘要；POST /runs/{id}/decision 接收 digest 与 approved。摘要包含Issue URL、全部节点内容与存储哈希；事务内重新核对，变化返回409。Approval保存在业务库，绑定local-user、本地时间和摘要。拒绝转cancelled；批准仍awaiting_approval，仅记录决定，阶段5负责发布前再次校验；当前没有发布接口或GitHub写操作。

页面2秒轮询，保存所选任务ID，接口不可用显示错误；恢复API后继续加载。离线needs_attention可恢复并复用节点；真实中断/清理不确定禁止自动恢复并提示人工处理，不直接删除登记。取消不会声称未知外部操作已停止。

Host限定loopback authority，Origin存在时必须精确同源，cross-site请求拒绝；无Origin的本地CLI兼容。不是多用户身份认证。必须按上述命令绑定127.0.0.1，不对公网部署。

## 检查

后端：`python scripts/verify_stage1.py --evidence docs/stage4/evidence/regression`（使用项目解释器）。前端在frontend目录：`npm run check`、`npm run build`、`npx playwright install chromium firefox webkit`、`npm run test:browsers`。浏览器测试占用本机8000端口，启动独立临时数据库与Fake fixture，不使用业务数据，不连接模型/GitHub/Docker。

当前列表展示最近100任务、最早100事件；单份产物/事件展示区最多24000字符，超出明确截断，不使用innerHTML。每个节点可点击“展开完整产物”查看完整Diff与日志；模型用量独立展示，避免被早期长事件遮挡。完整记录仍可由分页events、artifacts API查询，不以默认截断内容代表完整证据。用量未知保持null，不估算为零。


## 补充验收（2026-11-29）

- 三浏览器固定场景使用临时库与私有 `/__fixture/reset`、`/__fixture/recorded`；这些路由只在脚本创建的测试应用中注册，产品API没有这些路由。每场景重置，避免浏览器间状态串扰。历史真实材料来自阶段3live.json，50KB Diff/日志后缀仅为合成展示压力数据，明确标注，不计真实模型成功。
- 显式付费真实页面验证：在frontend目录执行 `npm run test:live`；依照阶段3设置 AGENTFORGE_MODEL_URL/MODEL/KEY 和不可变 AGENTFORGE_TOOL_IMAGE。测试使用 `.venv/Scripts/python.exe`、独立 `.agentforge/stage4-live-*` 数据目录和127.0.0.1:8001，启动真实API/Worker，浏览器创建冻结greet任务、核对真实材料、批准、停止API进程树并确认端口关闭，再启动新API检查摘要持久化。成功后停进程，不发布PR。证据为live-browser.json、live-page.json、live-page.png；失败保留运行目录及原执行登记，不删除登记绕过确认。
- CI在原stage1.yml新增Windows前端job，安装锁依赖、检查、构建、安装三种浏览器并运行离线场景。CI不运行付费真实模型测试，不需要模型或演示仓库写凭证；证据上传为stage4-browser-evidence。实际远程运行结果见REPORT和evidence/ci.json。


## 真实验收脚本审查修复

`npm run test:live` 启动前检查8001端口，已被占用则立即失败；不向现有服务提交任务。每次启动/重启生成独立随机实例标识，通过私有 `scripts.stage4_live_api:create_live_app` 的只读identity路由核对，检查启动子进程未退出，外来HTTP响应一律拒绝。identity路由仅属于验收入口，产品 `agentforge.api:create_app` 不提供此路由。`AGENTFORGE_LIVE_INSTANCE_ID` 由脚本自动传递，不是业务配置。

后端完成后仍等待页面轮询：审批状态、base SHA、Diff、退出码、用量和批准按钮均出现后才截图/审批，不再读取一次文本就断言。离线回归命令 `npm run test:harness` 覆盖端口占用、抢占后外来服务、子进程退出、合法实例及延迟渲染；使用本机临时HTTP服务/子进程，不发出模型请求。CI新增该命令；之前成功的Actions记录对应修复前快照，本次未重跑远程CI或付费模型，不能把旧记录作为新脚本端到端通过证据。
