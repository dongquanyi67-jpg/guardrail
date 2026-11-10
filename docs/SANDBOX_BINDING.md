# 沙箱上下文与虚拟目标声明绑定

模块sandbox_binding.py是独立、无I/O的契约准备，不执行认证、真实挂载解析或文件读取。
只使用宿主已认证并注入的声明；已用于可选 [真实LocalSandbox桥](LOCAL_PROVIDER.md)，尚未接入框架工具、远程provider或Gateway。

## 对象与调用

- SandboxContext：principal_id、session_id、sandbox_id、mapping_version，均为非空有效UTF-8文本，最长128字符且不含控制字符。
- MountDeclaration：上下文、mount_id、规范绝对virtual_root。只有可信宿主可构造，模型不能提交映射字典。
- BoundVirtualTarget：被检查的完整虚拟路径与挂载声明快照。不是宿主路径，也不包含远程执行客户端。
- SandboxBindingPolicy：不可变的挂载声明策略。bind核对四个上下文字段后，继续调用VirtualPathPolicy。
- BindingDecision：allowed、reason_code、reason与可选target；拒绝时target为None。

```python
from sandbox_binding import SandboxContext, MountDeclaration, SandboxBindingPolicy

# 这里只用合成标识演示；生产值必须来自可信宿主上下文。
context = SandboxContext("synthetic-user", "session-a", "sandbox-a", "map-v1")
mount = MountDeclaration(context, "workspace-mount", "/mnt/user-data/workspace")
policy = SandboxBindingPolicy(mount)
decision = policy.bind("/mnt/user-data/workspace/note.txt", context=context)
```

bind的上下文不匹配分别返回IDENTITY_MISMATCH、SESSION_MISMATCH、SANDBOX_MISMATCH、
MAPPING_VERSION_MISMATCH；缺失可信类型为INVALID_CONTEXT。路径不符返回虚拟路径策略原因码。
成功为BINDING_ALLOWED，仅说明注入声明一致且词法允许。

## 版本变化与复核

调用方必须从当前可信挂载注册表取得声明，并用它新建策略后执行recheck；不能从旧target恢复旧配置来证明仍有效。
旧目标的挂载ID、根、身份或映射版本与当前声明不一致，返回STALE_BINDING。
相同声明仍重新核对上下文与路径，缺失绑定为INVALID_BINDING。

数据类和策略冻结可防止普通意外赋值，不提供签名、防伪或访问控制。可信代码可以重新构造数据类，
因此BoundVirtualTarget不能作为执行授权令牌，也不能通过不可信序列化结果恢复后直接执行。
如果宿主错误地继续提供旧声明，本模块无法发现真实映射已经变化；实际挂载改变必须更新版本。
复核与执行并非原子操作，本模块不消除TOCTOU。

## 测试与接入缺口

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest -q test_sandbox_binding test_virtual_path_policy
```

合成测试覆盖四维上下文隔离、缺失上下文、敏感与越界路径、旧挂载/根/版本失效、复制目标复核、
配置错误、不可变赋值与无宿主路径解析/读取。它们是纯契约测试，不是实际跨用户沙箱隔离证明。

模块不写审计、不调用读取或授权接口，且未接入PolicyEngine；不得直接包装成模型可调用工具。
后续须绑定真实provider实例和当前映射快照，在同一执行命名空间校验真实目标与权限，保留原生确认，
再执行有界读/枚举并审计。所有真实Gateway验收仍待执行，见 [GATEWAY_MAPPING.md](GATEWAY_MAPPING.md)。
