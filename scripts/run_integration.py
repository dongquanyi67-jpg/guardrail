"""固定源码版本后运行独立集成测试，不将缺失依赖当作跳过。"""

import json
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from evidence import snapshot, git_executable, command_line
from check_environment import require


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=ROOT / "evaluation/results")
    args = parser.parse_args()
    environment = require("integration")
    if sys.version_info < (3, 12):
        raise SystemExit("集成测试需要独立 Python 3.12；基础 .venv 保持3.9")
    versions = json.loads((ROOT / "framework_versions.json").read_text(encoding="utf-8"))
    git = git_executable()
    locations = {"deerflow": ROOT / ".upstream/deer-flow", "openharness": ROOT / ".upstream/openharness"}
    for key, path in locations.items():
        commit = subprocess.check_output([git, "-C", str(path), "rev-parse", "HEAD"], text=True).strip()
        if commit != versions[key]["commit"]:
            raise SystemExit("上游版本不匹配: " + key)
        if subprocess.check_output([git, "-C", str(path), "status", "--porcelain"], text=True).strip():
            raise SystemExit("上游工作树有修改: " + key)
    for path in (locations["deerflow"] / "backend/packages/harness",
                 locations["deerflow"] / "backend/packages/extension-api", locations["openharness"] / "src"):
        sys.path.insert(0, str(path))
    # 上游运行时状态也隔离在项目忽略目录；不读取个人框架配置。
    os.environ["OPENHARNESS_CONFIG_DIR"] = str(ROOT / ".local/openharness")
    suite = unittest.defaultTestLoader.discover(str(ROOT / "integration"))
    def test_ids(collection):
        for item in collection:
            if isinstance(item, unittest.TestSuite):
                yield from test_ids(item)
            else:
                yield item.id()
    ids = list(test_ids(suite))
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    output = args.output_dir / "integration.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    problems = {test.id() for test, _ in result.failures + result.errors}
    payload = {"timestamp_utc": datetime.now(timezone.utc).isoformat(), "evidence": snapshot(),
               "command": command_line(),
               "scope": "real middleware/executor and scripted-model tool loop; real host-backed LocalSandbox read/search bridge and provider lifecycle; no model API, Gateway, frontend or OS sandbox isolation proof",
               "python": sys.version.split()[0], "frameworks": versions, "environment": environment,
               "tests_run": result.testsRun, "failures": len(result.failures),
               "errors": len(result.errors), "skipped": len(result.skipped),
               "passed": result.testsRun - len(problems) - len(result.skipped),
               "successful": result.wasSuccessful()}
    groups = {}
    for module in sorted({name.split(".")[0] for name in ids}):
        failures = [test.id().split(" (")[0] for test, _ in result.failures if test.id().split(".")[0] == module]
        errors = [test.id().split(" (")[0] for test, _ in result.errors if test.id().split(".")[0] == module]
        skipped = [test.id() for test, _ in result.skipped if test.id().split(".")[0] == module]
        total = sum(name.split(".")[0] == module for name in ids)
        groups[module] = dict(tests_run=total, passed=total - len(set(failures + errors)) - len(skipped),
                              failures=len(failures), errors=len(errors), skipped=len(skipped))
    payload["test_groups"] = groups
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    raise SystemExit(main())
