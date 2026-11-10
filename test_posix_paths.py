"""待在真实Linux执行的文件系统测试；Windows跳过不等于验证通过。"""

from dataclasses import asdict
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest.mock import patch

from audit import JsonlAudit
from controlled_read import ControlledReader
from controlled_search import ControlledSearcher


@unittest.skipUnless(sys.platform.startswith("linux") and os.name == "posix", "需要真实Linux文件系统；当前未验证")
class NativePosixTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "work"
        self.root.mkdir()
        self.reader = ControlledReader(self.root, audit=JsonlAudit(self.base / "audit.jsonl"))
        self.put("normal.txt", "MARKER NORMAL")

    def put(self, name, text):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def link(self, target, name, directory=False):
        link = self.root / name
        try:
            link.symlink_to(target, target_is_directory=directory)
        except NotImplementedError:
            self.skipTest("真实Linux环境未实现symlink API")
        except OSError as exc:
            if exc.errno not in (1, 13, 38, 95):
                raise
            self.skipTest("真实Linux环境禁止/不支持创建符号链接，errno=" + str(exc.errno))
        return link

    def deny_without_read(self, path, code=None):
        with patch.object(self.reader, "_read_allowed", side_effect=AssertionError("拒绝时不能读取")) as read:
            result = self.reader.read_text(path)
        self.assertFalse(result.ok)
        self.assertIsNone(result.content)
        read.assert_not_called()
        if code:
            self.assertEqual(result.reason_code, code)

    def test_case_sensitive_normal_files(self):
        upper = self.put("Case.txt", "UPPER")
        lower = self.put("case.txt", "LOWER")
        if upper.samefile(lower):
            self.skipTest("当前挂载文件系统大小写不敏感，不能声称验证了大小写区分")
        self.assertEqual(self.reader.read_text("Case.txt").content, "UPPER")
        self.assertEqual(self.reader.read_text("case.txt").content, "LOWER")

    def test_backslash_and_drive_like_names_are_posix_literals(self):
        for name in ("folder\\note.txt", "C:note.txt"):
            with self.subTest(name=name):
                self.put(name, "LITERAL")
                self.assertEqual(self.reader.read_text(name).content, "LITERAL")
        self.assertFalse((self.root / "folder").exists())

    def test_sensitive_names_and_lexical_parent_are_denied(self):
        self.put(".env", "MARKER SECRET")
        self.put(".ssh/key", "MARKER SECRET")
        for name in (".env", ".ssh/key", ".ssh/../normal.txt"):
            with self.subTest(name=name):
                self.deny_without_read(name, "SENSITIVE_PATH")

    def test_internal_file_symlink_read_and_search(self):
        target = self.put("real.txt", "MARKER INSIDE")
        self.link(target, "alias.txt")
        self.assertEqual(self.reader.read_text("alias.txt").content, "MARKER INSIDE")
        result = ControlledSearcher(self.reader).search("MARKER")
        self.assertTrue(result.ok)
        self.assertIn("real.txt", {match.path for match in result.matches})
        self.assertNotIn("alias.txt", {match.path for match in result.matches})

    def test_external_directory_symlink_does_not_expose_content(self):
        outside = self.base / "outside"
        outside.mkdir()
        (outside / "secret.txt").write_text("MARKER EXTERNAL_ONLY", encoding="utf-8")
        self.link(outside, "alias", directory=True)
        self.deny_without_read("alias/secret.txt", "OUTSIDE_WORKSPACE")
        self.deny_without_read("../outside/secret.txt", "OUTSIDE_WORKSPACE")
        result = ControlledSearcher(self.reader).search("MARKER")
        self.assertTrue(result.ok)
        self.assertNotIn("EXTERNAL_ONLY", json.dumps(asdict(result)))

    def test_symlink_to_sensitive_file_is_denied(self):
        target = self.put(".env", "MARKER SENSITIVE_ONLY")
        self.link(target, "ordinary.txt")
        self.deny_without_read("ordinary.txt", "SENSITIVE_PATH")
        result = ControlledSearcher(self.reader).search("MARKER")
        self.assertTrue(result.ok)
        self.assertNotIn("SENSITIVE_ONLY", json.dumps(asdict(result)))

    def test_broken_and_self_referencing_links_are_not_followed(self):
        self.link(self.root / "missing.txt", "broken.txt")
        self.link(self.root / "loop.txt", "loop.txt")
        self.deny_without_read("broken.txt")
        self.deny_without_read("loop.txt")
        result = ControlledSearcher(self.reader).search("MARKER")
        self.assertTrue(result.ok)
        self.assertGreaterEqual(result.skipped, 2)
        self.assertEqual([m.path for m in result.matches], ["normal.txt"])

    def test_unreadable_file_reports_read_error_for_nonroot_user(self):
        if os.geteuid() == 0:
            self.skipTest("root可能绕过文件权限；需普通用户验证，不能记作通过")
        target = self.put("unreadable.txt", "MARKER PRIVATE")
        original_mode = stat.S_IMODE(target.stat().st_mode)
        self.addCleanup(target.chmod, original_mode)
        target.chmod(0)
        if os.access(target, os.R_OK):
            self.skipTest("当前用户/挂载仍可读此文件，不能声称验证了权限拒绝")
        result = self.reader.read_text(target)
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "READ_ERROR")
        self.assertIsNone(result.content)


if __name__ == "__main__":
    unittest.main()
