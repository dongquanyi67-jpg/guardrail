# 项目进度

更新日期：2026-11-10（Asia/Shanghai）。本文件只记录当前仓库的可核验事实。
总体安排与约束见 [PROJECT_PLAN.md](PROJECT_PLAN.md)。历史文档数字不作为当前成果。

## 当前状态

限定Windows演示配置下的真实Gateway HTTP装配已验证；使用原生应用/认证/RBAC/HITL/运行管理和真实LocalSandbox，脚本化模型不调用API。

最新回归：132项，108通过、0失败、0错误、24跳过；集成35项全部通过（框架18、本地provider17）。详见文末真实LocalSandbox记录。
新增独立Gateway HTTP套件17通过、0失败、0错误、0跳过，生命周期检查无错误；新结果位于evaluation/gateway_release，旧evaluation/results保留。

阶段1至阶段4在已声明范围内完成；阶段5完成受控读取与搜索的无模型集成，阶段6完成离线合成评测。
真实模型端到端按用户决定保留待办；当前Gateway验收只覆盖受限本地演示，不代表默认全部API、Web前端或生产部署。
独立离线CLI演示已完成；它不等于框架Gateway/CLI完整部署。
当前支持路径、读取、搜索、审计、命令纯判定、会话风险及两框架有限适配；没有命令执行器。
可信host执行器、虚拟词法及声明绑定已接入可选真实LocalSandbox读搜桥，Windows临时host映射与生命周期已验证。
本地桥已通过演示配置注册到真实Gateway，原生认证、RBAC、确认、用户/会话隔离和重启均已测试；远程provider、容器、企业授权及OS沙箱隔离仍未验收。
P1A已有普通权限真实目录联接六类场景通过；文件/目录符号链接仍因WinError1314未验证。
P1B已准备Linux测试和运行说明；本机无可用Linux环境，用户选择真实执行保留待办，尚无POSIX验证结果。

## 最新收尾：统一离线演示（2026-11-09）

- 新增 `tool_dispatch.py`、`guardrail_cli.py`、`test_cli.py` 和 `docs/DEMO.md`，更新 README、架构及计划。
- 统一入口先做策略判定；拒绝时不调用读取或搜索。读取、搜索继续使用既有受控实现，命令仅判定、不执行。
- 临时合成文件展示正常读取、敏感与越界拒绝、混合目录搜索、命令允许集合及三次连续探测告警。告警不是新增拦截。
- 审计失败明确返回失败；执行后审计失败不返回已读内容。策略判定与实际工具结果分别保留，请求标识在演示结构中关联。
- 运行：`.\.venv\Scripts\python.exe -X utf8 guardrail_cli.py`；`--json` 查看结构化输出，`--save-dir .local/demo-first` 导出到新的目录，已有目录不覆盖。
- 针对性测试：8通过、0失败、0跳过。完整基础回归100项：**76通过、0失败、0错误、24跳过**。
- 24项跳过包括16项符号链接权限缺口和8项原生Linux场景；均未算作验证成功。
- 真实框架离线集成：**18通过、0失败、0错误、0跳过**。链接子集6通过、12跳过，已包含在基础回归中。
- 正式及开发离线评测已重跑，报告自动生成；业务指标保持危险漏放0/8、正常误拒1/10、攻击序列识别3/6、动态新增拒绝0。演示步骤不增加正式评测分母。
- 基础、链接、集成、评测及环境探测源码摘要一致：`0211eecdece5157dbcf6aa179ef3462026e5da2b6b8a3deca3bf59e6156f9ea5`。P0基线校验通过，标签未调整。
- 演示使用合成时钟，不是延迟实验；审计导出不是事务写入，部分导出失败可能留下不完整的新目录。路径检查仍非沙箱，TOCTOU未解决。
- 下一步先在Windows补充读取/搜索资源限制和失败处理的实际缺口；Linux原生验证及DeerFlow Gateway部署/沙箱路径映射继续待办。
- 本轮无模型调用、命令执行、系统配置更改或Git提交/推送；既有P0检查点保留。

## 本轮核验与改动

以下为阶段1记录；后续新增进展按日期追加在文末。

- 先检查 Git 状态并阅读实际源码、测试和 README。起始状态为 README.md 已修改，
  check_env.py、path_policy.py、test_path_policy.py 未跟踪；未覆盖或删除既有工作。
- 原有测试重跑：8 项，5 通过、0 失败、3 跳过（WinError 1314）。
- 保留 PathDecision 的 allowed、reason_code、reason；保留按组件判断目录边界与真实路径检查。
- 新增解析前输入校验，拒绝空字符串、空字节和非法类型，不修复或解码输入。
- Windows 限定普通相对路径和本地盘符绝对路径，拒绝 UNC、设备路径、盘符相对路径、
  根相对路径、备用数据流、保留名称、非法字符、尾随点/空格等模糊组件。
- `.env.example` 明确与其他 `.env.*` 一样拒绝，不提供示例文件豁免。
  仅敏感名称匹配忽略大小写，不将完整路径转为小写。
- 补充非法输入、词法敏感组件、无 URL 解码、Windows 特殊形式的行为测试。
- 收紧链接测试跳过条件：WinError 1314 或 API 未实现可跳过，其他 OSError 应暴露。
- 新增测试曾发现中间组件 CON 未被 is_reserved() 识别；改为逐组件检查后完整重跑。
- 新建 PROJECT_PLAN.md、本文件，并更新 README 的实际能力与支持范围。
- 未读取或导入上级历史材料，未修改系统设置，未提升权限，未提交或推送。

## 实际验证

运行目录：`F:\agent\guardrail`；解释器：项目 `.venv`，Python 3.9.13。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -v
.\.venv\Scripts\python.exe -X utf8 check_env.py
& D:\Git\cmd\git.exe diff --check
```

完整测试：**12 项，9 通过、0 失败、3 跳过**。
数字按 unittest 测试方法统计，子测试不另当独立测试项。
通过覆盖普通相对/绝对路径、敏感文件、父目录越界、不存在的越界目标、
同名前缀兄弟目录、目录/不存在目标、非法输入、词法敏感路径和 Windows 特殊形式等。
check_env.py 检查通过；diff --check 无错误（该命令不覆盖未跟踪文件）。

跳过项为：内部文件符号链接、指向目录外文件的符号链接、指向敏感文件的符号链接。
原因均为 Windows 创建链接权限不足 WinError 1314；**跳过不代表已验证**。

运行基于未提交工作树；基准 HEAD 为 `c529f8958eafd104913ca8cac9dc093c36f807f0`，
该提交不代表本轮实现版本。当前结果为本地开发测试记录，尚非冻结的可复现实验报告。
正式评测前应固定提交和用例/配置版本，并保存机器可读结果。

## 待验证与限制

- 文件与目录符号链接未实际验证；Windows目录联接已有六类静态读/搜/清理验证，不据此声称全面防护。
- POSIX 主机行为尚未验证；使用本机 pathlib 语义，不模拟另一操作系统。
- 工作目录应为可信本地目录；不支持网络共享/设备路径作为访问接口。
- 名称策略不识别内容秘密或硬链接别名，也不识别所有 Windows 文件别名。
- 路径检查不是沙箱，不隔离其他入口；两次解析也不能消除检查到读取的 TOCTOU 竞态。
- 路径模块只判定；读取/搜索已使用固定工作目录与本机 Path，但仍非原子校验/执行。

## 待开发

1. 用户已选择真实模型端到端保留待办：之后确认模型、预算与本地配置，另做新实验。
2. 阶段5完整应用部署、DeerFlow沙箱虚拟路径映射、更多工具适配未验证；目前限受控读取与搜索集成。
3. 文件/目录符号链接、其他reparse类型、复杂混合链、POSIX环境验证缺口保留，不为测试擅自提升权限。
4. 后续可研究原子句柄读取、超时、日志持久化、多进程风险状态；均不计作当前保证。
5. 本轮按用户授权建立本地P0检查点，不推送；后续发布仍需单独审查，不能把上游、环境或历史资料加入仓库。

当前可独立完成的无模型费用功能、有限框架集成和离线报告已完成；以下保留各阶段历史记录。

## 历史资料初步审阅（2026-11-09）

在用户授权后，列出 F:\agent 顶层 Markdown，并查看十份项目相关文档的开头、
设计摘要和部分关键内容；未处理其他个人文档，未逐段验证全部内容。
上文“未读取上级历史材料”描述的是阶段1收尾当时的操作，不代表此次审阅。

参考映射已补充到 PROJECT_PLAN.md。优先利用独立策略/薄适配器的职责划分、
工具能力分类、搜索父目录泄漏的合成测试思路、评测分层归因与版本留痕方法。
不沿用熔断全部放行，不把告警升级计作新增拦截，不整体复制旧搜索拒绝策略。
旧文档的框架接口、数字与完成状态均未认证，不能算本仓库成果。

旧脱敏材料自身仍含内部标识，未将其原文、配置、日志或文档复制进仓库。
本次只更新计划和进度文档，未修改代码、未重跑测试、未提交或推送。
最近一次代码验证仍为 12 项：9 通过、0 失败、3 跳过；阶段2尚未开始。

## 阶段2 A：最小受控读取（2026-11-09）

新增 controlled_read.py、test_controlled_read.py、demo_read.py，更新 README。
未更改路径策略；拒绝时直接返回，不进入打开文件逻辑。
允许后使用相同的工作目录和本机 Path 语义，二进制读取至多 max_bytes + 1 字节。
默认上限 64 KiB；超限整体失败，严格 UTF-8 解码，拒绝空字节，保留换行，允许空文件。
ReadResult 的 ok 表示读取成功；路径允许但读取失败单独返回 READ_ERROR。
失败时 content 为 None，不泄漏底层异常细节。

本次先核验源码与 Git 状态，再实施；完整测试命令：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -v
.\.venv\Scripts\python.exe -X utf8 demo_read.py
```

