"""The informed AI proposer: same information as the human control, nothing hidden leaks in; flow runs offline."""
import json, os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
import run_ai_informed as rai  # noqa: E402
from gk.evaluator import Episode  # noqa: E402
from gk.harness import Harness  # noqa: E402
from gk.real import INFORMED_PROMPT, LLMProposer  # noqa: E402
from gk.setup import make_mock  # noqa: E402


class _Fake:
    model = "fake"
    def __init__(self): self.prompts = []
    def complete(self, prompt, system="", max_tokens=256):
        self.prompts.append(prompt)
        class C: text = '{"lesson": "Craft the pickaxe before going for iron."}'; model = "fake"; call_id = "x"
        return C()


class Informed(unittest.TestCase):
    def test_prompt_has_rules_traces_and_reasons_but_no_world_numbers_or_human_lessons(self):
        eps = [Episode(103, "sword", False, False, 14, 0, ["no_pickaxe"], ["collect iron -> failed: needs a pickaxe"])]
        fake = _Fake()
        c = LLMProposer(fake, "informed").propose(Harness.initial(), eps, ["Old lesson  [rejected: no gain]"])
        p = fake.prompts[0]
        self.assertIn("Iron can only be mined with a pickaxe", p)
        self.assertIn("collect iron -> failed: needs a pickaxe", p)
        self.assertIn("[rejected: no gain]", p)
        self.assertNotIn("103", p)                       # world numbers are hidden
        self.assertEqual(c[0].kind, "llm_informed")

    def test_prior_rejections_exclude_human_lessons(self):
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "e.jsonl")
            rows = [{"kind": "llm", "decision": "rejected", "lesson": "A", "reason": "r1"},
                    {"kind": "human", "decision": "rejected", "lesson": "H", "reason": "r2"},
                    {"kind": "human_v2", "decision": "accepted", "lesson": "H2", "reason": "ok"}]
            open(p, "w").write("\n".join(json.dumps(r) for r in rows))
            got = rai.prior_ai_rejections(p)
            self.assertEqual(len(got), 1); self.assertTrue(got[0].startswith("A"))

    def test_flow_runs_offline_and_writes_a_report(self):
        with tempfile.TemporaryDirectory() as d:
            cwd = os.getcwd(); os.chdir(d)
            try:
                lab = make_mock().make_lab(log_path=os.path.join(d, "exp.jsonl"))
                res = rai.run(lab, 2)
                self.assertGreaterEqual(res["rounds_run"], 1)
                self.assertIsNotNone(res["final"])
                rai.write_report(res, "completed", "mock", ["mock"])
                self.assertTrue(os.path.exists(os.path.join(d, rai.OUT, "AI_INFORMED.md")))
            finally:
                os.chdir(cwd)

    def test_template_formats(self):
        INFORMED_PROMPT.format(lessons="-", traces="-", counts="-", rejected="-")


if __name__ == "__main__":
    unittest.main()
