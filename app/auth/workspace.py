"""Authenticated Argentai Command Centre workspace page."""

from fastapi.responses import HTMLResponse
from fastapi import APIRouter

router = APIRouter(tags=["Workspace"])

_WORKSPACE_PAGE = r"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="theme-color" content="#08111d">
<title>Argentai | Command Centre</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link href="https://fonts.googleapis.com/css2?family=DM+Mono:wght@400;500&family=Manrope:wght@400;500;600;700;800&display=swap" rel="stylesheet">
<style>
:root{color-scheme:dark;font-family:Manrope,system-ui,sans-serif;background:#08111d;color:#edf4ff;--muted:#91a2ba;--line:rgba(160,185,220,.16);--glass:rgba(15,28,45,.78);--cyan:#79e5df;--blue:#86b7ff}
*{box-sizing:border-box}body{margin:0;min-height:100vh;background:radial-gradient(ellipse at 12% 0%,rgba(34,105,139,.2),transparent 40%),radial-gradient(ellipse at 90% 90%,rgba(39,75,130,.18),transparent 42%),#08111d}
button{font:inherit;cursor:pointer}.app{min-height:100vh;display:grid;grid-template-columns:248px minmax(0,1fr)}
.sidebar{padding:24px 16px;border-right:1px solid var(--line);background:rgba(5,12,22,.72);display:flex;flex-direction:column;gap:26px}
.brand{display:flex;align-items:center;gap:12px;padding:5px 9px}.brand-mark{width:36px;height:36px;border:1px solid rgba(121,229,223,.55);border-radius:11px;display:grid;place-items:center;color:var(--cyan);font-weight:800}.brand-name{font-size:13px;font-weight:800;letter-spacing:.18em}
.eyebrow{font:10px "DM Mono",monospace;letter-spacing:.16em;text-transform:uppercase;color:var(--cyan)}
.nav{display:grid;gap:6px}.nav button{border:1px solid transparent;background:transparent;color:#aab9ce;text-align:left;border-radius:10px;padding:12px 13px;font-size:12px}.nav button.active,.nav button:hover{background:rgba(121,229,223,.09);border-color:rgba(121,229,223,.2);color:#f1f7ff}
.sidebar-foot{margin-top:auto;border-top:1px solid var(--line);padding:17px 8px 4px;color:var(--muted);font-size:11px;line-height:1.8}
main{min-width:0;padding:26px clamp(16px,3vw,42px) 42px}.topbar{display:flex;justify-content:space-between;align-items:center;gap:16px;margin-bottom:28px}.topbar h1{margin:5px 0 0;font-size:clamp(22px,3vw,32px);letter-spacing:-.045em}.top-actions{display:flex;align-items:center;gap:10px}.pill{border:1px solid var(--line);border-radius:99px;padding:8px 12px;color:#c2d0e2;font:10px "DM Mono",monospace}.signout{border:1px solid var(--line);border-radius:9px;background:rgba(255,255,255,.04);color:#dce7f5;padding:9px 12px;font-size:11px}
.panel{border:1px solid var(--line);border-radius:16px;background:var(--glass);box-shadow:0 18px 48px rgba(0,0,0,.18);padding:19px;min-width:0}.grid{display:grid;grid-template-columns:repeat(12,minmax(0,1fr));gap:14px}.span-3{grid-column:span 3}.span-4{grid-column:span 4}.span-5{grid-column:span 5}.span-7{grid-column:span 7}.span-8{grid-column:span 8}.span-12{grid-column:span 12}
.metric-label{font:10px "DM Mono",monospace;color:var(--muted);letter-spacing:.08em;text-transform:uppercase}.metric{font-size:25px;font-weight:700;margin:10px 0 4px;letter-spacing:-.04em}.sub{font-size:11px;color:var(--muted)}.panel-head{display:flex;justify-content:space-between;align-items:center;gap:12px;margin-bottom:16px}.panel h2{font-size:14px;margin:0}.section{display:none}.section.active{display:block}.empty{padding:24px 12px;text-align:center;color:var(--muted);font-size:12px;line-height:1.8}.rows{display:grid;gap:9px}.item{border:1px solid var(--line);border-radius:11px;padding:13px;display:flex;justify-content:space-between;align-items:flex-start;gap:14px}.item strong{font-size:12px}.item p{margin:5px 0 0;color:var(--muted);font-size:11px;line-height:1.6}.actions{display:flex;gap:7px;flex-wrap:wrap}.action{border:1px solid var(--line);background:rgba(255,255,255,.05);color:#eaf2ff;border-radius:8px;padding:8px 10px;font-size:10px}.action.primary{background:linear-gradient(100deg,var(--cyan),var(--blue));border:0;color:#071321;font-weight:800}.action.danger{border-color:rgba(255,125,125,.35);color:#ffb4b4}.notice{color:var(--muted);font-size:11px;line-height:1.8}.status-dot{display:inline-block;width:7px;height:7px;border-radius:50%;background:#7de1bd;margin-right:7px}.chatbox{min-height:300px;display:flex;flex-direction:column}.chat-log{flex:1;display:grid;place-items:center;color:var(--muted);font-size:12px;text-align:center;padding:24px}.chat-compose{display:flex;gap:8px}.chat-compose input{flex:1;min-width:0;background:rgba(0,0,0,.2);border:1px solid var(--line);border-radius:9px;padding:12px;color:#fff}.chat-compose button{border:0;border-radius:9px;padding:0 15px;background:#34465f;color:#9eacc0}.hidden{display:none!important}#feedback{font-size:11px;color:var(--cyan);min-height:20px;margin:10px 0}
@media(max-width:900px){.app{grid-template-columns:1fr}.sidebar{position:sticky;top:0;z-index:5;padding:10px 12px;border-right:0;border-bottom:1px solid var(--line);gap:8px}.brand{padding:3px 6px}.nav{display:flex;overflow:auto;gap:5px}.nav button{white-space:nowrap;padding:9px 11px}.sidebar-foot{display:none}main{padding-top:18px}.span-3,.span-4,.span-5,.span-7,.span-8{grid-column:span 6}}
@media(max-width:560px){.topbar{align-items:flex-start}.top-actions{flex-direction:column;align-items:flex-end}.span-3,.span-4,.span-5,.span-7,.span-8,.span-12{grid-column:span 12}.panel{padding:15px}.metric{font-size:22px}}
@media(prefers-reduced-motion:reduce){*{scroll-behavior:auto!important;transition:none!important}}
</style>
</head>
<body>
<div class="app">
<aside class="sidebar">
  <div class="brand"><div class="brand-mark">A</div><div><div class="brand-name">ARGENTAI</div><div class="eyebrow">Command Centre</div></div></div>
  <nav class="nav" aria-label="Main navigation">
    <button class="active" data-view="overview">Overview</button>
    <button data-view="intelligence">Market Intelligence</button>
    <button data-view="strategies">Strategies</button>
    <button data-view="approvals">Trade Proposals</button>
    <button data-view="brokerage">Brokerage & Accounts</button>
    <button data-view="journal">Journal</button>
    <button data-view="goals">Goals & Performance</button>
    <button data-view="system">System Status</button>
    <button data-view="chat">Argentai Chat</button>
  </nav>
  <div class="sidebar-foot">EVIDENCE FIRST<br>NO-TRADE IS ALWAYS AN OPTION<br><br>Human approval required · No automatic execution</div>
</aside>
<main>
  <header class="topbar"><div><div class="eyebrow">Supervised trading intelligence</div><h1 id="page-title">Command Centre</h1></div><div class="top-actions"><span class="pill">DEMO FIRST</span><button class="signout" id="signout">Sign out</button></div></header>
  <p id="feedback" role="status" aria-live="polite"></p>
  <section class="section active" id="view-overview">
    <div class="grid">
      <article class="panel span-3"><div class="metric-label">Platform</div><div class="metric" id="metric-platform">Checking…</div><div class="sub">Backend status</div></article>
      <article class="panel span-3"><div class="metric-label">Pending reviews</div><div class="metric" id="metric-approvals">—</div><div class="sub">Human decisions required</div></article>
      <article class="panel span-3"><div class="metric-label">Journal trades</div><div class="metric" id="metric-trades">—</div><div class="sub">Recorded activity</div></article>
      <article class="panel span-3"><div class="metric-label">Execution</div><div class="metric">Disabled</div><div class="sub">No orders can be sent here</div></article>
      <article class="panel span-7"><div class="panel-head"><h2>Pending trade proposals</h2><button class="action" data-jump="approvals">View all</button></div><div id="overview-approvals" class="rows"><div class="empty">Loading proposals…</div></div></article>
      <article class="panel span-5"><div class="panel-head"><h2>System snapshot</h2><button class="action" data-jump="system">Details</button></div><div id="overview-system" class="notice">Checking backend…</div></article>
      <article class="panel span-12"><div class="panel-head"><h2>Argentai conversation</h2><span class="eyebrow">Assistant interface</span></div><div class="chatbox"><div class="chat-log">The chat interface is reserved here. The current backend does not yet expose a conversational AI endpoint, so messages are not sent or simulated.</div><div class="chat-compose"><input disabled placeholder="Chat will be enabled when the assistant API is connected"><button disabled>Send</button></div></div></article>
    </div>
  </section>
  <section class="section" id="view-intelligence"><div class="panel"><div class="panel-head"><h2>Market Intelligence</h2></div><p class="notice">Live market-data collection is not triggered by opening this page. Daily reference rates are clearly labelled and are not executable prices.</p><div id="rates" class="rows"><div class="empty">Loading reference-rate data…</div></div></div></section>
  <section class="section" id="view-strategies"><div class="panel"><h2>Strategy engines</h2><div class="empty">Strategy analysis requires an explicit instrument, timeframe, provider and risk policy. No analysis is launched automatically from this dashboard.</div></div></section>
  <section class="section" id="view-approvals"><div class="panel"><div class="panel-head"><h2>Trade proposals awaiting review</h2><button class="action" id="refresh-approvals">Refresh</button></div><div id="all-approvals" class="rows"><div class="empty">Loading…</div></div><p class="notice">Approve/reject records your review only. It does not create a trade, submit an order, or enable execution.</p></div></section>
  <section class="section" id="view-brokerage"><div class="panel"><h2>Brokerage & Accounts</h2><div class="empty">No broker account connection is currently exposed by the backend. No broker credentials are requested or stored by this page.</div></div></section>
  <section class="section" id="view-journal"><div class="panel"><div class="panel-head"><h2>Trade Journal</h2><button class="action" id="refresh-journal">Refresh</button></div><div id="trades" class="rows"><div class="empty">Loading…</div></div></div></section>
  <section class="section" id="view-goals"><div class="grid"><article class="panel span-12"><div class="panel-head"><h2>Income goals</h2></div><div id="goals" class="rows"><div class="empty">Loading…</div></div></article><article class="panel span-12"><div class="panel-head"><h2>Performance</h2></div><div id="performance" class="notice">Loading…</div></article></div></section>
  <section class="section" id="view-system"><div class="panel"><div class="panel-head"><h2>System Status</h2><button class="action" id="refresh-status">Refresh</button></div><pre id="status-json" class="notice" style="white-space:pre-wrap;overflow-wrap:anywhere">Loading…</pre></div></section>
  <section class="section" id="view-chat"><div class="panel"><h2>Argentai Chat</h2><div class="chatbox"><div class="chat-log">The interface is prepared, but a conversational AI endpoint is not yet implemented. This is intentionally disabled rather than pretending to answer.</div><div class="chat-compose"><input disabled placeholder="Assistant API connection pending"><button disabled>Send</button></div></div></div></section>
</main>
</div>
<script type="module">
import { createAuthClient } from "https://esm.sh/@neon/auth@0.9.0";
const auth = createAuthClient(__AUTH_BASE_URL__);
const $ = (id) => document.getElementById(id);
let token = "";
const feedback = (value) => { $("feedback").textContent = value || ""; };
async function api(path, options={}) {
  const response = await fetch(path,{...options,headers:{...(options.headers||{}),Authorization:"Bearer "+token,"Content-Type":"application/json"}});
  if(!response.ok){let detail="HTTP "+response.status;try{const body=await response.json();detail=body.detail||detail}catch{}throw new Error(detail)}
  return response.json();
}
function show(view){
  document.querySelectorAll(".section").forEach(x=>x.classList.toggle("active",x.id==="view-"+view));
  document.querySelectorAll(".nav button").forEach(x=>x.classList.toggle("active",x.dataset.view===view));
  const button=document.querySelector('[data-view="'+view+'"]');$("page-title").textContent=button?.textContent||"Command Centre";
}
document.querySelectorAll("[data-view]").forEach(b=>b.addEventListener("click",()=>show(b.dataset.view)));
document.querySelectorAll("[data-jump]").forEach(b=>b.addEventListener("click",()=>show(b.dataset.jump)));
function empty(target,message){$(target).innerHTML='<div class="empty"></div>';$(target).firstElementChild.textContent=message}
function safe(value){return String(value??"—").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]))}
function approvalCard(a){
  const node=document.createElement("div");node.className="item";
  const info=document.createElement("div");info.innerHTML="<strong>"+safe(a.action_type||a.requested_action||"Proposal")+"</strong><p>"+safe(a.request_reason||"No reason supplied")+" · "+safe(a.status)+"</p>";
  const actions=document.createElement("div");actions.className="actions";
  for(const [label,approve,cls] of [["Approve",true,"action primary"],["Reject",false,"action danger"]]){
    const btn=document.createElement("button");btn.className=cls;btn.textContent=label;btn.addEventListener("click",async()=>{
      if(!confirm(label+" this proposal? This records your review only; it will not execute a trade."))return;
      btn.disabled=true;try{await api("/api/v1/approvals/"+encodeURIComponent(a.id)+"/review",{method:"POST",body:JSON.stringify({approve,review_reason:"Reviewed in Argentai Command Centre"})});feedback("Review recorded. No trade was created and no order was submitted.");await loadApprovals()}catch(e){feedback("Review failed: "+e.message);btn.disabled=false}
    });actions.append(btn);
  }
  node.append(info,actions);return node;
}
async function loadStatus(){
  const s=await api("/api/v1/status");$("metric-platform").textContent="Online";$("overview-system").innerHTML='<span class="status-dot"></span>'+safe(s.architecture)+'<br>Authority: '+safe(s.trading_authority)+'<br>Live trading: disabled';
  $("status-json").textContent=JSON.stringify(s,null,2);return s;
}
async function loadApprovals(){
  try{const r=await api("/api/v1/approvals/pending");$("metric-approvals").textContent=String(r.count??r.approvals?.length??0);
    const targets=["overview-approvals","all-approvals"];for(const id of targets){$(id).replaceChildren();if(!r.approvals?.length){empty(id,"No pending proposals.");continue}r.approvals.forEach(a=>$(id).append(approvalCard(a)))}
  }catch(e){empty("overview-approvals","Could not load proposals: "+e.message);empty("all-approvals","Could not load proposals: "+e.message)}
}
async function loadJournal(){
  try{const [r,p]=await Promise.all([api("/api/v1/journal/trades"),api("/api/v1/journal/performance")]);const items=r.trades||[];$("metric-trades").textContent=String(items.length);$("trades").replaceChildren();if(!items.length)empty("trades","No journal trades recorded yet.");items.forEach(t=>{const n=document.createElement("div");n.className="item";n.innerHTML="<div><strong>"+safe(t.instrument)+" · "+safe(t.side)+"</strong><p>"+safe(t.strategy_name)+" · "+safe(t.environment)+" · "+safe(t.status)+"</p></div><strong>"+safe(t.realized_pnl??"—")+" "+safe(t.pnl_currency??"")+"</strong>";$("trades").append(n)});$("performance").textContent=JSON.stringify(p,null,2)}catch(e){empty("trades","Journal unavailable: "+e.message);$("performance").textContent="Performance unavailable: "+e.message}
}
async function loadGoals(){
  try{const r=await api("/api/v1/goals");const items=r.goals||[];$("goals").replaceChildren();if(!items.length)empty("goals","No income goals recorded.");items.forEach(g=>{const n=document.createElement("div");n.className="item";n.innerHTML="<div><strong>"+safe(g.period)+" · "+safe(g.environment)+"</strong><p>Target: "+safe(g.target_amount)+" "+safe(g.currency)+" · "+(g.is_active?"Active":"Inactive")+"</p></div>";$("goals").append(n)})}catch(e){empty("goals","Goals unavailable: "+e.message)}
}
async function loadRates(){
  try{const r=await fetch("/api/v1/market-data/reference-rates?base=EUR&quotes=USD,UGX").then(x=>x.json());$("rates").replaceChildren();(r.rates||[]).forEach(rate=>{const n=document.createElement("div");n.className="item";n.innerHTML="<div><strong>EUR / "+safe(rate.quote)+"</strong><p>"+safe(rate.rate_date)+" · "+safe(rate.provider)+" · Daily reference rate only</p></div><strong>"+safe(rate.rate)+"</strong>";$("rates").append(n)});if(!r.rates?.length)empty("rates","No reference rates returned.")}catch(e){empty("rates","Reference rates unavailable: "+e.message)}
}
try{
  const session=await auth.getSession();if(session?.error||!session?.data?.user)throw new Error("No active session");
  const issued=await auth.token();if(issued?.error||!issued?.data?.token)throw new Error("Could not obtain a session token");
  token=issued.data.token;await api("/api/v1/auth/me");feedback("Signed in and verified by Argentai.");
  await Promise.allSettled([loadStatus(),loadApprovals(),loadJournal(),loadGoals(),loadRates()]);
}catch(e){location.replace("/auth")}
$("refresh-approvals").addEventListener("click",loadApprovals);$("refresh-journal").addEventListener("click",loadJournal);$("refresh-status").addEventListener("click",loadStatus);
$("signout").addEventListener("click",async()=>{try{const r=await auth.signOut();if(r?.error)throw new Error(r.error.message)}catch(e){feedback("Sign out failed: "+e.message);return}location.replace("/auth")});
</script>
</body>
</html>"""


@router.get("/workspace", response_class=HTMLResponse, include_in_schema=False)
async def command_centre_page() -> HTMLResponse:
    """Serve the Command Centre shell; the browser verifies the Neon session."""
    from app.core.config import settings

    auth_url = settings.neon_auth_base_url.strip()
    if not auth_url:
        return HTMLResponse(
            content="Neon Auth is not configured for this environment.",
            status_code=503,
        )
    page = _WORKSPACE_PAGE.replace("__AUTH_BASE_URL__", __import__("json").dumps(auth_url))
    return HTMLResponse(content=page, headers={"Cache-Control": "no-store"})
