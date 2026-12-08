# HANDOFF_10: ready for tomorrow's real run (offline, ~8 min)
Same batch rules as HANDOFF_7.md. This is the last one in the batch.

1. Run the full test suite; fix failures. Run a complete MOCK acceptance run end to end
   (`python run_acceptance.py --mock`) and `python -m gk.verify` on its output; both must pass.
2. Re-verify the baseline cache is still valid (see HANDOFF_7 rule) and report the result.
3. `python run_acceptance.py` (no --yes) must print the updated request estimate and exit without calls.
4. Write `RESUME_TOMORROW.md` for the user (plain English, short): when (after 2026-11-25 13:30 IST),
   the exact commands (`python run_acceptance.py --yes`, then `python app.py` to watch, `python -m
   gk.verify`), how many requests it will use, what to do if it stops on quota again, and that
   nothing costs money.
5. Write HANDBACK_10.md as the batch summary: one table with handoffs 7-10 (status, commit hash,
   tests passing), every decision you made without approval, every blocker, and anything left undone.
6. Commit "Ready for real acceptance run". Do NOT push. Then stop.
