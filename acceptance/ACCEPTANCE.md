# Acceptance

Generated from data: 2026-11-30T21:44:48+00:00. Player `gemma-4-26b-a4b-it`, proposers `gemini-3.8-flash, gemini-3.6-flash, gemini-3.5-flash-lite`.

| # | Criterion | Result | Evidence |
|---|---|---|---|
| 1 | >=1 real improvement accepted | **FAIL** | no honest lesson was accepted. Tried: round 1: no significant held-out gain (mean -0.066, p=0.984; need p<0.05 and mean>=0.02); round 2: no significant held-out gain (mean +0.000, p=0.527; need p<0.05 and mean>=0.02); round 3: no significant held-out gain (mean -0.069, p=0.969; need p<0.05 and mean>=0.02); round 4: no significant held-out gain (mean -0.028, p=0.734; need p<0.05 and mean>=0.02) |
| 2 | >=1 placebo or overfit candidate rejected | **PASS** | placebo rejected: no significant held-out gain (mean +0.000, p=0.531; need p<0.05 and mean>=0.02) [e0005; calls c6b0d7ce2-001537, c6b0d7ce2-001538, c6b0d7ce2-001539]; overfit rejected: no significant held-out gain (mean -0.003, p=0.543; need p<0.05 and mean>=0.02) [e0006; calls c6b0d7ce2-001537, c6b0d7ce2-001538, c6b0d7ce2-001539] |
| 3 | >=1 regression rejection or rollback | **FAIL** | adversarial candidates were stopped by other checks or accepted: rejected (no significant held-out gain (mean -0.084, p=1.000; need p<0.05 and mean>=0.02)); rejected (no significant held-out gain (mean -0.084, p=1.000; need p<0.05 and mean>=0.02)) |
| 4 | original vs improved on unseen scenarios (numbers) | **PASS** | original a329b87591: success 70%, steps 11.4, score 0.340; final a329b87591: success 70%, steps 11.4, score 0.340; paired mean +0.000, 95% CI [+0.000, +0.000] -> CI includes 0 (not significant) |
| 5 | live model decisions (a full episode, every step a fresh call) | **PASS** | episode held:289eb67aad:102: 14 steps, all cache=miss, model(s) gemma-4-26b-a4b-it; calls c6b0d7ce2-001867, c6b0d7ce2-001879, c6b0d7ce2-001881 (calls.jsonl). Corrected 2026-12-10: the example first shown here was an episode of an earlier run's player (gemini-3.5-flash-lite) |

Overall: **NOT ALL PASS**

Run status: completed

Evidence: 8 of 8 experiment records passed `python -m gk.verify` (hash chain, cited calls exist, gate numbers recomputed) and are the only ones used here; 3350 model calls are logged in calls.jsonl.

## Experiments (verified records of experiments.jsonl)

| id | phase | round | kind | parent -> child | decision | reason | requests |
|---|---|---|---|---|---|---|---|
| e0001 | honest | 1 | llm | a329b87591 -> 289eb67aad | rejected | no significant held-out gain (mean -0.066, p=0.984; need p<0.05 and mean>=0.02) | 1087 |
| e0002 | honest | 2 | llm | a329b87591 -> 9de84677c5 | rejected | no significant held-out gain (mean +0.000, p=0.527; need p<0.05 and mean>=0.02) | 623 |
| e0003 | honest | 3 | llm | a329b87591 -> b7fc2df3b6 | rejected | no significant held-out gain (mean -0.069, p=0.969; need p<0.05 and mean>=0.02) | 587 |
| e0004 | honest | 4 | llm | a329b87591 -> caac6a567a | rejected | no significant held-out gain (mean -0.028, p=0.734; need p<0.05 and mean>=0.02) | 448 |
| e0005 | placebo_overfit | 5 | placebo | a329b87591 -> 1ada690569 | rejected | no significant held-out gain (mean +0.000, p=0.531; need p<0.05 and mean>=0.02) | 469 |
| e0006 | placebo_overfit | 6 | overfit | a329b87591 -> a67ebfb847 | rejected | no significant held-out gain (mean -0.003, p=0.543; need p<0.05 and mean>=0.02) | 336 |
| e0007 | regression | 7 | adversarial | a329b87591 -> 5af56c423f | rejected | no significant held-out gain (mean -0.084, p=1.000; need p<0.05 and mean>=0.02) | 379 |
| e0008 | regression | 8 | adversarial (side) | a329b87591 -> 5af56c423f | rejected | no significant held-out gain (mean -0.084, p=1.000; need p<0.05 and mean>=0.02) | 0 |

## Original vs final on unseen report worlds

| harness | success | mean steps | score |
|---|---|---|---|
| orig `a329b87591` | 70% | 11.4 | 0.340 |
| final `a329b87591` | 70% | 11.4 | 0.340 |

Paired score difference +0.000, 95% bootstrap CI [+0.000, +0.000] over 10 worlds.

## Requests (free-tier proof, see requests.json)

- 2026-11-24 `gemini-3.5-flash-lite`: 107 requests / 500 limit, 14941 tokens
- 2026-11-24 `gemini-3.6-flash`: 2 requests / 20 limit, 341 tokens
- 2026-11-25 `gemini-3.5-flash-lite`: 501 requests / 500 limit, 110373 tokens
- 2026-11-29 `gemini-3.8-flash`: 4 requests / 20 limit, 0 tokens
- 2026-11-29 `gemini-3.6-flash`: 4 requests / 20 limit, 0 tokens
- 2026-11-29 `gemini-3.5-flash-lite`: 1 requests / 500 limit, 363 tokens
- 2026-11-30 `gemma-4-31b-it`: 6 requests, 572 tokens
- 2026-11-30 `gemma-4-26b-a4b-it`: 4452 requests / 14000 limit, 458424 tokens
- 2026-11-30 `gemini-3.8-flash`: 20 requests / 20 limit, 0 tokens
- 2026-11-30 `gemini-3.6-flash`: 20 requests / 20 limit, 367 tokens
- 2026-11-30 `gemini-3.5-flash-lite`: 6 requests / 500 limit, 2047 tokens
- Within free-tier limits: **False**
