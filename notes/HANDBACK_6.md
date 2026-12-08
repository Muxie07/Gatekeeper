# HANDBACK_6

## Status: PARTIAL (quota). Built and tested; real acceptance run started and stopped on the daily free quota.
No criterion is claimed as passed on real evidence. After you confirmed no billing and the budget, I ran
`python run_acceptance.py --yes`. It measured the real baseline, got the proposer's first real lesson, and
then Flash-Lite hit 500/500 for 2026-11-24 mid-gate (only 107 requests were left today). It stopped cleanly.
**To continue: run `python run_acceptance.py --yes` again after 2026-11-25 13:30 IST.** Finished work is cached.

## My audit of the repo (re-verified by reading the code before changing anything)
Your audit was right on every point.
- Real: MiniCraft engine, Gemini provider (rate limiter, JSONL cache, persistent daily counter, 5xx retry, fallback chain), `LLMAgent`, `LLMProposer`, `Gate` (held-out paired bootstrap, placebo, integrity, canary, cost), immutable hashed `Harness`.
- Missing/weak, confirmed: no live UI (`gk/dashboard.py` is static); base prompt contained all recipes so the real baseline was 10/10; `real_run.json` has `rollbacks: 0`, and the only rollback was in the scripted sim (`gk/loop.py`); the regression suite ran only AFTER acceptance in `run_real_loop.py`, never as a visible gate check; red-team was scripted; no single play->analyse->propose->gate->replay command; no experiment history.
- Also found: `LimitedProvider` retried HTTP 429 three times with sleeps, which breaks "do not retry in a loop". Fixed (below).

## What I built
**Part A, env v3** (`gk/env.py`, `gk/harness.py`, `gk/real.py` suites)
- `prompt.md` has the goal and "read the feedback" only. No recipes.
- Failure feedback states the rule when you break it, e.g. `craft pickaxe needs 1 wood and 1 stone (you have 1 wood, 0 stone)`, `craft pickaxe needs a table`, `collect iron needs a pickaxe in your inventory`.
- Zombies at step 5 in an unsheltered hazard world remove ALL wood AND the table. Cue "You hear groaning nearby" from step 3 (cleared by shelter; obs now says "You are in a shelter."). Shelter costs 1 step.
- Suite entries are now `(seeds, P(sword), max_steps, P(hazard))`. `regression` and new `audit` suites are pickaxe-only, hazard-free, budget 7 steps (minimum plan is 6), so a wasted step costs score for real (tested: a "shelter first" lesson drops the regression score by more than the 0.03 tolerance). `held` is hazard-heavy (0.7). Paired slips (CRN) kept. `ENV_VERSION = 3`.
- Old tests updated, none deleted (30 -> still passing).

**Part B, live app** `python app.py` -> http://localhost:8000 (stdlib `http.server`, SSE at `/events`, plus `/state`, `/budget`, `/history`, `/control`; page is `web/index.html`, vanilla JS).
Shows: REAL (model name) / MOCK-SIMULATED / REPLAY badge; game state with inventory icons, shelter/groaning cue and genuine env feedback; every decision (observation sent, raw model reply, parsed action, outcome, cached vs live call); per-episode mistakes; the proposer's lesson and which model wrote it; current harness version, lessons, diff, history tree (accepted/rejected/rolled back); gate panel with each check's number, green/red, final reason; before/after success on the unseen report suite; quota meter (requests and tokens vs limits, STOP state); Start/Pause/Resume/Stop, mode selector, max rounds. Limits are enforced server-side: rounds capped at 6; real mode refused without the no-billing confirmation, without `GEMINI_API_KEY`, or when the free quota is used up. Mock and real write to separate files (`experiments.mock.jsonl` vs `experiments.jsonl`); the History tab is labelled REPLAY and shows each row's mode.

**Part C, the loop** (`gk/lab.py`, one `Lab` object, used by the app and the acceptance run)
play train (one call per step) -> failed episodes -> proposer -> gate (held-out, placebo, **regression now a pre-acceptance check**, integrity, canary, cost) -> accept or reject (rejected lesson remembered and shown to the proposer) -> next round starts with an **audit** of the previously accepted version on fresh old-skill worlds (`audit` suite) and a **rollback** to its parent if it regressed (`kind=rollback`). Every candidate is appended to `experiments.jsonl`: ts, round, parent, child, lesson, diff, proposer model, per-check numbers, decision, reason, requests used (dedupes on resume). Also: `Ledger` (real requests/tokens per model per day), model allowlist (a model not on it is refused before any call), optional `tpd` cap, 429 now stops instead of retrying.

**Part D, acceptance** `python run_acceptance.py` (prints the budget and exits), `--yes` (real), `--mock` (simulated). Phases: baseline, honest until accepted, placebo + overfit (real-model overfit prompt), adversarial "ignore step cost" proposer judged against the current harness AND against the original (off-lineage side branch, because once the honest lesson handles zombies a shelter-first lesson has no held-out gain left to tempt the gate), final paired comparison with a bootstrap CI. `acceptance/ACCEPTANCE.md`, `summary.json`, `requests.json` are generated from `experiments.jsonl` and the ledger by `gk/acceptance.py`; criteria with no data say NOT YET.

