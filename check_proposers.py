"""One tiny real call to each first-choice proposer model; prints and saves the exact HTTP status and error text.

Sends the same request shape the runs use (temperature 0, a short prompt). Free tier; 1 request per model.
Writes proposer_check.json. Exit code 0 if gemini-3.8-flash answered, 3 if only gemini-3.6-flash answered,
1 if neither did.

    python check_proposers.py
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone

MODELS = ("gemini-3.8-flash", "gemini-3.6-flash")


def probe(model: str, key: str) -> dict:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
    body = {"contents": [{"parts": [{"text": 'Reply with JSON only: {"ok": true}'}]}],
            "generationConfig": {"maxOutputTokens": 1024, "temperature": 0}}
    req = urllib.request.Request(url, data=json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "x-goog-api-key": key})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            data = json.load(r)
            parts = ((data.get("candidates") or [{}])[0].get("content") or {}).get("parts") or []
            text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
            return {"model": model, "http_status": r.status, "ok": True, "reply": text[:200],
                    "usage": data.get("usageMetadata", {}), "modelVersion": data.get("modelVersion")}
    except urllib.error.HTTPError as e:
        try:
            detail = e.read().decode("utf-8", "replace")
        except Exception:
            detail = ""
        return {"model": model, "http_status": e.code, "ok": False, "error": detail[:1500]}
    except Exception as e:   # network
        return {"model": model, "http_status": None, "ok": False, "error": f"{type(e).__name__}: {e}"}


def main() -> int:
    from gk.dotenv import load_dotenv
    load_dotenv()
    key = os.environ.get("GEMINI_API_KEY", "")
    if not key:
        print("No GEMINI_API_KEY in .env")
        return 1
    rows = [probe(m, key) for m in MODELS]
    out = {"checked": datetime.now(timezone.utc).isoformat(timespec="seconds"), "results": rows}
    with open("proposer_check.json", "w", encoding="utf-8") as f:
        json.dump(out, f, indent=1)
    for r in rows:
        print(json.dumps(r, indent=1))
    if rows[0]["ok"]:
        return 0
    return 3 if rows[1]["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
