"""运行基础完整回归并保存机器可读证据。"""

from datetime import datetime, timezone
import argparse
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evidence import snapshot, command_line
from check_environment import require


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--profile", choices=("base", "posix_base"), default="base")
    parser.add_argument("--output-dir", type=Path, default=ROOT / "evaluation/results")
    args = parser.parse_args()
    environment = require(args.profile)
    suite = unittest.defaultTestLoader.discover(str(ROOT), pattern="test_*.py")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    problems = {test.id() for test, _ in result.failures + result.errors}
    payload = {"timestamp_utc": datetime.now(timezone.utc).isoformat(),
               "command": command_line(),
               "tests_run": result.testsRun, "passed": result.testsRun - len(problems) - len(result.skipped),
               "failures": len(result.failures), "errors": len(result.errors),
               "skipped": [{"test": test.id(), "reason": reason} for test, reason in result.skipped],
               "successful": result.wasSuccessful(), "environment": environment, "evidence": snapshot()}
    name = "posix_unit_tests.json" if args.profile == "posix_base" else "unit_tests.json"
    output = args.output_dir / name
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
