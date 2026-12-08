"""Local Ollama player: request shape, replies, errors, Windows-safe file names. No Ollama needed."""
import io, json, os, sys, tempfile, unittest, urllib.error
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from gk.providers import (OllamaProvider, TransientError, allowlist_for, build_provider,  # noqa: E402
                          check_spend_cap, safe_model_name)


class _Resp(io.BytesIO):
    def __enter__(self): return self
    def __exit__(self, *a): return False


class Ollama(unittest.TestCase):
    def test_chat_request_is_deterministic_and_reply_parsed(self):
        seen = {}
        def opener(req, timeout=0):
            seen["url"], seen["body"] = req.full_url, json.loads(req.data)
            return _Resp(json.dumps({"message": {"content": "collect wood"}, "prompt_eval_count": 50,
                                     "eval_count": 3, "model": "qwen2.5:7b"}).encode())
        c = OllamaProvider("qwen2.5:7b", opener=opener).complete("hi", system="sys", max_tokens=16)
        self.assertEqual(c.text, "collect wood")
        self.assertTrue(seen["url"].endswith("/api/chat"))
        self.assertEqual(seen["body"]["options"]["temperature"], 0)
        self.assertFalse(seen["body"]["stream"])
        self.assertEqual(seen["body"]["messages"][0]["role"], "system")

    def test_down_server_is_temporary_and_preflight_explains(self):
        def opener(req, timeout=0):
            raise urllib.error.URLError("connection refused")
        p = OllamaProvider("qwen2.5:7b", opener=opener)
        with self.assertRaises(TransientError):
            p.complete("x")
        ok, msg = p.available()
        self.assertFalse(ok); self.assertIn("Start the Ollama app", msg)

    def test_preflight_names_missing_model(self):
        opener = lambda req, timeout=0: _Resp(json.dumps({"models": [{"name": "llama3.2:3b"}]}).encode())
        ok, msg = OllamaProvider("qwen2.5:7b", opener=opener).available()
        self.assertFalse(ok); self.assertIn("ollama pull qwen2.5:7b", msg)

    def test_free_and_windows_safe(self):
        check_spend_cap({"provider": "ollama", "max_spend_inr": 0})
        self.assertIn("qwen2.5:7b", allowlist_for({"provider": "ollama", "model": "qwen2.5:7b"}))
        self.assertEqual(safe_model_name("qwen2.5:7b"), "qwen2.5-7b")
        with tempfile.TemporaryDirectory() as d:
            build_provider({"provider": "ollama", "model": "qwen2.5:7b", "preflight": False}, d)
            # cache/quota files must not contain ':' (invalid on Windows)
            for root, _, files in os.walk(d):
                self.assertFalse(any(":" in f for f in files))

    def test_example_config_is_free(self):
        cfg = json.load(open(os.path.join(os.path.dirname(__file__), "..", "config.ollama.json"), encoding="utf-8-sig"))
        self.assertEqual(cfg["provider"], "ollama"); self.assertEqual(cfg["max_spend_inr"], 0)


if __name__ == "__main__":
    unittest.main()
