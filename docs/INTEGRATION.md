# 无模型费用的框架集成

2026-11-10新增：已完成限定Windows演示配置的 [真实Gateway HTTP装配验证](GATEWAY_NO_MODEL.md)，17项独立HTTP测试通过；不是默认全API、Web前端或真实模型部署。

资源与故障证据见 [ACCEPTANCE_MATRIX.md](ACCEPTANCE_MATRIX.md)；
Gateway命名空间、执行位置与后续验收见 [GATEWAY_MAPPING.md](GATEWAY_MAPPING.md)（尚未实现）。
现有框架构造器继续使用默认本地实现；[有界读取接口](READ_EXECUTOR.md)尚未接入远程provider。
可选 [真实LocalSandbox读搜桥](LOCAL_PROVIDER.md)已单独验证；结果按框架18项、本地provider17项分组，不算Gateway部署。

## 已固定的上游

| 框架 | 官方源码及固定提交 | 声明版本 | Python | 许可证 |
| --- | --- | --- | --- | --- |
| DeerFlow | [bytedance/deer-flow](https://github.com/bytedance/deer-flow/tree/7bb92cea10bb45c63b97a2cb7ae9457a576dc75b) | 2.3.0-dev | >=3.12 | MIT |
| OpenHarness | [HKUDS/OpenHarness](https://github.com/HKUDS/OpenHarness/tree/9b2efd795c6aa09f88b0c257d269a9e518da6ae7) | 0.1.9 | >=3.10 | MIT |

依据为对应提交的 pyproject.toml、LICENSE、实际 provider/checker/执行器源码。
不是以同名其他 OpenHarness 项目替代，也不沿用历史行号。
元数据见 framework_versions.json。上游源码仅在被忽略的 .upstream 本地目录，不复制进发布代码。

## 准备与运行

P0收尾后，完整的干净环境安装、精确版本和命令以 [REPRODUCIBILITY.md](REPRODUCIBILITY.md) 为准。
runtime_versions.json固定Windows x64 CPython3.9.13/3.12.4；依赖锁包含pip引导版本，
scripts/check_environment.py核验完整包集合，不只检查Python最低版本。
下面保留接口说明与已有环境操作；从零准备请使用上述文档中的fetch固定commit步骤，避免浅克隆缺少目标提交。

基础模块只需现有 Python3.9 标准库。框架测试使用独立 .integration-venv（本机3.12.4），
不修改 .venv 或 Anaconda 全局包。依赖锁记录本次实际使用的包版本，不含模型配置或密钥。
测试通过源码路径导入真实框架模块，没有替换其权限类或伪造第三方模块。
锁仅覆盖本项目实际导入测试需要的依赖，不是两个完整应用的部署依赖清单。

```powershell
# 首次准备需要联网；路径和代理可通过参数调整。保持TLS验证，不修改全局Git代理。
powershell -NoProfile -File scripts/setup_integration.ps1
.\.integration-venv\Scripts\python.exe -X utf8 scripts/run_integration.py
```

setup 脚本拒绝改动已有脏上游目录，只检出清单中的固定提交。
脚本已通过 Windows PowerShell 语法检查；当前环境按等价命令完成准备，未从空环境整轮执行此脚本。
若系统禁止运行 ps1，不修改执行策略；可在 PowerShell 中按以下等价命令准备（已有上游目录不重复 clone）：

```powershell
& D:\Git\cmd\git.exe -c http.proxy=http://127.0.0.1:7897 -c http.version=HTTP/1.1 -c http.sslBackend=openssl clone --filter=blob:none --sparse https://github.com/bytedance/deer-flow.git .upstream/deer-flow
& D:\Git\cmd\git.exe -c http.proxy=http://127.0.0.1:7897 -c http.sslBackend=openssl -C .upstream/deer-flow checkout 7bb92cea10bb45c63b97a2cb7ae9457a576dc75b
& D:\Git\cmd\git.exe -c http.proxy=http://127.0.0.1:7897 -c http.sslBackend=openssl -C .upstream/deer-flow sparse-checkout set backend/packages/harness backend/packages/extension-api
& D:\Git\cmd\git.exe -c http.proxy=http://127.0.0.1:7897 -c http.version=HTTP/1.1 -c http.sslBackend=openssl clone https://github.com/HKUDS/OpenHarness.git .upstream/openharness
& D:\Git\cmd\git.exe -C .upstream/openharness checkout 9b2efd795c6aa09f88b0c257d269a9e518da6ae7
& E:\Anaconda\python.exe -m venv .integration-venv
.\.integration-venv\Scripts\python.exe -m pip install --proxy http://127.0.0.1:7897 -r requirements-integration.lock.txt
```

run_integration 校验提交和上游工作树；缺少依赖/源码视为失败，不伪装为跳过。
当前受限执行中的 Python3.12 临时目录创建曾报 WinError5，已通过显式获准的集成测试重跑。
测试只操作临时合成文件，不包括为符号链接测试提升权限或修改系统设置。

## 接入接口

framework_adapters.py 的 build_deerflow_toolset 返回 guardrail_read、guardrail_search 工具列表及真实
GuardrailMiddleware。将它们一起装入调用链，并保留原生 authorization/审批/沙箱及已有其他中间件。
build_deerflow_components 保留原读取专用返回形式。
若原有 guardrails provider 已启用，必须通过 native_providers 传入，保留其拒绝；不能无说明替换。
工具对象身份必须匹配，不因名字相同就信任另一个工具。缺失可信 thread_id 拒绝。
GuardrailRequest 的 user_id 传给框架无关请求，不接受工具参数提供的会话/身份覆盖。
同步与异步接口均可用，异步本地审计放在工作线程，但不提供线程取消/硬超时。

build_openharness_toolset 返回两个真实 BaseTool 子类实例列表和包装真实 PermissionChecker 的适配器。
build_openharness_components 保留原读取专用返回形式。
注册工具后将包装器交给当前会话的 QueryContext/QueryEngine；本项目测试实际调用上游 _execute_tool_call。
必须传入原生 checker，不重新创建更宽松的权限配置。原生硬拒绝保留，确认要求保留，
本地策略拒绝不允许通过人工确认分支绕过。session_id/principal_id 来自可信宿主上下文，
不能从模型参数推断；每个可信会话一个包装器。

两个适配器当前支持 guardrail_read、guardrail_search；原生 read_file/grep/bash、写入、网络、MCP等全部不在
本适配器允许范围。命令仍只做独立纯判定，不声称框架内所有工具已完成适配。
受控读取会在 provider 判定后再次检查并审计，框架策略请求号与工具请求号目前独立。

### 搜索参数与逐目标权限

```python
from framework_adapters import build_deerflow_toolset, build_openharness_toolset

# native_providers 必须包含现有需要逐路径执行的权限provider，不能为接入而省略。
tools, middleware = build_deerflow_toolset(workspace, audit_path, native_providers=existing_providers)
# 上述tools加入真实agent工具列表，middleware加入保留原生安全机制的链。

tools, checker = build_openharness_toolset(workspace, audit_path, native_checker, trusted_session_id)
# 上述tools逐个注册到registry，checker传给对应会话的QueryContext/QueryEngine。

# 两边的搜索工具入参相同：{"query": "marker", "root": "."}
```

当前只搜索配置的整个工作目录，支持 `.` 或指向同一目录的本机路径，其他目录明确拒绝。
query仍为不超过1024 UTF-8字节的非空字面文本。深度/文件数/输出限制来自受控执行器，不能由模型覆盖。
OpenHarness的权限接口只传路径/命令，不传query；因此先检查search_scope，执行入口再检查原始root和query。
不把先前路径规范化当作原始参数合法的证明。

每个子目录按 guardrail_search 检查，每个实际文件按 guardrail_read 检查，然后才进入受控读取。
需要人工确认的单项不弹出隐式自动批准，本次直接跳过；原生搜索入口的确认语义仍保留。
这意味着“允许搜索工具但拒绝读取工具”不会成为内容读取通道。
逐目标拒绝或确认记为NATIVE_DENIED/NATIVE_CONFIRMATION_REQUIRED，返回SEARCH_PARTIAL与skipped计数。
审计只写原因码，不写目标路径、查询或匹配内容；access_decision事件关联该次搜索request_id。

DeerFlow通过注入的ToolRuntime读取可信身份/会话信息，再用固定版本中间件的请求构造逻辑
生成逐目标权限请求；不会把runtime或身份字段暴露为模型可填参数。此处依赖固定版本私有构造接口，升级需重测。
必须把所有需要逐目标执行的既有provider传给native_providers；独立authorization层不会被自动发现或复制。
本轮验证了实际内置AllowlistProvider的读取拒绝及合成路径规则provider的身份传递，
未声称已经验证所有企业授权provider或完整Gateway装配。

固定OpenHarness版本的部分内置glob使用 `/`，Windows执行器可能提供 `\` 路径。
包装器保留本机形式检查，并补充同一路径的as_posix表示，任一硬拒绝优先，确认要求不降级。
这只用于策略匹配，不改写执行路径、不整体小写、不URL解码。

## 已验证与未验证

- 真实 DeerFlow 同步/异步中间件允许与拒绝；拒绝不执行 handler；原有 provider 拒绝不被覆盖。
- provider 异常 fail-closed；LangGraph GraphBubbleUp 控制信号继续传播。
- 真正 create_agent 工具循环使用固定消息模型，实际调用受控工具；无模型网络请求。
- 真实 OpenHarness 工具执行入口调用包装 checker 和受控工具；原生确认/拒绝保留。
- 支持范围内路径判定的适配器一致性单独测试，不能等同于全应用兼容。
- 真实同步/异步DeerFlow搜索工具循环与OpenHarness搜索执行入口，正常结果保留，敏感及原生拒绝目标不读取。
- 越界根目录、非法查询、多余参数和工具对象冒用拒绝；逐项确认和审计失败不泄漏匹配内容。

已启动真实DeerFlow Gateway并通过受限演示入口进行HTTP验收；没有启动Web前端或用真实模型调用OpenHarness CLI。
固定消息模型用于触发工具循环，不代表真实模型端到端成功或模型抗攻击能力。
独立集成使用临时本地目录；Gateway套件另验证真实LocalSandbox的/mnt虚拟路径、用户/线程目录和本地provider映射，不代表远程容器路径。
生产部署必须把执行入口置于原有沙箱/身份边界内；不能将此宿主读取示例注入框架来绕过沙箱。
真实模型、远程/容器执行端和生产默认API面验证仍待办；当前可复现范围与命令见GATEWAY_NO_MODEL.md。
