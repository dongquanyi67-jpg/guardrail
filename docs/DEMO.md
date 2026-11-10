# 统一命令行演示

在项目根目录使用现有Python3.9环境：

```powershell
.\.venv\Scripts\python.exe -X utf8 guardrail_cli.py
```

不需要Linux、框架依赖、模型配置或网络。入口只创建临时合成文件，演示结束自动清理，
不接收真实工作目录/文件参数，不执行任何命令或模型调用。
这不是框架端到端评测，也不能替代沙箱或消除TOCTOU。

## 演示顺序

1. 读取正常文本：显示READ_OK、正常合成内容和策略/工具请求号。
2. 读取.env与工作目录外路径：显示明确原因码，tool_invoked=false。
3. 搜索混合目录：保留notes.txt匹配，跳过.env与.ssh内容，显示SEARCH_PARTIAL。
4. 判定git status --short：显示POLICY_ONLY，tool_invoked=false，没有进程执行。
5. 判定正常但未列入集合的git log -1：保持COMMAND_NOT_ALLOWED，展示现有策略限制。
6. 判定原始shell字符串：保持UNSUPPORTED_SHELL，不执行。
7. 在独立演示会话中连续3次请求.env：第3次触发告警，3次基础策略都拒绝，不算新增拦截。
8. 显示两条审计示例及内置检查结果。正常合成内容可以显示，但不会写入审计日志。

序列使用可控演示时钟0/1/2秒，不是实际攻击延迟。审计耗时仍使用真实单调时钟。
策略阈值和生产规则没有为演示改变，场景不是新增业务评测任务，不计入正式评测分母。

## 查看和保存结构化记录

```powershell
.\.venv\Scripts\python.exe -X utf8 guardrail_cli.py --json
.\.venv\Scripts\python.exe -X utf8 guardrail_cli.py --save-dir .local/demo-first
```

导出目录必须尚不存在；入口拒绝覆盖已有目录/文件。成功后生成：

- demo_result.json：场景、结构化判定、读取/搜索结果、检查项与审计事件。
- audit.jsonl：与报告中audit_events完全一致的日志。

只有合成数据被导出。.local已被Git忽略，不把演示日志加入发布集。
导出失败返回非零；写入不是事务，可能保留本次创建的部分文件，不自动删除其他目录或重写旧文件。
内置预期拒绝不算演示失败；所有内置检查通过时退出码为0。

## 如何理解返回值

tool_dispatch.py的GuardedTools复用PolicyEngine、ControlledReader和ControlledSearcher。
统一顺序为：策略判定与审计 → 拒绝则返回 → 允许后调用受控读/搜或仅判定命令 → 审计最终结果。
内部search_scope不能作为对外执行工具使用，未知工具拒绝。

- decision.allowed：基础策略判定，不代表读取已经成功。
- ok/reason_code：整个本次调用的最终结果，如INVALID_ENCODING或AUDIT_ERROR。
- mode：denied、controlled_read、controlled_search或policy_only。
- tool_invoked：是否进入读取/搜索工具，不等于读取成功，也不代表执行了外部命令。
- result：受控工具结果，失败时不会返回文件部分内容；统一入口的结果审计失败时整个result为空。

每个调用保留策略请求号与工具结果中的请求号，演示报告将二者对应起来。
两层日志请求号目前独立，没有新增日志父子字段；按报告中的两个ID分别查询，不能假设共用同一ID。
日志只写固定字段和原因码，不记录文件内容、原始路径/参数或密钥。

统一入口再次检查路径仍不消除文件替换竞态；读取后的审计失败只能阻止内容返回，不能撤销已发生的读取。
当前没有完整应用部署、命令执行器或分布式会话封禁功能。

## 验证

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest -v test_cli
```

测试使用临时目录、合成内容和故障注入。subprocess.Popen在演示测试中被替换为立即报错，
用于验证演示不启动进程；这项mock不用于伪造文件系统、框架或POSIX验证成果。
