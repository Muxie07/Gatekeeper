"""How many hidden "thinking" tokens does Gemma spend per decision? (REAL calls, free tier)

calls.jsonl records promptTokenCount and candidatesTokenCount only, so Gemma's thinking is not in it.
This script replays N recorded player prompts (from replay_real.json, original harness) as FRESH calls
(no cache, so the API answers again), through the same rate limiter and quota file as the runs, and
records the API's usageMetadata for each, including thoughtsTokenCount if the API reports it.

    python measure_thinking_tokens.py --n 50          # about 50 requests; writes thinking_tokens.json
"""
from __future__ import annotations

import argparse
import json
import os
import statistics as st
import sys


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.gemma.json")
    ap.add_argument("--n", type=int, default=50)
    a = ap.parse_args()
    from gk.harness import Harness
    from gk.providers import GeminiProvider, LimitedProvider, RateLimiter, check_spend_cap
    cfg = json.load(open(a.config, encoding="utf-8-sig"))
    check_spend_cap(cfg)
    ev = json.load(open("replay_real.json", encoding="utf-8"))["events"]
    orig = Harness.initial()
    prompts = [e["prompt"] for e in ev if e.get("type") == "step" and e.get("version") == orig.version and e.get("prompt")][:a.n]
    inner = GeminiProvider(cfg["model"])
    prov = LimitedProvider(inner, RateLimiter(cfg.get("rpm", 15), cfg.get("rpd", 500),
                                              os.path.join(".", f"quota_gemini_{cfg['model']}.json")), retries=20)
    rows = []
    for i, p in enumerate(prompts, 1):
        c = prov.complete(p, system=orig.files["prompt.md"], max_tokens=16)
        u = getattr(inner, "last_usage", {}) or {}
        rows.append({"i": i, "prompt_tokens": u.get("promptTokenCount"), "output_tokens": u.get("candidatesTokenCount"),
                     "thoughts_tokens": u.get("thoughtsTokenCount"), "total_tokens": u.get("totalTokenCount"),
                     "latency_ms": c.latency_ms, "reply": c.text[:40], "usage_keys": sorted(u)})
        print(i, rows[-1]["thoughts_tokens"], rows[-1]["reply"], flush=True)
    th = [r["thoughts_tokens"] for r in rows if isinstance(r["thoughts_tokens"], int)]
    summary = {"model": cfg["model"], "calls": len(rows), "calls_reporting_thoughts": len(th),
               "thoughts_total": sum(th) if th else None, "thoughts_mean": round(st.mean(th), 1) if th else None,
               "thoughts_median": st.median(th) if th else None,
               "note": "fresh calls replaying recorded prompts of the original harness; thoughtsTokenCount is "
                       "None when the API did not report it"}
    json.dump({"summary": summary, "rows": rows}, open("thinking_tokens.json", "w", encoding="utf-8"), indent=1)
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
