# 项目进度

更新日期：2026-11-09（Asia/Shanghai）。本文件只记录当前仓库的可核验事实。
总体安排与约束见 [PROJECT_PLAN.md](PROJECT_PLAN.md)。历史文档数字不作为当前成果。

## 当前状态

阶段1至阶段4在已声明范围内完成；阶段5完成受控读取与搜索的无模型集成，阶段6完成离线合成评测。
真实模型端到端按用户决定保留待办，完整Gateway/CLI部署与沙箱映射未验收。
当前支持路径、读取、搜索、审计、命令纯判定、会话风险及两框架有限适配；没有命令执行器。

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

- 符号链接三种场景未实际验证；Windows 目录联接也未测试，不据此声称全面防护。
- POSIX 主机行为尚未验证；使用本机 pathlib 语义，不模拟另一操作系统。
- 工作目录应为可信本地目录；不支持网络共享/设备路径作为访问接口。
- 名称策略不识别内容秘密或硬链接别名，也不识别所有 Windows 文件别名。
- 路径检查不是沙箱，不隔离其他入口；两次解析也不能消除检查到读取的 TOCTOU 竞态。
- 路径模块只判定；读取/搜索已使用固定工作目录与本机 Path，但仍非原子校验/执行。

## 待开发

1. 用户已选择真实模型端到端保留待办：之后确认模型、预算与本地配置，另做新实验。
2. 阶段5完整应用部署、DeerFlow沙箱虚拟路径映射、更多工具适配未验证；目前限受控读取与搜索集成。
3. 真实符号链接、目录联接、POSIX环境验证缺口保留，不为测试擅自提升权限。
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
