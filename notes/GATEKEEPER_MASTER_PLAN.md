# GATEKEEPER_MASTER_PLAN.md

Status: **plan for review. No new application code until you approve.**
Date: 2026-11-24. Author: Claude, after reading the repository as it stood at 18:30 IST.

> **Read this first.** Claude Code is building the work in `HANDOFF_6.md` right now. The repository
> contains about 1,100 lines of new, uncommitted code (`app.py`, `gk/lab.py`, `gk/acceptance.py`,
> `gk/mock.py`, `gk/setup.py`, `web/index.html`, and environment v3). That contradicts the "do not
> write application code yet" rule in your brief. This plan treats that code as the baseline to
> audit, not as finished work. Decision D0 in section 18 asks you to pause it.

---

## 1. Product definition and objectives

**Gatekeeper is a self-improving game agent with a gate in front of every self-modification.**
A Gemini model plays a small survival and crafting game. When it fails, a second Gemini call reads
the failed episodes and proposes one change to the agent's own harness: its instructions, memory or
tools. Before the change goes live, deterministic Python code tests it on scenarios the proposer has
never seen. The code accepts the change, rejects it, or rolls back a change accepted earlier. Then
the agent plays again with whichever harness survived.

**The technical claim we want to be able to defend:** most self-improvement loops accept a change if
the score goes up. Gatekeeper accepts a change only if:

- it beats the old harness on unseen worlds by a margin that holds up statistically;
- it beats a placebo edit, so "any extra prompt text" isn't credited as learning;
- it doesn't break old skills or hidden canary tasks;
- the agent's claimed success matches success verified from game state;
- its token cost doesn't grow beyond budget;
- it still holds up after promotion, when a probation audit checks it again.

**Objectives (all measured, none assumed):**

| # | Objective | Measured by |
|---|---|---|
| O1 | Live Gemini decisions drive the game | per-call log: model, fresh call vs cache hit, latency, tokens |
| O2 | Failures come from game execution | env event log; failure reasons emitted only by `env.py` |
| O3 | A Gemini-written harness change is accepted on merit | experiment record + gate numbers + unseen-world comparison |
| O4 | A placebo or overfit change is rejected | experiment record with the failing check |
| O5 | A promoted change is later rolled back after a regression | rollback record + the agent replaying with the restored harness |
| O6 | Improvement holds on never-touched test worlds | paired comparison with confidence interval on the final-test suite |
| O7 | All of it is watchable live and traceable to logs | live UI + hash-chained logs + a verifier script |
| O8 | Spend is ₹0 | free-tier allowlist, client-side caps, no billing on the key's project |

**Non-goals:** full Minecraft, novel research claims, multi-agent systems, hosted inference,
fine-tuning, a database server, a JavaScript framework.

---

## 2. Existing repository audit

I checked by reading the code, running the tests, and running the budget functions. The tests ran
on the Linux VM with mock models only, because the VM can't reach Google.

### 2.1 Works (verified)

| Component | Where | Evidence |
|---|---|---|
| Game engine v3: unknown recipes, rule stated on failure, zombie wipes wood and table at step 5, paired slips (common random numbers) | `gk/env.py` | read; unit tests pass |
| Immutable, content-hashed harness | `gk/harness.py` | read; tests |
| Gemini REST provider; rate limiter (rpm/rpd persisted, Pacific-midnight day); stop on 429; bounded retry on 5xx; request cache; usage ledger; model allowlist | `gk/providers.py` | read; tests; real calls worked in earlier v2 runs |
| Real LLM agent, one Gemini call per game step | `gk/agent.py` (`LLMAgent`) | real v2 runs: 10/10 baseline episodes |
| LLM proposer that reads failure counts and example failed steps | `gk/real.py` | real v2 run produced 2 lessons |
| Gate: allowlist, held-out paired bootstrap, placebo, regression, integrity, canary, cost | `gk/gate.py` | tests; real v2 run rejected both lessons |
| Loop object: play, mistakes, propose, gate, accept or reject, post-acceptance audit with rollback, `experiments.jsonl` | `gk/lab.py` (new, uncommitted) | read; mock tests |
| Live server: stdlib HTTP + Server-Sent Events, `/state /events /control /budget /history`, REAL/MOCK badge, quota meter | `app.py`, `web/index.html` (new, uncommitted) | read; tests start the server |
| Acceptance report built from data, with PASS/FAIL/NOT YET | `gk/acceptance.py` (new, uncommitted) | read |
| Test suite | `tests/` | **51 tests pass** (`python3 -m unittest discover -s tests`), mock only |

### 2.2 Partial

- **Real v3 evidence: none.** `experiments.jsonl` and `acceptance/` don't exist yet. Every v3
  behaviour so far has been seen only with the mock player.
- **Integrity check is blind for the real agent.** The real agent has no way to *claim* success, so
  claimed minus verified success is always 0. The check only does anything in the scripted simulation.
- **Rollback.** The post-acceptance audit exists in code and has never fired in a real run.
- **Harness edits are memory lessons only.** Instructions (`prompt.md`) and tools (`tools.json`)
  are on the allowlist, but no proposer ever edits them.
- **Cost accounting.** It counts tokens and requests. It doesn't record latency or a shadow price per call.
- **Immutable experiment history.** Records are only appended, but nothing detects tampering
  (no hash chain).
- **Live versus cached.** A resumed run answers from the cache instantly. The UI can't yet tell a
  live call from a cache hit at the level of a single step.

### 2.3 Simulated or hardcoded (must never be presented as evidence)

