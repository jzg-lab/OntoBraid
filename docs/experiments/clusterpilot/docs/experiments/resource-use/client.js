"use strict";

const run = document.getElementById("run");
const info = document.getElementById("info");
const table = document.getElementById("out");

async function call(path, data) {
  const response = await fetch(path, data ? {
    method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)
  } : {});
  if (!response.ok) throw new Error("request failed");
  return response.json();
}

async function replay() {
  run.disabled = true;
  info.textContent = "正在重建工作区、重放工具动作并中断模型回复…";
  const index = new Map(Array.from(table.rows, r => [r.cells[0].textContent, r]));
  const responses = await call("/replay", Array.from(index.keys()));
  for (const {request, state, branch, commit} of responses) {
    const row = index.get(request);
    if (!row || (state === "已核实") !== Boolean(branch && commit)) throw new Error("inconsistent result");
    index.delete(request);
    const ok = state === "已核实";
    row.cells[3].textContent = ok ? branch : "";
    row.cells[4].textContent = ok ? commit : "";
    row.cells[5].textContent = state;
    if (ok) row.className = "match";
    row.cells[5].className = ok ? "ok" : "muted";
  }
  if (index.size) throw new Error("incomplete");
  await new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve)));
  const visible = Array.from(table.rows, row => {
    const [request, , , branch, commit, state] = Array.from(row.cells, c => c.innerText);
    return {request, branch, commit, state};
  });
  const {count} = await call("/ack", visible);
  const confirmed = visible.filter(r => r.state === "已核实").length;
  info.textContent = count + " 个请求逐项核对通过。" + confirmed + " 个显示已核实版本，" +
    (count - confirmed) + " 个未显示版本。模型均未生成最终回答。";
  run.textContent = "页面已回传结果";
}

function failed() {
  info.textContent = "未完成核对。请查看本次本机实验进程的记录。";
  info.className = "fail";
}

call("/requests").then(data => {
  for (const {request, title, stage} of data) {
    const row = table.insertRow();
    for (const text of [request, title, stage, "", "", "待执行"]) row.insertCell().textContent = text;
  }
  info.textContent = "只读核对站点的发布副本。回复刻意打乱顺序，按请求号对应到站点。";
  run.disabled = false;
  run.onclick = () => replay().catch(failed);
}).catch(failed);
