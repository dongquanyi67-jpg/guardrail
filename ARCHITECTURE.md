# 当前架构与边界

这是新仓库的当前实现说明，不继承上级历史文档的完成状态或实验数字。

```mermaid
flowchart TD
  H[受限HTTP演示入口] --> G[原生Gateway认证/RBAC/HITL]
  G --> XG[配置式护栏与受控工具插件]
  XG --> LB[真实LocalSandbox读搜桥]
  LB --> C
  F[可信框架上下文] --> A[薄适配器：保留原生权限]
  A --> E[PolicyEngine：纯判定]
  E --> P[PathPolicy / CommandPolicy]
  E --> R[SessionRisk：仅告警]
  E --> L[JSONL审计]
  A --> C[ControlledReader：检查后有界读取]
  S[ControlledSearcher] --> C
  C --> P
  C --> L
  C --> X[ReadExecutor：可信host执行接口]
  S --> L
```

## 职责

- path_policy.py：本机路径语义、词法敏感名称、真实路径边界、文件/目录类型。
- virtual_path_policy.py：虚拟POSIX词法判定，已被可选LocalSandbox桥复用；自身不访问宿主文件系统，不代表实际挂载/沙箱校验。
- sandbox_binding.py：上下文/挂载版本声明绑定与复核，已被可选LocalSandbox桥复用；自身不提供认证或执行授权。
- deerflow_local_read.py / deerflow_local_search.py：可选真实LocalSandbox有界读搜桥，复用虚拟词法和声明绑定、实际映射、可信权限与活动实例查询；未注册到Gateway，不支持远程provider。
- controlled_read.py：拒绝不打开，UTF-8/空字节与字节上限，审计失败不返回内容。
- read_executor.py：可信host命名空间的有界读取契约，默认LocalReadExecutor；不承担虚拟路径映射或沙箱隔离。
- controlled_search.py：逐文件受控读取；流式、有限深度与输出；跳过链接和 reparse point；
  可注入可信access_guard，进入目录/读取文件前执行，并关联access_decision审计。
- search_policy.py：统一验证query与固定搜索root，不读取文件。
- command_policy.py：精确参数允许集合，无执行器，不支持任何原始 shell 字符串。
- session_risk.py：线程锁保护的单进程有界状态；固定起点窗口、良性打断、惰性清理。
- policy_engine.py：ToolRequest/ToolDecision，工具/参数明确映射，风险告警与审计。
- framework_adapters.py：映射已绑定的受控读取与搜索，逐目标保留原生限制，依赖延迟导入，不污染基础3.9环境。
- scripts/、evaluation/：版本指纹、基础与集成证据、合成评测和自动报告。
- gateway_demo/、gateway_tests/：原生应用的配置式脚本模型/工具/护栏插件、仅限制暴露面的ASGI边界，以及真实HTTP验收；不替换应用路由、认证或Agent工厂。
- tool_dispatch.py：框架无关的统一读/搜与命令纯判定入口，基础拒绝不调用工具，最终审计失败不返回内容。
- guardrail_cli.py：仅用临时合成数据展示完整流程，可输出JSON或导出到新目录，不提供外部命令执行。

## 判定与风险

基础策略决定 allowed 和 reason_code。连续敏感拒绝、越界拒绝、结构化命令拒绝、
不支持的 shell 请求计为探测事件。默认第3次触发告警，窗口60秒；非风险判定打断。
风险计数从第一个事件起算固定窗口，边界达到窗口即清除；不是滑动窗口。
达到阈值只增加 risk_detected/risk_triggered，保留基础判定与原因码。
没有封禁/冷却，也没有熔断放行。跨会话与良性打断可规避本识别器，公开保留这项局限。

同实例锁保证并发更新不丢失；最多1000活跃会话，扫描清理为 O(max_sessions)。
时钟/容量异常标记风险不可用；原基础拒绝保留，原基础允许在风险错误时拒绝。
时钟可注入，测试无需 sleep。会话键必须由可信宿主命名，建议包含租户/用户命名空间；
状态不跨进程或机器共享，不能用此单进程实现声称分布式保护。

## 安全保证范围

路径策略与操作系统沙箱是不同层。词法与真实路径检查不能阻止随后文件替换；
读取/遍历均未实现原子句柄校验，仍有 TOCTOU。也不识别硬链接别名和普通文件中的秘密。
命令参数允许只是静态判定，不解析 shell，不验证外部程序二进制、插件、配置或 Git 钩子，
更不能据此称任意命令可安全执行。本项目没有命令执行功能。
审计失败拒绝但不能保证在失效介质留下故障记录；flush 不等于断电持久化或防篡改。

框架原生授权、确认与沙箱必须保持；当前无模型集成开放受控读取与搜索示例，详见 docs/INTEGRATION.md。
本机目录联接六类静态场景已验证，文件/目录符号链接仍因权限缺失未验证；
POSIX行为和真实模型运行不列作成果。参见docs/WINDOWS_LINKS.md。
