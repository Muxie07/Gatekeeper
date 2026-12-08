"""Replication on fresh held-out worlds: same harnesses rebuilt exactly, new worlds never used, flow runs offline."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import run_replicate as rr  # noqa: E402
from gk.real import REAL_SUITES  # noqa: E402
from gk.setup import make_mock  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


class Replicate(unittest.TestCase):
    def test_fresh_worlds_do_not_overlap_any_suite(self):
        s = rr.fresh_suites(600)
        self.assertEqual(list(s["held"][0]), list(range(600, 616)))
        self.assertEqual(s["held"][1:], REAL_SUITES["held"][1:])
        for k in REAL_SUITES:
            if k != "held":
                self.assertEqual(s[k], REAL_SUITES[k])
        with self.assertRaises(AssertionError):
            rr.fresh_suites(100)

    def test_targets_rebuild_the_recorded_harnesses(self):
        t = rr.load_targets(os.path.join(ROOT, "experiments.jsonl"))
        self.assertEqual(len(t), len(rr.TARGETS))
        self.assertEqual(t[0]["original_decision"], "accepted")

    def test_flow_runs_offline_and_writes_a_report(self):
        targets = rr.load_targets(os.path.join(ROOT, "experiments.jsonl"))[:2]
        with tempfile.TemporaryDirectory() as d:
            cwd = os.getcwd(); os.chdir(d)
            try:
                lab = make_mock().make_lab(log_path=os.path.join(d, "exp.jsonl"))
                res = rr.run(lab, targets)
                self.assertEqual(len(res["decisions"]), 2)
                rr.write_report(res, "completed", "mock", list(range(600, 616)))
                self.assertTrue(os.path.exists(os.path.join(d, rr.OUT, "REPLICATE.md")))
            finally:
                os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
