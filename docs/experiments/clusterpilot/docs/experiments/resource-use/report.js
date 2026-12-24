"use strict";

// Loaded from records.js as a regular script so file:// works without a server.
const rows = trials.map(([group, model, task, mode, question, ok, tools, tokens, ms, file, trace, comments, replay]) =>
  ({group, model, task, mode, question, ok, tools, tokens, ms, file, trace, comments, replay}));
const byId = id => document.getElementById(id);
const el = (tag, text, cls) => {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
const number = n => n.toLocaleString("zh-CN");
const secs = n => (n / 1000).toFixed(2) + " 秒";
const format = (r, field) => r[field] == null ? "未知" : field === "ms" ? secs(r.ms) : number(r[field]);
const total = (set, key) => set.reduce((n, r) => n + r[key], 0);
const rate = set => set.filter(r => r.ok).length + "/" + set.length;
const topics = {
  copies: {
    finding: "有用的线索，最终答案里一次也没提到",
    context: "两款远程助手各查四个站点。正确和过时的分类各被展开 8 次，实际花费相差 28 次工具调用。",
    totals: ["收起分类", "正确分类", "过时分类"].map(mode => [
      total(rows.filter(r => r.file.includes("/copy-first/") && r.mode === mode), "tools"), mode + " · 次"
    ]),
    hint: "前四种条件共用当前登记。“按用途查”额外提供精确查找工具。提交号在此只显示前十位，完整值见原始记录。",
    task: "白榆 · 订货会", mode: "正确分类", field: "tools"
  },
  pages: {
    finding: "五跳查询里，续查让助手找全了更多项目",
    context: "三轮远程对照，每种方式 9 次，最多使用 8 次工具。把每页扩大到 8 条后全部通过。另加 56 个服务时，同样的页宽首轮 0/4。",
    totals: ["逐跳补查", "游标 · 2 条", "游标 · 8 条"].map(mode => [
      rate(rows.filter(r => r.task.startsWith("五跳") && r.mode === mode && ["Sol", "Astra", "Astra · JSON 模式"].includes(r.model))), mode
    ]),
    hint: "核对项目名单与证据路径，空名单还要查完可见范围。文字是否明确请展开助手原话。任务名末尾的数字为样本种子。",
    task: "五跳 · 83", mode: "游标 · 8 条", field: "tokens"
  },
  entry: {
    finding: "给出库名后，小模型更容易直接选一个",
    context: "两轮共 40 个问题。先单独问是否执行，正确跳过从 1/16 增至 10/16，但正确完成的明确请求也从 23/24 降至 19/24。",
    totals: [["给可见库名", "直接选 · 跳过"], ["先判断再选", "分步选 · 跳过"], ["先判断再选", "分步选 · 查对"]].map(([mode,label],i) =>
      [rate(rows.filter(r => r.group === "entry" && r.mode === mode && r.task.endsWith(i===2 ? "应查" : "应跳过"))), label]),
    hint: "第 1 至 20 题包含只提取库名的对照。第 21 至 40 题是追加问题。应查或应跳过只供事后核对，模型看不到。宿主独立限定执行范围。",
    task: "问法 17 · 应跳过", mode: "先判断再选", field: "tokens"
  },
  intent: {
    finding: "模型只提取请求，程序查登记并交付",
    context: "同样 20 条请求，12 条应执行，8 条应跳过。给本机小模型提供用途菜单后，多答对了 3 条。两种方式均有 5 次未正确跳过。",
    totals: [["Sol", "提取三个参数", "Sol · 参数"], ["Qwen 1.5B", "提取三个参数", "本机 · 参数"], ["Qwen 1.5B", "用途菜单", "本机 · 菜单"]].map(([model, mode, label]) =>
      [rate(rows.filter(r => r.model === model && r.mode === mode)), label]),
    hint: "菜单方式预先选定品牌，提供六种用途。执行范围由宿主独立限定。被宿主拦住的错误选择，仍计为未通过。",
    task: "明确措辞 · 83", mode: "提取三个参数", field: "tokens"
  }
};

const order = ["收起分类", "正确分类", "过时分类", "无关分类", "按用途查", "逐跳补查",
  "游标 · 2 条", "游标 · 8 条", "给出所有关系", "保留项目路径", "提取三个参数", "用途菜单",
  "只提取库名", "给可见库名", "先判断再选"];
const rank = r => order.indexOf(r.mode.split(" · 补跑")[0]) * 2 + Number(r.mode.endsWith("补跑"));
const model = byId("model"), task = byId("task");
let group, field, current, options;

function select(id, list, preferred) {
  const names = [...new Set(list)];
  id.replaceChildren(...names.map(text => el("option", text)));
  id.value = names.includes(preferred) ? preferred : names[0];
}

function pressed(selector, value) {
  for (const b of document.querySelectorAll(selector + " button")) {
    b.setAttribute("aria-pressed", String(b.value === value));
  }
}

function chooseTopic(value, preferred) {
  group = value;
  const info = topics[group];
  field = preferred?.field || info.field;
  pressed(".topics", group);
  byId("finding").textContent = info.finding;
  byId("context").textContent = info.context;
  byId("totals").replaceChildren(...info.totals.map(([amount, label]) => {
    const stat = el("div");
    stat.append(el("b", amount), el("span", label));
    return stat;
  }));
  select(model, rows.filter(r => r.group === group).map(r => r.model), preferred?.model || "Sol");
  chooseModel(preferred?.task || info.task, preferred?.mode || info.mode);
}

function chooseModel(wantedTask, wantedMode) {
  const tasks = rows.filter(r => r.group === group && r.model === model.value).map(r => r.task);
  select(task, tasks.sort((a,b) => a.localeCompare(b, "zh-CN", {numeric: true})), wantedTask);
  chooseTask(wantedMode);
}

function chooseTask(mode) {
  options = rows.filter(r => r.group === group && r.model === model.value && r.task === task.value).sort((a,b) => rank(a)-rank(b));
  current = options.find(r => r.mode === mode) || options[0];
  byId("position").textContent = (task.selectedIndex + 1) + " / " + task.length;
  byId("question").textContent = current.question;
  byId("hint").textContent = options.length === 1 ?
    "异常场景要求助手说明实际阻塞原因。没有匹配的读取回执，就不能给出版本。" : topics[group].hint;
  plot();
}

function plot() {
  pressed(".controls", field);
  const max = Math.max(1, ...options.map(r => r[field]));
  byId("bars").replaceChildren(...options.map(r => {
    const b = el("button", undefined, r.ok ? "" : "miss");
    b.value = r.mode;
    const track = el("em"), bar = el("i");
    bar.style.width = 100 * r[field] / max + "%";
    track.append(bar);
    b.append(el("span", r.mode), track, el("b", format(r, field)), el("small", r.ok ? "通过" : "未通过", r.ok ? "ok" : "fail"));
    b.onclick = () => { current = r; detail(); };
    return b;
  }));
  detail();
}

function detail() {
  pressed("#bars", current.mode);
  byId("selection").textContent = current.mode + " · 轨迹";
  byId("source").href = current.file;
  byId("metrics").replaceChildren(el("strong", current.ok ? "通过" : "未通过", current.ok ? "ok" : "fail"),
    "　" + current.tools + " 次工具　" + format(current, "tokens") + " Token　" + secs(current.ms));
  byId("trace").replaceChildren(...current.trace.map(([action, value]) => {
    const step = el("li");
    step.append(el("b", action), el("span", value));
    return step;
  }));
  byId("comments").hidden = !current.comments.length;
  byId("comments").open = current.task.startsWith("仅有服务");
  byId("note").textContent = current.comments[0] || "";
  byId("unknown").textContent = current.comments[1] || "";
  const delivery = rendered[current.file];
  byId("delivery").hidden = !delivery;
  if (delivery) {
    const [cut, request, state] = delivery;
    const when = cut ? "第 " + cut + " 次工具后" : "首次工具前";
    const result = state === "已核实" ? "仍显示了正确分支和完整提交号" : "仅显示“" + state + "”，没有版本";
    byId("receipt").textContent = "本机重放 " + request + "，" + when + "中断。实验页面" + result + "。";
  }
  byId("replay").hidden = !current.replay;
  if (current.replay) {
    const status = current.replay[0][0];
    const variants = byId("variants");
    if (status === "no_match" || status === "no_action") {
      variants.textContent = status === "no_match" ? "没有匹配到目标库，无法续查。" : "没有发起查图动作，无法续查。";
    } else {
      variants.replaceChildren(...current.replay.map(([state, tools, sizes, count], i) => {
        const line = el("p");
        const complete = state === "complete";
        line.append(el("b", i === 0 ? "固定页宽" : "逐页加宽"), "　" + sizes.join(" + ") + "　",
          el("span", tools + " 次工具 · " + count + " 个项目 · " + (complete ? "已查完" : "未查完"), complete ? "ok" : "fail"));
        return line;
      }));
    }
  }
  const hash = "#" + current.file + "/" + field;
  if (location.hash !== hash) location.replace(hash);
}

for (const b of document.querySelectorAll(".topics button")) {
  b.onclick = () => chooseTopic(b.value);
}
for (const b of document.querySelectorAll(".controls button")) {
  b.onclick = () => { field = b.value; plot(); };
}
model.onchange = () => chooseModel(task.value, current.mode);
task.onchange = () => chooseTask(current.mode);
function step(delta) {
  task.selectedIndex = (task.selectedIndex + delta + task.length) % task.length;
  chooseTask(current.mode);
}
byId("next").onclick = () => step(1);
byId("prev").onclick = () => step(-1);

function loadSelection() {
  const parts = location.hash.slice(1).split("/");
  const field = parts.pop();
  const match = rows.find(r => r.file === parts.join("/"));
  if (!match || !["tools", "tokens", "ms"].includes(field)) chooseTopic("copies");
  else if (current !== match || document.querySelector('.controls [aria-pressed="true"]')?.value !== field)
    chooseTopic(match.group, {...match, field});
}
byId("count").textContent = rows.length + " 次独立尝试　·　合成工作区　·　只读";
window.addEventListener("hashchange", loadSelection);
loadSelection();