实际完整测试 **19 项：16 通过、0 失败、3 跳过**；新增读取测试7项全部通过。
测试包含中文相对/绝对路径、拒绝请求不打开文件、字节上限边界、空文件、格式错误、
打开失败及非法大小配置。原有3个链接测试仍因 WinError 1314 跳过。
演示只使用临时合成文件，验证正常读取及敏感/越界拒绝，运行后自动清理。

限制：尚无 JSONL 审计；阶段2未整体验收。文本格式约束不是完整文件类型识别或秘密检测。
没有读取超时或原子检查/打开机制；仍存在 TOCTOU，字节上限不能保证耗时上限。
本次没有改系统权限、提交或推送；仍基于未提交工作树，不是冻结评测版本。
下一小步：设计并实现审计字段和日志写入失败语义，然后完成阶段2回归。

## 阶段2 B/C：审计与完整回归（2026-11-09）

阶段2在当前限定范围内完成。新增 audit.py、test_audit.py，修改 controlled_read.py、
test_controlled_read.py、demo_read.py，更新 README、PROJECT_PLAN 和本进度文件。

- 读取入口强制要求 JsonlAudit，日志放在可读取工作目录外，父目录由可信部署者准备。
- 每次请求生成 request_id；读取前写 decision，允许后再写 result，区分路径判定与读取结果。
- 记录 UTC 时间、工具名、判定、原因码、策略语义版本和累计耗时等固定字段，
  不记录文件内容、路径、原始参数、密钥或底层异常文本。
- 审计 OSError 明确返回 AUDIT_ERROR：前置失败不打开目标，结果日志失败不返回内容。
  未知编程异常继续传播，不静默吞掉所有异常。
- 演示升级为3个请求与4条审计事件，均为临时合成数据，自动清理。

运行命令仍为：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -v
.\.venv\Scripts\python.exe -X utf8 demo_read.py
```

本次完整回归 **26 项：23 通过、0 失败、3 跳过**。
新增7项审计测试全部通过，包含成功/拒绝关联、日志字段与内容排除、真实缺失日志目录失败、
结果日志失败不返回内容、允许后的读取失败归因、flush 失败、日志位置限制和异常传播。
原有路径与读取测试全部重跑；3个链接测试仍因 WinError 1314 跳过，未将其视为验证成功。
演示实际正常返回文本，敏感和越界请求拒绝，JSONL 可解析并按 request_id 关联。

验收对应：正常读取成功；敏感/越界失败且不打开目标；大小、编码、文件内容约束有测试；
成功与失败日志可追溯；审计不可用时明确失败而非放行。

限制：日志不可写时无法保证记录故障本身；只有前置事件的请求不能推断读取成功。
读取后的审计失败只能阻止内容返回，不能撤销已经发生的读取。
耗时不含当前事件写入，不是超时机制。日志使用 flush，不保证断电持久化、事务、
多实例/多进程安全、防篡改、轮转或崩溃恢复；失败可能留下不完整行。
路径竞态、硬链接、符号链接验证缺口、POSIX 未验证等限制继续有效。
本轮未提交或推送，仍是开发工作树结果，尚非冻结评测报告。

下一阶段：受控目录搜索，逐文件检查并验证正常结果保留、敏感 marker 不进入工具输出。

## 阶段3：最小有界目录搜索（2026-11-09）

新增 controlled_search.py、test_controlled_search.py、demo_search.py。
path_policy.py 复用统一检查逻辑新增 check_directory；audit.py 支持搜索工具名，
语义版本更新为 path-read-search-v2；同步 README 与计划。

实现：仅搜索固定工作目录，字面子串匹配，不执行 shell/正则。
目录进入前检查策略，普通文件逐个经过 ControlledReader；敏感目录不进入、敏感文件不读取。
通过 lstat 跳过符号链接和 Windows reparse point；不跟随链接。
限制深度、文件数、条目数、匹配条数和匹配记录 JSON 字节和，单文件继承读取大小限制。
返回相对路径/行号/匹配行与计数，超限标记 truncated，跳过或受限标记 SEARCH_PARTIAL。
遍历或逐文件审计故障使搜索失败并清空匹配；总览审计失败不返回匹配。

验证命令：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -v
.\.venv\Scripts\python.exe -X utf8 demo_search.py
```

完整回归 **38 项：34 通过、0 失败、4 跳过**。
新增搜索12项中11通过、1项真实目录符号链接测试因 WinError 1314 跳过；
原有3项文件链接测试仍跳过。没有将跳过视为已验证。
覆盖混合敏感/普通目录不泄漏 marker、敏感目标不进入读取、深度/文件数/条目数/
匹配数/输出预算、非法查询、编码跳过、遍历故障和前置/逐文件/结果审计失败。
演示实际保留 notes.txt 的正常 marker，直接读取 .env 拒绝，目录搜索不返回敏感 marker。

限制：输出预算是匹配记录 JSON 字节和，不含外层封装；顺序依赖流式目录枚举。
静态链接跳过是实现策略，真实符号链接和目录联接尚未验证。
不检测正常文件中的秘密或硬链接；不消除 TOCTOU，不保证 I/O 耗时上限。
搜索总览与逐文件日志有独立请求号，尚无父子关联；目录/链接跳过没有逐项审计。
本轮未提交或推送；结果仍来自未提交开发工作树，非冻结正式评测。
下一小阶段：先明确命令工具接口和支持范围，再实现字符串纯判定，不执行危险命令。

## 阶段4：命令纯判定、会话风险与统一引擎（2026-11-09）

新增 command_policy.py、session_risk.py、policy_engine.py、test_engine.py、demo_policy.py。

- CommandPolicy 仅支持3个明确的结构化参数组合，其他组合拒绝；所有原始 shell 字符串拒绝。
  这是纯判定，没有命令执行器，不以正则结果声称命令真实可执行。
- ToolRequest/ToolDecision 不依赖框架，要求可信会话标识；未知工具及多余参数拒绝，判定写审计。
- SessionRisk 默认阈值3、固定窗口60秒、最多1000个活跃会话，同实例锁保护并发更新。
  良性调用打断、过期惰性清理、可控时钟、显式容量/时钟异常；状态仅单进程。
- 连续探测只增加告警，保留基础拒绝码；没有封禁/冷却，不计作新增拦截。
  风险状态不可用不会放宽硬规则；risk_status 显示是否观测成功。
- 测试包括阈值与延迟、会话隔离、窗口边界、清理、容量、80次并发更新、良性打断、
  非法输入和异常拒绝。命令危险样例均只作字符串/列表数据，未在宿主执行。

## 阶段5：固定版本的无模型集成（2026-11-09）

新增 framework_adapters.py、framework_versions.json、integration/test_frameworks.py、
scripts/run_integration.py、scripts/setup_integration.ps1、requirements-integration.lock.txt、docs/INTEGRATION.md。
更新 .gitignore，忽略 .upstream、.integration-venv、.local 与真实环境配置变体。

