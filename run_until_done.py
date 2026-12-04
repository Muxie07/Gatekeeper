"""Run the real experiment to the end without babysitting.

    python run_until_done.py --config config.gemma.json

It starts run_acceptance.py and, when that stops only because the provider was briefly unavailable
(HTTP 503, 429 per-minute, network drop), waits a minute and starts it again. Finished work is
cached, so every restart continues where the last one stopped and nothing is paid for twice.
It does NOT retry when the cause is a quota or spending limit, a missing key, or another real run
holding the lock: it stops and says why. Ctrl+C stops it (and the child run) cleanly.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

RETRY = ("provider temporarily unavailable", "provider unavailable", "kept refusing requests",
         "network problem")
HARD = ("quota exhausted", "free quota used up", "spending cap", "another real run is active",
        "no gemini_api_key", "no groq_api_key", "is not on the allowlist")


def decide(output: str, returncode: int = 0) -> str:
    """'done' | 'retry' | 'stop' from what one run printed."""
    low = output.lower()
    stopped = "partial:" in low or "\nstop:" in low or low.startswith("stop:")
    if not stopped:
        return "done" if returncode == 0 and "wrote acceptance" in low else "stop"
    if any(h in low for h in HARD):
        return "stop"
    return "retry" if any(r in low for r in RETRY) else "stop"


def run_once(cmd: list) -> tuple[str, int]:
    env = dict(os.environ, PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                         encoding="utf-8", errors="replace", env=env)
    lines = []
    try:
        for line in p.stdout:
            print(line, end="", flush=True)
            lines.append(line)
        p.wait()
    except KeyboardInterrupt:
        p.terminate()
        p.wait()
        raise
    return "".join(lines), p.returncode


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", default="config.gemma.json")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--script", default="run_acceptance.py",
                    help="which real run to keep alive (run_acceptance.py or run_human_control.py)")
    ap.add_argument("--v2", action="store_true", help="shortcut: pass --v2 to run_human_control.py (revised lesson)")
    ap.add_argument("--script-args", default="", help="extra arguments for the script, e.g. \"--v2\"")
    ap.add_argument("--max-restarts", type=int, default=40)
    ap.add_argument("--wait", type=int, default=60, help="seconds between restarts")
    a = ap.parse_args()
    cmd = [sys.executable, a.script, "--config", a.config, "--yes", "--workers", str(a.workers)] + a.script_args.split() + (["--v2"] if a.v2 else [])
    t0 = time.time()
    for attempt in range(1, a.max_restarts + 2):
        print(f"\n##### attempt {attempt} ({(time.time() - t0) / 60:.0f} min since start) #####", flush=True)
        try:
            out, rc = run_once(cmd)
        except KeyboardInterrupt:
            print("\nStopped by you. Run the same command to continue; finished work is cached.")
            return 130
        verdict = decide(out, rc)
        if verdict == "done":
            print(f"\nEXPERIMENT COMPLETE after {attempt} attempt(s), {(time.time() - t0) / 60:.0f} min. "
                  "See the report named in the output above")
            return 0
        if verdict == "stop":
            print("\nNOT restarting: the stop reason above is not a temporary provider problem. "
                  "Read the STOP/PARTIAL line, fix it, then run this command again.")
            return 1
        if attempt > a.max_restarts:
            break
        print(f"\nTemporary provider problem. Restarting in {a.wait} s (finished work is cached)...", flush=True)
        try:
            time.sleep(a.wait)
        except KeyboardInterrupt:
            print("\nStopped by you.")
            return 130
    print("\nGave up after many restarts; the provider has been unavailable for a long time. "
          "Run this command again later.")
    return 1


if __name__ == "__main__":
    sys.exit(main())
