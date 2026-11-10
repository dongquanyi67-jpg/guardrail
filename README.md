# guardrail
Agent 工具调用安全中间件开发与评测项目。当前实现框架无关的读取路径策略和最小受控文本读取，
提供 JSONL 审计、有界目录文本搜索、结构化命令纯判定和会话风险告警。
已有固定版本 DeerFlow/OpenHarness 受控读搜集成，以及限定Windows演示配置下的真实Gateway HTTP装配验证；未进行真实模型评测、远程provider或生产部署验收。

Gateway无模型版本的安装、实际工具/路由清单、17项HTTP验收与限制见 [GATEWAY_NO_MODEL.md](docs/GATEWAY_NO_MODEL.md)。
环境准备完成后，一条命令演示真实HTTP调用、敏感拒绝、原生确认和审计关联，见[Gateway演示步骤](docs/GATEWAY_DEMO.md)。确认操作由脚本提交，未调用模型API。

项目安排见 [PROJECT_PLAN.md](PROJECT_PLAN.md)，实际进度见 [PROGRESS.md](PROGRESS.md)。

从统一演示开始（临时合成数据，不执行命令，不调用模型）：

```powershell
.\.venv\Scripts\python.exe -X utf8 guardrail_cli.py
```

可用 `--json` 查看结构化结果，或 `--save-dir .local/demo-first` 保存到新目录，拒绝覆盖旧文件。
完整操作和结果解释见 [统一演示说明](docs/DEMO.md)。
P0逐项结论见 [docs/P0_REVIEW.md](docs/P0_REVIEW.md)，从干净环境准备见
[docs/REPRODUCIBILITY.md](docs/REPRODUCIBILITY.md)。当前正式复现固定CPython3.9.13/3.12.4，
最低兼容版本与精确复现版本分别描述；运行脚本会拒绝依赖集合或版本漂移。
POSIX当前仅完成[测试与运行说明准备](docs/POSIX_VALIDATION.md)：本机无可用Linux环境，
用户选择暂缓真实执行；Windows跳过Linux用例不计作POSIX验证成功。

## 第一步：独立的读取路径策略（Python 3.9）

`path_policy.py` 只依赖标准库，模块本身不依赖模型或 Agent 框架。

```python
from dataclasses import asdict
from path_policy import PathPolicy

policy = PathPolicy("你的工作目录")  # 必须是已存在的目录
decision = policy.check_read("notes.txt")
print(asdict(decision))
```

相对路径固定相对于工作目录；绝对路径也必须落在该目录内。
解析符号链接后，目标仍须位于工作目录内，且是已存在的普通文件。
请求路径和真实路径的任意组件若为 `.env`、`.env.*` 或 `.ssh`，
均拒绝访问（保守地忽略大小写）。这只是按名称保护，不识别文件内容中的秘密。
`.env.example` 也拒绝；第一版不提供示例文件豁免。

使用本机 `pathlib.Path` 语义，不把路径整体转换为小写，不删除空字节，不做 URL 解码。
空字符串、空字节及非字符串/本机 Path 输入明确拒绝。
Windows 只支持本地盘符绝对路径和普通相对路径；拒绝 `C:file`、根相对路径、UNC、
设备路径、备用数据流、保留名称，以及带尾随点/空格或非法字符的组件。
工作目录应配置为可信的本地目录。POSIX 使用本机路径语义，尚未在 POSIX 主机验证。
符号链接及 Windows 目录联接依赖 `resolve()` 解析。已验证本机目录联接的六类静态场景；
文件/目录符号链接仍因权限不足未实际验证，范围见 [Windows链接验证](docs/WINDOWS_LINKS.md)。

结果包含 `allowed`、`reason_code`、`reason`，原因码为：

| 原因码 | 含义 |
| --- | --- |
| ALLOWED | 允许读取 |
| SENSITIVE_PATH | 敏感路径 |
| OUTSIDE_WORKSPACE | 超出工作目录 |
| NOT_FOUND | 路径不存在 |
| NOT_FILE | 目标不是普通文件 |
| INVALID_PATH | 路径无效或无法解析、访问 |

