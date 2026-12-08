"""The page's player/proposer pickers: only allowlisted models, roles shown in the quota meter."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gk.setup import make_real, model_choices  # noqa: E402
CFG = os.path.join(os.path.dirname(__file__), "..", "config.example.json")   # tracked; config.json is git-ignored

class PickTests(unittest.TestCase):
    def test_choices_and_override(self):
        ch = model_choices(CFG)
        self.assertEqual(ch["default_player"], "gemini-3.5-flash-lite")
        st = make_real(CFG, tempfile.mkdtemp(), None, player_model="gemini-3.6-flash", proposer_model="gemini-3.5-flash-lite")
        self.assertEqual((st.player_model, st.proposer_models[0]), ("gemini-3.6-flash", "gemini-3.5-flash-lite"))
        roles = {r["model"]: r["role"] for r in st.quota()["models"]}
        self.assertEqual(roles["gemini-3.6-flash"], "player + proposer")
        self.assertEqual(roles["gemini-3.5-flash-lite"], "proposer")

    def test_refuses_unlisted_models(self):
        for kw in ({"player_model": "gpt-6-luna"}, {"proposer_model": "claude-haiku-5-5"}):
            with self.assertRaises(ValueError):
                make_real(CFG, tempfile.mkdtemp(), None, **kw)

if __name__ == "__main__":
    unittest.main()
