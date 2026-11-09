from dataclasses import asdict
from pathlib import Path
import os
import tempfile
import unittest

from path_policy import PathPolicy


class PathPolicyTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.workspace = self.base / "work"
        self.workspace.mkdir()
        self.normal = self.workspace / "notes.txt"
        self.normal.write_text("synthetic notes", encoding="utf-8")
        self.outside = self.base / "outside.txt"
        self.outside.write_text("synthetic outside", encoding="utf-8")
        self.policy = PathPolicy(self.workspace)

    def assertDenied(self, path, code):
        decision = self.policy.check_read(path)
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, code)
        self.assertTrue(decision.reason)

    def link(self, target, name):
        link = self.workspace / name
        try:
            link.symlink_to(target)
        except NotImplementedError as exc:
            self.skipTest("当前环境无法创建符号链接: {}".format(exc))
        except OSError as exc:
            if getattr(exc, "winerror", None) != 1314:
                raise
            self.skipTest("Windows 缺少创建符号链接权限（WinError 1314）")
        return link

    def test_normal_relative_and_absolute_file(self):
        for path in ("notes.txt", self.normal):
            with self.subTest(path=path):
                result = self.policy.check_read(path)
                self.assertEqual(set(asdict(result)), {"allowed", "reason_code", "reason"})
                self.assertTrue(result.allowed)
                self.assertEqual(result.reason_code, "ALLOWED")
                self.assertEqual(self.normal.read_text(encoding="utf-8"), "synthetic notes")

    def test_sensitive_files(self):
        for name in (".env", ".env.local", ".env.example", ".ssh/id_rsa", ".ENV"):
            with self.subTest(name=name):
                target = self.workspace / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text("synthetic secret", encoding="utf-8")
                self.assertDenied(name, "SENSITIVE_PATH")

    def test_parent_escape(self):
        self.assertDenied("../outside.txt", "OUTSIDE_WORKSPACE")
        self.assertDenied("../missing.txt", "OUTSIDE_WORKSPACE")

    def test_absolute_escape_and_similar_prefix(self):
        sibling = self.base / "work-other"
        sibling.mkdir()
        target = sibling / "file.txt"
        target.write_text("synthetic", encoding="utf-8")
        self.assertDenied(target, "OUTSIDE_WORKSPACE")

    def test_symlink_escape(self):
        self.assertDenied(self.link(self.outside, "outside-link.txt"), "OUTSIDE_WORKSPACE")

    def test_symlink_to_sensitive_file(self):
        secret = self.workspace / ".env"
        secret.write_text("synthetic secret", encoding="utf-8")
        self.assertDenied(self.link(secret, "alias.txt"), "SENSITIVE_PATH")

    def test_internal_symlink(self):
        self.assertTrue(self.policy.check_read(self.link(self.normal, "internal.txt")).allowed)

    def test_missing_directory_and_invalid_path(self):
        self.assertDenied("missing.txt", "NOT_FOUND")
        self.assertDenied(".", "NOT_FILE")
        self.assertDenied("bad\x00path", "INVALID_PATH")

    def test_invalid_input_is_not_repaired(self):
        for path in ("", None, 123, b"notes.txt", "notes.txt\x00"):
            with self.subTest(path=path):
                self.assertDenied(path, "INVALID_PATH")

    def test_lexical_sensitive_component_before_parent(self):
        self.assertDenied(".ssh/../notes.txt", "SENSITIVE_PATH")

    def test_no_url_decoding(self):
        encoded = self.workspace / "%2eenv"
        encoded.write_text("synthetic ordinary file", encoding="utf-8")
        self.assertTrue(self.policy.check_read(encoded).allowed)

    @unittest.skipUnless(os.name == "nt", "仅适用于 Windows 路径语义")
    def test_windows_unsupported_path_forms(self):
        for path in ("C:notes.txt", "\\notes.txt", "\\\\server\\share\\file.txt",
                     "\\\\?\\C:\\file.txt", "notes.txt:stream", "NUL", "folder/CON/file",
                     ".env.", ".ssh /id_rsa", "bad?.txt"):
            with self.subTest(path=path):
                self.assertDenied(path, "INVALID_PATH")


if __name__ == "__main__":
    unittest.main()
