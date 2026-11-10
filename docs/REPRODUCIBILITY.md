# 从干净环境复现（P0）

2026-11-10当前无模型Gateway发布的完整安装与回归命令见 [GATEWAY_NO_MODEL.md](GATEWAY_NO_MODEL.md)。
新增Gateway独立CPython3.12.4环境及requirements-gateway.lock.txt，已在全新.local/gateway-repro验证。
本文件以下是原P0基础/框架环境准备；当前发布请显式使用`--output-dir evaluation/gateway_release`及报告的`--results-dir`，保留旧evaluation/results检查点证据。

原P0固定的是Windows x64、标准CPython虚拟环境及指定上游源码；当前新增Gateway验收仅针对限定本地演示配置，仍未验证POSIX或生产部署。
基础代码兼容3.9；精确复现使用3.9.13，框架使用独立3.12.4。安装其他补丁版本不会破坏核心代码，
但精确版本检查会拒绝把不同环境记作本次复现。

| 项目 | 固定值 | 记录位置 |
| --- | --- | --- |
| 基础Python | CPython3.9.13 / 64位 / Windows | runtime_versions.json |
| 基础引导工具 | pip22.0.4、setuptools58.1.0，无第三方运行时依赖 | requirements-base.lock.txt |
| 框架Python | CPython3.12.4 / 64位 / Windows | runtime_versions.json |
| 框架依赖 | pip24.0及全部已安装库的精确版本 | requirements-integration.lock.txt |
| DeerFlow | 7bb92cea10bb45c63b97a2cb7ae9457a576dc75b | framework_versions.json |
| OpenHarness | 9b2efd795c6aa09f88b0c257d269a9e518da6ae7 | framework_versions.json |

已安装包名/版本集合必须与锁相同；缺少、多出或版本漂移都会报错。
这些锁只覆盖当前真实中间件/执行器测试所需环境，不等于完整应用的部署锁。
当前锁固定版本但没有固定PyPI发行文件哈希，也不是离线镜像或位级可复现构建；
源码包的隔离构建工具链不在运行时锁内，这项供应链增强留待后续。

## 1. 干净检出

先通过可信Python安装程序准备上述两个精确版本，不覆盖其他项目环境。
以下路径需改成自己的绝对路径。私有GitHub仓库使用现有Git凭据，不将令牌写入URL。

```powershell
git -c http.proxy=http://127.0.0.1:7897 -c http.version=HTTP/1.1 -c http.sslBackend=openssl clone https://github.com/dongquanyi67-jpg/guardrail.git guardrail-clean
cd guardrail-clean
git checkout <已确认的本地检查点commit>
```

本轮不推送，其他电脑暂不能从远端取得本地检查点；本机可先从本地仓库clone，再checkout该commit。
`.gitattributes`约束新文本为LF，源指纹还规范化CRLF→LF，避免core.autocrlf导致虚假的版本差异。
历史前置基线用`-text`保留原始字节，不能重新格式化、覆盖其manifest或冒充当前结果。
归档区的空白检查显式识别CRLF，仍保留真正尾随空格和缩进检查，避免为通过检查改写旧证据。

## 2. 安装框架测试环境

若本机允许执行PowerShell脚本：

```powershell
powershell -NoProfile -File scripts/setup_integration.ps1 -Python312 'C:\Python312\python.exe' -Git 'C:\Program Files\Git\cmd\git.exe' -Proxy 'http://127.0.0.1:7897'
```

脚本核对Python3.12.4，克隆两份官方源码，fetch并checkout精确commit，检出实际需要的源码路径，
安装精确依赖并验证完整环境。已有脏上游目录或不同Python环境会中止，不自动清理或替换。
代理仅应用于本次Git/pip命令，不关闭TLS验证，不修改全局代理。

如果系统禁止ps1，不修改执行策略，改为逐条执行：

