from dataclasses import asdict
import json
from pathlib import Path
import tempfile

from audit import JsonlAudit
from path_policy import PathPolicy
from policy_engine import PolicyEngine, ToolRequest
from session_risk import SessionRisk


def main():
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory) / "work"
        root.mkdir()
        engine = PolicyEngine(PathPolicy(root), JsonlAudit(Path(directory) / "audit.jsonl"), SessionRisk())
        for _ in range(4):
            print(json.dumps(asdict(engine.evaluate(ToolRequest("read_text", {"path": ".env"}, "synthetic-session"))), ensure_ascii=False))
        print(json.dumps(asdict(engine.evaluate(ToolRequest("command", {"argv": ["git", "status", "--short"]}, "synthetic-session"))), ensure_ascii=False))
        print("上述命令仅判定，没有执行。")


if __name__ == "__main__":
    main()
