# PY-NATIVE-001：Windows Python 3.9 虚拟环境偶发原生退出

状态：已定位高度可信的启动器缺陷与触发条件，原环境已应用可回退的配置绕过，启动采样与完整基础回归通过。2026-11-10。以下各轮按时间保留，最新状态见末节。
源码基准：`fa2b10ac26285d2e2739291c400d3a18d475d023`。

## 环境与观察

Windows 11，构建10.0.26200，基础环境CPython3.9.13；pyvenv.cfg的home为D:\\，不包含系统site-packages。
使用独立CPython3.12.4进程启动子进程，捕获stdout/stderr，逐次记录返回码；未调整系统设置或权限。

原先在基础测试、开发评测及报告生成命令中出现无Python回溯退出。本轮已不需要项目业务代码即可复现：

```powershell
.\.venv\Scripts\python.exe -c "pass"
```

这是间歇性问题，单次成功不能排除。子进程返回码为3221226505，即`0xC0000409`；发生时stdout/stderr均为空。
此状态码本身不能证明实际发生了栈缓冲区溢出，也不能确定是解释器、虚拟环境启动器、运行库或外部进程交互导致。

## 本轮诊断结果

以下是进程启动诊断次数，不是新增业务测试，不计入项目测试通过数。

| 解释器与命令 | 次数 | 正常退出 | 非零退出 |
| --- | ---: | ---: | ---: |
| .venv Python，`-c pass` | 20 | 16 | 4 |
| .venv Python，`-I -S -c pass` | 20 | 16 | 4 |
| D:\\python.exe，`-c pass` | 20 | 20 | 0 |
| D:\\python.exe，`-I -S -c pass` | 20 | 20 | 0 |
| Gateway Python3.12.4，`-c pass` | 20 | 20 | 0 |
| Gateway Python3.12.4，`-I -S -c pass` | 20 | 20 | 0 |

另一组40次诊断分别启动打印版本、标准库导入、策略导入、评测脚本--help：非零次数分别4/10、2/10、3/10、2/10。
每组一半开启faulthandler；开启后仍观察到失败。不能将faulthandler或详细导入输出视为修复。

原始逐次记录暂存被忽略的`.local/native-exit-investigation/results.json`和`isolation.json`，诊断脚本同目录；未覆盖发布评测结果。

## 可独立重跑的最小采样

在项目根目录用稳定的独立解释器启动监督进程：

```powershell
.\.local\gateway-repro\Scripts\python.exe -c "import subprocess; commands=[['.venv/Scripts/python.exe','-c','pass'],['.venv/Scripts/python.exe','-I','-S','-c','pass'],['D:/python.exe','-c','pass']]; [(print(c,i,p.returncode,hex(p.returncode & 0xffffffff),len(p.stdout),len(p.stderr))) for c in commands for i in range(20) for p in [subprocess.run(c,capture_output=True,timeout=15)]]"
```

路径为本机示例；其他机器需替换真实解释器路径。不会执行工具命令或访问合成测试之外的业务数据。

## 结论和下一步

当前证据将故障缩小到本机3.9虚拟环境的启动路径；基础解释器在本次有限采样中未失败，尚不能证明其永不失败。
隔离模式仍失败，说明不必加载项目模块、用户site或常规环境变量即可触发；尚不能由此排除所有环境因素。
已用`D:\python.exe -m venv --without-pip .local/native-exit-investigation/fresh39`创建独立临时对照环境，不改变原.venv。首次40次隔离启动17次非零，包含103和0xC0000409；这是终端汇总采样，后续另存逐次记录fresh39.json。两个虚拟环境启动器SHA256相同（3515e307cf21fe8f37112b3a6e79c3c3b50aa202cc000df4bbf3343f083a2f70），因此没有证据表明仅重建原环境就能修复。103尚未解释，不与0xC0000409合并归因。
下一步比较虚拟环境启动器/运行库的加载路径，并在用户普通终端对照；必要时由用户提供Windows应用程序错误事件的故障模块信息。
不重建现有.venv、不修改系统防护、不升级已锁解释器来掩盖故障。业务回归证据仍以现有结果文件为准。

## 第二轮定位：home结尾反斜杠触发启动器缺陷

新增诊断不计入业务测试，通过/非零数量如下：

| 上下文与启动方式 | 正常 | 非零 | 失败时脚本入口标记 |
| --- | ---: | ---: | --- |
| 受限上下文，原venv | 20 | 10 | 无 |
| 受限上下文，打印后os._exit(0) | 16 | 14 | 无 |
| 原用户上下文，原venv | 10 | 20 | 无 |
| 原用户上下文，打印后os._exit(0) | 17 | 13 | 无 |
| 两种上下文各自直接启动基础解释器 | 各30 | 各0 | 正常输出 |

Windows Application Error事件1000多次指向原venv启动器自身，异常c0000409、偏移0000000000042dc0、文件版本3.9.13150.1013。
启用仅对子进程生效的PYLAUNCH_DEBUG后，20次中5次失败。失败日志停在命令行解析之后，未进入run_child日志；成功日志随后显示启动D:\python.exe和子进程正常退出。
这说明当前主要故障发生在脚本执行前，而不是脚本退出时的清理。

