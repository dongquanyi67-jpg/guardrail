from dataclasses import FrozenInstanceError, replace
import unittest
from unittest.mock import patch

from sandbox_binding import SandboxContext, MountDeclaration, BoundVirtualTarget, SandboxBindingPolicy


class SandboxBindingTests(unittest.TestCase):
    def setUp(self):
        self.context = SandboxContext("synthetic-user-a", "session-a", "sandbox-a", "map-v1")
        self.mount = MountDeclaration(self.context, "workspace-mount", "/mnt/user-data/workspace")
        self.policy = SandboxBindingPolicy(self.mount)
        self.path = self.mount.virtual_root + "/note.txt"

    def test_matching_context_produces_immutable_declaration_binding(self):
        decision = self.policy.bind(self.path, context=self.context)
        self.assertTrue(decision.allowed)
        self.assertEqual(decision.reason_code, "BINDING_ALLOWED")
        self.assertEqual(decision.target, BoundVirtualTarget(self.mount, self.path))
        self.assertTrue(self.policy.recheck(decision.target, context=self.context).allowed)
        with self.assertRaises(FrozenInstanceError):
            decision.target.virtual_path = "other"
        with self.assertRaises(FrozenInstanceError):
            self.policy.mount = replace(self.mount, mount_id="other")

    def test_each_context_dimension_is_checked_without_exposing_identifiers(self):
        for field, code in (("principal_id", "IDENTITY_MISMATCH"), ("session_id", "SESSION_MISMATCH"),
                            ("sandbox_id", "SANDBOX_MISMATCH"), ("mapping_version", "MAPPING_VERSION_MISMATCH")):
            with self.subTest(field=field):
                context = replace(self.context, **{field: "PRIVATE_SYNTHETIC_OTHER"})
                result = self.policy.bind(self.path, context=context)
                self.assertFalse(result.allowed)
                self.assertEqual(result.reason_code, code)
                self.assertIsNone(result.target)
                self.assertNotIn("PRIVATE_SYNTHETIC_OTHER", result.reason)

    def test_path_policy_is_required_after_context_matches(self):
        for path, code in ((self.mount.virtual_root + "/.env", "SENSITIVE_PATH"),
                           (self.mount.virtual_root + "-other/note", "OUTSIDE_VIRTUAL_ROOT"),
                           (self.mount.virtual_root + "/../note", "INVALID_VIRTUAL_PATH")):
            with self.subTest(path=path):
                result = self.policy.bind(path, context=self.context)
                self.assertEqual(result.reason_code, code)
                self.assertIsNone(result.target)

    def test_changed_mount_or_version_invalidates_previous_binding(self):
        target = self.policy.bind(self.path, context=self.context).target
        for mount in (replace(self.mount, mount_id="replacement-mount"),
                      replace(self.mount, virtual_root="/mnt/user-data/new-workspace"),
                      replace(self.mount, context=replace(self.context, mapping_version="map-v2"))):
            with self.subTest(mount=mount):
                current = SandboxBindingPolicy(mount)
                result = current.recheck(target, context=mount.context)
                self.assertFalse(result.allowed)
                self.assertEqual(result.reason_code, "STALE_BINDING")
                self.assertIsNone(result.target)

    def test_recheck_does_not_trust_copied_target_or_another_session(self):
        target = self.policy.bind(self.path, context=self.context).target
        forged = replace(target, virtual_path=self.mount.virtual_root + "/.ssh/key")
        self.assertEqual(self.policy.recheck(forged, context=self.context).reason_code, "SENSITIVE_PATH")
        other = replace(self.context, session_id="session-b")
        self.assertEqual(self.policy.recheck(target, context=other).reason_code, "SESSION_MISMATCH")

    def test_missing_context_and_binding_are_rejected(self):
        for context in (None, {}, {"principal_id": "synthetic-user-a"}):
            self.assertEqual(self.policy.bind(self.path, context=context).reason_code, "INVALID_CONTEXT")
        self.assertEqual(self.policy.recheck(None, context=self.context).reason_code, "INVALID_BINDING")

    def test_invalid_host_configuration_is_rejected(self):
        for value in ("", " ", None, "x" * 129, "a\x00", "\ud800"):
            with self.subTest(value=repr(value)), self.assertRaises(ValueError):
                replace(self.context, sandbox_id=value)
        for change in ({"virtual_root": "/"}, {"virtual_root": "/mnt/.env/work"},
                       {"mount_id": ""}, {"context": {}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(self.mount, **change)
        with self.assertRaises(ValueError):
            SandboxBindingPolicy({})

    def test_declaration_binding_never_reads_or_resolves_host_paths(self):
        with patch("pathlib.Path.resolve", side_effect=AssertionError("不得解析宿主路径")), \
                patch("pathlib.Path.open", side_effect=AssertionError("不得读取文件")):
            policy = SandboxBindingPolicy(self.mount)
            target = policy.bind(self.path, context=self.context).target
            self.assertTrue(policy.recheck(target, context=self.context).allowed)
