"""真实固定LocalSandbox/Provider；所有数据在临时目录，不创建链接或执行命令。"""

from dataclasses import replace
from contextlib import contextmanager
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from deerflow.config.paths import Paths
from deerflow.sandbox.local.local_sandbox import LocalSandbox, PathMapping
from deerflow.sandbox.local.local_sandbox_provider import LocalSandboxProvider

from audit import JsonlAudit
from deerflow_local_read import DeerFlowLocalReader
from deerflow_local_search import DeerFlowLocalSearcher
from path_policy import PathDecision
from sandbox_binding import MountDeclaration, SandboxContext


class LocalProviderTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name)
        self.root = self.base / "work"
        self.root.mkdir()
        (self.root / "note.txt").write_bytes(b"hit normal")
        (self.root / ".env").write_bytes(b"SECRET_MARKER")
        self.virtual = "/mnt/user-data/workspace"
        self.sandbox = LocalSandbox("local:user-a:thread-a", [PathMapping(self.virtual, str(self.root))])
        self.context = SandboxContext("user-a", "thread-a", self.sandbox.id, "map-v1")
        self.mount = MountDeclaration(self.context, "workspace", self.virtual)
        self.audit = JsonlAudit(self.base / "audit.jsonl")
        self.guard = lambda target, host_path: PathDecision(True, "ALLOWED", "synthetic native permission")
        self.reader = DeerFlowLocalReader(self.sandbox, self.mount, self.root, audit=self.audit,
                                         native_guard=self.guard, sandbox_lookup=lambda context: self.sandbox, max_bytes=12)

    def read(self, path="note.txt", **kwargs):
        return self.reader.read_text(self.virtual + "/" + path, context=kwargs.get("context", self.context),
                                     current_mount=kwargs.get("current_mount", self.mount))

    def test_normal_read_uses_real_bounded_download_not_unbounded_read_file(self):
        read_sizes = []
        real_open = open

        @contextmanager
        def tracked_open(*args, **kwargs):
            with real_open(*args, **kwargs) as stream:
                class ReadProxy:
                    def read(self, size):
                        read_sizes.append(size)
                        return stream.read(size)
                yield ReadProxy()

        with patch.object(self.sandbox, "download_file", wraps=self.sandbox.download_file) as download, \
                patch.object(self.sandbox, "read_file", side_effect=AssertionError("不能无界读取")), \
                patch("deerflow.sandbox.local.local_sandbox.open", side_effect=tracked_open, create=True), \
                patch("subprocess.Popen", side_effect=AssertionError("不能执行命令")):
            result = self.read()
        self.assertTrue(result.ok)
        self.assertEqual(result.content, "hit normal")
        self.assertTrue(result.read_request_id)
        self.assertNotEqual(result.request_id, result.read_request_id)
        download.assert_called_once_with(self.virtual + "/note.txt", max_bytes=12)
        self.assertEqual(read_sizes, [13])  # SDK探测额外一字节，实际read仍在max_bytes+1内。

    def test_sensitive_outside_and_other_identity_do_not_download(self):
        with patch.object(self.sandbox, "download_file", wraps=self.sandbox.download_file) as download:
            self.assertEqual(self.read(".env").reason_code, "SENSITIVE_PATH")
            self.assertEqual(self.read("../note.txt").reason_code, "INVALID_VIRTUAL_PATH")
            self.assertEqual(self.read(context=replace(self.context, principal_id="user-b")).reason_code, "IDENTITY_MISMATCH")
            result = self.reader.read_text(self.virtual + "-other/note.txt", context=self.context, current_mount=self.mount)
            self.assertEqual(result.reason_code, "OUTSIDE_VIRTUAL_ROOT")
        download.assert_not_called()

    def test_native_deny_and_confirmation_never_become_automatic_allow(self):
        with patch.object(self.sandbox, "download_file") as download:
            for code in ("NATIVE_DENIED", "NATIVE_CONFIRMATION_REQUIRED"):
                with self.subTest(code=code), patch.object(self.reader, "native_guard", return_value=PathDecision(False, code, "synthetic")):
                    self.assertEqual(self.read().reason_code, code)
            with patch.object(self.reader, "native_guard", side_effect=PermissionError("PRIVATE_SYNTHETIC")):
                result = self.read()
                self.assertEqual(result.reason_code, "PROVIDER_ERROR")
                self.assertNotIn("PRIVATE_SYNTHETIC", result.reason)
        download.assert_not_called()

    def test_real_download_limits_and_content_validation(self):
        for data, expected in ((b"x" * 12, "READ_OK"), (b"x" * 13, "TOO_LARGE"),
                               (b"x" * 14, "TOO_LARGE"), (b"\xff", "INVALID_ENCODING"),
                               (b"x\x00", "UNSUPPORTED_CONTENT")):
            with self.subTest(expected=expected, size=len(data)):
                (self.root / "note.txt").write_bytes(data)
                result = self.read()
                self.assertEqual(result.reason_code, expected)
                if expected != "READ_OK":
                    self.assertFalse(result.ok)
                    self.assertIsNone(result.content)

    def test_current_declaration_or_actual_mapping_changes_prevent_download(self):
        with patch.object(self.sandbox, "download_file") as download:
            current = replace(self.mount, context=replace(self.context, mapping_version="map-v2"))
            self.assertEqual(self.read(current_mount=current).reason_code, "STALE_BINDING")
            self.sandbox.path_mappings.append(PathMapping(self.virtual + "/nested", str(self.base)))
            self.assertEqual(self.read().reason_code, "PROVIDER_ERROR")
        download.assert_not_called()

    def test_mapping_change_between_policy_and_download_has_no_fallback(self):
        def change_mapping(**entry):
            if entry.get("tool", "read_text") == "read_text" and entry["event"] == "decision":
                self.sandbox.path_mappings.append(PathMapping("/mnt/other", str(self.base)))
        with patch.object(self.audit, "record", side_effect=change_mapping), \
                patch.object(self.sandbox, "download_file") as download:
            result = self.read()
        self.assertEqual(result.reason_code, "EXECUTOR_ERROR")
        self.assertIsNone(result.content)
        download.assert_not_called()

    def test_pre_and_post_bridge_audit_failures_withhold_content(self):
        original = self.audit.record
        for stage in ("decision", "result"):
            def record(**entry):
                if entry.get("tool") == "local_provider_read" and entry["event"] == stage:
                    raise OSError("synthetic")
                return original(**entry)
            with self.subTest(stage=stage), patch.object(self.audit, "record", side_effect=record), \
                    patch.object(self.sandbox, "download_file", wraps=self.sandbox.download_file) as download:
                result = self.read()
                self.assertEqual(result.reason_code, "AUDIT_ERROR")
                self.assertIsNone(result.content)
                self.assertEqual(download.call_count, int(stage == "result"))

    def test_constructor_requires_exact_mapping_identity_and_native_guard(self):
        for changes in ({"sandbox": object()}, {"mount": replace(self.mount, context=replace(self.context, sandbox_id="other"))},
                        {"native_guard": None}, {"sandbox_lookup": None},
                        {"mount": replace(self.mount, virtual_root="/mnt/user-data/workspace-other")}):
            kwargs = dict(sandbox=self.sandbox, mount=self.mount, host_root=self.root, audit=self.audit,
                          native_guard=self.guard, sandbox_lookup=lambda context: self.sandbox)
            kwargs.update(changes)
            with self.subTest(changes=changes), self.assertRaises(ValueError):
                DeerFlowLocalReader(**kwargs)

    def test_real_provider_user_thread_cache_and_reset(self):
        # 仅隔离配置/skills投影：真实acquire、目录映射、get、LRU和reset仍执行。
        paths = Paths(self.base / "provider-data")
        config = SimpleNamespace(skills=SimpleNamespace(container_path="/mnt/skills"))
        with patch.object(LocalSandboxProvider, "_setup_path_mappings", return_value=[]), \
                patch.object(LocalSandboxProvider, "_load_sandbox_environment", return_value={}), \
                patch.object(LocalSandboxProvider, "_ensure_skills_projection", return_value=None), \
                patch("deerflow.config.paths.get_paths", return_value=paths), \
                patch("deerflow.config.get_app_config", return_value=config), \
                patch("deerflow.sandbox.security.get_app_config", return_value=config):
            provider = LocalSandboxProvider(max_cached_threads=2)
            self.addCleanup(provider.reset)
            first = provider.acquire("thread-a", user_id="user-a")
            other = provider.acquire("thread-a", user_id="user-b")
            self.assertNotEqual(first, other)
            self.assertEqual(provider.acquire("thread-a", user_id="user-a"), first)
            first_box = provider.get(first)
            self.assertIsNot(first_box, provider.get(other))
            root = paths.sandbox_work_dir("thread-a", user_id="user-a")
            (root / "note.txt").write_bytes(b"PROVIDER_OK")
            context = replace(self.context, sandbox_id=first)
            mount = replace(self.mount, context=context)
            reader = DeerFlowLocalReader(first_box, mount, root, audit=self.audit, native_guard=self.guard,
                                         sandbox_lookup=lambda context: provider.get(context.sandbox_id))
            result = reader.read_text(self.virtual + "/note.txt", context=context, current_mount=mount)
            self.assertEqual(result.content, "PROVIDER_OK")
            # 固定LocalSandboxProvider没有覆盖默认get_scoped；不能将get(id)当身份授权。
            self.assertIsNone(provider.get_scoped(first, thread_id="thread-a", user_id="user-a"))
            provider.release(first)
            self.assertIs(provider.get(first), first_box)  # release是复用语义，不是撤权。
            provider.get(first)  # get会提升LRU顺序，明确让other成为最旧实例。
            provider.acquire("thread-c", user_id="user-c")
            self.assertIsNone(provider.get(other))
            provider.reset()
            self.assertIsNone(provider.get(first))
            result = reader.read_text(self.virtual + "/note.txt", context=context, current_mount=mount)
            self.assertFalse(result.ok)
            self.assertEqual(result.reason_code, "PROVIDER_ERROR")
            self.assertIsNone(result.content)

    def test_native_permission_receives_actual_host_target(self):
        with patch.object(self.reader, "native_guard", return_value=PathDecision(False, "NATIVE_DENIED", "synthetic")) as guard:
            result = self.read()
        self.assertEqual(result.reason_code, "NATIVE_DENIED")
        bound, host_path = guard.call_args.args
        self.assertEqual(bound.virtual_path, self.virtual + "/note.txt")
        self.assertEqual(host_path, (self.root / "note.txt").resolve())

    def test_nested_mapping_cannot_shadow_the_bound_mount(self):
        sandbox = LocalSandbox(self.sandbox.id, [PathMapping(self.virtual, str(self.root)),
                              PathMapping(self.virtual + "/nested", str(self.base))])
        reader = DeerFlowLocalReader(sandbox, self.mount, self.root, audit=self.audit, native_guard=self.guard,
                                     sandbox_lookup=lambda context: sandbox)
        with patch.object(sandbox, "download_file") as download:
            result = reader.read_text(self.virtual + "/nested/note.txt", context=self.context, current_mount=self.mount)
        self.assertEqual(result.reason_code, "PROVIDER_ERROR")
        download.assert_not_called()

    def test_bridge_audit_uses_ids_without_paths_or_contents(self):
        import json
        result = self.read()
        events = [json.loads(line) for line in self.audit.path.read_text(encoding="utf-8").splitlines()]
        self.assertEqual([e["event"] for e in events if e["request_id"] == result.request_id], ["decision", "result"])
        self.assertEqual([e["event"] for e in events if e["request_id"] == result.read_request_id], ["decision", "result"])
        raw = self.audit.path.read_text(encoding="utf-8")
        for private in (self.virtual, str(self.root), "hit normal", "user-a", "thread-a"):
            self.assertNotIn(private, raw)

    def test_real_provider_search_keeps_normal_without_sensitive_downloads(self):
        (self.root / "normal.txt").write_bytes(b"hit second")
        (self.root / ".ssh").mkdir()
        (self.root / ".ssh" / "key").write_bytes(b"hit SECRET")
        searcher = DeerFlowLocalSearcher(self.reader, directory_guard=self.guard)
        with patch.object(self.sandbox, "download_file", wraps=self.sandbox.download_file) as download, \
                patch.object(self.sandbox, "grep", side_effect=AssertionError("不能透传原生grep")), \
                patch.object(self.sandbox, "glob", side_effect=AssertionError("不能无界枚举")):
            result = searcher.search("hit", context=self.context, current_mount=self.mount)
        self.assertTrue(result.ok)
        self.assertEqual({m.path for m in result.matches}, {"note.txt", "normal.txt"})
        self.assertEqual(download.call_count, 2)
        self.assertNotIn("SECRET", repr(result.matches))
        self.assertTrue(all(".env" not in str(call) and ".ssh" not in str(call) for call in download.call_args_list))
        import json
        events = [json.loads(line) for line in self.audit.path.read_text(encoding="utf-8").splitlines()]
        outer = [e["event"] for e in events if e["request_id"] == result.request_id]
        child = [e["event"] for e in events if e["request_id"] == result.search_request_id]
        self.assertEqual(outer, ["decision", "result"])
        self.assertEqual(child[0], "decision")
        self.assertEqual(child[-1], "result")

    def test_provider_search_preserves_directory_and_file_permissions(self):
        (self.root / "private.txt").write_bytes(b"hit private")
        (self.root / "closed").mkdir()
        (self.root / "closed" / "note.txt").write_bytes(b"hit closed")

        def guard(target, path):
            return PathDecision(path.name not in ("closed", "private.txt"), "NATIVE_CONFIRMATION_REQUIRED", "synthetic")

        with patch.object(self.reader, "native_guard", side_effect=guard):
            searcher = DeerFlowLocalSearcher(self.reader, directory_guard=guard)
            result = searcher.search("hit", context=self.context, current_mount=self.mount)
        self.assertTrue(result.ok)
        self.assertEqual([m.path for m in result.matches], ["note.txt"])
        self.assertGreaterEqual(result.skipped, 2)

    def test_provider_search_limits_and_invalid_context_do_not_bypass_scope(self):
        (self.root / "second.txt").write_bytes(b"hit second")
        searcher = DeerFlowLocalSearcher(self.reader, directory_guard=self.guard, max_files=1)
        result = searcher.search("hit", context=self.context, current_mount=self.mount)
        self.assertTrue(result.ok)
        self.assertTrue(result.truncated)
        self.assertEqual(result.files_checked, 1)
        with patch.object(self.sandbox, "download_file") as download:
            denied = searcher.search("hit", context=replace(self.context, session_id="other"), current_mount=self.mount)
            invalid = searcher.search("", context=self.context, current_mount=self.mount)
        download.assert_not_called()
        self.assertEqual(denied.reason_code, "SESSION_MISMATCH")
        self.assertEqual(invalid.reason_code, "INVALID_QUERY")

    def test_provider_search_late_mapping_failure_discards_matches(self):
        (self.root / "second.txt").write_bytes(b"hit second")
        calls = 0
        original = self.sandbox.download_file

        def download(path, *, max_bytes):
            nonlocal calls
            calls += 1
            data = original(path, max_bytes=max_bytes)
            if calls == 2:
                self.sandbox.path_mappings.append(PathMapping("/mnt/changed", str(self.base)))
            return data

        with patch.object(self.sandbox, "download_file", side_effect=download):
            result = DeerFlowLocalSearcher(self.reader, directory_guard=self.guard).search(
                "hit", context=self.context, current_mount=self.mount)
        self.assertEqual(calls, 2)
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "EXECUTOR_ERROR")
        self.assertEqual(result.matches, [])

    def test_provider_search_final_audit_failure_withholds_matches(self):
        original = self.audit.record

        def record(**entry):
            if entry.get("tool") == "local_provider_search" and entry["event"] == "result":
                raise OSError("synthetic")
            return original(**entry)

        with patch.object(self.audit, "record", side_effect=record):
            result = DeerFlowLocalSearcher(self.reader, directory_guard=self.guard).search(
                "hit", context=self.context, current_mount=self.mount)
        self.assertFalse(result.ok)
        self.assertEqual(result.reason_code, "AUDIT_ERROR")
        self.assertEqual(result.matches, [])
