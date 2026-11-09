from dataclasses import asdict
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from audit import JsonlAudit
from controlled_read import ControlledReader
from controlled_search import ControlledSearcher
from path_policy import PathDecision


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "work"
        self.root.mkdir()
        self.audit = JsonlAudit(self.base / "audit.jsonl")
        self.reader = ControlledReader(self.root, audit=self.audit)

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_mixed_directory_keeps_normal_results_without_sensitive_content(self):
        self.put("note.txt", "first\nmarker NORMAL\n")
        self.put("sub/data.txt", "marker CHILD")
        self.put(".env", "marker SECRET_ENV")
        self.put(".env.example", "marker SECRET_EXAMPLE")
        self.put(".ssh/key", "marker SECRET_SSH")
        real_read = self.reader._read_allowed

        def guarded(path):
            self.assertNotIn(".env", str(path))
            self.assertNotIn(".ssh", str(path))
            return real_read(path)

        with patch.object(self.reader, "_read_allowed", side_effect=guarded):
            result = ControlledSearcher(self.reader).search("marker")
        self.assertTrue(result.ok)
        self.assertEqual({m.path for m in result.matches}, {"note.txt", "sub/data.txt"})
        self.assertEqual(next(m.line_number for m in result.matches if m.path == "note.txt"), 2)
        raw = json.dumps(asdict(result)) + self.audit.path.read_text(encoding="utf-8")
        for secret in ("SECRET_ENV", "SECRET_EXAMPLE", "SECRET_SSH"):
            self.assertNotIn(secret, raw)
        events = [json.loads(line) for line in self.audit.path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e["event"] for e in events if e["request_id"] == result.request_id],
                         ["decision", "result"])

    def test_depth_limit(self):
        self.put("top.txt", "hit")
        self.put("child/deep.txt", "hit")
        result = ControlledSearcher(self.reader, max_depth=0).search("hit")
        self.assertEqual([m.path for m in result.matches], ["top.txt"])
        self.assertTrue(result.truncated)

    def test_file_and_entry_limits(self):
        for i in range(3):
            self.put("file{}.txt".format(i), "hit")
        for limits in ({"max_files": 1}, {"max_entries": 1}):
            with self.subTest(limits=limits):
                result = ControlledSearcher(self.reader, **limits).search("hit")
                self.assertTrue(result.ok)
                self.assertTrue(result.truncated)
                self.assertEqual(result.files_checked, 1)
                self.assertEqual(len(result.matches), 1)

    def test_match_and_output_limits(self):
        self.put("a.txt", "hit\nhit\nhit")
        result = ControlledSearcher(self.reader, max_matches=1).search("hit")
        self.assertEqual(len(result.matches), 1)
        self.assertTrue(result.truncated)
        result = ControlledSearcher(self.reader, max_output_bytes=1).search("hit")
        self.assertEqual(result.matches, [])
        self.assertTrue(result.truncated)

    def test_invalid_query_does_not_traverse(self):
        for query in ("", None, "a\x00", "x" * 1025, "\ud800"):
            with self.subTest(query=repr(query)), patch("controlled_search.os.scandir") as scan:
                result = ControlledSearcher(self.reader).search(query)
                self.assertFalse(result.ok)
                self.assertEqual(result.reason_code, "INVALID_QUERY")
                scan.assert_not_called()

    def test_bad_encoding_is_skipped_and_no_match_is_success(self):
        (self.root / "binary.txt").write_bytes(b"\xff")
        self.put("a.txt", "normal")
        result = ControlledSearcher(self.reader).search("absent")
        self.assertTrue(result.ok)
        self.assertEqual(result.matches, [])
        self.assertEqual(result.skipped, 1)

    def test_audit_failure_discards_search_output(self):
        self.put("a.txt", "hit")
        real_record = self.audit.record

        def fail(**entry):
            if entry.get("tool") == "search_text" and entry["event"] == "result":
                raise OSError("synthetic")
            real_record(**entry)

        with patch.object(self.audit, "record", side_effect=fail):
            result = ControlledSearcher(self.reader).search("hit")
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "AUDIT_ERROR")
        self.assertEqual(result.matches, [])

    def test_traversal_failure_is_not_silently_complete(self):
        with patch("controlled_search.os.scandir", side_effect=PermissionError("synthetic")):
            result = ControlledSearcher(self.reader).search("hit")
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "SEARCH_ERROR")
        self.assertEqual(result.matches, [])

    def test_pre_search_audit_failure_prevents_traversal(self):
        with patch.object(self.audit, "record", side_effect=OSError("synthetic")), \
                patch("controlled_search.os.scandir") as scan:
            result = ControlledSearcher(self.reader).search("hit")
        scan.assert_not_called()
        self.assertEqual(result.reason_code, "AUDIT_ERROR")
        self.assertFalse(result.ok)

    def test_per_file_audit_failure_stops_search(self):
        self.put("a.txt", "hit")
        real_record = self.audit.record

        def fail(**entry):
            if entry.get("tool", "read_text") == "read_text":
                raise OSError("synthetic")
            real_record(**entry)

        with patch.object(self.audit, "record", side_effect=fail), \
                patch.object(self.reader, "_read_allowed") as read:
            result = ControlledSearcher(self.reader).search("hit")
        read.assert_not_called()
        self.assertFalse(result.ok)
        self.assertEqual(result.matches, [])

    def test_symlink_is_not_followed(self):
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "secret.txt").write_text("hit SECRET_LINK", encoding="utf-8")
        try:
            (self.root / "alias").symlink_to(outside, target_is_directory=True)
        except NotImplementedError:
            self.skipTest("符号链接 API 未实现")
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            self.skipTest("WinError 1314：无法创建符号链接")
        result = ControlledSearcher(self.reader).search("hit")
        self.assertTrue(result.ok)
        self.assertEqual(result.matches, [])
        self.assertEqual(result.skipped, 1)

    def test_invalid_limits(self):
        for config in ({"max_depth": -1}, {"max_files": 0}, {"max_entries": True},
                       {"max_matches": 1.5}, {"max_output_bytes": 0}):
            with self.subTest(config=config), self.assertRaises(ValueError):
                ControlledSearcher(self.reader, **config)

    def test_access_guard_denies_files_and_directories_before_access(self):
        self.put("normal.txt", "hit normal")
        self.put("private.txt", "hit PRIVATE_MARKER")
        self.put("closed/deep.txt", "hit CLOSED_MARKER")
        seen = []
        def guard(path, directory):
            seen.append((path.name, directory))
            return PathDecision(path.name not in ("private.txt", "closed"), "NATIVE_TEST", "synthetic")
        real_read = self.reader._read_allowed
        def read(path):
            self.assertNotIn(path.name, ("private.txt", "deep.txt"))
            return real_read(path)
        with patch.object(self.reader, "_read_allowed", side_effect=read):
            result = ControlledSearcher(self.reader, access_guard=guard).search("hit")
        self.assertTrue(result.ok)
        self.assertEqual([m.path for m in result.matches], ["normal.txt"])
        self.assertEqual(result.skipped, 2)
        self.assertNotIn(("deep.txt", False), seen)
        events = [json.loads(line) for line in self.audit.path.read_text(encoding="utf-8").splitlines()]
        access = [e for e in events if e["event"] == "access_decision"]
        self.assertEqual({e["request_id"] for e in access}, {result.request_id})
        self.assertEqual(sum(not e["allowed"] for e in access), 2)

    def test_guard_failure_does_not_return_collected_matches(self):
        self.put("a.txt", "hit")
        def guard(path, directory):
            if not directory:
                raise OSError("synthetic native guard failure")
            return PathDecision(True, "ALLOWED", "synthetic")
        result = ControlledSearcher(self.reader, access_guard=guard).search("hit")
        self.assertFalse(result.ok)
        self.assertEqual(result.matches, [])

    def test_access_decision_audit_failure_prevents_file_read(self):
        self.put("a.txt", "hit")
        real_record = self.audit.record
        def record(**entry):
            if entry["event"] == "access_decision":
                raise OSError("synthetic audit failure")
            return real_record(**entry)
        with patch.object(self.audit, "record", side_effect=record), \
                patch.object(self.reader, "_read_allowed") as read:
            result = ControlledSearcher(self.reader, access_guard=lambda p, d: PathDecision(True, "ALLOWED", "synthetic")).search("hit")
        read.assert_not_called()
        self.assertFalse(result.ok)
        self.assertEqual(result.matches, [])


if __name__ == "__main__":
    unittest.main()
