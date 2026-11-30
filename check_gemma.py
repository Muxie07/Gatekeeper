"""One tiny REAL free call to Gemma 4 31B with a typical game prompt: shows whether it answers with a
usable action, how many tokens it used, and whether any 'thinking' text comes back.
Costs nothing (free tier, 1 request). Run:  python check_gemma.py"""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gk.providers import GeminiProvider
from gk.env import ACTIONS
g = GeminiProvider("gemma-4-31b-it")
sysmsg = "You play a crafting game. Reply with exactly one action from: " + ", ".join(ACTIONS) + "."
prompt = "Goal: craft a sword. Inventory: {}. Nearest tree with wood: 3 steps away. Which action?"
try:
    c = g.complete(prompt, system=sysmsg, max_tokens=16)
    print("OK   reply:", repr(c.text.strip()[:60]), "| tokens in/out:", c.tokens_in, "/", c.tokens_out, "| ms:", c.latency_ms)
    print("     usable action:", c.text.strip().lower() in [a.lower() for a in ACTIONS] or any(a in c.text.lower() for a in ACTIONS))
except Exception as e:
    print("FAIL", type(e).__name__, str(e)[:300])