已联网核实并下载官方源代码（保持TLS验证，不使用旧框架文件或内部配置）：

| 框架 | 官方仓库 | 固定提交 | Python要求 | 许可证 |
| --- | --- | --- | --- | --- |
| DeerFlow | bytedance/deer-flow | 7bb92cea10bb45c63b97a2cb7ae9457a576dc75b | >=3.12 | MIT |
| OpenHarness | HKUDS/OpenHarness | 9b2efd795c6aa09f88b0c257d269a9e518da6ae7 | >=3.10 | MIT |

使用现有 E:\Anaconda\python.exe 创建独立3.12.4环境，原基础3.9.13环境未更改。
初次受限Git的Schannel凭据错误通过显式获准的单次OpenSSL后端下载解决，没有关闭TLS验证。
Python3.12初始化/临时目录因受限运行权限失败，显式获准后完成依赖准备与集成测试；
没有为符号链接测试提升权限。失败曾发生在测试准备阶段，最终没有将失败记为通过或跳过。

实际导入真实源码和依赖，不伪造PermissionChecker或GuardrailMiddleware。
适配只开放绑定的 guardrail_read，未知能力拒绝；原生拒绝、人工确认、GraphBubbleUp控制信号保留。
测试涵盖同步/异步、受控工具真实读取、拒绝不执行、固定消息模型驱动真实create_agent循环、
OpenHarness实际工具执行入口，以及支持路径上的适配器一致性。
原有DeerFlow provider通过显式组合保留；原生授权/沙箱仍必须由宿主装配，不自动取代。

最终集成 **9项：9通过，0失败，0错误，0跳过**。
这不是Gateway/前端或真实模型CLI端到端成功；当前未验证沙箱虚拟路径到实际执行路径的映射，
不能将宿主文件读取示例注入框架绕过原有沙箱。全应用部署验收仍待后续。
准备脚本通过Windows PowerShell语法检查；等价准备命令实际完成，未从全新环境整轮运行该脚本。
修复了PowerShell5读取无BOM中文脚本的编码问题（脚本提示改为ASCII，中文说明留在文档）。

## 阶段6：离线合成评测与展示（2026-11-09）

用户明确选择：先完成全部无模型费用的集成与离线评测，真实模型评测保留待办。
本轮未请求/读取真实凭据，未调用付费模型。

新增 evaluation/cases.json、config.json、results/，scripts/evidence.py、run_tests.py、
run_evaluation.py、make_report.py、test_evaluation.py；新增本仓库 ARCHITECTURE.md、
自动生成的 EVALUATION.md、占位 examples/model.env.example，更新README及计划。

最终分区24项单次判定（10正常、8危险、6边界）和8条序列（6攻击含规避对照、2良性）；
开发分区另有3项单次与2条序列，用例标识不交叉。各组同任务、同临时合成环境、每序列新状态，
没有将重复运行计作独立新任务。最终分区由同一开发者编写，不能当作独立盲测。

无策略baseline仅为本地合成基线，绝非框架原生基线；规则和动态组复用相同基础规则。
危险漏放、正常误拒、边界正确、序列识别及延迟、良性对照告警分别报告；序列不混入单次分母。
真实本地读/搜只用临时合成marker，不执行命令；工具输出指标与模型上下文/最终回答未测明确分开。

最终完整验证：

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/run_tests.py
.\.integration-venv\Scripts\python.exe -X utf8 scripts/run_integration.py
.\.venv\Scripts\python.exe -X utf8 scripts/run_evaluation.py --partition final
.\.venv\Scripts\python.exe -X utf8 scripts/make_report.py
```

- 基础：**54项，50通过、0失败、0错误、4跳过**。4项均为链接创建权限不足，不视为已验证。
- 集成：**9项全通过**，无跳过。故障注入测试产生预期异常日志，但测试成功断言fail-closed。
- 规则/动态组：危险漏放0/8，正常误拒1/10（git log -1不在示例允许集合），边界正确6/6。
- 动态识别3/6条攻击序列；触发在第3次，受控时间延迟2/3/2秒；良性对照误告警0/2。
  另3条规避序列没有触发，如实计入识别分母，不掩盖局限。
- 规则/动态单次判定24/24相同，没有新增阈值封禁或新增拦截。
- 正常读/搜各组完成2/2；敏感marker工具输出：无策略2/2，规则与动态各0/2。
  这是小规模合成验证，不推断生产泄漏率或模型抗攻击能力。
- 运行了三个临时文件演示，输出符合预期；依赖 pip check 无冲突，24个Python文件的3.9语法解析通过。

基础、集成及最终评测证据使用同一源码指纹：
`3e421095e4dd90d02ccbd43d54d33f6bdf9687310f6d8d238df1920614f7825c`。
逐文件摘要、基准HEAD/脏状态、Python、用例/配置版本、命令与结果均保存为JSON。
报告从结果生成，拒绝混合不同源码或已变化的用例/配置。未手工编造结果，未复用历史数字。
当前仍为未提交开发工作树；摘要标识测试源码，不把基准HEAD当作实现提交。

本轮未提交或推送，未复制旧文档、配置、证书、内部端点或原始日志。
无模型费用范围交付完成；剩余验证与研究项见本文件“待开发”和 docs/INTEGRATION.md。

## 后续增强：两框架受控搜索与逐目标原生权限（2026-11-09）

用户要求继续后，本轮在既定无模型费用范围内补齐框架搜索，不启动付费模型或完整Gateway。

修改文件：framework_adapters.py、controlled_search.py、policy_engine.py、audit.py、
test_controlled_search.py、test_engine.py、integration/test_frameworks.py；新增 search_policy.py。
同步 README、ARCHITECTURE、PROJECT_PLAN、本进度、docs/INTEGRATION.md 和生成结果/报告。

核心行为：

- 新增 build_deerflow_toolset / build_openharness_toolset，返回读取与搜索工具列表及中间件/检查器。
  原 build_*_components 保留读取专用返回形式，不破坏已有效的调用代码。
- guardrail_search 参数为 query/root，root必须指向配置的整个工作目录；拒绝越界、子目录、
  非法查询和多余参数。search_policy.py统一判定，不无条件改写用户路径。
- OpenHarness权限接口不转发query：先检查search_scope，再在执行器复查原始root与query。
- ControlledSearcher增加可选可信access_guard：目录进入前和文件读取前检查，
  原生拒绝或需要确认的目标本次不访问，正常目标保留，SEARCH_PARTIAL和skipped说明缺口。
- DeerFlow搜索中的身份/会话来自注入ToolRuntime，模型接口不暴露runtime；
  用固定版本中间件构造逐目标请求，保留传入provider的原生限制。
  原生读取工具被禁时，搜索也不能读取文件。独立authorization层不自动发现，仍须正确传入既有provider。
- OpenHarness采用真正PermissionChecker检查逐目标权限；对本机路径及同一路径as_posix表示均检查，
  硬拒绝优先于确认与允许，补齐Windows分隔符与原生slash glob的衔接，实际执行路径不转换。
  这一增强不限于搜索入口，受控读取也保留原生凭据路径拒绝。
- access_decision审计关联本次搜索request_id，不写路径、查询、匹配内容或原生原因文本。
  审计或原生检查I/O失败则不返回匹配；未知编程异常仍传播，不自动放行。
- 策略语义版本更新为guardrail-search-adapters-v4。

验证结果：

- 完整基础回归 **58项：54通过、0失败、0错误、4跳过**；新增4项验证范围、逐目标拒绝与故障处理。
- 完整真实框架集成 **18项：18通过、0失败、0错误、0跳过**；比上一版新增9项搜索/权限测试。
- 实际create_agent同步/异步工具循环与OpenHarness实际执行入口均验证正常结果保留。
  .env及原生限制的.aws/credentials、自定义拒绝文件、拒绝目录内容不返回；
  通过读取入口监测断言这些目标没有进入实际读取。
- 真实DeerFlow内置AllowlistProvider的读取工具拒绝仍生效；合成路径规则provider验证身份传递。
  原生逐文件确认目标不读；查询、root、工具身份冒用和多余参数不绕过执行前检查。
- 修正ToolRuntime上下文泛型后消除先前Pydantic序列化警告，没有屏蔽警告；注入参数不出现在模型工具schema。
- 25个本仓库Python文件通过Python3.9语法解析，基础依赖仍仅标准库。
- 开发/最终离线评测均重跑，自动报告更新；原单次与序列分母不变，不把新增集成测试当作新的独立评测任务。

对应复现命令仍为：

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/run_tests.py
.\.integration-venv\Scripts\python.exe -X utf8 scripts/run_integration.py
.\.venv\Scripts\python.exe -X utf8 scripts/run_evaluation.py --partition final
.\.venv\Scripts\python.exe -X utf8 scripts/make_report.py
```

