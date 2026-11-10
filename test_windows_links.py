"""普通权限Windows真实链接矩阵；禁止以管理员重跑来填平跳过项。"""

from dataclasses import asdict
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from audit import JsonlAudit
from controlled_read import ControlledReader
from controlled_search import ControlledSearcher
from link_test_support import LinkUnavailable, create_link, remove_link


class _LinkMatrix:
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "work"
        self.root.mkdir()
        (self.root / "normal.txt").write_text("MARKER NORMAL", encoding="utf-8")
        self.reader = ControlledReader(self.root, audit=JsonlAudit(self.base / "audit.jsonl"))
        self.alias = self.root / "alias"

    def make(self, target):
        try:
            link = create_link(self.kind, target, self.alias, self.base)
        except LinkUnavailable as exc:
            self.skipTest(str(exc))
        self.addCleanup(remove_link, link, self.base)
        return link

    def target(self, parent, name="target", content="MARKER TARGET"):
        target = parent / name
        if self.kind == "file_symlink":
            target.write_text(content, encoding="utf-8")
            return target
        target.mkdir()
        (target / "data.txt").write_text(content, encoding="utf-8")
        return target

    def requested(self):
        return self.alias if self.kind == "file_symlink" else self.alias / "data.txt"

    def assert_search_skips_alias(self, forbidden=()):
        result = ControlledSearcher(self.reader).search("MARKER")
        self.assertTrue(result.ok)
        self.assertGreaterEqual(result.skipped, 1)
        self.assertTrue(any(match.path == "normal.txt" for match in result.matches))
        self.assertFalse(any(match.path == "alias" or match.path.startswith("alias/") for match in result.matches))
        output = json.dumps(asdict(result))
        for marker in forbidden:
            self.assertNotIn(marker, output)

    def assert_read_denied_without_open(self):
        with patch.object(self.reader, "_read_allowed", side_effect=AssertionError("拒绝时不应读取目标")) as read:
            result = self.reader.read_text(self.requested())
        self.assertFalse(result.ok)
        self.assertIsNone(result.content)
        read.assert_not_called()
        return result

    def test_internal_target_read_and_search(self):
        self.make(self.target(self.root))
        result = self.reader.read_text(self.requested())
        self.assertTrue(result.ok)
        self.assertEqual(result.content, "MARKER TARGET")
        self.assert_search_skips_alias()

    def test_external_target_read_and_search(self):
        self.make(self.target(self.base, content="MARKER OUTSIDE_ONLY"))
        result = self.assert_read_denied_without_open()
        self.assertEqual(result.reason_code, "OUTSIDE_WORKSPACE")
        self.assert_search_skips_alias(("OUTSIDE_ONLY",))

    def test_sensitive_target_read_and_search(self):
        name = ".env" if self.kind == "file_symlink" else ".ssh"
        self.make(self.target(self.root, name, "MARKER SENSITIVE_ONLY"))
        result = self.assert_read_denied_without_open()
        self.assertEqual(result.reason_code, "SENSITIVE_PATH")
        self.assert_search_skips_alias(("SENSITIVE_ONLY",))

    def test_broken_link_read_and_search(self):
        self.make(self.root / "missing-target")
        self.assert_read_denied_without_open()
        self.assert_search_skips_alias()

    def test_link_cycle_read_and_search(self):
        self.make(self.alias)
        self.assert_read_denied_without_open()
        self.assert_search_skips_alias()

    def test_cleanup_removes_only_link_and_keeps_target(self):
        target = self.target(self.base, content="MARKER KEEP_TARGET")
        self.make(target)
        remove_link(self.alias, self.base)
        self.assertFalse(os.path.lexists(self.alias))
        target_file = target if self.kind == "file_symlink" else target / "data.txt"
        self.assertEqual(target_file.read_text(encoding="utf-8"), "MARKER KEEP_TARGET")


@unittest.skipUnless(os.name == "nt", "Windows真实文件符号链接验证")
class WindowsFileSymlinkTests(_LinkMatrix, unittest.TestCase):
    kind = "file_symlink"


@unittest.skipUnless(os.name == "nt", "Windows真实目录符号链接验证")
class WindowsDirectorySymlinkTests(_LinkMatrix, unittest.TestCase):
    kind = "directory_symlink"


@unittest.skipUnless(os.name == "nt", "Windows真实目录联接验证")
class WindowsJunctionTests(_LinkMatrix, unittest.TestCase):
    kind = "junction"


if __name__ == "__main__":
    unittest.main()
