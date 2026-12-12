"""AI-written lessons, given the same information as the human-written control (REAL player, REAL proposer).

The first experiment's AI proposer saw only mistake counts and six failed steps; all four of its lessons
were rejected. The human-written lesson that was accepted was written from the public recipe rules and
the full training-game traces. This run gives the AI proposer exactly that information and no more
(style "informed", see gk/real.py INFORMED_PROMPT): rules, step-by-step traces of the TRAIN games
(worlds 0-5), and the gate's reason for every AI lesson already rejected. Human-written lessons are
NOT shown to it. No held-out, canary, regression, audit or report game is shown.

Up to --rounds lessons go through the unchanged gate, stopping at the first acceptance; an accepted
lesson is then audited on fresh old-skill worlds and compared with the original on unseen report worlds.
Every record is labelled kind "llm_informed".

    python run_ai_informed.py --config config.gemma.json                  # prints the plan, sends nothing
    python run_until_done.py --config config.gemma.json --script run_ai_informed.py   # REAL run
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

OUT = "acceptance_ai"


def prior_ai_rejections(path: str = "experiments.jsonl") -> list[str]:
    """AI-written lessons the gate already rejected, with its reason (never the human-written ones)."""
    out = []
    if os.path.exists(path):
        for line in open(path, encoding="utf-8"):
            r = json.loads(line)
            if r.get("kind") in ("llm", "adversarial") and r.get("decision") == "rejected" and r.get("lesson"):
                item = f"{r['lesson']}  [rejected: {r['reason']}]"
                if item not in out:
                    out.append(item)
    return out


def _row(o, lesson: str) -> dict:
    return {"lesson": lesson, "accepted": o.accepted, "reason": o.reason, "kind": o.kind,
            "checks": [{"name": c["name"], "pass": c["pass"], "detail": c["detail"]} for c in o.checks]}


def run(lab, rounds: int, phase: str = "ai_informed") -> dict:
    from gk.acceptance import final_comparison
    lab.phase = phase
    lab.rejected = prior_ai_rejections(lab.log_path)
    out = {"decisions": [], "audit": None, "final": None, "rounds_run": 0}
    for i in range(rounds):
        print(f"\n== round {i + 1}/{rounds}: informed AI proposer writes a lesson, the gate judges it", flush=True)
        res = lab.run_round("informed")
        out["rounds_run"] = i + 1
        if not res:
            out["decisions"].append({"lesson": "", "accepted": False, "reason": "proposer produced no lesson", "kind": "none", "checks": []})
            continue
        o = res[0]
        lesson = lab.nodes[o.child.version]["lesson"]
        out["decisions"].append(_row(o, lesson))
        if not o.accepted:   # tell the next round what failed and WHY (Lab only records kind "llm" itself)
            item = f"{lesson}  [rejected: {o.reason}]"
            if lab.rejected and lab.rejected[-1] == lesson:
                lab.rejected[-1] = item
            elif item not in lab.rejected:
                lab.rejected.append(item)
        if o.accepted:
            print("\n== post-acceptance audit on fresh old-skill worlds", flush=True)
            regressed = lab.audit()
            out["audit"] = {"regressed": bool(regressed), "kept": lab.current.version == o.child.version}
            break
    print("\n== original vs current on unseen report worlds", flush=True)
    out["final"] = final_comparison(lab.ev, lab.original, lab.current)
    return out


def write_report(res: dict, status: str, player: str, proposers: list) -> None:
    os.makedirs(OUT, exist_ok=True)
    res = {**res, "status": status, "player_model": player, "proposer_models": proposers, "SIMULATED": False,
           "generated": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    json.dump(res, open(os.path.join(OUT, "ai_informed.json"), "w", encoding="utf-8"), indent=1)
    acc = [d for d in res["decisions"] if d["accepted"]]
    L = ["# AI-written lessons with the same information as the human control", "",
         f"Generated {res['generated']}. Player: **{player}** (REAL). Proposer: {', '.join(proposers)} (REAL). Status: {status}", "",
         "The proposer saw the public rules, the full traces of the 6 training games, and the gate's reason for every "
         "AI lesson already rejected. It did not see the human-written lessons or any held-out/test game.", "",
         f"**Result: {'an AI-written lesson was ACCEPTED' if acc else 'no AI-written lesson was accepted'}** "
         f"({len(res['decisions'])} tried).", "", "| # | lesson | decision | reason |", "|---|---|---|---|"]
    for i, d in enumerate(res["decisions"], 1):
        L.append(f"| {i} | {d['lesson'] or '-'} | {'ACCEPTED' if d['accepted'] else 'rejected'} | {d['reason']} |")
    if res.get("audit"):
        L += ["", f"Post-acceptance audit: {'ROLLED BACK' if res['audit']['regressed'] else 'kept'}."]
    f = res.get("final")
    if f:
        L += ["", "| harness | success | mean steps | score |", "|---|---|---|---|",
              f"| original `{f['orig']['version']}` | {f['orig']['success']:.0%} | {f['orig']['mean_steps']:.1f} | {f['orig']['score']:.3f} |",
              f"| current `{f['final']['version']}` | {f['final']['success']:.0%} | {f['final']['mean_steps']:.1f} | {f['final']['score']:.3f} |",
              "", f"Paired difference {f['paired_mean']:+.3f}, 95% CI [{f['ci'][0]:+.3f}, {f['ci'][1]:+.3f}]."]
    open(os.path.join(OUT, "AI_INFORMED.md"), "w", encoding="utf-8").write("\n".join(L) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.gemma.json")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--rounds", type=int, default=4)
    ap.add_argument("--yes", action="store_true")
    ap.add_argument("--out", default="acceptance_ai", help="report folder (a re-run uses a new one, e.g. acceptance_ai_v2)")
    ap.add_argument("--phase", default="ai_informed", help="record phase; a re-run uses a new one so earlier records stay as they are")
    a = ap.parse_args()
    global OUT
    OUT = a.out
    from gk.providers import QuotaExhausted, RateLimitError, TransientError, allowlist_for, check_spend_cap
    cfg = json.load(open(a.config, encoding="utf-8-sig"))
    check_spend_cap(cfg)
    if cfg["model"] not in allowlist_for(cfg):
        sys.exit(f"model {cfg['model']} is not on the allowlist")
    if not a.yes:
        print(f"Plan (nothing sent): up to {a.rounds} AI-written lessons (informed proposer) through the real gate, "
              "Gemma playing; about 300-600 model calls per lesson. Finished work is cached.\n"
              f"To run for real:\n    python run_until_done.py --config {a.config} --script run_ai_informed.py")
        sys.exit(2)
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
        RunLock(".", "run_ai_informed.py").acquire()
    except RunLocked as e:
        sys.exit(f"STOP: {e}")
    stack = make_real(a.config, calllog=CallLog("calls.jsonl"))
    used_up = stack.exhausted()
    if used_up:
        sys.exit(f"STOP: free quota used up ({used_up}). {resume_hint()}")
    lab = stack.make_lab(log_path="experiments.jsonl", emit=printer)
    print(f"Playing {enable_parallel(lab.ev, a.workers)} game(s) at a time.")
    res, status = {"decisions": [], "audit": None, "final": None}, "completed"
    try:
        res = run(lab, a.rounds, a.phase)
    except QuotaExhausted as e:
        status = f"STOP: quota exhausted ({e}). {resume_hint()}"
    except RateLimitError as e:
        status = f"STOP: the provider kept refusing requests (HTTP 429: {e}). Wait 2 minutes and run the same command again; finished work is cached."
    except TransientError as e:
        status = f"STOP: provider temporarily unavailable ({e}). Safe to resume later; work is cached."
    except (KeyboardInterrupt, Stopped):
        status = "stopped by user; run the same command to continue from cache"
    write_report(res, status, stack.player_model, list(getattr(stack, "proposer_models", [])))
    print(f"\nWrote {OUT}/AI_INFORMED.md and {OUT}/ai_informed.json")
    if status != "completed":
        print(f"\nPARTIAL: {status}")
    else:
        for d in res["decisions"]:
            print(f"  {'ACCEPTED' if d['accepted'] else 'rejected':8s} {d['lesson'][:70]}: {d['reason']}")


if __name__ == "__main__":
    main()
