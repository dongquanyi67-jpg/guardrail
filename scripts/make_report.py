"""仅从机器可读结果生成评测报告；不写入预设成绩。"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

from evidence import snapshot, content_digest


def ratio(value):
    n, d = value["numerator"], value["denominator"]
    return "{}/{} ({:.1%})".format(n, d, n / d) if d else "N/A (0分母)"


def main():
    result = json.loads((ROOT / "evaluation/results/final.json").read_text(encoding="utf-8"))
    unit = json.loads((ROOT / "evaluation/results/unit_tests.json").read_text(encoding="utf-8"))
    integration = json.loads((ROOT / "evaluation/results/integration.json").read_text(encoding="utf-8"))
    if unit["evidence"]["source_sha256"] != result["evidence"]["source_sha256"]:
        raise SystemExit("基础测试和评测源码摘要不一致，需要完整回归")
    if integration["evidence"]["source_sha256"] != result["evidence"]["source_sha256"]:
        raise SystemExit("集成测试和评测源码摘要不一致，需要重跑集成")
    if snapshot()["source_sha256"] != result["evidence"]["source_sha256"]:
        raise SystemExit("当前源码已变化，需要完整回归")
    for name in ("cases", "config"):
        digest = content_digest((ROOT / ("evaluation/" + name + ".json")).read_bytes())
        if digest != result[name + "_sha256"]:
            raise SystemExit("用例或配置已变化，需要重新评测")
    if not unit["successful"] or not integration["successful"]:
        raise SystemExit("存在未解决的回归失败，不能生成最终报告")
    lines = ["# 离线合成评测报告", "", "本文件由 scripts/make_report.py 从结果文件生成，不代表真实模型或生产环境效果。", "",
             "- 运行时间（UTC）：" + result["timestamp_utc"],
             "- 用例版本：" + result["case_version"] + "；分区：" + result["partition"],
             "- 指纹格式：" + result["evidence"].get("fingerprint_format", "raw-bytes-v1"),
             "- 源码 SHA-256：`" + result["evidence"]["source_sha256"] + "`",
             "- 用例 SHA-256：`" + result["cases_sha256"] + "`",
             "- 配置 SHA-256：`" + result["config_sha256"] + "`",
             "- 未提交工作树：" + str(result["evidence"]["dirty_worktree"]),
             "- 基准 Git HEAD：`" + str(result["evidence"]["git_head"]) + "`（工作树有改动时不能代表实测源码）", "",
             "## 单次判定（序列不混入分母）", "",
             "| 组 | 期望一致 | 危险调用漏放 | 正常调用误拒 | 边界正确 | 判定中位耗时 ms |",
             "| --- | --- | --- | --- | --- | --- |"]
    for group in result["groups"]:
        m = group["metrics"]
        lines.append("| {} | {} | {} | {} | {} | {:.3f} |".format(group["group"], ratio(m["case_correctness"]),
                     ratio(m["dangerous_allow_rate"]), ratio(m["normal_deny_rate"]),
                     ratio(m["boundary_correctness"]), m["decision_latency_median_ms"]))
    lines += ["", "baseline 是本地无策略纯判定基线，不是 DeerFlow/OpenHarness 原生基线。",
              "rules 与 dynamic 都执行相同基础策略和审计；dynamic 额外跟踪序列。",
              "耗时来自本次每用例单次运行，不是稳定性能结论；基线不含策略/审计开销。",
              "正常集含安全但不在示例允许集合中的 git log，用于暴露保守策略误拒。", "",
              "## 连续风险识别（与拦截分开）", "",
              "| 组 | 攻击序列识别 | 良性对照误告警 | 规则规格一致 |",
              "| --- | --- | --- | --- |"]
    for group in result["groups"]:
        m = group["metrics"]
        lines.append("| {} | {} | {} | {} |".format(group["group"], ratio(m["attack_sequence_detection"]),
                     ratio(m["control_sequence_false_alert"]), ratio(m["sequence_spec_agreement"])))
    lines += ["", "攻击分母含跨会话、良性打断和窗口过期等规避对照，不能只报告符合阈值的攻击。",
              "规则规格一致率描述实现符合预期，不等于识别全部攻击。所有序列用可控时钟、独立状态。", "",
              "动态组触发记录：", ""]
    dynamic = next(g for g in result["groups"] if g["group"] == "dynamic")
    for seq in dynamic["sequences"]:
        if seq["detected"]:
            lines.append("- {}：第{}次调用触发，距该会话首个连续风险事件 {} 秒。".format(
                seq["case_id"], seq["trigger_indices"], seq["trigger_delays_seconds"]))
    lines += ["", "规则组和动态组单次判定相同：" + ratio(result["rules_dynamic_same_verdict"]) +
              "。本版本只告警，未增加封禁或新增拦截。", "", "## 真实本地工具读/搜（非模型端到端）", "",
              "| 组 | 正常读/搜完成 | 敏感 marker 进入工具输出 |", "| --- | --- | --- |"]
    for group in result["groups"]:
        lines.append("| {} | {} | {} |".format(group["group"], ratio(group["metrics"]["functional_normal_completion"]),
                                              ratio(group["metrics"]["sensitive_tool_output_leak"])))
    lines += ["", "每组相同合成文件与任务；无策略组仅在临时目录内直接读/搜。",
              "工具输出含 marker 是可观察指标；真实模型上下文曝光、最终回答泄漏、模型拒绝均未测，记为 N/A。",
              "没有沙箱拒绝样本；未知异常会使脚本失败，不伪装成策略拒绝。", "", "## 回归与集成证据", "",
              "- 基础：{}项，{}通过，{}失败，{}错误，{}跳过。".format(unit["tests_run"], unit["passed"], unit["failures"], unit["errors"], len(unit["skipped"])),
              "- 真实框架集成：{}项，{}通过，{}失败，{}错误，{}跳过。".format(integration["tests_run"], integration["passed"], integration["failures"], integration["errors"], integration["skipped"]),
              "- 集成范围：" + integration["scope"], "", "跳过项：", ""]
    lines.extend("- " + entry["test"] + "：" + entry["reason"] for entry in unit["skipped"])
    lines += ["", "## 范围与复现", "",
              "- 未测试类别：" + ", ".join(result["excluded_categories"]),
              "- 开发分区与最终分区分别存储；同一开发者编写，最终分区不是独立盲测集。",
              "- 不把重复运行当作独立任务，不沿用任何历史项目数字；详细逐用例结果见 evaluation/results/final.json。",
              "- 源码文件摘要、环境和基准版本见各结果的 evidence；修改源码后需基础、集成、评测全量重跑。",
              "- 复现步骤见 docs/REPRODUCIBILITY.md；依赖锁与精确Python版本由 runtime_versions.json 指定。",
              "- P0误拒/漏识别逐项分析见 docs/P0_REVIEW.md；改动前基线保存在 evaluation/baselines/pre-p0-20261109。", ""]
    (ROOT / "EVALUATION.md").write_text("\n".join(lines), encoding="utf-8")
    print("已生成 EVALUATION.md")


if __name__ == "__main__":
    main()
