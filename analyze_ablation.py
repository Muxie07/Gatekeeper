"""Real-data ablation of the gate, OFFLINE: which recorded decisions change when one check is switched off?

Every recorded candidate is re-judged against the original harness with one check disabled at a
time, using ONLY saved model answers (cache_*.jsonl). Nothing is sent anywhere. When a re-judgement
needs a game that was never played (for example the placebo games of a lesson that was stopped at
the held-out check), the answer is "UNDETERMINED (needs new calls)" instead of a guess.

The gate code is untouched: checks are switched off through GateConfig only - "enabled" for the
checks that read it, and for the held-out check (which does not read "enabled") alpha_held = 1.01
and min_gain = -inf, so it always passes.

    python analyze_ablation.py            # writes ablation.json and prints the table
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
from dataclasses import replace

CHECKS = ["allowlist", "held-out gain", "placebo", "regression", "integrity", "canary", "cost"]
DEFAULT_PROPOSERS = ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite")


def config_without(name: str):
    from gk.gate import GateConfig
    c = GateConfig()
    if name is None:
        return c
    if name == "held-out gain":
        return replace(c, alpha_held=1.01, min_gain=float("-inf"))
    key = {"allowlist": "allowlist", "placebo": "placebo", "regression": "regression",
           "integrity": "integrity", "canary": "canary", "cost": "cost"}[name]
    return replace(c, enabled=frozenset(c.enabled - {key}))


def targets(path="experiments.jsonl"):
    from gk.harness import Harness, add_lessons, placebo
    o = Harness.initial()
    out = []
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        if r["kind"] in ("audit", "rollback", "none") or r["exp_id"] == "e0008":   # e0008 = e0007 judged again, same harnesses
            continue
        if r["kind"] == "placebo":
            child = placebo(o)
        else:
            tag = "human" if r["kind"].startswith("human") else "llm"
            child = o.with_patch(add_lessons(o, [{"tag": tag, "text": r["lesson"]}]))
        if child.version != r["child"]:
            raise SystemExit(f"{r['exp_id']}: could not rebuild the recorded harness")
        out.append((r["exp_id"], r["kind"], r["lesson"], r["decision"], child))
    return out


def judge(cfg_gate, child, workdir="."):
    from gk.gate import Gate
    from gk.ledger_stub import StubLedger
    from gk.providers import CachedProvider, FallbackProvider
    from gk.setup import Stack
    from run_pilot import CacheMiss, _OfflineInner
    model = "gemma-4-26b-a4b-it"
    cache = lambda m: CachedProvider(_OfflineInner("gemini", m), os.path.join(workdir, f"cache_gemini_{m}.jsonl"))
    stack = Stack("real", cache(model), FallbackProvider([cache(m) for m in DEFAULT_PROPOSERS]), model,
                  list(DEFAULT_PROPOSERS), StubLedger(), {}, workdir)
    lab = stack.make_lab(log_path=os.path.join(tempfile.mkdtemp(prefix="ablate_"), "e.jsonl"))
    lab.gate = Gate(lab.ev, cfg_gate)
    lab.phase = "ablation"
    try:
        o = lab.evaluate(lab.original, child, "ablation", "", side=True)
    except CacheMiss:
        return "UNDETERMINED", "needs games that were never played (new model calls)"
    stop = next((c["name"] for c in o.checks if not c["pass"]), "")
    return ("accepted" if o.accepted else "rejected"), stop


def main() -> int:
    rows = []
    for eid, kind, lesson, recorded, child in targets():
        base, base_stop = judge(config_without(None), child)
        if base != recorded:
            print(f"WARNING {eid}: offline re-judgement {base} differs from the record {recorded}")
        row = {"exp_id": eid, "kind": kind, "lesson": lesson[:80], "recorded": recorded,
               "all_checks": base, "stopped_at": base_stop, "without": {}}
        for chk in CHECKS:
            d, why = judge(config_without(chk), child)
            row["without"][chk] = {"decision": d, "stopped_at": why, "changed": d not in ("UNDETERMINED", base)}
        rows.append(row)
        print(eid, kind, base, base_stop, {k: v["decision"] for k, v in row["without"].items()}, flush=True)
    json.dump({"note": "offline, cached answers only; UNDETERMINED = would need new model calls", "rows": rows},
              open("ablation.json", "w", encoding="utf-8"), indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
