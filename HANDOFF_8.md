# HANDOFF_8: traceable evidence (offline, ~12 min)
Same batch rules as HANDOFF_7.md (no real calls, do not invalidate the baseline cache, local commit,
no push, no questions, handback). Continue straight to HANDOFF_9.md when done.

1. `gk/calllog.py`: every model request (cache hit OR fresh call) appends one line to
   `calls.jsonl` (mock runs: `calls.mock.jsonl`): call_id, ts, role (player/proposer), model,
   cache ("hit"/"miss"), prompt_sha (sha256 of system+prompt), tokens_in, tokens_out, latency_ms,
   http_status, modelVersion and responseId if Gemini returns them (parse them in GeminiProvider
   WITHOUT changing the request body or cache key), world and step when known. Never log the key or
   full prompts with secrets (prompts here are game text; storing prompt_sha is enough).
2. Each Episode and each experiment record carries the call_ids it used.
3. Hash-chain `experiments.jsonl`: each record gets prev_hash and hash = sha256(canonical JSON of
   the record without "hash"). Also add prereg_sha (sha256 of prereg/PREREG.md) and code_sha
   (sha256 of gk/env.py + gk/gate.py + gk/evaluator.py + gk/stats.py) to every record.
4. `gk/verify.py` (`python -m gk.verify [experiments.jsonl] [calls.jsonl]`): checks the chain,
   checks every cited call_id exists, recomputes every gate number that can be recomputed from stored
   per-episode scores (store per-world scores in the record so this is possible), checks prereg/code
   hashes, prints PASS/FAIL per check, exit code 0/1.
5. gk/acceptance.py: build ACCEPTANCE.md only from records that pass verify; cite exp ids and a few
   call ids per criterion; criterion "live model decisions" = at least one full episode whose every
   step is cache "miss" in calls.jsonl (NOT YET until real data exists).
6. Tests: an edited line breaks the chain; a missing call id fails; mock end-to-end run verifies clean.
7. Commit "Evidence: per-call log, hash-chained experiments, verifier".
