# 资源与故障处理验收矩阵

核验日期：2026-11-09。以下为当前 Windows 源码与测试证据，不代表生产覆盖率。
最近一次完整运行：基础132项（108通过、0失败、24跳过）；集成35项全部通过，其中框架18项、本地provider17项。
2026-11-10新增独立Gateway HTTP套件17项全部通过，0失败/错误/跳过，不与上述套件合并计算覆盖率。
当前结果位于evaluation/gateway_release；旧evaluation/results为4e5b468检查点证据，不与新源码混用。
已补齐输出字节与多字节查询边界并完整回归；逐项以 [unit_tests.json](../evaluation/results/unit_tests.json)
和 [integration.json](../evaluation/results/integration.json) 为准。子集不可再累加到总数。

## 读取与搜索

| 能力或边界 | 当前行为 | 测试证据 | 验证范围与缺口 |
| --- | --- | --- | --- |
| 单文件字节数 | 默认65536；最多请求读取上限+1字节，超限不返回前缀 | `test_controlled_read.ControlledReaderTests.test_byte_limit_exact_and_over` | 真实UTF-8文件的等于/超过边界；不是流式超时控制 |
| 有界宿主执行器 | 配置来自可信代码；只接受host，传入绝对路径和max_bytes+1预算 | `test_read_executor.ReadExecutorTests.test_injection_receives_fixed_workspace_path_and_byte_budget`、`test_local_executor_reads_only_requested_prefix_and_closes` | 本地接口，非远程沙箱验证；详见 [READ_EXECUTOR.md](READ_EXECUTOR.md) |
| 编码与文件内容 | 严格UTF-8；空字节和解码失败不返回内容，空文件允许 | 同类 `test_content_and_encoding_rejected_without_partial_output`、`test_empty_file` | 不扫描普通文件中出现的密钥，也不支持编码自动识别 |
| 拒绝前置 | 敏感、越界、非法路径不调用目标读取 | 同类 `test_denied_requests_never_open_file` | 路径判定不消除随后替换竞态 |
| 目录深度 | 默认3；0只读根目录文件，1包含一层子目录文件 | `test_controlled_search.SearchTests.test_depth_limit`、`test_depth_boundary_includes_files_at_configured_level` | 非任意深度保证 |
| 枚举句柄与栈 | 迭代处理，每次一个目录句柄；待处理目录数受条目预算约束 | 同类 `test_deep_tree_uses_only_one_directory_handle` | 真实40层目录，配置10000；未实际创建10000层 |
| 全局条目预算 | 默认500；预算耗尽不继续进入排队目录 | 同类 `test_file_and_entry_limits`、`test_entry_budget_prevents_opening_queued_directories` | 文件系统迭代器可能为判断结束取出一个额外条目，不继续检查/读取该目标 |
| 文件预算 | 默认100；文件候选计数包括随后被原生权限或读取策略拒绝的文件 | 同类 `test_file_and_entry_limits` | 不是100次成功读取；审计条数也不是文件数 |
| 匹配数 | 默认100；检测到更多匹配时截断 | 同类 `test_match_and_output_limits` | 当前证据是小上限截断，不是每种默认值的穷举 |
| 输出字节 | 默认16384；计算每条匹配记录JSON的UTF-8字节和 | 同类 `test_output_byte_boundary_counts_utf8_and_json_escaping`、`test_output_budget_is_shared_across_matches` | 已测等于、相差1字节、多记录累计及中文/转义；不含外层响应、分隔逗号、框架包装 |
| 查询 | 非空字面子串，最多1024 UTF-8字节；非法输入不遍历 | 同类 `test_invalid_query_does_not_traverse`、`test_query_limit_uses_bytes_with_multibyte_text` | 已测中文混合查询1023/1024/1025字节；不支持正则，非Unicode组合的穷举 |
| 混合目录 | 保留正常结果，敏感文件不读取 | 同类 `test_mixed_directory_keeps_normal_results_without_sensitive_content` | 合成marker验证工具输出，不是模型回答泄漏实验 |

## 失败处理与原生权限

