# Pilot: original harness, real Gemini player

Generated 2026-12-10T14:14:59+00:00 from real model calls (this file is written by run_pilot.py).
Player: gemma-4-26b-a4b-it. Status: completed.

| suite | n | success | mean steps | mean score | score SD | hazard worlds (success) | mistakes |
|---|---|---|---|---|---|---|---|
| regression | 6 | 100% | 7.7 | 0.617 | 0.069 | 0 | {'slip': 3, 'bad_action': 3} |
| report | 10 | 70% | 11.4 | 0.340 | 0.251 | 2 (0%) | {'no_materials': 11, 'slip': 3, 'bad_action': 9, 'zombie_wipe': 1, 'table_wrecked': 1} |
| train | 6 | 50% | 13.2 | 0.192 | 0.197 | 3 (33%) | {'bad_action': 4, 'no_materials': 6, 'zombie_wipe': 2, 'table_wrecked': 2, 'slip': 5, 'no_pickaxe': 2, 'no_table': 1} |
| held | 16 | 38% | 12.8 | 0.175 | 0.238 | 13 (31%) | {'slip': 10, 'bad_action': 20, 'no_materials': 19, 'zombie_wipe': 6, 'table_wrecked': 5, 'no_table': 1, 'no_pickaxe': 3} |
| canary | 4 | 75% | 11.8 | 0.338 | 0.207 | 1 (100%) | {'slip': 7, 'bad_action': 3, 'no_materials': 3} |

Regression floor check: OK: original scores 0.617 (floor 0.2)

Model calls in this pilot: {'real_requests_this_run': 0}