在本目录运行测试：

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest discover -v
```

测试只使用临时目录和合成文件；无法创建符号链接时，相应用例会明确跳过。

**限制：这只是路径策略检查，不能单独替代沙箱。** 检查与实际读取之间存在
时间窗口，文件或符号链接可能被替换；即使返回允许，也不能保证解决此竞态。
它也不隔离进程、网络、硬链接或其他文件访问入口。

## 第二步 A：最小受控文本读取

`ControlledReader(workspace, audit=JsonlAudit(log_path), max_bytes=65536).read_text(path)` 先执行路径检查，
拒绝时不会打开文件；允许后按固定工作目录读取。返回 `ReadResult`：
`ok` 表示整个读取成功，`reason_code`、`reason` 说明结果，`content` 仅成功时提供，
`request_id` 用于关联审计记录。

默认上限 64 KiB，按字节计；最多读取上限加一个字节以检测超限，不返回超限文件的部分内容。
只接受严格 UTF-8 且不含空字节的内容，保留原始换行；空文件允许。
不依赖扩展名判断类型，也不提供 PDF、Office、压缩包或图片解析。
这是有限的文本格式约束，并非完整二进制文件识别或内容秘密检测。

新增结果码：`READ_OK`、`TOO_LARGE`、`UNSUPPORTED_CONTENT`、`INVALID_ENCODING`、`READ_ERROR`、`EXECUTOR_ERROR`；
路径拒绝时沿用路径策略原因码。读取失败不暴露底层异常细节，不返回部分内容。

运行临时合成文件演示：

```powershell
.\.venv\Scripts\python.exe -X utf8 demo_read.py
```

它没有原子检查/打开或读取超时机制；仅限制读取字节数，不能消除文件替换竞态
或保证 I/O 耗时上限。请勿将它视为沙箱。

## 第二步 B：JSONL 审计

```python
from audit import JsonlAudit
from controlled_read import ControlledReader

# 两个目录均由部署者准备；日志放在可读取工作目录之外。
reader = ControlledReader("你的工作目录", audit=JsonlAudit("日志目录/read.jsonl"))
result = reader.read_text("notes.txt")
print(result.ok, result.reason_code, result.request_id)
```

审计为必填配置，没有静默关闭审计的模式。工作目录、日志路径和进程配置均由可信调用方提供，
不能由不可信工具参数修改。日志父目录必须已存在；日志文件以追加方式创建或写入。

每行是一个 JSON 对象，只记录固定字段：`schema_version`、UTC 时间、`request_id`、
`tool`、`event`、`allowed`、`reason_code`、`policy_version`、`elapsed_ms`。
不写文件内容、请求路径、原始参数或底层异常文本；按请求标识追踪，不提供目标路径复原。
当前 `guardrail-local-provider-v6` 是人工维护的策略语义版本，不替代 Git 提交号。

- `decision`：读取前记录路径判定；拒绝请求到此结束。
- `result`：路径允许后，记录读取、大小/编码检查的最终结果。
  此事件的 `allowed` 表示是否允许返回内容，不能将其当作路径判定。
- `elapsed_ms`：从请求进入到构造该事件前的单调时钟累计时间。
  result 耗时包含前置审计及读取，但不包含本条日志写入，不是完整调用延迟或超时控制。

日志打开、写入、刷新或关闭出现 `OSError` 时返回 `AUDIT_ERROR`：
读取前失败则不打开目标；读取后失败则不返回内容，但文件可能已被读入进程内存。
该错误可通过返回值及 request_id 交给上层处理；同一日志不可写时无法保证留下故障记录。
其他编程异常继续抛出，不会被全部吞掉或自动放行。

限制：同一个 JsonlAudit 实例提供线程内写入锁；不保证多个实例/进程的并发安全。
使用 flush，没有 fsync、事务、轮转、防篡改或崩溃恢复保证，失败可能留下不完整行。
只有 decision 没有 result 的请求表示未完成，不能推断其读取或返回成功。
日志必须受操作系统权限保护；目录外配置检查不能抵御日志位置替换或硬链接别名。

## 第三步：受控目录搜索

```python
from controlled_search import ControlledSearcher

