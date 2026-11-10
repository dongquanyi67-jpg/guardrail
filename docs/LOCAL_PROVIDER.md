# Windows真实LocalSandbox读搜接入

范围：固定DeerFlow commit `7bb92cea10bb45c63b97a2cb7ae9457a576dc75b` 的真实LocalSandbox/LocalSandboxProvider。
已在Windows独立Python3.12.4环境、临时合成目录中测试；不是Gateway、远程容器或操作系统沙箱隔离验收。
既有框架工具构造器保持不变；独立 [Gateway演示配置](GATEWAY_NO_MODEL.md)已通过官方插件入口注册受控工具并复用本地桥。

## 实现

- `deerflow_local_read.py`：DeerFlowLocalReader要求真实LocalSandbox对象、可信MountDeclaration、实际host根、日志、原生权限回调和活动实例查询；缺少回调拒绝构造。
- 只接受与声明完全匹配的显式挂载。使用固定上游实际映射解析器；不按字符串前缀直接替换后打开文件，不接受未匹配路径或命中其他子挂载的目标。
- 虚拟路径和上下文检查之后，将绑定目标与实际解析的host路径一起交给native_guard。回调必须保留现有拒绝和确认语义；返回拒绝/确认时不下载。
- ControlledReader继续检查真实目标是否为根内普通文件、真实敏感目标，并执行前后审计、UTF-8、空字节与字节上限检查。
- 实际内容来自LocalSandbox.download_file(max_bytes=...)，不调用无界read_file、不回退host open。SDK自带一字节探测，桥接层传max_bytes而非max_bytes+1，实际read最多为读取预算+1字节。
- 下载前后再次检查活动实例对象、挂载快照、挂载根及目标；已检测的失效返回EXECUTOR_ERROR，不返回内容。SDK EFBIG映射为TOO_LARGE，无部分前缀返回。
- `deerflow_local_search.py`：DeerFlowLocalSearcher在同一真实host挂载上复用ControlledSearcher有界枚举，每个目录经directory_guard、每个文件经native_guard，文件内容仍走真实download_file。
- 不调用原生glob/grep来代替本项目遍历预算。原生拒绝或确认的单项跳过；已检测的实例/映射失效使整次搜索失败并清空匹配。
- 搜索预算在构造时配置，调用只提供查询与可信上下文/当前声明；不从模型参数覆盖限制。

## 接口示意

以下变量必须由可信宿主创建，回调不是模型可填参数：

```python
from deerflow_local_read import DeerFlowLocalReader
from deerflow_local_search import DeerFlowLocalSearcher

reader = DeerFlowLocalReader(
    actual_local_sandbox, current_mount, actual_host_root,
    audit=audit,
    native_guard=check_existing_file_permissions,  # (bound_target, host_path) -> PathDecision
    sandbox_lookup=lookup_active_authenticated_sandbox,  # (SandboxContext) -> active object or None
)
result = reader.read_text(virtual_path, context=trusted_context, current_mount=current_mount)

searcher = DeerFlowLocalSearcher(reader, directory_guard=check_existing_directory_permissions)
search_result = searcher.search("marker", context=trusted_context, current_mount=current_mount)
```

宿主须负责确认真实用户、会话与provider归属，并在映射更新时发布新声明。活动查询必须查询当前实例，不能始终返回旧对象。
桥内部不自动调用acquire，不从模型输入选择provider或宿主根，也不代替Gateway的authorization/审批链。

读取响应含外层request_id与read_request_id；搜索响应含外层request_id与search_request_id。
外层和内层各自的decision/result审计由对应请求号关联；没有把这些标识伪称为新增JSONL父子字段。
结果审计失败清空内容。日志仍不写原始路径、身份、查询、文件或匹配内容。

## 固定provider的生命周期观察

实测真实LocalSandboxProvider.acquire/get/LRU/reset，配置与skills投影准备被隔离到合成配置；未加载个人配置或真实skills目录。

- acquire以(user_id, thread_id)生成不同实例与映射；真实Paths在临时根创建线程目录。
- get(id)会提升LRU顺序；知道ID不等于通过身份授权，不能直接信任模型提供的ID。
- 固定LocalSandboxProvider未覆盖基类get_scoped，返回None；不得据此伪称已验证原生身份授权。
- release保留本地缓存以便复用，不是撤权；reset清空注册表。本桥活动查询发现旧对象已不在注册表时拒绝读取。
- provider缓存更换、映射根或列表改变后，应重建读取桥；旧桥不静默跟随新配置。

真实上游原始方法是实际运行对象；仅配置/skills准备和故障/权限回调用合成输入控制。
原生权限回调的合成测试不等于完整Gateway授权链验证；现有18项框架测试继续单列。

## 证据与复跑

```powershell
.\.local\repro-integration\Scripts\python.exe -X utf8 scripts/run_integration.py
```

当前集成35项：原有框架18项、本地provider17项，均通过；机器分组在evaluation/results/integration.json的test_groups。
覆盖正常读搜、敏感/越界/身份拒绝、真实下载上限、实际目标传入权限回调、确认要求、子挂载遮蔽、前后审计失败、
映射变化窗口、搜索预算、已有匹配后失效清空、真实缓存LRU与reset，以及日志不含内容/路径。
额外探测字节的实际read大小也通过跟踪真实文件流验证。

## 仍未解决

LocalSandbox是host-backed实现，本桥不是OS权限隔离。文件真实路径检查与下载仍可能存在TOCTOU；
挂载/实例快照复核只能检测部分变化，不提供原子租约或可中断超时。普通内容中的秘密、硬链接和日志轮转仍在已知限制内。
独立Gateway演示已验证实际路由、原生RBAC和HITL确认，详见GATEWAY_NO_MODEL.md；没有测试真实Linux、远程provider、容器内路径或生产默认API面，也没有模型API调用。
远程provider不能通过伪装host复用此桥；其有界读与枚举接口须分别核验。