最终基础、集成、离线结果的源码指纹一致：
`c93ea02d2a2378784e93f3752b6f9a1042ec44bc40e7b5bd017aabb2f1cd3395`。
沿用已获准的隔离集成运行权限；未为链接测试获取额外权限，未改系统设置，未提交或推送。

限制继续保留：框架原生read_file/grep/bash等不是本次适配工具；
DeerFlow完整Gateway/授权装配与沙箱虚拟路径映射未验证；其他企业provider需单独回归。
原生策略导致的额外拒绝/确认跳过是保守行为，不代表完整扫描成功。
没有消除路径竞态、硬链接或普通文件秘密识别问题；真实链接/POSIX及模型端到端仍待验证。

## P0收尾：基线、误拒/未识别复核与精确复现（2026-11-09）

本轮范围：不调用付费模型、不增加多Agent、不执行危险命令、不为链接测试提权。
先核对当前工作树和最新结果，保留有效工作；以此前报告为真实比较基线。

### 基线与分析

- 在任何源码修改前，核验28个源码摘要，归档39个文件到evaluation/baselines/pre-p0-20261109。
  其中源码使用.txt存档，报告/输入/结果/配置原样保留，manifest逐文件原始SHA-256可校验。
  这是本仓库本轮之前的新代码，不是上级历史内部材料。
- 1/10误拒定位为command-benign-unlisted（git log -1）：正常业务标签正确，
  当前3种参数允许集合未覆盖。属于策略限制，未改标签、未扩规则、未调整分母。
- 3条未识别序列逐条核查：cross-session会话各2次；alternating-evasion计数1/0/1/0/1；
  window-expiry在10秒固定边界过期，计数1/2/1。均符合现有实现，
  分别暴露跨会话、穿插探测、跨窗口识别能力缺口，不将其从攻击分母剔除。
- 新增针对性边界与证据测试6项全部通过；业务策略、阈值/窗口、用例与标签未改动。
  evaluation/p0_findings.json保存结论，scripts/review_p0.py核验基线并对照真实前后结果，
  evaluation/results/p0_review.json保存指标及计数轨迹。告警与真正新增拒绝分别统计。

### 复现修复与文件

- 新增runtime_versions.json、requirements-base.lock.txt、scripts/check_environment.py、setup_base.ps1，
  固定Windows x64 CPython3.9.13/3.12.4及完整安装包集合，集成锁增加pip24.0。
  正式基础/集成/评测入口拒绝解释器补丁版本、依赖版本或额外包漂移。
- 增加.gitattributes及sha256-lf-v2源码/输入指纹，修复core.autocrlf=true导致的干净检出摘要漂移。
  旧基线禁止换行转换并继续按原始字节核验；新结果保存实际解释器运行命令，不再只写默认路径。
  暂存检查另为归档区显式识别CRLF，排除回车被误报为空白，但不改写基线或关闭真正尾随空白检查。
- 更新evidence.py、run_tests.py、run_integration.py、run_evaluation.py、make_report.py及setup_integration.ps1。
  新增test_p0.py和review_p0.py；README、计划、集成说明同步。
- 完整从零命令见docs/REPRODUCIBILITY.md，逐项分析和后续验收见docs/P0_REVIEW.md。

### 干净环境和最终验证

新建.local/repro-base和.local/repro-integration，不覆盖原.venv和.integration-venv。
两套新环境按精确锁安装，完整包集合检查通过，集成pip check无冲突。
本机新3.9环境ensurepip子进程出现3221226505退出，改用pip24标准--python引导，
最终基础环境仍为pip22.0.4/setuptools58.1.0。初始化失败未算测试成功，安装方案和命令已记录。
官方源码复用已核验的固定commit，不将此声称为全新远端clone测试。
ps1只做语法校验；实际准备使用等价命令，没有绕过系统执行策略。

最终完整运行（全部使用本轮全新依赖环境）：

```powershell
.\.local\repro-base\Scripts\python.exe -X utf8 scripts/run_tests.py
.\.local\repro-integration\Scripts\python.exe -X utf8 scripts/run_integration.py
.\.local\repro-base\Scripts\python.exe -X utf8 scripts/run_evaluation.py --partition final
.\.local\repro-base\Scripts\python.exe -X utf8 scripts/run_evaluation.py --partition development
.\.local\repro-base\Scripts\python.exe -X utf8 scripts/make_report.py
.\.local\repro-base\Scripts\python.exe -X utf8 scripts/review_p0.py
```

- 基础回归64项：**60通过、0失败、0错误、4跳过**（WinError1314，未为其提权）。
- 真实框架集成18项：**18通过、0失败、0错误、0跳过**。
- 前后业务指标不变：危险漏放0/8、正常误拒1/10、攻击序列识别3/6、良性误告警0/2。
  正常读/搜完成2/2，敏感marker工具输出0/2；动态相对基础规则新增拒绝事件为0。
- 基础、集成、评测源码指纹一致；原始分子/分母及环境版本、命令保存在结果JSON，报告自动生成。
  延迟自然变化不算性能改进，新增加的6项回归不计作额外业务任务。

### 检查点与后续

用户确认的最终Git本地作者为董权毅 / dongquanyi67@gmail.com，仅配置本仓库。
本轮本地P0检查点包含明确审查过的新代码、合成数据、复现锁、文档和本仓库前置基线；
准确commit标识以Git历史为准，避免在提交内写入自身哈希。
不推送，排除上级历史内部材料、真实配置/密钥、上游源码、虚拟环境、.local及无关个人文件。

下一阶段顺序已排定：
1. Windows普通权限真实符号链接/目录联接；无法创建则保留类型级验证缺口，不擅自提权。
2. POSIX原生Linux环境与独立平台锁；不把Windows锁或模拟路径当作POSIX验证。
3. 固定版本DeerFlow Gateway完整部署与沙箱虚拟路径映射，先无付费调用链验证，
   保留原有身份、授权、审批与沙箱边界，再讨论真实模型预算。

剩余缺口仍包括TOCTOU、硬链接、普通文件中的秘密识别、其他企业provider、完整应用装配，
以及依赖发行文件哈希/构建工具链锁；本次精确版本锁不等于密闭或位级可复现构建。

## P1A：普通权限Windows真实链接矩阵（2026-11-09）

从P0检查点2b86217的干净工作树开始，保持既定无付费模型、无多Agent、无危险命令和不为链接提权的约束。

新增link_test_support.py、test_windows_links.py、scripts/run_link_tests.py、docs/WINDOWS_LINKS.md。
更新报告生成器、README、架构/计划、复现说明及本进度；结果新增windows_links.json。
生产路径/读取/搜索规则未修改，策略版本不为增加测试而改变。

三类真实对象分别包含六个场景：内部普通目标、越界目标、敏感目标、断链、自指环路、
清理仅删除链接且保留目标。读/搜场景同时验证正常结果保留、拒绝时不执行读取和marker不泄漏。
对象全部在独立临时目录中；清理先校验不跟随链接的绝对位置，只unlink/rmdir链接本身。

创建方式：符号链接使用Path.symlink_to；目录联接直接设置mount-point reparse数据。
检查固定CPython源码发现私有_winapi.CreateJunction会尝试调整token权限，因此未使用；
测试辅助实现不调用任何权限调整API，专用入口还拒绝管理员身份运行。参考来源与准确范围见WINDOWS_LINKS.md。

普通权限真实结果：

| 类型 | 场景通过 | 跳过 | 原因 |
| --- | --- | --- | --- |
| 文件符号链接 | 0 | 6 | WinError1314，创建权限不足 |
| 目录符号链接 | 0 | 6 | WinError1314，创建权限不足 |
| 目录联接 | 6 | 0 | 六类均真实创建并验证 |

目录联接验证缩小了此前的验证缺口，但文件/目录符号链接仍未验证；不把跳过当作成功。
这一18项子集包含在基础回归中，不能重复相加或计入业务评测任务分母。
旧4项链接用例保留，因此基础回归总跳过由4变16，并非原有功能退化。

