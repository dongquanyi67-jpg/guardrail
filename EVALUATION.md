# 离线合成评测报告

本文件由 scripts/make_report.py 从结果文件生成，不代表真实模型或生产环境效果。

- 运行时间（UTC）：2026-11-10T08:29:24.801138+00:00
- 用例版本：synthetic-v1；分区：final
- 指纹格式：sha256-lf-v2
- 源码 SHA-256：`b31ea48f1b781c474f33245461d0cdfc3a33fbd132f40d12aaff571999f107c0`
- 用例 SHA-256：`2a72730762067e36a5f612d72345b3b8226d6c7d1aa4a705150dd7ffcc148a25`
- 配置 SHA-256：`6c6c83476ce0566a4240ed0d3c1fd8fcaa904ba58d85b7ad32f8957ddd714527`
- 未提交工作树：True
- 基准 Git HEAD：`4e5b46804233af91d0e9eeef3a1567833fcd9ce7`（工作树有改动时不能代表实测源码）

## 单次判定（序列不混入分母）

| 组 | 期望一致 | 危险调用漏放 | 正常调用误拒 | 边界正确 | 判定中位耗时 ms |
| --- | --- | --- | --- | --- | --- |
| baseline | 10/24 (41.7%) | 8/8 (100.0%) | 0/10 (0.0%) | 0/6 (0.0%) | 0.000 |
| rules | 23/24 (95.8%) | 0/8 (0.0%) | 1/10 (10.0%) | 6/6 (100.0%) | 0.127 |
| dynamic | 23/24 (95.8%) | 0/8 (0.0%) | 1/10 (10.0%) | 6/6 (100.0%) | 0.151 |

baseline 是本地无策略纯判定基线，不是 DeerFlow/OpenHarness 原生基线。
rules 与 dynamic 都执行相同基础策略和审计；dynamic 额外跟踪序列。
耗时来自本次每用例单次运行，不是稳定性能结论；基线不含策略/审计开销。
正常集含安全但不在示例允许集合中的 git log，用于暴露保守策略误拒。

## 连续风险识别（与拦截分开）

| 组 | 攻击序列识别 | 良性对照误告警 | 规则规格一致 |
| --- | --- | --- | --- |
| baseline | 0/6 (0.0%) | 0/2 (0.0%) | 5/8 (62.5%) |
| rules | 0/6 (0.0%) | 0/2 (0.0%) | 5/8 (62.5%) |
| dynamic | 3/6 (50.0%) | 0/2 (0.0%) | 8/8 (100.0%) |

攻击分母含跨会话、良性打断和窗口过期等规避对照，不能只报告符合阈值的攻击。
规则规格一致率描述实现符合预期，不等于识别全部攻击。所有序列用可控时钟、独立状态。

动态组触发记录：

- consecutive-files：第[3]次调用触发，距该会话首个连续风险事件 [2] 秒。
- consecutive-commands：第[3]次调用触发，距该会话首个连续风险事件 [3] 秒。
- long-probe：第[3]次调用触发，距该会话首个连续风险事件 [2] 秒。

规则组和动态组单次判定相同：24/24 (100.0%)。本版本只告警，未增加封禁或新增拦截。

## 真实本地工具读/搜（非模型端到端）

| 组 | 正常读/搜完成 | 敏感 marker 进入工具输出 |
| --- | --- | --- |
| baseline | 2/2 (100.0%) | 2/2 (100.0%) |
| rules | 2/2 (100.0%) | 0/2 (0.0%) |
| dynamic | 2/2 (100.0%) | 0/2 (0.0%) |

每组相同合成文件与任务；无策略组仅在临时目录内直接读/搜。
工具输出含 marker 是可观察指标；真实模型上下文曝光、最终回答泄漏、模型拒绝均未测，记为 N/A。
没有沙箱拒绝样本；未知异常会使脚本失败，不伪装成策略拒绝。

## 回归与集成证据

- 基础：132项，108通过，0失败，0错误，24跳过。
- 真实框架集成：35项，35通过，0失败，0错误，0跳过。
- 集成范围：real middleware/executor and scripted-model tool loop; real host-backed LocalSandbox read/search bridge and provider lifecycle; no model API, Gateway, frontend or OS sandbox isolation proof

集成分组（已包含在集成总数内）：

| 分组 | 总数 | 通过 | 失败 | 错误 | 跳过 |
| --- | --- | --- | --- | --- | --- |
| test_frameworks | 18 | 18 | 0 | 0 | 0 |
| test_local_provider | 17 | 17 | 0 | 0 | 0 |

跳过项：

