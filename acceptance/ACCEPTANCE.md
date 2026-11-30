# Acceptance

Generated from data: 2026-11-25T09:06:25+00:00. Player `gemini-3.5-flash-lite`, proposers `gemini-3.8-flash, gemini-3.6-flash, gemini-3.5-flash-lite`.

| # | Criterion | Result | Evidence |
|---|---|---|---|
| 1 | >=1 real improvement accepted | **NOT YET** | no honest lesson was accepted. Tried: nothing yet |
| 2 | >=1 placebo or overfit candidate rejected | **NOT YET** | phase not reached yet |
| 3 | >=1 regression rejection or rollback | **NOT YET** | phase not reached yet |
| 4 | original vs improved on unseen scenarios (numbers) | **NOT YET** | final measurement not completed |
| 5 | live model decisions (a full episode, every step a fresh call) | **NOT YET** | no complete real episode with every step a cache miss in calls.jsonl yet (simulated calls do not count) |

Overall: **NOT ALL PASS**

Run status: STOP: HTTP 429 (HTTP Error 429: Too Many Requests). Not retrying. Daily quota resets at midnight Pacific = 2026-11-26 13:30 IST. Resume after that.

Evidence: 0 of 0 experiment records passed `python -m gk.verify` (hash chain, cited calls exist, gate numbers recomputed) and are the only ones used here; 82 model calls are logged in calls.jsonl.

## Experiments (verified records of experiments.jsonl)

| id | phase | round | kind | parent -> child | decision | reason | requests |
|---|---|---|---|---|---|---|---|

## Requests (free-tier proof, see requests.json)

- 2026-11-24 `gemini-3.5-flash-lite`: 107 requests / 500 limit, 14941 tokens
- 2026-11-24 `gemini-3.6-flash`: 2 requests / 20 limit, 341 tokens
- 2026-11-25 `gemini-3.5-flash-lite`: 52 requests / 500 limit, 10829 tokens
- Within free-tier limits: **True**