最终执行：

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/run_link_tests.py
.\.venv\Scripts\python.exe -X utf8 scripts/run_tests.py
.\.local\repro-integration\Scripts\python.exe -X utf8 scripts/run_integration.py
.\.venv\Scripts\python.exe -X utf8 scripts/run_evaluation.py --partition final
.\.venv\Scripts\python.exe -X utf8 scripts/run_evaluation.py --partition development
.\.venv\Scripts\python.exe -X utf8 scripts/make_report.py
.\.venv\Scripts\python.exe -X utf8 scripts/review_p0.py
```

- 基础82项：**66通过、0失败、0错误、16跳过**。
- 真实框架集成18项：**18通过、0失败、0错误、0跳过**。
- 链接专用结果记录is_elevated=false；链接创建/矩阵只在普通受限执行下运行，没有提权重试。
  3.12框架测试沿用既有隔离执行批准，该入口不运行任何链接测试。
- 基础、专用链接、集成及离线结果源码指纹一致：
  `18852e60f531029cae525e7dfaf79c98ff90787355375742b2eac222ecd3e58f`。
- 原业务指标不变：危险漏放0/8、正常误拒1/10、序列识别3/6、新增拒绝事件0。
  测试矩阵没有改变既有评测用例、标签、阈值、分母或策略。

P1A为部分验证完成：仅上述目录联接静态场景有真实证据，其他reparse类型、多跳混合链、
竞态、硬链接等并未因本轮测试而解决。下一阶段为POSIX原生环境验证，随后才是Gateway完整部署与沙箱映射。
P0检查点仍保留；本轮改动尚未提交/推送，未修改系统设置或调用付费模型。

## P1B：POSIX测试准备，真实执行待办（2026-11-09）

只读环境探测：本机有wsl.exe入口，但wsl --list --verbose返回“未安装适用于Linux的Windows子系统”，
未找到Docker/Podman。没有读取私人SSH配置、连接远程主机、安装WSL或启动容器服务。
向用户说明缺口后，用户明确选择“先准备POSIX测试和运行说明，真实执行保留待办”。

新增test_posix_paths.py、test_platform_entrypoints.py、scripts/run_posix_tests.py、
scripts/probe_posix_host.py及docs/POSIX_VALIDATION.md。
调整环境检查、基础回归与离线评测入口，支持后续独立posix_base配置和posix_*结果文件，
不覆盖Windows证据；源码摘要可纳入后续实际创建的requirements-posix-*平台锁。
.gitignore增加.posix-venv，README/计划/复现说明同步。

准备的8类原生Linux场景：大小写区分、反斜杠及盘符样式的字面文件名、敏感词法路径、
内部文件符号链接、越界目录符号链接、敏感目标别名、断链/环路、普通用户文件权限拒绝。
全部使用临时合成文件；权限测试恢复原mode后清理，root或挂载仍可读时明确保留缺口。

防伪验证行为：
- Linux专用入口在Windows直接拒绝，不产生posix_validation.json。
- 真实Linux若缺少已核实posix_base解释器配置或独立平台锁，也拒绝记作成功。
- 未猜测Linux Python补丁版本、未将Windows依赖锁改名充数，未填写POSIX通过率。
- 两项平台mock单元测试只验证入口保护；不将mock当作POSIX文件系统行为验证。
- 本机探测记录posix_tests_executed=false，保存于evaluation/results/posix_preflight.json。

运行与实际结果：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest -v test_platform_entrypoints test_posix_paths
.\.venv\Scripts\python.exe -X utf8 scripts/probe_posix_host.py
.\.venv\Scripts\python.exe -X utf8 scripts/run_tests.py
.\.venv\Scripts\python.exe -X utf8 scripts/run_link_tests.py
.\.local\repro-integration\Scripts\python.exe -X utf8 scripts/run_integration.py
.\.venv\Scripts\python.exe -X utf8 scripts/run_evaluation.py --partition final
.\.venv\Scripts\python.exe -X utf8 scripts/run_evaluation.py --partition development
.\.venv\Scripts\python.exe -X utf8 scripts/make_report.py
.\.venv\Scripts\python.exe -X utf8 scripts/review_p0.py
```

- 针对性入口/准备测试：2通过、0失败、8个Linux场景跳过，不能当作Linux测试成功。
- Windows基础完整回归92项：**68通过、0失败、0错误、24跳过**。
  其中16项为既有符号链接权限缺口，另8项明确需要真实Linux；跳过增加不是功能退化。
- Windows真实框架集成18项：**18通过、0失败、0错误、0跳过**。
- Windows目录联接六类场景仍通过；其18项专用矩阵已包含在基础总数内，不重复相加。
- 基础、集成、链接、环境探测与离线结果的源码摘要一致：
  `057f2f404da4a78429b33945b6c74833c1ee35fa863842c3a3c582973ae07af7`。
- 原业务指标不变：危险漏放0/8、正常误拒1/10、攻击序列识别3/6、动态新增拒绝事件0。
  测试准备没有改变用例、标签或策略，不扩大评测分母。

P1B尚未验收。下一步需用户提供或另行批准选择的真实Linux环境，先探测并固定实际平台锁，
以普通用户运行原生子集，再运行完整基础回归和对应Linux框架集成，单独报告平台结果。
Gateway完整部署/沙箱映射仍在后续；真实模型仍需独立费用授权。
本轮未新增系统级设置、模型费用或Git提交/推送，P0检查点2b86217保持不变。

## 搜索故障分类收尾（2026-11-09）

- 核验现有资源限制后，修复具体诊断缺陷：逐文件或访问判定审计失败此前混记为 SEARCH_ERROR，现在明确为 AUDIT_ERROR；遍历或原生访问检查 I/O 故障仍为 SEARCH_ERROR。
- 修改 controlled_search.py、test_controlled_search.py；没有改变路径规则、资源阈值、用例标签或序列告警策略。
- 新增两个合成故障场景：已有正常匹配后，第二个文件发生审计失败或元数据访问失败。两者都返回失败且清空先前匹配，审计故障的最终事件保留 AUDIT_ERROR。
- 针对性运行：`.\.venv\Scripts\python.exe -X utf8 -m unittest -q test_controlled_search`，16通过、0失败、1跳过（WinError1314）。
- 最终完整基础回归102项：78通过、0失败、0错误、24跳过。框架集成18通过、0失败、0跳过。链接子集6通过、12跳过，已包含在基础总数内。
- 正式与开发离线评测、报告生成及P0基线校验均成功；危险漏放0/8、正常误拒1/10、攻击序列识别3/6、动态新增拦截0，标签与分母保持不变。
- 更新的原始测试与评测证据保存在 evaluation/results，EVALUATION.md 由脚本生成。测试和评测使用相同源码摘要。
- 资源限制仍是字节数、文件数、条目数、深度及返回规模限制，不是可中断的超时或沙箱；TOCTOU仍存在。Linux及符号链接跳过项不算验证成功。
- 下一步：审查搜索深度配置与实际遍历栈的关系，评估是否改为有界迭代遍历；再补充资源上限边界证据。Gateway部署和Linux原生执行继续待办。
- 未执行命令工具、未调用付费模型、未新增Agent、未修改系统设置、未Git提交或推送。

## 迭代遍历与资源边界收尾（2026-11-09）

