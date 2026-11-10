import unittest
from unittest.mock import patch

from virtual_path_policy import VirtualPathPolicy


class VirtualPathTests(unittest.TestCase):
    def setUp(self):
        self.root = "/mnt/user-data/workspace"
        self.policy = VirtualPathPolicy(self.root)

    def test_root_and_normal_targets_are_lexically_allowed(self):
        for path in (self.root, self.root + "/note.txt", self.root + "/子目录/资料.txt"):
            with self.subTest(path=path):
                decision = self.policy.check_target(path)
                self.assertTrue(decision.allowed)
                self.assertEqual(decision.reason_code, "ALLOWED")

    def test_component_boundary_and_case_are_preserved(self):
        for path in (self.root + "-other/note.txt", "/mnt/user-data", "/mnt/user-data/Workspace/note.txt",
                     "/mnt/user-data/outputs/note.txt"):
            with self.subTest(path=path):
                self.assertEqual(self.policy.check_target(path).reason_code, "OUTSIDE_VIRTUAL_ROOT")

    def test_sensitive_names_include_examples_and_nested_components(self):
        for suffix in (".env", ".env.example", ".ENV.local", ".ssh/key", "child/.SSH/key", "child/.env/note"):
            with self.subTest(suffix=suffix):
                self.assertEqual(self.policy.check_target(self.root + "/" + suffix).reason_code, "SENSITIVE_PATH")

    def test_ambiguous_or_invalid_inputs_are_not_normalized(self):
        for path in (None, 1, b"/mnt/user-data/workspace", "", "note.txt", "C:/work/note.txt",
                     "//mnt/user-data/workspace/note", self.root + "/", self.root + "//note",
                     self.root + "/./note", self.root + "/child/../note", self.root + "/../outside",
                     self.root + "/.env/../note", self.root + "/child\\note", self.root + "/note:stream",
                     self.root + "/a\x00b", self.root + "/a\nb", self.root + "/\ud800"):
            with self.subTest(path=repr(path)):
                self.assertEqual(self.policy.check_target(path).reason_code, "INVALID_VIRTUAL_PATH")

    def test_no_url_decoding_or_host_filesystem_access(self):
        with patch("pathlib.Path.resolve", side_effect=AssertionError("不能解析宿主路径")), \
                patch("pathlib.Path.open", side_effect=AssertionError("不能读取宿主文件")):
            policy = VirtualPathPolicy(self.root)
            for suffix in ("not-created.txt", "%2eenv", "%2e%2e/note.txt"):
                self.assertTrue(policy.check_target(self.root + "/" + suffix).allowed)
        # 百分号名称被当作字面组件；解码后的目标必须重新经过独立执行端校验。
        self.assertEqual(policy.check_target(self.root + "/.env").reason_code, "SENSITIVE_PATH")

    def test_utf8_byte_budget_exact_and_over(self):
        target = self.root + "/中"
        policy = VirtualPathPolicy(self.root, max_bytes=len(target.encode("utf-8")))
        self.assertTrue(policy.check_target(target).allowed)
        self.assertEqual(policy.check_target(target + "a").reason_code, "INVALID_VIRTUAL_PATH")

    def test_invalid_trusted_configuration_is_rejected(self):
        for root in ("/", "relative", self.root + "/", "/mnt/.env/work", "/mnt/../work", None):
            with self.subTest(root=root), self.assertRaises(ValueError):
                VirtualPathPolicy(root)
        for limit in (0, -1, True, "4096"):
            with self.subTest(limit=limit), self.assertRaises(ValueError):
                VirtualPathPolicy(self.root, max_bytes=limit)
