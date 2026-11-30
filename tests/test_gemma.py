"""Gemma 4 thinks before answering: the provider must leave room for it and never play the thinking text."""
import io, json, os, sys, unittest
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gk.providers import GeminiProvider, DEFAULT_ALLOWED  # noqa: E402

class R(io.BytesIO):
    status = 200
    def __enter__(self): return self
    def __exit__(self, *a): return False

class GemmaTests(unittest.TestCase):
    def test_budget_raised_and_thought_parts_dropped(self):
        seen = {}
        def op(req, timeout):
            seen["b"] = json.loads(req.data)
            return R(json.dumps({"candidates": [{"content": {"parts": [
                {"text": "The player needs wood first...", "thought": True}, {"text": "collect wood"}]}}],
                "usageMetadata": {"promptTokenCount": 57, "candidatesTokenCount": 2}}).encode())
        c = GeminiProvider("gemma-4-26b-a4b-it", api_key="K", opener=op).complete("obs", system="rules", max_tokens=16)
        self.assertGreaterEqual(seen["b"]["generationConfig"]["maxOutputTokens"], 1536)
        self.assertEqual(c.text, "collect wood")

    def test_gemini_budget_unchanged_and_models_allowed(self):
        seen = {}
        def op(req, timeout):
            seen["b"] = json.loads(req.data)
            return R(json.dumps({"candidates": [{"content": {"parts": [{"text": "ok"}]}}]}).encode())
        GeminiProvider("gemini-3.5-flash-lite", api_key="K", opener=op).complete("x", max_tokens=16)
        self.assertEqual(seen["b"]["generationConfig"]["maxOutputTokens"], 16)
        self.assertIn("gemma-4-26b-a4b-it", DEFAULT_ALLOWED)

if __name__ == "__main__":
    unittest.main()
