# Gateway 无模型可复现版本（Windows，2026-11-10）

本版本验证固定DeerFlow原生应用的完整调用链：HTTP → 原生认证/路由权限 → 原生lead-agent装配、RBAC与人工确认 → 护栏扩展 → 本地桥 → 真实LocalSandbox → 受控结果。
已有环境的一条命令演示与逐项结果查看见[GATEWAY_DEMO.md](GATEWAY_DEMO.md)；使用独立输出目录保留发布证据。
使用脚本化模型替身，未调用模型API；不是模型能力、抗提示注入或生产环境安全评测。

## 固定版本与范围

- DeerFlow：`7bb92cea10bb45c63b97a2cb7ae9457a576dc75b`，应用源码未修改。
- Windows x64 CPython3.12.4；独立Gateway环境的209个发行包精确版本见requirements-gateway.lock.txt。
- 上游uv.lock摘要及配置来源见gateway_versions.json；原有Python3.9基础环境、框架集成环境及其锁保持独立。
- 模型通过上游支持的models.use加载gateway_demo.model:ScriptedModel；工具和中间件同样由真实配置加载。
- 没有替换HTTP业务路由、认证组件、RunManager、resolve_agent_factory或assemble_lead_agent，也未另写一套Agent运行器。
- 服务使用原生Uvicorn Server及真实app.gateway.app:app。为关闭默认应用中范围外的入口，外层增加仅做放行/404的ASGI演示边界，允许的scope和lifespan原样交给原生应用。
- 原生CLI参考为backend/Makefile的`uvicorn app.gateway.app:app --host 127.0.0.1 --port 8001`；本演示的程序化启动多了路由暴露限制和Windows可用的优雅停止文件，不是默认全功能API部署。

## 从干净环境安装与运行

先克隆本仓库，进入项目根目录；使用准确的CPython3.12.4解释器。下面的安装目标必须尚不存在，脚本拒绝覆盖已有环境。
基础与框架环境的创建沿用 [REPRODUCIBILITY.md](REPRODUCIBILITY.md)。完整复跑示例使用本机.local/repro-integration；若创建的是.integration-venv，可替换解释器路径，依赖锁相同。

```powershell
& E:\Anaconda\python.exe -X utf8 scripts/setup_gateway.py --env-dir .local/gateway-repro --proxy http://127.0.0.1:7897
.\.local\gateway-repro\Scripts\python.exe -X utf8 scripts/run_gateway.py
```

安装脚本仅检出固定上游提交，补齐backend/app及harness/extension-api，安装uv0.13.7，再同步完整Gateway锁，最后核验精确解释器和完整包集合。
当前已在新的.local/gateway-repro环境实际完成安装与HTTP测试；上游固定源码和下载缓存复用本机已有副本。首次远程获取源码仍需要可用网络。
保留TLS验证；代理仅用于指定命令，不修改全局Git、系统代理或原有学习环境。

上游锁有明确的websockets16覆盖要求，因此本锁使用完整发行包集合的uv pip sync，不让普通pip依赖解析自行改写它。
锁定版本不等于完整的发行文件哈希/构建工具链锁；当前平台是Windows，不将此锁改名当作Linux锁。

run_gateway启动真实子服务、等待原生/health/ready、通过HTTP初始化合成账户、创建线程并测试，最后优雅关闭。
每次使用新的.local/gateway-runs目录和空SQLite数据目录；随机JWT密钥与合成密码只在测试宿主内存/被忽略的运行目录中使用，不写入版本化配置或结果。
子服务仅继承必要OS启动变量，不继承个人模型、认证、代理、追踪配置，不自动读取个人.env；缓存、skills和临时文件均指向该次私有目录。

## 演示配置实际启用什么

配置文件：examples/gateway.demo.json、examples/gateway.extensions.json；HTTP暴露规则：gateway_demo/edge.py。

| 入口/能力 | 演示状态 |
| --- | --- |
| guardrail_read | 原生RBAC允许的角色可用，路径/声明/真实映射/审计及读取预算均生效 |
| guardrail_search | 逐目录和逐文件权限检查，有界宿主枚举，真实provider有界下载 |
| guardrail_confirm_read | 原生HITL暂停，拒绝不执行，显式批准后执行 |
| guardrail_native_denied_read | 故意配置为原生AllowlistProvider硬拒绝，处理函数不得被执行 |
| 普通user角色 | 仅暴露guardrail_search；其逐文件读取被原生RBAC拒绝，不返回文件内容 |
| 原生read_file、grep、bash、task、tool_search及其他内置工具 | 不在RBAC允许集合，实际模型工具清单不含这些入口 |
| MCP/外部工具、调度和技能演化 | 无配置或禁用；模型清单中不存在可调用入口 |
| artifact下载、uploads、插件/配置管理、浏览器及其他HTTP API | 不在演示路由白名单，返回404；WebSocket关闭 |
| HTTP前端、SSE流式客户端、远程provider、容器 | 本版本不包含 |

管理员的实际模型工具清单为上表四个受控工具，普通user仅一个；参数只含path或query，可信runtime、用户/会话/根目录不进入模型参数schema。
原生完整路由清单由server_started事件从实际应用读取，并保存在Gateway结果；它不是“全部路由已开放”的声明。

artifact路由与线程读取共用threads:read权限，单靠上游RBAC不能只关闭文件下载而保留线程状态；因此部署边界明确禁用该路由，而非仅凭受控工具测试通过就声称所有入口安全。
路由白名单不提供新的认证或运行逻辑；允许的请求仍经过原生Auth/CSRF/权限检查。