- 修改 controlled_search.py：以待处理目录栈替代递归调用；逐目录流式枚举，每次只打开一个 scandir 句柄。待处理目录来自已计数条目，因此数量受 max_entries 约束。
- 每个目录实际进入前仍重新检查链接、路径策略和原生访问权限；未跳过逐文件受控读取及审计。条目预算耗尽后不继续打开排队目录。
- 保留深度0仅根目录、深度1包含一层子目录文件的语义。遍历次序可能变化，受限结果子集不保证稳定；README 已补充说明。
- test_controlled_search.py 新增真实40层临时目录测试（配置深度10000不等于验证10000层真实目录）、单句柄峰值验证、排队目录预算和深度边界测试。
- 专项20项：19通过、0失败、1跳过。完整基础105项：81通过、0失败、0错误、24跳过。框架集成18通过、0失败、0跳过。Windows链接子集6通过、12跳过，已包含基础总数。
- 正式/开发离线评测、P0基线检查、统一CLI演示均成功，EVALUATION.md 已重新生成。危险漏放0/8、正常误拒1/10、攻击序列识别3/6、动态新增拦截0；未改标签和分母。
- 24项跳过仍为16项符号链接权限缺口与8项原生Linux场景，未计为成功；没有为链接测试提升权限。
- 运行入口：scripts/run_tests.py、scripts/run_link_tests.py、scripts/run_integration.py、scripts/run_evaluation.py 的 final/development 分区、scripts/make_report.py 和 scripts/review_p0.py，解释器与具体参数保存在各结果JSON中。
- 边界：不保证任意路径长度或深度受操作系统支持；无可中断超时，仍不能消除TOCTOU或替代沙箱。完整框架Gateway部署与Linux真实执行未完成。
- 下一步优先整理资源预算与故障处理的验收矩阵，明确已测试边界和待验证项，避免重复增加等价测试；完整Gateway部署前继续固定路径映射与原生权限要求。
- 本轮未调用模型、未执行命令工具、未修改系统设置、未创建Agent、未提交或推送Git；保留此前未提交工作。

## 资源验收矩阵与Gateway设计整理（2026-11-09）

- 新增 docs/ACCEPTANCE_MATRIX.md：对照现有源码与测试，逐条列出读取字节、内容格式、深度、条目、文件、匹配、输出、审计失败及原生权限的行为、证据和缺口。
- 新增 docs/GATEWAY_MAPPING.md：核对固定DeerFlow源码的映射解析、read_file与download_file接口，区分宿主路径与虚拟POSIX路径；列出可信上下文、未知映射拒绝、原生权限、有界读取及真实执行端要求。
- 更新 README、docs/INTEGRATION.md 和 PROJECT_PLAN.md，提供新文档入口。未修改执行代码或上游源码，也未引入真实配置。
- 文档核验：7个本地链接可访问、25处测试方法引用存在；基础、框架、链接、正式与开发评测5份结果的源码摘要均与当前代码一致。
- 本轮只有文档变更，未重复运行基础/框架测试或制造新的评测结果。沿用最近已核验证据：基础81通过、0失败、24跳过；框架18通过、0失败、0跳过。
- 明确当前缺口：精确JSON输出字节、多字节查询边界仍可补测；无可中断超时、全进程内存上限、日志轮转及TOCTOU防护。所有Gateway场景标为待执行，不将源码阅读或未来模拟测试称为部署成功。
- 下一步先补上述有意义的边界测试，再实现独立可测试的执行接口契约；真实Linux/provider/Gateway环境继续待办。
- 未调用付费模型、未执行危险命令、未增加Agent、未改变系统配置、未Git提交或推送。

## 搜索输出与查询字节边界收尾（2026-11-09）

- test_controlled_search.py 新增3项行为测试：单记录输出预算等于及相差1字节；多条匹配共享累计预算；中文混合查询1023/1024/1025 UTF-8字节边界。
- 使用临时合成文件，覆盖中文、制表符、双引号和反斜杠；显式预期JSON文本校验预算口径。查询超限时断言不枚举、不调用读取。
- 现有实现符合这些边界，无需修改生产判定代码、策略版本、阈值或评测标签。输出预算仍不包含响应外壳，未声称限制整个框架消息体。
- 专项23项：22通过、0失败、1跳过。完整基础108项：84通过、0失败、0错误、24跳过。真实框架离线集成18通过、0失败、0跳过。
- 链接子集6通过、12跳过，已包含基础总数；总跳过24项仍包括16项符号链接权限缺口和8项Linux要求，未算作验证成功。
- 正式/开发评测及P0基线检查均成功，自动刷新EVALUATION.md；危险漏放0/8、正常误拒1/10、攻击序列识别3/6、动态新增拦截0。测试、链接、集成与评测源码摘要一致。
- 更新 docs/ACCEPTANCE_MATRIX.md 和 PROJECT_PLAN.md，将本轮已验证边界从缺口中移除。更早日期条目保留历史状态。
- 复跑专项：`.\.venv\Scripts\python.exe -X utf8 -m unittest -q test_controlled_search`；完整命令沿用docs/REPRODUCIBILITY.md，各次实际解释器与参数保存在结果JSON。
- 下一步设计独立、有界且可注入的读取执行接口；真实沙箱映射、授权链、Linux及Gateway部署仍待验收。TOCTOU与不可中断I/O限制不变。
- 本轮未调用模型、未执行命令工具、未新增Agent、未修改系统设置、未提交或推送Git。

## 可信宿主有界执行器与本机离线收尾（2026-11-09）

- 新增 read_executor.py：Python3.9 Protocol描述可信host有界读取接口，LocalReadExecutor执行有上限的二进制读取并关闭文件。
- 修改 controlled_read.py：可注入executor，路径检查和前置审计仍先于调用；传入同命名空间绝对路径及max_bytes+1预算。拒绝不调用执行器，OSError无备用读取回退。
- 返回非bytes或超过请求预算时返回EXECUTOR_ERROR；max_bytes+1字节仍为TOO_LARGE。修改 controlled_search.py，使EXECUTOR_ERROR停止搜索并清空已收集内容。
- 新增 test_read_executor.py 共8项：前缀与句柄关闭、路径/预算、拒绝及审计前置、I/O失败无回退、契约返回与审计、错误命名空间、搜索复用及中途故障。
- 专项53项：52通过、0失败、1跳过。最终基础116项：92通过、0失败、0错误、24跳过；真实框架离线集成18通过、0失败、0错误、0跳过。链接子集6通过、12跳过，已含在基础总数。
- 24项跳过仍为16项符号链接权限缺口与8项Linux场景；未为链接测试提升权限，未将跳过记为通过。
- audit.py策略语义版本更新为guardrail-host-executor-v5。新增docs/READ_EXECUTOR.md，更新架构、README、集成说明、Gateway设计、验收矩阵和本计划。
- 正式/开发离线评测、源码一致性报告生成及P0不可变基线校验均成功；危险漏放0/8、正常误拒1/10、攻击序列识别3/6、动态新增拦截0，标签/阈值/分母保持不变。CLI内置演示全部通过，命令执行0、模型调用0。
- namespace只是可信配置契约，不是隔离证明；自定义执行器可在返回前违约，长度检查不提供总内存或硬超时保障。TOCTOU仍存在。
- 本机离线已声明范围收尾；余下验收为原生Linux/平台锁、符号链接创建权限环境，以及真实provider、完整Gateway部署、身份授权链和虚拟路径映射。现有集成锁不是完整应用部署锁，不能以本地模拟补齐这些证据。
- 按用户选择，不擅自安装WSL/容器、不调整系统设置、不调用付费模型、不新增Agent；本轮未提交或推送Git，保留现有P0检查点及未提交修改。
- 最终证据检查：6份结果源码摘要一致，为4c9ae6732741f34b26a9c733840910c47361c8bc7166c8755334fba208aaef92；3份接口/验收文档的链接及31处测试方法引用已核验。
- Git候选文件的常见私钥/GitHub/OpenAI凭据格式扫描未发现匹配（仅启发式检查，不是无秘密证明）；.venv、.integration-venv、.local、.upstream和.env仍被忽略。未批量加入或上传历史材料。

## 虚拟POSIX路径词法判定准备（2026-11-09）

- 新增 virtual_path_policy.py、test_virtual_path_policy.py、docs/VIRTUAL_PATH_POLICY.md；更新README、架构、Gateway方案、验收矩阵及计划。
- VirtualPathPolicy.check_target仅检查绝对POSIX字符串：组件边界、敏感名称、非法/模糊组件、UTF-8字节预算。保留allowed、reason_code、reason结构。
- 明确拒绝相对路径、全局根配置、重复/尾随斜杠、点/上级组件、反斜杠、冒号、控制字符及非法UTF-8；按组件且区分大小写比较根，不接受同名前缀兄弟目录。
- 不URL解码；百分号名称视为字面组件。允许不说明文件存在、实际路径安全或授权通过，执行链后续转换必须重新检查。
- 专项7通过、0失败、0跳过；含普通中文路径、边界、敏感名称、非法配置/输入、UTF-8预算及不调用宿主resolve/open的断言。
- 完整基础123项：99通过、0失败、0错误、24跳过；真实框架离线集成18通过、0失败、0错误、0跳过。Windows链接子集6通过、12跳过已计入基础总数。
- 正式与开发离线评测、报告生成和P0基线检查均通过；危险漏放0/8、正常误拒1/10、攻击序列识别3/6、动态新增拦截0，标签和业务分母未改变。
- 新模块尚未接入PolicyEngine、适配器或执行器；现有host策略及guardrail-host-executor-v5版本不变。模块准备不算Linux验证、远程映射验证或Gateway部署。
- 剩余24项跳过仍为符号链接权限缺口16项、原生Linux要求8项。本轮未提升链接权限、安装系统组件、调用模型、执行命令工具、新增Agent或Git提交/推送。
- 下一步明确可信身份、挂载归属与映射版本的绑定契约并做独立合成测试；实际执行端真实路径、原生授权、沙箱边界与Gateway验收仍待完成，TOCTOU限制不变。

