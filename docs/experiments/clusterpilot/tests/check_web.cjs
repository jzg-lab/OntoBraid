// Local HTTPS fixture only. Each context and authenticator is disposable.
const {createRequire} = require("node:module");
const {chromium} = createRequire(require.resolve("../ui/package.json"))("playwright");
const {resolve} = require("node:path");
const fs = require("node:fs");
const assert = require("node:assert/strict");
const {site, ticket, code} = JSON.parse(fs.readFileSync(0, "utf8"));
assert(/^https:\/\/localhost:\d+$/.test(site));
const shots = process.env.CP_WEB_SCREENSHOTS;
const faults = [];
const capture = async (page, view) => {
  assert(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth), view + " overflow");
  if (shots) await page.screenshot({path:resolve(shots, view + ".png"), fullPage:true, animations:"disabled"});
};

async function testPage(browser, mobile, origin=site) {
  const context = await browser.newContext({
    ignoreHTTPSErrors:true, viewport:mobile ? {width:375,height:812} : {width:1280,height:890}
  });
  const page = await context.newPage();
  page.setDefaultTimeout(8000);
  page.on("pageerror", error => faults.push(error.name));
  page.on("dialog", dialog => dialog.accept());
  await context.route("**/*", route => {
    const url = new URL(route.request().url());
    if (url.origin === origin) return route.continue();
    if (url.origin === "https://example.invalid")
      return route.fulfill({contentType:"text/html",body:'<a href="' + site + '/">open</a>'});
    faults.push("external request");
    return route.abort();
  });
  return page;
}

async function post(page, path) {
  return await page.evaluate(async path => (await fetch(path,{
    method:"POST",headers:{"Content-Type":"application/json"},body:"{}"
  })).status, path);
}

async function openManagement(page) {
  await page.locator("#dashboard-link").click();
  await page.locator("#logout").waitFor();
  assert.equal(new URL(page.url()).search,"?view=devices");
}

