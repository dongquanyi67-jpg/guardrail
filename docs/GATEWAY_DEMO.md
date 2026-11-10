# 一条命令演示 Gateway 护栏

本演示使用真实Gateway应用、HTTP路由、原生认证/RBAC和人工确认接口，模型由固定脚本替身驱动，不调用模型API。
首次运行前须完成[固定版本环境安装](GATEWAY_NO_MODEL.md#从干净环境安装与运行)。以下命令在仓库根目录的PowerShell运行。

## 启动并自动验收

```powershell
.\.local\gateway-repro\Scripts\python.exe -X utf8 scripts/run_gateway.py --output-dir .local/demo-first
```

这条命令会启动仅监听本机的服务，创建临时合成账户与文件，通过实际HTTP接口完成17个场景，最后关闭服务。
它是自动化演示，不会打开网页或等待你点击确认，也不需要输入真实账号或模型密钥。
人工确认场景由脚本先观察暂停状态，再通过原生确认接口分别提交拒绝和批准，验证未确认/拒绝时不执行，批准后才读取。
不展示或复制敏感marker、密码、cookie、JWT或文件内容；测试会实际检查内容是否保留或泄漏。

每轮请自行换一个新输出目录名。入口会覆盖同目录的gateway.json；gateway_attempts保留逐次记录，因此演示不要使用evaluation/gateway_release作为输出目录覆盖发布结果。
运行中不要修改源码或配置；否则该轮会以SOURCE_CHANGED_DURING_RUN判为不成功。

## 如何看结果

控制台应显示tests_run=17、passed=17、failures=0、errors=0、skipped=0、successful=true、lifecycle_errors=[]。
任何失败都应以实际输出为准，不把这些预期值当作本机结果。
控制台还会显示Private diagnostics目录，供本地排查；该目录不得整批提交。

以下为可选的结果查看命令，不会再次启动服务：

```powershell
$demo = Get-Content -Encoding UTF8 .local/demo-first/gateway.json -Raw | ConvertFrom-Json
$demo | Select-Object tests_run,passed,failures,errors,skipped,successful,model_api_calls
$demo.case_results | Format-Table case,status -AutoSize
$demo.shutdowns | ConvertTo-Json -Depth 4
```

| 要展示的能力 | 对应测试名称片段 | 通过说明 |
| --- | --- | --- |
| 正常读取与审计关联 | test_02_normal_read | 结果正确；路由trace、策略、桥和审计请求号对应 |
| 敏感拒绝 | test_03_sensitive_read | 工具不进入、下载数不增加，响应无敏感marker |
| 混合目录搜索 | test_04_mixed_search | 正常结果保留，敏感marker不进入HTTP结果 |
| 原生授权拒绝 | test_01/test_05/test_06/test_07 | 未认证、原生硬拒绝、RBAC和跨用户限制有效 |
| 未确认及拒绝确认 | test_13_pending_confirmation | 暂停和拒绝后均不下载 |
| 批准确认 | test_14_native_approval | 明确批准后才下载 |
| 关闭与重启 | test_90_graceful_restart | 活动任务排空，provider清除，重启缓存/风险不复用 |

需要查看关联轨迹时，仅选择观测字段：

```powershell
$demo.events | Where-Object event -In guard_decision,bridge_result | Select-Object event,trace_id,run_id,tool_call_id,reason_code
```

完整字段与限制见[GATEWAY_NO_MODEL.md](GATEWAY_NO_MODEL.md)。trace_id只是关联标识，不是授权凭据。
确认服务生命周期正常关闭时，还要检查successful、lifecycle_errors和shutdowns，不能仅凭HTTP200判断成功。

## 常见问题和边界

- 找不到解释器或依赖检查失败：按固定版本安装说明准备独立Gateway环境，不用基础Python3.9运行Gateway。
- 上游commit/依赖锁不匹配：恢复指定版本，不跳过版本检查。
- 启动失败或临时文件权限异常：查看控制台指定的本地test-errors.txt；不要通过关闭认证、修改系统防护或扩大文件权限来绕过。
- 本地基础Python3.9启动异常另见[PY-NATIVE-001](PYTHON_NATIVE_EXIT.md)；Gateway使用独立3.12环境，不混用故障结论。
- 这是固定演示配置下的无模型集成。LocalSandbox为宿主文件映射，不构成OS隔离；TOCTOU、Windows符号链接权限和原生Linux缺口仍保留。
- 不包含浏览器交互界面、真实人工点击流程、模型能力评测或生产部署验收；不合并不同套件计算覆盖率。