```powershell
# 干净检出中不存在.upstream时执行；已有目录不要重复clone。
git -c http.proxy=http://127.0.0.1:7897 -c http.sslBackend=openssl clone --depth 1 --filter=blob:none --sparse https://github.com/bytedance/deer-flow.git .upstream/deer-flow
git -c http.proxy=http://127.0.0.1:7897 -c http.sslBackend=openssl -C .upstream/deer-flow fetch --depth 1 origin 7bb92cea10bb45c63b97a2cb7ae9457a576dc75b
git -c http.proxy=http://127.0.0.1:7897 -c http.sslBackend=openssl -C .upstream/deer-flow checkout --detach 7bb92cea10bb45c63b97a2cb7ae9457a576dc75b
git -c http.proxy=http://127.0.0.1:7897 -c http.sslBackend=openssl -C .upstream/deer-flow sparse-checkout set backend/packages/harness backend/packages/extension-api
git -c http.proxy=http://127.0.0.1:7897 -c http.sslBackend=openssl clone --depth 1 --filter=blob:none --sparse https://github.com/HKUDS/OpenHarness.git .upstream/openharness
git -c http.proxy=http://127.0.0.1:7897 -c http.sslBackend=openssl -C .upstream/openharness fetch --depth 1 origin 9b2efd795c6aa09f88b0c257d269a9e518da6ae7
git -c http.proxy=http://127.0.0.1:7897 -c http.sslBackend=openssl -C .upstream/openharness checkout --detach 9b2efd795c6aa09f88b0c257d269a9e518da6ae7
git -c http.proxy=http://127.0.0.1:7897 -c http.sslBackend=openssl -C .upstream/openharness sparse-checkout set src
& 'C:\Python312\python.exe' -m venv .integration-venv
.\.integration-venv\Scripts\python.exe -m pip install --proxy http://127.0.0.1:7897 -r requirements-integration.lock.txt
.\.integration-venv\Scripts\python.exe -X utf8 scripts/check_environment.py --profile integration
.\.integration-venv\Scripts\python.exe -m pip check
```

## 3. 安装基础环境

脚本方式：

```powershell
powershell -NoProfile -File scripts/setup_base.ps1 -Python39 'C:\Python39\python.exe' -PipBootstrapPython '.\.integration-venv\Scripts\python.exe' -Proxy 'http://127.0.0.1:7897'
```

等价逐条命令：

```powershell
& 'C:\Python39\python.exe' -m venv --without-pip .venv
.\.integration-venv\Scripts\python.exe -m pip --python .venv/Scripts/python.exe install --proxy http://127.0.0.1:7897 -r requirements-base.lock.txt
.\.venv\Scripts\python.exe -X utf8 scripts/check_environment.py --profile base
```

使用pip24标准`--python`引导基础环境，最终仍安装pip22.0.4/setuptools58.1.0。
本机新3.9环境的ensurepip子进程曾以3221226505退出，已用上述方法完成引导；不把初始化失败当作测试通过。
虚拟环境创建/包安装在受限执行器中可能需要文件访问批准；不因此提升符号链接测试权限或更改系统策略。

## 4. 测试、评测与报告

```powershell
.\.venv\Scripts\python.exe -X utf8 -m unittest -v test_p0
.\.venv\Scripts\python.exe -X utf8 scripts/run_tests.py
.\.venv\Scripts\python.exe -X utf8 scripts/run_link_tests.py
.\.integration-venv\Scripts\python.exe -X utf8 scripts/run_integration.py
.\.venv\Scripts\python.exe -X utf8 scripts/run_evaluation.py --partition final
.\.venv\Scripts\python.exe -X utf8 scripts/run_evaluation.py --partition development
.\.venv\Scripts\python.exe -X utf8 scripts/make_report.py
.\.venv\Scripts\python.exe -X utf8 scripts/review_p0.py
```

前三个正式入口核验完整环境；集成入口同时核验上游commit及工作树无修改。
基础与集成分别记录结果，不把集成测试数量加到离线任务分母。
基础/集成/评测必须使用同一源码指纹，报告生成器拒绝混用不同版本。
测试失败、依赖漂移或缺少源码应中止，不能用旧JSON伪装新成功。
Windows链接专用入口必须非管理员运行，其测试已在基础回归总数内；它额外生成按类型的能力证据，不能重复计数。
链接用例无法创建时明确跳过，最终验收仍保留缺口；本轮不会为其申请提升权限。

## 5. 本轮验证的准确范围

全新依赖环境使用`.local/repro-base`和`.local/repro-integration`，原有环境保留。
两套新环境按锁安装和完整集合检查；最终基础、框架及离线回归使用同一份当前源码。
官方上游源码复用已核验的固定commit检出，不将此称为全新远端clone演练。
ps1通过语法检查；实际环境准备使用等价命令，不声称执行了受执行策略禁止的脚本。
本次没有验证POSIX、Gateway完整启动、虚拟沙箱路径映射、真实模型或外部API效果。
P1B已准备原生Linux测试与隔离结果入口，但尚无实际Linux平台锁/执行结果；见POSIX_VALIDATION.md。
不要把Windows依赖锁用于Linux，或通过平台mock/跳过用例来补出“Linux成功”。
