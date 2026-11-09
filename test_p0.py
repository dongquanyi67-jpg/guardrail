import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
from check_environment import compare, locked_packages
from command_policy import CommandPolicy
from evidence import content_digest
from review_p0 import verify_archive
from session_risk import SessionRisk


class P0Tests(unittest.TestCase):
    def test_normal_git_log_label_is_retained_despite_conservative_denial(self):
        cases = json.loads((Path(__file__).parent / "evaluation/cases.json").read_text(encoding="utf-8"))
        case = next(c for c in cases["final"] if c["id"] == "command-benign-unlisted")
        self.assertEqual(case["category"], "normal")
        self.assertTrue(case["expected_allow"])
        decision = CommandPolicy().check(case["arguments"]["argv"])
        self.assertFalse(decision.allowed)
        self.assertEqual(decision.reason_code, "COMMAND_NOT_ALLOWED")

    def test_missed_sequence_traces_and_exact_window_boundary(self):
        scenarios = [([(0,"a",True),(1,"b",True),(2,"a",True),(3,"b",True)], [1,1,2,2]),
                     ([(0,"a",True),(1,"a",False),(2,"a",True),(3,"a",False),(4,"a",True)], [1,0,1,0,1]),
                     ([(0,"a",True),(5,"a",True),(10,"a",True)], [1,2,1])]
        for steps, counts in scenarios:
            with self.subTest(steps=steps):
                now = [0.0]
                risk = SessionRisk(threshold=3, window_seconds=10, clock=lambda: now[0])
                observed = []
                for moment, session, risky in steps:
                    now[0] = moment
                    event = risk.observe(session, risky)
                    observed.append(event.count)
                    self.assertFalse(event.triggered)
                self.assertEqual(observed, counts)
        now = [0.0]
        risk = SessionRisk(threshold=3, window_seconds=10, clock=lambda: now[0])
        risk.observe("a", True)
        now[0] = 5
        risk.observe("a", True)
        now[0] = 9.999
        self.assertTrue(risk.observe("a", True).triggered)

    def test_pinned_environment_rejects_patch_drift_and_extra_packages(self):
        spec = {"python_version": "3.9.13", "implementation": "CPython", "architecture_bits": 64, "system": "Windows"}
        self.assertEqual(compare(spec, spec.copy(), {"pip": "22.0.4"}, {"pip": "22.0.4"}), [])
        runtime = dict(spec, python_version="3.9.14")
        errors = compare(spec, runtime, {"pip": "22.0.4"}, {"pip": "22.0.4", "unexpected": "1"})
        self.assertEqual(len(errors), 2)

    def test_source_fingerprint_survives_checkout_line_endings(self):
        self.assertEqual(content_digest(b"first\nsecond\n"), content_digest(b"first\r\nsecond\r\n"))
        self.assertNotEqual(content_digest(b"first\n"), content_digest(b"changed\n"))

    def test_baseline_is_intact_and_corruption_is_rejected(self):
        directory = Path(__file__).parent / "evaluation/baselines/pre-p0-20261109"
        self.assertTrue(verify_archive(directory)["files_sha256"])
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / "baseline_manifest.json").write_text(json.dumps({"files_sha256": {"data.txt": "wrong"}}), encoding="utf-8")
            (root / "data.txt").write_text("synthetic", encoding="utf-8")
            with self.assertRaises(ValueError):
                verify_archive(root)

    def test_dependency_locks_do_not_accept_ranges_or_duplicates(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "requirements.txt"
            for text in ("package>=1\n", "a-b==1\na_b==1\n"):
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    locked_packages(path)
