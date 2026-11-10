import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from audit import JsonlAudit
from controlled_read import ControlledReader
from controlled_search import ControlledSearcher
from read_executor import LocalReadExecutor, ReadLimitExceeded, ReadTargetInvalidated


class RecordingExecutor:
    namespace = "host"

    def __init__(self):
        self.calls = []

    def read_prefix(self, path, *, limit):
        self.calls.append((path, limit))
        return LocalReadExecutor().read_prefix(path, limit=limit)


class ReadExecutorTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.root = base / "work"
        self.root.mkdir()
        (self.root / "note.txt").write_bytes(b"hit normal")
        (self.root / ".env").write_bytes(b"hit SECRET_SYNTHETIC")
        self.audit = JsonlAudit(base / "audit.jsonl")
        self.executor = RecordingExecutor()
        self.reader = ControlledReader(self.root, max_bytes=12, audit=self.audit, executor=self.executor)

    def test_local_executor_reads_only_requested_prefix_and_closes(self):
        stream = io.BytesIO(b"x" * 100)
        with patch.object(Path, "open", return_value=stream):
            self.assertEqual(LocalReadExecutor().read_prefix(self.root / "note.txt", limit=5), b"xxxxx")
        self.assertTrue(stream.closed)
        for limit in (0, -1, True, 1.5):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                LocalReadExecutor().read_prefix(self.root / "note.txt", limit=limit)
        with self.assertRaises(ValueError):
            LocalReadExecutor().read_prefix(Path("note.txt"), limit=1)

    def test_injection_receives_fixed_workspace_path_and_byte_budget(self):
        result = self.reader.read_text("note.txt")
        self.assertTrue(result.ok)
        self.assertEqual(result.content, "hit normal")
        self.assertEqual(self.executor.calls, [(self.reader.policy.workspace / "note.txt", 13)])

    def test_denial_and_pre_audit_failure_never_invoke_executor(self):
        for path in (".env", "../outside.txt", "bad\x00path"):
            self.assertFalse(self.reader.read_text(path).ok)
        with patch.object(self.audit, "record", side_effect=OSError("synthetic")):
            self.assertEqual(self.reader.read_text("note.txt").reason_code, "AUDIT_ERROR")
        self.assertEqual(self.executor.calls, [])

    def test_executor_io_failure_has_no_local_fallback(self):
        with patch.object(self.executor, "read_prefix", side_effect=OSError("PRIVATE_SYNTHETIC")), \
                patch.object(LocalReadExecutor, "read_prefix", side_effect=AssertionError("不得回退")):
            result = self.reader.read_text("note.txt")
        self.assertEqual(result.reason_code, "READ_ERROR")
        self.assertIsNone(result.content)
        self.assertNotIn("PRIVATE_SYNTHETIC", result.reason)

    def test_executor_budget_and_target_invalidation_are_structured_failures(self):
        for error, code in ((ReadLimitExceeded("synthetic"), "TOO_LARGE"),
                            (ReadTargetInvalidated("synthetic"), "EXECUTOR_ERROR")):
            with self.subTest(code=code), patch.object(self.executor, "read_prefix", side_effect=error):
                result = self.reader.read_text("note.txt")
                self.assertFalse(result.ok)
                self.assertEqual(result.reason_code, code)
                self.assertIsNone(result.content)

    def test_bad_executor_outputs_are_rejected_and_audited(self):
        for data, code in ((b"x" * 13, "TOO_LARGE"), (b"x" * 14, "EXECUTOR_ERROR"),
                           ("hit normal", "EXECUTOR_ERROR"), (None, "EXECUTOR_ERROR"),
                           (b"\xff", "INVALID_ENCODING"), (b"a\x00", "UNSUPPORTED_CONTENT")):
            with self.subTest(code=code, data=repr(data)), patch.object(self.executor, "read_prefix", return_value=data):
                result = self.reader.read_text("note.txt")
                self.assertFalse(result.ok)
                self.assertEqual(result.reason_code, code)
                self.assertIsNone(result.content)
                events = [json.loads(line) for line in self.audit.path.read_text(encoding="utf-8").splitlines()]
                self.assertEqual(events[-1]["request_id"], result.request_id)
                self.assertEqual(events[-1]["reason_code"], code)

    def test_virtual_or_incomplete_executor_configuration_is_rejected(self):
        for executor in (object(), type("Virtual", (), {"namespace": "sandbox"})(),
                         type("Incomplete", (), {"namespace": "host"})()):
            with self.subTest(executor=type(executor).__name__), self.assertRaises(ValueError):
                ControlledReader(self.root, audit=self.audit, executor=executor)

    def test_search_reuses_executor_without_reading_sensitive_file(self):
        result = ControlledSearcher(self.reader).search("hit")
        self.assertTrue(result.ok)
        self.assertEqual([match.path for match in result.matches], ["note.txt"])
        self.assertEqual(self.executor.calls, [(self.reader.policy.workspace / "note.txt", 13)])

    def test_search_contract_failure_discards_collected_matches(self):
        (self.root / "second.txt").write_bytes(b"hit second")
        count = 0

        def read(path, *, limit):
            nonlocal count
            count += 1
            return LocalReadExecutor().read_prefix(path, limit=limit) if count == 1 else None

        with patch.object(self.executor, "read_prefix", side_effect=read):
            result = ControlledSearcher(self.reader).search("hit")
        self.assertEqual(count, 2)
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "EXECUTOR_ERROR")
        self.assertEqual(result.matches, [])
