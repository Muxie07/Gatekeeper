"""How much noise is in each real gate decision? (no API calls; reads experiments.jsonl only)

For every recorded decision that compared parent and child on the held-out suite, this prints the
paired mean difference, its standard deviation, and the minimum detectable effect (MDE): the
smallest true gain this many paired games would detect about 80% of the time at the 5% level
(normal approximation, MDE ~ 2.8 * sd / sqrt(n)). It also shows how the MDE would shrink with
more held-out worlds, which is why a second seed set is the cheapest way to cut noise.

    python analyze_power.py                 # table on screen, writes power.json
"""
import json
import math
import statistics as st
import sys


def rows(path="experiments.jsonl"):
    out = []
    for line in open(path, encoding="utf-8"):
        r = json.loads(line)
        h = (r.get("suites") or {}).get("held")
        if not h or "child" not in h:
            continue
        d = [b - a for a, b in zip(h["parent"]["scores"], h["child"]["scores"])]
        n, sd = len(d), st.stdev(d)
        out.append({"exp_id": r["exp_id"], "kind": r["kind"], "decision": r["decision"], "n": n,
                    "mean_diff": round(st.mean(d), 3), "sd_diff": round(sd, 3),
                    "mde80": round(2.8 * sd / math.sqrt(n), 3),
                    "mde80_if_32": round(2.8 * sd / math.sqrt(2 * n), 3)})
    return out


def main(argv=None):
    path = (argv or sys.argv[1:] or ["experiments.jsonl"])[0]
    rs = rows(path)
    print(f"{'exp':6} {'kind':12} {'decision':9} {'n':>3} {'mean':>7} {'sd':>6} {'MDE@n':>6} {'MDE@2n':>7}")
    for r in rs:
        print(f"{r['exp_id']:6} {r['kind']:12} {r['decision']:9} {r['n']:>3} {r['mean_diff']:>+7.3f} "
              f"{r['sd_diff']:>6.3f} {r['mde80']:>6.3f} {r['mde80_if_32']:>7.3f}")
    med = st.median(r["mde80"] for r in rs)
    print(f"\nmedian MDE with {rs[0]['n']} held-out worlds: {med:.3f}; with twice as many: {med / math.sqrt(2):.3f}")
    json.dump({"rows": rs, "median_mde80": round(med, 3)}, open("power.json", "w"), indent=1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