result = ControlledSearcher(reader).search("要找的字面文本")
for match in result.matches:
    print(match.path, match.line_number, match.text)
```

只搜索 reader 已配置的整个工作目录，大小写敏感的字面子串匹配，不执行正则或 shell。
查询须非空、无空字节且至多1024 UTF-8字节。进入目录前检查目录策略；
每个普通文件交给已有受控读取入口。敏感文件不打开，敏感目录不进入。
静态符号链接和 Windows reparse point（含目录联接）默认跳过；这依赖 lstat，不能消除替换竞态。

默认限制：子目录深度3层（0仅搜索根目录文件）、检查100个文件、遍历500个条目、
返回100条匹配、匹配记录 JSON 字节和至多16 KiB；每文件仍受 reader 的64 KiB默认限制。
输出字节限制包含各记录的路径/行号/文本，不包含外层响应、数组分隔符和元数据，
不是整个传输响应的精确字节上限。不截断单条匹配行，超限就停止搜索并标记 truncated。
目录流式枚举，不保证顺序；受限结果集合可能随文件系统枚举顺序变化。
采用迭代遍历，每次只打开一个目录枚举句柄；待处理目录数受全局条目预算约束。
较大的深度配置不会增加 Python 递归调用层数，但不保证操作系统支持任意深度或路径长度。

返回相对路径、从1开始的行号、整条匹配行及 files_checked、skipped、truncated。
SEARCH_OK 表示在本次规则下完成；SEARCH_PARTIAL 表示跳过目标或达到限制，
ok=True 不代表扫描了所有文件。找不到匹配也可以成功。
编码错误、过大文件和策略拒绝文件跳过；遍历 I/O 故障或逐文件审计故障使整个搜索失败，
清空已收集的匹配。搜索前/结果审计失败也不会返回匹配。

搜索总览日志 tool 为 search_text；文件日志仍为 read_text，并有独立 request_id，
当前未提供父子请求关联。日志不包含查询、返回行或文件名；敏感目录及链接跳过只反映在返回计数中。

```powershell
.\.venv\Scripts\python.exe -X utf8 demo_search.py
```

演示仅用临时合成文件。已验证正常结果保留、敏感 marker 不进入工具结果；
不能检测正常文件本身包含的秘密、硬链接别名或所有文件系统别名。
真实符号链接测试在本机因权限不足跳过；目录联接已有六类静态读/搜/清理验证，
仍不是沙箱或竞态安全遍历，也不代表覆盖所有reparse类型。

## 第四步：命令纯判定与会话风险

CommandPolicy.check(argv) 仅允许精确组合：`git status --short`、`git diff --stat`、
`python --version`；其他组合拒绝。只作判定，没有命令执行器。
PowerShell/cmd/Bash 原始字符串全部 UNSUPPORTED_SHELL，不依靠正则宣称通用 shell 安全。
安全但未列出的 `git log -1` 也会拒绝，离线评测保留这个误拒对照。

PolicyEngine.evaluate(ToolRequest(...)) 提供统一判定与审计。
支持 read_text 的单个 path 参数、search_text 的 query/root 参数、command 的单个 argv 参数和始终拒绝的 shell；
未知工具/多余参数拒绝，必须提供可信 session_id。
SessionRisk 默认阈值3、固定起点窗口60秒、最多1000活跃会话；正常调用打断连续计数，
过期惰性清理，同实例线程安全，无多进程共享。评测配置使用10秒窗口与可控时钟。
风险只增加告警字段，保留基础拒绝原因，没有额外封禁/冷却。
跨会话、良性打断和窗口过期可以规避识别，不能据告警触发声称新增拦截。

```powershell
.\.venv\Scripts\python.exe -X utf8 demo_policy.py
```

## 框架集成与离线评测

固定来源、Python要求、许可证、准备和真实测试入口见 [docs/INTEGRATION.md](docs/INTEGRATION.md)。
基础Python3.9环境不安装框架依赖；集成独立使用 .integration-venv / Python3.12。
新调用方使用 build_deerflow_toolset / build_openharness_toolset，返回包含 guardrail_read、
guardrail_search 的工具列表及对应的中间件/权限检查器。原 build_*_components 保留读取专用返回形式。
guardrail_search 接受 query/root，root 必须指向配置的工作目录（通常传 `.`），
不能通过参数扩大范围或关闭限制。搜索逐目录、逐文件检查传入的原生权限；
原生拒绝或需要确认的目标不读取，跳过目标以 SEARCH_PARTIAL 和 skipped 提示。
只允许搜索工具但禁止读取工具时，搜索也不能读取文件内容。
OpenHarness 原生权限对 Windows 路径及同一路径的 `/` 表示均检查，拒绝/确认优先；执行路径不做转换。
DeerFlow身份来自注入运行上下文，不接收模型伪造的身份字段，逐项检查日志关联搜索请求号。
原生 read_file/grep/bash 等未改成受控实现，不在本适配器的允许范围。
真实中间件/执行器与固定消息工具循环测试不等于真实模型端到端。

在项目根目录按顺序运行：

```powershell
.\.venv\Scripts\python.exe -X utf8 -X faulthandler scripts/run_tests.py --output-dir evaluation/gateway_release
.\.venv\Scripts\python.exe -X utf8 -X faulthandler scripts/run_link_tests.py --output-dir evaluation/gateway_release
.\.integration-venv\Scripts\python.exe -X utf8 scripts/run_integration.py --output-dir evaluation/gateway_release
.\.local\gateway-repro\Scripts\python.exe -X utf8 scripts/run_gateway.py
.\.venv\Scripts\python.exe -X utf8 -X faulthandler scripts/run_evaluation.py --partition final --output-dir evaluation/gateway_release
.\.local\gateway-repro\Scripts\python.exe -X utf8 scripts/make_report.py --results-dir evaluation/gateway_release
```

开发分区另用 `--partition development`，结果不会覆盖最终分区文件。
Linux环境确认并建立独立posix_base平台锁后，可用 `--profile posix_base` 执行基础回归/离线评测，
结果写入posix_*文件。专用入口scripts/run_posix_tests.py在非Linux或缺锁时拒绝运行；
当前没有虚构Linux版本、依赖锁或通过率。完整步骤见POSIX_VALIDATION.md。
报告见 [EVALUATION.md](EVALUATION.md)，逐用例数据与测试证据在 evaluation/results/。
脚本保存源码/用例/配置摘要，报告拒绝混用不同源码版本的结果。
用例均为本仓库新写的合成数据，包含保守误拒和序列规避对照；不是独立盲测集或生产覆盖率。
无策略 baseline 是本地合成基线，不是任一框架原生基线。没有模型调用或命令执行费用。

当前架构见 [ARCHITECTURE.md](ARCHITECTURE.md)。examples/model.env.example 只有占位值；
资源限制与故障验收见 [验收矩阵](docs/ACCEPTANCE_MATRIX.md)，已验证与待验证的沙箱接入见 [Gateway路径映射方案](docs/GATEWAY_MAPPING.md)。
已有可信宿主有界读取接口见 [读取执行器](docs/READ_EXECUTOR.md)；远程provider尚未接入。
独立 [虚拟POSIX路径判定](docs/VIRTUAL_PATH_POLICY.md) 与 [上下文声明绑定](docs/SANDBOX_BINDING.md) 已用于可选本地provider桥。
[Windows真实LocalSandbox读搜接入](docs/LOCAL_PROVIDER.md) 已接入限定演示配置的真实Gateway；远程provider和OS沙箱隔离未验收。
用户已决定真实模型评测保留待办，模型上下文曝光/最终回答泄漏均为未测。
真实配置放被忽略的 .local 或环境变量；不复制上级历史资料，不自动提交或推送。
