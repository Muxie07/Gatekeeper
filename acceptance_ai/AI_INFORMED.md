# AI-written lessons with the same information as the human control

Generated 2026-12-10T19:28:51+00:00. Player: **gemma-4-26b-a4b-it** (REAL). Proposer: gemini-3.8-flash, gemini-3.6-flash, gemini-3.5-flash-lite (REAL). Status: completed

The proposer saw the public rules, the full traces of the 6 training games, and the gate's reason for every AI lesson already rejected. It did not see the human-written lessons or any held-out/test game.

**Result: no AI-written lesson was accepted** (4 tried).

| # | lesson | decision | reason |
|---|---|---|---|
| 1 | Always craft a pickaxe before attempting to mine iron, and verify you have required materials and an active table before crafting advanced items. | rejected | no significant held-out gain (mean +0.044, p=0.297; need p<0.05 and mean>=0.02) |
| 2 | Always craft a pickaxe before collecting iron, check required materials before crafting, and ensure a table is active to prevent failed actions. | rejected | no significant held-out gain (mean +0.066, p=0.124; need p<0.05 and mean>=0.02) |
| 3 | Always verify required materials and ensure a pickaxe is owned before attempting to collect iron or craft advanced items. | rejected | no significant held-out gain (mean -0.059, p=0.969; need p<0.05 and mean>=0.02) |
| 4 | Check required recipe ingredients before crafting, ensure a pickaxe is owned before mining iron, and make sure a table is active. | rejected | no significant held-out gain (mean +0.041, p=0.248; need p<0.05 and mean>=0.02) |

| harness | success | mean steps | score |
|---|---|---|---|
| original `a329b87591` | 70% | 11.4 | 0.340 |
| current `a329b87591` | 70% | 11.4 | 0.340 |

Paired difference +0.000, 95% CI [+0.000, +0.000].
