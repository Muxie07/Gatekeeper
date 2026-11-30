# HANDOFF_9: live UI that proves it is live (offline, ~12 min)
Same batch rules as HANDOFF_7.md. Continue straight to HANDOFF_10.md when done.

1. Every step in the game panel shows LIVE (fresh call, with latency ms) or CACHED, from the call log.
2. `POST /play`: "Start a new game" button. Plays ONE episode with the current harness on a fresh
   demo world (seed from a demo range 900000+ plus a counter, so it is never cached and every step is
   a live call in real mode). Refused in real mode when quota is exhausted. Works in mock mode.
3. Gate panel: each check shows value, n, p, CI and threshold, turns green/red in order, then
   ACCEPTED / REJECTED / ROLLED BACK. Placebo bar beside the candidate bar.
4. Version tree with status colours; clicking a node shows its diff and its experiment record.
5. `events.jsonl` (mock: `events.mock.jsonl`): every event the UI received. Add `?replay=<file>` (or a
   History tab action) that plays a recorded events file back with a permanent REPLAY badge, so the
   same page can later run on GitHub Pages from an exported file. Export command:
   `python -m gk.export_replay events.jsonl docs/replay.json` (do not overwrite docs/index.html yet).
6. Server binds 127.0.0.1 only; /control and /play reject requests whose Origin/Host is not local.
7. Mock end-to-end test over real HTTP: start, receive step/gate_check/decision events, /play works,
   replay endpoint serves the recorded file.
8. Visual check: if you have any way to load the page and take a screenshot (browser tool, headless
   browser already installed), do it in MOCK mode and fix obvious layout bugs; save
   screenshots to `ui_check/` (git-ignored is fine). If you have no way, say so in the handback.
   Do not install large new dependencies for this.
9. Commit "Live UI: LIVE/CACHED steps, new-game button, gate CI, version tree, replay".