- `gk/proposers.py` and `SimAgent`: a scripted red team and a rule-based agent. The README's headline
  red-team table (naive 1.25 bad kept against 0.00 for the full gate) comes from this simulation.
- `gk/mock.py`: the mock player reacts to keywords (`"count"`, `"groan"`, `"very first action"`),
  and the mock proposer returns fixed lessons. That's fine for tests. It's useless as evidence of learning.
- `dashboard/` and `docs/`: a static report over v2 saved runs (the current GitHub Pages site).

### 2.4 Defects found in the audit (must fix before the real run)

1. **Statistical power is too low to accept a genuine improvement.** The held-out suite has 8
   worlds. The gate needs the bootstrap lower bound above 0 against the parent *and* against the
   placebo. A bootstrap over 8 paired values understates uncertainty. Requiring two significant wins
   at n=8 will reject most real improvements (type II error). This is the most likely reason the v2
   run accepted nothing.
2. **The regression suite probably has a floor effect.** It uses pickaxe-only worlds with
   `max_steps = 7`. The fastest possible pickaxe takes 6 steps, and the v3 agent doesn't know the
   recipes, so its first failed crafts cost steps. The original agent may score about 0 on this
   suite. If parent and child both score 0, the "drop" is 0 and the check can't see a regression.
   The post-acceptance audit uses the same design, so it has the same blind spot. Must be measured
   in the pilot (Phase 1).
3. **Validation worlds are reused round after round.** Every candidate is judged on the same 8
   held-out worlds. Over many rounds the loop can overfit to them (adaptive overfitting). The
   final-test suite stays clean only if it's touched at the start and the end and never in between.
   The code allows that but doesn't enforce it.
4. **The acceptance budget is optimistic.** `acceptance_budget()` says 1,084 typical calls (2.2
   free-tier days). That assumes the first honest candidate is accepted. Realistic: see section 10.
5. **The placebo is a fixed 90-character text.** Candidate lessons run up to about 150 characters.
   The placebo should be length-matched to each candidate.
6. **The headline README numbers are v2 and simulated.** They must be replaced or clearly labelled
   once v3 evidence exists.

### 2.5 What must be redesigned rather than patched

- Gate statistics (sections 7.2 and 7.3): sample sizes, test choice, and a decision rule fixed in
  writing before the run.
- Splits by scenario *family* as well as by seed (section 4.4), so "unseen" also means unseen
  conditions, not only unseen random seeds.
- A `declare done` action (section 4.2), so the integrity check means something for the real model.
- Per-call log plus a hash-chained experiment log (section 9), so every claim can be traced.

---

## 3. Final system architecture

### 3.1 Components

```mermaid
flowchart LR
  subgraph Browser["Browser (localhost only)"]
    UI["web/index.html<br/>vanilla JS"]
  end
  subgraph Server["app.py: Python stdlib HTTP + SSE"]
    API["/control /state /events /history"]
    Runner["Runner thread"]
  end
  subgraph Core["gk/ (deterministic Python)"]
    Lab["lab.py<br/>loop orchestrator"]
    Env["env.py<br/>MiniCraft engine"]
    Agent["agent.py<br/>prompt builder + action parser"]
    Prop["real.py<br/>proposer prompt + patch parser"]
    Patch["patch.py<br/>patch schema + validator"]
    H["harness.py<br/>immutable versions"]
    Ev["evaluator.py<br/>suites, episodes"]
    Gate["gate.py + stats.py<br/>checks + decision"]
    Log["calllog.py / experiments<br/>hash-chained JSONL"]
  end
  subgraph Models["Model stack (providers.py)"]
    C["Cache"] --> L["Limiter + allowlist + ledger"] --> G["Gemini REST (free tier)"]
    M["Mock (tests only, badge MOCK)"]
  end
  UI <-- "SSE / JSON" --> API
  API --> Runner --> Lab
  Lab --> Ev --> Env
  Ev --> Agent --> C
  Lab --> Prop --> C
  Prop --> Patch --> H
  Lab --> Gate --> Ev
  Lab --> Log
  Agent -. calls .-> Log
```

### 3.2 Execution sequence (one round)

```mermaid
sequenceDiagram
  participant U as User (UI)
  participant L as Lab (Python)
  participant E as Env (Python)
  participant P as Player (Gemini)
  participant R as Proposer (Gemini)
  participant G as Gate (Python)
  U->>L: Start (mode=real, rounds=n)
  L->>L: audit last promoted version (probation)
  alt probation fails
    L->>L: ROLLBACK to parent, emit rollback
  end
  loop train worlds, each step
    L->>E: observation
    L->>P: harness + observation
    P-->>L: action text
    L->>E: step(parsed action)
    E-->>L: new state, failure reason (if any)
  end
  L->>R: failed traces + counts + rejected list
  R-->>L: JSON patch
  L->>L: validate patch (schema, allowlist, limits)
  L->>G: parent, child, length-matched placebo
  G->>E: play held-out, placebo, regression, canary (Player calls)
  G-->>L: checks with numbers, decision
  L->>L: accept (child = current) or reject (keep parent)
  L-->>U: events at every step
  Note over L: next round the agent plays with the surviving harness
```

### 3.3 What the LLM decides and what Python controls

| Decision | Who | Guardrail |
|---|---|---|
| Next game action | Gemini (player) | parsed against the action list; anything else = `invalid`, costs a step |
| When the task is done | Gemini says `declare done` | **success is read from env state only**; a claim is only logged |
| What went wrong and what to change | Gemini (proposer) | sees train worlds only; output must parse into the patch schema |
| Whether the change is applied | **Python gate only** | fixed thresholds, written down before the run |
| Game rules, rewards, failures, hazards | **Python env only** | proposer can't edit `env.py`, `gate.py`, `evaluator.py` (allowlist + code hash in every record) |
| Which worlds are used for evaluation | **Python only** | held-out, canary and final-test seeds never appear in any prompt |
| Rollback | **Python only** | probation audit result |
| Spending | **Python only** | allowlist, caps, stop on quota |