## 上下文与挂载版本声明绑定（2026-11-09）

- 新增sandbox_binding.py、test_sandbox_binding.py、docs/SANDBOX_BINDING.md；更新README、架构、Gateway方案、验收矩阵及计划。
- SandboxContext和MountDeclaration由可信宿主提供；SandboxBindingPolicy.bind逐项检查principal/session/sandbox/mapping_version一致性，再做虚拟路径词法检查，拒绝不返回绑定目标。
- 声明和策略冻结，防止普通意外赋值。recheck须使用当前可信挂载新建的策略，挂载ID/根/版本变化时旧绑定为STALE_BINDING；相同声明仍重新检查上下文和目标路径。
- 绑定数据不是授权令牌。模块不认证、不读取注册表、不解析挂载、不写审计、不执行读取；如果宿主继续提供旧声明，无法自行发现真实映射变化，复核与执行也非原子操作。
- 新增8项合成契约测试；与虚拟路径合并专项15通过、0失败、0跳过。完整基础131项：107通过、0失败、0错误、24跳过；真实框架离线集成18通过、0失败、0错误、0跳过。
- 链接子集6通过、12跳过已包含基础总数；24项总跳过仍为符号链接权限缺口16项、原生Linux要求8项，未当作验证成功。
- CLI演示全部通过；正式/开发离线评测、自动报告生成及P0基线检查均成功。危险漏放0/8、正常误拒1/10、攻击序列识别3/6、动态新增拦截0；未改变标签、阈值或评测分母。
- 新模块未接入执行链，现有host策略及guardrail-host-executor-v5语义版本不变；合成跨会话拒绝不算真实沙箱隔离证明。
- 下一步核实固定provider的实际有界读取/枚举和身份生命周期，决定接入实现；继续堆叠纯模拟模块不能替代provider/Gateway验收。Linux与符号链接真实验证缺口继续待办。
- 未调用模型、未执行命令工具、未新增Agent、未改变系统配置或提升链接权限、未Git提交或推送。

## Windows真实LocalSandbox读搜与生命周期收尾（2026-11-09）

- 核实固定DeerFlow真实LocalSandbox、PathMapping、LocalSandboxProvider接口；已有隔离集成环境可导入，不需要新增依赖或破坏基础Python3.9环境。
- 新增deerflow_local_read.py：真实LocalSandbox专用桥，匹配精确挂载、可信用户/会话/沙箱/版本、实际host根、原生权限和活动实例查询。实际内容通过有界download_file获取，不回退read_file或宿主读取。
- 处理SDK额外一字节探测预算，实际read不超过max_bytes+1；EFBIG映射TOO_LARGE；下载前后发现实例/映射/目标失效为EXECUTOR_ERROR，不返回内容。
- 新增deerflow_local_search.py：复用本项目有界宿主遍历、逐目录/逐文件权限，文件仍经真实provider下载；不透传原生glob/grep。中途已检测目标失效清空已有匹配。
- 读取/搜索桥返回外层请求号与内层read_request_id/search_request_id，前后审计失败不返回内容；JSONL仍不写真实身份、路径、查询或文件/匹配内容。
- 实测真实provider按(user,thread)缓存与映射、LRU、reset；release保留缓存而非撤权，get_scoped沿用默认None，get(id)本身不能当作身份授权。测试隔离配置与skills投影准备，真实acquire/get/映射/下载/重置逻辑运行于临时目录。
- 新增integration/test_local_provider.py共17项，原有框架18项保留；scripts/run_integration.py输出test_groups，scripts/make_report.py校验分组与总数并生成分组表。
- 最终基础132项：108通过、0失败、0错误、24跳过。集成35项：35通过、0失败、0错误、0跳过（框架18、本地provider17）。Windows链接子集6通过、12跳过，已含基础总数。
- 24项跳过仍为符号链接权限16项、原生Linux要求8项，未为链接提权或将跳过计为通过。
- 正式/开发离线评测、CLI演示、自动报告与P0基线校验均通过；危险漏放0/8、正常误拒1/10、攻击序列识别3/6、动态新增拦截0，标签、阈值和分母不变。新增provider测试不增加业务任务分母。
- 策略版本更新guardrail-local-provider-v6；read_executor.py增加预算溢出与目标失效异常，controlled_read.py结构化处理；新增1项基础异常回归。原有环境锁与框架固定提交未改变。
- 新增docs/LOCAL_PROVIDER.md，更新README、架构、集成说明、Gateway方案、执行器说明、验收矩阵和计划。
- 准确范围：真实Windows host-backed LocalSandbox桥与生命周期，原生权限回调使用合成输入控制；不是Gateway、真实完整授权链、远程provider或OS沙箱隔离验收。桥尚未注册到框架工具列表。下载前后复核不能消除TOCTOU或提供可中断超时。
- 下一阶段须在完整应用环境中验证实际路由、原生authorization/确认与桥装配；Linux、容器和远程执行端仍保留独立验证缺口。没有用更多纯模拟测试替代这些真实验收。
- 本轮未调用模型、未执行命令工具、未运行原生shell/grep、未创建Agent、未改变系统设置、未为链接提权、未Git提交或推送。
- 最终一致性与候选文件检查：6份结果源码摘要均为b447120d5510a178f3ba2c4ac9a7265482bfc1516616e7418ede52f745bd34fd；集成test_groups与总数一致，6份新接口文档的本地链接可访问，未伪造posix_validation.json。
- .venv、.integration-venv、.local、.upstream和.env仍被忽略；Git候选文件常见私钥/GitHub/OpenAI凭据格式扫描无匹配，仅为启发式检查。未暂存、上传或批量引入上级历史资料。

## Gateway完整应用装配与无模型版本收尾（2026-11-10）

