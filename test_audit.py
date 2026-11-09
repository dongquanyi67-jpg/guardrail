import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from audit import JsonlAudit, POLICY_VERSION
from controlled_read import ControlledReader


class AuditTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.workspace = self.base / "work"
        self.workspace.mkdir()
        self.log_path = self.base / "audit.jsonl"
        self.audit = JsonlAudit(self.log_path)
        self.reader = ControlledReader(self.workspace, max_bytes=32, audit=self.audit)
        (self.workspace / "note.txt").write_text("NORMAL_SYNTHETIC_MARKER", encoding="utf-8")
        (self.workspace / ".env").write_text("SECRET_SYNTHETIC_MARKER", encoding="utf-8")
        (self.base / "outside.txt").write_text("OUTSIDE_SYNTHETIC_MARKER", encoding="utf-8")

    def entries(self):
        return [json.loads(line) for line in self.log_path.read_text(encoding="utf-8").splitlines()]

    def test_success_and_denials_are_traceable_without_raw_data(self):
        results = [self.reader.read_text(path) for path in
                   ("note.txt", ".env", "../outside.txt", "token=PRIVATE_PARAMETER\x00")]
        entries = self.entries()
        self.assertEqual(len(entries), 5)  # 成功：decision + result；拒绝：decision
        self.assertEqual(len({r.request_id for r in results}), 4)
        for result in results:
            events = [e for e in entries if e["request_id"] == result.request_id]
            self.assertTrue(events)
            self.assertEqual(events[-1]["reason_code"], result.reason_code)
            self.assertEqual(events[-1]["allowed"], result.ok)
        expected_keys = {"schema_version", "timestamp_utc", "request_id", "tool", "event",
                         "allowed", "reason_code", "policy_version", "elapsed_ms"}
        for entry in entries:
            self.assertEqual(set(entry), expected_keys)
            self.assertEqual(entry["policy_version"], POLICY_VERSION)
            self.assertEqual(entry["tool"], "read_text")
            self.assertGreaterEqual(entry["elapsed_ms"], 0)
        raw = self.log_path.read_text(encoding="utf-8")
        for private in ("NORMAL_SYNTHETIC_MARKER", "SECRET_SYNTHETIC_MARKER",
                        "OUTSIDE_SYNTHETIC_MARKER", "PRIVATE_PARAMETER", "note.txt",
                        str(self.workspace)):
            self.assertNotIn(private, raw)

    def test_unavailable_log_prevents_opening_target(self):
        # 实际文件系统失败，而非只模拟：父目录不存在。
        reader = ControlledReader(self.workspace, audit=JsonlAudit(self.base / "missing" / "audit.jsonl"))
        with patch.object(Path, "open", side_effect=AssertionError("不能读取目标")) as opened:
            result = reader.read_text("note.txt")
        opened.assert_not_called()
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "AUDIT_ERROR")
        self.assertTrue(result.request_id)
        self.assertIsNone(result.content)

    def test_result_log_failure_withholds_content(self):
        real_record = self.audit.record

        def fail_result(**entry):
            if entry["event"] == "result":
                raise OSError("synthetic audit failure")
            real_record(**entry)

        with patch.object(self.audit, "record", side_effect=fail_result):
            result = self.reader.read_text("note.txt")
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "AUDIT_ERROR")
        self.assertIsNone(result.content)
        self.assertEqual([e["event"] for e in self.entries()], ["decision"])

    def test_read_failures_are_logged_separately_from_path_allow(self):
        (self.workspace / "large.txt").write_bytes(b"x" * 33)
        (self.workspace / "invalid.txt").write_bytes(b"\xff")
        for path, code in (("large.txt", "TOO_LARGE"), ("invalid.txt", "INVALID_ENCODING")):
            with self.subTest(path=path):
                result = self.reader.read_text(path)
                events = [e for e in self.entries() if e["request_id"] == result.request_id]
                self.assertEqual([e["event"] for e in events], ["decision", "result"])
                self.assertTrue(events[0]["allowed"])
                self.assertFalse(events[1]["allowed"])
                self.assertEqual(events[1]["reason_code"], code)

    def test_flush_failure_is_not_silently_ignored(self):
        with patch("audit.open") as opened:
            stream = opened.return_value.__enter__.return_value
            stream.write.side_effect = lambda line: len(line)
            stream.flush.side_effect = OSError("synthetic flush failure")
            with patch.object(Path, "open", side_effect=AssertionError("不能读取目标")) as target:
                result = self.reader.read_text("note.txt")
        target.assert_not_called()
        self.assertEqual(result.reason_code, "AUDIT_ERROR")

    def test_audit_cannot_be_in_readable_workspace(self):
        with self.assertRaises(ValueError):
            ControlledReader(self.workspace, audit=JsonlAudit(self.workspace / "audit.jsonl"))

    def test_unexpected_programming_errors_are_not_swallowed(self):
        with patch.object(self.audit, "record", side_effect=RuntimeError("synthetic bug")):
            with self.assertRaises(RuntimeError):
                self.reader.read_text("note.txt")


if __name__ == "__main__":
    unittest.main()