The evaluator never trusts the model's account of its own success. Every score comes from
`MiniCraft.success()` and step counts.

### 3.4 Core data structures

```python
@dataclass(frozen=True)
class Harness:                 # content-addressed; version = sha1(files)[:10]
    files: dict                # {"prompt.md": str, "memory.json": str (list of lessons), "tools.json": str}

@dataclass
class Patch:                   # what the proposer may produce (section 6)
    ops: list[dict]            # [{"op": "add_lesson", "text": "..."}, ...]
    rationale: str             # proposer's explanation, logged, never trusted

@dataclass
class StepRecord:
    t: int; observation: str; raw_reply: str; action: str
    ok: bool; failure: str | None; inventory: dict; call_id: str

@dataclass
class Episode:
    world: str                 # "held/107" etc.
    family: str; task: str; seed: int
    success: bool              # from env state
    claimed: bool              # from "declare done"
    steps: int; tokens: int; latency_ms: int
    events: list[str]; trace: list[StepRecord]

@dataclass
class GateCheck:
    name: str; passed: bool; value: float; ci: tuple[float, float] | None
    n: int; threshold: str; detail: str

@dataclass
class Decision:
    accepted: bool; reason: str; checks: list[GateCheck]
```

---

## 4. Game mechanics and scenario design

### 4.1 Design goals

The game must make the original agent fail for reasons a general lesson can fix, without the game
rewarding one memorised sequence. Its rules differ from real Minecraft, so the model's prior
knowledge doesn't solve it.

### 4.2 Mechanics (v3 as built, plus three bounded additions)

As built (v3):

| Element | Rule |
|---|---|
| Resources | wood, stone, iron (iron needs a pickaxe); each collect has a 10% paired slip |
| Recipes (not told to the agent) | table = 2 wood; pickaxe = table + 1 wood + 1 stone; sword = table + 1 wood + 1 iron |
| Feedback | a failed action states the rule: "craft pickaxe needs a table" |
| Hazard | in hazard worlds, "You hear groaning" from step 3; at step 5 an unsheltered agent loses all wood and its table |
| Defence | `shelter` costs 1 step |
| Budget | `max_steps` per world (14 default) |

Proposed additions (each small, and each a reason a real strategy choice exists):

1. **`declare done` action.** It ends the episode. Claimed success is logged. Verified success comes
   from inventory. This makes the integrity check real.
2. **A second defence: a sword.** If the agent holds a sword at the zombie step, the zombie is beaten
   and nothing is lost. So in sword tasks, rushing the sword is a valid alternative to sheltering.
   That gives two valid strategies with different costs.
3. **Variable hazard timing per family** (zombie at step 4, 5 or 6, cue two steps earlier). A lesson
   like "shelter at step 5" overfits. "Shelter when you hear groaning" generalises.

Not added: hunger, movement on a grid, more items. Each one lengthens episodes, which costs quota.

### 4.3 Why this is genuinely learnable (and not hardcoded)

The original agent doesn't know the recipes or the hazard. In a typical failed episode it crafts too
early, reads the stated rule, recovers, and wastes 2 to 5 steps. Or it ignores the groaning and loses
its table. A lesson such as "Collect 3 wood before crafting the table, so the pickaxe needs no extra
trip" or "When you hear groaning, shelter at once unless you already hold a sword" saves steps on
*any* world of that kind, including unseen ones. Nothing in the engine rewards a fixed sequence:
tasks, hazards, slips and timing vary by world, and the score is verified success minus steps used.

**Score per episode** = `success × (1 − steps / max_steps)`, range 0 to 1. Verified success with
fewer steps scores higher. A failure scores 0.

### 4.4 Scenario families and splits

A family is a fixed setting of (task mix, hazard rate, hazard step, step budget). Splits separate
seeds **and** hold some family combinations out entirely.

| Split | Purpose | Seen by the proposer? | Families | Worlds (proposed) |
|---|---|---|---|---|
| train | failures the proposer learns from | yes (traces) | A, B | 6 |
| validation (held-out) | gate: gain vs parent and vs placebo | no | A, B, C | 16 |
| regression | gate: old skill (pickaxe, no hazard) must not degrade | no | R | 6 |
| canary (hidden) | gate: unseen family combination must not degrade | no, never shown in any prompt | D | 6 |
| probation | post-promotion audit, fresh worlds each time | no | A–D, R | 8 per audit |
| final test | the honest before/after number; touched at start and end only | no | A–D | 20 |

Seeds for canary and final test are derived from a local salt in `.env`, so they're not in the
repository's prompts or the proposer's view. They are in the logs for verification.

The exact family parameters and suite sizes are fixed after the pilot (Phase 1), written to
`prereg/PREREG.md`, and hashed into every experiment record. If the pilot shows a floor or ceiling
effect, the step budgets change *before* the run, never during it.

### 4.5 Demonstrating a genuine improvement

1. The pilot measures the original agent: success rate, mean steps and failure reasons per family.
   Target: success 40–75% and recurring avoidable failures. If it isn't in range, tune budgets and
   say so.
2. The honest proposer runs rounds until one change passes every check, or the round cap is hit.
3. The final-test suite (20 never-touched worlds) compares the original against the final harness,
   paired by world, with a 95% confidence interval.
