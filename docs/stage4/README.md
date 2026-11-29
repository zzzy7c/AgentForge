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

后端：`python scripts/verify_stage1.py --evidence docs/stage4/evidence/regression`（使用项目解释器）。前端在frontend目录：`npm run check`、`npm run build`、`npx playwright install chromium`、`npx playwright test`。浏览器测试占用本机8000端口，启动独立临时数据库与Fake fixture，不使用业务数据，不连接模型/GitHub/Docker。

当前列表展示最近100任务、最早100事件；单份产物/事件展示区最多24000字符，超出明确截断，不使用innerHTML。完整记录仍可由分页events、artifacts API查询；页面不是完整日志下载器。过大材料需通过API检查完整内容后再决定，不以截断内容代表完整证据。用量未知保持null，不估算为零。
