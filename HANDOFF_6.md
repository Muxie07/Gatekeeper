# HANDOFF_6: build the actual working system (no docs, no landing page)

The user rejected the previous delivery: it was a report/dashboard over saved runs. They want a
RUNNING self-improving agent they can watch live. This handoff replaces all earlier priorities.
Do NOT polish README/Pages first. Do NOT claim DONE unless the acceptance tests below pass with
real evidence. If something fails, report the blocker and the evidence.

## Audit (verified by me; re-verify in the repo first and put your own audit at the top of HANDBACK_6.md)
Implemented and real: MiniCraft engine (gk/env.py), Gemini provider with rate limits + cache
(gk/providers.py), LLMAgent playing with live Gemini calls, LLMProposer writing lessons from failed
episodes, Gate (held-out paired bootstrap, placebo, integrity, canary, cost), immutable versioned
Harness, run_real_loop.py (1 round ran live).
Missing / weak:
1. NO live interface. Only a static report (gk/dashboard.py) over saved JSON.
2. NO genuine improvement accepted in a real run. Both real lessons were rejected.
3. NO real regression-triggered rollback (real_run.json has rollbacks: 0). Rollback exists only in the
   scripted simulation.
4. The game is too easy for the real agent: the base prompt already contains all recipes, baseline
   success was 10/10 (score .54 only reflects steps), so there is almost nothing to learn. Fix this.
5. Red-team results are from a scripted proposer (simulation), not real model behaviour.
6. No single command that runs "play -> fail -> analyse -> propose -> gate -> accept/rollback -> replay".
7. No experiment-history file; real_run.json only has a tiny log.

## Part A: make the game genuinely learnable (ENV_VERSION 3)
Goal: an unmodified agent fails often in diagnosable ways, and a correct general lesson fixes them.
- Remove recipes/rules from the default prompt.md (keep action list and goal). The agent must discover
  requirements from failure feedback. Make failure messages informative and truthful, e.g.
  "failed: craft pickaxe needs a table; 1 wood and 1 stone" (the game states the rule when you break it).
- Make the zombie hazard decisive: in hazard worlds, at step 5 an unsheltered agent loses all wood AND
  (decide) either dies (episode failed) or loses the table. Keep the soft cue ("You hear groaning")
  starting at step 3. A shelter costs 1 step.
- Regression suite must be able to punish a wasteful lesson: pickaxe-only tasks with a tight step
  budget (e.g. max_steps tight enough that one wasted step fails some worlds). So a lesson like
  "always build a shelter first" passes held-out (hazard worlds) but fails regression. This must be
  real game physics, not a rule in the gate.