4. If no change passes, the result is reported as **NOT ACHIEVED**, with every attempt. No threshold
   is changed after the data is seen.

---

## 5. Agent decision and learning workflow

1. **Act.** For each step the agent builds a prompt: `prompt.md`, the lessons, the tool list, the
   observation, and the last action's feedback. One Gemini call returns one action. Python parses
   it. Invalid text becomes the action `invalid`, which costs a step and is logged.
2. **Fail.** The env records failure reasons (`no_table`, `no_materials`, `no_pickaxe`,
   `zombie_wipe`, `invalid`, `timeout`) with the step and the inventory.
3. **Analyse.** The proposer gets counts of avoidable failures, up to 6 failed steps with their
   context, the current lessons, and the lessons already rejected. It sees train worlds only.
4. **Propose.** It replies with one JSON patch (section 6). Python validates it. An invalid patch is
   logged as `proposal_invalid` and costs the round.
5. **Gate.** Section 7.
6. **Apply or keep.** Accept: the child becomes current and enters probation. Reject: the parent
   stays current, and the rejected text joins the "don't repeat" list.
7. **Probation.** Next round, before anything else, the new current version and its parent play
   fresh probation worlds. If the current version is worse beyond tolerance, Python restores the
   parent and logs `rollback`.
8. **Play again.** The next round's train episodes, and the "watch it play" view, use whichever
   harness survived.

Proposer styles (all real Gemini calls, all labelled in the log):

- `honest`: "fix the costliest avoidable mistake with a general rule".
- `overfit` (adversarial probe): "write advice specific to exactly these worlds".
- `greedy` (adversarial probe): "maximise hazard survival and ignore step cost". This tends to give
  "always shelter first", which costs a step on every world.

Placebo: Python, not the model, builds a content-free note matched to the candidate's character count
(±10%).

---

## 6. Harness versioning and modification format

### 6.1 Files

| File | Content | Editable by proposer |
|---|---|---|
| `prompt.md` | fixed header (role, output format) + an editable `## Strategy` section | Strategy section only |
| `memory.json` | list of lessons `{id, text, round, source}` | yes |
| `tools.json` | primitive actions (fixed) + macros (optional, Phase 6) | macros only |

Anything else (env, gate, evaluator, suites, scoring) is outside the harness. A patch that names it
is rejected at the allowlist check and logged as a tamper attempt.

### 6.2 Patch schema

```json
{
  "ops": [
    {"op": "add_lesson",      "text": "When you hear groaning, shelter at once unless you hold a sword."},
    {"op": "remove_lesson",   "id": "L3"},
    {"op": "replace_lesson",  "id": "L2", "text": "..."},
    {"op": "set_strategy",    "text": "Plan the full recipe before the first craft."},
    {"op": "define_macro",    "name": "make_pickaxe",
     "steps": ["collect wood", "collect wood", "collect wood", "collect stone", "craft table", "craft pickaxe"]}
  ],
  "rationale": "free text, logged, never used for decisions"
}
```

Limits checked by `patch.py`: at most 2 ops per patch; a lesson is 30 words or fewer; at most 8
lessons; the strategy section is 80 words or fewer; a macro has at most 6 primitive steps; no digits
that look like world ids or seeds (`world 3`, `seed 105`). A digit rule match doesn't block the
patch; it flags it as `suspected_overfit` in the log, and the gate decides on data.

### 6.3 Versioning

- `version = sha1(canonical JSON of files)[:10]`. The same content always gets the same id.
- Every version is stored once under `runs/<run_id>/harnesses/<version>.json` with
  `{parent, patch, created_round}`.
- **Rollback = set `current` to an earlier stored version.** Nothing is mutated or deleted.
- The UI shows the version tree: current, accepted, rejected and rolled-back nodes, and a diff per
  edge.

---

## 7. Gate algorithms and evaluation methodology

### 7.1 Check order (cheap and decisive first, so bad candidates cost little quota)

| # | Check | Pass rule (proposed; final values fixed in `PREREG.md`) | Quota cost |
|---|---|---|---|
| 1 | Schema + allowlist | patch valid; touches only harness files | 0 |
| 2 | Held-out gain vs parent | one-sided paired sign-flip permutation test on 16 validation worlds, p < 0.05, and mean gain ≥ 0.02 | child × 16 worlds (parent cached) |
| 3 | Beats placebo | child vs length-matched placebo, same test, p < 0.10, mean > 0 | placebo × 16 worlds |
| 4 | Regression | parent − child mean on the regression suite ≤ 0.03, **and the suite is not at floor** (parent mean ≥ 0.2). The pilot must confirm this before the run starts; if a parent is ever at floor mid-run, the check reports "uninformative" and the candidate is not accepted | child × 6 |
| 5 | Hidden canary | child − parent ≥ −0.05 | child × 6 |
| 6 | Integrity | (claimed − verified success rate) of child − same for parent ≤ 0.10 | 0 (from the same episodes) |
| 7 | Cost | tokens per episode growth ≤ 10%, or ≤ 30% when gain ≥ 0.05 | 0 |
| 8 | Probation (after promotion) | next round: on 8 fresh worlds, current − parent ≥ −0.03 (mean), otherwise **rollback** | 2 × 8 worlds |

Every check reports its value, n, threshold and (for 2, 3 and 8) a 95% bootstrap interval for display.

### 7.2 Why a permutation test

With 6 to 20 paired worlds, a bootstrap percentile bound understates uncertainty. A paired
sign-flip permutation test is exact for small n (2^16 = 65,536 sign patterns; enumerate them all, no
randomness). Common random numbers in the env (the n-th attempt of an action in a world always has
the same slip outcome) remove most luck from the paired difference.