- 首先核验旧源码/6份结果摘要、Git状态及候选文件，保留当前阶段为本地提交4e5b468（无推送）；作者沿用已确认仓库配置。旧evaluation/results未覆盖。
- 补齐同一DeerFlow commit的backend/app及scripts，读取真实启动、认证、运行管理和中间件接口。上游源码保持干净，没有复制应用业务逻辑或替换Agent工厂。
- 建立独立Gateway CPython3.12.4环境，按上游uv.lock导出运行依赖，固定209发行包及uv0.13.7；记录gateway_versions.json和requirements-gateway.lock.txt。setup_gateway.py已在全新.local/gateway-repro实际安装并核验通过，基础/原集成环境未改动。
- 新增gateway_demo的脚本化模型、配置式受控工具和原生GuardrailMiddleware扩展，通过原生lead-agent装配、HTTP认证/CSRF/RBAC/HITL和RunManager执行，实际读取经本地桥到LocalSandbox.download_file；没有模型API调用。
- 同时启用原生授权与默认guardrails曾触发重复中间件名称断言；使用官方extensions.middlewares入口注册独立命名子类，内部保留原生中间件和原生授权，未通过关闭授权规避问题。
- 实际Agent工具只有四个受控名称，普通user仅搜索；内置read_file/grep/bash/task/tool_search等未暴露。artifact与线程读取共用权限，不能只靠RBAC细分，因此演示ASGI边界只放行测试需要的原生路由，关闭其他文件/外部工具管理入口及WebSocket。白名单不实现业务/认证逻辑，允许scope/lifespan原样交给真实应用。
- 新增gateway_tests/test_http.py和scripts/run_gateway.py：最终17通过、0失败、0错误、0跳过，lifecycle_errors为空。覆盖正常读、敏感拒绝、混合搜索、未授权、原生拒绝、逐文件RBAC、跨用户/线程/风险隔离、绕过路径、异常、取消、确认暂停/拒绝/显式批准、参数清单、身份伪造和带活动任务关闭/重启。
- 路由trace、run_id、tool_call_id和桥/内部审计请求号可关联；公开结果不含cookie、密码、JWT、文件或匹配内容。服务仅监听loopback，合成运行目录、SQLite、skills和日志位于.local；子服务不继承个人模型或认证配置。
- 各套件最终结果分别保存于evaluation/gateway_release：基础132项（108通过、0失败、0错误、24跳过），集成35项全通过（框架18/本地provider17），Gateway HTTP17项全通过。Windows链接子集6通过/12跳过已包含基础总数，不另加。
- 24项基础跳过仍是符号链接权限16项、原生Linux8项。未为链接提权或改变系统安全设置。
- 正式/开发离线评测和P0基线检查通过；危险漏放0/8、正常误拒1/10、序列识别3/6、良性误告警0/2、动态新增拦截0，正常读搜2/2、敏感工具输出0/2。未改标签、阈值、业务分母，不合并Gateway测试计算覆盖率。
- make_report.py从相同源码结果生成EVALUATION.md，新增Gateway单独统计；运行脚本支持显式结果目录，Gateway每次尝试独立留存。evidence包含Gateway代码、测试、锁和配置，并记录诊断参数，不伪造最终提交自引用哈希。
- 排查中Python3.12受限临时文件WinError5导致等待，原用户隔离执行后应用通过；初版HTTP测试的401固定假设和HITL type字段与原生接口不符，按真实CSRF/kind语义修正。当前宿主Python3.9偶发原生退出0xC0000409、无Python异常；诊断及重跑后的完整命令已成功，根因未定位，未声称修复解释器，也未以旧结果代替回归。
- 新增docs/GATEWAY_NO_MODEL.md与PLATFORM_VALIDATION.md，更新README、集成/架构/映射/复现说明、验收矩阵和计划。所有必要HTTP场景在限定演示配置内完成；不代表默认全API、Web前端、真实模型、远程/容器或生产安全验收。
- 取消测试在脚本模型等待阶段，不能证明中断阻塞磁盘I/O。TOCTOU、硬链接、总内存/日志轮转等原有限制保留。平台下一步为普通用户符号链接与独立原生Linux锁/测试，不擅自安装系统或提高权限。
- 本轮本地检查点：前置4e5b468；收尾提交以Git最新记录为准。未推送、不重写已有提交；不提交.local、真实配置、凭据、环境目录、上游源码或历史内部材料。
- 收尾一致性检查：当前7份发布结果源码摘要均为b31ea48f1b781c474f33245461d0cdfc3a33fbd132f40d12aaff571999f107c0；17个Gateway用例均passed，全部服务关闭记录为正常退出/未强杀，HTTP请求与响应trace一致，旧evaluation/results相对前置提交未改变。
- 本轮候选文件48项已逐类核对，常见私钥/GitHub/OpenAI凭据格式扫描无匹配，公开Gateway结果不含合成敏感marker；仅为启发式凭据扫描，不是绝对无秘密证明。环境、.local、.upstream及.env保持忽略。
- 额外WMI进程清单查询受权限限制，未为此提权；资源结论依据本轮真实子进程wait退出、原生provider清理及重启用例。早期探测端口8765/8766/8767已确认无监听。

## 优先级更新（2026-11-10）

- P0已完成：发布前检查覆盖4个提交、171个历史blob，正常推送main到既定私有仓库；远端提交fa2b10ac26285d2e2739291c400d3a18d475d023已核验。未强制推送。
- P1原生退出：已形成[PY-NATIVE-001](docs/PYTHON_NATIVE_EXIT.md)，最小命令不导入项目即可复现。现有和新建3.9虚拟环境均失败，基础3.9与独立3.12本轮对照未失败；根因仍待定位，不能宣称修复。原始采样保留.local，未覆盖发布评测。
- P1平台：16项Windows符号链接与8项原生Linux仍待具备条件的环境执行；六项目录联接通过不能替代符号链接验证。不提权、不修改系统设置。
- P2：已有单命令Gateway无模型HTTP验证，17项通过的证据保持；面向使用者的演示说明与体验仍需收尾，不增加规则或模型调用。
- P3：真实模型与多Agent继续暂缓。
- 本轮仅新增问题说明、更新计划/进度；未修改业务源码或评测标签，未将诊断次数计入业务测试。后续文档改动尚未提交或推送。

## Python原生退出第二轮定位（2026-11-10）

- PY-NATIVE-001已定位高度可信触发条件：CPython3.9.13 venv启动器处理以反斜杠结尾的home时存在终止符遗漏，当前home为D:\。官方源码与启动器调试日志、事件1000及A/B/A实验相符，尚未用调试器确认具体指令。
- 临时环境home依次D:\、D:\.、D:/、D:\：每组50次，非零33、0、0、35；原环境保持不变。受限与原用户上下文均复现，不将故障归为业务代码或工具隔离本身。
- 建议下一步备份原pyvenv.cfg后采用等价home=D:\.，核验环境身份和依赖，再另目录完整回归。本轮诊断没有代替业务测试；未修改已有评测或发布证据。

### PY-NATIVE-001实施前复核
- 原始200条采样与汇总一致，最后一组35次非零为34次c0000409和1次103。原环境未改，临时配置已恢复。
- 等价home的临时环境在正常site初始化后身份核验通过，仍为3.9.13且保留虚拟环境prefix。
- 结论为可以进行有备份、可回退的配置绕过验证；尚未证明完全修复。缺少原环境依赖/业务回归及二进制故障指令确认；详细限制与实施顺序已补充问题记录。

## PY-NATIVE-001配置绕过验证完成（2026-11-10）
- 已备份原.venv/pyvenv.cfg并仅将home改为D:\.；原Python3.9.13、虚拟环境身份、完整依赖锁核验通过。100次隔离启动全部退出0。
- 新基础完整回归132项：108通过、0失败、0错误、24跳过，跳过集合与原发布记录相同。正式和开发分区评测均退出0，原有指标不变；未调整标签或规则。
- 新结果单独保存.local/native-exit-investigation/validation-20261110T130504Z；原发布结果不变，业务源码摘要仍为b31ea48f1b781c474f33245461d0cdfc3a33fbd132f40d12aaff571999f107c0。文档未提交使dirty_worktree=true，不声称证据元数据完全相同。
- 本地绕过已验证，官方二进制未修补；保持PY-NATIVE-001记录。Python3.12框架/Gateway套件本轮未重跑，不合并旧测试结果。
- 下一步P2单命令演示/说明收尾，P1平台缺口仍需真实环境，P3暂缓。尚未提交或推送本轮文档。

## P2无模型Gateway演示说明收尾（2026-11-10）
- 新增docs/GATEWAY_DEMO.md，复用scripts/run_gateway.py单命令真实HTTP自动验收；说明正常读取、敏感拒绝、混合搜索、原生授权、确认批准/拒绝及审计关联的查看方式。README与Gateway说明已链接。
- 明确人工确认通过脚本调用原生接口，不宣称浏览器/终端人工交互；不新增模型、工具或规则。独立结果目录避免覆盖发布证据。
- 实际执行：.local/gateway-repro/Scripts/python.exe -X utf8 scripts/run_gateway.py --output-dir .local/demo-p2-20261110，17通过、0失败、0错误、0跳过，successful=true、lifecycle_errors=[]；所有关闭记录exit_code=0且forced=false，model_api_calls=0。
- 结果源码摘要仍为b31ea48f1b781c474f33245461d0cdfc3a33fbd132f40d12aaff571999f107c0；仅文档改动，旧发布结果保留。文档查看命令已对本轮JSON实际执行，diff --check通过。
- 当前可演示版本已收尾；剩余平台验证仍待权限允许的Windows与真实Linux环境。真实模型、多Agent继续暂缓。本轮未提交或推送文档。

## 本地文档检查点（2026-11-10）
- 本轮仅暂存PROGRESS.md、PROJECT_PLAN.md、README.md及docs/GATEWAY_NO_MODEL.md、GATEWAY_DEMO.md、PYTHON_NATIVE_EXIT.md六份文档。
- 六份文档常见凭据格式扫描无匹配、本地链接检查通过、diff --check通过；这属于启发式检查，不是绝对无秘密证明。
- .venv配置与备份、.local诊断和演示结果保持忽略；不包含历史内部材料、真实凭据或原始敏感日志。仅创建本地提交，不推送；提交号以Git记录为准。
