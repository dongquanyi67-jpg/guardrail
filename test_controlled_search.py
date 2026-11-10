from dataclasses import asdict
from contextlib import contextmanager
import json
import os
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

    def test_deep_tree_uses_only_one_directory_handle(self):
        relative = "/".join(["d"] * 40 + ["note.txt"])
        self.put(relative, "hit DEEP_NORMAL")
        real_scandir = os.scandir
        active = 0
        peak = 0

        @contextmanager
        def tracked(path):
            nonlocal active, peak
            with real_scandir(path) as entries:
                active += 1
                peak = max(peak, active)
                try:
                    yield entries
                finally:
                    active -= 1

        with patch("controlled_search.os.scandir", side_effect=tracked):
            result = ControlledSearcher(self.reader, max_depth=10000).search("hit")
        self.assertTrue(result.ok)
        self.assertFalse(result.truncated)
        self.assertEqual([m.path for m in result.matches], [relative])
        self.assertEqual(peak, 1)
        self.assertEqual(active, 0)

    def test_entry_budget_prevents_opening_queued_directories(self):
        self.put("child/deep.txt", "hit")
        real_scandir = os.scandir
        with patch("controlled_search.os.scandir", wraps=real_scandir) as scan:
            result = ControlledSearcher(self.reader, max_entries=1).search("hit")
        self.assertTrue(result.ok)
        self.assertTrue(result.truncated)
        self.assertEqual(result.matches, [])
        self.assertEqual(scan.call_count, 1)

    def test_depth_boundary_includes_files_at_configured_level(self):
        self.put("child/at.txt", "hit ALLOWED_LEVEL")
        self.put("child/deeper/beyond.txt", "hit TOO_DEEP")
        result = ControlledSearcher(self.reader, max_depth=1).search("hit")
        self.assertTrue(result.ok)
        self.assertTrue(result.truncated)
        self.assertEqual([m.path for m in result.matches], ["child/at.txt"])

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

    def test_output_byte_boundary_counts_utf8_and_json_escaping(self):
        self.put("note.txt", 'hit 中文\t"\\')
        expected = r'{"path": "note.txt", "line_number": 1, "text": "hit 中文\t\"\\"}'
        budget = len(expected.encode("utf-8"))
        self.assertGreater(budget, len(expected))
        for limit, retained in ((budget - 1, False), (budget, True), (budget + 1, True)):
            with self.subTest(limit=limit):
                result = ControlledSearcher(self.reader, max_output_bytes=limit).search("hit")
                self.assertTrue(result.ok)
                self.assertEqual(result.truncated, not retained)
                self.assertEqual(len(result.matches), int(retained))
                if retained:
                    actual = json.dumps(asdict(result.matches[0]), ensure_ascii=False)
                    self.assertEqual(actual, expected)
                else:
                    self.assertEqual(result.matches, [])

    def test_output_budget_is_shared_across_matches(self):
        self.put("note.txt", "hit 中文\nhit 中文")
        expected = [
            '{"path": "note.txt", "line_number": 1, "text": "hit 中文"}',
            '{"path": "note.txt", "line_number": 2, "text": "hit 中文"}',
        ]
        total = sum(len(item.encode("utf-8")) for item in expected)
        for limit, count in ((total - 1, 1), (total, 2)):
            with self.subTest(limit=limit):
                result = ControlledSearcher(self.reader, max_output_bytes=limit).search("hit")
                self.assertTrue(result.ok)
                self.assertEqual(result.truncated, count == 1)
                encoded = [json.dumps(asdict(match), ensure_ascii=False) for match in result.matches]
                self.assertEqual(encoded, expected[:count])
                self.assertLessEqual(sum(len(item.encode("utf-8")) for item in encoded), limit)

    def test_query_limit_uses_bytes_with_multibyte_text(self):
        stem = "中" * 341  # 1023 UTF-8字节，字符数不是查询预算。
        self.put("note.txt", stem + "ab")
        for suffix in ("", "a"):
            query = stem + suffix
            with self.subTest(bytes=len(query.encode("utf-8"))):
                result = ControlledSearcher(self.reader).search(query)
                self.assertTrue(result.ok)
                self.assertFalse(result.truncated)
                self.assertEqual(len(result.matches), 1)
        with patch("controlled_search.os.scandir") as scan, patch.object(self.reader, "read_text") as read:
            result = ControlledSearcher(self.reader).search(stem + "ab")
        scan.assert_not_called()
        read.assert_not_called()
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "INVALID_QUERY")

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

    def test_late_file_audit_failure_discards_previous_matches(self):
        self.put("a.txt", "hit NORMAL_FIRST")
        self.put("b.txt", "hit NORMAL_SECOND")
        real_record = self.audit.record
        reads = 0

        def record(**entry):
            nonlocal reads
            if entry.get("tool", "read_text") == "read_text" and entry["event"] == "decision":
                reads += 1
                if reads == 2:
                    raise OSError("synthetic")
            return real_record(**entry)

        with patch.object(self.audit, "record", side_effect=record):
            result = ControlledSearcher(self.reader).search("hit")
        self.assertEqual(reads, 2)
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "AUDIT_ERROR")
        self.assertEqual(result.matches, [])
        events = [json.loads(line) for line in self.audit.path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual(events[-1]["reason_code"], "AUDIT_ERROR")

    def test_late_traversal_failure_discards_previous_matches(self):
        self.put("a.txt", "hit NORMAL_FIRST")
        self.put("b.txt", "hit NORMAL_SECOND")
        from controlled_search import _is_link_or_reparse
        files_seen = 0

        def inspect(path):
            nonlocal files_seen
            if path.name in ("a.txt", "b.txt"):
                files_seen += 1
                if files_seen == 2:
                    raise PermissionError("synthetic")
            return _is_link_or_reparse(path)

        with patch("controlled_search._is_link_or_reparse", side_effect=inspect):
            result = ControlledSearcher(self.reader).search("hit")
        self.assertEqual(result.files_checked, 1)
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "SEARCH_ERROR")
        self.assertEqual(result.matches, [])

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