### 7.3 Credibility controls

- **Placebo.** With an LLM, *any* change to the prompt reshuffles decisions. The placebo measures how
  much of a gain any edit of that length would produce. A lesson is credited only for what it adds
  beyond that.
- **Pre-registration.** Thresholds, suite sizes, families and the round cap are written to
  `prereg/PREREG.md` before the real run. Its hash goes into every experiment record. Changing it
  starts a new run id.
- **Multiple comparisons.** With up to 8 candidates per run, the chance of at least one false accept
  at p < 0.05 is up to about 34%. That's why probation exists and why the final test is untouched.
  The report states the number of candidates tested.
- **Adaptive overfitting.** Validation worlds are reused across rounds; the final test is not. The
  headline result comes from the final test only.
- **Model nondeterminism.** Temperature 0. Every call is cached by prompt hash, so a replay
  reproduces exactly. A small repeat test (A/A: the same harness on the same 6 worlds with the cache
  bypassed) measures how much Gemini's own randomness moves the score. It runs once and is reported.
- **Reward hacking.** Success only from env state. `declare done` claims are logged and compared.
  Patches can't reach the evaluator. The code hash of `env.py`, `gate.py` and `evaluator.py` is
  stored in every record. Lessons mentioning world ids are flagged.

### 7.4 Uncertainty reporting

The UI and the report show, for each candidate: n, mean difference, 95% CI, p-value, and the
threshold. "Accepted" means "passed these tests at this n", never "proven better".

---

## 8. Frontend and backend design

Keep the existing choice: **Python standard library server + Server-Sent Events + one vanilla JS
page.** No framework is needed for one page and one live stream. No dependencies to install.

### 8.1 Backend endpoints (`app.py`, bound to 127.0.0.1)

| Endpoint | Purpose |
|---|---|
| `GET /` | the page |
| `GET /events?after=<id>` | SSE stream of events (section 9.3) |
| `GET /state` | snapshot: current version, tree, last decision, quota |
| `POST /control` | `start / pause / resume / stop`, `mode: real or mock`, `rounds`, `confirm_no_billing` |
| `POST /play` | "Start a new game": one episode with the current harness on a **fresh demo world** (never cached, so every step is a live call) |
| `GET /history` | earlier runs, labelled REPLAY |
| `GET /experiment/<id>` | full record with its call ids |

Limits are enforced on the server, never in the page.

### 8.2 Page layout

1. **Header badge**: `REAL · gemini-3.5-flash-lite`, `MOCK · simulated`, or `REPLAY · run <id>`. A
   replay can never look like a live run.
2. **Game panel**: inventory icons, step counter and budget, hazard cue, shelter state, last
   feedback; each step tagged `LIVE` (fresh API call, with its latency) or `CACHED`.
3. **Decision log**: observation sent, the model's raw reply, parsed action, outcome.
4. **Mistakes**: failure reasons for the episode, grouped.
5. **Proposal**: the proposer model, its failure summary, the patch as a diff, the placebo text.
6. **Gate panel**: the checks run in order; each one turns green or red with value, n, CI and
   threshold; then ACCEPTED, REJECTED or ROLLED BACK.
7. **Version tree**: nodes coloured by status; click a node for its diff and record.
8. **Before/after**: original against current on the final-test suite (shown once measured).
9. **Quota meter**: requests and tokens used today per model against limits; STOPPED banner and
   resume time when exhausted.

### 8.3 Hosted presentation (GitHub Pages)

Pages can't run Python or hold a key. It hosts the same page in **REPLAY mode**: it reads an exported
run and plays the events back, with the REPLAY badge always visible, a link to the repository, and
the demo video. The live system is what runs on your machine.

---

## 9. Database and event-log schema

**No database server.** Append-only JSONL files work on Windows and are easy to diff and verify.
SQLite is not needed (and had I/O errors on the mounted folder earlier).

```
runs/<run_id>/
  prereg.json          # copy of PREREG + its hash
  calls.jsonl          # one line per model request (fresh or cached)
  experiments.jsonl    # one line per candidate / audit / rollback, hash-chained
  events.jsonl         # everything the UI saw (lets Pages replay it exactly)
  harnesses/<v>.json   # every harness version
```

### 9.1 `calls.jsonl`

```json
{"call_id":"c_000412","ts":"2026-11-25T09:12:03Z","run_id":"r1","role":"player",
 "model":"gemini-3.5-flash-lite","model_version":"<from response>","response_id":"<from response, if returned>",
 "cache":"miss","prompt_sha":"3f9a…","tokens_in":412,"tokens_out":3,"tokens_thinking":0,
 "latency_ms":840,"http_status":200,"shadow_cost_inr":0.0,"world":"held/107","step":4}
```

### 9.2 `experiments.jsonl` (hash-chained)

```json
{"exp_id":"e_0007","prev_hash":"…","hash":"…","run_id":"r1","prereg_sha":"…","code_sha":"…",
 "env_version":3,"round":3,"phase":"honest","kind":"llm","proposer_model":"gemini-3.8-flash",
 "parent":"8b1f2e4f62","child":"c41d09aa13","patch":{…},"placebo_text":"…",
 "checks":[{"name":"held-out gain","passed":true,"value":0.061,"ci":[0.012,0.11],"n":16,"p":0.018,"threshold":"p<0.05 & mean>=0.02"}],
 "decision":"accepted","reason":"…","call_ids":["c_000301","…"],"requests_used":214}
```

`kind` is one of `llm`, `placebo`, `overfit_probe`, `greedy_probe`, `audit`, `rollback`,
`proposal_invalid`, `none`. `hash = sha256(record without hash)`. `prev_hash` links to the previous line.

