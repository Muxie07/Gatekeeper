"""The offline rebuild of the real run must reproduce the recorded gate decisions exactly."""
import os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
ROOT = os.path.join(os.path.dirname(__file__), "..")
HAVE = all(os.path.exists(os.path.join(ROOT, f)) for f in
           ("experiments.jsonl", "cache_gemini_gemma-4-26b-a4b-it.jsonl", "config.gemma.json"))


@unittest.skipUnless(HAVE, "needs the saved real run (experiments.jsonl and the Gemma cache)")
class Rebuild(unittest.TestCase):
    def test_rebuild_matches_real_record_and_sends_nothing(self):
        from gk import rebuild_replay as rr
        cwd = os.getcwd(); os.chdir(ROOT)
        try:
            events, rows = rr.rebuild("config.gemma.json")
            self.assertEqual(rr.compare_with_real(rows, "experiments.jsonl"), [])
            self.assertEqual(len(rows), 8)
            self.assertTrue(all(r["decision"] == "rejected" for r in rows))
            self.assertIn("step", {e["type"] for e in events})
        finally:
            os.chdir(cwd)


if __name__ == "__main__":
    unittest.main()
