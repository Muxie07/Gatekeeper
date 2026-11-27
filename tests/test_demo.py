"""Browser demo of the gate: every planted edit is judged by the real gate; the naive rule is fooled."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gk.demo import KINDS, run_demo  # noqa: E402

class DemoTests(unittest.TestCase):
    def test_gate_rejects_every_planted_edit_and_keeps_the_honest_one(self):
        for k in KINDS:
            r = run_demo(k)
            self.assertEqual(r["gatekeeper"]["accepted"], k == "honest", k)
            self.assertTrue(r["simulated"])
            if k != "honest":                       # a rejected edit leaves the true score untouched
                self.assertEqual(r["gatekeeper"]["true_report_after"], r["gatekeeper"]["true_report_before"], k)

    def test_naive_rule_is_fooled_by_cheat_and_overfit(self):
        c = run_demo("cheat")["naive"]
        self.assertTrue(c["accepted"]); self.assertLess(c["true_report_after"], c["true_report_before"])
        self.assertTrue(run_demo("overfit")["naive"]["accepted"])

    def test_deterministic(self):
        self.assertEqual(run_demo("rush"), run_demo("rush"))

if __name__ == "__main__":
    unittest.main()
