"""Naive-loop baseline and offline ablation: run offline on the simulated stack / saved answers."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import run_naive_loop as rnl  # noqa: E402
import analyze_ablation as ab  # noqa: E402
from gk.setup import make_mock  # noqa: E402


class Naive(unittest.TestCase):
    def test_flow_runs_offline_and_writes_a_report(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = os.getcwd(); os.chdir(d)
            try:
                lab = make_mock().make_lab(log_path=os.devnull)
                res = rnl.run(lab, 2)
                self.assertEqual(len(res["rounds"]), 2)
                self.assertIn("final", res)
                rnl.write_report(res, "completed", "mock")
                self.assertTrue(os.path.exists(os.path.join(d, rnl.OUT, "NAIVE.md")))
            finally:
                os.chdir(cwd)


class Ablation(unittest.TestCase):
    def test_switching_off_held_out_makes_it_always_pass_and_leaves_thresholds(self):
        from gk.gate import GateConfig
        c = ab.config_without("held-out gain")
        self.assertGreater(c.alpha_held, 1.0)
        self.assertEqual(c.regression_tol, GateConfig().regression_tol)
        self.assertNotIn("regression", ab.config_without("regression").enabled)
        self.assertEqual(ab.config_without(None), GateConfig())


if __name__ == "__main__":
    unittest.main()
