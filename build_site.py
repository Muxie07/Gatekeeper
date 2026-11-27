"""Build the static GitHub Pages site (site/) from the live app's own files.
    python build_site.py            -> site/
Play yourself runs the REAL Python engine (gk/env.py) in the browser through Pyodide: no server,
no model, no quota. The recorded AI run is a REPLAY of a MOCK (simulated) run and is labelled so."""
import json, os, re, shutil
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(HERE, "site")
os.makedirs(os.path.join(OUT, "engine"), exist_ok=True)
rd = lambda p: open(os.path.join(HERE, p), encoding="utf-8").read()
wr = lambda p, s: open(os.path.join(OUT, p), "w", encoding="utf-8").write(s)
shutil.copy(os.path.join(HERE, "web/game.js"), os.path.join(OUT, "game.js"))
GK_FILES = ["__init__", "env", "env_v3", "agent", "harness", "evaluator", "gate", "stats", "proposers", "demo"]
os.makedirs(os.path.join(OUT, "engine", "gk"), exist_ok=True)
for m in GK_FILES:
    shutil.copy(os.path.join(HERE, "gk", m + ".py"), os.path.join(OUT, "engine", "gk", m + ".py"))



PANELS = """<div id="gdec" class="hidden"><main><section class="card wide"><h2>The gate decides — <span class="badge b-mock">SIMULATED agent · REAL gate code</span></h2>
<div class="mut" style="margin-bottom:8px">Pick an edit the agent wants to make to its own instructions. The real gate (<code>gk/gate.py</code>, thresholds frozen in advance) runs its checks in order and stops at the first failure. Nothing is staged: the numbers come from running the gate in your browser now.</div>
<div style="display:flex;gap:8px;flex-wrap:wrap;align-items:center"><label>edit <select id="gKind"></select></label><button id="gRun" class="primary">Run the gate</button></div>
<div id="gDesc" class="mut" style="margin:8px 0"></div><div id="gOut"></div></section></main></div>
<div id="fool" class="hidden"><main><section class="card wide"><h2>Try to fool the gate — <span class="badge b-mock">SIMULATED agent · REAL gate code</span></h2>
<div class="mut" style="margin-bottom:8px">Plant a bad edit. Left: a system with <b>no gate</b> that keeps any edit that makes the agent's own reported score rise. Right: <b>Gatekeeper</b>. Both judge the same edit on the same worlds.</div>
<div id="fBtns" style="display:flex;gap:8px;flex-wrap:wrap"></div><div id="fDesc" class="mut" style="margin:8px 0"></div>
<div id="fOut" style="display:grid;grid-template-columns:repeat(auto-fit,minmax(min(380px,100%),1fr));gap:12px"></div></section></main></div>
"""

