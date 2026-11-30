"""Groq free-tier adapter: request shape, error mapping, allowlist, zero-spend cap. No network."""
import io, json, os, sys, unittest, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gk.providers import (GroqProvider, QuotaExhausted, RateLimitError, TransientError,  # noqa: E402
                          allowlist_for, build_provider, check_spend_cap, GROQ_FREE)
from gk.setup import make_real, _provider_of  # noqa: E402

M = "openai/gpt-oss-120b"

class R(io.BytesIO):
    status = 200
    headers = {"x-ratelimit-limit-requests": "1000"}
    def __enter__(self): return self
    def __exit__(self, *a): return False

class GroqTests(unittest.TestCase):
    def test_request_and_parse(self):
        seen = {}
        def op(req, timeout):
            seen["url"], seen["b"], seen["a"] = req.full_url, json.loads(req.data), req.get_header("Authorization")
            return R(json.dumps({"id": "x", "model": M, "choices": [{"message": {"content": "collect wood"}}],
                                 "usage": {"prompt_tokens": 200, "completion_tokens": 40}}).encode())
        g = GroqProvider(M, api_key="K", opener=op)
        c = g.complete("obs", system="rules", max_tokens=16)
        self.assertEqual(seen["url"], "https://api.groq.com/openai/v1/chat/completions")
        self.assertEqual(seen["a"], "Bearer K")
        self.assertEqual(seen["b"]["reasoning_effort"], "low")
        self.assertGreaterEqual(seen["b"]["max_completion_tokens"], 512)
        self.assertEqual((c.text, c.tokens_in, c.tokens_out), ("collect wood", 200, 40))
        self.assertEqual(g.last_headers["x-ratelimit-limit-requests"], "1000")

    def test_null_content_is_empty_text(self):
        op = lambda req, timeout: R(json.dumps({"choices": [{"message": {"content": None}}]}).encode())
        self.assertEqual(GroqProvider("llama-3.1-8b-instant", api_key="K", opener=op).complete("x").text, "")

    def test_errors(self):
        def err(code, body, hdr=None):
            def op(req, timeout):
                raise urllib.error.HTTPError(req.full_url, code, "x", hdr or {}, io.BytesIO(body.encode()))
            return GroqProvider(M, api_key="K", opener=op)
        with self.assertRaises(QuotaExhausted):
            err(429, '{"error":{"message":"Rate limit reached ... on tokens per day (TPD): Limit 200000"}}').complete("x")
        with self.assertRaises(RateLimitError) as cm:
            err(429, '{"error":{"message":"Rate limit reached on requests per minute (RPM). Please try again in 2.5s"}}').complete("x")
        self.assertTrue(cm.exception.per_minute)
        self.assertAlmostEqual(cm.exception.retry_after, 2.5)
        with self.assertRaises(TransientError):
            err(503, "down").complete("x")

    def test_cap_allowlist_and_wiring(self):
        check_spend_cap({"provider": "groq", "max_spend_inr": 0})
        with self.assertRaises(ValueError):
            check_spend_cap({"provider": "groq", "max_spend_inr": 5})
        with self.assertRaises(ValueError):
            allowlist_for({"provider": "groq", "allowed_models": ["some-paid-model"]})
        with self.assertRaises(ValueError):
            build_provider({"provider": "groq", "model": "not-listed", "max_spend_inr": 0}, ".")
        self.assertEqual(_provider_of(M), "groq")
        self.assertEqual(_provider_of("gemini-3.5-flash-lite"), "gemini")
        import tempfile
        d = tempfile.mkdtemp()
        st = make_real(os.path.join(os.path.dirname(__file__), "..", "config.groq.json"), d)
        self.assertEqual(st.player_model, M)
        self.assertTrue(st.proposer_models[0].startswith("gemini"))   # mixed: Groq plays, Gemini proposes
        self.assertTrue(st.badge().endswith("free tier"))

if __name__ == "__main__":
    unittest.main()
