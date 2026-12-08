"""Build the model stack for a run: REAL (Gemini free tier, or the approved paid Claude Haiku) or MOCK.

Real: every model must be on the free-tier allowlist, every call goes cache -> rate limiter ->
ledger -> Gemini, and the limits are enforced client-side before each request.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from .calllog import CallLog, LoggedProvider
from .lab import Lab
from .mock import mock_player, mock_proposer
from .providers import (DEFAULT_ALLOWED, PAID_PROVIDERS, SpendMeter, DEFAULT_USD_INR, allowlist_for, check_spend_cap, free_tier_allowlist, FallbackProvider, Ledger, MockProvider, build_provider, safe_model_name)
from .real import LLMProposer, RealEvaluator, REAL_SUITES

# Proposer fallback chain: strongest free model first. The 20/day models are proposer-only.
DEFAULT_PROPOSERS = [
    {"model": "gemini-3.8-flash", "rpm": 5, "rpd": 20},
    {"model": "gemini-3.6-flash", "rpm": 5, "rpd": 20},
    {"model": "gemini-3.5-flash-lite", "rpm": 15, "rpd": 500},
]


@dataclass
class Stack:
    mode: str                       # "real" | "mock"
    player: object
    proposer: object
    player_model: str
    proposer_models: list
    ledger: Ledger | None = None
    limits: dict = field(default_factory=dict)   # model -> {"rpd": n, "tpd": n}
    workdir: str = "."
    mock_calls: callable = None
    spend: object = None            # SpendMeter for paid providers (None on the free tier)
    calllog: object = None

    def requests(self) -> int:
        """Cumulative REAL requests today (real) or simulated calls (mock)."""
        if self.mode == "mock":
            return self.mock_calls()
        return self.ledger.total_today()

    def make_lab(self, log_path: str = "experiments.jsonl", control=None, emit=None) -> Lab:
        ev = RealEvaluator(self.player, REAL_SUITES)
        return Lab(ev, lambda style: LLMProposer(self.proposer, style), emit=emit, log_path=log_path,
                   requests_fn=self.requests, mode=self.mode, player_model=self.player_model,
                   control=control, calllog=self.calllog)

    def badge(self) -> str:
        return (f"REAL · {self.player_model}" + (" · PAID" if self.player_model.startswith(("claude", "gpt")) else " · free tier")
                if self.mode == "real"
                else "MOCK / SIMULATED · no model was called")

    def quota(self) -> dict:
        """Per-model usage today vs the configured limits (the quota meter)."""
        if self.mode == "mock":
            return {"mode": "mock", "note": "simulated calls only, no quota involved",
                    "models": [{"model": "mock-player", "requests": self.mock_calls(),
                                "rpd": None, "tokens": 0, "tpd": None}]}
        rows = []
        for m in dict.fromkeys([self.player_model] + self.proposer_models):
            lim = self.limits.get(m, {})
            used = self.ledger.today(m)
            rows.append({"role": ("player" if m == self.player_model else "") + (" + " if m == self.player_model and m in self.proposer_models else "") + ("proposer" if m in self.proposer_models else ""), "model": m, "requests": max(used["requests"], _limiter_count(self.workdir, m)),
                         "rpd": lim.get("rpd"), "tokens": used["tokens"], "tpd": lim.get("tpd") or None})
        out = {"mode": "real", "day": self.ledger.day(), "models": rows}
        if getattr(self, "spend", None) is not None:
            out["spend"] = {"spent_inr": round(self.spend.spent_inr(), 4), "cap_inr": self.spend.cap_inr}
        return out

    def exhausted(self) -> str:
        """Non-empty string if the player model has no free requests left today."""
        if self.mode != "real":
            return ""
        q = next(r for r in self.quota()["models"] if r["model"] == self.player_model)
        if q["rpd"] and q["requests"] >= q["rpd"]:
            return f"{self.player_model}: {q['requests']}/{q['rpd']} requests used today"
        if q["tpd"] and q["tokens"] >= q["tpd"]:
            return f"{self.player_model}: {q['tokens']}/{q['tpd']} tokens used today"
        if getattr(self, "spend", None) is not None and self.spend.spent_inr() >= self.spend.cap_inr:
            return f"spending cap reached: Rs {self.spend.spent_inr():.2f} of Rs {self.spend.cap_inr:.0f}"
        return ""


def _provider_of(model: str) -> str:
    from .providers import GROQ_FREE
    return ("anthropic" if model.startswith("claude") else "openai" if model.startswith("gpt")
            else "groq" if model in GROQ_FREE else "ollama" if ":" in model else "gemini")


def _limiter_count(workdir: str, model: str) -> int:
    """Requests the rate limiter has counted today (includes work before the ledger existed)."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    day = datetime.now(ZoneInfo("America/Los_Angeles")).strftime("%Y-%m-%d")
    try:
        with open(os.path.join(workdir, f"quota_{_provider_of(model)}_{safe_model_name(model)}.json"), encoding="utf-8") as f:
            return json.load(f).get(day, 0)
    except (FileNotFoundError, ValueError):
        return 0


GEMINI_LIMITS = {m["model"]: (m["rpm"], m["rpd"]) for m in DEFAULT_PROPOSERS}
GEMINI_LIMITS["gemma-4-31b-it"] = GEMINI_LIMITS["gemma-4-26b-a4b-it"] = (28, 14000)   # AI Studio shows 30 RPM / 16K TPM / 14.4K RPD (2026-11-30); a little under, to be safe