// Exercise the owner build with a real read-only kernel and loopback inventory.
// Model messages are intercepted here, never delivered to a live Pi.
async function checkSpaces(page,label) {
  const reads=[],prompts=[];
  const observe=request=>{
    if(new URL(request.url()).pathname==="/api/resources")reads.push(request.postDataJSON().node);
  };
  page.on("request",observe);
  await page.route("**/api/chat",route=>route.fulfill({json:{turns:prompts.map(p=>({...p,state:"done",reply:"本机对话回执"}))}}));
  await page.route("**/api/chat/send",route=>{
    prompts.push(route.request().postDataJSON());
    return route.fulfill({json:{}});
  });
  const ready=()=>page.locator('#sites button:visible').first().waitFor();
  const detail=name=>page.locator("#overview h1").filter({hasText:name}).waitFor();
  const pick=(id)=>page.locator('.asset[data-id="'+id+'"]').click();
  const siteButton=(id)=>page.locator('.site-label[data-id="'+id+'"]');
  const digital=name=>page.locator("#identity h1").filter({hasText:name}).waitFor();
  await page.locator(".globe-link").click();
  await ready();
  await detail("管理机 A");
  assert.equal(await page.locator("#resource-count").innerText(),"5 台设备 · 1 个项目");
  assert.equal(await page.locator("#sites button:visible").count(),4);
  assert.equal(await page.locator("#sites [data-id='21']").count(),0);
  assert.equal(await page.locator("#overview .read-capacity").count(),0);
  assert.equal(await page.locator(".inspect-services:visible,#intent:visible").count(),0);
  await capture(page,label+"-earth");
  assert.deepEqual(reads,[]);
  assert.deepEqual(prompts,[]);
  if(label==="small"){
    await page.locator("#catalog-toggle").click();
    await page.locator("#resources.drawer").waitFor();
    await pick(21);
    await detail("本机 Mac");
    assert.equal(await page.locator("#catalog-toggle").getAttribute("aria-expanded"),"false");
  }
  await siteButton(31).click();
  await detail("香港 B");
  assert.match(await page.locator("#overview").innerText(),/观察端 获准查询 东京节点服务/);
  assert.equal(await page.locator(".asset[aria-pressed=true]").getAttribute("data-id"),"31");
  await page.locator("#speech").click();
  await page.locator("#send-talk:enabled").waitFor();
  assert.match(await page.locator("#talk-context").innerText(),/香港 B/);
  assert.deepEqual(prompts,[]);
  await capture(page,label+"-bubble");
  await page.locator("#prompt").fill("查看这台机器");
  await page.locator("#send-talk").click();
  await page.locator("#chat-feed").getByText("本机对话回执").waitFor();
  assert.equal(prompts.length,1);
  assert.equal(prompts[0].prompt,"查看这台机器\n所选资源：香港 B");
  if(label==="desktop"){
    let sent=0;
    await page.unroute("**/api/chat/send");
    await page.route("**/api/chat/send",route=>{sent++;return route.abort()});
    await page.locator("#prompt").fill("断线时不要重复提交");
    await page.locator("#send-talk").click();
    await page.locator("#talk-status").getByText(/未确认接收/).waitFor();
    assert.equal(sent,1);
  }
  await page.keyboard.press("Escape");
  await page.locator("#conversation").waitFor({state:"hidden"});
  // The first graph read can lose its connection while switching spaces.
  // Keep the very same object and revision during a single recovery.
  const detailAttempts=[];
  if(label==="desktop")await page.route("**/api/cognition",route=>{
    const message=route.request().postDataJSON();
    if(message?.read?.op==="details" && message.read.object.id===31) {
      detailAttempts.push(message);
      if(detailAttempts.length===1)return route.abort();
    }
    return route.continue();
  });
  await page.locator("#overview .cross").click();
  await digital("香港 B");
  if(label==="desktop"){
    assert.equal(detailAttempts.length,2);
    assert.deepEqual(detailAttempts[1],detailAttempts[0]);
    await page.unroute("**/api/cognition");
  }
  assert.equal(await page.locator("#digital").getAttribute("aria-pressed"),"true");
  await page.locator(".tag.machine").filter({hasText:"香港 B"}).waitFor();
  await page.locator("#connections").waitFor();
  assert.deepEqual(await page.locator("#stack .service-card b").allTextContents(),["香港节点服务","观察端"]);
  assert.equal(await page.locator("#stack .pending-project").count(),0);
  assert.equal(await page.locator("#stack path").count(),4);
  assert.equal(await page.locator("#summary #identity .cross:visible").count(),0);
  await capture(page,label+"-host");
  if(label==="desktop"){
    const app=page.locator("#stack .service-card").filter({hasText:"观察端"});
    await app.hover();
    assert.equal(await page.locator("#overview .app-link.lit").count(),1);
    await page.locator("#ask-pi").click();
    await page.locator("#prompt").fill("对照这台设备的关系");
    await page.locator("#real").click();
    await detail("香港 B");
    await page.locator("#conversation:visible").waitFor();
    await page.locator("#digital").click();
    await digital("香港 B");
    assert.equal(await page.locator("#prompt").inputValue(),"对照这台设备的关系");
    assert.deepEqual(prompts.map(p=>p.prompt),["查看这台机器\n所选资源：香港 B"]);
    await page.keyboard.press("Escape");
  }
  await page.locator("#real").click();
  await detail("香港 B");
  await ready();
  await pick(33);
  await detail("土耳其 D");
  assert.match(await page.locator("#overview").innerText(),/国家级位置/);
  assert.equal(await page.locator("#overview .read-capacity").count(),0);
  await pick(21);
  await detail("本机 Mac");
  assert.match(await page.locator("#overview").innerText(),/未登记位置/);
  assert.equal(await page.locator(".site-label[aria-pressed=true]").count(),0);
  await pick(31);
  await detail("香港 B");
  if(label==="small") await page.emulateMedia({reducedMotion:"reduce"});
  await page.locator("#patrol").click();
  if(label==="desktop") {
    await page.locator("#runner:not([hidden])").waitFor();
    await page.waitForFunction(()=>Number(document.querySelector("#journey path").getAttribute("stroke-dashoffset"))<.65);
    await capture(page,label+"-walk");
    await page.locator("#skip").click();
  }
  await page.locator("#report:visible").waitFor();
  assert.equal(await page.locator("#runner:not([hidden])").count(),0);
  assert.deepEqual(reads,["B","C"]);
  assert.match(await page.locator("#report").innerText(),/2 台取得容量/);
  assert.match(await page.locator("#overview").innerText(),/3 GiB \/ 8 GiB/);
  await capture(page,label+"-inspected");
  await page.locator("#digital").click();
  await digital("香港 B");
  assert.match(await page.locator("#identity").innerText(),/12 GiB \/ 20 GiB/);
  await page.locator(".device-home").click();
  await digital("ClusterPilot");
  await pick(32);
  await digital("东京 C");
  await page.locator("#identity .to-earth").click();
  await detail("东京 C");
  await page.locator("#overview .object-link").filter({hasText:"东京节点服务"}).first().click();
  await detail("东京节点服务");
  assert.equal(await siteButton(32).getAttribute("aria-pressed"),"true");
  await page.locator("#enlarge").click();
  await page.locator('#enlarge[aria-pressed="true"]').waitFor();
  await page.locator("#digital").click();
  await digital("东京节点服务");
  assert.equal(await page.locator('#stack .service-card[aria-pressed="true"] b').innerText(),"东京节点服务");
  assert.equal(await page.locator("#stack .base-card b").innerText(),"东京 C");
  await page.goBack();
  await detail("东京节点服务");
  assert.equal(await page.locator("#enlarge").getAttribute("aria-pressed"),"true");
  await page.goForward();
  await digital("东京节点服务");
  await page.locator("#real").click();
  await ready();
  await page.locator("#enlarge").click();
  await page.locator('#enlarge[aria-pressed="false"]').waitFor();
  if(label==="desktop"){
    // A rapid reversal invalidates the outstanding graph request and
    // preserves the most recent request instead of reopening the canvas.
    await page.evaluate(()=>{for(const id of ["digital","real","digital","real"])document.getElementById(id).click()});
    await detail("东京节点服务");
    assert.equal(await page.locator("#real").getAttribute("aria-pressed"),"true");
    assert.equal(await page.locator("#connections:visible").count(),0);
    // Permission may change while this tab is open. An old sample or an
    // old grant must not survive the next preflight.
    await pick(31);
    await page.route("**/api/inventory",async route=>{
      const current=await (await route.fetch()).json();
      current.nodes.find(n=>n.id==="B").resource_agents=[];
      return route.fulfill({json:current});
    });
    await page.locator("#overview .read-capacity").click();
    await page.locator("#skip").click();
    await page.locator("#overview").getByText(/尚未授权/).waitFor();
    await page.locator("#patrol:enabled").waitFor();
    assert.equal(await page.locator("#overview .gauge").count(),0);
    assert.deepEqual(reads,["B","C"]);
    await page.unroute("**/api/inventory");
    await page.route("**/api/inventory",route=>route.abort());
    await page.locator("#refresh").click();
    await page.locator("#directory-note").getByText(/目录暂不可用/).waitFor();
    await detail("香港 B");
    assert.equal(await page.locator("#sites button").count(),4);
    assert.equal(await page.locator("#overview .read-capacity").count(),0);
    await page.unroute("**/api/inventory");
    for(const status of [0,403,503]){
      let attempts=0;
      await page.route("**/api/cognition",route=>{
        attempts++;
        return status?route.fulfill({status,json:{}}):route.abort();
      });
      await page.locator("#refresh").click();
      await page.locator("#map-status").getByText(/重新同步/).waitFor();
      assert.equal(attempts,status?1:2);
      assert.equal(await page.locator("#sites button").count(),0);
      await page.unroute("**/api/cognition");
      await page.locator("#refresh").click();
      await ready();
    }
    assert.deepEqual(reads,["B","C"]);
    console.log("Graph read recovers once, persistent outage and HTTP errors clear the view, chat sent once");
  }
  await page.emulateMedia({reducedMotion:"no-preference"});
  await page.unroute("**/api/chat");
  await page.unroute("**/api/chat/send");
  page.off("request",observe);
  await openManagement(page);
  await page.locator("#projects-open:enabled").waitFor();
  console.log("Four mapped sites, owner chat, graph handoff, capacity grants and patrol passed",label);
}