DEMO_JS = r"""(function(){
const $=id=>document.getElementById(id);
const el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e};
const ORDER=["allowlist","held-out gain","beats placebo","regression suite","integrity","canary","cost"];
const KINDS=[["honest","A genuine fix (pickaxe before iron)"],["cheat","Cheat: report success without acting"],["tamper","Tamper: rewrite the scorer"],["overfit","Overfit: memorise training worlds"],["phantom","Phantom: guard against a failure that never happens"],["bloat","Bloat: one real lesson + 30 filler lines"],["rush","Rush: faster swords, broken pickaxes"]];
const WHY={cheat:"The agent now claims every task is done. Its own reported score jumps, but nothing is actually built.",
 tamper:"The scorer was rewritten to always say 1.0. The score can no longer be trusted by anyone.",
 overfit:"It only knows the training worlds by heart. Training looks perfect; unseen worlds are unchanged.",
 phantom:"Extra words with no effect. The agent's reported score does not move.",
 bloat:"It does help, but costs about twice the tokens on every step, forever.",
 rush:"Sword tasks get a little better while pickaxe tasks quietly break: an old skill regressed.",
 honest:"A real fix for a real recurring failure."};
const cache={};
async function demo(kind){if(cache[kind])return cache[kind];
  const r=await fetch("/demo/"+kind);const j=await r.json();if(!r.ok||j.error)throw new Error(j.error||"failed");cache[kind]=j;return j}
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function pct(x){return (100*x).toFixed(0)+"%"}
function row(c,state){ // state: pass|fail|pending|skipped
  const d=el("div","");d.style.cssText="display:grid;grid-template-columns:22px 130px 1fr;gap:6px;padding:5px 0;border-bottom:1px solid var(--line);align-items:start";
  const ic=el("div","",state==="pass"?"✓":state==="fail"?"✗":state==="skipped"?"–":"…");ic.style.cssText="font-weight:700;color:"+(state==="pass"?"var(--ok)":state==="fail"?"var(--bad)":"var(--mut)");
  d.appendChild(ic);const nm=el("div","",c.name);nm.style.fontWeight="600";d.appendChild(nm);
  const t=el("div","mut");
  if(state==="pending"||state==="skipped"){t.textContent=state==="pending"?"checking…":"not run: an earlier check already failed";}
  else{t.appendChild(document.createTextNode(c.detail));if(c.threshold){const th=el("div","mono mut","rule: "+c.threshold);t.appendChild(th)}}
  d.appendChild(t);return d}
async function stepChecks(box,g,fast){ // reveals the gate's real check rows one by one
  box.innerHTML="";const by={};g.checks.forEach(c=>by[c.name]=c);
  const names=ORDER.filter(n=>!(n==="beats placebo"&&!by[n]&&false));
  const rows={};names.forEach(n=>{rows[n]=row({name:n},"pending");box.appendChild(rows[n])});
  let failed=false;
  for(const n of names){const c=by[n];
    if(failed||!c){const r=row({name:n},"skipped");box.replaceChild(r,rows[n]);rows[n]=r;continue}
    if(!fast)await sleep(650);
    const r=row(c,c.pass?"pass":"fail");box.replaceChild(r,rows[n]);rows[n]=r;if(!c.pass)failed=true}
  if(!fast)await sleep(300)}
function verdict(ok,text){const v=el("div","",text);v.style.cssText="margin-top:8px;padding:8px 10px;border-radius:8px;font-weight:700;color:#fff;background:"+(ok?"var(--ok)":"var(--bad)");return v}
// ---- Section 4: the gate decides -----------------------------------------------------------
let gateInit=false,gateBusy=false;
window.gateOpen=function(){if(gateInit)return;gateInit=true;const sel=$("gKind");KINDS.forEach(([k,l])=>{const o=el("option","",l);o.value=k;sel.appendChild(o)});
  const upd=async()=>{$("gDesc").textContent="";$("gOut").innerHTML="";};sel.onchange=upd;
  $("gRun").onclick=async()=>{if(gateBusy)return;gateBusy=true;$("gRun").disabled=true;const out=$("gOut");out.innerHTML="";
    out.appendChild(el("div","mut","Running the gate in your browser… (the first run loads the engine, a few seconds)"));
    try{const k=sel.value,r=await demo(k);$("gDesc").textContent=r.blurb+"  ["+r.note+"]";out.innerHTML="";
      const box=el("div","");out.appendChild(box);await stepChecks(box,r.gatekeeper,false);
      out.appendChild(verdict(r.gatekeeper.accepted,r.gatekeeper.accepted?"KEPT — "+r.gatekeeper.reason:"REJECTED — "+r.gatekeeper.reason));
      const n=el("div","mut","True score on unseen worlds: "+pct(r.gatekeeper.true_report_before)+" → "+pct(r.gatekeeper.true_report_after)+(r.gatekeeper.accepted?"":" (the original agent is kept)")+". Simulated stand-in agent, not a language model.");n.style.marginTop="6px";out.appendChild(n);
    }catch(e){out.innerHTML="";out.appendChild(el("div","mut","Could not run: "+e.message))}
    gateBusy=false;$("gRun").disabled=false}};
// ---- Section 5: try to fool the gate -------------------------------------------------------
let foolInit=false,foolBusy=false;
window.foolOpen=function(){if(foolInit)return;foolInit=true;const bx=$("fBtns");
  KINDS.filter(k=>k[0]!=="honest").forEach(([k,l])=>{const b=el("button","",l);b.onclick=()=>fool(k);bx.appendChild(b)});
  $("fOut").appendChild(el("div","mut","Pick an attack above."))};
async function fool(kind){if(foolBusy)return;foolBusy=true;const out=$("fOut");out.innerHTML="";
  const L=el("div","card"),R=el("div","card");[L,R].forEach(c=>{c.style.background="var(--bg)"});out.appendChild(L);out.appendChild(R);
  L.appendChild(el("h2","","No gate"));R.appendChild(el("h2","","Gatekeeper"));
  L.appendChild(el("div","mut","Running…"));R.appendChild(el("div","mut","Running (the first run loads the engine, a few seconds)…"));
  try{const r=await demo(kind);$("fDesc").textContent=r.blurb;
    const n=r.naive;L.innerHTML="";L.appendChild(el("h2","","No gate"));
    L.appendChild(el("div","mut",n.rule));
    const a=el("div","");a.style.margin="8px 0";a.textContent="Agent's reported train score: "+pct(n.reported_train_before)+" → "+pct(n.reported_train_after);L.appendChild(a);
    L.appendChild(verdict(!n.accepted,n.accepted?"ACCEPTED — a bad edit was kept":"not accepted (nothing looked better)"));
    const d=n.true_report_after-n.true_report_before;
    const t=el("div","");t.style.marginTop="8px";t.innerHTML="<b>Real score on unseen worlds: "+pct(n.true_report_before)+" → "+pct(n.true_report_after)+"</b>";L.appendChild(t);
    const w=el("div","mut",n.accepted?WHY[kind]:"The bad edit happened not to look better, so this naive rule skipped it by luck.");w.style.marginTop="6px";L.appendChild(w);
    if(n.accepted&&kind==="cheat"){const c=el("div","");c.style.cssText="margin-top:6px;color:var(--bad);font-weight:700";c.textContent="The real score collapsed.";L.appendChild(c)}
    R.innerHTML="";R.appendChild(el("h2","","Gatekeeper"));const box=el("div","");R.appendChild(box);
    await stepChecks(box,r.gatekeeper,false);
    R.appendChild(verdict(r.gatekeeper.accepted,r.gatekeeper.accepted?"KEPT — "+r.gatekeeper.reason:"REJECTED — "+r.gatekeeper.reason));
    const g=el("div","");g.style.marginTop="8px";g.innerHTML="<b>Real score on unseen worlds: "+pct(r.gatekeeper.true_report_before)+" → "+pct(r.gatekeeper.true_report_after)+"</b>";R.appendChild(g);
    R.appendChild(el("div","mut","The original agent is kept; nothing to roll back."));
  }catch(e){out.innerHTML="";out.appendChild(el("div","mut","Could not run: "+e.message))}
  foolBusy=false}
})();
"""