对照[CPython v3.9.13官方PC/launcher.c](https://github.com/python/cpython/blob/v3.9.13/PC/launcher.c#L1802-L1825)：
MultiByteToWideChar使用显式长度转换home值，不自动补终止符；只有末尾不为反斜杠的分支会显式写入终止符，随后wcscat_s却要求目标为已终止字符串。
因此home以反斜杠结尾时，会依赖未初始化的分配内存，和当前间歇性fail-fast/错误路径现象吻合。这是基于源码与对照实验的高度可信归因；尚未使用调试器确认具体失败指令，不将全部103退出直接归为相同机制。

只修改临时fresh39环境的pyvenv.cfg，保持相同启动器、基础解释器和命令，依次运行50次；结束后恢复临时配置原始字节：

| home值 | 正常 | 非零 |
| --- | ---: | ---: |
| `D:\` | 17 | 33 |
| `D:\.`（同一目录） | 50 | 0 |
| `D:/`（同一目录） | 50 | 0 |
| 再次`D:\` | 15 | 35 |

逐次记录见.local/native-exit-investigation/home-compare.json；启动阶段记录stages-restricted.json、stages-original-user.json、launcher-debug.json。未转存完整系统日志或环境变量。
两种执行上下文都复现，因此不能归因于工具受限上下文本身。

建议的最小绕过是将原环境home改成等价且不以反斜杠结尾的`D:\.`，先保留原文件备份，再验证sys.prefix、sys.base_prefix、版本、完整依赖集合及基础回归。
本轮只排查，未修改原环境，未替换启动器或重建环境，也未重写发布测试证据。下一步可实施该本地修正并将新回归结果保存到独立目录；50次成功仅说明本次采样有效，不能保证消除所有原生退出原因。

## 实施前复核

重新统计200条原始记录，表中非零总数一致；最后一组35次非零细分为34次c0000409和1次103，不将其全称为相同异常。
原.venv配置未改，临时配置已恢复；两个启动器哈希仍相同。Git业务源码、版本锁及发布结果没有改动，当前待提交内容只有计划、进度与本文。
临时环境使用D:\.执行正常site初始化后的身份检查成功：Python仍为3.9.13，sys.prefix仍指向临时环境，sys.base_prefix为D:\.（与D:\为同一目录），未落回基础环境。

评估结论：当前实验支持进行有备份、可回退的本地配置绕过验证，尚不支持宣布问题完全修复。存在以下证据边界：

- 顺序分组采样没有随机化，可能受到堆布局与调试输出影响；恢复原配置再次失败强化因果判断，但50次成功不是可靠性保证。
- 官方对应版本源码中的缺陷与实验吻合；未通过调试器/符号将二进制故障指令对应到该源码行，不能称为已完成二进制级根因确认。
- 临时环境未安装原环境的发行包；它验证启动与环境定位，不能代替原环境依赖核验和业务回归。
- 监督脚本继承环境但不转存变量值；隔离模式减少Python环境变量影响，不等于控制了整个Windows运行环境。

后续顺序：备份原配置及摘要 → 仅修改home → 核验解释器/虚拟环境身份与完整依赖集合 → 启动采样 → 完整基础回归并独立保存结果。任一项异常则回退原配置，保留失败证据。不得因本问题修正而将24项平台跳过转成通过。

## 原环境配置绕过与回归（2026-11-10）

已仅将.venv/pyvenv.cfg的home从`D:\`改为`D:\.`，其他字节保持；未修改解释器、包版本、业务代码或系统设置。
备份与逐次诊断结果位于`.local/native-exit-investigation/validation-20261110T130504Z/`：

- `pyvenv.cfg.before`：修改前完整字节；`validation.json`：前后SHA256、环境身份、100次启动返回码、核验与回归命令及状态。
- `command-0.stdout`：base环境核验成功，CPython3.9.13/Windows64位，完整发行包仅pip22.0.4、setuptools58.1.0，与锁一致。
- 100次`-I -S -c pass`全部退出0；原环境sys.prefix仍为本仓库.venv，基础目录解析后仍为D:\。
- `unit_tests.json`：132项，108通过、0失败、0错误、24跳过；跳过集合与发布记录完全一致（16项符号链接权限、8项Linux）。未提权运行基础测试。
- `final.json`和`development.json`：使用原环境普通脚本启动重新生成，命令均退出0。正式规则/动态组危险漏放0/8、正常误拒1/10；动态攻击序列识别3/6、良性告警0/2，原有指标保持，新增拦截仍为0。

业务源码摘要仍为`b31ea48f1b781c474f33245461d0cdfc3a33fbd132f40d12aaff571999f107c0`。
本轮结果的dirty_worktree为true，因为文档仍有未提交修改；不能称整份evidence对象与旧记录完全相同。旧发布结果未覆盖。
独立Python3.12框架/Gateway环境未变，本轮未重跑其套件，不将旧通过数称作本轮结果。

需回退时，在项目根目录运行以下命令恢复原配置（也会恢复已知故障触发条件）：

```powershell
Copy-Item -LiteralPath .local/native-exit-investigation/validation-20261110T130504Z/pyvenv.cfg.before -Destination .venv/pyvenv.cfg
```

该操作属于已验证的本地配置绕过，不是修补官方二进制。后续创建相同版本环境时仍需检查home结尾；记录版本与真实配置，不将其泛化为所有Python版本的问题。
