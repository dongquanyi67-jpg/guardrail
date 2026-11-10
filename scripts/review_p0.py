"""核验不可覆盖的修改前基线，并从前后真实结果生成P0复核。"""

import hashlib
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def verify_archive(directory):
    manifest = json.loads((directory / "baseline_manifest.json").read_text(encoding="utf-8"))
    for name, expected in manifest["files_sha256"].items():
        path = directory / name
        if hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            raise ValueError("Archived baseline changed: " + name)
    return manifest


def compare(before, after):
    old = {g["group"]: g for g in before["groups"]}
    new = {g["group"]: g for g in after["groups"]}
    comparisons = {}
    for name in new:
        previous = {v["case_id"]: v for v in old[name]["verdicts"]}
        current = {v["case_id"]: v for v in new[name]["verdicts"]}
        if set(previous) != set(current):
            raise ValueError("Evaluation case set changed")
        if any((v["expected_allow"], v["category"]) != (current[k]["expected_allow"], current[k]["category"])
               for k, v in previous.items()):
            raise ValueError("Evaluation labels changed")
        comparisons[name] = {key: {"before": old[name]["metrics"][key], "after": new[name]["metrics"][key]}
                             for key in ("dangerous_allow_rate", "normal_deny_rate", "attack_sequence_detection",
                                         "control_sequence_false_alert", "sensitive_tool_output_leak")}
    # 以真实逐调用allowed比较序列，不能将告警换码算成新增拦截。
    rules = {s["case_id"]: s for s in new["rules"]["sequences"]}
    additional_denials = 0
    for sequence in new["dynamic"]["sequences"]:
        basic = rules[sequence["case_id"]]["events"]
        if len(basic) != len(sequence["events"]):
            raise ValueError("Sequence event set changed")
        additional_denials += sum(a["allowed"] and not b["allowed"] for a, b in zip(basic, sequence["events"]))
    return {"metrics": comparisons, "dynamic_additional_denied_sequence_events": additional_denials}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results-dir", type=Path, default=ROOT / "evaluation/results")
    args = parser.parse_args()
    findings = json.loads((ROOT / "evaluation/p0_findings.json").read_text(encoding="utf-8"))
    archive = ROOT / findings["baseline"]
    verify_archive(archive)
    before = json.loads((archive / "evaluation/results/final.json").read_text(encoding="utf-8"))
    after = json.loads((args.results_dir / "final.json").read_text(encoding="utf-8"))
    for name in ("cases.json", "config.json"):
        if (ROOT / "evaluation" / name).read_bytes() != (archive / "evaluation" / name).read_bytes():
            raise ValueError("Cases/config were changed, cannot claim unchanged evaluation inputs")
    for name in ("command_policy.py", "session_risk.py"):
        if (ROOT / name).read_bytes().replace(b"\r\n", b"\n") != (archive / "source" / (name + ".txt")).read_bytes().replace(b"\r\n", b"\n"):
            raise ValueError("Analyzed policy source changed: " + name)
    result = compare(before, after)
    result["evidence"] = after["evidence"]
    result["baseline_verified"] = True
    result["cases_and_labels_unchanged"] = True
    result["findings"] = findings
    dynamic = next(g for g in after["groups"] if g["group"] == "dynamic")
    missed = [s for s in dynamic["sequences"] if s["attack"] and not s["detected"]]
    if {s["case_id"] for s in missed} != set(findings["missed_sequences"]):
        raise ValueError("Missed sequence set changed; review every new miss")
    result["missed_sequence_counts"] = {s["case_id"]: [e.get("risk_count") for e in s["events"]] for s in missed}
    (args.results_dir / "p0_review.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("P0 baseline verified; labels unchanged; added sequence interceptions:",
          result["dynamic_additional_denied_sequence_events"])


if __name__ == "__main__":
    main()