def model_choices(config_path: str = "config.json") -> dict:
    """What the page may offer in its model pickers: only models the config's allowlist permits."""
    with open(config_path, encoding="utf-8-sig") as f:   # tolerate a Windows BOM
        cfg = json.load(f)
    allowed = list(allowlist_for(cfg))
    default_prop = ((cfg.get("proposer", {}).get("models") or [{}])[0].get("model") if cfg.get("proposer", {}).get("models")
                    else (DEFAULT_PROPOSERS[0]["model"] if cfg.get("proposer", {}).get("provider", cfg["provider"]) == "gemini" else cfg["model"]))
    return {"provider": cfg["provider"], "player": allowed if cfg["provider"] != "gemini" else list(GEMINI_LIMITS),
            "proposer": list(GEMINI_LIMITS) if cfg.get("proposer", {}).get("provider", cfg["provider"]) == "gemini" else allowed,
            "default_player": cfg["model"], "default_proposer": default_prop,
            "per_day": {m: GEMINI_LIMITS[m][1] for m in GEMINI_LIMITS}}


def make_real(config_path: str = "config.json", workdir: str = ".", calllog: CallLog | None = None,
              player_model: str | None = None, proposer_model: str | None = None) -> Stack:
    cfg = json.load(open(config_path, encoding="utf-8-sig"))
    if player_model and player_model != cfg["model"]:       # the person picked a different player in the page
        ch = model_choices(config_path)
        if player_model not in ch["player"]:
            raise ValueError(f"player model {player_model!r} is not allowed (choices: {ch['player']})")
        cfg["model"] = player_model
        if cfg["provider"] == "gemini":
            cfg["rpm"], cfg["rpd"] = GEMINI_LIMITS[player_model]
    check_spend_cap(cfg)
    allowed = list(allowlist_for(cfg))
    pcfg = cfg.get("proposer", {})
    pkind = pcfg.get("provider", cfg["provider"])      # the proposer may use a different (free) provider
    ledger = Ledger(os.path.join(workdir, "usage_ledger.json"))
    paid = cfg["provider"] in PAID_PROVIDERS
    default_prop = ([{"model": cfg["model"], "rpm": cfg.get("rpm", 50), "rpd": cfg.get("rpd", 20000)}]
                    if paid else DEFAULT_PROPOSERS)
    if pkind != cfg["provider"] and not pcfg.get("models"):
        default_prop = DEFAULT_PROPOSERS if pkind == "gemini" else [{"model": cfg["model"], "rpm": cfg.get("rpm", 30), "rpd": cfg.get("rpd", 1000)}]
    pmodels = pcfg.get("models") or default_prop
    if proposer_model:
        ch = model_choices(config_path)
        if proposer_model not in ch["proposer"]:
            raise ValueError(f"proposer model {proposer_model!r} is not allowed (choices: {ch['proposer']})")
        first = next((m for m in pmodels if m["model"] == proposer_model), None)
        if first is None:
            lim = GEMINI_LIMITS.get(proposer_model, (cfg.get("rpm", 30), cfg.get("rpd", 1000)))
            first = {"model": proposer_model, "rpm": lim[0], "rpd": lim[1]}
        pmodels = [first] + [m for m in pmodels if m["model"] != proposer_model]
    limits = {cfg["model"]: {"rpd": cfg.get("rpd", 500), "tpd": cfg.get("tpd", 0)}}
    for m in pmodels:
        limits.setdefault(m["model"], {"rpd": m.get("rpd", 20), "tpd": m.get("tpd", 0)})
    base = {"provider": cfg["provider"], "allowed_models": allowed}
    if paid:   # every paid model shares one cap and one spend meter
        base.update(max_spend_inr=cfg["max_spend_inr"], usd_inr=cfg.get("usd_inr", DEFAULT_USD_INR))
    player = build_provider({**base, **{k: v for k, v in cfg.items() if k != "proposer"}}, workdir, ledger)
    pbase = base if pkind == cfg["provider"] else {"provider": pkind}
    proposer = FallbackProvider([build_provider({**pbase, **m}, workdir, ledger) for m in pmodels])
    if calllog is not None:
        player, proposer = LoggedProvider(player, calllog, "player"), LoggedProvider(proposer, calllog, "proposer")
    st = Stack("real", player, proposer, cfg["model"], [m["model"] for m in pmodels], ledger,
               limits, workdir, calllog=calllog)
    if paid:
        st.spend = SpendMeter(os.path.join(workdir, "spend_ledger.json"), cfg["max_spend_inr"],
                              cfg.get("usd_inr", DEFAULT_USD_INR))
    return st


def make_mock(calllog: CallLog | None = None) -> Stack:
    player = MockProvider(mock_player, "mock-player")
    proposer = MockProvider(mock_proposer, "mock-proposer")
    raw_player, raw_proposer = player, proposer
    counts = lambda: raw_player.calls + raw_proposer.calls
    if calllog is not None:
        calllog.simulated = True
        player, proposer = LoggedProvider(player, calllog, "player"), LoggedProvider(proposer, calllog, "proposer")
    return Stack("mock", player, proposer, "mock-player", ["mock-proposer"],
                 mock_calls=counts, calllog=calllog)