| 故障 | 行为 | 测试证据 | 限制 |
| --- | --- | --- | --- |
| 读取前审计失败 | AUDIT_ERROR，不读取目标 | `test_audit.AuditTests.test_unavailable_log_prevents_opening_target` | 真正缺失日志父目录；不是所有磁盘故障的实测 |
| 读取后审计失败 | AUDIT_ERROR，已读内容不返回 | 同类 `test_result_log_failure_withholds_content` | 合成I/O故障；读取本身已经发生 |
| flush失败 | 明确失败，不静默吞掉 | 同类 `test_flush_failure_is_not_silently_ignored` | 无fsync、日志事务、跨进程锁或防篡改保证 |
| 搜索中途审计失败 | AUDIT_ERROR，清空先前匹配 | `test_controlled_search.SearchTests.test_late_file_audit_failure_discards_previous_matches` | 合成第二文件故障；最终事件也可能因日志不可用而无法写入 |
| 搜索中途遍历失败 | SEARCH_ERROR，清空先前匹配 | 同类 `test_late_traversal_failure_discards_previous_matches` | 合成元数据访问故障 |
| 执行器契约违规 | EXECUTOR_ERROR，不返回内容；搜索停止并清空匹配 | `test_read_executor.ReadExecutorTests.test_bad_executor_outputs_are_rejected_and_audited`、`test_search_contract_failure_discards_collected_matches` | 返回类型/长度故障注入；不能约束恶意执行器本身 |
| 单文件无法读取/解码/超限 | 跳过该文件，搜索可以返回SEARCH_PARTIAL | `test_bad_encoding_is_skipped_and_no_match_is_success`及读取专项 | 不是搜索整体拒绝；所有目标跳过时也可能ok=true，须结合skipped |
| 搜索最终审计失败 | AUDIT_ERROR，不返回匹配 | 同类 `test_audit_failure_discards_search_output` | 不提供失败日志一定可写的保证 |
| 调度后审计失败 | 不返回嵌套工具结果 | `test_cli.UnifiedDemoTests.test_dispatch_audit_failure_withholds_already_read_content` | tool_invoked仍为true，不能谎称未执行读取 |
| 原生读取拒绝/确认 | 搜索不得绕过逐文件原生权限 | `integration/test_frameworks.py` 的 `test_openharness_search_does_not_bypass_read_tool_deny`、`test_deerflow_search_respects_real_builtin_read_tool_denial`、`test_openharness_search_skips_file_requiring_confirmation` | 测试来自固定版本真实接口，不等于Gateway完整装配 |

## 必须保留的验证缺口

虚拟POSIX词法判定的7项专项测试通过，见 [VIRTUAL_PATH_POLICY.md](VIRTUAL_PATH_POLICY.md)。
该词法模块现由本地桥和Gateway演示复用，但纯词法测试不作为真实Linux或OS沙箱验证，也不扩大业务评测分母。
上下文与挂载版本声明绑定另有8项合成契约测试通过，见 [SANDBOX_BINDING.md](SANDBOX_BINDING.md)；
不等于已验证真实跨用户隔离、认证或挂载版本同步。
上述契约现已被 [真实LocalSandbox读搜桥](LOCAL_PROVIDER.md)复用；其17项集成验证包括真实host挂载、有界下载和缓存生命周期。
原生权限回调用合成输入控制，不等于完整Gateway授权链验证；未测试远程provider或OS沙箱隔离。

- Windows目录联接六类静态场景通过；文件/目录符号链接因WinError1314跳过。
- 基础总跳过24项：16项符号链接权限缺口，8项真实Linux环境要求。详见 [WINDOWS_LINKS.md](WINDOWS_LINKS.md)、[POSIX_VALIDATION.md](POSIX_VALIDATION.md)。
- 没有可中断超时、总进程内存限制、审计日志轮转/容量预算、硬链接隔离或TOCTOU防护。
- `max_files * (max_bytes + 1)`只是单次搜索请求读取字节数的保守量级上界，不是内存上界，也不限制阻塞时间。
- 正常误拒1/10与序列漏识别3/6仍保留，参见 [P0_REVIEW.md](P0_REVIEW.md)。告警不算新增拦截。
- 限定Windows本地Gateway装配已验证，见 [GATEWAY_NO_MODEL.md](GATEWAY_NO_MODEL.md)；远程沙箱、容器、默认全部API与生产环境仍未验收。

## 运行与下一步

基础命令：`.\.venv\Scripts\python.exe -X utf8 scripts/run_tests.py`。
框架环境与完整评测命令见 [REPRODUCIBILITY.md](REPRODUCIBILITY.md)。
精确JSON输出字节、多字节查询、host有界执行接口及真实LocalSandbox读搜桥已验证；后续仍需Gateway真实路由/授权及远程provider验收。不增加等价测试凑数量。
