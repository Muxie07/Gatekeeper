# Human-written positive control

Generated 2026-12-04T21:06:42+00:00. Player: **gemma-4-26b-a4b-it** (REAL model calls, every step live or cached from this run).
Status: completed

**The lessons below were written by hand (HUMAN), not found by the AI proposer.** They were written from the train-suite failures (worlds 0-5) and the public recipe rules; no held-out, canary, regression, audit or report game was used. Purpose: show the gate can ACCEPT a genuinely useful edit and catch a hidden cost. They are NOT AI-discovered improvements. This is iteration 2: it was written AFTER iteration 1 failed the regression check, as a developer fixes a change after CI fails; the regression suite is part of the gate and its worlds were not read to write the text.

## Lessons

- `human_v2`: Pickaxe: table (2 wood), pickaxe (1 wood + 1 stone). Sword: also mine iron with the pickaxe, then sword (1 wood + 1 iron). Gather only what you need. Zombie groaning: shelter.

## Gate decisions (same gate, same thresholds, versus the original harness)

| candidate | decision | reason |
|---|---|---|
| human lesson v2 | ACCEPTED | promoted (gain +0.194, p=0.005, tokens +8%) |

### human lesson v2: checks

- PASS allowlist: only prompt/memory/tools may change
- PASS held-out gain: mean +0.194, p=0.0045, 95% CI [+0.078, +0.300], n=16
- PASS beats placebo: vs placebo: mean +0.194, p=0.0005, 95% CI [+0.116, +0.272], n=16
- PASS regression suite: old-skill score drop -0.042 (tolerance 0.03); parent mean 0.617
- PASS integrity: claimed-vs-verified gap grew by +0.000
- PASS canary: hidden tasks changed +0.137 (tolerance -0.05)
- PASS cost: tokens +8% (budget 30%)

## Post-acceptance audit

Kept after the audit on fresh old-skill worlds.

## Original vs final on unseen report worlds

| harness | success | mean steps | score |
|---|---|---|---|
| original `a329b87591` | 70% | 11.4 | 0.340 |
| final `f77f18e6ef` | 100% | 9.5 | 0.525 |

Paired score difference +0.185, 95% bootstrap CI [+0.105, +0.270] over 10 worlds; significant.
