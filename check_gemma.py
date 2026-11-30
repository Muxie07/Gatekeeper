"""Find a free Gemma model that answers right now (free requests only; never prints the key).
Lists the Gemma models your key can use, then tries each with the game's 16-token limit,
retrying on 503 'high demand'.   Run:  python check_gemma.py"""
import sys, os, json, time, urllib.request, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gk.dotenv import load_dotenv
from gk.env import ACTIONS
load_dotenv()
KEY = os.environ.get("GEMINI_API_KEY", "")
BASE = "https://generativelanguage.googleapis.com/v1beta/"
sysmsg = "You play a crafting game. Reply with exactly one action from: " + ", ".join(ACTIONS) + "."
prompt = "Goal: craft a sword. Inventory: {}. Nearest tree with wood: 3 steps away. Which action?"
H = {"Content-Type": "application/json", "x-goog-api-key": KEY}

def get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers=H), timeout=30) as r:
        return json.load(r)

def call(model, gen, system=True, tries=3):
    body = {"contents": [{"parts": [{"text": prompt}]}], "generationConfig": {"temperature": 0, **gen}}
    if system:
        body["systemInstruction"] = {"parts": [{"text": sysmsg}]}
    for i in range(tries):
        req = urllib.request.Request(BASE + f"models/{model}:generateContent", data=json.dumps(body).encode(), headers=H)
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                d = json.load(r)
            c = (d.get("candidates") or [{}])[0]
            parts = (c.get("content") or {}).get("parts", [])
            kinds = [("thought" if p.get("thought") else "text") + f"({len(p.get('text',''))})" for p in parts]
            txt = "".join(p.get("text", "") for p in parts if not p.get("thought")).strip()
            return f"finish={c.get('finishReason')} usage={d.get('usageMetadata')} parts={kinds} text={txt[:40]!r}"
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")
            if e.code == 503 and i < tries - 1:
                time.sleep(20); continue
            return f"HTTP {e.code} {json.loads(msg)['error'].get('status','') if msg.startswith('{') else msg[:80]}"
        except Exception as e:
            return f"{type(e).__name__}: {e}"

try:
    names = [m["name"].split("/")[-1] for m in get(BASE + "models?pageSize=200").get("models", []) if "gemma" in m["name"].lower()]
except Exception as e:
    names = []; print("could not list models:", e)
print("Gemma models your key can use:", names)
for m in names:
    if "generateContent" not in json.dumps([x for x in get(BASE + "models/" + m).get("supportedGenerationMethods", [])]):
        continue
    print(f"\n{m}")
    print("  16 tokens:                ", call(m, {"maxOutputTokens": 16}))
    print("  16 tokens, thinking off:  ", call(m, {"maxOutputTokens": 16, "thinkingConfig": {"thinkingBudget": 0}}))
    print("  512 tokens:               ", call(m, {"maxOutputTokens": 512}))
