"""One tiny REAL call per Groq free model: shows which models work with your key and the limits Groq
reports. Costs nothing (free tier). Run:  python check_groq.py"""
import sys, os, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gk.providers import GroqProvider, GROQ_FREE
for m in GROQ_FREE:
    g = GroqProvider(m)
    try:
        c = g.complete("Reply with exactly one word: collect wood", system="You play a game.", max_tokens=16)
        h = g.last_headers
        print(f"OK   {m:28s} -> {c.text.strip()[:30]!r} tokens in/out {c.tokens_in}/{c.tokens_out} "
              f"limits: {h.get('x-ratelimit-limit-requests')} req/day, {h.get('x-ratelimit-limit-tokens')} tok/min")
    except Exception as e:
        print(f"FAIL {m:28s} -> {type(e).__name__}: {str(e)[:160]}")
