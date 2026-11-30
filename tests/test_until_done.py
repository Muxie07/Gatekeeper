"""The auto-restart wrapper restarts only for temporary provider problems; resume is deterministic."""
import os, sys, tempfile, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from run_until_done import decide  # noqa: E402
from gk.providers import CachedProvider, Completion, FallbackProvider, Provider, TransientError  # noqa: E402


class Dummy(Provider):
    def __init__(self, name, fail=False): self.name, self.model, self.fail, self.n = "g", name, fail, 0
    def complete(self, prompt, system="", max_tokens=256):
        self.n += 1
        if self.fail: raise TransientError("503")
        return Completion(f"lesson from {self.model}", 5, 5)


class T(unittest.TestCase):
    def test_decide(self):
        done = "x\nWrote acceptance/ACCEPTANCE.md, summary.json, requests.json\n  PASS 1\n"
        self.assertEqual(decide(done, 0), "done")
        for msg in ("HTTP 503 from provider (temporary)", "network problem: getaddrinfo failed"):
            self.assertEqual(decide(f"...\nPARTIAL: STOP: provider temporarily unavailable ({msg}). Safe to resume\n", 0), "retry")
        self.assertEqual(decide("PARTIAL: STOP: quota exhausted (14000 requests/day used)", 0), "stop")
        self.assertEqual(decide("STOP: another real run is active in this folder", 1), "stop")
        self.assertEqual(decide("Traceback (most recent call last):\nValueError", 1), "stop")   # a crash is not retried
        self.assertEqual(decide("PARTIAL: STOP: something unknown", 0), "stop")

    def test_fallback_reuses_any_saved_answer_before_calling_a_model(self):
        with tempfile.TemporaryDirectory() as d:
            a, b, c = Dummy("m3.8", fail=True), Dummy("m3.6"), Dummy("m3.5")
            ca, cb, cc = (CachedProvider(x, os.path.join(d, f"{i}.jsonl")) for i, x in enumerate((a, b, c)))
            fb = FallbackProvider([ca, cb, cc])
            first = fb.complete("p").text                       # 3.8 fails, 3.6 answers
            self.assertEqual(first, "lesson from m3.6")
            # a different member (3.5) ALSO has a saved answer from some earlier run
            cc.complete("p")
            n_before = (a.n, b.n, c.n)
            for _ in range(3):                                  # resume: same lesson every time, no calls at all
                self.assertEqual(fb.complete("p").text, "lesson from m3.6")
            self.assertEqual((a.n, b.n, c.n), n_before)


if __name__ == "__main__":
    unittest.main()
