_AUTO_REFRESH = r"""function startSnapshotPolling(refresh){
  if(typeof window==="undefined"||typeof document.addEventListener!=="function")return;
  let pending=false;
  async function check(){if(document.hidden||pending)return;pending=true;try{await refresh()}catch(_error){}finally{pending=false}}
  window.setInterval(check,60000);
  document.addEventListener("visibilitychange",check);
}
"""

_TRANSPORT = r"""
let embeddedSnapshot=document.getElementById("snapshot"),snapshotTag=null;
async function getSnapshot(url,background){
  if(embeddedSnapshot?.dataset?.tag){
    const node=embeddedSnapshot;
    embeddedSnapshot=null;
    snapshotTag=node.dataset.tag;
    node.remove();
    return JSON.parse(node.textContent);
  }
  const state=document.getElementById("syncState");
  const control=document.getElementById(url.includes("breadth")?"refreshBtn":"runBtn");
  if(!background){
    clearTimeout(control.resetLabel);
    control.textContent="检查中…";
  }
  function report(message){
    state.textContent=message;
    if(!background){
      control.textContent=message;
      control.resetLabel=setTimeout(()=>{control.textContent="↻　检查更新"},2200);
    }
  }
  try{
    const headers=snapshotTag?{"If-None-Match":snapshotTag}:{};
    const response=await fetch(url,{headers,cache:"no-store",signal:AbortSignal.timeout(45000)});
    if(response.status===304){report("暂无更新");return null}
    if(!response.ok)throw new Error("快照暂不可用");
    const data=await response.json();
    snapshotTag=response.headers.get("ETag");
    report("已更新");
    return data;
  }catch(error){report("更新失败");throw error}
}
"""

_NAV = r"""
<style>
  :root {color-scheme:dark;--bg:#0b0f15;--panel:#131922;--line:#28323e;--muted:#9baabc;--text:#ecf1f8;
    --green:#57dac0;--red:#ff887f;--blue:#85bcff;--amber:#f6c478;--accent:#8be4ce}
  *,*::before,*::after {box-sizing:border-box}
  body {margin:0;background:var(--bg);color:var(--text);font:14px/1.55 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums}
  h1,h2,p {margin:0} h1 {font-size:23px;letter-spacing:-.03em} h2 {font-size:17px}
  a {color:inherit;text-decoration:none}
  .nav-bar {display:flex;align-items:center;gap:30px;border-bottom:1px solid var(--line);background:#10151d;padding:0 max(20px,calc((100% - 1220px)/2))}
  .brand {display:flex;align-items:center;gap:9px;font-size:19px;font-weight:750;letter-spacing:-.04em}
  .brand svg {color:var(--accent);width:32px}
  .nav-link {padding:17px 3px 15px;border-bottom:2px solid transparent;color:var(--muted);font-weight:550;font-size:14px}
  .nav-link:hover,.nav-link[aria-current] {color:var(--accent)} .nav-link[aria-current] {border-color:currentColor}
  .brand-caption {margin-left:auto;font:11px ui-monospace,monospace;color:var(--muted);letter-spacing:.08em}
  header,main {width:min(1220px,calc(100% - 40px));margin:auto}
  header {display:flex;justify-content:space-between;align-items:center;gap:12px;padding:22px 0 17px;border:none;background:none}
  .header-actions,.row,.phase-row,.section-head,.chart-key,.chart-top,.strategy-controls {display:flex;align-items:center;gap:12px}
  .section-head,.chart-top,.row {justify-content:space-between}
  .header-actions,.sub,.section-sub,.metric-note,.delta,.micro-label,.action-label,.label,.metric-label {color:var(--muted);font-size:12px;letter-spacing:0;text-transform:none;font-weight:500}
  button,#accountEquity {font:inherit;font-weight:550;font-size:13px;border:1px solid #354454;background:#192430;border-radius:8px;color:var(--text);padding:8px 13px}
  button,summary {cursor:pointer} button:hover:not(:disabled) {background:#233440}button:disabled {opacity:.55;cursor:wait}
  :focus-visible {outline:2px solid var(--accent);outline-offset:3px}
  main {display:grid;grid-template-columns:minmax(0,1fr);gap:16px;margin-bottom:32px}
  .hero,.section,.panel,.radar,.metrics {min-width:0;border:1px solid var(--line);border-radius:15px;overflow:hidden;background:var(--panel)}
  .hero {display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1.25fr);background:linear-gradient(112deg,#15282c,#121b25 50%,#121a24)}
  .action-panel,.hero-main {padding:24px 26px;display:flex;flex-direction:column;justify-content:center;align-items:flex-start}
  .action-label,.phase-row {display:flex;align-items:center;gap:10px;flex-wrap:wrap}
  #currentAction {font-size:34px;line-height:1.22;margin:12px 0 7px;letter-spacing:-.04em}
  #actionBasis,.radar p {font-size:13px;color:#bcc9d6;line-height:1.75}
  .phase-row {font-size:13px;margin-top:18px}
  .badge {display:inline-flex;align-items:center;padding:3px 9px;border-radius:6px;border:1px solid #3a4655;color:#bacbdb;background:#1a2531;font-size:11px;font-weight:600;white-space:nowrap}
  .badge.fresh {color:var(--green);background:#143630;border-color:#235548}
  .badge.stale,.badge.caution,#phaseBadge[data-watch="true"] {color:var(--amber);background:#372d20;border-color:#5c482d}
  .badge.unavailable,.badge.panic {color:var(--red);background:#3c2228;border-color:#6a3539}
  .positive {color:var(--green)} .negative {color:var(--red)}
  .preview {min-width:0;padding:18px 24px;border-left:1px solid var(--line);display:grid;align-content:center;gap:8px}
  .chart-top {font-size:13px;font-weight:600}.chart-key {font-size:11px}
  .preview svg {width:100%;display:block;max-height:150px;overflow:visible}
  .preview:hover .chart-top>span:first-child {color:var(--accent)}
  .metrics {display:grid;background:var(--line);gap:1px;grid-template-columns:repeat(4,minmax(0,1fr))}
  .metric {background:var(--panel);padding:16px 21px;border:none;border-radius:0}
  .metric-value,.metric .value {font-weight:650;font-size:28px;letter-spacing:-.03em;line-height:1.25;margin:3px 0}
  .metric-label,.metric .label {font-weight:600;color:#c7d2df;font-size:13px}
  .section-head {padding:18px 22px;flex-wrap:wrap}
  .strategy-controls {flex-wrap:wrap}.strategy-meta,.account-label {font-size:12px;color:#bdc9d6}
  #accountEquity {margin-left:8px;width:122px;background:#0d141e;padding:7px 10px}
  #accountEquity:invalid {border-color:var(--red)}
  #allocation {display:flex;gap:3px;margin:0 22px 17px;overflow:hidden;border-radius:4px}
  #allocation:empty {display:none}#allocation span {height:7px;min-width:0}
  #buyTargetMessage {padding:0 22px 20px;color:var(--muted)}
  .table-scroll {overflow-x: auto;-webkit-overflow-scrolling:touch}
  #buyTargetTable {width:100%;border-collapse:collapse;min-width:935px}
  #buyTargetTable th,#buyTargetTable td {white-space:nowrap;text-align:right;padding:12px 10px;border-top:1px solid #222d39;font-size:13px}
  #buyTargetTable th {background:#10161f;color:var(--muted);font-size:12px;font-weight:500}
  #buyTargetTable :is(th,td):nth-child(2) {text-align:left}
  #buyTargetTable :is(th,td):last-child {padding-right:22px}
  #buyTargetTable :is(th,td):first-child {width:50px;text-align:center}
  #buyTargetTable tr:hover {background:#192430}
  #buyTargetTable .symbol {font-size:14px;font-weight:700;letter-spacing:.02em}
  .symbol:before {content:"";display:inline-block;width:8px;height:8px;border-radius:2px;margin-right:10px;background:var(--stock)}
  .rank,#buyTargetTable td:nth-child(3),#buyTargetTable td:nth-child(4),#buyTargetTable td:nth-child(11) {color:var(--muted)}
  #buyTargetTable td:nth-child(5),#buyTargetTable td:nth-child(7) {font-weight:700}
  .below {display:grid;grid-template-columns:1fr 1fr;gap:16px}
  .radar {padding:18px 22px}.radar h2{margin:5px 0;font-size:15px}
  .radar details {margin-top:9px;color:var(--accent);font-size:12px}
  .radar p {overflow-wrap:anywhere}
  #breadthDashboard .hero {grid-template-columns:minmax(0,1fr) 300px}
  #breadthAction {font-size:18px;line-height:1.6;letter-spacing:0}
  #breadthDashboard .metrics {grid-template-columns:repeat(3,minmax(0,1fr))}
  .hero-side {padding:17px 22px}
  .hero-main {border:0}
  #showColumns {display:none}
  #actionBasis {text-wrap:pretty;max-width:31em}
  #syncState {color:var(--accent)}
  .header-actions button, #refreshBtn {min-width:102px}
  @media(max-width:640px){
    #showColumns {display:inline-flex;font-size:12px;padding:5px 8px}
    #buyTargetTable.expanded {min-width:935px}
    #buyTargetTable.expanded :is(td,th):nth-child(n) {display:table-cell;padding:10px}
  }
  .range-options button[aria-pressed="true"] {background:var(--accent);color:#08241f}
  .panel {overflow:visible}
  .foot {display:flex;justify-content:space-between;color:var(--muted);font-size:12px;gap:12px;flex-wrap:wrap}
  @media(max-width:900px){
    .hero {grid-template-columns:1fr 1fr}.section-head {gap:10px}.brand-caption {display:none}
    .preview,.action-panel,.hero-main {padding:17px}
    .metric {padding:13px}.metric-value {font-size:24px}
  }
  @media(max-width:720px){
    header,main {width:calc(100% - 24px)}main,.below {gap:12px}
    header {padding:16px 0 12px}h1 {font-size:19px}
    .nav-bar {padding:0 14px;gap:20px}.nav-link {font-size:13px;padding:14px 0}.brand {margin-right:auto}
    .header-actions {gap:6px}#dataTimestamp {font-size:10px}button {padding:7px 10px}
    .hero,#breadthDashboard .hero,.below {grid-template-columns:1fr}
    .hero-side {padding:12px;grid-template-columns:1fr 1fr}.hero-side .row {gap:4px}
    .preview {border-left:0;border-top:1px solid var(--line);padding:12px 16px}
    .preview svg {max-height:120px}.chart-top {font-size:12px}
    #currentAction {font-size:27px}.phase-row {margin-top:12px}
    .metrics {grid-template-columns:1fr 1fr}.metric .value {font-size:21px}
    #breadthDashboard .metric {padding:10px 8px;overflow-wrap:anywhere}
    .delta {font-size:10px}.metric-note,.metric .label {font-size:11px}
    .panel,.radar,.section-head {padding:15px}.strategy-controls {gap:8px;justify-content:space-between;width:100%}
    .strategy-meta {width:100%}#allocation {margin:0 15px 14px}
    .section-sub {font-size:11px}.table-scroll {border-radius:0}
  }
  @media (max-width:640px) {
    #buyTargetTable {min-width:100%}
    #buyTargetTable :is(td,th):not(:nth-child(2),:nth-child(5),:nth-child(6),:nth-child(7)) {display:none}
    #buyTargetTable :is(td,th):nth-child(2) {padding-left:12px}
    #buyTargetTable :is(td,th):nth-child(7) {padding-right:12px}
    #buyTargetTable th,#buyTargetTable td {padding:11px 5px;font-size:12px}
    #buyTargetTable .symbol {font-size:13px}.symbol:before {margin-right:5px}
    #dashboard .foot {font-size:11px}
  }
  @media(max-width:500px){
    header:has(#dataTimestamp) {position:relative;padding-bottom:30px}
    #dataTimestamp {position:absolute;bottom:8px;left:0;font-size:11px}
    .badge {padding:3px 6px}
  }
</style>
<nav class="nav-bar" aria-label="主导航">
  <a class="brand" href="/" aria-label="Market Vital Sign"><svg viewBox="0 0 34 28" fill="none" aria-hidden="true"><path d="M1 15h7l5-11 7 20 5-12h8" stroke="currentColor" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/></svg>MVS</a>
  <a class="nav-link" href="/">决策台</a>
  <a class="nav-link" href="/breadth">市场宽度</a>
  <span class="brand-caption">MARKET VITAL SIGN</span>
</nav>
"""

