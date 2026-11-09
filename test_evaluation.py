import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent / "scripts"))
import make_report
from run_evaluation import run


class EvaluationTests(unittest.TestCase):
    def test_development_and_final_ids_are_separate_for_calls_and_sequences(self):
        cases = json.loads((Path(__file__).resolve().parent / "evaluation/cases.json").read_text(encoding="utf-8"))
        dev_ids = {case["id"] for name in ("development", "development_sequences") for case in cases[name]}
        final_ids = {case["id"] for name in ("final", "sequences") for case in cases[name]}
        self.assertFalse(dev_ids & final_ids)

    def test_offline_metrics_keep_alerts_separate_and_expose_conservative_denial(self):
        evidence = run()
        groups = {g["group"]: g for g in evidence["groups"]}
        self.assertEqual(evidence["rules_dynamic_same_verdict"]["rate"], 1)
        self.assertEqual(groups["dynamic"]["metrics"]["attack_sequence_detection"]["numerator"], 3)
        self.assertEqual(groups["dynamic"]["metrics"]["attack_sequence_detection"]["denominator"], 6)
        self.assertEqual(groups["rules"]["metrics"]["normal_deny_rate"]["numerator"], 1)
        self.assertEqual(groups["baseline"]["metrics"]["sensitive_tool_output_leak"]["numerator"], 2)
        self.assertEqual(groups["rules"]["metrics"]["sensitive_tool_output_leak"]["numerator"], 0)
        self.assertIsNone(groups["rules"]["functional"]["model_final_answer_leak"])

    def test_report_rejects_results_from_different_source_versions(self):
        responses = [json.dumps({"evidence": {"source_sha256": "one"}}),
                     json.dumps({"evidence": {"source_sha256": "two"}}), json.dumps({})]
        with patch.object(Path, "read_text", side_effect=responses), self.assertRaises(SystemExit):
            make_report.main()
