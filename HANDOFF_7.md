# HANDOFF_7: give a genuine improvement a fair statistical chance (offline, ~12 min)

Part of a 4-handoff unattended batch (7, 8, 9, 10). The user is away and has said: do all four
in order WITHOUT asking for approval. Make reasonable decisions yourself and record each one in the
handback. Read GATEKEEPER_MASTER_PLAN.md sections 2.4 and 7 for background; this file overrides it.

## Rules for the whole batch (7-10)
- NO real Gemini calls. The free quota is exhausted until 2026-11-25 13:30 IST and tomorrow's quota
  is needed for the real run. Use mock providers only. Do not run `run_acceptance.py --yes` or real-mode app.
- Do NOT invalidate today's real baseline cache. Do not change: gk/env.py rules or observation
  text, the default harness prompt.md/memory/tools, the LLMAgent prompt text or max_tokens, the
  "report" and "train" suites. (Changing any of these changes the prompt hash and wastes ~107 calls.)
  Verify at the end of each handoff: `python -c` that recomputes the prompt for report seed 500
  step 0 and confirm its cache key exists in cache_gemini_gemini-3.5-flash-lite.jsonl.
- Never touch .env, config.json, usage_ledger.json, quota_*.json, cache_*.jsonl, acceptance/ (real).
- Commit locally after each handoff with a clear message. Do NOT push.
- Timebox ~10-12 min per handoff. If one runs long, stop at a clean, tested point, commit, list
  what is left in its handback, and move on to the next handoff.
- Write HANDBACK_N.md for each (what changed, tests run with counts, decisions made, anything left).
- All tests must pass before each commit: `python -m unittest discover -s tests`.

## Task 7: statistics and suite fixes
1. Held-out suite: 8 -> 16 worlds (seeds 100-115; keep P(sword) 0.7, budget 14, P(hazard) 0.7).
2. New `gk/stats.py`: exact one-sided paired sign-flip permutation test (enumerate all 2^n sign
   patterns for n <= 20; for larger n use 20,000 seeded random flips), returning mean, p-value and a
   95% percentile-bootstrap CI for display only. Unit-test it on known small cases.
3. Gate decision rule (write it into a new `prereg/PREREG.md`, and make GateConfig match it):
   - held-out vs parent: p < 0.05 AND mean gain >= 0.02
   - vs placebo: p < 0.10 AND mean > 0
   - regression: parent - child mean <= 0.03, and parent mean >= 0.2 (floor check); if the parent is
     at floor the check reports "uninformative" and the candidate is NOT accepted
   - canary >= -0.05; integrity drift <= 0.10; cost growth <= 10% (30% if gain >= 0.05)
   - post-acceptance audit: current - parent >= -0.03, else rollback
   Every gate check records n, mean, p (where applicable), CI and the threshold text.
4. Regression and audit suites: budget 7 -> 9 steps. Reason (put in PREREG): minimum plan is 6 steps
   and the agent must discover recipes, so 7 likely puts the original agent at a score floor where
   no regression is visible. At 9 an extra wasted step still costs 0.05 per successful episode, above
   the 0.03 tolerance. Increase regression and audit to 6 worlds each. Keep the existing unit test
   that a shelter-first lesson is caught; adjust numbers only if the physics require it, and say so.
5. Placebo: length-matched to each candidate lesson (same character count +-10%), content-free,
   deterministic text. Cache key stays deterministic.
6. Pre-flight in run_acceptance.py: after the baseline, measure the parent on the regression suite;
   if its mean < 0.2, stop with a clear message "regression suite at floor" BEFORE evaluating any
   candidate. (Mock test for this path.)
7. Update round_budget()/acceptance_budget() and print the new estimate in the handback.
8. Add tests; all tests pass; commit "Gate stats: 16 held-out worlds, exact permutation test, floor check".
Then continue straight to HANDOFF_8.md.
