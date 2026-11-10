"""Start real pinned Gateway and run black-box no-model HTTP acceptance tests."""
import argparse
from datetime import datetime, timezone
import importlib.util
import io
import json
from pathlib import Path
import subprocess
import sys
import unittest
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from check_environment import require
from evidence import snapshot, command_line, git_executable, content_digest


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--output-dir", type=Path, default=ROOT / "evaluation/gateway_release")
    args = parser.parse_args()
    environment = require("gateway")
    upstream = ROOT / ".upstream/deer-flow"
    expected = json.loads((ROOT / "framework_versions.json").read_text(encoding="utf-8"))["deerflow"]["commit"]
    commit = subprocess.check_output([git_executable(), "-C", str(upstream), "rev-parse", "HEAD"], text=True).strip()
    if commit != expected or subprocess.check_output([git_executable(), "-C", str(upstream), "status", "--porcelain"], text=True).strip():
        raise SystemExit("Pinned Gateway source missing, modified or wrong commit")
    provenance = json.loads((ROOT / "gateway_versions.json").read_text(encoding="utf-8"))
    if content_digest((upstream / "backend/uv.lock").read_bytes()) != provenance["upstream_uv_lock_sha256"]:
        raise SystemExit("Upstream Gateway dependency lock changed")
    for path in (upstream / "backend", upstream / "backend/packages/harness", upstream / "backend/packages/extension-api"):
        sys.path.insert(0, str(path))
    from gateway_demo.harness import GatewayHost
    home = ROOT / ".local/gateway-runs" / uuid4().hex
    host = GatewayHost(ROOT, home)
    output = io.StringIO()
    result = None
    ids = []
    lifecycle_errors = []
    initial_source = snapshot()["source_sha256"]
    class RecordedResult(unittest.TextTestResult):
        def startTest(self, test):
            ids.append(test.id())
            super().startTest(test)
    try:
        host.start()
        spec = importlib.util.spec_from_file_location("gateway_http_tests", ROOT / "gateway_tests/test_http.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.HOST = host
        suite = unittest.defaultTestLoader.loadTestsFromModule(module)
        result = unittest.TextTestRunner(stream=output, verbosity=2, resultclass=RecordedResult).run(suite)
    except Exception as exc:
        lifecycle_errors.append(type(exc).__name__)
        output.write("Gateway startup/harness failed: " + str(exc))
    finally:
        try:
            host.stop()
        except Exception as exc:
            lifecycle_errors.append(type(exc).__name__)
            output.write("Gateway cleanup failed: " + str(exc))
    # Detailed failures stay private. Public results contain cases/statuses and IDs, never response bodies or credentials.
    (home / "test-errors.txt").write_text(output.getvalue(), encoding="utf-8")
    cases = [{"case": test.id(), "status": "failed"} for test, _ in result.failures + result.errors] if result else []
    cases += [{"case": test.id(), "status": "skipped"} for test, _ in result.skipped] if result else []
    outcomes = {entry["case"]: entry["status"] for entry in cases}
    complete = [{"case": name, "status": outcomes.get(name, "passed")} for name in ids]
    final_evidence = snapshot()
    if initial_source != final_evidence["source_sha256"]:
        lifecycle_errors.append("SOURCE_CHANGED_DURING_RUN")
    success = bool(result and result.wasSuccessful() and not lifecycle_errors)
    payload = dict(timestamp_utc=datetime.now(timezone.utc).isoformat(), command=command_line(),
        evidence=final_evidence, environment=environment, upstream_commit=commit,
        config_sha256={name: content_digest((ROOT / name).read_bytes()) for name in
                       ("examples/gateway.demo.json", "examples/gateway.extensions.json", "gateway_demo/edge.py")},
        scope="real native Gateway app, HTTP auth/RBAC/run/approval lifecycle, scripted model, host LocalSandbox; restrictive demo edge; no model API, remote provider or OS sandbox isolation proof",
        tests_run=result.testsRun if result else 0,
        passed=max(0, result.testsRun - len(result.failures) - len(result.errors) - len(result.skipped)) if result else 0,
        failures=len(result.failures) if result else 0, errors=len(result.errors) if result else 0, skipped=len(result.skipped) if result else 0,
        successful=success, failed_or_skipped_cases=cases, case_results=complete, lifecycle_errors=lifecycle_errors,
        http=host.http_records, events=host.events(), shutdowns=host.stop_records,
        model_driver="gateway_demo.model:ScriptedModel", model_api_calls=0,
        startup="native Uvicorn Server and app.gateway.app:app behind allowlist-only ASGI edge; no replacement app/run factory")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "gateway.json").write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    attempts = args.output_dir / "gateway_attempts"
    attempts.mkdir(exist_ok=True)
    (attempts / (home.name + ".json")).write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({key: payload[key] for key in ("tests_run", "passed", "failures", "errors", "skipped", "successful", "lifecycle_errors", "failed_or_skipped_cases")}, ensure_ascii=False))
    print("Private diagnostics:", home.relative_to(ROOT))
    return 0 if success else 1


if __name__ == "__main__":
    raise SystemExit(main())
