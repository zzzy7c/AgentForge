# 阶段3验收报告

日期：2026-11-29。状态：**已完成（补齐实现及逐项验收）**。最终完整检查 evidence/regression/summary.json 全部退出0。

前置：阶段2 REPORT.md 与实际容器/符号链接/离线检查证据已验收完成，无阻塞项；当前固定 bundle、任务清单及独立断言哈希可读取，本地不可变阶段2镜像可运行。本阶段沿用 requirements-stage1.lock，不新增依赖。

| 阶段3标准 | 结果 | 实际证据与范围 |
| --- | --- | --- |
| 至少一个真实冻结任务完成计划、补丁、测试和审查并停审批前 | 通过 | evidence/live.json：gpt-6.1-sol、greet、固定base SHA，7次调用，初次及第一次修复Lint失败，第二次修复回归/Lint/独立断言全退出0且Reviewer批准，最终awaiting_approval，工作区清理；记录配置及逐次usage，不发布 |
| 首次失败后再次验证；连续失败最多两轮，保留尝试 | 通过 | test_stage3.py 的FakeModel/FakeRunner验证2次成功及3次耗尽，所有agent_attempt保留；真实流程也实际经历3次Docker验证，前两次未误报通过 |
| Tester与Reviewer双门禁 | 通过 | 离线分别覆盖验证失败但审查通过、验证通过但审查拒绝，两者均不生成成功四节点产物；真实最终两者均通过才进入审批 |
| 无效JSON、503、超时、上下文、越权与预算确定失败且有界 | 通过 | spawn故障测试；test_stage3_faults.py 实际loopback HTTP返回401/403/400/429/503，验证分类、1次认证失败/最多3次瞬时错误及不保存原始敏感响应；另验证预算0、超大上下文、挂起总时限及退避取消。400统一保守归model_context，不据此声称供应商具体错误原因 |
| 禁止删/跳测试、改验证配置、超文件/行数范围；独立测试不可写 | 通过（固定三任务范围） | 写入前正向AST规则；测试拒绝pytest.skip、sys.exit、模块修改测试框架、反射/动态导入、文件写入、exec、超300累计变更行，以及函数内部反射调用；三份参考修复可通过。Workspace仅app.py可写、命令固定；独立断言SHA核对，平台持有，只读容器中执行。不是任意Python恶意代码的完备沙箱 |
| 取消/总截止10秒内停止本地请求及重试、不写迟到结果、下一任务安全执行、无法确认停止则阻止领取 | 通过（本机与故障注入范围） | tests/unit/test_stage1_process.py 新增独立API+Worker+HTTP延迟服务联调，实际取消和缩短业务deadline，确认首任务受控终止、零产物、迟到回复不能写入，第二项awaiting_approval；记录stage3-cancel.json/stage3-deadline.json。独立spawn挂起测试确认无active_children及租约丢失；退避取消不发第二请求。OS终止异常及terminate/kill后仍存活使用故障注入，验证登记保留，重建Worker仍拒绝领取；未伪称实际冻结操作系统 |

## 修复与失败记录

补齐持久active-model.json门禁，避免无法确认请求进程停止时重启Worker继续领取。登记先于spawn，正常退出确认才删除，所有模式领取前检查。清理异常只能人工核对，不能靠移除配置绕过。取消后的模型用量证据在租约有效时保存，未知用量为null；只记录供应商token计数，不保存隐藏推理或原始HTTP错误。返回结果也检查总时限，防止临界点迟到结果落库。

补丁防护由少量危险导入黑名单改为冻结任务正向语法限制。第一次强化真实复测被model_patch_denied拒绝（evidence/live-policy-rejection.json），因为规则尚未允许纯局部参数赋值；补齐规则和参考测试后真实复测成功。保留最早结构无效失败live-first-failure.json及强化前成功live-before-hardening.json，不将它们算作最终成功。

补充联调最初因私有模拟Runner缺少journal属性而失败，已补齐测试驱动。完整离线首轮出现1失败/73通过：deadline测试启动预算过短，可能在HTTP请求发出前就终止了首任务，未覆盖目标场景；改为确认首请求到达后缩短业务deadline，再完整复验。该次失败不记通过。

## 支持边界

仅Windows宿主/Python3.12及本机Docker Linux执行，不声明Linux宿主支持。HTTP故障与队列用例的Tester是模拟，真实Docker回归/Lint/断言由live.json独立证明。未触发远程CI；未重跑阶段2专用120秒工具演练，沿用阶段2已完成证据；未做OS冻结/真实终止权限故障，使用确定性故障注入覆盖拒绝清理分支。不能撤销供应商已受理的计算与费用。

读取冻结Issue快照，不在线刷新；真实中断后保守拒绝自动重放（model_interrupted），不声称细粒度补丁恢复。没有前端、发布及PR，阶段4尚未开始。上述边界不记为额外能力通过。

## 最终完整复验

本轮最终使用 `.\.venv\Scripts\python scripts/verify_stage1.py --evidence docs/stage3/evidence/regression`：74项测试通过；Ruff check/format、mypy（33源文件）、pip check、compileall、Python外网阻断检查全部通过。来源SHA256及实际命令在summary.json。实际独立HTTP取消至结束约0.109秒；deadline用例从设定截止前0.3秒开始计至结束约0.438秒，两者下一项任务均到awaiting_approval且迟到结果未落库。

`git diff --check`通过，docker ps过滤agentforge无运行容器。本轮未触发托管CI，未把故障注入写为真实系统故障。阶段3六项原定标准在上述冻结范围内验收完成；阶段4未开始。
