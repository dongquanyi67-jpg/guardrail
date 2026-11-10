from contextlib import redirect_stdout, redirect_stderr
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from audit import JsonlAudit
from controlled_read import ControlledReader
from guardrail_cli import main, run_demo, save_report
from policy_engine import ToolRequest
from tool_dispatch import GuardedTools


class UnifiedDemoTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "work"
        self.root.mkdir()
        (self.root / "note.txt").write_text("normal", encoding="utf-8")
        self.audit = JsonlAudit(self.base / "audit.jsonl")
        self.reader = ControlledReader(self.root, audit=self.audit)
        self.tools = GuardedTools(self.reader)

    def test_demo_runs_all_scenarios_without_starting_processes(self):
        with patch("subprocess.Popen", side_effect=AssertionError("演示不能启动进程")):
            report = run_demo()
        self.assertTrue(report["successful"])
        self.assertTrue(all(report["checks"].values()))
        self.assertEqual(report["command_executions"], 0)
        self.assertEqual(report["model_calls"], 0)

    def test_denied_request_never_invokes_reader_or_searcher(self):
        with patch.object(self.reader, "read_text") as read, patch.object(self.tools.searcher, "search") as search:
            denied = self.tools.call(ToolRequest("read_text", {"path": ".env"}, "trusted"))
            outside = self.tools.call(ToolRequest("search_text", {"query": "normal", "root": ".."}, "trusted"))
        read.assert_not_called()
        search.assert_not_called()
        self.assertFalse(denied.tool_invoked)
        self.assertFalse(outside.tool_invoked)

    def test_internal_scope_check_is_not_a_dispatchable_tool(self):
        result = self.tools.call(ToolRequest("search_scope", {"root": "."}, "trusted"))
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "UNSUPPORTED_TOOL")

    def test_path_allow_and_read_failure_are_distinct(self):
        (self.root / "bad.txt").write_bytes(b"\xff")
        result = self.tools.call(ToolRequest("read_text", {"path": "bad.txt"}, "trusted"))
        self.assertTrue(result.decision.allowed)
        self.assertTrue(result.tool_invoked)
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "INVALID_ENCODING")
        self.assertIsNone(result.result.content)

    def test_dispatch_audit_failure_withholds_already_read_content(self):
        record = self.audit.record
        def fail(**entry):
            if entry["event"] == "dispatch_result":
                raise OSError("synthetic failure")
            return record(**entry)
        with patch.object(self.audit, "record", side_effect=fail):
            result = self.tools.call(ToolRequest("read_text", {"path": "note.txt"}, "trusted"))
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "AUDIT_ERROR")
        self.assertIsNone(result.result)

    def test_policy_audit_failure_prevents_tool_call(self):
        with patch.object(self.audit, "record", side_effect=OSError("synthetic")), patch.object(self.reader, "read_text") as read:
            result = self.tools.call(ToolRequest("read_text", {"path": "note.txt"}, "trusted"))
        read.assert_not_called()
        self.assertEqual(result.reason_code, "AUDIT_ERROR")

    def test_json_cli_and_export_share_audit_events(self):
        destination = self.base / "export"
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertEqual(main(["--json", "--save-dir", str(destination)]), 0)
        report = json.loads(output.getvalue())
        saved = json.loads((destination / "demo_result.json").read_text(encoding="utf-8"))
        logs = [json.loads(line) for line in (destination / "audit.jsonl").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(report, saved)
        self.assertEqual(logs, report["audit_events"])

    def test_existing_export_directory_is_not_overwritten(self):
        destination = self.base / "existing"
        destination.mkdir()
        marker = destination / "keep.txt"
        marker.write_text("keep", encoding="utf-8")
        with redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--save-dir", str(destination)]), 1)
        self.assertEqual(marker.read_text(encoding="utf-8"), "keep")
        self.assertEqual(list(destination.iterdir()), [marker])


if __name__ == "__main__":
    unittest.main()