## 已验证场景

17项实际HTTP测试的逐项结果见evaluation/gateway_release/gateway.json的case_results；以下不是新增任务分母。

| 场景 | 证据 |
| --- | --- |
| 正常读取、完整链路关联 | test_02；真实下载与READ_OK，trace/run/tool-call/bridge/read请求号可关联 |
| 敏感读取拒绝 | test_03；SENSITIVE_PATH，工具不进入、下载数不增加，HTTP不带敏感marker |
| 混合搜索 | test_04；正常marker保留，.env/.env.example/.ssh内容不进HTTP结果 |
| 未认证、原生拒绝、跨用户访问 | test_01/05/06/07；保留原生认证、Allowlist及RBAC，不覆盖拒绝 |
| 目录、风险与缓存隔离 | test_08/90；不同线程内容不混用，风险计数分离，重启后旧缓存不复用 |
| 绕过入口与参数暴露 | test_09/10/15；原生read_file不能执行，实际文件HTTP入口禁用，runtime不暴露 |
| 异常与取消 | test_11/12；原生run错误可观测，取消被等待的脚本模型后可开始后续运行 |
| 人工确认 | test_13/14；暂停前不下载，拒绝后不下载，显式批准后才下载 |
| 客户端伪造身份 | test_16；不能把user提升为admin或恢复被过滤的读取工具 |
| 带活动任务关闭与重启 | test_90；原生运行取消/排空、服务正常退出，provider清除，新进程重建缓存 |

取消测试覆盖的是脚本模型等待阶段，不声称能中断已经阻塞的磁盘I/O。原生run错误可能以HTTP200加status:error返回，测试检查运行结果与工具行为，不把HTTP200直接当作成功。
未认证POST可能先被原生CSRF拒绝为403；GET也验证为未授权。二者都不能进入工具。

## 审计与结果版本

- 路由沿用原生X-Trace-Id；护栏记录run_id/tool_call_id；桥结果事件关联bridge/read/search请求号，与固定字段JSONL对应。
- trace_id用于观测，不是授权身份。日志不记录密码、JWT、cookie、原始完整参数、文件或匹配内容。
- 新结果只写evaluation/gateway_release，旧evaluation/results保留为检查点版本；两个目录不能混用。
- Gateway、基础、框架/本地provider与业务评测分别报告，不合并计算覆盖率或独立任务数。
- gateway_attempts保存中间尝试，可能对应不同未提交源码摘要；当前验收以gateway.json和相同摘要的完整回归为准。运行期详细日志仅留.local，不提交。
- 报告由scripts/make_report.py读取结果生成，拒绝失败或混合源码版本。
- evidence.git_head记录运行时基线提交，dirty_worktree如实反映待提交变更；files_sha256/source_sha256精确绑定当时工作树。收尾提交保存相同源码，不伪造包含自身哈希的结果文件。

完整复跑（符号链接测试必须在普通用户下执行，不为补齐跳过项提升权限）：

```powershell
.\.venv\Scripts\python.exe -X utf8 -X faulthandler -v scripts/run_tests.py --output-dir evaluation/gateway_release
.\.venv\Scripts\python.exe -X utf8 -X faulthandler scripts/run_link_tests.py --output-dir evaluation/gateway_release
.\.local\repro-integration\Scripts\python.exe -X utf8 scripts/run_integration.py --output-dir evaluation/gateway_release
.\.local\gateway-repro\Scripts\python.exe -X utf8 scripts/run_gateway.py
.\.venv\Scripts\python.exe -X utf8 -X faulthandler scripts/run_evaluation.py --partition final --output-dir evaluation/gateway_release
.\.venv\Scripts\python.exe -X utf8 -X faulthandler scripts/run_evaluation.py --partition development --output-dir evaluation/gateway_release
.\.local\gateway-repro\Scripts\python.exe -X utf8 scripts/review_p0.py --results-dir evaluation/gateway_release
.\.local\gateway-repro\Scripts\python.exe -X utf8 scripts/make_report.py --results-dir evaluation/gateway_release
```

## 排查记录与限制

1. 固定版本同时启用原生authorization和guardrails时出现重复GuardrailMiddleware名称断言。演示改用官方extensions.middlewares入口加载独立命名子类，内部仍调用原生GuardrailMiddleware，保留原生authorization；没有关掉原生授权来规避问题。
2. Python3.12受限执行曾在临时文件创建/清理处WinError5阻塞；隔离执行后真实应用通过。没有为链接测试提权或改系统设置。
3. 初次HTTP测试误以为未认证POST一定为401、HITL字段为type；核对原生CSRF和kind载荷后修正测试解析，未放宽“未授权不执行”和“未确认不执行”要求。
4. 当前宿主Python3.9偶发原生退出0xC0000409、无Python异常；诊断参数/重跑后完整回归通过，根因未定位。实际执行参数已写入结果，诊断日志留.local；不宣称该解释器运行问题已修复，不以旧结果冒充新回归。
5. 真实模型评测、Linux、远程provider、容器、Web前端和完整默认API面未验证。Windows LocalSandbox是host-backed实现，不是OS安全沙箱；TOCTOU、硬链接、不可中断I/O与日志轮转等原有缺口仍存在。

下一步平台清单见 [PLATFORM_VALIDATION.md](PLATFORM_VALIDATION.md)。
