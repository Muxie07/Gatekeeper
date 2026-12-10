"""Provider layer: swap models by changing config, never code.

Stack (outermost first):  Cached -> Limited -> [Spend] -> Metered -> Gemini | Anthropic | Mock
Gemini runs on the free tier with a hard Rs 0 cap. Anthropic is a PAID provider: it is allowed
only for the models the user approved (claude-haiku-5-5) and only with an explicit max_spend_inr of
at most Rs 300; a persistent spend meter refuses any call that could cross that cap.
A cache hit never touches the rate limiter, so repeated runs cost no quota.
The Gemini adapter has NOT been exercised against the live API from the build
sandbox (no network route); it is tested with an injected fake transport.
"""
from __future__ import annotations

import hashlib
import json
import os
import sqlite3
import threading
import time
import urllib.error
import urllib.request
from collections import deque
from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from .dotenv import load_dotenv


@dataclass
class Completion:
    text: str
    tokens_in: int
    tokens_out: int
    cached: bool = False
    model: str = ""      # which model produced the text (filled in by CachedProvider)
    # evidence fields (never part of the request or the cache key)
    latency_ms: int = 0
    http_status: int | None = None
    model_version: str = ""    # Gemini "modelVersion", when returned
    response_id: str = ""      # Gemini "responseId", when returned
    call_id: str = ""          # id of the line this call got in calls.jsonl


class RateLimitError(Exception):
    """HTTP 429 from the provider. `per_minute` is True only when the provider SAID it is a short
    (per-minute) limit; then `retry_after` is how long it asked us to wait. Anything else stops."""

    def __init__(self, msg: str = "", retry_after: float | None = None, per_minute: bool = False):
        super().__init__(msg)
        self.retry_after, self.per_minute = retry_after, per_minute


def _gemini_429(body: str) -> Exception:
    """Read Google's 429 details: a per-DAY quota stops the run; a per-MINUTE one can be waited out."""
    import re
    daily = "PerDay" in body
    minute = "PerMinute" in body
    m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', body)
    delay = float(m.group(1)) if m else None
    qid = re.search(r'"quotaId"\s*:\s*"([^"]+)"', body)
    what = qid.group(1) if qid else "unknown quota"
    if daily:
        return QuotaExhausted(f"Gemini free DAILY quota used up ({what}); resets midnight Pacific.")
    if minute or delay is not None:
        return RateLimitError(f"Gemini per-minute limit ({what})", retry_after=delay or 60.0, per_minute=True)
    return RateLimitError(f"HTTP 429 ({what})")


class TransientError(Exception):
    """Temporary provider problem (HTTP 5xx, timeout, network blip): safe to retry."""


class QuotaExhausted(Exception):
    """Daily request quota used up; stop and resume after the reset."""


class Provider:
    name = "base"
    model = ""

    def complete(self, prompt: str, system: str = "", max_tokens: int = 256) -> Completion:
        raise NotImplementedError


class MockProvider(Provider):
    name = "mock"

    def __init__(self, responder, model: str = "mock"):
        self.responder, self.model, self.calls = responder, model, 0

    def complete(self, prompt, system="", max_tokens=256):
        self.calls += 1
        text = self.responder(prompt)
        return Completion(text, len(prompt) // 4, len(text) // 4)


class GeminiProvider(Provider):
    name = "gemini"

    def __init__(self, model: str, api_key: str | None = None, timeout: int = 60,
                 opener=urllib.request.urlopen):
        self.model, self.timeout, self.opener = model, timeout, opener
        load_dotenv()
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY", "")

    def complete(self, prompt, system="", max_tokens=256):
        if not self.api_key:
            raise RuntimeError("No API key found. Paste it into the .env file after "
                               "GEMINI_API_KEY= (never commit that file).")
        url = (f"https://generativelanguage.googleapis.com/v1beta/models/"
               f"{self.model}:generateContent")
        if self.model.startswith("gemma"):
            # Gemma 4 always thinks first and the thinking counts against the output budget: with 16 tokens
            # it returns nothing (finish=MAX_TOKENS). It cannot be switched off (HTTP 400), so give it room.
            max_tokens = max(max_tokens, 1536)
        body = {"contents": [{"parts": [{"text": prompt}]}],
                "generationConfig": {"maxOutputTokens": max_tokens, "temperature": 0}}
        if system:
            body["systemInstruction"] = {"parts": [{"text": system}]}
        req = urllib.request.Request(
            url, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "x-goog-api-key": self.api_key})
        t0 = time.time()
        try:
            with self.opener(req, timeout=self.timeout) as r:
                status = getattr(r, "status", None)
                data = json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 429:
                try:
                    body = e.read().decode("utf-8", "replace")
                except Exception:
                    body = ""
                raise _gemini_429(body) from e
            if e.code in (500, 502, 503, 504):
                raise TransientError(f"HTTP {e.code} from provider (temporary)") from e
            raise
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise TransientError(f"network problem: {e}") from e
        parts = data["candidates"][0]["content"].get("parts", [])
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))   # Gemma/Gemini may return thinking parts: never play them
        u = data.get("usageMetadata", {})
        self.last_usage = dict(u)   # raw usage (includes thoughtsTokenCount when the API reports it)
        return Completion(text, u.get("promptTokenCount", 0), u.get("candidatesTokenCount", 0),
                          latency_ms=int((time.time() - t0) * 1000),
                          http_status=status if isinstance(status, int) else 200,
                          model_version=str(data.get("modelVersion", "")),
                          response_id=str(data.get("responseId", "")))