# ── HTML: signals page ────────────────────────────────────────────────────────
# Action-first signals dashboard.  Kept next to the breadth page so the
# display-only server can continue importing one dependency-free module.
SIGNALS_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 34 28'%3E%3Cpath d='M1 15h7l5-11 7 20 5-12h8' stroke='%2357dac0' stroke-width='3' fill='none'/%3E%3C/svg%3E">
  <title>Market Vital Sign · 决策台</title>
</head>
<body>
""" + _NAV + r"""
<header>
  <h1>市场决策台</h1>
  <div class="header-actions"><span id="dataTimestamp">数据时间 —</span><button id="runBtn" type="button">↻　检查更新</button></div>
</header>
<main id="dashboard" aria-busy="false">
  <section class="hero" aria-labelledby="currentAction">
    <div class="action-panel" role="status" aria-live="polite">
      <div class="action-label">账本信号 <span class="badge" id="freshnessBadge" role="status" aria-live="polite">加载中</span></div>
      <h2 id="currentAction">正在加载</h2><p id="actionBasis">正在读取最新预计算快照。</p>
      <div class="phase-row"><span id="marketPhase">—</span><span class="badge" id="phaseBadge">等待</span></div>
    </div>
    <a class="preview" href="/breadth" aria-label="查看详细市场宽度图表">
      <div class="chart-top"><span>近 5 个交易日 ↗</span>
        <span class="chart-key"><span class="positive">● 强势股</span><span class="negative">● 破位股</span></span></div>
      <svg id="trend" viewBox="0 0 500 130" role="img" aria-label="强势股与破位股占比"></svg>
    </a>
  </section>
  <section class="metrics" aria-label="市场关键指标">
    <article class="metric"><div class="metric-label">Strong</div><div class="metric-value positive" id="strongValue">—</div><div class="metric-note">强势股占比</div></article>
    <article class="metric"><div class="metric-label">Breakdown</div><div class="metric-value negative" id="breakdownValue">—</div><div class="metric-note">破位股占比</div></article>
    <article class="metric"><div class="metric-label">NTSS</div><div class="metric-value" id="ntssValue">—</div><div class="metric-note" id="ntssState">市场中轴</div></article>
    <article class="metric"><div class="metric-label">Momentum</div><div class="metric-value" id="momentumValue">—</div><div class="metric-note">净动量 · 对昨收</div></article>
  </section>
  <section class="section" aria-labelledby="targetsTitle">
    <div class="section-head"><div><h2 id="targetsTitle">目标组合</h2><div class="section-sub">NASDAQ 100 · 合并重复标的 <span id="priceDate"></span> · <span id="evidence"></span></div></div>
      <div class="strategy-controls"><span class="strategy-meta"><span id="strategyMode">—</span> · 总暴露 <span id="grossExposure">—</span></span>
        <label class="account-label" for="accountEquity">账户净值 USD<input id="accountEquity" type="number" min="0.01" step="any" value="100000" required inputmode="decimal"></label>
        <span class="badge" id="targetCount" role="status" aria-live="polite">0 个</span>
        <button type="button" id="showColumns" aria-controls="buyTargetTable" aria-expanded="false">全部列</button></div></div>
    <div id="allocation" aria-hidden="true"></div>
    <p id="buyTargetMessage" role="status" aria-live="polite">正在加载买入标的…</p>
    <div class="table-scroll"><table id="buyTargetTable" aria-label="买入标的专业表格" hidden>
      <thead><tr><th scope="col">排名</th><th scope="col">标的</th><th scope="col">流动性腿</th><th scope="col">趋势/Dip腿</th>
        <th scope="col">账户权重</th><th scope="col">计划金额</th><th scope="col">整股数量</th><th scope="col">最新价</th>
        <th scope="col">EMA200 距离</th><th scope="col">ADV 排名</th><th scope="col">复核日</th></tr></thead>
      <tbody id="buyTargetBody"></tbody></table></div>
  </section>
  <section class="below">
    <article class="radar" id="shortRadar"><div class="micro-label">空头雷达</div><h2 id="shortRadarTitle">等待市场状态</h2><p id="shortRadarText">只有在市场阶段转弱时才评估对冲；本页不自动生成交易。</p></article>
    <article class="radar"><div class="micro-label">数据质量</div><h2>成分股覆盖</h2><p id="qualityDisclosure">正在检查覆盖率与新鲜度。</p>
      <details><summary>方法说明</summary><p>交易账本决定持仓；观察标签不会自动平仓。持仓期间每月底复核：流动性腿持有 ADV Top3 等权；普通 Long 的第二腿从 ADV Top15 中按 EMA200 距离选 Top3，按 60% / 20% / 20%；Dip Long 的第二腿改持 ADV Top10 等权。重复股票合并显示。1.15× 属 development 候选，尚未通过真正新样本验收。</p></details></article>
  </section>
  <footer class="foot"><span>行情为定时快照，非逐笔实时 · 每分钟检查更新</span><span id="syncState" role="status"></span></footer>