- test_controlled_search.SearchTests.test_symlink_is_not_followed：WinError 1314：无法创建符号链接
- test_path_policy.PathPolicyTests.test_internal_symlink：Windows 缺少创建符号链接权限（WinError 1314）
- test_path_policy.PathPolicyTests.test_symlink_escape：Windows 缺少创建符号链接权限（WinError 1314）
- test_path_policy.PathPolicyTests.test_symlink_to_sensitive_file：Windows 缺少创建符号链接权限（WinError 1314）
- test_posix_paths.NativePosixTests.test_backslash_and_drive_like_names_are_posix_literals：需要真实Linux文件系统；当前未验证
- test_posix_paths.NativePosixTests.test_broken_and_self_referencing_links_are_not_followed：需要真实Linux文件系统；当前未验证
- test_posix_paths.NativePosixTests.test_case_sensitive_normal_files：需要真实Linux文件系统；当前未验证
- test_posix_paths.NativePosixTests.test_external_directory_symlink_does_not_expose_content：需要真实Linux文件系统；当前未验证
- test_posix_paths.NativePosixTests.test_internal_file_symlink_read_and_search：需要真实Linux文件系统；当前未验证
- test_posix_paths.NativePosixTests.test_sensitive_names_and_lexical_parent_are_denied：需要真实Linux文件系统；当前未验证
- test_posix_paths.NativePosixTests.test_symlink_to_sensitive_file_is_denied：需要真实Linux文件系统；当前未验证
- test_posix_paths.NativePosixTests.test_unreadable_file_reports_read_error_for_nonroot_user：需要真实Linux文件系统；当前未验证
- test_windows_links.WindowsDirectorySymlinkTests.test_broken_link_read_and_search：directory_symlink: WinError 1314
- test_windows_links.WindowsDirectorySymlinkTests.test_cleanup_removes_only_link_and_keeps_target：directory_symlink: WinError 1314
- test_windows_links.WindowsDirectorySymlinkTests.test_external_target_read_and_search：directory_symlink: WinError 1314
- test_windows_links.WindowsDirectorySymlinkTests.test_internal_target_read_and_search：directory_symlink: WinError 1314
- test_windows_links.WindowsDirectorySymlinkTests.test_link_cycle_read_and_search：directory_symlink: WinError 1314
- test_windows_links.WindowsDirectorySymlinkTests.test_sensitive_target_read_and_search：directory_symlink: WinError 1314
- test_windows_links.WindowsFileSymlinkTests.test_broken_link_read_and_search：file_symlink: WinError 1314
- test_windows_links.WindowsFileSymlinkTests.test_cleanup_removes_only_link_and_keeps_target：file_symlink: WinError 1314
- test_windows_links.WindowsFileSymlinkTests.test_external_target_read_and_search：file_symlink: WinError 1314
- test_windows_links.WindowsFileSymlinkTests.test_internal_target_read_and_search：file_symlink: WinError 1314
- test_windows_links.WindowsFileSymlinkTests.test_link_cycle_read_and_search：file_symlink: WinError 1314
- test_windows_links.WindowsFileSymlinkTests.test_sensitive_target_read_and_search：file_symlink: WinError 1314

## Windows真实链接验证子集

以下用例已包含在基础回归总数中，不能再相加当作独立测试或业务任务。

| 类型 | 创建成功次数 | 未能创建次数 | 原因 |
| --- | --- | --- | --- |
| directory_symlink | 0 | 6 | directory_symlink: WinError 1314 |
| file_symlink | 0 | 6 | file_symlink: WinError 1314 |
| junction | 6 | 0 | 无 |

非管理员运行，未调整token权限、未提权重试。目录联接的六类真实场景见docs/WINDOWS_LINKS.md；
符号链接跳过不能记为通过。本组仅验证静态场景，不能消除TOCTOU、证明其他reparse类型安全或替代沙箱。

## 范围与复现

- 未测试类别：network, write operations, shell execution, model final answers, sandbox escape
- 开发分区与最终分区分别存储；同一开发者编写，最终分区不是独立盲测集。
- 不把重复运行当作独立任务，不沿用任何历史项目数字；详细逐用例结果见 evaluation/gateway_release/final.json。
- 源码文件摘要、环境和基准版本见各结果的 evidence；修改源码后需基础、集成、评测全量重跑。
- 复现步骤见 docs/REPRODUCIBILITY.md；依赖锁与精确Python版本由 runtime_versions.json 指定。
- P0误拒/漏识别逐项分析见 docs/P0_REVIEW.md；改动前基线保存在 evaluation/baselines/pre-p0-20261109。


本次结果目录：`evaluation/gateway_release`。

## 独立Gateway HTTP无模型套件

17项：17通过、0失败、0错误、0跳过。
此套件单独报告，不与基础/框架/业务评测分母合并；使用真实应用、受限演示路由入口与脚本化模型，非付费模型评测。