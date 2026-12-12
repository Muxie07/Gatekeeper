"""Play ONLY the games the offline ablation could not decide, so analyze_ablation.py can finish (REAL player).

analyze_ablation.py re-judges every recorded candidate with one gate check switched off, using saved
answers only. Some cells were UNDETERMINED because those games were never played:
  - held-out switched off: the placebo games (held-out suite) of e0001-e0004, e0006, e0007, and their
    regression and canary games, which the later checks then need;
  - regression switched off: the canary games of e0009 (human lesson v1).
This script plays exactly those suites through the normal real evaluator, so the answers land in the
same cache. It makes no gate decision and writes no experiment record; gate.py is not used or changed.

    python run_until_done.py --config config.gemma.json --script run_ablation_games.py
    python analyze_ablation.py
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

OUT = "acceptance_ablation"
PLACEBO_FOR = ("e0001", "e0002", "e0003", "e0004", "e0006", "e0007")
CANARY_FOR = ("e0009",)


def jobs(path: str = "experiments.jsonl") -> list:
    """(label, harness, suite) for every missing suite."""
    from gk.harness import Harness, add_lessons, placebo_for
    rows = {json.loads(l)["exp_id"]: json.loads(l) for l in open(path, encoding="utf-8")}
    o = Harness.initial()
    out = []
    for eid in PLACEBO_FOR + CANARY_FOR:
        r = rows[eid]
        tag = "human" if r["kind"].startswith("human") else "llm"
        child = o.with_patch(add_lessons(o, [{"tag": tag, "text": r["lesson"]}]))
        if child.version != r["child"]:
            raise SystemExit(f"{eid}: could not rebuild the recorded harness")
        if eid in PLACEBO_FOR:   # with held-out off, the later checks need these too
            out.append((f"{eid} placebo (held-out suite)", placebo_for(o, child), "held"))
            out.append((f"{eid} child (regression suite)", child, "regression"))
            out.append((f"{eid} child (canary suite)", child, "canary"))
        else:
            out.append((f"{eid} child (canary suite)", child, "canary"))
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.gemma.json")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    todo = jobs()
    if not a.yes:
        print("Plan (nothing sent): play " + "; ".join(f"{l}" for l, _, _ in todo) +
              f". At most about {6 * (16 * 14 + 6 * 9 + 4 * 14) + 4 * 14} requests. Finished work is cached.\n"
              f"To run for real:\n    python run_until_done.py --config {a.config} --script run_ablation_games.py")
        sys.exit(2)
    from gk.providers import QuotaExhausted, RateLimitError, TransientError, check_spend_cap
    check_spend_cap(json.load(open(a.config, encoding="utf-8-sig")))
    from app import _has_key, key_name
    from gk.calllog import CallLog
    from gk.evaluator import enable_parallel
    from gk.lab import Stopped, resume_hint
    from gk.runlock import RunLock, RunLocked
    from gk.setup import make_real
    if not _has_key(a.config):
        sys.exit(f"No {key_name(a.config)} in .env or the environment.")
    try:
        RunLock(".", "run_ablation_games.py").acquire()
    except RunLocked as e:
        sys.exit(f"STOP: {e}")
    stack = make_real(a.config, calllog=CallLog("calls.jsonl"))
    used_up = stack.exhausted()
    if used_up:
        sys.exit(f"STOP: free quota used up ({used_up}). {resume_hint()}")
    lab = stack.make_lab(log_path=os.devnull)
    print(f"Playing {enable_parallel(lab.ev, a.workers)} game(s) at a time.")
    done, status = [], "completed"
    try:
        for label, h, suite in todo:
            print(f"\n== {label}: harness {h.version}", flush=True)
            eps = lab.ev.run(h, suite)
            done.append({"what": label, "harness": h.version, "suite": suite, "games": len(eps),
                         "success": sum(e.success for e in eps)})
    except QuotaExhausted as e:
        status = f"STOP: quota exhausted ({e}). {resume_hint()}"
    except RateLimitError as e:
        status = f"STOP: the provider kept refusing requests (HTTP 429: {e}). Wait 2 minutes and run the same command again; finished work is cached."
    except TransientError as e:
        status = f"STOP: provider temporarily unavailable ({e}). Safe to resume later; work is cached."
    except (KeyboardInterrupt, Stopped):
        status = "stopped by user; run the same command to continue from cache"
    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "ablation_games.json"), "w", encoding="utf-8") as f:
        json.dump({"status": status, "played": done, "generated": datetime.now(timezone.utc).isoformat(timespec="seconds")}, f, indent=1)
    print(f"\nWrote {OUT}/ablation_games.json")
    if status != "completed":
        print(f"\nPARTIAL: {status}")


if __name__ == "__main__":
    main()