</main>
<!--snapshot-->
<script>
<!--transport-->
  const F1 = new Intl.NumberFormat("zh-CN",{minimumFractionDigits:1,maximumFractionDigits:1});
  const F2 = new Intl.NumberFormat("zh-CN",{minimumFractionDigits:2,maximumFractionDigits:2});
  const F0 = new Intl.NumberFormat("zh-CN",{maximumFractionDigits:0});
  let lastSignalData=null;
  function finite(value){ return typeof value === "number" && Number.isFinite(value); }
  function valueFrom(status,names){ for(const name of names){ if(finite(status[name])) return status[name]; } return null; }
  function setText(id,value){ document.getElementById(id).textContent=String(value); }
  function setDashboardBusy(busy){ document.getElementById("dashboard").setAttribute("aria-busy",busy?"true":"false"); }
  function cell(value,className){ const td=document.createElement("td"); td.textContent=String(value); if(className) td.className=className; return td; }
  function universeName(value){ return value === "nasdaq100" ? "NASDAQ 100" : value === "sp500" ? "S&P 500" : "—"; }
  function accountValue(){ const raw=Number(document.getElementById("accountEquity").value); return Number.isFinite(raw)&&raw>0?raw:null; }
  const palette=["#65d6bf","#7eafff","#baa1fb","#e9bc78","#fe9189","#6bc5e4","#c5db83","#de90c0","#77a49c","#aab0d4"];
  function drawTrend(points){
    const chart=document.getElementById("trend");
    chart.replaceChildren();
    if(!points?.length)return;
    const days=[...new Set(points.map(p=>p[0].slice(0,10)))].slice(-5);
    const rows=points.filter(p=>p[0].slice(0,10)>=days[0]);
    const values=rows.flatMap(p=>p.slice(1)).filter(finite);
    if(!values.length)return;
    const make=(tag,attrs,label)=>{
      const el=document.createElementNS("http://www.w3.org/2000/svg",tag);
      for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);
      if(label)el.textContent=label;
      chart.appendChild(el);
    };
    const low=Math.floor(Math.min(...values)/10)*10;
    const high=Math.max(low+20,Math.ceil(Math.max(...values)/10)*10);
    const x=i=>14+434*i/Math.max(1,rows.length-1);
    const y=v=>9+94*(high-v)/(high-low);
    for(const n of [low,(low+high)/2,high]){
      make("line",{x1:0,x2:452,y1:y(n),y2:y(n),stroke:"#30404f","stroke-dasharray":"3 4"});
      make("text",{x:495,y:y(n)+4,"text-anchor":"end",fill:"#9baabc","font-size":12},n+"%");
    }
    for(const day of days){
      const start=rows.findIndex(p=>p[0].startsWith(day));
      make("text",{x:x(start)-10,y:125,fill:"#9baabc","font-size":12},day.slice(5).replace("-","/"));
    }
    for(const [col,color] of [[1,"var(--green)"],[2,"var(--red)"]]){
      let path="",pen="M";
      rows.forEach((p,i)=>{
        if(!finite(p[col])){pen="M";return}
        path+=pen+x(i).toFixed(1)+" "+y(p[col]).toFixed(1);pen="L";
      });
      make("path",{d:path,stroke:color,fill:"none","stroke-width":2,"stroke-linejoin":"round"});
      const last=rows.at(-1)[col];
      if(finite(last))make("circle",{cx:x(rows.length-1),cy:y(last),r:3.6,fill:color});
    }
  }
  function targetRow(target,equity){
    const tr=document.createElement("tr");
    const distance=finite(target.distance_pct)?F1.format(target.distance_pct)+"%":"—";
    const price=finite(target.close)?"$"+F2.format(target.close):"—";
    const adv=Number.isInteger(target.adv_rank)?"#"+target.adv_rank:"—";
    const weight=finite(target.target_weight_pct)?F1.format(target.target_weight_pct)+"%":"—";
    const liquidity=finite(target.liquidity_leg_weight_pct)?F1.format(target.liquidity_leg_weight_pct)+"%":"—";
    const trend=finite(target.trend_leg_weight_pct)?F1.format(target.trend_leg_weight_pct)+"%":"—";
    const dollars=finite(equity)&&finite(target.target_weight_pct)?equity*target.target_weight_pct/100:null;
    const shares=dollars!==null&&finite(target.close)&&target.close>0?Math.floor(dollars/target.close):null;
    tr.append(cell(target.rank,"rank"),cell(target.symbol,"symbol"),cell(liquidity),cell(trend),cell(weight,"weight"),
      cell(dollars===null?"—":"$"+F0.format(dollars)),cell(shares===null?"—":F0.format(shares)),cell(price),
      cell(distance,finite(target.distance_pct)?(target.distance_pct>=0?"positive":"negative"):""),cell(adv),cell(target.selection_date||target.last_date||"—"));
    return tr;
  }
  function sortedTargets(targets){ return [...targets].sort((a,b)=>a.rank-b.rank || a.universe.localeCompare(b.universe) || a.symbol.localeCompare(b.symbol)); }
  function renderTargets(data){
    const rows=sortedTargets(Array.isArray(data.buy_targets)?data.buy_targets:[]);
    const table=document.getElementById("buyTargetTable"), message=document.getElementById("buyTargetMessage");
    const allocation=document.getElementById("allocation");
    allocation.replaceChildren();
    const equity=accountValue();
    const dates=rows.map(t=>t.last_date).filter(Boolean).sort();
    setText("priceDate",dates.length?" · 日线 "+dates[0]+(dates.at(-1)!==dates[0]?" 至 "+dates.at(-1):""):"");
    setText("evidence",data.strategy?.evidence_status==="development"?"研究候选":"快照估算");
    document.getElementById("buyTargetBody").replaceChildren(...rows.map((target,i)=>{
      const row=targetRow(target,equity),color=palette[i%palette.length];
      row.style.setProperty("--stock",color);
      if(finite(target.target_weight_pct)&&target.target_weight_pct>0){
        const part=document.createElement("span");
        part.style.background=color;part.style.flex=String(target.target_weight_pct);
        allocation.appendChild(part);
      }
      return row;
    }));
    message.setAttribute("role","status");
    setText("targetCount",rows.length+" 个"); table.hidden=rows.length===0; message.hidden=rows.length>0;
    if(!rows.length) message.textContent=data.strategy&&data.strategy.selection_mode==="cash"?"当前状态为空仓：不买股票，账户净值 100% 保留现金。":"当前快照没有可执行买入标的。";
  }
  function renderStrategy(data){ const strategy=data.strategy||{}; const names={regular_long:"普通 Long",dip_long_proxy:"Phase C · Dip代理",regular_long_hold:"普通 Long · 持仓中",dip_long_hold:"Dip Long · 持仓中",cash:"空仓"};
    setText("strategyMode",names[strategy.selection_mode]||"—"); setText("grossExposure",finite(strategy.gross_exposure_pct)?F1.format(strategy.gross_exposure_pct)+"%":"—"); }
  function renderStatus(data){
    const status=data.market_status||{}, strategy=data.strategy||{}, phase=String(status.phase_code||status.phase||"—");
    const strong=finite(status.strong)?status.strong:valueFrom(status,["s"]);
    const breakdown=finite(status.breakdown)?status.breakdown:valueFrom(status,["bd"]);
    const ntss=finite(status.ntss)?status.ntss:valueFrom(status,["mid"]);
    const momentum=finite(status.net_momentum_pine)?status.net_momentum_pine:null;
    setText("marketPhase",phase==="—"?"—":phase+" "+(status.phase||"")); setText("phaseBadge",status.label||"未知");
    setText("strongValue",strong===null?"—":F1.format(strong)+"%"); setText("breakdownValue",breakdown===null?"—":F1.format(breakdown)+"%");
    setText("ntssValue",ntss===null?"—":F2.format(ntss)); setText("momentumValue",momentum===null?"—":F2.format(momentum));
    setText("ntssState",status.ntss_state||"市场中轴");
    setText("currentAction",(data.stale?"过期快照 · ":"")+(strategy.action_label||status.label||"等待市场确认")); setText("actionBasis",strategy.action||status.action||status.basis||"依据最新市场阶段与预计算候选股执行。");
    document.getElementById("phaseBadge").setAttribute("data-watch",String(status.signal==="short_watch"||status.signal==="short"));
    drawTrend(data.trend);
    const riskOff=status.signal==="short";
    const trailWatch=status.signal==="short_watch";
    const radarKind=status.short_type&&!status.label?status.short_type+" · ":"";
    setText("shortRadarTitle",riskOff||trailWatch?radarKind+(status.label||"空头雷达"):(status.label||"观察")+" · 空头雷达关闭");
    setText("shortRadarText",status.action||"等待生产者发布最新市场行动。");
  }
  function renderQuality(data){
    const quality=data.quality||{}, badge=document.getElementById("freshnessBadge");
    badge.className="badge "+(data.stale?"stale":"fresh"); badge.textContent=data.stale?"数据已过期":"数据正常";
    const timestamp=data.data_as_of||data.generated_at;
    setText("dataTimestamp",timestamp?(data.data_as_of?"宽度 ":"生成 ")+new Intl.DateTimeFormat("sv-SE",{timeZone:"America/New_York",year:"numeric",month:"2-digit",day:"2-digit",hour:"2-digit",minute:"2-digit"}).format(new Date(timestamp))+" ET":"数据时间 —");
    if(!data.stale&&quality.session_status==="closed")badge.textContent="非交易时段";
    const parts=[]; ["nasdaq100","sp500"].forEach(key=>{ const q=quality[key]; if(!q) return;
      const market=universeName(key);
      if(finite(q.valid_count)) parts.push(market+" 有效 "+q.valid_count+(finite(q.failed_count)?" / 失败 "+q.failed_count:""));
      if(q.universe_source) parts.push("来源 "+q.universe_source);
      if(q.universe_warning) parts.push(market+" 警告 "+q.universe_warning);
      if(q.universe_error) parts.push(market+" 错误 "+q.universe_error);
      if(key==="nasdaq100"&&data.strategy&&data.strategy.selection_mode!=="cash"){
        const candidateCount=Array.isArray(data.buy_targets)?data.buy_targets.filter(target=>target.universe===key).length:0;
        const expected=["dip_long_proxy","dip_long_hold"].includes(data.strategy.selection_mode)?10:3;
        if(candidateCount<expected) parts.push(market+" 候选不足 "+candidateCount+"/"+expected);
      }
    });
    if(quality.session_status) parts.push(quality.session_status==="open"?"交易时段":"非交易时段");
    if(data.stale) parts.push("页面继续展示上次成功快照");
    setText("qualityDisclosure",parts.length?parts.join(" · "):"覆盖率未提供；页面仅展示已验证快照字段。");
  }
  function setUnavailable(message){
    lastSignalData=null;drawTrend(null);
    document.getElementById("allocation").replaceChildren();
    setText("priceDate","");setText("evidence","等待有效数据");
    setText("currentAction","暂缓交易"); setText("actionBasis","快照不可用："+message); setText("marketPhase","—");
    setText("phaseBadge","未知"); setText("dataTimestamp","数据时间 —"); setText("targetCount","0 个"); setText("strategyMode","—"); setText("grossExposure","—");
    const badge=document.getElementById("freshnessBadge"); badge.className="badge unavailable"; badge.textContent="不可用";
    ["strongValue","breakdownValue","ntssValue","momentumValue"].forEach(id=>setText(id,"—"));
    setText("ntssState","—");
    const table=document.getElementById("buyTargetTable"); table.hidden=true; const msg=document.getElementById("buyTargetMessage"); msg.hidden=false; msg.textContent="无法读取买入标的。"; msg.setAttribute("role","alert");
    setText("shortRadarTitle","等待有效快照"); setText("shortRadarText","当前不提供空头判断，请等待下一次成功发布。");
    setText("qualityDisclosure","请等待下一次预计算任务成功发布；服务会保留最后一次有效快照。 ");
    setDashboardBusy(false);
  }
  function setLoading(){
    setText("currentAction","正在加载"); setText("actionBasis","正在读取最新预计算快照。"); setText("marketPhase","—");
    setText("phaseBadge","等待"); setText("dataTimestamp","数据时间 —"); setText("targetCount","0 个"); setText("strategyMode","—"); setText("grossExposure","—");
    const badge=document.getElementById("freshnessBadge"); badge.className="badge"; badge.textContent="加载中";
    ["strongValue","breakdownValue","ntssValue","momentumValue"].forEach(id=>setText(id,"—"));
    setText("ntssState","等待");
    document.getElementById("buyTargetBody").replaceChildren(); document.getElementById("buyTargetTable").hidden=true;
    const message=document.getElementById("buyTargetMessage"); message.hidden=false; message.textContent="正在加载买入标的…"; message.setAttribute("role","status");
    setText("shortRadarTitle","正在加载市场风险"); setText("shortRadarText","正在读取 Breakdown、NTSS 与市场阶段。");
    setText("qualityDisclosure","正在检查覆盖率与新鲜度。");
    setDashboardBusy(true);
  }
  async function runSignal(background=false){
    const button=document.getElementById("runBtn");
    if(button.disabled)return;
    button.disabled=true;
    if(!lastSignalData)setLoading();
    try {
      const data=await getSnapshot("/api/signals?preview=true",background);
      if(!data)return;
      lastSignalData=data;
      renderStatus(data); renderQuality(data); renderStrategy(data); renderTargets(data);
      setDashboardBusy(false);
    } catch(error) {
      snapshotTag=null;
      setUnavailable(error instanceof Error?error.message:"未知错误");
    } finally { button.disabled=false; }
  }
  const columns=document.getElementById("showColumns");
  columns.addEventListener("click",()=>{
    const expanded=document.getElementById("buyTargetTable").classList.toggle("expanded");
    columns.setAttribute("aria-expanded",String(expanded));
    columns.textContent=expanded?"精简列":"全部列";
  });
  document.getElementById("runBtn").addEventListener("click",()=>runSignal());
  const accountEquity=document.getElementById("accountEquity"); accountEquity.addEventListener("input",()=>{if(lastSignalData)renderTargets(lastSignalData)}); runSignal();startSnapshotPolling(()=>runSignal(true));