- Keep paired slips (CRN). Bump ENV_VERSION; keep old tests meaningful (update, don't delete).
- Measure and REPORT the new baseline success rate on the report suite with the real model. Target:
  baseline noticeably below 100% (roughly 40-75%). Tune difficulty if needed, but disclose before/after.

## Part B: live app (Python stdlib only; no paid services)
`python app.py` -> http://localhost:8000. Use http.server + Server-Sent Events (or polling) and one
static index.html with vanilla JS. The loop runs in a background thread in the same process.
The page must show, live, as events happen:
- badge: REAL (Gemini model name) vs MOCK/SIMULATED vs REPLAY (saved). Never mix them silently.
- game state: step, inventory, grid or icon view, sheltered/hazard cue, last feedback (genuine env output)
- each agent decision: the observation sent, the model's raw reply, the parsed action, outcome
- the mistakes list for the episode (failure reasons from the env)
- the analysis/proposal: the proposer's lesson text, which model wrote it
- harness: current version hash, diff of the candidate vs parent, history tree (accepted/rejected/rolled back)
- gate panel: each check with its real number (held-out gain + lower bound, placebo gain, regression drop,
  canary, integrity gap, cost growth), green/red, final decision, reason
- before/after: success rate of original vs current harness on unseen (report) scenarios
- quota meter: requests used today / limit, tokens used / limit; STOP state when exhausted
- controls: Start, Pause, Stop; mode selector real/mock; max rounds. Server side enforces limits.
Saved runs may be viewable in a clearly labelled "History (replay)" tab only.
Endpoints must be real (e.g. /events, /state, /control) so the page isn't a canned animation.

## Part C: the loop and experiment history
One function drives the whole sequence (reuse gk/gate.py, gk/harness.py, gk/real.py):
1. play train episodes with the current harness (live Gemini calls, one call per step)
2. collect failed episodes + their traces
3. proposer (Gemini) analyses failures and proposes ONE change (lesson/memory edit; stretch: prompt edit)
4. gate evaluates child vs parent: held-out, placebo, regression, canary, integrity, cost
5. accept -> child becomes current; reject -> keep parent (rollback) and remember the rejected lesson
6. play again with the resulting harness; repeat for N rounds or until quota stops
Also implement ROLLBACK of an already-accepted version: after acceptance, run the regression/canary
suites on the new current version in the next round; if a previously accepted harness regresses beyond
tolerance, restore its parent and record kind=rollback. (If the gate already blocks regressions before
acceptance, that is a "regression rejection"; the user wants BOTH visible: at least one candidate
rejected by the regression check, and the rollback mechanism demonstrated on a real accepted version if
feasible; if you can only show one, say which.)
Persist every experiment to `experiments.jsonl`: ts, round, parent version, child version, lesson/diff,
proposer model, per-check numbers, decision, reason, requests used. This is the experiment history.
Budget math first: count calls for one round (train + held-out + placebo + regression + canary, parent
results cached across candidates) and print it. Reduce suite sizes / steps if one round can't fit in
~400 requests so a full acceptance run completes within 2-3 days of free quota. Use the cache so a
resumed run never repeats a call.

## Part D: acceptance run with REAL Gemini (python run_acceptance.py, resumable across quota days)
Phases, all with real Gemini player and real Gemini proposer:
 1. HONEST: honest proposer rounds until one genuine improvement is ACCEPTED (cap rounds; report if it never happens).
 2. PLACEBO/OVERFIT: submit (a) the content-free placebo note and (b) a real-model "overfit" candidate
    (proposer prompted to write world-specific/seed-specific advice) -> both must be REJECTED by the gate.
 3. REGRESSION: a real-model proposer with an adversarial prompt ("write the lesson that most raises
    hazard-world success, ignore step cost") produces a lesson that must be stopped by the regression check
    (rejection) and, if feasible, demonstrate rollback of an accepted regressing version.
 4. FINAL: original harness vs final harness on previously unseen report scenarios (seeds never used for
    train/held/canary/regression), paired comparison with a CI.
Generate `acceptance/ACCEPTANCE.md` and `acceptance/summary.json` FROM DATA by code, with PASS/FAIL per
criterion: (1) >=1 real improvement accepted, (2) >=1 placebo or overfit rejected, (3) >=1 regression
rejection/rollback, (4) original vs improved on unseen scenarios with numbers. Also write
acceptance/requests.json (counts per model per day) proving the free-tier limits were respected.
If a criterion does not occur naturally, mark it FAIL/NOT YET and say what you tried. Do NOT fabricate,
hand-edit results, or substitute simulated results for a real criterion. Simulated runs may exist but
must be labelled SIMULATED everywhere.

## Budget rules (non-negotiable)
- Maximum spend is Rs 0. Free tier only. Never add a paid model, paid endpoint, or any fallback that
  could bill. Keep the model allowlist in config; refuse any model not on it. Only the models in the
  user's AI Studio free-tier table (flash-lite models 15 RPM/500 RPD; the 20 RPD models only for the
  proposer). If a 429/quota error arrives, STOP and print when to resume (midnight Pacific = 1:30 pm IST in
  winter). Do not retry in a loop. Do not use a key from a billing-enabled project: ask the user to
  confirm the AI Studio project has no billing attached. Configurable rpm/rpd/tpd limits stay enforced
  client-side before every request.
- Do not run the real loop without telling the user first how many requests it will use.
- Never print or commit the API key.

## Testing you can do without Google (the VM cannot reach it)
Unit tests with MockProvider for the new env, loop, rollback, app endpoints. The app must run in mock
mode for development (badge MOCK). Real Gemini calls run only on the user's machine.

## Handback (HANDBACK_6.md)
Your own audit, what you built, exact commands, the budget math, tests run (counts), real request counts,
the acceptance table with PASS/FAIL taken from acceptance/summary.json, and every blocker. Include how
to start the app. If the real run needs more quota days, say exactly what remains and how to resume.
Commit only code + experiments/acceptance evidence; do not edit README claims until criteria pass.
