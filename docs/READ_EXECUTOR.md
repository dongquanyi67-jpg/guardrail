# 有界读取执行接口

当前能力：可信宿主执行器接口与默认本地实现，兼容Python3.9。
不是沙箱provider实现，也不接受虚拟沙箱命名空间。

## 调用链与契约

ControlledReader依次执行路径检查、前置审计、ReadExecutor.read_prefix、内容校验、结果审计。
原有构造方式不变，executor不传时使用LocalReadExecutor。搜索复用同一个读取器。

接口位于read_executor.py：`read_prefix(path: Path, *, limit: int) -> bytes`，并声明namespace。

- 配置来自可信开发者，namespace当前必须为host；模型不能选择执行器。此字段是兼容性声明，不是隔离证明。
- path使用策略相同语义的本机绝对路径，不URL解码、整体小写或转换为虚拟路径。
- limit等于max_bytes+1。执行器须在实际读取端执行预算，返回至多limit字节；I/O失败抛OSError。
- LocalReadExecutor使用二进制单次有界read，with关闭文件；不启动进程，不先读完整文件再截断。
- 返回max_bytes+1字节为TOO_LARGE；超过limit或非bytes为EXECUTOR_ERROR，不返回内容。
- OSError为READ_ERROR，不回退默认执行器；原有审计、UTF-8和空字节规则保留。未预期的编程错误继续传播。
- ReadLimitExceeded表示实际读取端检测到超限，返回TOO_LARGE；ReadTargetInvalidated表示已检测的实例/目标失效，返回EXECUTOR_ERROR，搜索停止并清空匹配。
- 搜索中的EXECUTOR_ERROR停止整个搜索并清空已有匹配；普通文件I/O/内容错误仍可跳过。

自定义执行器属于可信代码。返回长度检查不能阻止错误执行器提前分配内存、读取其他文件或谎称EOF；
接口不提供不可绕过的权限边界、硬超时或TOCTOU防护，仍需实际沙箱。

## 使用与验证

```python
from audit import JsonlAudit
from controlled_read import ControlledReader
from read_executor import LocalReadExecutor

# workspace与audit_path由可信宿主设置，审计路径在工作目录之外。
reader = ControlledReader(workspace, audit=JsonlAudit(audit_path), executor=LocalReadExecutor())
result = reader.read_text("note.txt")
```

框架构造器继续使用默认本地实现，没有开放模型侧执行器参数。

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest -q test_read_executor test_controlled_read test_audit test_controlled_search test_cli
```

test_read_executor覆盖真实前缀读取与句柄关闭、注入路径/预算、拒绝和审计前置、I/O失败无回退、
错误返回与失败审计、非host配置拒绝、搜索复用及中途契约失败清空匹配。
注入与故障模拟不算作远程沙箱或Gateway验证。

## 远程接入缺口

不能将远程provider标记host来跳过命名空间差异。仍需独立虚拟路径策略、可信映射及沙箱身份绑定，
在实际执行端检查真实目标和预算；搜索还需有界枚举接口。要求见 [GATEWAY_MAPPING.md](GATEWAY_MAPPING.md)。
当前不实现未经验证的路径转换或远程回退。
真实host-backed LocalSandbox已通过专用桥使用此契约，实际虚拟映射与权限复核发生在桥内，见 [LOCAL_PROVIDER.md](LOCAL_PROVIDER.md)。它不是远程provider。
