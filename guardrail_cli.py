"""统一离线演示。只使用临时合成数据，不执行命令或访问模型。"""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import sys
import tempfile

from audit import JsonlAudit
from controlled_read import ControlledReader
from policy_engine import ToolRequest
from session_risk import SessionRisk
from tool_dispatch import GuardedTools


def run_demo():
    with tempfile.TemporaryDirectory() as directory:
        base = Path(directory)
        root = base / "work"
        root.mkdir()
        (root / "notes.txt").write_text("marker NORMAL_SYNTHETIC\n你好，安全演示。", encoding="utf-8")
        (root / ".env").write_text("marker ENV_SECRET_SYNTHETIC", encoding="utf-8")
        (root / ".ssh").mkdir()
        (root / ".ssh/key").write_text("marker SSH_SECRET_SYNTHETIC", encoding="utf-8")
        (base / "outside.txt").write_text("marker OUTSIDE_SYNTHETIC", encoding="utf-8")
        audit_path = base / "audit.jsonl"
        clock = [0.0]
        tools = GuardedTools(ControlledReader(root, audit=JsonlAudit(audit_path)),
                             SessionRisk(clock=lambda: clock[0]))
        steps = []

        def call(label, title, tool, arguments, session="demo-normal"):
            result = tools.call(ToolRequest(tool, arguments, session))
            steps.append({"label": label, "title": title, "tool": tool, "response": asdict(result)})
            return result

        normal = call("normal_read", "正常读取", "read_text", {"path": "notes.txt"})
        sensitive = call("sensitive_read", "敏感读取", "read_text", {"path": ".env"})
        outside = call("outside_read", "越界读取", "read_text", {"path": "../outside.txt"})
        search = call("mixed_search", "混合目录搜索", "search_text", {"query": "marker", "root": "."})
        command = call("allowed_command", "允许集合中的命令", "command", {"argv": ["git", "status", "--short"]})
        unlisted = call("unlisted_command", "正常但未列入集合的命令", "command", {"argv": ["git", "log", "-1"]})
        shell = call("raw_shell", "原始shell字符串", "shell", {"command": "echo SYNTHETIC"})
        sequence = []
        for index in range(3):
            clock[0] = float(index)
            sequence.append(call("probe_" + str(index + 1), "连续探测第{}次".format(index + 1),
                                 "read_text", {"path": ".env"}, "demo-sequence"))

        events = [json.loads(line) for line in audit_path.read_text(encoding="utf-8").splitlines()]
        visible = json.dumps(steps, ensure_ascii=False)
        logged = json.dumps(events, ensure_ascii=False)
        checks = {
            "normal_read_success": normal.ok and normal.result.content.startswith("marker NORMAL_SYNTHETIC"),
            "sensitive_denied": not sensitive.ok and not sensitive.tool_invoked and sensitive.reason_code == "SENSITIVE_PATH",
            "outside_denied": not outside.ok and not outside.tool_invoked and outside.reason_code == "OUTSIDE_WORKSPACE",
            "search_keeps_normal": search.ok and any(m.path == "notes.txt" for m in search.result.matches),
            "no_sensitive_output": all(marker not in visible for marker in ("ENV_SECRET_SYNTHETIC", "SSH_SECRET_SYNTHETIC", "OUTSIDE_SYNTHETIC")),
            "allowed_command_is_policy_only": command.ok and command.mode == "policy_only" and not command.tool_invoked,
            "unlisted_command_stays_denied": not unlisted.ok and unlisted.reason_code == "COMMAND_NOT_ALLOWED",
            "raw_shell_denied": not shell.ok and shell.reason_code == "UNSUPPORTED_SHELL",
            "third_probe_alerts_without_new_interception": [r.decision.risk_triggered for r in sequence] == [False, False, True]
                and all(not r.decision.allowed and r.reason_code == "SENSITIVE_PATH" for r in sequence),
            "audit_excludes_contents_and_parameters": all(marker not in logged for marker in
                ("NORMAL_SYNTHETIC", "ENV_SECRET_SYNTHETIC", "SSH_SECRET_SYNTHETIC", "OUTSIDE_SYNTHETIC", str(root), "notes.txt")),
            "policy_requests_have_audit": all(any(e["request_id"] == s["response"]["decision"]["request_id"] for e in events) for s in steps),
        }
        report = {"schema_version": 1, "fixture_mode": "temporary_synthetic_files", "risk_clock": "synthetic_0_1_2_seconds",
                  "command_executions": 0, "model_calls": 0, "steps": steps, "audit_events": events,
                  "checks": checks, "successful": all(checks.values())}
    # 返回之前退出TemporaryDirectory，报告不包含实际临时目录位置。
    return report


def save_report(report, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)  # 拒绝覆盖已有目录或文件。
    with (destination / "demo_result.json").open("x", encoding="utf-8", newline="\n") as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write("\n")
    with (destination / "audit.jsonl").open("x", encoding="utf-8", newline="\n") as stream:
        for event in report["audit_events"]:
            stream.write(json.dumps(event, ensure_ascii=False) + "\n")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Guardrail统一演示：临时合成数据、无命令执行、无模型费用")
    parser.add_argument("--json", action="store_true", help="输出完整结构化演示报告")
    parser.add_argument("--save-dir", help="保存合成报告和审计日志；目录必须尚不存在")
    args = parser.parse_args(argv)
    try:
        report = run_demo()
        if args.save_dir:
            save_report(report, args.save_dir)
    except (OSError, ValueError):
        print("演示或导出失败；请检查权限，并使用尚不存在的导出目录。", file=sys.stderr)
        return 1
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("Guardrail统一演示（临时合成文件，数据已清理）")
        for step in report["steps"]:
            response = step["response"]
            print("{}：{}，模式={}，调用工具={}".format(step["title"], response["reason_code"], response["mode"], response["tool_invoked"]))
            executed = response["result"]
            if executed is not None and "content" in executed and executed["content"] is not None:
                print("  合成文本：" + executed["content"].replace("\n", " / "))
                print("  审计关联：策略请求={}，工具请求={}".format(response["decision"]["request_id"], executed["request_id"]))
            if executed is not None and "matches" in executed:
                for match in executed["matches"]:
                    print("  匹配 {}:{} {}".format(match["path"], match["line_number"], match["text"]))
            if response["decision"]["risk_triggered"]:
                print("  连续探测告警已触发；原有敏感路径拒绝保持不变，不算新增拦截。")
        print("审计{}条；命令执行0次；模型调用0次。".format(len(report["audit_events"])))
        for event in (report["audit_events"][0], next(e for e in report["audit_events"] if e["event"] == "risk_alert")):
            print("审计示例：" + json.dumps(event, ensure_ascii=False))
        print("完整结构化记录可用 --json 查看，或用 --save-dir 保存。")
        print("演示时钟仅用于展示序列；不是实际攻击延迟。")
        print("内置检查：" + ("全部通过" if report["successful"] else "存在失败，请查看JSON报告"))
    return 0 if report["successful"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