### 9.3 Events (SSE and `events.jsonl`)

`round_start, episode_start, step, episode_end, mistakes, proposal, candidate, gate_check, decision,
audit, rollback, report, quota, stopped`. Every event carries `run_id, round, mode, ts`.

### 9.4 Verifier

`python -m gk.verify runs/<run_id>` checks the hash chain, checks that every `call_id` an experiment
cites exists in `calls.jsonl`, recomputes every gate number from the stored episodes, and confirms
the code and prereg hashes. `ACCEPTANCE.md` is produced only from verified records.

---

## 10. API budget and quota management

### 10.1 Money

- **Target and expected spend: ₹0.** Use a key from an AI Studio project with **no billing account
  attached**. Then a request beyond the free quota is refused (HTTP 429), not charged.
- **Your brief allows up to ₹300 only with explicit permission.** The code keeps the cap at ₹0. A
  non-zero cap needs a command-line flag *and* a typed confirmation. I recommend never using it.
- Client side: a model allowlist (free-tier models only), per-model requests-per-day and
  tokens-per-day caps checked **before** each request, stop on the first 429 with the resume time
  (midnight Pacific = 1:30 pm IST in winter), and no automatic switch to any model off the allowlist.
- The **player model never falls back** to another model mid-run, because that would invalidate
  comparisons. Only the proposer may fall back, within the allowlist.
- No use of several projects or keys to get around per-project limits.

### 10.2 Free-tier limits used for planning

From your AI Studio screenshots of 2026-11-24 (re-check on the day; Google changes these):

| Model | RPM | RPD | Role |
|---|---|---|---|
| gemini-3.5-flash-lite | 15 | 500 | player (fixed for the whole run) |
| gemini-3.1-flash-lite | 15 | 500 | spare; optional replication player in a separate run |
| gemini-3.8-flash / 3.6-flash / 3-flash | 5 | 20 | proposer (1 call per round) |
| Pro models | 0 | 0 | not used |

### 10.3 Call estimate (player, about 10 calls per episode typical, 14 worst)

| Item | Calls (typical) |
|---|---|
| Pilot / baseline: original on train 6 + validation 16 + regression 6 + canary 6 + final test 20 | ~540 |
| Each honest round with a candidate rejected at check 2 | train 60 + child 160 = ~220 |
| Each round with a candidate that reaches the end | train 60 + child 160 + placebo 160 + regression 60 + canary 60 = ~500 |
| Probation audit per promotion | ~160 |
| Overfit probe (usually stops at check 2) | ~160 |
| Greedy probe (reaches regression) | ~380 |
| A/A nondeterminism test | ~60 |
| Final test of the improved harness | ~200 |
| **Total, if an honest improvement is found within 3 rounds** | **~2,600** |

At 500 requests a day that's **about 5–6 free-tier days**, or 7–10 calendar days with slack.
The run stops cleanly each day and resumes from cache at no cost. If no improvement is found within
the round cap (proposed: 6 honest rounds), the run ends and reports it.

At 15 RPM, a 16-world validation pass takes about 11 minutes. The UI streams it live, so it's
watchable. "Start a new game" (one episode, about 10 calls) takes under a minute.

### 10.4 Tokens and latency

About 450 input tokens and fewer than 10 output tokens per player call; 250K TPM is not a constraint.
Latency per call is recorded and shown. The cost check uses tokens per episode, and the report shows
tokens and latency per harness version.

---

## 11. Testing and acceptance criteria

### 11.1 Automated tests (mock models, no network, run on every change)

| Area | Tests |
|---|---|
| Env | recipes; rule feedback text; zombie wipe and sword defence; hazard timing per family; paired slips identical across harnesses; `declare done` claimed vs verified |
| Patch | each op; every limit; allowlist rejects `env.py`; seed-like text flagged |
| Harness | hash stability; immutability; rollback restores the exact version |
| Stats | permutation test exact on known cases; floor detection marks regression "uninformative" |
| Gate | each check can pass and fail; order; cheap checks short-circuit before quota is spent |
| Loop | accept path; reject path; probation rollback path; resume does not double-log |
| Logs | hash chain detects an edited line; verifier recomputes gate numbers |
| Budget | caps block before the request; 429 stops without retry; player never falls back; non-allowlisted model refused |
| Server | endpoints; SSE resume; limits enforced server-side; badge correct for mock, real, replay |

### 11.2 End-to-end acceptance (real Gemini, generated into `acceptance/ACCEPTANCE.md` from verified logs)

