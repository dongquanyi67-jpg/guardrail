"""必须以普通权限运行真实链接矩阵，失败不自动重试提权。"""

from datetime import datetime, timezone
import json
import argparse
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from check_environment import require
from evidence import command_line, snapshot
from link_test_support import CAPABILITIES, is_elevated


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=ROOT / "evaluation/results")
    args = parser.parse_args()
    environment = require("base")
    if is_elevated():
        raise SystemExit("必须以非管理员权限运行链接验证，不以提权补齐验证缺口")
    suite = unittest.defaultTestLoader.loadTestsFromName("test_windows_links")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    problems = {test.id() for test, _ in result.failures + result.errors}
    payload = {"timestamp_utc": datetime.now(timezone.utc).isoformat(), "command": command_line(),
               "environment": environment, "evidence": snapshot(), "tests_run": result.testsRun,
               "passed": result.testsRun - len(problems) - len(result.skipped),
               "failures": len(result.failures), "errors": len(result.errors),
               "skipped": [{"test": test.id(), "reason": reason} for test, reason in result.skipped],
               "capabilities": CAPABILITIES, "is_elevated": False, "successful": result.wasSuccessful(),
               "scope": "real temporary filesystem objects, no token privilege adjustment, no elevated retry"}
    output = args.output_dir / "windows_links.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
