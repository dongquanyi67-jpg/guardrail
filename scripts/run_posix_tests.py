"""只在真实Linux、独立平台锁已核验后运行，不生成Windows模拟验证结果。"""

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from check_environment import require
from evidence import command_line, snapshot


def main():
    if os.name != "posix" or platform.system() != "Linux":
        print("拒绝执行：需要真实Linux环境，不把Windows模拟或跳过记为POSIX验证。", file=sys.stderr)
        return 2
    specs = json.loads((ROOT / "runtime_versions.json").read_text(encoding="utf-8"))
    if "posix_base" not in specs:
        print("尚未配置已核实的posix_base解释器/依赖平台锁；请按docs/POSIX_VALIDATION.md准备。", file=sys.stderr)
        return 2
    if specs["posix_base"]["system"] != "Linux":
        print("posix_base必须是独立Linux环境配置，不能复用Windows配置。", file=sys.stderr)
        return 2
    if not Path(specs["posix_base"]["requirements"]).name.startswith("requirements-posix-"):
        print("需要独立requirements-posix-*平台锁，不能直接使用Windows锁。", file=sys.stderr)
        return 2
    environment = require("posix_base")
    suite = unittest.defaultTestLoader.loadTestsFromName("test_posix_paths")
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    problems = {test.id() for test, _ in result.failures + result.errors}
    output = {"timestamp_utc": datetime.now(timezone.utc).isoformat(), "command": command_line(),
              "evidence": snapshot(), "environment": environment, "effective_uid": os.geteuid(),
              "tests_run": result.testsRun, "passed": result.testsRun - len(problems) - len(result.skipped),
              "failures": len(result.failures), "errors": len(result.errors),
              "skipped": [{"test": test.id(), "reason": reason} for test, reason in result.skipped],
              "successful": result.wasSuccessful(), "scope": "native Linux filesystem subset; no framework/model claims"}
    destination = ROOT / "evaluation/results/posix_validation.json"
    destination.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