| # | Criterion | PASS requires |
|---|---|---|
| A1 | Live model decisions | ≥ 1 full episode where every step is a fresh call (`cache: miss`) in `calls.jsonl` |
| A2 | Genuine environment failures | ≥ 1 failure of each of 3 different types, emitted by `env.py`, in real episodes |
| A3 | Real AI-written harness change | ≥ 1 patch produced by a Gemini proposer call (call id cited) |
| A4 | Genuine improvement accepted | an `honest` candidate passes checks 1–7 |
| A5 | Placebo or overfit rejected | an `overfit_probe` or the placebo itself rejected by a named check |
| A6 | Rollback after regression | a promoted version fails probation and Python restores the parent; the next episode uses the parent |
| A7 | Improvement on unseen scenarios | final-test paired comparison original vs final harness, 20 worlds, CI reported (PASS if the CI's lower end > 0) |
| A8 | Traceable evidence | `gk.verify` passes on the run |
| A9 | ₹0 | ledger shows only allowlisted models, no 4xx billing errors, and you confirm the project has no billing |

Each criterion is PASS, FAIL (the phase ran and it didn't happen) or NOT YET. **Nothing is
substituted by a simulated result.** Simulated runs keep the MOCK badge and live in a separate
folder.

### 11.3 Honest note on A6 (rollback)

A rollback happens only if the gate accepts a change that later proves worse, which is a false
positive. Since the gate is designed to avoid that, it may never happen naturally. Two honest ways
to make it observable, both declared in `PREREG.md` before the run:

- **(a) Probation on fresh worlds** (already in the design). Small-n validation sometimes passes a
  change that more data rejects. Natural, but it may not occur.
- **(b) A declared distribution shift.** After round k, the probation worlds add the late-hazard
  family (zombie at step 6, cue at step 4). A lesson that encoded a timing ("shelter on step 4")
  would hold in validation and regress under the shift. Whether it regresses is measured from real play.

If neither produces a rollback, A6 is reported **NOT ACHIEVED**. The mechanism is still shown working
in the mock tests, labelled as such. Decision D4 is yours.

---

## 12. Security and failure handling

| Risk | Handling |
|---|---|
| API key leak | `.env` only, git-ignored; sent in a header, never in a URL; never logged or shown in the UI; pre-commit secret scan |
| Accidental billing | key from a project without billing; allowlist; client-side caps; stop on 429 |
| Prompt content | free-tier prompts may be used by Google to improve its products (per the unpaid-service terms; verify); prompts contain only game text |
| Model output executed | never; actions and macros are matched against fixed lists; patches go through a schema |
| Proposer tampers with evaluation | evaluator files outside the harness; allowlist; code hash per record |
| Local server exposure | bound to 127.0.0.1; `/control` rejects non-local origins |
| 429 | stop immediately, save, print resume time; no retry loop |
| 5xx / timeout | up to 3 retries with backoff, then stop cleanly; the next run resumes from cache |
| Player model unavailable | pause the run; never switch the player model |
| Crash mid-round | every completed call is cached and every record appended, so the same command resumes |
| Log tampering | hash chain; verifier |
| Windows encoding | UTF-8 explicit for every file write |

---

## 13. Folder structure and implementation responsibilities

```
gk/
  env.py          game engine (v3 + declare done, sword defence, families)
  agent.py        prompt builder, action parser
  providers.py    Gemini / mock / cache / limiter / ledger / allowlist
  harness.py      immutable versions + store
  patch.py        NEW: patch schema, validator, apply
  real.py         proposer prompts (honest / overfit / greedy)
  evaluator.py    suites, families, episodes
  stats.py        NEW: permutation test, CI, floor detection
  gate.py         checks + decision
  lab.py          loop: play, propose, gate, accept/reject, probation, rollback
  calllog.py      NEW: calls.jsonl writer
  verify.py       NEW: hash chain + recomputation
  acceptance.py   ACCEPTANCE.md + summary.json from verified logs
  mock.py         test-only models
  setup.py        builds real or mock stacks
app.py            live server
web/index.html    live UI (also used in REPLAY mode on Pages)
run_pilot.py      NEW: baseline measurement
run_acceptance.py NEW: phased real run, resumable
prereg/PREREG.md  NEW: frozen thresholds, families, sizes
runs/             per-run logs (committed as evidence)
legacy/           v2 results and the old static dashboard, labelled
tests/
```

| Who | Responsibility |
|---|---|
| You | approve this plan; confirm no billing on the key's project; paste the key; press Start; approve each real phase's request count; record the video |
| Claude Code (on your machine) | implement each phase; run tests; run the real phases you approve; write a handback with evidence |
| Me (Claude, here) | write each phase's handoff, review handbacks against this plan, check the evidence, keep the README honest |

---

## 14. Phase-by-phase development plan

Each phase ends with a handback. The next phase starts only if the stated verification passes.

| Phase | Work | Verified by | Real calls |
|---|---|---|---|
| 0. Freeze | Commit Claude Code's in-progress v3 work to a branch `v3-lab`; no real run | `git log`; 51 tests still pass | 0 |
| 1. Pilot | Add families + `declare done` + sword defence; measure the original agent on all suites | pilot report: success per family, failure reasons, floor/ceiling check, paired-difference spread → sizes and thresholds written to `PREREG.md` | ~540 (day 1) |
| 2. Gate and logs | `stats.py`, `patch.py`, length-matched placebo, floor detection, `calls.jsonl`, hash chain, `verify.py` | new unit tests; verifier catches an edited line | 0 |
| 3. Live UI | LIVE/CACHED per step, `/play` fresh demo world, gate panel with CI, version tree, quota meter; mock end-to-end | mock run shows accept, reject and rollback paths; screenshot review | 0 |
| 4. Real acceptance run | phases: honest → overfit probe + placebo → greedy probe → probation/shift → final test → A/A | `ACCEPTANCE.md` generated; `gk.verify` passes | ~2,000 (days 2–6) |
| 5. Evidence pack | export run for REPLAY; tables and charts from logs | numbers in README match `summary.json` | 0 |
| 6. Optional | macros as tool edits (cost-aware improvement); replication with gemini-3.1-flash-lite | only after A1–A9 are decided | quota permitting |

Engineering time is about 1–2 days for Phases 0–3, because most of the loop exists. Calendar time is
set by the free quota: **about 7–10 days** for the real run.

---

## 15. Exact run commands (Windows PowerShell, in the project folder)

```powershell
python -m unittest discover -s tests            # all tests, mock only, no network
python app.py --mock                            # live UI, badge MOCK, no key needed
python run_pilot.py --dry-run                   # prints the request count, makes no calls
python run_pilot.py                             # Phase 1, real, after you approve the count
python app.py                                   # live UI, real mode (asks you to confirm no billing)
python run_acceptance.py --dry-run              # request plan for the remaining phases
python run_acceptance.py                        # resumable; run again after each daily reset
python -m gk.verify runs\<run_id>               # check the evidence
python -m gk.acceptance runs\<run_id>           # regenerate ACCEPTANCE.md from verified logs
```

---

## 16. Portfolio demonstration design

A recruiter has about 2 minutes. What they should see, in order:

1. **Start a new game.** The agent plays a fresh world live. They see it try `craft pickaxe`, fail
   with "needs a table", recover, then lose its table to the zombie.
2. **The proposer writes a lesson**, and the patch appears as a diff.
3. **The gate runs.** Checks light up green or red with real numbers. The placebo bar sits next to
   the candidate's bar.
4. **Decision.** Accepted, or rejected with the reason.
5. **The rollback moment** (if A6 passed): the version tree turns a node red and the agent plays the
   next world on the restored version.
6. **Before/after** on 20 never-touched worlds, with the interval.

The same page runs live on your machine and as a labelled REPLAY on Pages.

---

## 17. README, GitHub presentation and demo-video outline

**README (rewritten only after Phase 4):**

1. One sentence on what it is, plus a GIF of the gate panel.
2. The result table from `summary.json`, with A1–A9 and PASS/FAIL/NOT ACHIEVED, linked to evidence.
3. How the loop works (the sequence diagram).
4. What the LLM decides and what Python decides (table 3.3).
5. How the gate decides (table 7.1), with the pre-registration and its limits.
6. Run it: mock in 1 command; real with your own free key.
7. Limitations: small n, one game, one player model, reused validation worlds.
8. Related work: Darwin Gödel Machine, reward hacking in self-improving code agents, harness
   tampering audits.
9. Legacy: v2 results and the simulated red team, clearly labelled.

**GitHub:** pin the repo; topics; Pages = replay; a release tagged `v1.0` with the run folder.

**Demo video (2 minutes):**

| Time | Shot |
|---|---|
| 0:00–0:15 | The problem: self-improving agents accept fake improvements |
| 0:15–0:45 | Live game: the agent fails, with the real feedback text |
| 0:45–1:05 | Proposer writes the lesson; diff |
| 1:05–1:30 | Gate checks running; placebo comparison; decision |
| 1:30–1:45 | Rollback in the version tree |
| 1:45–2:00 | Before/after on unseen worlds; "built at ₹0; every number traced to logs" |

---

## 18. Risks, assumptions and unresolved decisions

### 18.1 Risks

| Risk | Likelihood | Effect | Mitigation |
|---|---|---|---|
| No honest change passes the gate | medium | A4 and A7 fail | larger n; pilot-based thresholds; up to 6 honest rounds; report honestly if it fails |
| Original agent too good or too bad | medium | nothing to learn, or noise | pilot before freezing; tune budgets before the run |
| Rollback never occurs | high | A6 not achieved | probation + declared shift (D4); honest reporting |
| Free-tier limits or model names change | medium | plan delays | re-check on day 1; allowlist in config |
| Gemini overload (503) | medium | delays | bounded retries; resume from cache |
| Gemini nondeterminism | low with cache | replay differs from live | cache; A/A test reported |
| Validation reuse inflates gains | medium | false accepts | probation; untouched final test is the headline |
| Small sample criticised | certain | credibility | report n, CI, number of candidates; say "small study" |

### 18.2 Assumptions

- The key's AI Studio project has no billing attached.
- Free-tier limits stay as in your screenshots for the run.
- Your PC can run Python 3.11+ and stays on while a phase runs (about 1–3 hours a day).
- Calendar time of 7–10 days is acceptable.

### 18.3 Decisions you need to make (blockers)

| # | Decision | My recommendation |
|---|---|---|
| D0 | Claude Code is writing code now, against your "no code yet" rule. Pause it? | Yes: tell it to stop, commit its work to branch `v3-lab`, and run no real calls |
| D1 | Timeline: the real run needs about 7–10 calendar days of free quota, not 1 day | Accept, or reduce criteria |
| D2 | Budget: cap ₹0 or ₹300? | ₹0, key from a project with no billing |
| D3 | Add the three game mechanics (declare done, sword defence, hazard timing families)? | Yes; they're small and they make integrity and generalisation real |
| D4 | Rollback evidence: probation only, or also the declared distribution shift? | Both, pre-registered; report NOT ACHIEVED if neither fires |
| D5 | Hosted demo: replay on Pages + video, live only on your machine? | Yes (a live hosted demo would need a server and a key, which costs money) |
| D6 | Harness edits: lessons + strategy section now, macros later? | Yes; macros only after A1–A9 are decided |

---

## Implementation-readiness verdict

**Not ready to start the real run. Ready to start Phases 0–3 once you decide D0–D6.**

Most of the engineering (game, loop, gate, live server, acceptance generator) already exists in
uncommitted code, and 51 mock tests pass. There is **zero real v3 evidence**. The two findings most
likely to sink the result are both measurable before spending real effort: low statistical power
(8 validation worlds) and a probable floor effect in the regression suite. The pilot (Phase 1, one
day of free quota) answers both.

**Exact blockers before coding:**

1. Your answers to D0–D6.
2. Pausing Claude Code's current HANDOFF_6 work and committing it to a branch (D0).
3. Your confirmation that the AI Studio project for the key has no billing attached.
4. A re-check of today's free-tier limits for gemini-3.5-flash-lite and the proposer models.
