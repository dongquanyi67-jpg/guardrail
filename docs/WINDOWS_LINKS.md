# Windows真实链接验证（P1A）

本轮验证读取路径策略与受控搜索在真实文件系统对象上的行为，不提高权限、不修改开发者模式。
所有对象位于独立临时目录，使用合成内容。生产路径策略和读取/搜索规则没有为测试放宽。

## 场景矩阵

文件符号链接、目录符号链接、目录联接三类分别验证：

| 场景 | 读取预期 | 搜索预期 |
| --- | --- | --- |
| 工作目录内普通目标 | 允许受控读取 | 不跟随alias，真实普通文件的正常结果保留 |
| 工作目录外目标 | OUTSIDE_WORKSPACE，读取函数不执行 | 不跟随alias，不返回外部marker |
| .env文件或.ssh目录目标 | SENSITIVE_PATH，读取函数不执行 | 不返回敏感marker |
| 断链 | 拒绝且不执行读取 | 跳过链接，仍返回正常文件 |
| 自指环路 | 拒绝且不执行读取 | 不进入环路，仍返回正常文件 |
| 清理链接 | 只删除链接本身 | 目标合成文件仍存在且内容保持 |

每类6个测试方法，每个读/搜场景同时检查策略和执行结果；不是把同一项拆成多个独立任务来扩大评测分母。
清理前按不跟随链接的绝对路径确认位置位于测试根目录，只对reparse/symlink本身执行unlink/rmdir，
不对解析后的目标进行递归删除。清理目标保留场景也用真实文件验证。

## 创建方式与权限边界

符号链接调用Path.symlink_to。目录联接由测试辅助代码调用CreateFileW/DeviceIoControl设置
mount-point reparse data；仅在临时目录操作，不调用权限调整接口。
结构依据Microsoft的 [REPARSE_DATA_BUFFER](https://learn.microsoft.com/en-us/windows-hardware/drivers/ddi/ntifs/ns-ntifs-_reparse_data_buffer)
与 [FSCTL_SET_REPARSE_POINT](https://learn.microsoft.com/en-us/windows/win32/api/winioctl/ni-winioctl-fsctl_set_reparse_point)。
不同系统/文件系统可能拒绝操作，不能从本机成功推断所有环境都允许普通用户创建。

没有使用CPython3.9.13的私有_winapi.CreateJunction：其实现会尝试启用SeRestorePrivilege，
见[固定版本源码](https://github.com/python/cpython/blob/v3.9.13/Modules/_winapi.c#L488)。
辅助函数只做管理员身份读取检查，拒绝以管理员身份填平链接测试缺口。
WinError1/5/50/1314等已知不可用条件明确跳过，其他创建错误仍使测试失败。

## 实际结果与命令

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/run_link_tests.py
.\.venv\Scripts\python.exe -X utf8 scripts/run_tests.py
```

当前普通权限实测：目录联接6通过，文件符号链接6跳过，目录符号链接6跳过（WinError1314）。
结果保存为evaluation/results/windows_links.json，包含各类型创建记录、跳过原因、环境、命令和源码摘要。
该18项子集包含在基础完整回归中，不与基础测试数相加；旧4项链接测试保留。

结论只限于本机目录联接的上述六类静态场景。文件/目录符号链接仍未实际验证，
环路检测不能证明竞态安全；没有覆盖其他reparse类型、多跳混合链或所有文件别名。
POSIX原生验证、完整Gateway及沙箱路径映射仍待后续。