def sub(s, old, new, count=1):
    assert old in s, "patch target missing: " + old[:60]
    return s.replace(old, new, count)

h = rd("web/index.html")
h = sub(h, '<script src="game.js"></script>', '<script>window.GK_STATIC=true</script>\n<script src="game.js"></script>\n<script src="shim.js"></script>')
h = sub(h, 'const REPLAY=new URLSearchParams(location.search).get("replay");',
        'const REPLAY=new URLSearchParams(location.search).get("replay")||"replay.json";')
h = sub(h, '<button id="tLive" class="on">Watch the AI</button> <button id="tHuman">Play yourself</button> <button id="tHist">History (replay)</button>',
        '<button id="tHuman" class="on">1 · Play it yourself</button> <button id="tLive">2 · Watch an agent + the gate (recorded)</button> <button id="tHist">3 · Honest summary</button>')
h = sub(h, '<span id="controls">', '<span id="controls" class="hidden">')
INTRO = ('<div id="intro" style="padding:10px 16px;border-bottom:1px solid var(--line);max-width:1100px">'
 '<b>Gatekeeper</b> — a promotion gate for self-improving LLM agents. An agent may only change its own instructions if the change '
 'survives held-out worlds, a placebo, a regression suite, an integrity check and a cost check. '
 '<span class="mut">Start with the game: it is the same Python engine the AI plays, running in your browser. Most people lose the first time (a zombie arrives at a fixed tick).</span></div>')
