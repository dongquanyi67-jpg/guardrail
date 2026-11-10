# 虚拟POSIX路径词法判定

`virtual_path_policy.py` 是Gateway接入准备模块，不连接框架、不映射宿主路径、不访问文件系统。
兼容Python3.9；在Windows运行其测试不算Linux原生验证。

```python
from virtual_path_policy import VirtualPathPolicy

policy = VirtualPathPolicy("/mnt/user-data/workspace")
decision = policy.check_target("/mnt/user-data/workspace/note.txt")
# decision.allowed / reason_code / reason
```

## 已实现的语义

- 根由可信宿主配置，使用规范绝对POSIX字符串；禁止全局根、敏感根与模糊组件。
- 目标必须为绝对POSIX字符串；相对路径、重复斜杠、尾随斜杠、`.`、`..`、反斜杠、冒号、控制字符与非法UTF-8明确拒绝。
- 默认上限4096 UTF-8字节，可由可信配置修改；这是策略预算，不是操作系统路径长度保证。
- 逐组件、区分大小写比较允许根，兄弟目录workspace-other不属于workspace。
- 敏感名称保守忽略大小写，保护.env、.env.*（含.env.example）和.ssh，不能因虚拟路径而豁免。
- 不URL解码或删除非法字符；`%2eenv` 是字面文件名，不等于 `.env`。若执行链另做解码，转换后的目标仍须重新检查，不能沿用本判定。
- 返回ALLOWED、INVALID_VIRTUAL_PATH、OUTSIDE_VIRTUAL_ROOT或SENSITIVE_PATH。

根自身可词法允许，不说明它是文件。不存在的名称也可能允许，因为本模块不检查存在性、文件类型、
符号链接、目录联接、挂载、实际归属、原生授权或审批。没有执行和审计入口，不可直接作为安全读取工具。

## 验证与剩余接入

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest -q test_virtual_path_policy
```

测试覆盖普通/中文目标、根与兄弟边界、大小写、敏感组件、非法输入、UTF-8预算、配置错误及无宿主文件访问。
未接入PolicyEngine或两框架构造器；已被可选 [真实LocalSandbox桥](LOCAL_PROVIDER.md)复用，现有host路径策略不改变。

下一步必须将虚拟目标与可信身份、选定provider、映射版本和实际执行目标绑定，
在实际执行端做真实路径/权限检查；要求见 [GATEWAY_MAPPING.md](GATEWAY_MAPPING.md)。
词法允许不能替代映射验证、沙箱或原子文件访问，也不消除TOCTOU。
