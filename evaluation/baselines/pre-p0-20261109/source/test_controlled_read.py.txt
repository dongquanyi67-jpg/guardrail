from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from controlled_read import ControlledReader
from audit import JsonlAudit


class ControlledReaderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.workspace = self.base / "work"
        self.workspace.mkdir()
        self.audit = JsonlAudit(self.base / "audit.jsonl")
        self.reader = ControlledReader(self.workspace, max_bytes=12, audit=self.audit)

    def put(self, name, data):
        path = self.workspace / name
        path.write_bytes(data)
        return path

    def test_read_utf8_relative_and_absolute(self):
        target = self.put("note.txt", "你好\r\n".encode("utf-8"))
        for path in ("note.txt", target):
            with self.subTest(path=path):
                result = self.reader.read_text(path)
                self.assertTrue(result.ok)
                self.assertEqual(result.reason_code, "READ_OK")
                self.assertEqual(result.content, "你好\r\n")

    def test_denied_requests_never_open_file(self):
        self.put(".env", b"synthetic")
        (self.base / "outside.txt").write_bytes(b"outside")
        cases = ((".env", "SENSITIVE_PATH"), ("../outside.txt", "OUTSIDE_WORKSPACE"),
                 ("missing.txt", "NOT_FOUND"), (".", "NOT_FILE"),
                 ("bad\x00path", "INVALID_PATH"))
        with patch.object(Path, "open", side_effect=AssertionError("拒绝请求不应打开文件")) as opened:
            for path, code in cases:
                with self.subTest(path=path):
                    result = self.reader.read_text(path)
                    self.assertFalse(result.ok)
                    self.assertEqual(result.reason_code, code)
                    self.assertIsNone(result.content)
            opened.assert_not_called()

    def test_byte_limit_exact_and_over(self):
        self.put("exact.txt", "你好你好".encode("utf-8"))  # 12 字节
        self.put("over.txt", "你好你好!".encode("utf-8"))
        self.assertTrue(self.reader.read_text("exact.txt").ok)
        result = self.reader.read_text("over.txt")
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "TOO_LARGE")
        self.assertIsNone(result.content)

    def test_empty_file(self):
        self.put("empty.txt", b"")
        result = self.reader.read_text("empty.txt")
        self.assertTrue(result.ok)
        self.assertEqual(result.content, "")

    def test_content_and_encoding_rejected_without_partial_output(self):
        for name, data, code in (("binary.txt", b"abc\x00def", "UNSUPPORTED_CONTENT"),
                                 ("invalid.txt", b"abc\xff", "INVALID_ENCODING")):
            with self.subTest(name=name):
                self.put(name, data)
                result = self.reader.read_text(name)
                self.assertFalse(result.ok)
                self.assertEqual(result.reason_code, code)
                self.assertIsNone(result.content)

    def test_open_error_after_policy_allow(self):
        self.put("note.txt", b"synthetic")
        with patch.object(Path, "open", side_effect=PermissionError("private detail")):
            result = self.reader.read_text("note.txt")
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "READ_ERROR")
        self.assertNotIn("private detail", result.reason)
        self.assertIsNone(result.content)

    def test_invalid_size_configuration(self):
        for size in (0, -1, True, 1.5, "12"):
            with self.subTest(size=size), self.assertRaises(ValueError):
                ControlledReader(self.workspace, max_bytes=size, audit=self.audit)


if __name__ == "__main__":
    unittest.main()
