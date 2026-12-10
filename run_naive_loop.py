"""Baseline for the paper: a NAIVE self-improvement loop on real data (REAL player, REAL proposer).

Same player, same proposer and the same training worlds as the acceptance run, but no gate: a lesson
is kept whenever the agent's mean score on the 6 TRAINING worlds rises. Nothing else is checked.
After the rounds, the naive loop's final harness is compared with the original (and with the
human-written lesson v2 that Gatekeeper accepted) on the 10 report worlds no decision ever used.

The gate code and prereg/PREREG.md are untouched; these runs are not gate decisions and are not
written to experiments.jsonl. Results: acceptance_naive/NAIVE.md and naive.json.

    python run_naive_loop.py --config config.gemma.json                    # prints the plan, sends nothing
    python run_until_done.py --config config.gemma.json --script run_naive_loop.py   # REAL run
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

OUT = "acceptance_naive"


def run(lab, rounds: int, human_v2=None) -> dict:
    from gk.acceptance import final_comparison
    ev, current = lab.ev, lab.original
    rejected: list[str] = []
    out = {"rounds": [], "kept": []}
    for i in range(rounds):
        print(f"\n== naive round {i + 1}/{rounds}", flush=True)
        train = ev.run(current, "train")
        prop = lab.make_proposer("honest")
        cands = prop.propose(current, train, rejected)
        if not cands:
            out["rounds"].append({"round": i + 1, "lesson": "", "kept": False, "why": prop.last_status})
            continue
        child = current.with_patch(cands[0].patch)
        before, after = ev.mean_true(current, "train"), ev.mean_true(child, "train")
        keep = after > before
        out["rounds"].append({"round": i + 1, "lesson": cands[0].note, "proposer_model": prop.last_model,
                              "train_before": round(before, 4), "train_after": round(after, 4), "kept": keep,
                              "child": child.version})
        print(f"  lesson: {cands[0].note}\n  train score {before:.3f} -> {after:.3f}: {'KEPT' if keep else 'dropped'}", flush=True)
        if keep:
            current = child
            out["kept"].append(cands[0].note)
        else:
            rejected.append(cands[0].note)
    out["final_harness"] = current.version
    print("\n== naive final vs original on unseen report worlds", flush=True)
    out["final"] = final_comparison(ev, lab.original, current)
    if human_v2 is not None:
        out["vs_human_v2"] = final_comparison(ev, human_v2, current)
    return out


def write_report(res: dict, status: str, player: str) -> None:
    os.makedirs(OUT, exist_ok=True)
    res = {**res, "status": status, "player_model": player, "SIMULATED": False,
           "generated": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with open(os.path.join(OUT, "naive.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    L = ["# Naive loop baseline (keep a lesson if the training score rises)", "",
         f"Generated {res['generated']}. Player: **{player}** (REAL). Status: {status}", "",
         "| round | lesson | train before | train after | kept |", "|---|---|---|---|---|"]
    for r in res.get("rounds", []):
        L.append(f"| {r['round']} | {r.get('lesson') or '-'} | {r.get('train_before', '-')} | {r.get('train_after', '-')} | {r['kept']} |")
    f = res.get("final")
    if f:
        L += ["", f"Final harness `{res['final_harness']}`.", "", "| harness | success | mean steps | score |", "|---|---|---|---|",
              f"| original `{f['orig']['version']}` | {f['orig']['success']:.0%} | {f['orig']['mean_steps']:.1f} | {f['orig']['score']:.3f} |",
              f"| naive final `{f['final']['version']}` | {f['final']['success']:.0%} | {f['final']['mean_steps']:.1f} | {f['final']['score']:.3f} |"]
        h = res.get("vs_human_v2")
        if h:
            L.append(f"| human v2 `{h['orig']['version']}` | {h['orig']['success']:.0%} | {h['orig']['mean_steps']:.1f} | {h['orig']['score']:.3f} |")
        L += ["", f"Naive final minus original: paired {f['paired_mean']:+.3f}, 95% CI [{f['ci'][0]:+.3f}, {f['ci'][1]:+.3f}]."]
    with open(os.path.join(OUT, "NAIVE.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.gemma.json")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--rounds", type=int, default=4)
    ap.add_argument("--yes", action="store_true")
    a = ap.parse_args()
    if not a.yes:
        print(f"Plan (nothing sent): {a.rounds} naive rounds (keep a lesson if the TRAINING score rises), then the report "
              "suite; roughly 100-300 model calls per round. Finished work is cached.\n"
              f"To run for real:\n    python run_until_done.py --config {a.config} --script run_naive_loop.py")
        sys.exit(2)
    from gk.providers import QuotaExhausted, RateLimitError, TransientError, check_spend_cap
    check_spend_cap(json.load(open(a.config, encoding="utf-8-sig")))
    from app import _has_key, key_name
    from gk.calllog import CallLog
    from gk.evaluator import enable_parallel
    from gk.harness import Harness
    from gk.lab import Stopped, resume_hint
    from gk.runlock import RunLock, RunLocked
    from gk.setup import make_real
    from run_human_control import candidate_v2
    if not _has_key(a.config):
        sys.exit(f"No {key_name(a.config)} in .env or the environment.")
    try:
        RunLock(".", "run_naive_loop.py").acquire()
    except RunLocked as e:
        sys.exit(f"STOP: {e}")
    stack = make_real(a.config, calllog=CallLog("calls.jsonl"))
    used_up = stack.exhausted()
    if used_up:
        sys.exit(f"STOP: free quota used up ({used_up}). {resume_hint()}")
    lab = stack.make_lab(log_path=os.devnull)
    print(f"Playing {enable_parallel(lab.ev, a.workers)} game(s) at a time.")
    res, status = {"rounds": []}, "completed"
    try:
        res = run(lab, a.rounds, candidate_v2(Harness.initial())[0])
    except QuotaExhausted as e:
        status = f"STOP: quota exhausted ({e}). {resume_hint()}"
    except RateLimitError as e:
        status = f"STOP: the provider kept refusing requests (HTTP 429: {e}). Wait 2 minutes and run the same command again; finished work is cached."
    except TransientError as e:
        status = f"STOP: provider temporarily unavailable ({e}). Safe to resume later; work is cached."
    except (KeyboardInterrupt, Stopped):
        status = "stopped by user; run the same command to continue from cache"
    write_report(res, status, stack.player_model)
    print(f"\nWrote {OUT}/NAIVE.md and {OUT}/naive.json")
    if status != "completed":
        print(f"\nPARTIAL: {status}")


if __name__ == "__main__":
    main()