</script>
</body></html>
"""

# ── HTML: breadth page ────────────────────────────────────────────────────────
BREADTH_HTML = r"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
  <link rel="icon" href="data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 34 28'%3E%3Cpath d='M1 15h7l5-11 7 20 5-12h8' stroke='%2357dac0' stroke-width='3' fill='none'/%3E%3C/svg%3E">
  <title>Market Vital Sign · 15 分钟盘中雷达</title>
  <style>
    :root{color-scheme:dark;--bg:#090d13;--panel:#111821;--line:#263140;--muted:#8b98a9;
      --text:#eef3f8;--blue:#5ba7ff;--green:#41d17d;--red:#ff6574;--amber:#f5c451}
    *,*::before,*::after{box-sizing:border-box}body{margin:0;min-height:100vh;background:var(--bg);
      color:var(--text);font:13px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}
    header{display:flex;align-items:center;justify-content:space-between;gap:16px;padding:17px max(16px,calc((100vw - 1180px)/2));
      border-bottom:1px solid var(--line);background:#0d131b}h1,h2,p{margin:0}h1{font-size:18px}.eyebrow,.label{
      color:var(--muted);font-size:10px;font-weight:800;letter-spacing:.12em;text-transform:uppercase}
    .eyebrow{color:var(--blue)}button{border:1px solid #354458;background:#172130;color:var(--text);border-radius:7px;
      padding:7px 12px;font-weight:700;cursor:pointer}button:disabled{opacity:.55;cursor:wait}
    main{width:min(1180px,calc(100% - 28px));margin:20px auto 45px;display:grid;gap:15px}
    .hero,.metric,.panel{border:1px solid var(--line);background:linear-gradient(145deg,#131c27,#0e151e);border-radius:12px}
    .hero{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(260px,.7fr);overflow:hidden}.hero-main{padding:22px;border-left:4px solid var(--blue)}
    #breadthAction{font-size:clamp(22px,3.7vw,38px);margin:7px 0}.hero-side{padding:19px;border-left:1px solid var(--line);display:grid;gap:13px}
    .row{display:flex;justify-content:space-between;align-items:center;gap:12px}.badge{display:inline-flex;border:1px solid #43536a;
      border-radius:999px;padding:4px 9px;font-size:11px;font-weight:800}    .fresh{color:var(--green);border-color:#267a4c;background:#10291d}
    .stale{color:var(--amber);border-color:#926f19;background:#2a210c}.unavailable{color:var(--red);border-color:#963b48;background:#2a1218}
    .badge.safe{color:var(--green);border-color:#267a4c;background:#10291d}.badge.caution{color:var(--amber);border-color:#926f19;background:#2a210c}.badge.panic{color:var(--red);border-color:#963b48;background:#2a1218}
    #breadthPhase{font-size:22px;font-weight:850}.metrics{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.metric{padding:17px}.value{font-size:30px;
      font-weight:850;font-variant-numeric:tabular-nums;margin-top:7px}.delta{font-size:11px;color:var(--muted);margin-top:5px}.positive{color:var(--green)}.negative{color:var(--red)}
    .panel{padding:18px}.panel-head{display:flex;justify-content:space-between;align-items:flex-start;gap:12px;margin-bottom:13px}.sub{font-size:11px;color:var(--muted)}
    .range-bar{display:flex;align-items:center;justify-content:space-between;gap:12px;flex-wrap:wrap}.range-options{display:flex;gap:6px;overflow-x:auto;padding:2px}
    .range-options button[aria-pressed="true"]{color:#07111d;background:var(--blue);border-color:var(--blue)}#coverageLabel{color:var(--muted);font-size:11px}
    .chart-stack{display:grid;gap:10px}.chart-wrap{position:relative}.chart-label{margin:0 0 6px;color:var(--muted);font-size:11px;font-weight:800}
    #intradayChart,#ntssChart,#spreadChart{width:100%;height:auto;background:#0b1119;border-radius:8px;border:1px solid #202a37;outline:none}
    #intradayChart{min-height:220px}#ntssChart,#spreadChart{min-height:150px}.legend{display:flex;gap:15px;color:var(--muted);font-size:11px}
    .dot{display:inline-block;width:8px;height:8px;border-radius:50%;margin-right:5px}.transition{border-left:3px solid var(--amber);padding:12px 14px;background:#141b24;border-radius:6px}
    details{border:1px solid var(--line);border-radius:10px;background:#0e151e}summary{cursor:pointer;padding:15px 17px;font-weight:800}.research{display:grid;grid-template-columns:repeat(4,1fr);gap:1px;background:var(--line);border-top:1px solid var(--line)}
    .research>div{background:#111821;padding:15px}.research .value{font-size:22px}#qualityDetails{padding:14px 17px;color:var(--muted);border-top:1px solid var(--line)}
    .visually-hidden{position:absolute!important;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}
    @media(max-width:720px){header{align-items:flex-start}.hero{grid-template-columns:1fr}.hero-side{border-left:0;border-top:1px solid var(--line)}.metrics{grid-template-columns:1fr}.research{grid-template-columns:1fr 1fr}.panel{padding:12px}.range-bar{align-items:flex-start}.range-options{width:100%}#intradayChart{min-height:190px}#ntssChart{min-height:130px}}
    main{width:min(1320px,calc(100% - 40px))}.hero{grid-template-columns:minmax(0,1fr) 300px}.hero-main{padding:22px 24px}.hero-side{padding:18px 24px}.panel{padding:24px}.panel-head h2{font-size:18px;margin-bottom:5px}.range-bar{padding:12px 0 20px}.range-options{padding:4px;background:#0c131d;border:1px solid #273442;border-radius:10px}.range-options button{border:0;background:transparent;min-width:48px;padding:7px 12px}.range-options button[aria-pressed="true"]{color:#dceef5;background:#294354}.chart-stack{gap:20px}.chart-label{font-weight:600;font-size:12px;margin-bottom:10px;color:#c1ccd9}.chart-index{display:inline-block;color:#75899e;font-size:10px;margin-right:10px}.chart-heading{display:flex;justify-content:space-between;gap:12px}.chart-wrap{min-width:0}#priceChart,#spreadChart,#intradayChart,#ntssChart{display:block;width:100%;height:auto;min-height:0;background:#0d151f;border:1px solid #22313f;border-radius:10px;touch-action:pan-y}#benchmarkCoverage,#spreadCoverage{margin:0 0 9px}#cursorDetails{margin-top:18px;padding:12px 14px;min-height:44px;background:#182431;border:1px solid #2a3b4b;border-radius:8px;color:#c7d6e5;font-variant-numeric:tabular-nums;line-height:1.8}.research>div{background:#111a25}
    #analogPanel{min-width:0}.analog-summary{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:1px;background:var(--line);border:1px solid var(--line);border-radius:10px;overflow:hidden;margin-bottom:16px}.analog-summary>div{background:#111a25;padding:13px 15px}.analog-summary .value{font-size:20px;margin-top:4px}
    .table-scroll{overflow-x:auto;border:1px solid var(--line);border-radius:10px}.analog-table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;min-width:760px}.analog-table th,.analog-table td{padding:10px 12px;text-align:right;border-bottom:1px solid #1d2835;white-space:nowrap}.analog-table th:first-child,.analog-table td:first-child{text-align:left;white-space:normal;min-width:190px}.analog-table thead th{color:var(--muted);font-size:10px;font-weight:800;letter-spacing:.06em;background:#0d151f}.analog-table tbody tr:last-child td{border-bottom:0}.analog-table .cond{display:block;color:var(--muted);font-size:11px;font-weight:400;margin-top:2px}.analog-table tr.thin td{color:#9aa7b7}.thin-tag{display:inline-block;margin-left:6px;padding:1px 6px;border:1px solid #926f19;border-radius:999px;color:var(--amber);font-size:10px;font-weight:800}.analog-table .episodes td{text-align:left;color:var(--muted);font-size:11px;white-space:normal;background:#0d151f}
    .riskoff-box{margin-top:16px;padding:13px 15px;border-left:3px solid var(--amber);background:#141b24;border-radius:6px;line-height:1.7}.riskoff-box.clear{border-left-color:#267a4c}
    @media(max-width:720px){.analog-summary{grid-template-columns:1fr 1fr}}
    @media(max-width:720px){main{width:calc(100% - 24px)}.hero{grid-template-columns:1fr}.hero-side{grid-template-columns:1fr 1fr;gap:10px}.hero-side .sub{grid-column:1/-1}.metrics{grid-template-columns:repeat(3,minmax(0,1fr));gap:8px}.metric{padding:13px}.value{font-size:24px}.delta{font-size:10px}.panel{padding:14px}.panel-head{flex-direction:column}.chart-stack{gap:18px}.chart-label .sub{display:none}.legend{gap:10px}.range-options{width:auto}.range-bar{gap:10px}#coverageLabel{font-size:10px}}
  </style>
</head><body>
""" + _NAV + r"""
<header><h1>市场宽度 · 15 分钟</h1><button id="refreshBtn" type="button">↻　检查更新</button></header>
<main id="breadthDashboard" aria-busy="true">
  <section class="hero"><div class="hero-main" role="status" aria-live="polite"><div class="label">市场观察</div><h2 id="breadthAction">正在加载</h2><p class="sub" id="latestBar">正在读取预计算快照。</p></div>
    <div class="hero-side">
      <div class="row"><span class="label">NTSS 状态</span><span class="badge" id="ntssStateBadge">—</span></div>
      <div class="row"><span class="label">快照状态</span><span class="badge" id="breadthFreshness" role="status" aria-live="polite">加载中</span></div>
      <div class="sub" id="breadthTimestamp">数据时间 —</div></div></section>
  <section class="metrics" aria-label="盘中核心指标">
    <article class="metric"><div class="label">Strong</div><div class="value positive" id="strongValue">—</div><div class="delta" id="strongDelta">—</div></article>
    <article class="metric"><div class="label">Breakdown</div><div class="value negative" id="breakdownValue">—</div><div class="delta" id="breakdownDelta">—</div></article>
    <article class="metric"><div class="label">NTSS</div><div class="value" id="ntssValue">—</div><div class="delta" id="ntssDelta">—</div></article>
  </section>
  <section class="panel"><div class="panel-head"><div><h2>价格 × 市场宽度</h2><div class="sub">对照指数走势与市场参与度 · 美东时间 ET · 非交易时段压缩</div></div><div class="legend"><span><i class="dot" style="background:var(--green)"></i>Strong</span><span><i class="dot" style="background:var(--red)"></i>Breakdown</span><span><i class="dot" style="background:var(--blue)"></i>NTSS</span></div></div>
    <div class="range-bar"><div id="rangeOptions" class="range-options" role="group" aria-label="历史范围">
      <button type="button" data-range="1D" aria-pressed="false">1D</button><button type="button" data-range="5D" aria-pressed="true">5D</button><button type="button" data-range="20D" aria-pressed="false">20D</button><button type="button" data-range="3M" aria-pressed="false">3M</button>
    </div><div id="coverageLabel" role="status" aria-live="polite">正在计算实际覆盖范围</div></div>
    <div class="chart-stack"><div class="chart-wrap"><div class="chart-heading"><p class="chart-label"><span class="chart-index">01</span> 指数走势 <span class="sub">共同起点涨跌幅 %</span></p><div class="legend"><span><i class="dot" style="background:#b5a1f5"></i>SPY</span><span><i class="dot" style="background:#f2c47b"></i>QQQ</span></div></div><p id="benchmarkCoverage" class="sub">正在读取指数行情</p><svg id="priceChart" viewBox="0 0 900 220" role="img" tabindex="0" aria-labelledby="priceChartTitle priceChartDescription"></svg></div><div class="chart-wrap"><div class="chart-heading"><p class="chart-label"><span class="chart-index">02</span> 平权 vs 市值 <span class="sub">RSP − SPY 共同起点涨跌幅差 · 百分点</span></p><div class="legend"><span><i class="dot" style="background:#4fd1c5"></i>RSP − SPY</span></div></div><p id="spreadCoverage" class="sub">正在读取 RSP 行情</p><svg id="spreadChart" viewBox="0 0 900 190" role="img" tabindex="0" aria-labelledby="spreadChartTitle spreadChartDescription"></svg></div><div class="chart-wrap"><p class="chart-label"><span class="chart-index">03</span> Strong / Breakdown <span class="sub">强势与破位股占比 %</span></p><svg id="intradayChart" viewBox="0 0 900 250" role="img" tabindex="0" aria-labelledby="chartTitle chartDescription"></svg></div>
      <div class="chart-wrap"><p class="chart-label"><span class="chart-index">04</span> NTSS <span class="sub">独立刻度 · 零轴参考</span></p><svg id="ntssChart" viewBox="0 0 900 190" role="img" tabindex="0" aria-labelledby="ntssChartTitle ntssChartDescription"></svg></div></div>
    <p id="cursorDetails" class="sub" role="status" aria-live="polite">使用鼠标或方向键查看记录。</p><p id="chartEmpty" class="sub" hidden>暂无足够记录。</p></section>
  <section class="panel" id="analogPanel" aria-labelledby="analogTitle"><div class="panel-head"><div><h2 id="analogTitle">当前数值的历史统计</h2><div class="sub" id="analogMeta">正在读取历史对照。</div></div></div>
    <div class="analog-summary" id="analogSummary"></div>
    <div class="table-scroll"><table class="analog-table"><thead><tr><th scope="col">历史同类状态</th><th scope="col">独立事件</th><th scope="col">样本日</th><th scope="col">之后 20 天均值</th><th scope="col">之后 60 天均值</th><th scope="col">60 天中位</th><th scope="col">60 天收跌比例</th><th scope="col">60 天内回撤中位</th><th scope="col">回撤超过 10% 比例</th></tr></thead><tbody id="analogRows"><tr><td colspan="9">加载中</td></tr></tbody></table></div>
    <div class="riskoff-box" id="riskOffBox" hidden></div>
    <p class="sub" id="analogMethod" style="margin-top:12px"></p></section>
  <details><summary>研究详情</summary><div class="research">
    <div><div class="label">MA20 宽度</div><div class="value" id="ma20Value">—</div></div><div><div class="label">MA50 宽度</div><div class="value" id="ma50Value">—</div></div>
    <div><div class="label">MA200 宽度</div><div class="value" id="ma200Value">—</div></div><div><div class="label">净动量 · 对昨收</div><div class="value" id="momentumValue">—</div></div></div>
    <p id="qualityDetails">正在检查覆盖率和有效成分股数。</p><p id="seriesSummary" class="visually-hidden">今日轨迹尚未载入。</p></details>
  <footer class="foot"><span>行情为定时快照，非逐笔实时 · 每分钟检查更新</span><span id="syncState" role="status"></span></footer>
</main>
<!--snapshot-->
<script>
<!--transport-->
const P1=new Intl.NumberFormat("zh-CN",{minimumFractionDigits:1,maximumFractionDigits:1});
const P2=new Intl.NumberFormat("zh-CN",{minimumFractionDigits:2,maximumFractionDigits:2});
function finite(v){return typeof v==="number"&&Number.isFinite(v)}
function text(id,v){document.getElementById(id).textContent=String(v)}
function busy(v){document.getElementById("breadthDashboard").setAttribute("aria-busy",v?"true":"false")}
function resetValues(emptyText){["strongValue","strongDelta","breakdownValue","breakdownDelta","ntssValue","ntssDelta","ma20Value","ma50Value","ma200Value","momentumValue"].forEach(id=>text(id,"—"));document.getElementById("intradayChart").replaceChildren();document.getElementById("ntssChart").replaceChildren();document.getElementById("priceChart").replaceChildren();document.getElementById("spreadChart").replaceChildren();text("spreadCoverage","暂无 RSP 行情");visibleRecords=[];selectedRecordIndex=-1;lastBreadthData=null;text("benchmarkCoverage","暂无指数行情");const empty=document.getElementById("chartEmpty");empty.hidden=false;empty.textContent=emptyText;text("seriesSummary",emptyText);text("cursorDetails","使用鼠标或方向键查看记录。");text("coverageLabel","暂无覆盖范围")}
function setLoading(){resetValues("正在加载历史轨迹。");text("breadthAction","正在加载");text("latestBar","正在读取预计算快照。");text("breadthTimestamp","数据时间 —");text("qualityDetails","正在检查覆盖率和有效成分股数。");const b=document.getElementById("breadthFreshness");b.className="badge";b.textContent="加载中";b.setAttribute("role","status");busy(true)}
function setUnavailable(message){lastBreadthData=null;visibleRecords=[];resetValues("轨迹不可用。");text("breadthAction","暂缓判断："+message);text("latestBar","等待下一次成功发布。");text("breadthTimestamp","数据时间 —");text("qualityDetails","快照不可用，研究指标已清空。");renderAnalogs(null);const b=document.getElementById("breadthFreshness");b.className="badge unavailable";b.textContent="不可用";b.setAttribute("role","alert");busy(false)}
function metric(value,previous,digits,suffix,elapsed){const val=finite(value)?(digits===2?P2:P1).format(value)+(suffix||""):"—";let delta="—";if(finite(value)&&finite(previous)&&finite(elapsed)&&elapsed>0&&elapsed<=180){const d=value-previous,mins=Math.round(elapsed);delta=(d>0?"+":d<0?"−":"")+(digits===2?P2:P1).format(Math.abs(d))+(suffix||"")+" vs "+mins+" 分钟前"}return [val,delta]}
function dayKey(t){return ET_DATE.format(new Date(t))}
function normalizeRecords(records){const unique=new Map();(Array.isArray(records)?records:[]).forEach(record=>{const ms=Date.parse(record&&record.t);if(Number.isFinite(ms))unique.set(ms,{...record,_ms:ms})});return [...unique.values()].sort((a,b)=>a._ms-b._ms)}
function svg(tag,attrs){const node=document.createElementNS("http://www.w3.org/2000/svg",tag);Object.entries(attrs||{}).forEach(([k,v])=>node.setAttribute(k,String(v)));return node}
const VALID_RANGES=new Set(["1D","5D","20D","3M"]);let activeRange="5D",lastBreadthData=null,visibleRecords=[],selectedRecordIndex=-1;
try{const saved=localStorage.getItem("mvsBreadthRange");if(VALID_RANGES.has(saved))activeRange=saved}catch(_error){}
function intradayRecords(records){return normalizeRecords(records)}
function subtractMonths(ms,months){const d=new Date(ms),day=d.getUTCDate();d.setUTCDate(1);d.setUTCMonth(d.getUTCMonth()-months);const days=new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,0)).getUTCDate();d.setUTCDate(Math.min(day,days));d.setUTCHours(0,0,0,0);return d.getTime()}
function filterRange(records,range){const sorted=normalizeRecords(records);if(!sorted.length)return[];if(range==="3M"){const cutoff=subtractMonths(sorted[sorted.length-1]._ms,3);return sorted.filter(r=>r._ms>=cutoff)}const count=range==="1D"?1:range==="20D"?20:5,days=new Set();let i=sorted.length-1;for(;i>=0;i--){days.add(dayKey(sorted[i].t));if(days.size>count)break}return sorted.slice(i+1)}
function coverage(records){if(!records.length)return"暂无覆盖范围";return "实际覆盖 "+dayKey(records[0].t)+" 至 "+dayKey(records[records.length-1].t)+" · "+records.length+" 根"}
function updateRangeButtons(){const root=document.getElementById("rangeOptions");if(!root||!root.querySelectorAll)return;root.querySelectorAll("button[data-range]").forEach(button=>button.setAttribute("aria-pressed",String(button.getAttribute("data-range")===activeRange)))}
function setRange(range){activeRange=VALID_RANGES.has(range)?range:"5D";try{localStorage.setItem("mvsBreadthRange",activeRange)}catch(_error){}updateRangeButtons();if(lastBreadthData)renderBreadth(lastBreadthData)}
function seriesSegments(records,key,x,y){const groups=[];let current=[];records.forEach((record,index)=>{if(finite(record[key]))current.push(x(index)+","+y(record[key]));else if(current.length){groups.push(current);current=[]}});if(current.length)groups.push(current);return groups}
function appendSeries(chart,records,key,color,x,y){seriesSegments(records,key,x,y).forEach(points=>{if(points.length>=2)chart.appendChild(svg("polyline",{points:points.join(" "),fill:"none",stroke:color,"stroke-width":3,"stroke-linejoin":"round"}))})}
let chartWidth=900,chartScales={};
const ET_DATE=new Intl.DateTimeFormat("en-CA",{timeZone:"America/New_York",year:"numeric",month:"2-digit",day:"2-digit"});
const ET_TIME=new Intl.DateTimeFormat("en-GB",{timeZone:"America/New_York",hour:"2-digit",minute:"2-digit",hourCycle:"h23"});
function timeLabel(t){const d=new Date(t);return ET_DATE.format(d)+" "+ET_TIME.format(d)+" ET"}
function benchmarkSeries(records){
  const valid=v=>finite(v)&&v>0,hasSpy=records.some(r=>valid(r.spy)),hasQqq=records.some(r=>valid(r.qqq));
  const base=records.findIndex(r=>(!hasSpy||valid(r.spy))&&(!hasQqq||valid(r.qqq))&&(hasSpy||hasQqq)),spreadBase=records.findIndex(r=>valid(r.spy)&&valid(r.rsp));
  return records.map((r,i)=>({...r,spyReturn:base>=0&&i>=base&&valid(r.spy)&&valid(records[base].spy)?(r.spy/records[base].spy-1)*100:null,qqqReturn:base>=0&&i>=base&&valid(r.qqq)&&valid(records[base].qqq)?(r.qqq/records[base].qqq-1)*100:null,
    // Equal-weight minus cap-weight, in percentage points from their own common start.
    rspReturn:spreadBase>=0&&i>=spreadBase&&valid(r.rsp)?(r.rsp/records[spreadBase].rsp-1)*100:null,
    rspGap:spreadBase>=0&&i>=spreadBase&&valid(r.rsp)&&valid(r.spy)?((r.rsp/records[spreadBase].rsp)-(r.spy/records[spreadBase].spy))*100:null}));
}
function chartText(chart,label,x,y,anchor="start",color="#8b98a9"){const node=svg("text",{x,y,fill:color,"font-size":11,"text-anchor":anchor});node.textContent=label;chart.appendChild(node)}
function axisTicks(chart,recs,bottom){
  const count=Math.min(chartWidth<600?3:5,recs.length),indices=[...new Set(Array.from({length:count},(_,i)=>Math.round(i*(recs.length-1)/(count-1))))];
  indices.forEach(i=>{const x=45+(chartWidth-70)*i/(recs.length-1),anchor=i===0?"start":i===recs.length-1?"end":"middle";
    chart.appendChild(svg("line",{x1:x,y1:15,x2:x,y2:bottom,stroke:"#263140","stroke-dasharray":"2 5"}));
    const d=new Date(recs[i].t);chartText(chart,ET_DATE.format(d).slice(5)+" "+ET_TIME.format(d),x,bottom+21,anchor);
  });
}
function titleChart(chart,id,title,description){const t=svg("title",{id:id+"Title"});t.textContent=title;chart.appendChild(t);const d=svg("desc",{id:id+"Description"});d.textContent=description;chart.appendChild(d)}
function renderCursor(index){
  if(!visibleRecords.length)return;selectedRecordIndex=Math.max(0,Math.min(index,visibleRecords.length-1));
  const record=visibleRecords[selectedRecordIndex],x=45+(chartWidth-70)*(visibleRecords.length===1?0:selectedRecordIndex/(visibleRecords.length-1));
  const signedPct=v=>finite(v)?(v>0?"+":"")+P2.format(v)+"%":"—",signedPp=v=>finite(v)?(v>0?"+":v<0?"−":"")+P2.format(Math.abs(v))+" pp":"—",pct=v=>finite(v)?P1.format(v)+"%":"—";
  const tipSeries={priceChart:[["spyReturn","#b5a1f5","SPY",v=>signedPct(v)],["qqqReturn","#f2c47b","QQQ",v=>signedPct(v)]],
    intradayChart:[["s","#41d17d","Strong",pct],["bd","#ff6574","Breakdown",pct]],ntssChart:[["mid","#5ba7ff","NTSS",v=>finite(v)?P2.format(v):"—"]],spreadChart:[["rspGap","#4fd1c5","RSP − SPY",signedPp]]};
  const shortTime=ET_DATE.format(new Date(record.t)).slice(5)+" "+ET_TIME.format(new Date(record.t));
  [["priceChart",185],["spreadChart",155],["intradayChart",220],["ntssChart",155]].forEach(([id,bottom])=>{const chart=document.getElementById(id);if(chart.querySelectorAll)chart.querySelectorAll('[data-cursor="true"]').forEach(node=>node.remove());chart.appendChild(svg("line",{x1:x,y1:12,x2:x,y2:bottom,stroke:"#8b98a9","stroke-dasharray":"2 3","data-cursor":"true"}));
    const scale=chartScales[id],series=tipSeries[id];if(!scale)return;
    series.forEach(([key,color])=>{if(finite(record[key]))chart.appendChild(svg("circle",{cx:x,cy:scale(record[key]),r:4,fill:color,stroke:"#0b1118","stroke-width":2,"data-cursor":"true"}))});
    const lines=[shortTime+" ET",...series.map(([key,,label,fmt])=>label+" "+fmt(record[key]))];
    if(id==="priceChart")lines.splice(1,2,...[["spy","SPY"],["qqq","QQQ"]].map(([k,label])=>label+" "+(finite(record[k])&&record[k]>0?"$"+P2.format(record[k]):"—")+" · "+signedPct(record[k+"Return"])));
    if(id==="spreadChart")lines.push("RSP "+(finite(record.rsp)&&record.rsp>0?"$"+P2.format(record.rsp):"—")+" · "+signedPct(record.rspReturn));
    const boxW=Math.max(...lines.map(l=>l.length))*6.6+16,boxH=lines.length*15+10,flip=x+12+boxW>chartWidth-5,bx=flip?x-12-boxW:x+12,by=14;
    const g=svg("g",{"data-cursor":"true","pointer-events":"none"});g.appendChild(svg("rect",{x:bx,y:by,width:boxW,height:boxH,rx:6,fill:"#0b1118",opacity:.92,stroke:"#334255"}));
    lines.forEach((line,i)=>{const t=svg("text",{x:bx+8,y:by+17+i*15,fill:i===0?"#8b98a9":(series[i-1]||[])[1]||"#c8d3df","font-size":11.5,"font-weight":i===0?400:700});t.textContent=line;g.appendChild(t)});chart.appendChild(g)});
  const price=key=>{const value=record[key+"Return"];return key.toUpperCase()+" "+(finite(record[key])&&record[key]>0?"$"+P2.format(record[key]):"—")+" / "+(finite(value)?(value>0?"+":"")+P2.format(value)+"%":"—")};
  text("cursorDetails",timeLabel(record.t)+" · "+price("spy")+" · "+price("qqq")+" · RSP − SPY "+signedPp(record.rspGap)+" · Strong "+(finite(record.s)?P1.format(record.s)+"%":"—")+" · Breakdown "+(finite(record.bd)?P1.format(record.bd)+"%":"—")+" · NTSS "+(finite(record.mid)?P2.format(record.mid):"—"));
}
function renderChart(records){
  const chart=document.getElementById("intradayChart"),ntssChart=document.getElementById("ntssChart"),priceChart=document.getElementById("priceChart"),spreadChart=document.getElementById("spreadChart"),empty=document.getElementById("chartEmpty"),recs=benchmarkSeries(normalizeRecords(records));
  chartWidth=Math.max(320,Math.min(1200,chart.clientWidth||900));
  [[chart,250],[ntssChart,190],[priceChart,220],[spreadChart,190]].forEach(([c,height])=>{c.replaceChildren();c.setAttribute("viewBox","0 0 "+chartWidth+" "+height)});visibleRecords=recs;selectedRecordIndex=-1;
  const ntssValues=recs.filter(r=>finite(r.mid)).map(r=>r.mid),prices=recs.flatMap(r=>[r.spyReturn,r.qqqReturn]).filter(finite),base=recs.find(r=>finite(r.spyReturn)||finite(r.qqqReturn));
  const hasSpy=recs.some(r=>finite(r.spyReturn)),hasQqq=recs.some(r=>finite(r.qqqReturn));
  text("benchmarkCoverage",base?"基准 "+timeLabel(base.t)+" · 15 分钟收盘价 · "+(!hasSpy?"SPY 暂无数据 · ":!hasQqq?"QQQ 暂无数据 · ":"")+"缺失区间留空":"暂无可对齐的 SPY / QQQ 行情，等待含指数价格的新快照。");
  empty.hidden=recs.filter(r=>finite(r.s)||finite(r.bd)).length>=2||ntssValues.length>=2||prices.length>=2;
  if(recs.length<2){empty.hidden=false;empty.textContent="所选范围有效记录不足。";text("seriesSummary",empty.textContent);return}
  const left=45,right=chartWidth-25,x=i=>left+(right-left)*i/(recs.length-1),top=18,bottom=220,y=v=>bottom-(bottom-top)*Math.max(0,Math.min(100,v))/100;chartScales.intradayChart=y;
  titleChart(chart,"chart","Strong 与 Breakdown · "+activeRange,"所选范围 "+coverage(recs)+"。时间为美东时间 ET。");
  [0,25,50,75,100].forEach(v=>{chart.appendChild(svg("line",{x1:left,y1:y(v),x2:right,y2:y(v),stroke:"#263140"}));chartText(chart,v+"%",8,y(v)+4)});
  axisTicks(chart,recs,220);appendSeries(chart,recs,"s","#57dac0",x,y);appendSeries(chart,recs,"bd","#ff887f",x,y);
  titleChart(ntssChart,"ntssChart","NTSS · "+activeRange,"NTSS 独立刻度，零轴参考。美东时间 ET。");
  let min=Math.min(0,...ntssValues),max=Math.max(0,...ntssValues);if(min===max){min-=1;max+=1}const pad=Math.max((max-min)*.1,.25);min-=pad;max+=pad;
  const ny=v=>155-140*(v-min)/(max-min),zero=ny(0);chartScales.ntssChart=ny;
  ntssChart.appendChild(svg("rect",{x:left,y:15,width:right-left,height:Math.max(0,zero-15),fill:"#10291d",opacity:.35}));
  ntssChart.appendChild(svg("rect",{x:left,y:zero,width:right-left,height:Math.max(0,155-zero),fill:"#2a1218",opacity:.35}));
  ntssChart.appendChild(svg("line",{x1:left,y1:zero,x2:right,y2:zero,stroke:"#8b98a9","stroke-width":1.5}));
  [max,0,min].forEach(v=>chartText(ntssChart,P2.format(v),8,ny(v)+4));axisTicks(ntssChart,recs,155);appendSeries(ntssChart,recs,"mid","#5ba7ff",x,ny);
  titleChart(priceChart,"priceChart","SPY / QQQ · "+activeRange,"相同起点的区间价格变化，不含分红。"+document.getElementById("benchmarkCoverage").textContent);
  let pmin=Math.min(0,...prices),pmax=Math.max(0,...prices);const ppad=Math.max((pmax-pmin)*.15,.1);pmin-=ppad;pmax+=ppad;
  const py=v=>185-167*(v-pmin)/(pmax-pmin);chartScales.priceChart=py;
  [pmax,0,pmin].forEach(v=>{priceChart.appendChild(svg("line",{x1:left,y1:py(v),x2:right,y2:py(v),stroke:v===0?"#576779":"#263140","stroke-dasharray":v===0?"4 4":"none"}));chartText(priceChart,P1.format(v)+"%",3,py(v)+4)});
  axisTicks(priceChart,recs,185);appendSeries(priceChart,recs,"spyReturn","#b5a1f5",x,py);appendSeries(priceChart,recs,"qqqReturn","#f2c47b",x,py);
  if(!prices.length)chartText(priceChart,"暂无指数行情",chartWidth/2,100,"middle");
  if(!ntssValues.length)chartText(ntssChart,"暂无 NTSS 数据",chartWidth/2,80,"middle");
  const gaps=recs.filter(r=>finite(r.rspGap)).map(r=>r.rspGap),gapBase=recs.find(r=>finite(r.rspGap)),gapLast=[...recs].reverse().find(r=>finite(r.rspGap));
  text("spreadCoverage",gapBase?"基准 "+timeLabel(gapBase.t)+" · 当前 "+(gapLast.rspGap>0?"+":gapLast.rspGap<0?"−":"")+P2.format(Math.abs(gapLast.rspGap))+" pp · 正值＝平权跑赢市值加权（上涨更广泛）":"暂无可对齐的 RSP / SPY 行情，等待含 RSP 价格的新快照。");
  titleChart(spreadChart,"spreadChart","RSP − SPY · "+activeRange,"平权 S&P 500 (RSP) 与 SPY 相同起点涨跌幅之差，单位百分点，不含分红。"+document.getElementById("spreadCoverage").textContent);
  let gmin=Math.min(0,...gaps),gmax=Math.max(0,...gaps);const gpad=Math.max((gmax-gmin)*.15,.1);gmin-=gpad;gmax+=gpad;
  const gy=v=>155-140*(v-gmin)/(gmax-gmin),gzero=gy(0);chartScales.spreadChart=gy;
  spreadChart.appendChild(svg("rect",{x:left,y:15,width:right-left,height:Math.max(0,gzero-15),fill:"#10291d",opacity:.35}));
  spreadChart.appendChild(svg("rect",{x:left,y:gzero,width:right-left,height:Math.max(0,155-gzero),fill:"#2a1218",opacity:.35}));
  spreadChart.appendChild(svg("line",{x1:left,y1:gzero,x2:right,y2:gzero,stroke:"#8b98a9","stroke-width":1.5}));
  [gmax,0,gmin].forEach(v=>chartText(spreadChart,P2.format(v),3,gy(v)+4));axisTicks(spreadChart,recs,155);appendSeries(spreadChart,recs,"rspGap","#4fd1c5",x,gy);
  if(!gaps.length)chartText(spreadChart,"暂无 RSP 行情",chartWidth/2,80,"middle");
  text("seriesSummary",coverage(recs)+"。SPY、QQQ、RSP − SPY、Strong、Breakdown 与 NTSS 使用共享时间轴，美东时间 ET。");renderCursor(recs.length-1);
}
function pctText(v,signed){if(!finite(v))return"—";return(signed&&v>0?"+":"")+P1.format(v)+"%"}
function hnode(tag,cls,content){const n=document.createElementNS("http://www.w3.org/1999/xhtml",tag);if(cls)n.className=cls;if(content!==undefined)n.textContent=String(content);return n}
function statCell(value,signed){const c=signed&&finite(value)?(value>0?"positive":value<0?"negative":""):"";return hnode("td",c,pctText(value,signed))}
function wideRow(cls,content){const tr=hnode("tr",cls),td=hnode("td","",content);td.setAttribute("colspan","9");tr.appendChild(td);return tr}
function summaryTile(label,value,note){const d=hnode("div");d.appendChild(hnode("div","label",label));d.appendChild(hnode("div","value",value));d.appendChild(hnode("div","delta",note));return d}
function episodeText(e){return e.date+"（Strong "+(finite(e.strong)?P1.format(e.strong):"—")+" / Breakdown "+(finite(e.breakdown)?P1.format(e.breakdown):"—")+" / NTSS "+(finite(e.mid)?P2.format(e.mid):"—")+" → 60 天 "+(finite(e.f60)?pctText(e.f60,true):"进行中")+"，回撤 "+(finite(e.mdd60)?pctText(e.mdd60,true):"—")+"）"}
function riskOffText(ro){const nm=finite(ro.net_momentum)?P2.format(ro.net_momentum):"—";if(!ro.zone)return"Risk Off 条件未就绪：Breakdown > 50 "+(ro.breakdown_gt_50?"✓":"✗")+" · Breakdown > Strong "+(ro.breakdown_gt_strong?"✓":"✗")+" · 净动量 "+nm+"。";
  return"Risk Off 条件：Breakdown > 50 ✓ · Breakdown > Strong ✓ · 净动量（Pine 口径，今日对昨日收盘）"+nm+"，需 ≤ "+P1.format(ro.momentum_trigger)+"。历史上处于同样等待状态的 "+ro.history_waiting_days+" 天里，5 / 10 / 20 个交易日内触发的比例为 "+pctText(ro.triggered_within_5d_pct)+" / "+pctText(ro.triggered_within_10d_pct)+" / "+pctText(ro.triggered_within_20d_pct)+"。"}
function renderAnalogs(a){const rows=document.getElementById("analogRows"),summary=document.getElementById("analogSummary"),box=document.getElementById("riskOffBox");rows.replaceChildren();summary.replaceChildren();
  if(!a||!Array.isArray(a.rows)){text("analogMeta","历史对照暂不可用。");rows.appendChild(wideRow("","暂无数据"));box.hidden=true;text("analogMethod","");return}
  const c=a.current||{};text("analogMeta","当前日线读数与 "+a.history_start+" 至 "+a.history_end+" 的历史比较 · 之后收益按 QQQ");
  [["Breakdown",c.breakdown,c.breakdown_percentile,P1],["Strong",c.strong,c.strong_percentile,P1],["NTSS",c.mid,c.mid_percentile,P2]].forEach(([name,v,p,fmt])=>summary.appendChild(summaryTile(name,finite(v)?fmt.format(v):"—",finite(p)?"历史分位 "+P1.format(p)+"%":"—")));
  summary.appendChild(summaryTile("QQQ 位置",pctText(c.qqq_drawdown_pct,true),"距 52 周高点 · "+(c.above_ma200?"MA200 之上":"MA200 之下")));
  a.rows.forEach(r=>{const tr=hnode("tr",r.thin?"thin":""),head=hnode("td","",r.label);if(r.thin)head.appendChild(hnode("span","thin-tag","样本不足"));head.appendChild(hnode("span","cond",r.condition||""));tr.appendChild(head);
    tr.appendChild(hnode("td","",finite(r.n_events)?r.n_events:"—"));tr.appendChild(hnode("td","",finite(r.n_days)?r.n_days:"—"));
    [[r.f20_mean,true],[r.f60_mean,true],[r.f60_median,true],[r.f60_neg_pct,false],[r.mdd60_median,true],[r.mdd60_le10_pct,false]].forEach(([v,signed])=>tr.appendChild(statCell(v,signed)));rows.appendChild(tr);
    if(Array.isArray(r.episodes)&&r.episodes.length)rows.appendChild(wideRow("episodes","历史日期："+r.episodes.map(episodeText).join("；")))});
  if(a.risk_off){box.hidden=false;box.className="riskoff-box"+(a.risk_off.zone?"":" clear");box.textContent=riskOffText(a.risk_off)}else box.hidden=true;
  text("analogMethod",a.method||"")}
function qualityText(data,cur){const q=data.quality||{},parts=[];if(finite(q.valid_count))parts.push("有效 "+q.valid_count);if(finite(q.failed_count))parts.push("失败 "+q.failed_count);[["MA20","a20_n", "valid_20_n"],["MA50","a50_n","valid_50_n"],["MA200","a200_n","valid_200_n"]].forEach(([name,a,b])=>{const n=finite(cur[a])?cur[a]:cur[b];if(finite(n))parts.push(name+" 有效 "+n)});if(q.session_status)parts.push(q.session_status==="open"?"交易时段":"市场已收盘");if(data.stale)parts.push("继续展示上次成功快照");return parts.length?parts.join(" · "):"覆盖率未提供。"}
function renderBreadth(data){lastBreadthData=data;updateRangeButtons();const recs=filterRange(data.records,activeRange);if(!recs.length){setUnavailable("暂无可用记录");return}text("coverageLabel",coverage(recs));const cur=recs[recs.length-1],complete=recs.filter(r=>finite(r.s)&&finite(r.bd)),curComplete=finite(cur.s)&&finite(cur.bd),prev=curComplete?complete[complete.length-2]||null:null,elapsed=prev?(cur._ms-prev._ms)/60000:null;const midVal=finite(cur.mid)?cur.mid:null;const nsb=document.getElementById("ntssStateBadge");if(midVal===null){nsb.textContent="—";nsb.className="badge"}else if(midVal<0){nsb.textContent="PANIC";nsb.className="badge panic"}else if(midVal<2){nsb.textContent="CAUTION";nsb.className="badge caution"}else{nsb.textContent="SAFE";nsb.className="badge safe"}text("breadthAction",(data.stale?"过期快照 · ":"")+(cur.action||cur.action_label||"等待生产端发布行动建议。"));text("latestBar","最新记录 "+timeLabel(cur.t));text("breadthTimestamp","生成时间 "+(Number.isFinite(Date.parse(data.generated_at))?timeLabel(data.generated_at):"—"));
  [["strongValue","strongDelta",cur.s,prev&&prev.s,1,"%"],["breakdownValue","breakdownDelta",cur.bd,prev&&prev.bd,1,"%"],["ntssValue","ntssDelta",cur.mid,prev&&prev.mid,2,""]].forEach(v=>{const out=metric(v[2],v[3],v[4],v[5],elapsed);text(v[0],out[0]);text(v[1],out[1])});
  [["ma20Value",cur.a20,1,"%"],["ma50Value",cur.a50,1,"%"],["ma200Value",cur.a200,1,"%"],["momentumValue",cur.nm,2,""]].forEach(v=>text(v[0],finite(v[1])?(v[2]===2?P2:P1).format(v[1])+v[3]:"—"));
  renderChart(recs);renderAnalogs(data.analogs);text("qualityDetails",qualityText(data,cur));const b=document.getElementById("breadthFreshness");b.className="badge "+(data.stale?"stale":"fresh");b.textContent=data.stale?"数据已过期":((data.quality||{}).session_status==="closed"?"市场已收盘":"数据正常");b.setAttribute("role","status");busy(false)}
async function loadBreadth(background=false){
  const button=document.getElementById("refreshBtn");
  if(button.disabled)return;
  button.disabled=true;
  if(!lastBreadthData)setLoading();
  try{
    const data=await getSnapshot("/api/breadth",background);
    if(data)renderBreadth(data);
  }catch(error){
    snapshotTag=null;
    setUnavailable(error instanceof Error?error.message:"未知错误");
  }finally{button.disabled=false}
}
document.getElementById("refreshBtn").addEventListener("click",()=>loadBreadth());
const rangeRoot=document.getElementById("rangeOptions");if(rangeRoot&&rangeRoot.querySelectorAll)rangeRoot.querySelectorAll("button[data-range]").forEach(button=>button.addEventListener("click",()=>setRange(button.getAttribute("data-range"))));
function inspectChart(event){if(!visibleRecords.length)return;if(event&&event.key){if(!["ArrowLeft","ArrowRight","Home","End"].includes(event.key))return;if(event.preventDefault)event.preventDefault();const next=event.key==="Home"?0:event.key==="End"?visibleRecords.length-1:event.key==="ArrowLeft"?Math.max(0,selectedRecordIndex-1):Math.min(visibleRecords.length-1,selectedRecordIndex+1);renderCursor(next);return}const chart=event.currentTarget,box=chart.getBoundingClientRect(),vb=chart.viewBox.baseVal,scale=Math.min(box.width/vb.width,box.height/vb.height),offset=(box.width-vb.width*scale)/2,px=(event.clientX-box.left-offset)/scale,ratio=Math.max(0,Math.min(1,(px-45)/(vb.width-70)));renderCursor(Math.round(ratio*(visibleRecords.length-1)))}
["priceChart","spreadChart","intradayChart","ntssChart"].forEach(id=>{const chart=document.getElementById(id);chart.addEventListener("click",inspectChart);chart.addEventListener("pointermove",inspectChart);chart.addEventListener("keydown",inspectChart)});
if(typeof ResizeObserver!=="undefined"){let resizeFrame;new ResizeObserver(()=>{cancelAnimationFrame(resizeFrame);resizeFrame=requestAnimationFrame(()=>{const width=Math.max(320,Math.min(1200,document.getElementById("intradayChart").clientWidth||900));if(width!==chartWidth&&lastBreadthData)renderChart(filterRange(lastBreadthData.records,activeRange))})}).observe(document.getElementById("intradayChart"))}
updateRangeButtons();loadBreadth();startSnapshotPolling(()=>loadBreadth(true));
</script></body></html>
"""

def _finish(page, route):
    link = f'class="nav-link" href="{route}"'
    return page.replace(link, link + ' aria-current="page"', 1).replace(
        '<!--transport-->', _AUTO_REFRESH + _TRANSPORT
    )


SIGNALS_HTML = _finish(SIGNALS_HTML, "/")
BREADTH_HTML = _finish(BREADTH_HTML, "/breadth")