class AnthropicProvider(Provider):
    """Claude Messages API over plain HTTPS (no SDK needed). PAID: always wrapped in a SpendProvider."""
    name = "anthropic"
    URL = "https://api.anthropic.com/v1/messages"

    def __init__(self, model: str, api_key: str | None = None, timeout: int = 60,
                 opener=urllib.request.urlopen):
        self.model, self.timeout, self.opener = model, timeout, opener
        load_dotenv()
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY", "")

    def complete(self, prompt, system="", max_tokens=256):
        if not self.api_key:
            raise RuntimeError("No Anthropic API key found. Paste it into the .env file after "
                               "ANTHROPIC_API_KEY= (never commit that file).")
        body = {"model": self.model, "max_tokens": max_tokens, "temperature": 0,
                "messages": [{"role": "user", "content": prompt}]}
        if system:
            body["system"] = system
        req = urllib.request.Request(
            self.URL, data=json.dumps(body).encode(),
            headers={"content-type": "application/json", "x-api-key": self.api_key,
                     "anthropic-version": "2023-06-01"})
        t0 = time.time()
        try:
            with self.opener(req, timeout=self.timeout) as r:
                status = getattr(r, "status", None)
                data = json.load(r)
        except urllib.error.HTTPError as e:
            try:
                detail = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                detail = ""
            if e.code == 429:   # Anthropic 429s are short-term rate limits; it sends retry-after
                ra = e.headers.get("retry-after") if e.headers else None
                raise RateLimitError(f"HTTP 429 {detail}", retry_after=float(ra) if ra and ra.replace(".", "", 1).isdigit() else 30.0,
                                     per_minute=True) from e
            if e.code in (500, 502, 503, 504, 529):
                raise TransientError(f"HTTP {e.code} from provider (temporary)") from e
            if "credit balance" in detail.lower():
                raise QuotaExhausted("Anthropic credit balance is too low; add credits in the Console") from e
            raise RuntimeError(f"Anthropic API HTTP {e.code}: {detail}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise TransientError(f"network problem: {e}") from e
        text = "".join(b.get("text", "") for b in data.get("content", []) if b.get("type") == "text")
        u = data.get("usage", {})
        return Completion(text, u.get("input_tokens", 0) + u.get("cache_creation_input_tokens", 0)
                          + u.get("cache_read_input_tokens", 0), u.get("output_tokens", 0),
                          latency_ms=int((time.time() - t0) * 1000),
                          http_status=status if isinstance(status, int) else 200,
                          model_version=str(data.get("model", "")), response_id=str(data.get("id", "")))


class OpenAIProvider(Provider):
    """OpenAI Responses API over plain HTTPS (no SDK). PAID: always wrapped in a SpendProvider.
    Reasoning is switched OFF ("effort": "none"): thinking tokens are billed as output and the player
    only has to pick one of seven actions."""
    name = "openai"
    URL = "https://api.openai.com/v1/responses"

    def __init__(self, model: str, api_key: str | None = None, timeout: int = 60,
                 opener=urllib.request.urlopen, reasoning: str = "none"):
        self.model, self.timeout, self.opener, self.reasoning = model, timeout, opener, reasoning
        load_dotenv()
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY", "")

    def complete(self, prompt, system="", max_tokens=256):
        if not self.api_key:
            raise RuntimeError("No OpenAI API key found. Paste it into the .env file after "
                               "OPENAI_API_KEY= (never commit that file).")
        body = {"model": self.model, "input": prompt, "max_output_tokens": max(16, max_tokens),
                "reasoning": {"effort": self.reasoning}, "store": False}
        if system:
            body["instructions"] = system
        req = urllib.request.Request(
            self.URL, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"})
        t0 = time.time()
        try:
            with self.opener(req, timeout=self.timeout) as r:
                status = getattr(r, "status", None)
                data = json.load(r)
        except urllib.error.HTTPError as e:
            try:
                detail = e.read().decode("utf-8", "replace")[:300]
            except Exception:
                detail = ""
            low = detail.lower()
            if "insufficient_quota" in low or "credit_balance" in low or "billing" in low:
                raise QuotaExhausted("OpenAI credit balance used up; add credits in the API billing page") from e
            if e.code == 429:   # billing problems were handled above; this is a short-term rate limit
                ra = e.headers.get("retry-after") if e.headers else None
                raise RateLimitError(f"HTTP 429 {detail}", retry_after=float(ra) if ra and ra.replace(".", "", 1).isdigit() else 30.0,
                                     per_minute=True) from e
            if e.code in (500, 502, 503, 504):
                raise TransientError(f"HTTP {e.code} from provider (temporary)") from e
            raise RuntimeError(f"OpenAI API HTTP {e.code}: {detail}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise TransientError(f"network problem: {e}") from e
        text = "".join(c.get("text", "") for item in data.get("output", []) if item.get("type") == "message"
                       for c in item.get("content", []) if c.get("type") == "output_text")
        u = data.get("usage", {})
        return Completion(text, u.get("input_tokens", 0), u.get("output_tokens", 0),   # output includes any reasoning
                          latency_ms=int((time.time() - t0) * 1000),
                          http_status=status if isinstance(status, int) else 200,
                          model_version=str(data.get("model", "")), response_id=str(data.get("id", "")))


class GroqProvider(Provider):
    """Groq chat-completions API (OpenAI-compatible) over plain HTTPS, FREE tier only (no card needed).
    gpt-oss models think before answering: reasoning is set to "low" and the output budget is raised so
    the thinking cannot eat the whole answer."""
    name = "groq"
    URL = "https://api.groq.com/openai/v1/chat/completions"

    def __init__(self, model: str, api_key: str | None = None, timeout: int = 60,
                 opener=urllib.request.urlopen):
        self.model, self.timeout, self.opener = model, timeout, opener
        load_dotenv()
        self.api_key = api_key or os.environ.get("GROQ_API_KEY", "")
        self.last_headers: dict = {}

    def complete(self, prompt, system="", max_tokens=256):
        if not self.api_key:
            raise RuntimeError("No Groq API key found. Paste it into the .env file after "
                               "GROQ_API_KEY= (never commit that file).")
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body = {"model": self.model, "messages": msgs, "temperature": 0}
        if "gpt-oss" in self.model:
            body.update(reasoning_effort="low", max_completion_tokens=max(512, max_tokens))
        else:
            body["max_tokens"] = max(16, max_tokens)
        req = urllib.request.Request(
            self.URL, data=json.dumps(body).encode(),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}",
                     "User-Agent": "gatekeeper/1.0"})
        t0 = time.time()
        try:
            with self.opener(req, timeout=self.timeout) as r:
                status = getattr(r, "status", None)
                hdrs = getattr(r, "headers", None)
                data = json.load(r)
            if hdrs is not None:
                self.last_headers = {k.lower(): v for k, v in hdrs.items() if k.lower().startswith("x-ratelimit")}
        except urllib.error.HTTPError as e:
            try:
                detail = e.read().decode("utf-8", "replace")[:400]
            except Exception:
                detail = ""
            if e.code == 429:
                import re as _re
                low = detail.lower()
                if "per day" in low or "(tpd)" in low or "(rpd)" in low:
                    raise QuotaExhausted(f"Groq free DAILY limit used up ({detail[:160]}); try again tomorrow") from e
                ra = e.headers.get("retry-after") if e.headers else None
                try:
                    wait = float(ra)
                except (TypeError, ValueError):
                    m = _re.search(r"try again in ([\d.]+)s", low)
                    wait = float(m.group(1)) if m else 30.0
                raise RateLimitError(f"Groq per-minute limit: {detail[:160]}", retry_after=wait, per_minute=True) from e
            if e.code in (500, 502, 503, 504):
                raise TransientError(f"HTTP {e.code} from Groq (temporary)") from e
            raise RuntimeError(f"Groq API HTTP {e.code}: {detail}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise TransientError(f"network problem: {e}") from e
        ch = (data.get("choices") or [{}])[0]
        text = (ch.get("message") or {}).get("content") or ""
        u = data.get("usage", {})
        return Completion(text, u.get("prompt_tokens", 0), u.get("completion_tokens", 0),
                          latency_ms=int((time.time() - t0) * 1000),
                          http_status=status if isinstance(status, int) else 200,
                          model_version=str(data.get("model", "")), response_id=str(data.get("id", "")))


class OllamaProvider(Provider):
    """A model running locally in Ollama (http://127.0.0.1:11434). Free: nothing leaves the computer.
    temperature 0 and a fixed seed so a replay of the same prompt gives the same answer."""
    name = "ollama"

    def __init__(self, model: str, host: str | None = None, timeout: int = 600, opener=urllib.request.urlopen):
        self.model, self.timeout, self.opener = model, timeout, opener
        self.host = (host or os.environ.get("OLLAMA_HOST") or "http://127.0.0.1:11434").rstrip("/")
        if not self.host.startswith("http"):
            self.host = "http://" + self.host

    def available(self) -> tuple[bool, str]:
        """(running, message): is Ollama up and is this model pulled?"""
        try:
            with self.opener(urllib.request.Request(self.host + "/api/tags"), timeout=5) as r:
                names = [m.get("name", "") for m in json.load(r).get("models", [])]
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
            return False, f"Ollama is not reachable at {self.host} ({e}). Start the Ollama app, then run again."
        want = self.model if ":" in self.model else self.model + ":latest"
        if want not in names and self.model not in names:
            return False, f"Ollama model {self.model!r} is not pulled. Run:  ollama pull {self.model}"
        return True, "ok"

    def complete(self, prompt, system="", max_tokens=256):
        msgs = ([{"role": "system", "content": system}] if system else []) + [{"role": "user", "content": prompt}]
        body = {"model": self.model, "messages": msgs, "stream": False,
                "options": {"temperature": 0, "seed": 0, "num_predict": max(32, max_tokens)}}
        req = urllib.request.Request(self.host + "/api/chat", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json"})
        t0 = time.time()
        try:
            with self.opener(req, timeout=self.timeout) as r:
                data = json.load(r)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300] if hasattr(e, "read") else ""
            if e.code >= 500:
                raise TransientError(f"HTTP {e.code} from Ollama (temporary): {detail}") from e
            raise RuntimeError(f"Ollama HTTP {e.code}: {detail}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise TransientError(f"network problem: Ollama not answering ({e})") from e
        text = (data.get("message") or {}).get("content") or ""
        return Completion(text, data.get("prompt_eval_count", 0), data.get("eval_count", 0),
                          latency_ms=int((time.time() - t0) * 1000), http_status=200,
                          model_version=str(data.get("model", self.model)), response_id="")


def safe_model_name(model: str) -> str:
    """Model name usable in a Windows file name (Ollama tags contain ':')."""
    return "".join(c if c.isalnum() or c in "-._" else "-" for c in str(model))


class _FileLock:
    """Tiny cross-process lock (works on Windows and Linux): exclusive create of <path>.lock.
    A lock left behind by a crashed process is treated as stale after 10 seconds."""

    def __init__(self, path: str, stale: float = 10.0):
        self.path, self.stale = path + ".lock", stale

    def __enter__(self):
        t0 = time.time()
        while True:
            try:
                fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.close(fd)
                return self
            except FileExistsError:
                try:
                    if time.time() - os.path.getmtime(self.path) > self.stale:
                        os.remove(self.path)
                        continue
                except OSError:
                    pass
                if time.time() - t0 > 30:
                    raise TransientError(f"could not get {self.path}; another process holds it")
                time.sleep(0.05)

    def __exit__(self, *exc):
        try:
            os.remove(self.path)
        except OSError:
            pass


class RateLimiter:
    """Enforces requests/minute and requests/day (day resets at midnight Pacific).
    Both counts live in the quota file, so every process using the same model and folder shares
    them: two runs started at once cannot add up to more than `rpm` requests in a minute."""

    def __init__(self, rpm: int, rpd: int, state_path: str,
                 clock=time.time, sleep=time.sleep):
        self.rpm, self.rpd, self.path = rpm, rpd, state_path
        self.clock, self.sleep = clock, sleep
        self._tlock = threading.Lock()   # worker threads of ONE process take turns; the file lock
                                         # (below) still protects against other processes

    def _day(self) -> str:
        return datetime.fromtimestamp(self.clock(), ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")

    def _load(self) -> dict:
        try:
            with open(self.path) as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def used_today(self) -> int:
        return self._load().get(self._day(), 0)

    def acquire(self) -> None:
        with self._tlock:
            self._acquire()

    def _acquire(self) -> None:
        for _ in range(4):   # bounded: re-check after a wait in case another process took the slot
            with _FileLock(self.path):
                state, day = self._load(), self._day()
                if state.get(day, 0) >= self.rpd:
                    raise QuotaExhausted(f"{self.rpd} requests/day used; resets midnight Pacific.")
                now = self.clock()
                recent = [t for t in state.get("_minute", []) if now - t < 60]
                if len(recent) < self.rpm:
                    recent.append(now)
                    state["_minute"], state[day] = recent, state.get(day, 0) + 1
                    with open(self.path, "w") as f:
                        json.dump(state, f)
                    return
                wait = 60 - (now - min(recent)) + 0.05
            self.sleep(max(wait, 0.05))
        with _FileLock(self.path):   # after the bounded waits, record the request anyway
            state, day = self._load(), self._day()
            if state.get(day, 0) >= self.rpd:
                raise QuotaExhausted(f"{self.rpd} requests/day used; resets midnight Pacific.")
            state["_minute"] = [t for t in state.get("_minute", []) if self.clock() - t < 60] + [self.clock()]
            state[day] = state.get(day, 0) + 1
            with open(self.path, "w") as f:
                json.dump(state, f)


class LimitedProvider(Provider):
    """Rate limiting + bounded retries. A 429 that the provider marks as a short (per-minute)
    limit is waited out at most `rate_waits` times; any other 429 stops immediately."""

    def __init__(self, inner: Provider, limiter: RateLimiter, retries: int = 3,
                 sleep=time.sleep, rate_waits: int = 2):
        self.inner, self.limiter, self.retries, self.sleep = inner, limiter, retries, sleep
        self.rate_waits = rate_waits
        self.name, self.model = inner.name, inner.model

    def complete(self, prompt, system="", max_tokens=256):
        transient = waits = 0
        while True:
            self.limiter.acquire()  # failed attempts count too: assume the worst
            try:
                return self.inner.complete(prompt, system, max_tokens)
            except RateLimitError as e:
                if not e.per_minute or waits >= self.rate_waits:
                    raise   # unknown or repeated 429: stop and let the caller report it
                waits += 1
                self.sleep(min(max(e.retry_after or 60.0, 5.0), 90.0) + 1.0)
            except TransientError:
                if transient >= self.retries:
                    raise
                self.sleep(min(2 ** transient * 5, 60))
                transient += 1


class FallbackProvider(Provider):
    """Try providers in order; move on when one is overloaded, rate-limited or out of quota.
    Wrap each member in its own cache first, so resuming a run stays free."""

    def __init__(self, providers: list):
        self.providers = providers
        self.name, self.model = providers[0].name, providers[0].model

    def complete(self, prompt, system="", max_tokens=256):
        for p in self.providers:   # resume: reuse a saved answer from ANY member before calling any model
            peek = getattr(p, "peek", None)
            c = peek(prompt, system, max_tokens) if peek else None
            if c is not None:
                return c
        last = None
        for p in self.providers:
            try:
                return p.complete(prompt, system, max_tokens)
            except (TransientError, RateLimitError, QuotaExhausted) as e:
                last = e
        raise last


class CachedProvider(Provider):
    """Append-only JSON-lines cache. No file locking needed (SQLite failed on
    network/mounted drives), human-readable, and a crash can lose at most one line."""

    def __init__(self, inner: Provider, path: str):
        self.inner, self.name, self.model, self.path = inner, inner.name, inner.model, path
        self.store: dict = {}
        self.hits = self.misses = 0
        self._lock = threading.Lock()          # guards store, counters and the file append
        self._inflight: dict = {}              # key -> lock: one real request per distinct prompt
        try:
            with open(path, encoding="utf-8") as f:
                for line in f:
                    try:
                        d = json.loads(line)
                        self.store[d["k"]] = d
                    except (json.JSONDecodeError, KeyError):
                        continue  # ignore a torn last line
        except FileNotFoundError:
            pass

    def _key(self, prompt, system, max_tokens) -> str:
        raw = json.dumps([self.name, self.model, system, prompt, max_tokens])
        return hashlib.sha256(raw.encode()).hexdigest()

    def peek(self, prompt, system="", max_tokens=256):
        """The saved answer for this exact request, or None. Never contacts the model."""
        with self._lock:
            d = self.store.get(self._key(prompt, system, max_tokens))
            if d:
                self.hits += 1
        return self._hit(d) if d else None

    def _hit(self, d) -> Completion:
        meta = d.get("meta", {})
        return Completion(d["text"], d["i"], d["o"], cached=True, model=self.model,
                          http_status=meta.get("status"), model_version=meta.get("mv", ""),
                          response_id=meta.get("rid", ""))

    def complete(self, prompt, system="", max_tokens=256):
        k = self._key(prompt, system, max_tokens)
        with self._lock:
            d = self.store.get(k)
            if d:
                self.hits += 1
            else:
                klock = self._inflight.setdefault(k, threading.Lock())
        if d:
            return self._hit(d)
        with klock:   # a second worker asking the same question waits here, then reads the saved answer
            with self._lock:
                d = self.store.get(k)
                if d:
                    self.hits += 1
            if d:
                return self._hit(d)
            with self._lock:
                self.misses += 1
            c = self.inner.complete(prompt, system, max_tokens)
            c.model = self.model
            d = {"k": k, "text": c.text, "i": c.tokens_in, "o": c.tokens_out}
            if c.model_version or c.response_id or c.http_status:
                d["meta"] = {"status": c.http_status, "mv": c.model_version, "rid": c.response_id}
            with self._lock:
                self.store[k] = d
                with open(self.path, "a", encoding="utf-8") as f:
                    f.write(json.dumps(d) + "\n")   # one write per line: lines never interleave
                self._inflight.pop(k, None)
            return c


class Ledger:
    """Persistent per-day, per-model count of REAL requests (cache hits never reach it) and
    tokens. Proves free-tier limits were respected; also enforces an optional tokens/day cap."""

    def __init__(self, path: str, clock=time.time):
        self.path, self.clock = path, clock
        self.lock = threading.Lock()

    def day(self) -> str:
        return datetime.fromtimestamp(self.clock(), ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")

    def _load(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {}

    def record(self, model: str, tokens: int = 0) -> None:
        with self.lock:
            d = self._load()
            row = d.setdefault(self.day(), {}).setdefault(model, {"requests": 0, "tokens": 0})
            row["requests"] += 1
            row["tokens"] += tokens
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(d, f, indent=1)

    def today(self, model: str) -> dict:
        return self._load().get(self.day(), {}).get(model, {"requests": 0, "tokens": 0})

    def total_today(self) -> int:
        return sum(r["requests"] for r in self._load().get(self.day(), {}).values())

    def all(self) -> dict:
        return self._load()


class MeteredProvider(Provider):
    """Counts every real API attempt in the Ledger and refuses once tokens/day is used up."""

    def __init__(self, inner: Provider, ledger: Ledger, tpd: int = 0):
        self.inner, self.ledger, self.tpd = inner, ledger, tpd
        self.name, self.model = inner.name, inner.model

    def complete(self, prompt, system="", max_tokens=256):
        if self.tpd and self.ledger.today(self.model)["tokens"] >= self.tpd:
            raise QuotaExhausted(f"{self.tpd} tokens/day used for {self.model}; resets midnight Pacific.")
        try:
            c = self.inner.complete(prompt, system, max_tokens)
        except Exception:
            self.ledger.record(self.model, 0)   # a failed attempt still counts as a request
            raise
        self.ledger.record(self.model, c.tokens_in + c.tokens_out)
        return c


# ---- money: only for paid providers ---------------------------------------------------------
# List prices, USD per million tokens (platform.claude.com/docs/en/about-claude/pricing, 2026-11-24).
PRICES_USD_PER_MTOK = {"claude-haiku-5-5": {"in": 0.10, "out": 0.50, "in_long": 0.50, "out_long": 2.50,
                                            "long_from": 100_000},
                       # standard (not batch) rate, developers.openai.com, checked 2026-11-24
                       "gpt-6-luna": {"in": 0.10, "out": 0.50, "in_long": 0.10, "out_long": 0.50,
                                      "long_from": 10**12}}


def call_cost_usd(model: str, tokens_in: int, tokens_out: int) -> float:
    p = PRICES_USD_PER_MTOK[model]
    long = tokens_in > p["long_from"]
    return (tokens_in * (p["in_long"] if long else p["in"]) + tokens_out * (p["out_long"] if long else p["out"])) / 1e6


class SpendMeter:
    """Persistent running total of what paid calls cost (list price x the tokens the API reported).
    Before every call it adds a WORST-CASE estimate of that call and refuses if the total could
    cross the cap, so the cap is never exceeded. Anthropic's Console is the authority on billing;
    this meter is a client-side guard. Credit purchases may also carry taxes (not counted here)."""

    def __init__(self, path: str, cap_inr: float, usd_inr: float, clock=time.time):
        self.path, self.cap_inr, self.usd_inr, self.clock = path, float(cap_inr), float(usd_inr), clock
        self.lock = threading.Lock()

    def _load(self) -> dict:
        try:
            with open(self.path, encoding="utf-8") as f:
                return json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            return {"total_usd": 0.0, "calls": 0, "by_day": {}}

    def spent_inr(self) -> float:
        return self._load()["total_usd"] * self.usd_inr

    def check(self, model: str, prompt: str, system: str, max_tokens: int) -> None:
        est_in = (len(prompt) + len(system)) // 3 + 64          # generous: ~3 characters per token
        worst = call_cost_usd(model, est_in, max_tokens) * self.usd_inr
        spent = self.spent_inr()
        if spent + worst > self.cap_inr:
            raise QuotaExhausted(f"spending cap reached: Rs {spent:.2f} of Rs {self.cap_inr:.0f} used "
                                 f"(this call could cost up to Rs {worst:.4f}). Raise max_spend_inr only "
                                 "with explicit permission.")

    def record(self, model: str, tokens_in: int, tokens_out: int) -> None:
        usd = call_cost_usd(model, tokens_in, tokens_out)
        with self.lock:
            d = self._load()
            d["total_usd"] = d.get("total_usd", 0.0) + usd
            d["calls"] = d.get("calls", 0) + 1
            day = datetime.fromtimestamp(self.clock(), ZoneInfo("Asia/Kolkata")).strftime("%Y-%m-%d")
            row = d.setdefault("by_day", {}).setdefault(day, {}).setdefault(
                model, {"calls": 0, "tokens_in": 0, "tokens_out": 0, "usd": 0.0})
            row["calls"] += 1
            row["tokens_in"] += tokens_in
            row["tokens_out"] += tokens_out
            row["usd"] += usd
            d["cap_inr"], d["usd_inr"] = self.cap_inr, self.usd_inr
            d["total_inr"] = d["total_usd"] * self.usd_inr
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(d, f, indent=1)


class SpendProvider(Provider):
    """Wraps a PAID provider: refuses a call that could cross the cap, records what each call cost.
    Failed requests are not billed by Anthropic, so only successful calls are recorded."""

    def __init__(self, inner: Provider, meter: SpendMeter):
        self.inner, self.meter = inner, meter
        self.name, self.model = inner.name, inner.model

    def complete(self, prompt, system="", max_tokens=256):
        self.meter.check(self.model, prompt, system, max_tokens)
        c = self.inner.complete(prompt, system, max_tokens)
        self.meter.record(self.model, c.tokens_in, c.tokens_out)
        return c


# Free-tier models only (AI Studio table). Anything else is refused: no accidental paid model.
DEFAULT_ALLOWED = ("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-3.6-flash", "gemma-4-31b-it", "gemma-4-26b-a4b-it")


MAX_SPEND_INR = 0          # free providers (Gemini): the cap is Rs 0, always
PAID_PROVIDERS = {"anthropic": ("claude-haiku-5-5",), "openai": ("gpt-6-luna",)}   # approved paid models
PAID_CEILING_INR = 300     # the user's limit; going above it needs a code change AND explicit permission
DEFAULT_USD_INR = 95.0     # approx. mid-market rate on 2026-11-24; config "usd_inr" can update it


GROQ_FREE = ("openai/gpt-oss-120b", "openai/gpt-oss-20b", "llama-3.3-70b-versatile", "llama-3.1-8b-instant")


def check_spend_cap(cfg: dict) -> None:
    """Free providers: max_spend_inr must be 0. Paid providers: it must be set explicitly, > 0 and
    <= Rs 300 (the user's limit)."""
    kind = cfg.get("provider", "gemini")
    v = cfg.get("max_spend_inr", 0)
    if kind in PAID_PROVIDERS:
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 < v <= PAID_CEILING_INR:
            raise ValueError(f"{kind} is a PAID provider: set max_spend_inr to an amount above 0 and at most "
                             f"Rs {PAID_CEILING_INR} in config.json (got {v!r}).")
        return
    if v != MAX_SPEND_INR:
        raise ValueError(f"max_spend_inr={v!r} refused: the spending cap is Rs {MAX_SPEND_INR}. Only free-tier "
                         "models can be called; raising the cap requires a code change and explicit permission.")


def allowlist_for(cfg: dict) -> tuple:
    """Models a config may use: the free-tier list for Gemini, the approved paid list for Anthropic.
    A config can only narrow it."""
    kind = cfg.get("provider", "gemini")
    if kind in PAID_PROVIDERS:
        base, req = PAID_PROVIDERS[kind], cfg.get("allowed_models")
        extra = [m for m in (req or []) if m not in base]
        if extra:
            raise ValueError(f"allowed_models {extra} are not approved for {kind} {list(base)}; refusing.")
        return tuple(req) if req else base
    if kind == "ollama":   # runs on this computer: free, any locally pulled model
        return tuple(dict.fromkeys([cfg["model"]] + list(cfg.get("allowed_models") or [])))
    if kind == "groq":
        req = cfg.get("allowed_models")
        extra = [m for m in (req or []) if m not in GROQ_FREE]
        if extra:
            raise ValueError(f"allowed_models {extra} are not on the Groq free-tier list {list(GROQ_FREE)}; refusing.")
        return tuple(req) if req else GROQ_FREE
    return free_tier_allowlist(cfg.get("allowed_models"))


def free_tier_allowlist(requested=None) -> tuple:
    """A config may only narrow the free-tier allowlist, never add a model to it."""
    if not requested:
        return DEFAULT_ALLOWED
    extra = [m for m in requested if m not in DEFAULT_ALLOWED]
    if extra:
        raise ValueError(f"allowed_models {extra} are not on the free-tier allowlist {list(DEFAULT_ALLOWED)}; "
                         "refusing (could bill).")
    return tuple(requested)


def build_provider(cfg: dict, workdir: str = ".", ledger: "Ledger | None" = None) -> Provider:
    """cfg example: {"provider":"gemini","model":"gemini-3.5-flash-lite","rpm":15,"rpd":500}
    Optional: "tpd" (tokens/day cap), "allowed_models" (can only NARROW the free-tier allowlist),
    "max_spend_inr" (must be 0: no paid path exists in this code)."""
    kind = cfg["provider"]
    if kind == "gemini":
        check_spend_cap(cfg)
        allowed = free_tier_allowlist(cfg.get("allowed_models"))
        if cfg["model"] not in allowed:
            raise ValueError(f"model {cfg['model']!r} is not on the free-tier allowlist {list(allowed)}; "
                             "refusing to call it (could bill).")
        inner: Provider = GeminiProvider(cfg["model"])
    elif kind == "groq":
        check_spend_cap(cfg)
        allowed = allowlist_for(cfg)
        if cfg["model"] not in allowed:
            raise ValueError(f"model {cfg['model']!r} is not on the Groq free-tier list {list(allowed)}; refusing.")
        inner = GroqProvider(cfg["model"])
    elif kind in PAID_PROVIDERS:
        check_spend_cap(cfg)
        allowed = allowlist_for(cfg)
        if cfg["model"] not in allowed:
            raise ValueError(f"model {cfg['model']!r} is not approved for paid use {list(allowed)}; refusing.")
        inner = (AnthropicProvider(cfg["model"]) if kind == "anthropic"
                 else OpenAIProvider(cfg["model"], reasoning=cfg.get("reasoning", "none")))
    elif kind == "ollama":
        check_spend_cap(cfg)
        inner = OllamaProvider(cfg["model"], cfg.get("host"))
        if cfg.get("preflight", True):
            ok, msg = inner.available()
            if not ok:
                raise RuntimeError("STOP: " + msg)
    elif kind == "mock":
        inner = MockProvider(lambda p: "collect wood", cfg.get("model", "mock"))
    else:
        raise ValueError(f"unknown provider {kind!r}; add an adapter in providers.py")
    if ledger is not None:
        inner = MeteredProvider(inner, ledger, cfg.get("tpd", 0))
    if kind in PAID_PROVIDERS:   # innermost money guard: every attempt is checked, cache hits are free
        inner = SpendProvider(inner, SpendMeter(os.path.join(workdir, "spend_ledger.json"),
                                                cfg["max_spend_inr"], cfg.get("usd_inr", DEFAULT_USD_INR)))
    limiter = RateLimiter(cfg.get("rpm", 15), cfg.get("rpd", 500),
                          os.path.join(workdir, f"quota_{kind}_{safe_model_name(cfg['model'])}.json"))
    retries = cfg.get("retries", 20 if str(cfg["model"]).startswith("gemma") else 3)  # Gemma: single requests 503 for minutes; others keep going
    return CachedProvider(LimitedProvider(inner, limiter, retries=retries),
                          os.path.join(workdir, f"cache_{kind}_{safe_model_name(cfg['model'])}.jsonl"))
