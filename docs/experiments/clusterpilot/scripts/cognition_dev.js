// This module is served solely by the loopback experiment viewer, never by
// the workspace. Authenticate at this origin before switching to the other.
async function start() {
  const link = /^#([\w-]{43}):([1-9]\d{0,4}):([a-f0-9]{32})?$/.exec(location.hash);
  history.replaceState(null, "", "/start");
  if (!link || Number(link[2]) > 65535) throw Error();
  const [, once, port, key] = link;
  const reply = await fetch("/api/unlock", {
    method: "POST", headers: {"X-Benchmark-Admin": once}, credentials: "omit",
    cache: "no-store", redirect: "error"
  });
  if (!reply.ok) throw Error();
  sessionStorage.setItem("lab-admin", (await reply.json()).session);
  const view = key ? "" : "?view=atlas";
  location.replace(`http://127.0.0.1:${port}/${view}#dev:${location.port}:${key || ""}`);
}

if (location.pathname === "/start") {
  start().catch(() => {
    document.querySelector("[role=status]").textContent =
      "入口已用过、已过期，或浏览器无法保存会话。请重新运行本机开发版启动器。";
  });
} else if (location.pathname === "/from-workspace") {
  document.getElementById("message").textContent = sessionStorage.getItem("lab-admin")
    ? "正在核对本机实验档案…"
    : "没有有效的管理员会话。请重新运行开发版启动器或单独打开「测试实验室.command」。";
  for (const parent of document.querySelectorAll(".account, #lock")) {
    const back = document.createElement("button");
    back.type = "button";
    back.className = "return-workspace";
    back.textContent = "返回工作区";
    back.onclick = () => history.back();
    parent.append(back);
  }
  // Recheck the session even after restoring a page from browser history.
  addEventListener("pagehide", () => { document.body.hidden = true; });
  addEventListener("pageshow", event => { if (event.persisted) location.reload(); });
}