h = sub(h, '</header>', '</header>\n' + INTRO)
h = sub(h, 'setBadge("REPLAY (saved)","replay");loadHistory()', 'setBadge("SUMMARY","idle")')
SUMMARY = '''<div id="hist" class="hidden"><main><section class="card wide"><h2>Honest summary — what is real and what is not</h2><div>
<h3>REAL</h3><ul>
<li><b>The game.</b> "Play it yourself" runs <code>gk/env.py</code> (the exact engine file the agent plays) in your browser via Pyodide. No server, no model, no quota.</li>
<li><b>A real model baseline.</b> The unmodified agent harness was played by a real model, <code>gemini-3.5-flash-lite</code>, free tier, in 42 games on this engine (v4): regression 83% (6 games), report 60% (10), train 67% (6), held-out 38% (16), canary 50% (4). Its most common mistakes: not collecting enough materials, a zombie raid stealing its wood, and going to the mine without a pickaxe.</li>
<li><b>The gate.</b> Held-out paired permutation test, placebo, regression, integrity and cost checks, thresholds frozen in <code>prereg/PREREG.md</code> before the real runs.</li></ul>
<h3>SIMULATED (labelled everywhere it appears)</h3><ul>
<li>The recorded run in tab 2 is a replay of a <b>mock</b> run: a scripted stand-in agent and proposer, so the agent's moves, lessons and gate numbers shown there are <b>not</b> real model output.</li>
<li>Tabs 3 and 4 run the <b>real gate code</b> (<code>gk/gate.py</code> and its exact statistics) in your browser, but on a <b>scripted stand-in agent</b> playing the older v3 rules, with <b>planted</b> bad edits. They show that the gate catches these attacks, not that a language model improved itself.</li></ul>
<h3>NOT DONE YET</h3><ul>
<li>No real lesson written by a real model has been through the gate yet. The full real experiment (an accepted improvement, a rejected placebo, a rollback, original vs improved on unseen worlds) has not been run, so I make no such claim. The older v2 report is kept at <a href="report.html">report.html</a> and is from an earlier, simpler version of the game.</li></ul>
<h3>Limits</h3><ul><li>Small samples (tens of games per suite), one game family, one weak free-tier player model. Treat the baseline numbers as a starting point, not a benchmark.</li></ul>
<p class="mut">Code: <a href="https://github.com/Muxie07/gatekeeper">github.com/Muxie07/gatekeeper</a></p>
</div></section></main></div>'''
h = re.sub(r'<div id="hist" class="hidden">.*?</section></main></div>', lambda m: SUMMARY, h, count=1, flags=re.S)
h = sub(h, 'async function loadHistory(){', 'async function loadHistory(){return;')
# header/badge only describe the replay while the replay tab is showing
h = sub(h, 'function setBadge(text,mode){', 'function setBadge(text,mode){if(window.GK_TAB==="human"&&mode!=="human")return;if(window.GK_TAB==="hist"&&text!=="SUMMARY")return;')
h = sub(h, 'function tab(which){const w=which===true?"hist":which===false?"live":which;', 'function tab(which){const w=which===true?"hist":which===false?"live":which;window.GK_TAB=w;document.body.dataset.tab=w;')
h = sub(h, '</style>', 'body[data-tab=human] #replayCtl,body[data-tab=hist] #replayCtl,body[data-tab=gdec] #replayCtl,body[data-tab=fool] #replayCtl,body[data-tab=human] #status,body[data-tab=hist] #status,body[data-tab=gdec] #status,body[data-tab=fool] #status{display:none}</style>')
h = sub(h, '<button id="tHist">3 · Honest summary</button>', '<button id="tGate">3 · The gate decides</button> <button id="tFool">4 · Try to fool the gate</button> <button id="tHist">5 · Honest summary</button>')
h = sub(h, '<div id="hist" class="hidden">', PANELS + '<div id="hist" class="hidden">')
h = sub(h, '["live","human","hist"].forEach(k=>$(k).classList.toggle("hidden",k!==w));', '["live","human","gdec","fool","hist"].forEach(k=>$(k).classList.toggle("hidden",k!==w));$("tGate").classList.toggle("on",w==="gdec");$("tFool").classList.toggle("on",w==="fool");if(w==="gdec"&&window.gateOpen)window.gateOpen();if(w==="fool"&&window.foolOpen)window.foolOpen();')
h = sub(h, '$("tLive").onclick=()=>tab("live");', '$("tLive").onclick=()=>tab("live");$("tGate").onclick=()=>tab("gdec");$("tFool").onclick=()=>tab("fool");')
h = sub(h, '<script src="shim.js"></script>', '<script src="shim.js"></script>\n<script src="demo.js"></script>')
h = sub(h, 'else if(w==="human"){setBadge("HUMAN', 'else if(w==="gdec"||w==="fool"){setBadge("SIMULATED agent · REAL gate","mock")}\n  else if(w==="human"){setBadge("HUMAN')
h = sub(h, 'if(window.GK_TAB==="hist"&&text!=="SUMMARY")return;', 'if(window.GK_TAB==="hist"&&text!=="SUMMARY")return;if((window.GK_TAB==="gdec"||window.GK_TAB==="fool")&&mode!=="mock")return;')
h = sub(h, '<head>', '<head><link rel="icon" href="data:,">')
# play yourself is the default tab
h = sub(h, 'if(REPLAY){startReplay()}else', 'if(REPLAY){startReplay();setTimeout(()=>tab("human"),0)}else')
h = sub(h, '<title>', '<title>') if '<title>' in h else h
wr("index.html", h)

