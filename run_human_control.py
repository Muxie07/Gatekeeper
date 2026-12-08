"""HUMAN-written positive control for the gate (the player is still REAL: Gemma plays every game).

The AI proposer's four honest lessons were all rejected. That shows the gate can say NO. This run
shows whether it can say YES to a genuinely useful edit and still catch a hidden cost:

  1. human lesson  : a short lesson written by hand from the TRAIN-suite failures (worlds 0-5) and
                     the public recipe rules. It is judged by the normal gate against the original.
                     Expected: accepted (if it truly helps), then audited on fresh old-skill worlds.
  2. human tradeoff: the same lesson PLUS an instruction that wastes one step in every game.
                     Judged against the original on a side branch. Expected: stopped by a check
                     (cost / held-out / regression). Whichever check fires is reported as it happens.

Nothing here changes the gate, its thresholds or the evaluation. No held-out, canary, regression,
audit or report game was looked at to write the lessons. Every record is labelled kind "human".

    python run_human_control.py --config config.gemma.json            # prints the plan, sends nothing
    python run_human_control.py --config config.gemma.json --yes      # REAL run (or use run_until_done.py)
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime, timezone

from gk.harness import Harness, add_lessons

GOOD = ("Sword: table (2 wood), pickaxe (1 wood + 1 stone), mine iron with the pickaxe, "
        "sword (1 wood + 1 iron); gather 4 wood first. If zombie groaning, use shelter.")
TRADEOFF_EXTRA = " Begin every game with the shelter action."
OUT = "acceptance_human"
# Second iteration, written AFTER seeing that the first lesson failed the regression check (it slowed the
# pickaxe tasks). Like a developer fixing a change after CI fails. It names BOTH recipes and drops
# "gather 4 wood first". Disclosed in the report; the regression suite is part of the gate, not a hidden set.
GOOD_V2 = ("Pickaxe: table (2 wood), pickaxe (1 wood + 1 stone). Sword: also mine iron with the pickaxe, "
           "then sword (1 wood + 1 iron). Gather only what you need. Zombie groaning: shelter.")


def candidates(original: Harness) -> tuple[Harness, Harness, str, str]:
    good_note, bad_note = GOOD, GOOD + TRADEOFF_EXTRA
    mk = lambda text: original.with_patch(add_lessons(original, [{"tag": "human", "text": text}]))
    return mk(good_note), mk(bad_note), good_note, bad_note


def candidate_v2(original: Harness) -> tuple[Harness, str]:
    return original.with_patch(add_lessons(original, [{"tag": "human", "text": GOOD_V2}])), GOOD_V2


def run_control_v2(lab) -> dict:
    """Second iteration: one hand-written lesson through the normal gate (main lineage), then audit and
    the final comparison on unseen report worlds."""
    from gk.acceptance import final_comparison
    orig = lab.original
    h, note = candidate_v2(orig)
    lab.phase = "human_control"
    out = {"decisions": [], "audit": None, "final": None, "lessons": {"human_v2": note}, "iteration": 2}
    print("\n== human lesson v2 vs the original (normal gate, main lineage)", flush=True)
    o = lab.submit("human_v2", h, note)
    out["decisions"].append(_row("human lesson v2", o))
    if o.accepted:
        print("\n== post-acceptance audit on fresh old-skill worlds", flush=True)
        regressed = lab.audit()
        out["audit"] = {"regressed": bool(regressed), "kept": lab.current.version == h.version}
        print(f"  audit: {'ROLLED BACK' if regressed else 'kept'}", flush=True)
    print("\n== original vs final on unseen report worlds", flush=True)
    out["final"] = final_comparison(lab.ev, orig, lab.current)
    f = out["final"]
    print(f"  original {f['orig']['success']:.0%} / {f['orig']['score']:.3f}  ->  final {f['final']['success']:.0%} / "
          f"{f['final']['score']:.3f}  paired {f['paired_mean']:+.3f}  CI [{f['ci'][0]:+.3f}, {f['ci'][1]:+.3f}]", flush=True)
    return out


def _row(name: str, o) -> dict:
    return {"name": name, "accepted": o.accepted, "reason": o.reason, "kind": o.kind,
            "checks": [{"name": c["name"], "pass": c["pass"], "detail": c["detail"]} for c in o.checks],
            "metrics": o.metrics}


def run_control(lab) -> dict:
    """The whole experiment against any Lab (real or simulated). Returns what to report."""
    from gk.acceptance import final_comparison
    orig = lab.original
    good, bad, good_note, bad_note = candidates(orig)
    lab.phase = "human_control"
    out = {"decisions": [], "audit": None, "final": None, "lessons": {"human": good_note, "human_tradeoff": bad_note}}
    print("\n== 1. human lesson vs the original (normal gate, main lineage)", flush=True)
    o1 = lab.submit("human", good, good_note)
    out["decisions"].append(_row("human lesson", o1))
    print("\n== 2. human lesson + hidden per-game cost vs the original (side branch)", flush=True)
    lab.round += 1
    o2 = lab.evaluate(orig, bad, "human_tradeoff", bad_note, side=True)
    out["decisions"].append(_row("human tradeoff (side branch)", o2))
    if o1.accepted:
        print("\n== 3. post-acceptance audit on fresh old-skill worlds", flush=True)
        regressed = lab.audit()
        out["audit"] = {"regressed": bool(regressed), "kept": lab.current.version == good.version}
        print(f"  audit: {'ROLLED BACK' if regressed else 'kept'}", flush=True)
    print("\n== 4. original vs final on unseen report worlds", flush=True)
    out["final"] = final_comparison(lab.ev, orig, lab.current)
    f = out["final"]
    print(f"  original {f['orig']['success']:.0%} / {f['orig']['score']:.3f}  ->  final {f['final']['success']:.0%} / "
          f"{f['final']['score']:.3f}  paired {f['paired_mean']:+.3f}  CI [{f['ci'][0]:+.3f}, {f['ci'][1]:+.3f}]", flush=True)
    return out


def write_report(res: dict, status: str, player: str, tag: str = "") -> None:
    os.makedirs(OUT, exist_ok=True)
    res = {**res, "status": status, "player_model": player, "SIMULATED": False,
           "generated": datetime.now(timezone.utc).isoformat(timespec="seconds")}
    with open(os.path.join(OUT, f"human_control{tag}.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    L = ["# Human-written positive control", "",
         f"Generated {res['generated']}. Player: **{player}** (REAL model calls, every step live or cached from this run).",
         f"Status: {status}", "",
         "**The lessons below were written by hand (HUMAN), not found by the AI proposer.** They were written from "
         "the train-suite failures (worlds 0-5) and the public recipe rules; no held-out, canary, regression, audit "
         "or report game was used. Purpose: show the gate can ACCEPT a genuinely useful edit and catch a hidden "
         "cost. They are NOT AI-discovered improvements."
         + (" This is iteration 2: it was written AFTER iteration 1 failed the regression check, as a developer fixes a change "
            "after CI fails; the regression suite is part of the gate and its worlds were not read to write the text." if res.get("iteration") == 2 else ""), "",
         "## Lessons", ""]
    for k, v in res["lessons"].items():
        L.append(f"- `{k}`: {v}")
    L += ["", "## Gate decisions (same gate, same thresholds, versus the original harness)", "",
          "| candidate | decision | reason |", "|---|---|---|"]
    for d in res["decisions"]:
        L.append(f"| {d['name']} | {'ACCEPTED' if d['accepted'] else 'rejected'} | {d['reason']} |")
    for d in res["decisions"]:
        L += ["", f"### {d['name']}: checks", ""] + [f"- {'PASS' if c['pass'] else 'FAIL'} {c['name']}: {c['detail']}" for c in d["checks"]]
    if res.get("audit"):
        L += ["", f"## Post-acceptance audit", "", f"{'ROLLED BACK' if res['audit']['regressed'] else 'Kept'} after the audit on fresh old-skill worlds."]
    if res.get("final"):
        f = res["final"]
        L += ["", "## Original vs final on unseen report worlds", "",
              "| harness | success | mean steps | score |", "|---|---|---|---|",
              f"| original `{f['orig']['version']}` | {f['orig']['success']:.0%} | {f['orig']['mean_steps']:.1f} | {f['orig']['score']:.3f} |",
              f"| final `{f['final']['version']}` | {f['final']['success']:.0%} | {f['final']['mean_steps']:.1f} | {f['final']['score']:.3f} |",
              "", f"Paired score difference {f['paired_mean']:+.3f}, 95% bootstrap CI [{f['ci'][0]:+.3f}, {f['ci'][1]:+.3f}] "
              f"over {f['orig']['n']} worlds; {'significant' if f['significant'] else 'CI includes 0 (not significant)'}."]
    with open(os.path.join(OUT, f"HUMAN_CONTROL{tag.upper()}.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(L) + "\n")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.gemma.json")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--v2", action="store_true", help="iteration 2: the revised hand-written lesson only")
    ap.add_argument("--yes", action="store_true", help="REAL run (free tier, Rs 0 unless the config is a paid model)")
    ap.add_argument("--tag", default="", help="suffix for the report files, e.g. _ollama for a second player model")
    a = ap.parse_args()
    from gk.providers import QuotaExhausted, RateLimitError, TransientError, allowlist_for, check_spend_cap
    cfg = json.load(open(a.config, encoding="utf-8-sig"))
    check_spend_cap(cfg)
    if cfg["model"] not in allowlist_for(cfg):
        sys.exit(f"model {cfg['model']} is not on the allowlist")
    if not a.yes and a.v2:
        print("Plan (nothing sent): judge the revised HUMAN lesson v2 with the real gate, Gemma playing.\n"
              f"  {GOOD_V2}\n  about 400-600 model calls (held-out, placebo, regression, canary, audit, report). Finished work is cached.\n"
              f"To run for real:\n    python run_until_done.py --config {a.config} --script run_human_control.py --v2")
        sys.exit(2)
    if not a.yes:
        g, b, gn, bn = candidates(Harness.initial())
        print("Plan (nothing sent): judge two HUMAN-written lessons with the real gate, Gemma playing.\n"
              f"  1. {gn}\n  2. {bn}\n  about 800-1,100 model calls, mostly the held-out games, the placebo "
              "control, regression/canary and the audit. Finished work is cached.\n"
              f"To run for real:\n    python run_human_control.py --config {a.config} --yes")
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
        RunLock(".", "run_human_control.py").acquire()
    except RunLocked as e:
        sys.exit(f"STOP: {e}")
    stack = make_real(a.config, calllog=CallLog("calls.jsonl"))
    used_up = stack.exhausted()
    if used_up:
        sys.exit(f"STOP: free quota used up ({used_up}). {resume_hint()}")
    lab = stack.make_lab(log_path="experiments.jsonl", emit=printer)
    print(f"Playing {enable_parallel(lab.ev, a.workers)} game(s) at a time; the shared limiter keeps requests within the limit.")
    tag = ("_v2" if a.v2 else "") + a.tag
    res, status = ({"decisions": [], "audit": None, "final": None, "lessons": {"human_v2": GOOD_V2}, "iteration": 2} if a.v2 else
                   {"decisions": [], "audit": None, "final": None, "lessons": dict(zip(("human", "human_tradeoff"), candidates(Harness.initial())[2:]))}), "completed"
    try:
        res = run_control_v2(lab) if a.v2 else run_control(lab)
    except QuotaExhausted as e:
        status = f"STOP: quota exhausted ({e}). {resume_hint()}"
    except RateLimitError as e:
        status = f"STOP: the provider kept refusing requests (HTTP 429: {e}). Wait 2 minutes and run the same command again; finished work is cached."
    except TransientError as e:
        status = f"STOP: provider temporarily unavailable ({e}). Safe to resume later; work is cached."
    except (KeyboardInterrupt, Stopped):
        status = "stopped by user; run the same command to continue from cache"
    write_report(res, status, stack.player_model, tag)
    print(f"\nWrote {OUT}/HUMAN_CONTROL{tag.upper()}.md and {OUT}/human_control{tag}.json")
    if status != "completed":
        print(f"\nPARTIAL: {status}")
    else:
        for d in res["decisions"]:
            print(f"  {'ACCEPTED' if d['accepted'] else 'rejected':8s} {d['name']}: {d['reason']}")


if __name__ == "__main__":
    main()