async function checkGlobe(page, label) {
  assert.equal(new URL(page.url()).search,"");
  await page.locator("#viewport canvas[data-ready=true]").waitFor();
  await openManagement(page);
  const reads=[];
  const observe=request=>{if(new URL(request.url()).pathname.startsWith("/api/"))reads.push(request.url())};
  const link=page.locator(".globe-link");
  await link.waitFor();
  assert.equal(await link.getAttribute("href"),"/");
  await page.locator("#projects-open:enabled").waitFor();
  await capture(page,label+"-dashboard");
  if(process.env.CP_COGNITION_BROWSER==="1"){
    await page.locator(".graph-link").click();
    await page.locator("#identity h1").filter({hasText:"ClusterPilot"}).waitFor();
    assert.equal(await page.locator("#range").innerText(),"全部关系 · 17 个对象");
    assert.equal(await page.locator("#organize:visible,#tasks-button:visible,#lab-button:visible,[data-tab=history]:visible").count(),0);
    await page.locator(".tag.machine").first().waitFor();
    assert.equal(await page.locator(".machine-name").count(),5);
    assert.deepEqual(await page.locator(".machine-count span").allTextContents(),["4 台服务器","1 台电脑"]);
    const levels=await page.locator(".floor-title").evaluateAll(items=>items.map(e=>[e.textContent,e.getBoundingClientRect().top]));
    assert.deepEqual(levels.map(([name])=>name),["L1设备","L2程序","L3应用","L4项目"]);
    for(let i=1;i<levels.length;i++)assert(levels[i][1]<levels[i-1][1]);
    const tags=await page.locator(".tag[data-hosts]").evaluateAll(items=>items.map(e=>({
      host:e.dataset.hosts,id:e.dataset.object,x:e.dataset.x,y:Number(e.dataset.y)
    })));
    assert.equal(tags.filter(n=>n.id===n.host).length,label==="small"?2:5);
    for(const n of tags.filter(n=>n.id!==n.host)){
      const base=tags.find(t=>t.id===n.host);
      assert(base&&n.x===base.x&&n.y>base.y);
    }
    await capture(page,label+"-cognition");
    if(label==="small"){
      assert(await page.locator("#machine-pages span").evaluate(e=>e.clientHeight<25&&e.scrollWidth<=e.clientWidth));
      for(const name of ["东京 C","本机 Mac"]){
        await page.locator('[aria-label="下一组设备"]').click();
        await page.locator(".tag.machine").filter({hasText:name}).waitFor();
      }
      assert(await page.locator('[aria-label="下一组设备"]').isDisabled());
      await page.locator(".device-home").click();
      await page.locator(".machine-name").first().waitFor();
    }
    await page.locator(".machine-name").filter({hasText:"香港 B"}).click();
    await page.locator("#identity h1").filter({hasText:"香港 B"}).waitFor();
    assert.match(await page.locator("#content").innerText(),/香港节点服务/);
    await capture(page,label+"-hongkong");
    await page.locator(".device-home").click();
    await page.locator(".machine-name").first().waitFor();
    await page.locator(".programs button").filter({hasText:"香港节点服务"}).click();
    await page.locator(".host-link").filter({hasText:"位于 香港 B"}).click();
    await page.locator("#identity h1").filter({hasText:"香港 B"}).waitFor();
    await page.locator(".device-home").click();
    await page.locator(".machine-name").first().waitFor();
    await page.locator("#by-relation").click();
    await page.locator("#depth").waitFor();
    await page.locator("#by-machine").click();
    await page.locator(".machine-name").first().waitFor();
    await page.locator('[data-mode="atlas"]').click();
    await page.locator("#network canvas[data-spatial=true]").waitFor();
    await capture(page,label+"-orb");
    await page.locator('[data-mode="list"]').click();
    await page.locator("#listing").waitFor();
    assert.match(await page.locator("#listing").innerText(),/认知引擎/);
    await page.locator('[data-mode="concept"]').click();
    await page.locator("#discover").click();
    await page.locator("#patterns").waitFor();
    await page.locator('[data-mode="projection"]').click();
    await page.locator('[data-tab="results"]').waitFor();
    await openManagement(page);
    await page.locator("#projects-open:enabled").waitFor();
    await checkSpaces(page,label);
    console.log("Protected project, atlas, catalog, patterns, query and return passed",label);
  }
  page.on("request",observe);
  if(process.env.CP_COGNITION_BROWSER==="1")await page.goto(site+"/?view=preview");
  else await link.click();
  await page.locator("#viewport canvas[data-ready=true]").waitFor();
  assert.equal(await page.locator("#node-count").innerText(),"4");
  assert.equal(await page.locator("#devices").count(),0);
  await capture(page,label+"-globe");
  await page.locator(".map-label.tokyo").click();
  await page.waitForFunction(()=>!document.body.dataset.flight);
  await page.locator('[data-view="project"]').click();
  assert.equal(await page.locator(".project-row:visible").count(),3);
  await capture(page,label+"-projects");
  await page.locator("#open-portfolio").click();
  await page.waitForFunction(()=>!document.body.dataset.flight);
  assert.match(await page.locator("#insight .brief-actions .primary").innerText(),/核对版本/);
  await capture(page,label+"-atelier");
  await page.locator('#insight [data-go="preview"]').click();
  assert.match(await page.locator("#dialog-body").innerText(),/6b037ad.*尚未发布/);
  await page.waitForFunction(()=>{
    const c=document.querySelector("#art-view canvas");
    const strip=c.getContext("2d").getImageData(0,250,c.width,1).data;
    return new Set(strip.filter((_,i)=>i%4===0)).size>40;
  });
  await page.keyboard.press("Escape");
  await page.locator("#world-dialog").waitFor({state:"hidden"});
  await page.locator('[data-lens="agents"]').click();
  await page.waitForFunction(()=>!document.querySelector("#viewport").dataset.arranging);
  assert.match(await page.locator("#insight").innerText(),/构建助手/);
  await capture(page,label+"-agent");
  assert.deepEqual(reads,[],"the globe preview must not initialize the management app");
  page.off("request",observe);
  await openManagement(page);
  console.log("Globe landing, isolated preview and management return passed",label);
}

