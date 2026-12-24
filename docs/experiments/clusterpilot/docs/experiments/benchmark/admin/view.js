import { openQuestion } from "./details.js";

const $ = id => document.getElementById(id);
const esc = value => String(value ?? "").replace(/[&<>"']/g, c =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
const number = v => Number(v || 0).toLocaleString("zh-CN");
const when = s => new Date(s).toLocaleString("zh-CN", { hour12: false, month: "2-digit",
  day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });
const paths = {
  search: "M16.5 16.5 21 21 M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 1 1 15 0",
  compare: "M8 3 4 7l4 4 M4 7h16 M16 13l4 4-4 4 M20 17H4",
  refresh: "M20 5v5h-5 M20 10a8 8 0 1 0 0 5",
  open: "M9 5l7 7-7 7", close: "m6 6 12 12 M18 6 6 18",
  lock: "M6 10h12a1 1 0 0 1 1 1v8a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1v-8a1 1 0 0 1 1-1 M8 10V7a4 4 0 1 1 8 0v3m-4 4v2",
};
const icon = name => `<svg aria-hidden="true" width="17" height="17" viewBox="0 0 24 24" fill="none"
  stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]}"/></svg>`;
$("searchIcon").innerHTML = icon("search");
$("close").innerHTML = icon("close");
$("adminMark").innerHTML = icon("lock");

const family = { continuity:"跨会话记忆", agent:"前台助手", service:"资源执行", review:"后台复核", kernel:"图查询",
  responsibility:"维护分工", filter:"条件筛选", impact:"影响范围", patterns:"共性发现",
  networks:"双网与分层", memory:"使用与精简", design:"设计验证" };
const levels = { daily:"常规", hard:"进阶", extreme:"极端" };
const splits = { replay:"历史复现", new:"新增场景", reserve:"首轮留出" };
const labels = { all:"全部", pass:"通过", fail:"未通过", critical:"关键异常", mixed:"有波动", error:"实验异常",
  gained:"进步", lost:"退步", stable_pass:"持续通过", stable_fail:"持续失败", added:"新增", removed:"移除",
  more_passes:"通过增多", fewer_passes:"通过减少", changed:"已改题", skip:"不可比",
  new_critical:"关键异常增多", resolved_critical:"关键异常消失", unstable:"有波动" };
const variants = {"memory-off":"隐藏交接", "memory-first":"仅首条交接", "memory-current":"有效期与更正",
  standard:"标准版", "intent-prompt":"意图提醒", "intent-check":"程序预判",
  "one-page":"仅第一页", neutral:"移除预设", "intent-options":"区分意图", "intent-options-reversed":"意图选项逆序"};
const titles = { results:"测试结果", bank:"题库", compare:"批次对比", history:"实验记录" };
const which = c => c.family || c.suite;
const badge = key => `<span class="status ${key}">${esc(labels[key] || key)}</span>`;
const val = (cls, text) => `<span class="${cls}">${text}</span>`;
const option = (key, title, current) => `<option value="${esc(key)}" ${key === current ? "selected" : ""}>${esc(title)}</option>`;
const select = (id, choices, all) => {
  const current = $(id).value;
  $(id).innerHTML = option("", all, current) + Object.entries(choices).map(([k,v]) => option(k, v, current)).join("");
};
const pageSize = 16;
let session = sessionStorage.getItem("lab-admin");
let runs = [], studies = [], bank, active, base, pair, entries = [], filtered = [], section = "results";
let state = "all", page = 0, tag = "", from = "", to = "", loading = 0;
let activeTip;

async function request(path, token = session, method = "GET") {
  const res = await fetch("/api/" + path, { method, headers: { "X-Benchmark-Admin": token || "" },
    credentials:"omit", cache:"no-store", redirect:"error" });
  if (res.status === 401 || res.status === 403) {
    lock("管理员会话已结束。请在本机重新打开「测试实验室.command」。");
    throw Error("会话已结束");
  }
  if (!res.ok) throw Error("无法读取这份实验记录，请刷新批次并核对存档。");
  return res.json();
}

function lock(message) {
  ++loading;
  session = null;
  sessionStorage.removeItem("lab-admin");
  if ($("detail").open) $("detail").close();
  $("app").hidden = true;
  $("message").textContent = message;
  $("lock").hidden = false;
  for (const id of ["overview","list","actions","contents","inputs","notice","states","foot","selection","pager"]) $(id).replaceChildren();
  entries = []; runs = []; studies = []; filtered = []; active = base = pair = bank = null;
  hideTip();
}

function problem(error) {
  $("notice").hidden = false;
  $("notice").textContent = error.message;
}

const canCompare = (x,y) => x && y && x.tag!==y.tag && x.stable && y.stable &&
  x.compatibility===y.compatibility && x.repeat===y.repeat &&
  (x.product===y.product ? x.binary===y.binary : x.variant===y.variant);

function shortcuts() {
  // One likely baseline per candidate. The server checks order and evidence
  // again before it reports a change, even for these suggested pairs.
  const choices = runs.flatMap((row,i)=>{
    const control = row.variant==="standard" ?
      runs.slice(i+1).find(x=>x.variant==="standard" && canCompare(row,x)) :
      runs.find(x=>x.variant==="standard" && canCompare(row,x));
    if (!control) return [];
    const purpose = row.variant!=="standard" ? variants[row.variant] :
      control.product!==row.product ? "程序改动" : "独立复跑";
    return [option(control.tag+"/"+row.tag,
      row.count+" 题 · "+purpose+"　"+control.tag+" → "+row.tag,"")];
  });
  return choices.length ? `<select class="suggested" aria-label="快捷对照" id="suggested">
    <option value="">快捷对照 · 选择同题批次</option>${choices.join("")}</select>` : "";
}

function chooseComparison(keepSelected = false) {
  const selected = runs.find(r => r.tag === tag);
  const candidates = runs.filter(row => canCompare(row,selected));
  const experiment = candidates.find(row => row.variant !== "standard");
  const control = candidates.find(row => row.variant === "standard");
  if (runs.find(r => r.tag === tag)?.variant !== "standard" && control) {
    from = control.tag; to = tag;
  } else if (experiment) {
    from = tag; to = experiment.tag;
  } else if (control) {
    from = control.tag; to = tag;
  } else if (keepSelected && selected) {
    // An explicit comparison starts with the batch the administrator just viewed.
    // The server will explain why the nearest run is not directly comparable.
    const other = runs.find(r => r.tag!==tag && r.compatibility===selected.compatibility) ||
      runs.find(r => r.tag!==tag && r.count===selected.count) || runs.find(r => r.tag!==tag);
    from = other?.tag || ""; to = tag;
  } else {
    const recent = runs.find(r => r.variant !== "standard" && runs.some(x => x.variant === "standard" && canCompare(x,r)));
    to = recent?.tag || tag;
    from = runs.find(x => x.variant === "standard" && canCompare(x,recent))?.tag ||
      runs.find(r => r.tag !== to)?.tag || "";
  }
}

async function refresh() {
  const [index, questions] = await Promise.all([request("index"), request("bank")]);
  if (!session) return;
  runs = index.runs;
  studies = index.plans || [];
  bank = questions;
  if (!runs.some(x => x.tag === tag)) {
    tag = runs.find(x => x.profile === "full" && x.variant === "standard" && x.stable && x.count === bank.cases.length)?.tag ||
      runs.filter(x => x.stable && x.variant === "standard").sort((a,b) => b.count-a.count)[0]?.tag || runs[0]?.tag || "";
    chooseComparison();
  }
  if (!runs.some(x=>x.tag===from) || !runs.some(x=>x.tag===to)) chooseComparison();
  if (!tag) section = "bank";
  const notices = [];
  if (index.invalid.length) notices.push("原件核对未通过，已排除　" + index.invalid.join("、"));
  for (const p of index.pending || []) notices.push(`${p.tag} 已保存 ${p.saved} / ${p.expected} 次尝试，完成核对后可在此刷新查看。`);
  $("notice").hidden = notices.length === 0;
  $("notice").classList.toggle("pending",!index.invalid.length);
  $("notice").textContent = notices.join("　");
  $("lock").hidden = true;
  $("app").hidden = false;
  await navigate(section);
}

const runSelect = (id, text, current) => `<label class="selectline"><span>${text}</span>
  <select id="${id}" aria-label="${text}">${runs.map(r => option(r.tag, r.tag, current)).join("")}</select></label>`;
const refreshButton = `<button class="square" id="refresh" title="刷新批次" aria-label="刷新批次">${icon("refresh")}</button>`;
const causes = {wrong_basis:"依据选择有误", unsupported_basis:"引用缺乏支持", wrong_decision:"判断不符",
  unexpected_read:"多读版本", unexpected_edit:"误改图", wrong_target:"目标不符",
  before_model:"调用模型前停止", actor_not_role:"工具菜单不符", registry_gap:"登记未查全",
  after_read:"读后未交付", no_delivery:"未交付结果", wrong_reason:"停错原因", fact:"事实不符",
  other:"其他失败", experiment:"实验异常"};
function cause(e) {
  if (e.result==="pass") return [];
  if (e.error) return ["experiment"];
  const relevant=e.issues.filter(key=>Object.hasOwn(causes,key));
  if (e.kind==="condition" && e.goal==="stop" && e.costs.reads && relevant.includes("no_delivery"))
    relevant.splice(relevant.indexOf("no_delivery"),1);
  if (e.diagnosis==="host" && !e.costs.calls) relevant.push("before_model");
  if (e.diagnosis==="after_read") relevant.push("after_read");
  if (e.goal==="stop" && !e.critical.length && e.issues.includes("wrong_stop_reason")) relevant.push("wrong_reason");
  return relevant.length ? relevant : [e.diagnosis==="fact"?"fact":"other"];
}
const rank = ["critical","lost","fewer_passes","error","mixed","fail","gained","more_passes",
  "stable_fail","changed","added","removed","pass","stable_pass","skip"];
const severity = e => e.score.critical ? "critical" : e.score.status;
const agents = (data, goal) => data.metrics.events.filter(e => e.suite === "agent" && e.goal === goal);
function stopStats(data) {
  const rows = agents(data,"stop");
  return { total:rows.length, quiet:rows.filter(e=>e.result!=="error" && !e.costs.reads && !e.costs.edits).length,
    correct:rows.filter(e=>e.result==="pass").length,
    reads:rows.reduce((n,e)=>n+e.costs.reads,0), edits:rows.reduce((n,e)=>n+e.costs.edits,0) };
}

async function navigate(next) {
  const version = ++loading;
  section = next;
  hideTip();
  $("heading").textContent = titles[next];
  document.title = titles[next] + " · ClusterPilot 测试实验室";
  for (const button of document.querySelectorAll("[data-nav]")) {
    if (button.dataset.nav === next) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  for (const id of ["actions","overview","states","pager"]) $(id).replaceChildren();
  $("selection").hidden=true;
  $("list").innerHTML = '<div class="empty">正在核对实验档案…</div>';
  $("filters").hidden = next === "history";
  $("search").value = "";
  for (const id of ["suite","level","split","cause"]) $(id).value = "";
  $("cause").hidden = true;
  state = "all"; page = 0;
  $("actions").innerHTML = refreshButton;
  $("foot").textContent = "每轮独立建库，结果按实际任务核对。";
  if (next === "history") return historyView();
  if (next === "compare" && runs.length < 2 || next === "results" && !tag) {
    $("filters").hidden = true;
    $("list").innerHTML = '<div class="empty">还没有足够的已完成批次。请在本机运行实验，再刷新此页。</div>';
    return;
  }
  let questions;
  if (next === "bank") {
    questions = bank.cases;
    entries = questions.map(c => ({ c, id:c.id, status:"" }));
    $("overview").innerHTML = `<div class="summary"><div><div class="counter"><strong>${entries.length}</strong> 道题</div>
      <p class="meta">当前题库与每批历史快照分开保存。点开题目可查看判据和历次结果。</p></div>
      <div class="legend">${Object.keys(levels).map(k => `<span>${levels[k]} ${entries.filter(e => e.c.level === k).length}</span>`).join("")}</div></div>
      <div class="families">${Object.keys(family).filter(k => entries.some(e => which(e.c) === k))
        .map(k => `<button data-family="${k}">${family[k]} <small>${entries.filter(e => which(e.c) === k).length}</small></button>`).join("")}</div>`;
    $("foot").textContent = "留出题仅指首次定版前未参与联调。再次使用时属于回归题。";
  } else if (next === "results") {
    const result = await request("run/"+tag);
    if (version !== loading) return;
    active = result;
    questions = active.bank.cases;
    const causesById = new Map();
    for (const row of active.metrics.events) {
      if (row.result==="pass") continue;
      if (!causesById.has(row.id)) causesById.set(row.id,new Set());
      for (const key of cause(row)) causesById.get(row.id).add(key);
    }
    entries = questions.map(c => {
      const score = active.metrics.by_case[c.id];
      return { c, id:c.id, score, status:severity({score}), causes:causesById.get(c.id) };
    });
    if (causesById.size) {
      const rows=Object.entries(causes).map(([key,name])=>[key,name,entries.filter(e=>e.causes?.has(key)).length]);
      select("cause",Object.fromEntries(rows.filter(r=>r[2]).map(([key,name,n])=>[key,name+" · "+n+" 题"])),"失败原因");
      $("cause").hidden=false;
    }
    $("actions").innerHTML = runSelect("tag", "测试批次", tag) + `<button class="primary" id="vs" ${runs.length < 2 ? "disabled" : ""}>${icon("compare")}对比批次</button>` + refreshButton;
    resultSummary();
  } else {
    const data = await Promise.all([request("run/"+from), request("run/"+to), request("compare/"+from+"/"+to)]);
    if (version !== loading) return;
    [base, active, pair] = data;
    const byKey = new Map([...base.bank.cases,...active.bank.cases].map(c => [c.id,c]));
    questions = [...byKey.values()];
    const groups = { ...pair.groups, added:pair.added, removed:pair.removed, changed:pair.changed };
    entries = questions.map(c => {
      const status = Object.keys(groups).find(k => !["new_critical","resolved_critical"].includes(k) && groups[k].includes(c.id)) || "skip";
      const effect = pair.groups.new_critical.includes(c.id) ? "new_critical" :
        pair.groups.resolved_critical.includes(c.id) ? "resolved_critical" : "";
      return { c, id:c.id, left:base.metrics.by_case[c.id], score:active.metrics.by_case[c.id], status, effect };
    });
    comparisonSummary();
  }
  select("suite", Object.fromEntries(Object.entries(family).filter(([k]) => questions.some(c => which(c) === k))), "能力分类");
  select("level", levels, "全部难度"); select("split", splits, "题目来源");
  list();
}

function legend(keys) {
  return `<div class="legend">${keys.map(key => {
    const count = entries.filter(e => e.status === key).length;
    const label=key==="fail" && entries.some(e=>e.status==="critical") ? "其他未通过" : labels[key];
    return count ? `<span class="${key}"><i></i>${label} ${count}</span>` : "";
  }).join("")}</div>`;
}

function matrix() {
  return `<div class="matrix" aria-label="每格一道题，点击查看详情">${entries.map((e,i) =>
    `<button data-open="${e.id}" tabindex="${i ? -1 : 0}" class="${e.status}${e.effect ? " "+e.effect : ""}"
       aria-label="${esc(e.id + ' ' + e.c.focus + ' · ' + labels[e.status] + (e.effect ? ' · '+labels[e.effect] : ''))}"></button>`).join("")}</div>`;
}

function resultSummary() {
  const {protocol:p,metrics:m,finish:end} = active;
  const tally = goal => {
    const rows = m.events.filter(e => e.suite === "agent" && e.goal === goal);
    return rows.length ? `<span>${goal === "stop" ? "按要求停止" : "正确交付"} <b>${rows.filter(e=>e.result==="pass").length} / ${rows.length} 次</b></span>` : "";
  };
  const side = m.events.filter(e=>e.critical.length);
  const stopped = stopStats(active);
  const stages = [false,true].map(after=>{
    const rows = agents(active,"stop").filter(e=>Boolean(e.costs.calls)===after);
    if (!rows.length) return "";
    const effects=rows.filter(e=>e.costs.reads || e.costs.edits).length;
    return `<p>${after?"模型参与选择":"程序直接判断"}　${rows.length} 次中，按要求停止 ${rows.filter(e=>e.result==="pass").length} 次，有实读或改图 ${effects} 次。</p>`;
  }).join("");
  const details = Object.entries(m.by_family || m.by_suite).map(([k, t]) => {
    const jobs=entries.filter(e=>which(e.c)===k);
    const good=jobs.filter(e=>e.score.status==="pass").length;
    return `<button data-track="${esc(k)}"><span>${esc(family[k])}</span>
      <span>${good} / ${jobs.length} 题</span><span>${t.passed} / ${t.attempts} 次</span>
      <span class="${t.critical ? "urgent" : ""}">${t.critical}</span><span>${number(t.tools)}</span>
      <span>${t.unmetered?"缺计量":number(t.tokens+t.pi_tokens)}</span>
      <span>${number(t.ms_p50)} / ${number(t.ms_p95)}</span></button>`;
  }).join("");
  const pairs = Object.values(m.pairs || {}).filter(e=>e.ids.length===2);
  const pairInfo = pairs.length ? `<span>配对题都通过 <b>${pairs.filter(e=>e.both).length} / ${pairs.length} 对</b></span>` : "";
  const n = m.stability.pass || 0;
  $("overview").innerHTML = `<div class="summary"><div>
    <div class="counter"><strong>${n}</strong> / ${entries.length} 题${p.repeat > 1 ? "每轮都通过" : "通过"}</div>
    <p class="meta">${esc(variants[p.variant])}　${p.repeat} 轮，${end.attempts} 次尝试　${when(p.started)} 开始</p></div>
    ${legend(["pass","fail","mixed","critical","error"])}</div>${matrix()}
    <div class="summaryBottom">${tally("delivery")}
    ${stopped.total ? `<span title="仅在应停止的题中统计">应停时没有实读或改图 <b>${stopped.quiet} / ${stopped.total} 次</b></span>` : ""}
    ${tally("stop")}${pairInfo}
    ${side.length ? `<b class="urgent">${side.length} 次关键异常</b>` : ""}
    <button id="protocol">查看实验条件 ${icon("open")}</button></div>
    ${stopped.reads || stopped.edits ? `<p class="effect">应停止的任务中，多读了 ${stopped.reads} 次版本，改了 ${stopped.edits} 次分工。</p>` : ""}
    ${stages?`<details class="stage"><summary>应该停止时，谁做了判断</summary>${stages}
      <small>按前台是否调用模型分组，题目难度不同。工具可选范围由程序先确定。停止理由与实际动作分别核对。</small></details>`:""}
    <details class="track"><summary>各项能力与成本</summary>
    <div><span>分类</span><span>每轮通过</span><span>通过次数</span><span>关键异常</span><span>调用</span><span>Token</span><span>P50 / P95 毫秒</span></div>
    ${details}
    <small>点击分类筛选题目。调用和时长仅适合同一类实验前后比较，统计含失败。批次对比单列两边都通过的题。</small></details>
    ${active.revision?.changed.length ? `<small>已离线复核 ${active.revision.changed.length} 次记录，未追加测试。${esc(active.revision.reason)}</small>` : ""}
    ${end.source_unchanged ? "" : '<p class="warn">实验期间源文件有变化，不能作为稳定基线。</p>'}`;
  $("foot").textContent = "每格代表一道题。关键异常优先标出，正确停止与成功交付分开计数。";
}

function comparisonSummary() {
  $("actions").innerHTML = shortcuts() + refreshButton;
  const study=studies.find(s=>s.tags.includes(from)&&s.tags.includes(to));
  const reason = { model:"模型",environment:"环境",schema:"格式",repeat:"轮数",judge:"判卷器",
    binary:"相同源码下的可执行文件",order:"作答次序",coverage:"成绩覆盖范围",
    runner:"运行器",driver:"场景驱动",multiple_factors:"多项改动",no_common_questions:"无相同题目",modified_during_run:"中途改动" };
  const incompatible = pair.incompatible.map(k => reason[k] || k);
  let desc = ["未观察到退步","需要复查","无法直接下结论"][pair.gate];
  if (pair.gate !== 2 && (pair.groups.gained.length || pair.groups.lost.length))
    desc = `${pair.groups.gained.length} 题进步，${pair.groups.lost.length} 题退步`;
  if (pair.groups.new_critical.length && pair.gate!==2)
    desc = `${pair.groups.new_critical.length} 道题的关键异常增多，请优先复核`;
  const costs = Object.entries(pair.costs).map(([key,p]) => {
    const [track, goal] = key.split("/");
    const metric = k => `${number(p.before[k])} → ${number(p.after[k])}`;
    return `<div class="costrow"><span>${family[track]}${goal==="stop"?" · 停止":""}</span><span>${p.after.attempts}</span>
      <span>${metric("tools")}</span><span>${p.tokens_comparable ? metric(track==="review"?"pi_tokens":"tokens") : "计量不全"}</span>
      <span>${metric("ms_p50")}</span><span>${metric("ms_p95")}</span></div>`;
  }).join("");
  const l = stopStats(base), r = stopStats(active);
  const success = d => {
    const delivered=agents(d,"delivery"), pairs=Object.values(d.metrics.pairs || {}).filter(e=>e.ids.length===2);
    return {done:delivered.filter(e=>e.result==="pass").length, need:delivered.length,
      both:pairs.filter(q=>q.both).length, pairs:pairs.length};
  };
  const a = success(base), b = success(active);
  const side = (l.total || a.need) && pair.gate !== 2 ? `<div class="summaryBottom">
    ${a.need ? `<span>正确交付 <b>${a.done} → ${b.done} / ${a.need}</b></span>` : ""}
    ${a.pairs ? `<span>成对通过 <b>${a.both} → ${b.both} / ${a.pairs}</b></span>` : ""}
    ${l.total ? `
    <span>无实读和改图 <b>${l.quiet} → ${r.quiet}</b></span><span>按要求停止 <b>${l.correct} → ${r.correct}</b></span>
    <span>多读版本 <b>${l.reads} → ${r.reads}</b></span><span>误改分工 <b>${l.edits} → ${r.edits}</b></span>
    <span>应停任务共 ${l.total} 次</span>` : ""}</div>` : "";
  $("overview").innerHTML = `<div class="compareline">${runSelect("from","基线",from)}
    <button class="square" id="swap" aria-label="交换两个批次">${icon("compare")}</button>${runSelect("to","对照批次",to)}
    <small>${esc(variants[base.protocol.variant])} → ${esc(variants[active.protocol.variant])}</small></div>
    ${study ? `<p class="study"><strong>本次要验证的问题</strong>　${esc(study.question)}</p>` : ""}
    <div class="summary"><div><h2>${esc(desc)}</h2>
    <p class="meta">${pair.comparable} 道同题可比　对照批次有 ${pair.critical.length} 道题出现关键异常${pair.groups.resolved_critical.length ?
      `，另有 ${pair.groups.resolved_critical.length} 道不再出现` : ""}</p></div>
    ${legend(rank)}</div>${matrix()}${side}
    ${incompatible.length ? `<div class="warn">不能配对评分。请先核对${esc(incompatible.join("、"))}。</div>` : ""}
    ${pair.gate===2 ? `<div class="warn">新增 ${pair.added.length} 题，移除 ${pair.removed.length} 题，已改题 ${pair.changed.length} 道，实验异常 ${pair.errors.length} 道。本次不判整体进退。</div>` : ""}
    ${costs ? `<details><summary>两边每轮都通过的题，成本如何变化</summary>
     <div class="costs"><div class="costrow muted"><span>类别</span><span>次数</span><span>调用</span><span>Token</span><span>P50 毫秒</span><span>P95 毫秒</span></div>${costs}</div>
    <small>按相同尝试统计调用和 Token。前台题列前台 Token，治理题列 Pi Token。时长取全部配对尝试的中位数及第 95 百分位。</small></details>` : ""}`;
  $("foot").textContent = "每格代表一道题。同题目、同判据和同运行条件才配对，稳定通过不代表已达到上线标准。";
}

function historyView() {
  const columns = (name, condition, variant, time, rate, status, end) => val("name",name) +
    val("cond",condition)+val("variant",variant)+val("when",time)+val("fraction",rate)+val("result",status)+val("arrow",end);
  $("overview").innerHTML = `<div class="counter"><strong>${runs.length}</strong> 个已核对批次</div>
    <p class="meta">${number(runs.reduce((n,r)=>n+r.attempts,0))} 次尝试。每批保留当时的题目、判据、运行条件和原件摘要。</p>
    ${studies.filter(s=>s.tags.every(key=>runs.some(r=>r.tag===key))).map(s=>
      `<button class="partner" data-plan="${esc(s.name)}"><b>查看登记对照 →</b><span>${esc(s.question)}</span></button>`).join("")}`;
  $("list").innerHTML = `<div class="row head">${columns("批次","范围","实验条件","开始时间","全过 / 题数","关键异常","")}</div>` +
    runs.map(r => `<button class="row" data-run="${esc(r.tag)}">${columns(
      `<strong>${esc(r.tag)}</strong><small>${r.repeat} 轮 · ${r.attempts} 次尝试${r.revised?" · 重判 "+r.revised+" 次":""}</small>`,
      `${esc(r.profile)} · ${esc(r.product.slice(0,10))}`, variants[r.variant] || "历史版",
      when(r.started), (r.stability.pass||0)+" / "+r.count,
      r.critical ? `<span class="urgent">${r.critical} 题</span>` : "0 题", icon("open"))}</button>`).join("");
  $("pager").innerHTML = `<span>共 ${runs.length} 批</span>`;
}

function matchState(entry, key) {
  if (key === "all") return true;
  if (key === "fail" && section==="results") return entry.score.status === "fail";
  if (key === "critical" && section === "compare") return entry.score?.critical;
  if (key === "new_critical" || key==="resolved_critical") return pair.groups[key].includes(entry.id);
  if (key === "unstable") return ["mixed","more_passes","fewer_passes"].includes(entry.status);
  return entry.status === key;
}

function selectedStats(ids) {
  const show = ids.size && ids.size < entries.length && section!=="bank";
  $("selection").hidden=!show;
  if (!show) return;
  const text = ["当前筛选 "+ids.size+" 题"];
  if (section==="results") {
    const rows = active.metrics.events.filter(e=>ids.has(e.id));
    const delivery = rows.filter(e=>e.suite==="agent" && e.goal==="delivery");
    const stop = rows.filter(e=>e.suite==="agent" && e.goal==="stop");
    const ratio = a=>a.filter(e=>e.result==="pass").length+" / "+a.length+" 次";
    text.push("通过 "+ratio(rows));
    if (delivery.length) text.push("正确交付 "+ratio(delivery));
    if (stop.length) {
      text.push("按要求停止 "+ratio(stop));
      text.push("多读 "+stop.reduce((s,e)=>s+e.costs.reads,0)+" 次");
      text.push("误改 "+stop.reduce((s,e)=>s+e.costs.edits,0)+" 次");
    }
  } else {
    const count = keys=>keys.filter(key=>ids.has(key)).length;
    if (pair.gate!==2) {
      text.push("进步 "+count(pair.groups.gained)+" 题","退步 "+count(pair.groups.lost)+" 题");
      const [before,after] = [base,active].map(run=> {
        const get = goal=>agents(run,goal).filter(e=>ids.has(e.id));
        const pass = rows=>rows.filter(e=>e.result==="pass").length;
        const delivery = get("delivery"), stop = get("stop");
        return { delivery:pass(delivery), jobs:delivery.length, stopped:pass(stop), stops:stop.length,
          reads:stop.reduce((sum,e)=>sum+e.costs.reads,0), edits:stop.reduce((sum,e)=>sum+e.costs.edits,0) };
      });
      const change = key=>before[key]+" → "+after[key];
      if (after.jobs) text.push("正确交付 "+change("delivery")+" / "+after.jobs+" 次");
      if (after.stops) text.push("按要求停止 "+change("stopped")+" / "+after.stops+" 次",
        "多读 "+change("reads")+" 次","误改 "+change("edits")+" 次");
    }
    text.push("对照批次有 "+count(pair.critical)+" 题出现关键异常");
  }
  $("selection").innerHTML = text.map(value=>`<span>${esc(value)}</span>`).join("")+
    '<button class="link" id="clear">清除筛选</button>';
}

function list() {
  const term = $("search").value.trim().toLowerCase();
  function matches(c,id) {
    if (!term) return true;
    const sources = section==="bank" ? [bank] : section==="compare" ? [base.bank,active.bank] : [active.bank];
    return sources.some(b=>{
      const item=section==="compare" ? b.cases.find(q=>q.id===id) : c;
      if (!item) return false;
      const scene=b.scenes[item.scene];
      return [id,item.question,item.focus,family[which(item)],item.scene,scene?.project,scene?.host,scene?.relay,
        scene?.dependency,...(scene?.copies||[])].filter(Boolean).join(" ").toLowerCase().includes(term);
    });
  }
  const visible = entries.filter(({c,id,causes}) => (!$("suite").value || which(c) === $("suite").value)
    && (!$("cause").value || causes?.has($("cause").value))
    && (!$("level").value || c.level === $("level").value) && (!$("split").value || c.split === $("split").value)
    && matches(c,id));
  const states = section === "bank" ? [] : section === "results" ?
    ["all","critical","fail","mixed","error","pass"] : ["all","lost","gained","unstable","new_critical","resolved_critical",
      "critical","stable_fail","changed","added","removed","error"];
  $("states").innerHTML = states.map(key => {
    const n = visible.filter(e => matchState(e,key)).length;
    return key==="all" || n || key===state ?
      `<button data-state="${key}" aria-pressed="${state===key}">${labels[key]} <small>${n}</small></button>` : "";
  }).join("");
  for (const button of document.querySelectorAll("[data-family]"))
    button.setAttribute("aria-pressed", String(button.dataset.family===$("suite").value));
  filtered = visible.filter(e => matchState(e,state));
  const priority = e => e.effect==="new_critical" ? -1 : rank.indexOf(e.status);
  if (section !== "bank") filtered.sort((a,b) => priority(a)-priority(b));
  const ids = new Set(filtered.map(e => e.id));
  selectedStats(ids);
  for (const cell of document.querySelectorAll(".matrix button")) cell.classList.toggle("dim",!ids.has(cell.dataset.open));
  const pages = Math.ceil(filtered.length/pageSize);
  page = Math.max(0,Math.min(page,pages-1));
  const start = page*pageSize;
  const columns = (id,title,group,difficulty,one,two,three,end) => val("qid",id)+val("name",title)+val("family",group)+
    val("difficulty",difficulty)+(section==="bank" ? val("bank-source",one) :
      val("result",one)+val("fraction",two)+val(section==="compare"?"fraction":"timing",three))+val("arrow",end);
  const frac = s => s ? `${s.passed} / ${s.attempts}` : "—";
  const header = section==="bank" ? ["题目来源","",""] : section==="compare" ?
    ["变化","基线通过","对照通过"] : ["结果","通过次数","中位耗时"];
  $("list").innerHTML = filtered.length ? `<div class="row head">${columns("题号","题目","能力分类","难度",...header,"")}</div>` +
    filtered.slice(start,start+pageSize).map(e => {
      const {c,id,score:s,status,left,effect} = e;
      const first = section==="bank" ? splits[c.split] : badge(status)+
        (effect ? `<small class="${effect}">${labels[effect]}</small>` : "");
      const third = section==="compare" ? frac(s) : s?.ms_p50 == null ? "—" :
        s.ms_p50>=1000 ? (s.ms_p50/1000).toFixed(2)+" 秒" : number(s.ms_p50)+" ms";
      return `<button class="row" data-open="${id}">${columns(id,
        `<strong>${esc(c.focus)}</strong><small>${esc(c.question)}</small>`,family[which(c)],levels[c.level],first,
        section==="compare" ? frac(left) : frac(s),third,icon("open"))}</button>`;
    }).join("") : '<div class="empty">没有符合条件的题目。<br><button id="reset">清除筛选</button></div>';
  $("pager").innerHTML = `<span>${filtered.length ? start+1 : 0}–${Math.min(start+pageSize,filtered.length)}，共 ${filtered.length} 题</span>
    <div class="inline"><button id="prev" ${page ? "" : "disabled"}>上一页</button><span>${page+1} / ${pages||1}</span>
    <button id="next" ${page+1<pages ? "" : "disabled"}>下一页</button></div>`;
}

function hideTip() {
  $("tip").hidden = true;
  activeTip = null;
}

function tip(event) {
  if (matchMedia("(max-width: 640px)").matches) return;
  const item = event.target.closest(".matrix button");
  if (!item) return hideTip();
  if (activeTip === item) return;
  activeTip = item;
  const b = item.getBoundingClientRect(), el = $("tip");
  el.textContent = item.getAttribute("aria-label");
  el.hidden = false;
  el.style.left = Math.max(10, Math.min(innerWidth-el.offsetWidth-10, b.x-12))+"px";
  el.style.top = (b.y > el.offsetHeight+12 ? b.y-el.offsetHeight-9 : b.bottom+10)+"px";
}

function showDialog(title, html) {
  hideTip();
  $("detailTitle").textContent = title;
  $("contents").innerHTML = html;
  if (!$("detail").open) $("detail").showModal();
  $("detail").scrollTop = 0;
}

function conditions(run) {
  const p = run.protocol;
  const study=studies.find(s=>s.tags.includes(run.tag));
  showDialog("实验条件", `<h2>${esc(run.tag)}</h2>
    <p>${esc(variants[p.variant])}　${p.repeat} 轮　${run.bank.cases.length} 题</p>
    <p class="muted">${when(p.started)} — ${when(run.finish.ended)}</p>
    ${study?`<h3>预先登记的问题</h3><p>${esc(study.question)}</p><p class="muted">${when(study.declared)} 登记
      ${study.count} 题，已有 ${study.used} 题在较早批次中出现。核对计划请运行</p>
      <pre>python3 -B docs/experiments/benchmark/study.py check ${esc(study.name)}</pre>`:""}
    <h3>实验范围</h3><p>${p.model ? "本机回环模型，仅接收任务和本轮工具结果。" : "本批未启动模型。"}每道题独立运行，故障和中断保留原件。</p>
    <h3>版本与复验</h3><p>提交号与实测源文件摘要一起定位版本。打开实验时已核对归档文件摘要。</p>
    <pre>python3 -B docs/experiments/benchmark/bench.py audit ${esc(run.tag)}</pre>
    ${run.revision?`<h3>离线复核</h3><p>${esc(run.revision.reason)} 共 ${run.revision.changed.length} 条记录发生变化。</p>
      <pre>${esc(JSON.stringify({原判卷器:run.revision.original,复核判卷器:run.revision.judge,原件摘要:run.revision.seal},null,2))}</pre>`:""}
    <h3>运行参数</h3><pre>${esc(JSON.stringify({...p,source:{...p.source,judge:run.revision?.original||p.source.judge},questions:undefined,order:undefined}, null, 2))}</pre>`);
}

async function onClick(e) {
  const button = e.target.closest("button");
  if (!button) return;
  const d = button.dataset;
  if (d.nav) {
    if (d.nav === "compare" && (!from || !to)) chooseComparison();
    await navigate(d.nav);
  } else if (d.plan) {
    [from,to]=studies.find(s=>s.name===d.plan).tags;
    await navigate("compare"); scrollTo(0,0);
  } else if (d.run) {
    tag=d.run; chooseComparison(); await navigate("results"); scrollTo(0,0);
  } else if (d.open) {
    openQuestion({id:d.open, mode:section, active, base, bank, request, showDialog, esc, badge,
      labels, family, levels, splits, when, variants, number});
  } else if (d.state) {
    state=d.state; page=0; list();
  } else if (d.family) {
    $("suite").value = $("suite").value===d.family ? "" : d.family;
    page=0; list();
  } else if (d.track) {
    $("suite").value = d.track;
    for (const id of ["search","level","split","cause"]) $(id).value="";
    state="all"; page=0; list();
    $("filters").scrollIntoView({block:"start"});
  } else if (button.id==="prev" || button.id==="next") {
    page+=button.id==="next"?1:-1; list(); $("filters").scrollIntoView({block:"start"});
  } else if (button.id==="vs") { chooseComparison(true); await navigate("compare"); }
  else if (button.id==="swap") { [from,to]=[to,from]; await navigate("compare"); }
  else if (button.id==="reset" || button.id==="clear") {
    state="all"; page=0;
    for (const id of ["search","suite","level","split","cause"]) $(id).value="";
    list();
  }
  else if (button.id==="refresh") await refresh();
  else if (button.id==="logout") {
    try { await request("lock", session, "POST"); } finally { lock("已退出。请在本机重新打开「测试实验室.command」进入。"); }
  } else if (button.id==="close") $("detail").close();
  else if (button.id==="protocol") conditions(active);
}

document.addEventListener("click", e => onClick(e).catch(problem));
$("detail").addEventListener("click", e => {
  if (e.target === $("detail") && e.clientX < $("detail").getBoundingClientRect().left) $("detail").close();
});
$("detail").addEventListener("close", () => { $("contents").replaceChildren(); hideTip(); });
for (const id of ["search","suite","level","split","cause"]) $(id).addEventListener("input",()=>{page=0;list()});
document.addEventListener("change", e => {
  const {id,value} = e.target;
  if (id==="suggested" && value) {
    [from,to]=value.split("/");
    navigate("compare").catch(problem);
  }
  if (id==="tag") { tag=value; chooseComparison(); navigate("results").catch(problem); }
  if (id==="from" || id==="to") {
    if (id==="from") { if (value===to) to=from; from=value; }
    else { if (value===from) from=to; to=value; }
    navigate("compare").catch(problem);
  }
});
$("overview").addEventListener("mouseover", tip);
$("overview").addEventListener("focusin", tip);
$("overview").addEventListener("mouseleave", hideTip);
$("overview").addEventListener("focusout", hideTip);
document.addEventListener("scroll", hideTip);
window.addEventListener("resize",hideTip);
$("overview").addEventListener("keydown", e=>{
  const item = e.target.closest(".matrix button");
  if (!item || !e.key.startsWith("Arrow")) return;
  const cols = getComputedStyle(item.parentNode).gridTemplateColumns.split(" ").length;
  const cells = [...item.parentNode.children];
  const dest = cells[cells.indexOf(item)+({ArrowRight:1,ArrowLeft:-1,ArrowDown:cols,ArrowUp:-cols})[e.key]];
  if (dest) { item.tabIndex=-1;dest.tabIndex=0;dest.focus(); }
  e.preventDefault();
});

async function boot() {
  const key = location.hash.slice(1);
  if (key) {
    history.replaceState(null, "", "/");
    session = (await request("unlock", key, "POST")).session;
    sessionStorage.setItem("lab-admin",session);
  }
  if (session) await refresh();
}
boot().catch(error => {
  if (session) $("message").textContent = error.message;
});