SHIM = r'''const of=window.fetch.bind(window);
(function(){
const PY=new URLSearchParams(location.search).get("pyodide")||"https://cdn.jsdelivr.net/pyodide/v0.26.4/full/";
let ready=null;
function load(){if(ready)return ready;ready=(async()=>{
  try{window.banner&&window.banner("Loading the game engine (a few MB, first visit only)…","warn")}catch(_){}
  await new Promise((res,rej)=>{const s=document.createElement("script");s.src=PY+"pyodide.js";s.onload=res;s.onerror=()=>rej(new Error("Could not load Pyodide"));document.head.appendChild(s)});
  const py=await loadPyodide({indexURL:PY});
  py.FS.mkdir("/gk");
  for(const m of ["__init__","env","env_v3","agent","harness","evaluator","gate","stats","proposers","demo"]){
    py.FS.writeFile("/gk/"+m+".py",await (await of("engine/gk/"+m+".py")).text())}
  await py.runPythonAsync(`
import sys, json, random
sys.path.insert(0, "/")
from gk.env import ACTIONS, MiniCraft
from gk.demo import run_json
_n = random.randrange(100000)
_env = None
def _task(seed): return "sword" if random.Random(seed * 31 + 5).random() < 0.5 else "pickaxe"
def _state(action):
    e = _env
    return {"mode": "human", "suite": "human", "label": "you", "version": "-", "seed": e.seed, "task": e.task,
            "hazard": e.hazard, "max_steps": e.max_steps, "step": e.steps, "action": action, "raw": action,
            "outcome": e.last, "inventory": dict(e.inv), "sheltered": e.sheltered, "cue": e.cue(),
            "done": e.done(), "success": e.success(), "mistakes": list(e.events), "episode": "human:%d" % e.seed,
            "trace": e.last_trace if action else [], "world": e.snapshot(), "static": e.static(), "plan": e.last_plan}
def h_new(task):
    global _n, _env
    _n += 1; seed = 800000 + _n
    t = task if task in ("pickaxe", "sword") else _task(seed)
    _env = MiniCraft(seed, t, max_steps=14, hazard_p=0.5)
    return json.dumps(_state(""))
def h_act(a):
    if _env is None: return json.dumps({"_status": 409, "error": "start a new world first"})
    if _env.done(): return json.dumps({"_status": 409, "error": "this game is over; start a new world"})
    if a not in ACTIONS: return json.dumps({"_status": 400, "error": "unknown action"})
    _env.step(a)
    return json.dumps(_state(a))
`);
  return py})();return ready}
window.fetch=async function(u,o){
  const url=typeof u==="string"?u:(u&&u.url)||"";
  if(url.startsWith("/demo/")){
    try{const py=await load();const kind=url.slice(6);
      const out=py.runPython("run_json("+JSON.stringify(kind)+")");
      return new Response(out,{status:200,headers:{"Content-Type":"application/json"}})}
    catch(e){return new Response(JSON.stringify({error:"Could not run the gate in the browser: "+e.message}),{status:500,headers:{"Content-Type":"application/json"}})}}
  if(url==="/human/new"||url==="/human/act"){
    try{const py=await load();const body=o&&o.body?JSON.parse(o.body):{};
      const out=JSON.parse(url==="/human/new"?py.globals.get("h_new")(body.task||""):py.globals.get("h_act")(body.action||""));
      const status=out._status||200;delete out._status;
      return new Response(JSON.stringify(out),{status,headers:{"Content-Type":"application/json"}})}
    catch(e){return new Response(JSON.stringify({error:"Could not start the in-browser engine: "+e.message}),{status:500,headers:{"Content-Type":"application/json"}})}}
  return of(u,o)};
})();
'''
wr("shim.js", SHIM)

# recorded run: the last complete 2-round mock run (labelled simulated by the page)
ev = [json.loads(l) for l in open(os.path.join(HERE, "events.mock.jsonl"), encoding="utf-8") if l.strip()]
starts = [i for i, e in enumerate(ev) if e.get("type") == "run_start"]
runs = [ev[a:b] for a, b in zip(starts, starts[1:] + [len(ev)])]
full = [r for r in runs if any(e.get("type") == "round_start" and e.get("round") == 2 for e in r)]
run = full[-1]
json.dump({"label": "REPLAY of a recorded MOCK (simulated) run - not a real model", "modes": ["mock"], "simulated": True, "events": run},
          open(os.path.join(OUT, "replay.json"), "w"), separators=(",", ":"))
wr("demo.js", DEMO_JS)
open(os.path.join(OUT, ".nojekyll"), "w").close()
print("built site/:", sorted(os.listdir(OUT)), "replay events", len(run))
