# POSIX验证准备（P1B，真实执行待办）

## 当前事实

当前主机是Windows。只读执行wsl.exe --list --verbose返回“未安装适用于Linux的Windows子系统”，
未找到Docker/Podman入口。没有检查私人SSH配置、连接远程主机、安装WSL或更改系统设置。
用户明确选择本轮只准备测试和运行说明，真实执行保留待办。
探测事实保存在evaluation/results/posix_preflight.json；它不是POSIX测试结果。

尚无经过实测的Linux Python补丁版本、平台依赖锁或Linux框架集成结果。
因此runtime_versions.json没有虚构posix_base项，也没有将Windows锁复制改名后当作Linux锁。
`posix_validation.json`、`posix_unit_tests.json`和`posix_final.json`只有在后续真实运行时才应产生。

## 已准备的8类原生测试

test_posix_paths.py只在真实Linux加载文件系统场景；Windows上全部跳过，不计为验证成功。

| 场景 | 验证目标 |
| --- | --- |
| Case.txt与case.txt | 正常路径不整体小写；大小写不敏感挂载必须说明缺口 |
| 反斜杠与C:前缀字面文件名 | 按POSIX本机语义处理，不套用Windows盘符/分隔符规则 |
| 敏感文件及.ssh/../normal.txt | 请求词法路径与真实路径都保留敏感限制 |
| 工作目录内文件符号链接 | 受控读取允许，搜索不重复跟随alias |
| 越界目录符号链接及../ | 读取函数不执行，外部marker不进入搜索返回值 |
| 指向敏感文件的普通别名 | 解析真实目标后拒绝，不泄漏marker |
| 断链与自指环路 | 不读取、不跟随，正常搜索结果仍可用 |
| 普通用户chmod000文件 | 读取失败明确返回READ_ERROR；root或挂载仍可读时跳过并说明 |

所有测试只操作临时合成目录；权限测试注册清理，先恢复测试文件原权限再清理。
符号链接被文件系统/容器策略禁止时明确跳过，其他创建错误暴露为失败。
本轮只验证了Windows拒绝运行的安全入口和语法，不声称上述Linux场景已执行。
test_platform_entrypoints.py里的平台mock仅用于检查“非Linux不生成成功结果”，不是模拟POSIX防护。

## 后续拿到Linux环境后的步骤

1. 选定真实Linux主机、发行版、架构、文件系统挂载和普通用户，不默认使用root。
   不把WSL的Windows挂载目录或大小写不敏感卷直接当作所有Linux文件系统行为。
2. 使用不含内部资料/真实配置的项目副本，保留Git版本或源码摘要。
   当前工作树含P0检查点后新增文件，不能只checkout旧P0提交就声称测试了本轮代码。
3. 选择兼容Python>=3.9的具体补丁版本，在Linux另建虚拟环境；先读取真实环境再固定版本，
   不沿用Windows解释器路径或虚拟环境目录。
4. 在该环境收集并审核解释器/引导工具/依赖完整集合，再建立独立requirements-posix-base.lock.txt，
   在runtime_versions.json新增posix_base配置。保留Windows原有base/integration配置。
5. 环境检查通过后，先原生子集，再完整基础回归和离线评测。失败与跳过逐项报告。
6. 两框架的Linux依赖须另建平台锁与集成配置；当前Windows框架锁含pywin32，不能原样安装并宣称兼容。
   原生基础验证不等于DeerFlow/OpenHarness Linux集成已通过。

收集实际环境信息（以下命令需在后续Linux中运行，本轮未执行）：

```sh
python3 --version
uname -srm
id -u
python3 -m venv .posix-venv
.posix-venv/bin/python -c 'import platform,struct; print(platform.python_version(),platform.python_implementation(),platform.system(),struct.calcsize("P")*8)'
.posix-venv/bin/python -m pip list --format=json
```

审核真实值后，posix_base配置应包含以下字段，不能保留占位符：

```json
{
  "python_version": "实际确认的补丁版本",
  "implementation": "CPython",
  "architecture_bits": 64,
  "system": "Linux",
  "requirements": "requirements-posix-base.lock.txt"
}
```

64位只是此准备方案的目标；必须实测符合，其他架构应单独记录并评审。锁文件版本来自实际环境，
基础组件无第三方运行依赖，但pip/setuptools等引导工具也要固定；不自动增加模型SDK。

实际环境/平台锁确认后再运行：

```sh
.posix-venv/bin/python -X utf8 scripts/check_environment.py --profile posix_base
.posix-venv/bin/python -X utf8 scripts/run_posix_tests.py
.posix-venv/bin/python -X utf8 scripts/run_tests.py --profile posix_base
.posix-venv/bin/python -X utf8 scripts/run_evaluation.py --profile posix_base --partition final
.posix-venv/bin/python -X utf8 scripts/run_evaluation.py --profile posix_base --partition development
```

输出分别为posix_validation.json、posix_unit_tests.json、posix_final.json、posix_development.json，
不会覆盖Windows结果。当前make_report.py汇总Windows矩阵，不能拿它把Linux/Windows结果混成同一分母。
后续Linux报告应独立列示平台、版本、源码、用例、命令及跳过原因。

## 继续保留的边界

尚未运行真实Linux测试或Linux框架集成，不填写通过率。运行入口在Windows拒绝执行且不产生POSIX结果，
缺失Linux锁同样拒绝。准备工作不能算P1B验收完成。
未来即使全部测试通过，也不消除TOCTOU、硬链接、秘密内容识别或沙箱部署边界问题。
