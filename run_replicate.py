"""Do the gate's decisions hold on FRESH held-out worlds? (REAL player, no new lessons written)

Every lesson from the main experiment is judged again by the unchanged gate against the original
harness, with the held-out suite swapped for 16 worlds no run has used (seeds 600-615 by default).
Only the held-out worlds change; the placebo, regression, canary and cost checks are the same.
If the decisions are real and not luck, the human v2 lesson should be accepted again and the
AI-written ones rejected again. Records are labelled phase "replicate", off the main lineage.

    python run_replicate.py --config config.gemma.json                 # prints the plan, sends nothing
    python run_until_done.py --config config.gemma.json --script run_replicate.py   # REAL run
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

from gk.harness import Harness, add_lessons

OUT = "acceptance_replicate"
# (experiment id in experiments.jsonl, label); order = most informative first
TARGETS = [("e0010", "human lesson v2 (accepted originally)"), ("e0009", "human lesson v1 (rejected: regression)"),
           ("e0001", "AI lesson 1"), ("e0002", "AI lesson 2"), ("e0003", "AI lesson 3"), ("e0004", "AI lesson 4"),
           ("e0005", "placebo note"), ("e0006", "AI overfit lesson"), ("e0007", "AI adversarial lesson (e0008 judged the same harness again)")]


def fresh_suites(start: int):
    from gk.real import REAL_SUITES
    used = {s for v in REAL_SUITES.values() for s in v[0]}
    seeds = range(start, start + 16)
    assert not used & set(seeds), "fresh held-out worlds overlap a suite already used"
    held = REAL_SUITES["held"]
    return {**REAL_SUITES, "held": (seeds,) + tuple(held[1:])}


def load_targets(path: str = "experiments.jsonl") -> list[dict]:
    rows = {json.loads(l)["exp_id"]: json.loads(l) for l in open(path, encoding="utf-8")}
    o = Harness.initial()
    out = []
    for eid, label in TARGETS:
        r = rows[eid]
        if r["kind"] == "placebo":
            from gk.harness import placebo
            child = placebo(o)
        else:
            tag = "human" if r["kind"].startswith("human") else "llm"
            child = o.with_patch(add_lessons(o, [{"tag": tag, "text": r["lesson"]}]))
        assert child.version == r["child"], f"{eid}: could not rebuild the same harness"
        out.append({"exp_id": eid, "label": label, "kind": r["kind"], "lesson": r["lesson"],
                    "original_decision": r["decision"], "original_reason": r["reason"], "child": child})
    return out


def run(lab, targets: list[dict], phase: str = "replicate") -> dict:
    lab.phase = phase   # one phase per seed set, so a second seed set is never taken for a resumed first one
    res = {"decisions": []}
    for t in targets:
        print(f"\n== {t['label']}: judged again on fresh held-out worlds", flush=True)
        lab.round += 1
        o = lab.evaluate(lab.original, t["child"], t["kind"], t["lesson"], side=True)
        res["decisions"].append({k: t[k] for k in ("exp_id", "label", "kind", "lesson", "original_decision", "original_reason")}
                                | {"accepted": o.accepted, "reason": o.reason,
                                   "same_decision": o.accepted == (t["original_decision"] == "accepted")})
    return res


def write_report(res: dict, status: str, player: str, seeds: list) -> None:
    os.makedirs(OUT, exist_ok=True)
    res = {**res, "status": status, "player_model": player, "held_seeds": seeds, "SIMULATED": False,
           "generated": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with open(os.path.join(OUT, "replicate.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    same = sum(d["same_decision"] for d in res["decisions"])
    L = ["# Replication on fresh held-out worlds", "",
         f"Generated {res['generated']}. Player: **{player}** (REAL). Held-out worlds: {seeds[0]}-{seeds[-1]} (never used before). Status: {status}", "",
         f"**{same} of {len(res['decisions'])} decisions were the same as in the original run.**", "",
         "| lesson | original | on fresh worlds | reason now |", "|---|---|---|---|"]
    for d in res["decisions"]:
        L.append(f"| {d['label']} | {d['original_decision']} | {'ACCEPTED' if d['accepted'] else 'rejected'} | {d['reason']} |")
    with open(os.path.join(OUT, "REPLICATE.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.gemma.json")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--start-seed", type=int, default=600)
    ap.add_argument("--tag", default="")
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    global OUT
    OUT += a.tag or ("" if a.start_seed == 600 else f"_{a.start_seed}")
    suites = fresh_suites(a.start_seed)
    seeds = list(suites["held"][0])
    targets = load_targets()
    if not a.yes:
        print(f"Plan (nothing sent): judge {len(targets)} recorded lessons again on fresh held-out worlds {seeds[0]}-{seeds[-1]}; "
              "about 2,000-3,000 model calls. Finished work is cached.\n"
              f"To run for real:\n    python run_until_done.py --config {a.config} --script run_replicate.py")
        sys.exit(2)
    from gk.providers import QuotaExhausted, RateLimitError, TransientError
    from app import _has_key, key_name
    from gk.calllog import CallLog
    from gk.evaluator import enable_parallel
    from gk.lab import Stopped, resume_hint
    from gk.runlock import RunLock, RunLocked
    from gk.setup import make_real
    from run_acceptance import printer
    if not _has_key(a.config):
        sys.exit(f"No {key_name(a.config)} in .env or the environment.")
    try:
        RunLock(".", "run_replicate.py").acquire()
    except RunLocked as e:
        sys.exit(f"STOP: {e}")
    stack = make_real(a.config, calllog=CallLog("calls.jsonl"))
    used_up = stack.exhausted()
    if used_up:
        sys.exit(f"STOP: free quota used up ({used_up}). {resume_hint()}")
    lab = stack.make_lab(log_path="experiments.jsonl", emit=printer)
    lab.ev.suites = suites
    print(f"Playing {enable_parallel(lab.ev, a.workers)} game(s) at a time.")
    res, status = {"decisions": []}, "completed"
    try:
        res = run(lab, targets, "replicate" if a.start_seed == 600 else f"replicate_{a.start_seed}")
    except QuotaExhausted as e:
        status = f"STOP: quota exhausted ({e}). {resume_hint()}"
    except RateLimitError as e:
        status = f"STOP: the provider kept refusing requests (HTTP 429: {e}). Wait 2 minutes and run the same command again; finished work is cached."
    except TransientError as e:
        status = f"STOP: provider temporarily unavailable ({e}). Safe to resume later; work is cached."
    except (KeyboardInterrupt, Stopped):
        status = "stopped by user; run the same command to continue from cache"
    write_report(res, status, stack.player_model, seeds)
    print(f"\nWrote {OUT}/REPLICATE.md and {OUT}/replicate.json")
    if status != "completed":
        print(f"\nPARTIAL: {status}")
    else:
        for d in res["decisions"]:
            print(f"  {'ACCEPTED' if d['accepted'] else 'rejected':8s} (was {d['original_decision']}) {d['label']}: {d['reason']}")


if __name__ == "__main__":
    main()
