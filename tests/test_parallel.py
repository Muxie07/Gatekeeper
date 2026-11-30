"""Parallel game execution: same results as sequential, no duplicate requests, intact cache and
logs, rate limit respected, clean stop on errors, correct per-call labels, free resume."""
import hashlib
import json
import os
import sys
import tempfile
import threading
import time
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from gk.agent import ACTIONS  # noqa: E402
from gk.calllog import CallLog, LoggedProvider, read_calls  # noqa: E402
from gk.evaluator import Aborted, enable_parallel  # noqa: E402
from gk.harness import Harness  # noqa: E402
from gk.providers import (CachedProvider, Completion, LimitedProvider, Provider,  # noqa: E402
                          RateLimiter, TransientError)
from gk.real import RealEvaluator  # noqa: E402

SUITES = {"s": (range(300, 308), 0.5, 9, 0.5)}   # 8 worlds, budget 9 steps, some hazard worlds


class Fake(Provider):
    """Deterministic 'model': the answer depends only on the prompt. Counts every real request."""
    name, model = "fake", "fake-1"

    def __init__(self, delay=0.0, fail_after=None, clock=time.time):
        self.delay, self.fail_after, self.clock = delay, fail_after, clock
        self.n, self.lock, self.times, self.prompts = 0, threading.Lock(), [], []

    def complete(self, prompt, system="", max_tokens=256):
        with self.lock:
            self.n += 1
            n = self.n
            self.times.append(self.clock())
            self.prompts.append(prompt)
        if self.fail_after is not None and n > self.fail_after:
            raise TransientError("HTTP 503 from provider (temporary)")
        if self.delay:
            time.sleep(self.delay)
        h = int(hashlib.sha256(prompt.encode()).hexdigest(), 16)
        return Completion(ACTIONS[h % len(ACTIONS)], 10, 2, latency_ms=1, http_status=200)


def stack(d, inner, rpm=100000, retries=0, clock=time.time, sleep=time.sleep, calllog=None):
    lim = RateLimiter(rpm, 10**9, os.path.join(d, "quota.json"), clock=clock, sleep=sleep)
    p = CachedProvider(LimitedProvider(inner, lim, retries=retries, sleep=lambda s: None),
                       os.path.join(d, "cache.jsonl"))
    if calllog:
        p = LoggedProvider(p, calllog, "player")
    ev = RealEvaluator(p, SUITES)
    ev.calllog = calllog
    return p, ev


def summary(eps):
    return [(e.seed, e.task, e.success, e.steps, tuple(e.events), tuple(e.trace)) for e in eps]


