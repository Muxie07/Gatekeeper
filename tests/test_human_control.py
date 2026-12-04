"""The human-written positive control: flow, labels and records, run offline on the simulated stack."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import run_human_control as rhc  # noqa: E402
from gk.gate import GateConfig  # noqa: E402
from gk.harness import Harness  # noqa: E402
from gk.setup import make_mock  # noqa: E402


class HumanControl(unittest.TestCase):
    def test_candidates_touch_only_allowed_files_and_differ_by_the_hidden_cost(self):
        o = Harness.initial()
        good, bad, gn, bn = rhc.candidates(o)
        for h in (good, bad):
            self.assertEqual([k for k in h.files if h.files[k] != o.files.get(k)], ["memory.json"])
        self.assertTrue(bn.startswith(gn))
        self.assertEqual(bn[len(gn):], rhc.TRADEOFF_EXTRA)
        self.assertLessEqual(len(gn.split()), 32)          # short: the gate caps prompt growth at 10%/30%

    def test_flow_records_labelled_human_experiments_and_a_report(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = os.getcwd(); os.chdir(d)
            try:
                lab = make_mock().make_lab(log_path=os.path.join(d, "exp.jsonl"))
                res = rhc.run_control(lab)
                rows = [json.loads(l) for l in open(os.path.join(d, "exp.jsonl"))]
                kinds = [r["kind"] for r in rows if r["phase"] == "human_control"]
                self.assertIn("human", kinds); self.assertIn("human_tradeoff", kinds)
                self.assertEqual(len(res["decisions"]), 2)
                self.assertTrue(res["decisions"][1]["name"].endswith("(side branch)"))
                rhc.write_report(res, "completed", "mock")
                md = open(os.path.join(d, rhc.OUT, "HUMAN_CONTROL.md"), encoding="utf-8").read()
                self.assertIn("HUMAN", md); self.assertIn("NOT AI-discovered", md)
                self.assertTrue(os.path.exists(os.path.join(d, rhc.OUT, "human_control.json")))
            finally:
                os.chdir(cwd)

    def test_v2_is_short_names_both_recipes_and_runs_offline(self):
        o = Harness.initial()
        h, note = rhc.candidate_v2(o)
        self.assertEqual([k for k in h.files if h.files[k] != o.files.get(k)], ["memory.json"])
        self.assertLessEqual(len(note.split()), 32)
        self.assertIn("Pickaxe:", note); self.assertIn("Sword:", note)
        self.assertNotIn("4 wood", note)                    # the part that slowed the pickaxe tasks
        with tempfile.TemporaryDirectory() as d:
            cwd = os.getcwd(); os.chdir(d)
            try:
                lab = make_mock().make_lab(log_path=os.path.join(d, "exp.jsonl"))
                res = rhc.run_control_v2(lab)
                self.assertEqual(res["iteration"], 2)
                rhc.write_report(res, "completed", "mock", "_v2")
                md = open(os.path.join(d, rhc.OUT, "HUMAN_CONTROL_V2.md"), encoding="utf-8").read()
                self.assertIn("iteration 2", md); self.assertIn("AFTER iteration 1", md)
                kinds = [json.loads(l)["kind"] for l in open(os.path.join(d, "exp.jsonl"))]
                self.assertIn("human_v2", kinds)
            finally:
                os.chdir(cwd)

    def test_thresholds_are_the_frozen_ones(self):
        c = GateConfig()
        self.assertEqual((c.alpha_held, c.min_gain, c.regression_tol, c.max_cost_growth, c.relaxed_cost_growth),
                         (0.05, 0.02, 0.03, 0.10, 0.30))


if __name__ == "__main__":
    unittest.main()
