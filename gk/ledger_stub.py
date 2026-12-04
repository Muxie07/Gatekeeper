"""A ledger that counts nothing and writes nothing (for offline replays)."""


class StubLedger:
    def total_today(self) -> int:
        return 0

    def today(self, model: str) -> dict:
        return {"requests": 0, "tokens": 0}

    def day(self) -> str:
        return "offline"

    def all(self) -> dict:
        return {}