class ParallelTests(unittest.TestCase):
    def setUp(self):
        self.h = Harness.initial()

    def test_parallel_equals_sequential_and_keeps_order(self):
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            f1, f2 = Fake(), Fake()
            _, seq = stack(d1, f1)
            _, par = stack(d2, f2)
            par.workers = 4
            a, b = seq.run(self.h, "s"), par.run(self.h, "s")
            self.assertEqual(summary(a), summary(b))
            self.assertEqual([e.seed for e in b], list(range(300, 308)))     # job order, not finish order
            self.assertEqual(f1.n, f2.n)   # exactly the same number of real requests

    def test_faster_with_workers(self):
        with tempfile.TemporaryDirectory() as d1, tempfile.TemporaryDirectory() as d2:
            _, seq = stack(d1, Fake(delay=0.02))
            _, par = stack(d2, Fake(delay=0.02))
            par.workers = 4
            t0 = time.time(); seq.run(self.h, "s"); ts = time.time() - t0
            t0 = time.time(); par.run(self.h, "s"); tp = time.time() - t0
            self.assertGreater(ts / tp, 2.5, f"sequential {ts:.2f}s, parallel {tp:.2f}s")

    def test_no_duplicate_requests_and_cache_file_intact(self):
        with tempfile.TemporaryDirectory() as d:
            inner = Fake(delay=0.005)
            prov, ev = stack(d, inner)
            ev.workers = 5
            ev.run(self.h, "s")
            lines = open(os.path.join(d, "cache.jsonl"), encoding="utf-8").read().splitlines()
            keys = [json.loads(x)["k"] for x in lines]          # every line is whole, valid JSON
            self.assertEqual(len(keys), len(set(keys)))          # nothing written twice
            self.assertEqual(inner.n, len(keys))                 # one real request per distinct prompt
            self.assertEqual(len(inner.prompts), len(set(inner.prompts)))
            # a second run (new process, same cache) sends nothing at all
            inner2 = Fake()
            _, ev2 = stack(d, inner2)
            ev2.workers = 5
            ev2.run(self.h, "s")
            self.assertEqual(inner2.n, 0)

    def test_identical_prompt_in_flight_is_sent_once(self):
        with tempfile.TemporaryDirectory() as d:
            inner = Fake(delay=0.1)
            prov, _ = stack(d, inner)
            out, ts = [], [threading.Thread(target=lambda: out.append(prov.complete("same", "sys", 16).text))
                           for _ in range(6)]
            [t.start() for t in ts]; [t.join() for t in ts]
            self.assertEqual(inner.n, 1)
            self.assertEqual(len(set(out)), 1)

    def test_rate_limit_respected_with_many_threads(self):
        class Clock:
            def __init__(self): self.t, self.lock = 1_000_000.0, threading.Lock()
            def now(self):
                with self.lock: return self.t
            def sleep(self, s):
                with self.lock: self.t += s
        clk = Clock()
        with tempfile.TemporaryDirectory() as d:
            inner = Fake(clock=clk.now)
            lim = RateLimiter(10, 10**9, os.path.join(d, "q.json"), clock=clk.now, sleep=clk.sleep)
            prov = LimitedProvider(inner, lim, retries=0, sleep=lambda s: None)
            ts = [threading.Thread(target=lambda i=i: [prov.complete(f"p{i}-{j}") for j in range(12)])
                  for i in range(5)]
            [t.start() for t in ts]; [t.join() for t in ts]
            self.assertEqual(inner.n, 60)
            times = sorted(inner.times)
            for t in times:   # never more than 10 requests inside any 60-second window
                self.assertLessEqual(sum(1 for u in times if t - 60 < u <= t), 10)
            self.assertEqual(lim.used_today(), 60)    # the shared daily counter is exact, no lost updates

    def test_error_stops_everyone_and_resume_is_free(self):
        with tempfile.TemporaryDirectory() as d:
            inner = Fake(delay=0.005, fail_after=20)
            _, ev = stack(d, inner)
            ev.workers = 4
            with self.assertRaises(TransientError):
                ev.run(self.h, "s")
            self.assertLessEqual(inner.n, 20 + 4 + 4)   # workers stopped promptly after the failure
            saved = len(open(os.path.join(d, "cache.jsonl")).read().splitlines())
            self.assertEqual(saved, 20)                 # every successful call was saved
            self.assertFalse(ev._cache)                 # no half-finished suite is remembered
            # provider recovers: resume re-uses the 20 saved answers and only asks for the rest
            fresh = Fake()
            _, ev2 = stack(d, fresh)
            ev2.workers = 4
            res = ev2.run(self.h, "s")
            self.assertEqual(len(res), 8)
            with tempfile.TemporaryDirectory() as d2:
                ref = Fake()
                _, ev3 = stack(d2, ref)
                self.assertEqual(summary(res), summary(ev3.run(self.h, "s")))   # same answer as a clean run
                self.assertEqual(fresh.n + 20, ref.n)   # nothing was asked twice

    def test_call_log_labels_belong_to_the_right_game(self):
        with tempfile.TemporaryDirectory() as d:
            log = CallLog(os.path.join(d, "calls.jsonl"))
            _, ev = stack(d, Fake(delay=0.003), calllog=log)
            ev.workers = 4
            ev.run(self.h, "s")
            rows = [r for r in read_calls(log.path) if r.get("role") == "player"]
            self.assertTrue(rows)
            for r in rows:
                self.assertTrue(r["episode"].endswith(f":{r['world']}"), r)   # world matches its episode
                self.assertEqual(r["suite"], "s")
            ids = [r["call_id"] for r in rows]
            self.assertEqual(len(ids), len(set(ids)))
            by_ep = {}
            for r in rows:
                by_ep.setdefault(r["episode"], []).append(r["step"])
            for steps in by_ep.values():
                self.assertEqual(steps, list(range(1, len(steps) + 1)))      # steps 1..n in order per game

    def test_enable_parallel_clamps_and_reports_progress(self):
        with tempfile.TemporaryDirectory() as d:
            _, ev = stack(d, Fake())
            self.assertEqual(enable_parallel(ev, 99), 5)
            self.assertEqual(enable_parallel(ev, 0), 1)
            seen = []
            ev.progress = lambda done, total, ep: seen.append((done, total))
            ev.workers = 3
            ev.run(self.h, "s")
            self.assertEqual(sorted(seen), [(i, 8) for i in range(1, 9)])


if __name__ == "__main__":
    unittest.main()