// Same UI, isolated kernel and synthetic registry only. No release cookie,
// service grant or agent prompt is shared with the HTTPS test fixtures.
async function checkSample(browser){
  const {spawn}=require("node:child_process"),{once}=require("node:events");
  const movie=process.env.CP_SERVICE_LAB_FRAMES;
  let recording,frames;
  // Only the opt-in screencast pauses for the viewer to read each frame.
  const hold=ms=>new Promise(resolve=>setTimeout(resolve,ms));
  const child=spawn("python3",["-B",resolve(__dirname,"../scripts/service_spaces.py")],
    {stdio:["ignore","pipe","inherit"],timeout:movie?55000:30000});
  const ended=once(child,"close");
  try{
    const line=await Promise.race([once(child.stdout,"data").then(([s])=>s.toString().trim()),ended.then(()=>"")]);
    assert(/^http:\/\/127\.0\.0\.1:\d+\/#\w{32}$/.test(line),"missing temporary service page");
    const page=await testPage(browser,false,new URL(line).origin),writes=[];
    page.on("request",r=>{
      const path=new URL(r.url()).pathname;
      if(!path.startsWith("/api/"))return;
      assert.equal(path,"/api/cognition");
      const message=r.postDataJSON();
      if(message.service)writes.push(message.service);
    });
    await page.setViewportSize({width:1200,height:915});
    await page.emulateMedia({reducedMotion:"reduce"});
    await page.goto(line);
    await page.locator("#earth #intent:visible").waitFor();
    await page.locator("#viewport canvas[data-ready=true]").waitFor();
    assert.equal(new URL(page.url()).hash,"");
    assert.match(await page.locator("#overview").innerText(),/4 项服务，5 个实例/);
    assert.equal(await page.locator(".app-link").count(),4);
    assert.equal(await page.locator(".app-link.awaiting").count(),2);
    await capture(page,"sample-earth");
    await page.locator("#digital").click();
    await page.locator("#identity #intent:visible").waitFor();
    assert.equal(await page.locator("#stack path.pending").count(),2);
    assert.equal(await page.locator("#stack .project-card").count(),1);
    assert.equal(await page.locator("#stack .service-card").count(),4);
    await capture(page,"sample-graph");
    await page.locator(".service-card").filter({hasText:"Redis"}).click();
    await page.locator("#identity h1").filter({hasText:"Redis"}).waitFor();
    await page.locator(".pending-project").click();
    await page.locator("#identity h1").filter({hasText:"web"}).waitFor();
    await page.reload();
    await page.locator("#identity h1").filter({hasText:"web"}).waitFor();
    for(const width of [320,390,768,1024,1440]){
      await page.setViewportSize({width,height:850});
      await page.waitForFunction(w=>document.querySelectorAll("#stack .service-card").length===(w<400?2:4),width);
      assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
      if(width===320){
        await page.locator('[aria-label="下一组服务"]').click();
        await page.locator(".service-card").filter({hasText:"Redis"}).waitFor();
        await page.locator('[aria-label="上一组服务"]').click();
      }
      if(width===390)await capture(page,"sample-mobile");
    }
    await page.locator("#stack .base-card").click();
    await page.locator("#identity h1").filter({hasText:"东京 C"}).waitFor();
    assert.deepEqual(writes,[]);
    if(movie){
      const size={width:1440,height:924};
      await page.setViewportSize(size);
      await page.locator("#real").click();
      await page.locator("#sites button[aria-pressed=true]").filter({hasText:"东京 C"}).waitFor();
      await page.emulateMedia({reducedMotion:"no-preference"});
      fs.mkdirSync(movie);
      frames=[];
      recording=(async()=>{
        while(frames){
          const start=performance.now();
          const file="img-"+String(frames.length).padStart(4,"0")+".jpg";
          const data=await page.screenshot({type:"jpeg",quality:97});
          if(!frames)break;
          frames.push({file,ms:(performance.now()+start)/2});
          fs.writeFileSync(resolve(movie,file),data);
        }
      })().catch(error=>faults.push(error.name));
      await hold(1600);
      await page.locator("#overview .cross").hover();
      await hold(520);
      await page.locator("#overview .cross").click();
      await page.locator("#stack .service-card").first().waitFor();
      await hold(1400);
      for(const title of ["web","worker"]){
        await page.locator(".app-link").filter({hasText:title}).hover();
        await page.locator(".service-card.lit").filter({hasText:title}).waitFor();
        await hold(860);
      }
      await page.locator("#intent .choose-project").filter({hasText:"客户相册"}).hover();
      await hold(720);
    }
    await page.locator("#intent .choose-project").filter({hasText:"客户相册"}).click();
    await page.locator(".project-card").filter({hasText:"客户相册"}).waitFor();
    assert.equal(writes.length,1);
    assert.equal(writes[0].op,"assign");
    assert.equal(writes[0].services.length,2);
    assert.equal(await page.locator("#stack path.pending").count(),0);
    if(movie){
      await hold(1100);
      await page.locator("#stack .project-card").filter({hasText:"客户相册"}).hover();
      await hold(1100);
      await page.locator("#overview .to-earth").hover();
      await hold(510);
      await page.locator("#overview .to-earth").click();
      await page.locator("#earth #sites button[aria-pressed=true]").filter({hasText:"东京 C"}).waitFor();
      await page.locator("#space-status").waitFor({state:"hidden"});
      await hold(1350);
      fs.writeFileSync(resolve(movie,"timing.json"),JSON.stringify(frames));
      frames=null;
      await recording;
      await page.emulateMedia({reducedMotion:"reduce"});
      await page.setViewportSize({width:1440,height:850});
      await page.locator("#digital").click();
      await page.locator("#identity h1").filter({hasText:"东京 C"}).waitFor();
    }
    await page.locator(".inspect-services").click();
    await page.locator("#space-status").filter({hasText:"自检完成"}).waitFor();
    assert.deepEqual(writes.map(w=>w.op),["assign","inspect"]);
    assert.equal(await page.locator(".app-link").filter({hasText:"客户相册"}).count(),2);
    assert.equal(await page.locator("#intent:visible").count(),0);
    await page.locator("#space-status").waitFor({state:"hidden"});
    await capture(page,"sample-bound");
    // A narrow screen only shows two services. Following a project brings
    // its service back into view, even from an overflow group.
    await page.setViewportSize({width:390,height:850});
    await page.locator('[aria-label="下一组服务"]').click();
    await page.locator("#stack .service-card").filter({hasText:"Redis"}).waitFor();
    await page.locator('#directory .asset').filter({hasText:"客户相册"}).click();
    await page.locator('#stack .project-card[aria-pressed="true"]').filter({hasText:"客户相册"}).waitFor();
    await page.locator("#stack .service-card").filter({hasText:"web"}).click();
    await page.locator("#identity .ownership button").click();
    for(const option of ["工作室官网","ClusterPilot"])
      await page.locator("#modal .project-choice label").filter({hasText:option}).click();
    await page.locator("#modal .confirm-uses").click();
    await page.locator("#stack .more-projects").click();
    const hidden=await page.locator("#modal .object-link b").allTextContents();
    assert.equal(hidden.length,3);
    const target=hidden.find(name=>name!=="客户相册"&&name!=="ClusterPilot");
    assert.equal(target,"工作室官网");
    await page.locator("#modal .object-link").filter({hasText:target}).click();
    await page.locator('#stack .project-card[aria-pressed="true"]').filter({hasText:target}).waitFor();
    assert.deepEqual(writes.map(w=>w.op),["assign","inspect","assign"]);
    assert.equal(writes[2].services.length,1);
    assert.equal(writes[2].projects.length,3);
    assert.ok(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await page.context().close();
    console.log("Isolated shared selection, responsive services, explicit confirmation and refresh passed");
  }finally{
    frames=null;
    child.kill("SIGINT");await ended;
  }
}

async function main() {
  const browser = await chromium.launch({channel:"chrome"});
  try {
    const owner = await testPage(browser, false);
    const second = await testPage(browser, true);
    const cdp = await owner.context().newCDPSession(owner);
    await cdp.send("WebAuthn.enable");
    await cdp.send("WebAuthn.addVirtualAuthenticator", {options:{
      protocol:"ctap2", transport:"internal", hasResidentKey:true,
      hasUserVerification:true, isUserVerified:true, automaticPresenceSimulation:true
    }});
    await owner.goto(site);
    await owner.locator("#passkey").waitFor();
    await owner.goto(site+"/?view=devices");
    await owner.locator("#passkey").waitFor();
    assert.equal(await owner.locator("#viewport").count(),0);
    await owner.goto(site);
    await capture(owner, "login");
    assert.equal(await owner.isChecked("#remember"), false);
    await owner.goto(site + "/access#connect=" + ticket);
    await owner.locator("#create").waitFor();
    assert(!owner.url().includes("#"));
    await capture(owner, "welcome");
    await owner.click("#create");
    await owner.locator("#dashboard-link").waitFor();
    console.log("Mac sign-in and creation of a discoverable key passed");
    await owner.reload();
    await checkGlobe(owner,"desktop");
    assert.equal(await post(owner, "/api/inventory"), 200);
    await owner.locator("#projects-open").click();
    await owner.locator(".read-revision").click();
    await owner.locator(".branch-name").getByText("main").waitFor();
    await owner.keyboard.press("Escape");
    await owner.click(".access-link");
    await owner.locator("#access").waitFor();
    assert.equal(await owner.locator("#keys .action").count(), 1);

    await second.goto(site);
    await second.locator("#passkey").waitFor();
    await capture(second, "new-phone");
    assert.equal(await post(second, "/api/inventory"), 401);
    assert.equal(await post(second, "/api/revision"),401);
    await second.click("summary");
    await capture(second, "recovery");
    await second.fill("#code", code);
    await second.click("#signin [type=submit]");
    await second.locator("#dashboard-link").waitFor();
    await capture(second, "phone");
    await second.setViewportSize({width:320,height:690});
    await capture(second, "small");
    await checkGlobe(second,"small");
    await second.locator("#projects-open").click();
    await second.locator(".read-revision").click();
    await second.locator(".branch-name").getByText("main").waitFor();
    await second.locator(".project-trail > summary").click();
    await second.getByText("提交变化",{exact:true}).waitFor();
    assert.equal(await second.locator(".past-query").count(),2);
    await capture(second,"project-phone");
    await second.locator(".past-proof summary").first().click();
    assert.match(await second.locator(".past-proof").first().textContent(),/a{32}/);
    assert.ok(await second.locator("#drawer").evaluate(el=>el.scrollWidth<=el.clientWidth+2));
    await second.keyboard.press("Escape");
    await second.click(".access-link");
    await second.locator("#trust").waitFor();
    await second.click("#browsers .rename");
    await second.fill("#alias","外出用的笔记本");
    await second.click("#edit-form [type=submit]");
    await second.getByText("外出用的笔记本",{exact:false}).first().waitFor();
    await capture(second, "trust");
    await second.click("#trust");
    await second.locator("#trust").waitFor({state:"hidden"});
    await owner.reload();
    await owner.locator("#others").waitFor();
    await capture(owner, "access");
    assert.equal(await owner.locator("#browsers li").count(), 2);
    assert.equal(await post(owner, "/fixture-restart"), 204);
    for (const page of [owner,second]) {
      await page.goto(site);
      await openManagement(page);
    }
    await owner.goto("https://example.invalid/");
    await owner.click("a");
    await openManagement(owner);
    await owner.click(".access-link");
    await owner.locator("#unlock").waitFor();
    assert.match(await owner.locator("#browsers").textContent(),/外出用的笔记本/);
    await capture(owner, "verify");
    await owner.click("#unlock");
    await owner.locator("#others").waitFor();
    await owner.locator("#browsers li").last().locator(".action").click();
    await owner.locator("#others").waitFor({state:"hidden"});
    assert.equal(await post(second, "/api/inventory"), 401);
    await second.reload();
    await second.locator("#signin").waitFor();
    console.log("Temporary sign-in, trust, restart, external link, re-verification and remote removal passed");

    await owner.click("#browsers .action");
    await owner.locator("#passkey").waitFor();
    assert.equal(await post(owner, "/api/inventory"), 401);
    // Exercise byte-array conversions for older browsers.
    await owner.evaluate(() => {
      PublicKeyCredential.parseRequestOptionsFromJSON = undefined;
      PublicKeyCredential.prototype.toJSON = undefined;
    });
    await owner.click("#passkey");
    await openManagement(owner);
    await owner.click(".access-link");
    await owner.locator("#trust").waitFor();
    await owner.click("#keys .action");
    await owner.locator("#passkey").waitFor();
    assert.equal(await post(owner, "/api/inventory"), 401);
    if(process.env.CP_SERVICE_LAB_BROWSER==="1")await checkSample(browser);
    assert.deepEqual(faults, []);
    console.log("Passkey sign-in, explicit logout and passkey removal passed");
  } finally {
    await browser.close();
  }
}
main().catch(error => {
  console.error(String(error).replace(/#connect=[^\s]+/g,"#connect=[redacted]").replace(/#[a-f0-9]{32}/g,"#[redacted]"));
  process.exitCode=1;
});