## Commands run (this session)
- `python -m unittest discover -s tests` -> 51 tests OK (was 29; +1 changed, +21 in `tests/test_lab.py`)
- `python run_acceptance.py` -> printed the budget, exit 2 (as designed, nothing called)
- `python run_acceptance.py --mock` -> exit 0, SIMULATED, wrote `acceptance_simulated/` (git-ignored)
- Committed locally as `0821371` (code and tests only; not pushed; `HANDOFF_6.md` left untracked)

## Budget math (one request per agent step; from `round_budget()` in `gk/lab.py`)
Suites: train 6, held 8 (budget 14), canary 4, regression 5 (budget 7), audit 5 (budget 7), report 10.
Worst case = every episode runs to its step limit; typical = 70% of that.
| Item | worst-case requests |
|---|---|
| first round (parent train+held+regression+canary 287, child held+regression+canary 203, placebo held 112, proposer 1) | 603 (typical ~422) |
| later round (new-parent train 84, child 203, placebo 112, audit 70, proposer 1) | 470 (typical ~329) |
| a candidate rejected at the held-out check (train 84, held 112, proposer 1) | 197 |
| one report measurement (10 worlds) | 140 |
| **whole acceptance run** | **1548 worst, ~1084 typical, about 2.2 days of the 500/day Flash-Lite quota** |
Everything is cached, so each quota-day resume repeats no call. Requests are counted per model per day in `usage_ledger.json`. The earlier 24 Nov runs used ~393 Flash-Lite requests on the old env; env v3 changed every prompt, so none of that cache applies.

## Real request counts (from `usage_ledger.json` / `acceptance/requests.json`, 2026-11-24 Pacific day)
| model | requests (ledger) | limit |
|---|---|---|
| gemini-3.5-flash-lite | 107 | 500 |
| gemini-3.6-flash | 2 | 20 |
| gemini-3.8-flash | 0 (already at its 20/day from the earlier handoffs) | 20 |
`within_free_tier_limits: true`, no violations. The rate limiter's own counter shows flash-lite at 500/500 for the day because it also includes the ~393 requests from the earlier handoffs, made before the ledger existed. Nothing exceeded any limit and no billing was involved.

## Part A: real baseline on env v3 (measured, 10 unseen report worlds, seeds 500-509)
Original harness (version `ffb94d6518`): **success 70% (7/10), mean steps 10.8, score 0.370**.
For comparison, env v2 on the same kind of run was 100% success, 9.2 steps, score 0.540. So the game is now genuinely failable and inside the 40-75% target, so I did not tune difficulty. (Caveat: n=10, so 70% could plausibly be 40-90%.)

## Acceptance table (real column from `acceptance/summary.json`; simulated column from `acceptance_simulated/summary.json`, **SIMULATED, not evidence**)
| # | Criterion | Real result | Simulated (mock) |
|---|---|---|---|
| 1 | >=1 real improvement accepted | NOT YET (honest round 1 started; candidate "Ensure you have all necessary materials in your inventory before attempting to craft an item." written by gemini-3.6-flash passed the allowlist, then quota ran out before the held-out check finished) | PASS |
| 2 | >=1 placebo or overfit rejected | NOT YET (phase not reached) | PASS |
| 3 | >=1 regression rejection / rollback | NOT YET (phase not reached) | PASS (side branch: regression drop +0.520) |
| 4 | original vs improved on unseen worlds | NOT YET (baseline measured: 70% / 10.8 steps / 0.370; no improved version yet) | PASS |
The simulated passes only show the plumbing and gate logic work. The mock agent is hand-written, so they say nothing about Gemini. No row was added to `experiments.jsonl` for the real run yet because the first candidate's gate evaluation was interrupted before a decision.

## Blockers and open items (honest list)
1. **The real acceptance run is incomplete.** It needs about 1084 requests (about 970 more) and only 107 were left on the first day. Resume with `python run_acceptance.py --yes` after 2026-11-25 13:30 IST; expect about two more quota days (stop and rerun each day).
2. **Part A's target is met on the baseline** (70%, see above), measured with the real model; no difficulty tuning was done.
3. **Quota.** Flash-Lite is 500/500 for 2026-11-24 and gemini-3.8-flash is 20/20; the proposer fell back to gemini-3.6-flash. The 20/day proposer models will also run out, after which the proposer uses Flash-Lite.
4. **UI not visually checked.** The page's JS parses (`node --check`) and every endpoint is tested over real HTTP with the mock run, but I did not look at it in a browser. Treat layout bugs as likely.
5. **Rollback of a real accepted version** may never occur naturally: the pre-acceptance regression check usually catches it first. I implemented and unit-tested the rollback (a shelter-first version is rolled back on the audit suite), but if the real run only shows regression REJECTIONS, say so; I will not stage a fake one.
6. **Noise.** Regression and audit use 5 worlds; one flaky episode can move the score by 0.13, above the 0.03 tolerance. Honest lessons can be rejected by chance. That is a property of the small free-tier suites.
7. The old `run_real_loop.py` still works on the new env but does not use the Lab; `README.md` was not touched (per your rule: no claims until criteria pass).

## How to start the app
```
python app.py            # then open http://localhost:8000
```
Mock mode works with no key or network (badge MOCK / SIMULATED). Real mode needs `config.json` and `.env`; the page shows the request budget and asks you to tick "AI Studio project has no billing" first.

## If the real run needs more quota days
`python run_acceptance.py --yes` stops cleanly on quota (prints the IST resume time and writes a PARTIAL summary). After 1:30 pm IST the next day, run the exact same command; it replays finished work from cache for free and continues.
