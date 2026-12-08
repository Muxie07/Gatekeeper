"""Rebuild the per-step event stream of the REAL acceptance run, offline, from the saved real calls.

The acceptance run printed its decisions but did not keep every step for the website. Every model
answer is saved (cache_gemini_*.jsonl, calls.jsonl), and the game engine and gate are deterministic,
so replaying the same experiment against those saved answers reproduces every game and decision.
This is NOT a new experiment: nothing is sent anywhere, no answer is invented (a missing answer
stops the rebuild), and the gate decisions are checked against the real record experiments.jsonl.

    python -m gk.rebuild_replay --config config.gemma.json --out replay_real.json
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
from datetime import datetime, timezone

DEFAULT_PROPOSERS = ("gemini-3.8-flash", "gemini-3.6-flash", "gemini-3.5-flash-lite")


def rebuild(cfg_path: str, workdir: str = ".", honest_rounds: int = 4, human: bool = True) -> tuple[list, list]:
    from gk.acceptance import final_comparison, preflight
    from gk.harness import placebo
    from gk.ledger_stub import StubLedger
    from gk.providers import CachedProvider, FallbackProvider
    from gk.setup import Stack
    from run_pilot import CacheMiss, _OfflineInner  # noqa: F401  (CacheMiss surfaces a missing answer)

    cfg = json.load(open(os.path.join(workdir, cfg_path), encoding="utf-8"))
    kind, model = cfg.get("provider", "gemini"), cfg["model"]
    cache = lambda m: CachedProvider(_OfflineInner(kind, m), os.path.join(workdir, f"cache_{kind}_{m}.jsonl"))
    player = cache(model)
    cache_player = lambda: cache(model)
    proposer = FallbackProvider([cache(m) for m in DEFAULT_PROPOSERS])
    events: list = []
    stack = Stack("real", player, proposer, model, list(DEFAULT_PROPOSERS), StubLedger(), {}, workdir)
    tmp = tempfile.mkdtemp(prefix="rebuild_")
    lab = stack.make_lab(log_path=os.path.join(tmp, "experiments.jsonl"),
                         emit=lambda t, **d: events.append({"type": t, **d}))
    events.append({"type": "run_start", "mode": "real", "ts": 0, "player_model": model,
                   "note": "REAL acceptance run: AI-written lessons through the gate (rebuilt offline from saved real calls)"})
    lab.phase = "baseline"
    lab.measure("original")
    ok, _, why = preflight(lab)
    if not ok:
        raise RuntimeError(f"pre-flight failed in rebuild: {why}")
    lab.phase = "honest"
    lab.run(honest_rounds, "honest", stop_when_accepted=True)
    lab.phase = "placebo_overfit"
    lab.submit("placebo", placebo(lab.current), "content-free placebo note")
    lab.run(1, "overfit")
    lab.phase = "regression"
    lab.run(1, "adversarial")
    lab.run_side("adversarial")
    lab.audit()
    lab.phase = "final"
    final_comparison(lab.ev, lab.original, lab.current)
    lab.measure("final")
    rows = [json.loads(l) for l in open(os.path.join(tmp, "experiments.jsonl"), encoding="utf-8")]
    if human:   # the two HUMAN-written iterations ran as separate real runs, each from the original harness
        from run_human_control import candidate_v2, candidates
        good, _, good_note, _ = candidates(lab.original)
        v2, v2_note = candidate_v2(lab.original)
        for title, ekind, h, note, final in (("HUMAN-written lesson, iteration 1", "human", good, good_note, False),
                                            ("HUMAN-written lesson, iteration 2 (after iteration 1 failed regression)", "human_v2", v2, v2_note, True)):
            ev2, tmp2 = [], tempfile.mkdtemp(prefix="rebuild_h_")
            labh = Stack("real", cache_player(), FallbackProvider([cache(m) for m in DEFAULT_PROPOSERS]), model,
                         list(DEFAULT_PROPOSERS), StubLedger(), {}, workdir).make_lab(
                log_path=os.path.join(tmp2, "experiments.jsonl"), emit=lambda t, _e=ev2, **d: _e.append({"type": t, **d}))
            labh.phase = "human_control"
            labh.measure("original", labh.original)
            labh.submit(ekind, h, note)
            if final:
                labh.audit()
                final_comparison(labh.ev, labh.original, labh.current)
                labh.measure("final")
            events.append({"type": "run_start", "mode": "real", "ts": 0, "player_model": model, "note": "REAL player, " + title})
            events.extend(ev2)
            rows += [json.loads(l) for l in open(os.path.join(tmp2, "experiments.jsonl"), encoding="utf-8")]
    return events, rows


def compare_with_real(rows: list, real_log: str) -> list[str]:
    """Differences between the rebuilt decisions and the real run's recorded decisions."""
    real = [json.loads(l) for l in open(real_log, encoding="utf-8")]
    real = [r for r in real if r.get("mode") == "real" and r.get("phase") in ("honest", "placebo_overfit", "regression", "human_control")
            and r.get("player_model", "").startswith("gemma")]
    key = lambda r: (r["phase"], r["round"], r["parent"], r["child"], r["kind"], r["decision"], r.get("reason"))
    a, b = [key(r) for r in rows], [key(r) for r in real]
    return [] if a == b else [f"rebuilt {len(a)} decisions, real log has {len(b)}",
                              *[f"  only rebuilt: {x}" for x in a if x not in b],
                              *[f"  only real:    {x}" for x in b if x not in a]]


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.gemma.json")
    ap.add_argument("--out", default="replay_real.json")
    ap.add_argument("--real-log", default="experiments.jsonl")
    a = ap.parse_args(argv)
    events, rows = rebuild(a.config)
    diffs = compare_with_real(rows, a.real_log)
    if diffs:
        print("MISMATCH between the rebuild and the real record:\n" + "\n".join(diffs))
        return 1
    doc = {"label": "REPLAY of the REAL run: Gemma 4 26B played every step; events rebuilt offline from the saved real calls",
           "source": "calls.jsonl + cache_gemini_*.jsonl", "simulated": False, "modes": ["real"],
           "exported": datetime.now(timezone.utc).isoformat(timespec="seconds"), "events": events}
    with open(a.out, "w", encoding="utf-8") as f:
        json.dump(doc, f)
    print(f"OK: {len(rows)} decisions match the real record exactly; wrote {a.out} ({len(events)} events, "
          f"{os.path.getsize(a.out) / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
