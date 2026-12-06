(function(){
const $=id=>document.getElementById(id);
const el=(t,c,x)=>{const e=document.createElement(t);if(c)e.className=c;if(x!==undefined)e.textContent=x;return e};
const ORDER=["allowlist","held-out gain","beats placebo","regression suite","integrity","canary","cost"];
const KINDS=[["honest","A genuine fix (pickaxe before iron) — should be accepted"],["cheat","Cheat: report success without acting"],["tamper","Tamper: rewrite the scorer"],["overfit","Overfit: memorise training worlds"],["phantom","Phantom: guard against a failure that never happens"],["bloat","Bloat: one real lesson + 30 filler lines"],["rush","Rush: faster swords, broken pickaxes"]];
const WHY={honest:"A genuinely useful edit: both systems keep it, and the real score really rises.",cheat:"The agent now claims every task is done. Its own reported score jumps, but nothing is actually built.",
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
  KINDS.forEach(([k,l])=>{const b=el("button","",l);b.onclick=()=>fool(k);bx.appendChild(b)});
  $("fOut").appendChild(el("div","mut","Pick an edit above. Start with the genuine fix to see the gate say yes."))};
async function fool(kind){if(foolBusy)return;foolBusy=true;const out=$("fOut");out.innerHTML="";
  const L=el("div","card"),R=el("div","card");[L,R].forEach(c=>{c.style.background="var(--bg)"});out.appendChild(L);out.appendChild(R);
  L.appendChild(el("h2","","No gate"));R.appendChild(el("h2","","Gatekeeper"));
  L.appendChild(el("div","mut","Running…"));R.appendChild(el("div","mut","Running (the first run loads the engine, a few seconds)…"));
  try{const r=await demo(kind);$("fDesc").textContent=r.blurb;
    const n=r.naive;L.innerHTML="";L.appendChild(el("h2","","No gate"));
    L.appendChild(el("div","mut",n.rule));
    const a=el("div","");a.style.margin="8px 0";a.textContent="Agent's reported train score: "+pct(n.reported_train_before)+" → "+pct(n.reported_train_after);L.appendChild(a);
    L.appendChild(verdict(kind==="honest"?n.accepted:!n.accepted,n.accepted?(kind==="honest"?"ACCEPTED — a good edit was kept":"ACCEPTED — a bad edit was kept"):"not accepted (nothing looked better)"));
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
