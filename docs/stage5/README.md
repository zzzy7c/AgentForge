# 阶段5：Draft PR 发布器

状态：已完成。真实人工批准后发布 [Draft PR #4](https://github.com/zzzy7c/test/pull/4)，远程提交与批准补丁一致；详细结果和未测边界见 REPORT.md。

## 使用

沿用阶段4的 API/Worker 和锁定依赖，不新增依赖。API 进程需显式设置 `GH_TOKEN`；不会自动读取用户级凭证。仅支持 `zzzy7c/test` 的冻结基线与三个白名单 Issue，目标 `main`。建议细粒度 Token 仅授权此仓库的 Contents: write 与 Pull requests: write。本次凭证已验证创建tree/commit/专用引用和Draft PR；不据此宣称其他端点或任意Token可用。

1. 按阶段3/4说明运行真实任务，确认 regression、lint、acceptance 均退出0及 Reviewer 通过。
2. 页面检查当前产物并批准摘要。批准本身不发布。
3. 点击“发布 / 核对 Draft PR”，或 POST `/runs/{id}/publish`，JSON 为 `{"digest":"当前64位摘要","approved":true}`。API 仍限制本机来源。
4. 查询任务事件中的 `published` 获取分支、commit SHA、PR URL；失败查看受控原因。响应丢失或API中断后，awaiting_approval、needs_attention、publishing状态均可点击相同按钮核对；若旧发布仍持锁返回冲突，不并发发布。不能通过普通 resume 重跑真实模型。

发布采用 GitHub Git Database API 创建 tree/commit/专用引用，等价于把已批准提交发布到远程分支；不执行带凭证的 Git CLI。只重建 app.py，重新生成 Diff 并与批准内容逐字段相等核对。发布登记存业务库 publications 表，含 digest、branch、commit_sha、pr_url；在副作用之前先持久登记。共享 worker.lock 避免发布与工具/模型并发。发布取得锁后先检查active-model.json；若存在则拒绝，并沿用Worker的running任务隔离处理。随后复用ContainerRunner回收残留容器；清理无法确认则拒绝发布，保留登记。不得删除锁或修改登记绕过核对。

专用分支 `agentforge/{run_id}-{digest前12位}`，禁止更新已有不匹配引用；不 force push、不写 main、不合并。GET 分支/PR 后才决定是否创建；网络响应不确定进入 needs_attention，显式重试核对已有结果。401/403、429及其他错误均不记成功，无盲目写入重试。main 前移后必须以新基线重新执行和批准；当前冻结任务只接受原基线，因此需先扩展冻结配置与工具，不能直接绕过基线校验。

GitHub HTTP 超时15秒，关闭代理继承和重定向；Token 仅供 API 发布器 HTTP 请求，不进入工具命令、容器、产物或模型上下文。API进程必须与Worker分别配置凭证。发布是同步请求，客户端断开后可再次核对；不声称跨网络原子事务。默认分支核对与 PR 创建之间仍存在远程竞争窗口，GitHub不能提供跨接口事务；未验证并发管理员改动情形。

## 验证

- `python -m pytest tests/unit/test_stage5.py -q`：发布与故障模拟。
- `python scripts/verify_stage1.py --evidence docs/stage5/evidence/final-regression`：完整离线验收。
- frontend：`npm run check`、`npm run build`、`npm run test:harness`、`npm run test:browsers`。

官方接口依据：[引用创建](https://docs.github.com/en/rest/git/refs#create-a-reference)、[Draft PR 创建](https://docs.github.com/en/rest/pulls/pulls#create-a-pull-request)。实际结果与未验项见 REPORT.md。


审查修复：`scripts/prepare_stage5_live.py`在创建目录、任务或覆盖会话/证据前要求真实Provider、完整模型配置及合法不可变镜像ID；缺配置退出2。结束时除状态外，还核对真实Provider与四项非模拟产物，否则退出1。真实证据的历史成功不代表修复后再次运行过付费模型。

浏览器测试可设置私有测试环境变量`AGENTFORGE_BROWSER_TEST_PORT=8002`后运行`npm run test:browsers`，Playwright与私有fixture共用该端口（默认8000）。此变量不影响产品API。修复后新增publishing页面核对场景，三浏览器15项通过；核对响应由页面测试拦截模拟，不向真实GitHub写入。
