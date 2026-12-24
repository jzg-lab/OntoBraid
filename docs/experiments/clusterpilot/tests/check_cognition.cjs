// Disposable development workspaces only. Run after building cognition_world
// and ui/cognition/build.mjs. Use the same browser dependency as check_concept.
const assert=require("node:assert/strict");
const {spawn,execFileSync}=require("node:child_process");
const {once}=require("node:events");
const {mkdtempSync,rmSync,realpathSync,mkdirSync,writeFileSync}=require("node:fs");
const {tmpdir}=require("node:os");
const {resolve,join}=require("node:path");
const {createRequire}=require("node:module");
const {chromium}=createRequire(require.resolve("../ui/package.json"))("playwright");

const executable=resolve("node-rs/target/debug/examples/cognition_world");
const command=(args,input)=>execFileSync(executable,args,{input,encoding:"utf8",timeout:12000});
const temporary=mkdtempSync(join(tmpdir(),"clusterpilot-world-test-"));
const dir=join(temporary,"review");
const errors=[];
async function launch(args,run){
  const child=spawn(executable,args,{stdio:["ignore","pipe","inherit"]});
  let buffer="";
  const url=await new Promise((ok,fail)=>{
    const timer=setTimeout(()=>{child.kill();fail(Error("sample did not start"))},12000);
    child.once("error",e=>{clearTimeout(timer);fail(e)});
    child.once("exit",()=>{clearTimeout(timer);fail(Error("sample stopped"))});
    child.stdout.on("data",chunk=>{
      buffer+=chunk;
      const match=buffer.match(/http:\/\/127\.0\.0\.1:\d+\/[^\s]*\n/);
      if(match){clearTimeout(timer);ok(match[0].trim())}
    });
  });
  try{await run(url)}
  finally{
    if(child.exitCode===null){
      const ended=once(child,"exit");child.kill("SIGINT");await ended;
    }
  }
}

async function makePage(browser,url,noWebGL=false){
  const p=await browser.newPage({viewport:{width:1380,height:912}});
  p.on("pageerror",err=>errors.push(err.message));
  p.setDefaultTimeout(7500);
  if(noWebGL)await p.addInitScript(()=>{
    const get=HTMLCanvasElement.prototype.getContext;
    HTMLCanvasElement.prototype.getContext=function(name,...args){
      return name==="webgl2"?null:get.call(this,name,...args);
    };
  });
  await p.goto(url);
  await p.waitForFunction(()=>document.querySelector("#rev").textContent.startsWith("版本"));
  return p;
}
const press=(p,name)=>p.getByRole("button",{name,exact:true}).click();
const waitText=(p,value)=>p.waitForFunction(t=>document.body.innerText.includes(t),value);
const readTitle=p=>p.locator("h1").innerText();
async function verifySample(browser,url){
  const p=await makePage(browser,url);
  const old=await makePage(browser,url,true);
  assert.equal(await old.locator('#network canvas').count(),1);
  assert.equal(await p.locator("canvas").count(),1);
  assert.equal(await readTitle(p),"东京机 21");
  await p.getByLabel("关系深度").selectOption("1");
  await p.waitForFunction(()=>!document.querySelector("#tags").innerText.includes("工作室官网"));
  await press(p,"预览副本的关系依据");await waitText(p,"隔离项目登记 #1");
  await press(p,"关闭");
  await p.getByLabel("关系深度").selectOption("4");await waitText(p,"工作室官网");
  await press(p,"属性");
  await waitText(p,"物理内存 · 64 GiB");
  await waitText(p,"月费 · 待核对");
  await press(p,"抽象网");
  await waitText(p,"可共同用于成本核算");
  await press(p,"服务器");
  await waitText(p,"归入「服务器」的实例");
  assert.equal(await p.locator(".crosslinks button").count(),5);
  await press(p,"东京机 21");await waitText(p,"拖动旋转");
  await press(p,"影响范围");await waitText(p,"登记范围尚未核全");
  assert.equal(await p.locator(".choices-list .row").count(),5);
  assert.equal(await p.locator(".trace .step").count(),4);
  await press(p,"核对 页面服务 依赖 内容库");await waitText(p,"隔离项目登记 #1");await press(p,"关闭");
  await press(p,"下一条路径");assert.equal(await p.locator(".trace .step").count(),3);
  await press(p,"退出投影");await waitText(p,"展开海外服务器");
  await press(p,"变更维护方");await waitText(p,"运维团队 → 本人");
  await press(old,"变更维护方");await waitText(old,"运维团队 → 本人");
  await press(p,"确认变更");await waitText(p,"本人（单独指定）");
  await press(old,"确认变更");await waitText(old,"数据已有变化");
  await old.close();
  await pickView(p,"查询投影");await press(p,"记录");await waitText(p,"q2 · 执行方");
  assert.equal(await p.getByRole("button",{name:"撤销版本 7"}).count(),0);
  await pickView(p,"退出投影");
  await press(p,"记录");await waitText(p,"q2 · 执行方");
  await press(p,"撤销版本 7");await press(p,"确认撤销");await waitText(p,"运维团队（集合默认）");
  await press(p,"展开海外服务器");await waitText(p,"首尔机 01");
  await press(p,"折叠海外服务器");await waitText(p,"展开海外服务器");
  await press(p,"分层管理");await press(p,"调整所在层");
  await p.getByRole("checkbox",{name:/软件与服务/}).check();
  await press(p,"保存位置");await waitText(p,"硬件与设备、软件与服务");
  assert.equal(await p.locator("#tags button[aria-current=true]").count(),2);
  await press(p,"列表");await waitText(p,"每个对象只列一次");
  assert.equal(await p.locator("#listing .row[aria-current=true]").count(),1);
  await press(p,"查找资源");await p.getByRole("searchbox").fill("中继");
  await press(p,"香港中继 设备");await waitText(p,"当前范围内没有已登记的连接");
  await press(p,"记录");await waitText(p,"q2 · 中继");
  await p.setViewportSize({width:390,height:844});
  await press(p,"实体网");await waitText(p,"拖动旋转");
  assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true);
  await p.close();
}

async function capture(p,name){
  const dest=process.env.COGNITION_FIGURES;
  if(!dest)return;
  await p.mouse.move(2,2);
  await p.screenshot({path:join(dest,name+".png"),animations:"disabled"});
}
const settle=p=>p.waitForFunction(()=>document.querySelector("#map").getAttribute("aria-busy")!=="true");
async function pickView(p,name){
  await press(p,name);await settle(p);
}
async function verifyProjections(browser,url){
  const p=await makePage(browser,url);
  await p.setViewportSize({width:1440,height:940});
  const original=await p.locator("#rev").innerText();
  await capture(p,"space");
  await press(p,"双网映射");await waitText(p,"物理内存 · 64 GiB");await waitText(p,"月费 · 待核对");
  assert.equal(await p.locator(".mapped-entry").count(),2);
  assert.equal(await p.locator(".map-lines g").count(),2);
  await capture(p,"mapping");
  await press(p,"查看「服务器」的归属依据");await waitText(p,"关系依据");
  await press(p,"关闭");await press(p,"双网映射");
  await press(p,"隐藏软件与服务");
  assert.equal(await p.locator("#tags").getByText("页面服务").count(),0);
  await press(p,"显示全部");
  await press(p,"核对连线 预览副本 部署在 东京机 21");
  await waitText(p,"隔离项目登记 #1");
  await capture(p,"proof");await press(p,"关闭");
  await press(p,"正视图");await press(p,"复位视角");
  await pickView(p,"抽象网");await waitText(p,"可共同用于成本核算");
  assert.equal(await p.locator("#flat .concept").count(),2);
  assert.equal(await p.locator("#flat .bridge").count(),10);
  await capture(p,"concept");
  await pickView(p,"实体网");
  await pickView(p,"查询投影");
  await waitText(p,"工作室官网可能受影响");
  assert.equal(await p.locator("#content").innerText().then(t=>t.includes("null")),false);
  assert.deepEqual(await p.locator(".trace .step").allTextContents(),["东京机 21","内容库","页面服务","工作室官网"]);
  await capture(p,"impact");
  await press(p,"双网映射");await capture(p,"impact-mapped");
  await press(p,"双网映射");
  await press(p,"路径图");
  await waitText(p,"沿箭头核对原始关系");
  assert.equal(await p.locator(".flow-node").count(),6);
  assert.equal(await p.locator(".wire.on").count(),3);
  await capture(p,"flow");
  await press(p,"下一条路径");
  assert.deepEqual(await p.locator(".trace .step").allTextContents(),["东京机 21","页面服务","工作室官网"]);
  assert.equal(await p.locator(".wire.on").count(),2);
  await press(p,"清单");
  assert.equal(await p.locator("#listing .row").count(),6);
  assert.equal(await p.locator("#listing .list-edge").count(),6);
  await press(p,"三维");
  await press(p,"定位内容库");
  await p.waitForFunction(()=>document.querySelector("h1").textContent==="内容库");
  assert.equal(await p.locator("#question .origin").innerText(),"东京机 21");
  await pickView(p,"退出投影");
  assert.equal(await readTitle(p),"东京机 21");
  await press(p,"示例");await pickView(p,"财务对账用哪些机器？");
  await waitText(p,"关联 2 台设备");
  await capture(p,"finance");
  await p.getByLabel("投影分组").selectOption("host");
  await waitText(p,"无直接部署登记");
  assert.equal(await p.locator("#tags .tag").count(),5);
  assert.equal(await p.locator("#rev").innerText(),original);
  await capture(p,"by-host");
  await press(p,"定位东京数据库主机");await waitText(p,"从此查询");
  await press(p,"从此查询");await pickView(p,"停机会影响谁？");
  await waitText(p,"2 个项目可能受影响");
  assert.equal(await p.locator("#question .origin").innerText(),"东京数据库主机");
  assert.deepEqual(await p.locator(".choices-list .row strong").allTextContents(),["财务对账","商城下单","订单库"]);
  await pickView(p,"返回上个对象");await waitText(p,"关联 2 台设备");
  assert.equal(await readTitle(p),"东京数据库主机");
  assert.equal(await p.getByLabel("投影分组").inputValue(),"host");
  assert.equal(await p.locator("#question .origin").innerText(),"财务对账");
  await p.getByLabel("投影分组").selectOption("distance");
  await waitText(p,"查询起点");
  await p.getByLabel("投影分组").selectOption("levels");
  assert.equal(await p.locator(".choices-list .row").count(),4);
  await press(p,"路径图");await capture(p,"resources");
  await press(p,"示例");await pickView(p,"哪些业务共用订单库？");
  await waitText(p,"2 个项目共用订单库");
  await capture(p,"shared");
  assert.equal(await p.locator(".trace .step").count(),2);
  assert.equal(await p.locator(".flow-node").count(),3);
  assert.equal(await p.locator(".flow-node").filter({hasText:"订单库"}).count(),1);
  await press(p,"下一条路径");await waitText(p,"商城下单");
  assert.equal(await p.locator(".trace .step").last().innerText(),"商城下单");
  await pickView(p,"返回上个对象");
  await waitText(p,"关联 2 台设备");
  await press(p,"示例");await pickView(p,"官网和东京机 21 如何相连？");
  await waitText(p,"最短路径 · 2 跳");
  assert.equal(await p.locator(".trace .step").last().innerText(),"东京机 21");
  await capture(p,"route");
  await press(p,"两点如何相连？");await press(p,"自定义路径");
  await p.getByLabel("第 1 步关系").selectOption("has_copy");await press(p,"增加一步");
  await p.getByLabel("第 2 步关系").selectOption("hosted_on");
  await capture(p,"custom");
  await pickView(p,"查询路径");await waitText(p,"沿指定关系找到 3 个对象");
  assert.equal(await p.locator(".flow-node").count(),4);
  assert.equal(await p.locator(".wire").count(),4);
  await capture(p,"copies");
  await press(p,"自定义路径");await press(p,"两点如何相连？");await press(p,"选择终点");
  await p.getByRole("searchbox").fill("香港中继");
  await press(p,"香港中继 设备");await pickView(p,"查最短路径");
  await waitText(p,"当前方向未找到路径");
  assert.equal(await p.locator(".trace").count(),0);
  assert.equal(await p.locator("#rev").innerText(),original);
  await pickView(p,"退出投影");
  await waitText(p,"展开海外服务器");
  await pickView(p,"抽象网");await pickView(p,"服务器");
  await press(p,"筛选实例");
  await p.getByLabel("属性值").fill("64");
  await p.locator("dialog").getByRole("button",{name:"筛选实例"}).click();
  await waitText(p,"4 个实例符合条件");
  await capture(p,"filtered");
  assert.equal(await p.locator("#flat .flow-node").count(),5);
  assert.equal(await p.locator(".choices-list").getByText("首尔机 01").count(),0);
  await pickView(p,"退出投影");await waitText(p,"归入「服务器」的实例");
  await pickView(p,"月租资源");
  await press(p,"筛选实例");
  await p.getByLabel("比较方式").selectOption("at_most");
  await p.getByLabel("属性值").fill("1800");
  await p.locator("dialog").getByRole("button",{name:"筛选实例"}).click();
  await waitText(p,"3 个实例符合条件");
  await waitText(p,"1 个实例的读数缺失");
  assert.equal(await p.locator(".choices-list .pending strong").innerText(),"东京机 21");
  assert.equal(await p.locator("#rev").innerText(),original);
  await capture(p,"unknown");
  await p.goto(url+"?example=impact&view=mapping");
  await waitText(p,"工作室官网可能受影响");
  assert.equal(await p.locator(".mapped-entry").count(),2);
  assert.equal(await p.locator("#back").isDisabled(),true);
  await pickView(p,"退出投影");await waitText(p,"展开海外服务器");
  await p.goto(url+"?view=concept");await waitText(p,"可共同用于成本核算");
  await p.goto(url+"?example=dependencies&layout=flow");await waitText(p,"关联 2 台设备");
  assert.equal(await p.locator(".flow-node").count(),5);
  await p.emulateMedia({reducedMotion:"reduce"});
  for(const width of [390,320,1024,810]){
    await p.setViewportSize({width,height:width===320?650:width===390?844:461});
    await p.goto(url);await waitText(p,"展开海外服务器");
    await capture(p,"space-"+width);
    await press(p,"双网映射");await capture(p,"mapping-"+width);await press(p,"双网映射");
    for(const [tab,name] of [["抽象网","concept"],["查询投影","impact"],["路径图","flow"],["列表","list"]]){
      await pickView(p,tab);
      assert.equal(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true,name+" overflow at "+width);
      assert.equal(await p.evaluate(()=>{const r=document.querySelector("#bar").getBoundingClientRect();return r.right<=innerWidth&&r.left>=0}),true);
      await capture(p,name+"-"+width);
      if(name==="impact"){
        await press(p,"双网映射");
        await capture(p,"impact-mapped-"+width);
        assert.equal(await p.evaluate(()=>{
          const rects=[...document.querySelectorAll("#bridge,#layouts,.mapped-entry,.transform")]
            .map(e=>e.getBoundingClientRect());
          return rects.every((r,i)=>r.width>0&&rects.slice(i+1).every(t=>
            t.left>=r.right||t.right<=r.left||t.top>=r.bottom||t.bottom<=r.top));
        }),true,"overlapping query controls "+width);
        await press(p,"双网映射");
      }
    }
  }
  await p.close();
  const old=await makePage(browser,url,true);
  await pickView(old,"查询投影");
  await waitText(old,"工作室官网可能受影响");
  assert.equal(await old.locator(".flow-node").count(),6);
  await press(old,"清单");assert.equal(await old.locator("#listing .row").count(),6);
  await old.close();
}

const readyGraph=p=>p.waitForFunction(()=>Number(document.querySelector("#network canvas")?.dataset.draws)>0);
async function openAtlas(browser,url,layout){
  const entry=new URL(url);
  entry.searchParams.set("view","atlas");
  entry.searchParams.set("layout",layout);
  const p=await makePage(browser,entry.href);
  await readyGraph(p);
  assert.equal(await p.locator("#network canvas").getAttribute("data-spatial"),"true");
  assert.equal(await p.getByLabel("球面展开程度").inputValue(),layout==="layers"?"100":"0");
  assert.equal(await p.getByRole("button",{name:"示例"}).count(),0);
  return p;
}
const stats=p=>p.evaluate(()=>{
  const c=document.querySelector("canvas");
  return {...c?.dataset,width:c?.width,height:c?.height,dom:document.getElementsByTagName("*").length};
});
async function verifyLayout(){
  const {arrangeNetwork}=await import("../ui/cognition/layout.js");
  const n=4096,ids=Uint32Array.from({length:n},(_,i)=>i+1),projects=new Uint8Array(n);
  const chain=Array.from({length:n-1},(_,i)=>[i,i+1]);
  for(const [name,pairs] of [
    ["isolates",[]],["hub",chain.map(([,i])=>[0,i])],["chain",chain],["ring",[...chain,[n-1,0]]],
    ["components",chain.filter(([i])=>i%2===0)],
    ["mesh",Array.from({length:16384},(_,i)=>[i%n,(i+1+Math.floor(i/n)*7)%n])]
  ]){
    const input={ids,projects,ends:new Uint32Array(pairs.flat())};
    const start=performance.now(),layout=arrangeNetwork(input);
    const duration=Math.round(performance.now()-start);
    assert.deepEqual(layout,arrangeNetwork(input));
    const {x,y,z}=layout;
    assert.ok([x,y,z].every(a=>a.length===n&&a.every(Number.isFinite)));
    const occupied=new Set(Array.from(ids,(_,i)=>Math.round(x[i])+","+Math.round(y[i]))).size;
    console.log("Layout",name,{durationMs:duration,occupied});
    assert.ok(occupied>n*.90,name+" collapsed");
  }
}
async function verifyScale(browser){
  const path=join(temporary,"bulk");
  command(["create",path]);
  const inventory=JSON.parse(command(["sample"]));
  const entry=id=>({id,name:"工作节点 "+id,kind:"service"});
  const ingest=(sequence,assets,links)=>command(["ingest",path],JSON.stringify({...inventory,sequence,assets,links}));
  const link=(id,source,target)=>({id,type:"link",source,kind:"requires",target,until:null});
  const start=performance.now();
  ingest(1,Array.from({length:4096},(_,i)=>entry(i+1)),[]);
  ingest(2,[entry(4097)],[link(90000,1,4097)]);
  for(let batch=0;batch<2;batch++){
    const links=Array.from({length:8192},(_,i)=>{
      const j=i+batch*8192;
      return link(100000+j,j%4096+1,(j+1+Math.floor(j/4096)*7)%4096+1);
    });
    ingest(3+batch,[],links);
  }
  ingest(5,[],[link(120000,4096,4095)]);
  console.log("Ingested 4097 objects and 16386 relations in ms",Math.round(performance.now()-start));
  await launch(["open",path,"0"],async url=>{
    const p=await makePage(browser,url);
    await settle(p);
    const revision=await p.locator("#rev").innerText();
    const profile=process.env.COGNITION_PROFILE&&await p.context().newCDPSession(p);
    async function heap(){
      await profile.send("HeapProfiler.collectGarbage");
      const {usedSize}=await profile.send("Runtime.getHeapUsage");
      return +(usedSize/1048576).toFixed(2);
    }
    const started=performance.now();
    await pickView(p,"全景");await readyGraph(p);
    const firstDrawMs=Math.round(performance.now()-started);
    await waitText(p,"跨页连接");await waitText(p,"部分连接");
    await capture(p,"atlas-limit");
    const large=await stats(p);
    console.log("Page limit",{...large,firstDrawMs});
    assert.equal(+large.nodes,4096);assert.equal(+large.edges,16384);
    assert.equal(large.nodes,large.visible);
    assert.ok(large.dom<850&&large.width*large.height<=4200000);
    await p.evaluate(()=>new Promise(done=>{
      let ticks=8;function step(){if(--ticks)requestAnimationFrame(step);else done()}
      requestAnimationFrame(step);
    }));
    assert.equal((await stats(p)).draws,large.draws);
    const samples=profile?[await heap()]:[];
    assert.ok(+large.channels>0);
    await press(p,"展开跨群连线");await waitText(p,"收拢跨群连线");
    assert.equal((await stats(p)).drawn,large.drawn);
    await press(p,"收拢跨群连线");await waitText(p,"展开跨群连线");
    await press(p,"只看直连");
    await p.waitForFunction(()=>+document.querySelector("canvas").dataset.drawn===8);
    await capture(p,"atlas-limit-only");
    await press(p,"只看直连");
    await pickView(p,"下一页");await readyGraph(p);
    assert.equal(await readTitle(p),"工作节点 4097");
    await waitText(p,"跨页连接");
    const last=await stats(p);
    assert.equal(+last.nodes,1);assert.equal(+last.edges,0);
    assert.equal(await p.locator("#content .relation").count(),1);
    await waitText(p,"跨页查看");
    await capture(p,"atlas-boundary");
    await pickView(p,"首页");await readyGraph(p);
    assert.equal((await stats(p)).nodes,"4096");
    if(profile){
      const delays=await p.evaluate(async()=>{
        const c=document.querySelector("canvas"),results=[];
        for(let i=0;i<18;i++){
          const before=performance.now(),draws=+c.dataset.draws;
          c.dispatchEvent(new KeyboardEvent("keydown",{key:i%2?"ArrowRight":"ArrowLeft",bubbles:true}));
          await new Promise(resolve=>requestAnimationFrame(resolve));
          if(+c.dataset.draws>draws)results.push(+(performance.now()-before).toFixed(1));
        }
        return results;
      });
      console.log("Pan, time to update canvas per frame in ms",delays);
      for(let i=1;i<=6;i++){
        samples.push(await heap());
        if(i===6)break;
        await pickView(p,"下一页");await readyGraph(p);
        await pickView(p,"首页");await readyGraph(p);
      }
      console.log("Main V8 isolate used MiB after GC, first page and 6 round trips",samples);
      await profile.detach();
    }
    await p.setViewportSize({width:3950,height:2250});
    await p.waitForFunction(()=>document.querySelector("canvas").width>1200);
    const wide=await stats(p);
    console.log("Large viewport bitmap",wide.width,wide.height);
    assert.ok(wide.width*wide.height<=4200000);
    await p.setViewportSize({width:320,height:650});
    await p.waitForFunction(()=>document.querySelector("canvas").width<320);
    await capture(p,"atlas-limit-mobile");
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    await pickView(p,"抽象网");await waitText(p,"当前范围没有概念");
    await pickView(p,"从直接关系发现共性");await waitText(p,"本页 128 个中心");
    await waitText(p,"已省略部分例子或关系");
    assert.equal(await p.locator(".pattern-option").count(),2);
    assert.equal(await p.locator(".pattern-edge").count(),8);
    await capture(p,"patterns-dense-mobile");
    assert.ok(await p.evaluate(()=>{
      const panel=document.querySelector("#patterns");
      return document.documentElement.scrollWidth<=innerWidth&&panel.scrollWidth<=panel.clientWidth+1;
    }));
    await p.setViewportSize({width:1440,height:940});
    await pickView(p,"下一组实例");await waitText(p,"实例 3–4 / 6");
    await capture(p,"patterns-dense");
    await pickView(p,"下一组实例");await waitText(p,"实例 5–6 / 6");
    assert.ok(await p.getByRole("button",{name:"下一组实例"}).isDisabled());
    assert.equal(await p.locator(".pattern-edge").count(),8);
    await press(p,"下一种共性");await waitText(p,"实例 1–2 / 6");
    await p.locator(".pattern-debug summary").click();
    await waitText(p,"返回 48 条关系引用");
    await pickView(p,"下一批中心");await waitText(p,"第 2 批");
    assert.deepEqual(await p.locator(".pattern-node.hub strong").allTextContents(),["工作节点 129","工作节点 130"]);
    await pickView(p,"打开工作节点 129");await waitText(p,"工作节点 129");
    await pickView(p,"返回上个对象");await waitText(p,"第 2 批");
    await pickView(p,"上一批中心");await waitText(p,"第 1 批");
    assert.deepEqual(await p.locator(".pattern-node.hub strong").allTextContents(),["工作节点 1","工作节点 2"]);
    assert.ok(await p.getByRole("button",{name:"上一批中心"}).isDisabled());
    assert.equal(await p.locator("#rev").innerText(),revision);
    await p.close();
  });
}
async function verifyOrbit(){
  const {registeredLevels}=await import("../ui/cognition/strata.js");
  const {prepareOrbit,projectLayers}=await import("../ui/cognition/orbit.js");
  const nodes=["device","service","database","project","group","concept"].map((kind,id)=>({id,class:kind}));
  const positions=new Map(nodes.map(n=>[n.id,n.id]));
  const layers=[[0,4],[1],[2,0],[3]].map((objects,depth)=>({name:String(depth),depth,objects}));
  assert.equal(registeredLevels({nodes,layers:layers.slice(0,1)},positions),null);
  const stack=registeredLevels({nodes,layers},positions);
  assert.deepEqual(stack.duplicates,[{i:0,r:2}]);
  const vector=()=>new Float32Array(nodes.length);
  const box={x:0,y:0,w:100,h:100},px=vector(),py=vector();
  prepareOrbit(stack,{x:vector(),y:vector(),z:vector(),root:vector(),anchors:[0]},box,nodes);
  const pose={angle:.36,tilt:-.29,x:0,y:0,zoom:1};
  for(const w of [320,1440])for(const unfold of [0,.2,.4,.6,.8,1]){
    projectLayers(stack,box,{...pose,unfold},w,660,w/2,330,px,py,vector(),vector(),vector());
    const {size,ox,oy,angle}=stack.camera;
    assert.ok([...px,...py,stack.duplicates[0].x,stack.duplicates[0].y].every(Number.isFinite));
    if(unfold<=.4){
      assert.equal(angle,Math.PI*(1-1.25*unfold));
      const distances=[5,0,1,2,3,4].map(i=>Math.hypot((px[i]-ox)/size,(py[i]-oy)/size,stack.orbit.depth[i]));
      assert.ok(distances.every((d,i)=>!i||d<distances[i-1]));
    }
    if(unfold===1){
      assert.ok(py[5]<py[3]&&py[3]<py[2]&&py[2]<py[1]&&py[1]<py[0]);
      assert.equal(py[4],py[0]);
      assert.ok(Math.abs(stack.duplicates[0].y-py[2])<.001);
    }
  }
}
async function verifyDeployment(p){
  const {deployments,deviceShelves}=await import("../ui/cognition/deployment.js");
  const node=(id,entity)=>({id,class:{entity}});
  const hardware={nodes:[1,2,3,4].map(i=>node(i,"device"))};
  const services={nodes:[5,6,7].map(i=>node(i,"service"))};
  const groups=[hardware,services];
  const link=(source,target,kind="hosted_on")=>({fact:{source,target,kind,type:"link"}});
  assert.equal(deployments(groups,[link(5,1,"requires"),link(5,6),link(5,9)]),null);
  const shared=deployments(groups,[link(5,1),link(5,3),link(5,3),link(6,2),link(7,2)]);
  assert.deepEqual(shared.byNode.get(5).map(d=>d.id),[1,3]);
  const [lower,upper]=deviceShelves([[hardware],[services]],shared);
  const dual=upper.find(t=>t.owners.length===2);
  assert.ok(dual.x-dual.width/2>lower.at(-1).x);
  const same=upper.find(t=>t.nodes.length===2);
  assert.equal(same.x,lower[1].x);
  assert.equal(new Set(same.coords.map(([x])=>x)).size,2);
  const all=deployments(groups,[1,2,3,4].map(d=>link(5,d)));
  assert.equal(all.byNode.get(5).length,4);
  const positions=await p.evaluate(()=>Object.fromEntries([...document.querySelectorAll("#tags .tag")]
    .map(({dataset:d})=>[d.object,{hosts:d.hosts,x:+d.x,z:+d.z}])));
  assert.equal(positions[100].hosts,undefined);
  assert.equal(positions[101].hosts,undefined);
  for(const [id,host] of [[102,108],[105,108],[106,110],[104,111],[107,111]]){
    assert.deepEqual(positions[id],positions[host]);
    assert.equal(positions[id].hosts,String(host));
  }
  assert.equal(positions[103].hosts,"109,110");
  assert.ok(positions[109].x<positions[103].x&&positions[103].x<positions[110].x);
  const nearby=()=>p.locator(".tag.same-device").evaluateAll(tags=>tags.map(t=>+t.dataset.object).sort());
  await p.getByRole("button",{name:"定位渲染机 A"}).hover();
  assert.deepEqual(await nearby(),[103,109]);
  await p.getByRole("button",{name:"定位渲染机 B"}).hover();
  assert.deepEqual(await nearby(),[103,106,110]);
  for(const device of ["渲染机 A","渲染机 B"]){
    await press(p,"核对连线 渲染服务 部署在 "+device);
    assert.equal(await p.locator("#modal .statement button").last().innerText(),device);
    await press(p,"关闭");
  }
  await press(p,"按设备对齐");
  assert.equal((await stats(p)).aligned,"false");
  assert.equal(await p.locator("#tags .host-names").count(),0);
  await press(p,"按设备对齐");
  assert.equal((await stats(p)).aligned,"true");
  assert.equal(await p.locator("#tags .tag.shared").count(),1);
  await press(p,"隐藏软件与服务");
  assert.equal(await p.locator(".tag.shared").count(),0);
  await press(p,"显示软件与服务");
  assert.equal((await stats(p)).links,"18");
}
async function verifyAtlas(browser,url){
  await verifyOrbit();
  const p=await makePage(browser,url+"?view=atlas");
  await p.setViewportSize({width:1440,height:940});
  await readyGraph(p);
  const original=await p.locator("#rev").innerText();
  await capture(p,"atlas");
  const page=await stats(p);
  console.log("Overview",page);
  assert.ok(+page.nodes>900&&+page.edges>1700&&+page.labels<30);
  assert.equal(page.layout,"worker");assert.equal(page.nodes,page.visible);
  assert.equal(await readTitle(p),"素材库");
  await press(p,"放大");await press(p,"放大");
  await p.waitForFunction(()=>+document.querySelector("canvas").dataset.zoom>=2);
  await capture(p,"atlas-zoom");
  const enlarged=await stats(p);
  assert.ok(+enlarged.visible<+page.visible);
  await press(p,"立体");
  await p.waitForFunction(()=>document.querySelector("canvas").dataset.spatial==="true");
  const layered=await stats(p);
  assert.equal(+layered.levels,5);
  assert.equal(layered.visible,page.nodes);
  assert.equal(layered.edges,page.edges);
  assert.equal(layered.unfold,"0");
  const slider=p.getByLabel("球面展开程度");
  await capture(p,"atlas-sphere");
  await press(p,"半球剖面");
  await p.waitForFunction(()=>document.querySelector("canvas").dataset.unfold==="40");
  await capture(p,"atlas-cutaway");
  // Drive actual range input events in both directions, including the seam.
  // No object, arc, selection or layout worker should be replaced by a drag.
  const requests=[];
  const record=request=>requests.push(request.resourceType());
  p.on("request",record);
  const profile=await slider.evaluate(async input=>{
    const canvas=document.querySelector("#network canvas"),frames=[];
    const seek=value=>{input.value=value;input.dispatchEvent(new Event("input",{bubbles:true}))};
    seek(40);
    await new Promise(requestAnimationFrame);
    for(let i=0;i<=200;i++){
      const value=i<=100?i:200-i;
      const start=performance.now();
      // Bracket the application's callback in the same animation frame.
      // This excludes the wait for vsync and does not measure GPU completion.
      let begin;
      requestAnimationFrame(()=>{begin=performance.now()});
      seek(value);
      await new Promise(requestAnimationFrame);
      const end=performance.now();
      const {unfold,visible,drawn,selected}=canvas.dataset;
      frames.push({value,unfold,visible,drawn,selected,input:end-start,draw:end-begin});
    }
    const last=canvas.dataset.draws;
    for(let i=0;i<8;i++)await new Promise(requestAnimationFrame);
    if(last!==canvas.dataset.draws||canvas!==document.querySelector("#network canvas"))throw Error("unexpected redraw");
    return frames;
  });
  p.off("request",record);
  assert.deepEqual(requests,[]);
  for(const step of profile){
    assert.equal(+step.unfold,step.value);
    assert.equal(step.visible,page.nodes);
    assert.equal(step.drawn,page.edges);
    assert.equal(step.selected,page.selected);
  }
  for(const key of ["input","draw"]){
    const ms=profile.map(s=>+s[key].toFixed(2)).sort((a,b)=>a-b);
    console.log("Sphere",key,"(ms)",{samples:ms.length,median:ms[100],p95:ms[190],max:ms[200]});
  }
  await press(p,"分层展开");
  await p.waitForFunction(()=>document.querySelector("canvas").dataset.unfold==="100");
  await capture(p,"atlas-spatial");
  await press(p,"只看直连");
  await p.waitForFunction(()=>+document.querySelector("canvas").dataset.drawn===6);
  await capture(p,"atlas-spatial-focus");
  await slider.press("Home");
  await p.waitForFunction(()=>document.querySelector("canvas").dataset.unfold==="0");
  await press(p,"旋转 45°");
  const turned=await stats(p);
  assert.equal(turned.drawn,"6");
  assert.ok(+turned.x>0&&+turned.x<turned.width&&+turned.y>0&&+turned.y<turned.height);
  await press(p,"只看直连");
  await press(p,"放大");
  await p.waitForFunction(()=>+document.querySelector("canvas").dataset.zoom>1);
  const locked=await stats(p);
  await slider.press("End");
  await p.waitForFunction(()=>document.querySelector("canvas").dataset.unfold==="100");
  const unfolded=await stats(p);
  assert.equal(unfolded.zoom,locked.zoom);
  assert.equal(unfolded.x,locked.x);assert.equal(unfolded.y,locked.y);
  await press(p,"旋转 45°");await press(p,"平面");await press(p,"只看直连");
  assert.ok(await slider.isHidden());
  await p.waitForFunction(()=>+document.querySelector("canvas").dataset.drawn===6);
  await capture(p,"atlas-only");await press(p,"只看直连");
  await pickView(p,"查看周围");
  await waitText(p,"渲染机 A");await capture(p,"studio");
  const studio=await stats(p);
  console.log("Studio",studio);
  assert.equal(studio.camera,"perspective");assert.equal(+studio.links,18);
  assert.equal(await p.locator("#tags .tag").count(),12);
  await verifyDeployment(p);
  assert.ok(await p.evaluate(()=>{
    const tags=[...document.querySelectorAll("#tags .tag")];
    return new Set(tags.map(t=>t.dataset.y)).size===4&&tags.some(a=>tags.some(b=>
      a.dataset.level===b.dataset.level&&a.dataset.x!==b.dataset.x&&Number(a.dataset.z)-Number(b.dataset.z)>2));
  }));
  await press(p,"旋转 45°");
  await p.waitForFunction(()=>Number(document.querySelector("canvas").dataset.angle)>1.3);
  await capture(p,"studio-side");
  await press(p,"复位视角");
  await p.waitForFunction(a=>document.querySelector("canvas").dataset.angle===a,studio.angle);
  const orbit=process.env.COGNITION_ORBIT&&process.env.COGNITION_FIGURES;
  const steps=orbit?36:3;
  await p.mouse.move(320,192);await p.mouse.down();
  for(let i=0;i<=steps;i++){
    const x=150*i/steps,y=24*Math.sin(i/steps*Math.PI);
    await p.mouse.move(320+x,192+y);
    if(x>4)await p.waitForFunction(a=>Math.abs(+document.querySelector("canvas").dataset.angle-a)<.01,.59-.008*x);
    if(orbit)await p.screenshot({path:join(orbit,"orbit-"+i+".png"),clip:{x:204,y:133,width:732,height:730},animations:"disabled"});
  }
  await p.mouse.up();
  await capture(p,"studio-orbit");
  assert.equal((await stats(p)).angle,"-0.610");
  assert.equal(await readTitle(p),"素材库");
  await press(p,"只看直连");
  assert.equal((await stats(p)).links,"6");
  await press(p,"只看直连");
  for(const k of ["calls","textures","geometries","triangles"])assert.equal((await stats(p))[k],studio[k]);
  await press(p,"复位视角");
  for(let i=0;i<4;i++)await press(p,"缩小");
  await settle(p);await readyGraph(p);
  assert.equal((await stats(p)).selected,page.selected);
  for(let i=0;i<5;i++)await press(p,"放大");
  await settle(p);await waitText(p,"渲染机 A");
  assert.equal((await stats(p)).links,"18");
  for(const [width,height] of [[320,650],[390,844]]){
    await p.setViewportSize({width,height});
    await p.waitForFunction(()=>{
      const tags=[...document.querySelectorAll("#tags .tag")];
      const names=[...document.querySelectorAll(".shared .host-names button")];
      const row=level=>tags.filter(t=>t.dataset.level===level).map(t=>t.getBoundingClientRect());
      const levels=[...new Set(tags.map(t=>t.dataset.level))].map(row);
      return tags.length===12&&tags.every(t=>!t.hidden)&&names.length===2&&
        names.every(t=>t.scrollWidth<=t.clientWidth)&&levels.every((rects,i)=>!i||
          Math.max(...rects.map(r=>r.bottom))<Math.min(...levels[i-1].map(r=>r.top)));
    });
    await capture(p,width===320?"studio-320":"studio-small");
  }
  await pickView(p,"全景");await readyGraph(p);await capture(p,"atlas-small");
  const portrait=await stats(p);
  assert.ok(+portrait.x>0&&+portrait.x<portrait.width&&+portrait.y>0&&+portrait.y<portrait.height);
  await p.setViewportSize({width:320,height:650});
  await press(p,"立体");await slider.waitFor({state:"visible"});
  await slider.press("Home");
  await slider.press("ArrowRight");
  await p.waitForFunction(()=>document.querySelector("canvas").dataset.unfold==="1");
  await slider.press("End");
  await p.waitForFunction(()=>document.querySelector("canvas").dataset.unfold==="100");
  await capture(p,"atlas-320");
  assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.equal(await p.locator("#rev").innerText(),original);
  await p.close();
  const restart=await makePage(browser,url+"?view=atlas&layout=layers");
  await readyGraph(restart);
  assert.equal(+(await stats(restart)).levels,5);
  assert.equal((await stats(restart)).unfold,"100");
  await press(restart,"查找资源");await restart.getByRole("searchbox").fill("素材主机");
  await pickView(restart,"素材主机 设备");
  assert.equal(await readTitle(restart),"素材主机");
  await restart.waitForFunction(()=>document.querySelector("canvas").dataset.selected==="108");
  assert.equal(+(await stats(restart)).levels,5);
  await pickView(restart,"查看周围");
  await restart.waitForFunction(()=>document.querySelector("#space canvas")?.dataset.camera==="perspective");
  const lost=await restart.evaluate(()=>{
    const gl=document.querySelector("#space canvas").getContext("webgl2");
    const ext=gl.getExtension("WEBGL_lose_context");
    ext?.loseContext();return !!ext;
  });
  if(lost){
    await readyGraph(restart);assert.equal(await readTitle(restart),"素材主机");
    assert.equal(await restart.locator("canvas").count(),1);
  }
  await restart.close();
  const fallback=await makePage(browser,url+"?view=studio",true);
  await readyGraph(fallback);assert.equal((await stats(fallback)).nodes,"12");
  assert.equal((await stats(fallback)).edges,"18");
  await fallback.close();
}
async function verifyContinuation(browser){
  const path=join(temporary,"fanout");
  command(["create",path]);
  const inventory=JSON.parse(command(["sample"]));
  inventory.assets=[{id:1,name:"集中登记",kind:"project"}];
  inventory.links=[];
  for(let id=2;id<=141;id++){
    inventory.assets.push({id,name:"登记设备 "+id,kind:"device"});
    inventory.links.push({id,type:"link",source:1,kind:"requires",target:id,until:null});
  }
  command(["ingest",path],JSON.stringify(inventory));
  await launch(["open",path,"0"],async url=>{
    const p=await makePage(browser,url);
    const original=await p.locator("#rev").innerText();
    await readyGraph(p);
    assert.equal((await stats(p)).nodes,"141");
    await capture(p,"fanout");
    assert.equal(await p.locator("#content .relation").count(),20);
    await press(p,"下一页直接关系");await waitText(p,"登记设备 22");
    await press(p,"上一页直接关系");
    await press(p,"局部模型");
    assert.equal(await p.locator("#tags .tag").count(),12);
    await press(p,"下一组位置");await capture(p,"fanout-slice");
    await press(p,"返回点图");await readyGraph(p);
    await pickView(p,"列表");
    assert.equal(await p.locator("#listing .row").count(),141);
    await press(p,"查询关联");await press(p,"自定义路径");
    await p.getByLabel("第 1 步关系").selectOption("requires");
    await pickView(p,"查询路径");await waitText(p,"沿指定关系找到 128 个对象");
    await waitText(p,"部分结果");
    await readyGraph(p);
    assert.equal((await stats(p)).nodes,"129");
    await press(p,"路径图");await readyGraph(p);await capture(p,"fanout-projection");
    assert.equal(await p.locator(".choices-list .row").count(),20);
    await press(p,"下一页查询对象");
    await p.locator(".choices-list .row").first().click();
    await press(p,"只看路径");
    await p.waitForFunction(()=>+document.querySelector("canvas").dataset.drawn===1);
    await press(p,"只看路径");
    await press(p,"清单");
    assert.equal(await p.locator("#listing .row").count(),129);
    await pickView(p,"继续展开");await waitText(p,"沿指定关系找到 140 个对象");
    const names=await p.locator("#listing .row strong").allTextContents();
    assert.equal(names.length,141);assert.equal(new Set(names).size,141);
    assert.equal(await p.locator("#listing .list-edge").count(),140);
    assert.equal(await p.getByRole("button",{name:"继续展开"}).count(),0);
    assert.equal(await p.locator("#rev").innerText(),original);
    await p.close();
  });
}
async function verifyPatterns(browser,url){
  const p=await makePage(browser,url+"?view=patterns");
  await p.setViewportSize({width:1440,height:940});
  const rev=await p.locator("#rev").innerText();
  assert.equal(await readTitle(p),"发现共性");
  const heading=p.locator(".pattern-heading h2");
  assert.equal(await heading.innerText(),"多个项目直接依赖同一个数据库");
  assert.deepEqual(await p.locator(".pattern-node strong").allTextContents(),["财务对账","订单库","商城下单","云端影棚","素材库","客户审片"]);
  assert.equal(await p.locator(".pattern-option").count(),2);
  assert.equal(await p.locator(".pattern-edge").count(),4);
  await capture(p,"patterns");
  await press(p,"查看客户审片的直接关系 #1005");
  await waitText(p,"关系 #1005");await waitText(p,"登记来源");
  await capture(p,"patterns-proof");
  await pickView(p,"推演忽略这条关系");
  await waitText(p,"推演后不再重复");
  assert.equal(await p.locator(".omitted [data-relation='1005']").count(),1);
  assert.equal(await p.locator(".pattern-option").count(),2);
  await capture(p,"patterns-without");
  await press(p,"下一种共性");
  assert.equal(await heading.innerText(),"多个服务直接依赖同一个数据库");
  await waitText(p,"镜头索引");
  assert.equal(await p.locator(".omitted").count(),0);
  await pickView(p,"恢复原图");await waitText(p,"发现 2 种重复结构");
  await capture(p,"patterns-services");
  await pickView(p,"打开素材库");await waitText(p,"渲染机 A");
  assert.equal(await readTitle(p),"素材库");
  await pickView(p,"返回上个对象");await waitText(p,"镜头索引");
  await press(p,"上一种共性");
  await pickView(p,"查订单库的使用方");await waitText(p,"商城下单");
  await pickView(p,"退出投影");await waitText(p,"发现共性");
  await p.getByLabel("查找共性的范围").selectOption("near");
  await waitText(p,"这里还没发现重复结构");
  await p.getByLabel("查找共性的范围").selectOption("catalog");
  await waitText(p,"本页 128 个中心");
  await p.getByLabel("查找共性的范围").selectOption("sample");
  await waitText(p,"18 个中心");
  await pickView(p,"已存概念");await waitText(p,"可共同用于成本核算");
  await pickView(p,"发现共性");await waitText(p,"18 个中心");
  for(const [width,height] of [[910,655],[780,850],[390,844],[320,650]]){
    await p.setViewportSize({width,height});
    assert.ok(await p.evaluate(()=>{
      const view=document.querySelector("#patterns");
      return document.documentElement.scrollWidth<=innerWidth&&view.scrollWidth<=view.clientWidth+1&&
        [...view.querySelectorAll("button")].every(e=>e.getBoundingClientRect().right<=view.getBoundingClientRect().right+1);
    }));
    await capture(p,"patterns-"+width);
  }
  assert.equal(await p.locator("#rev").innerText(),rev);
  await p.close();
}

async function verifyPatternWorkspace(browser){
  const path=join(temporary,"empty-abstract");
  command(["create",path]);
  const feed=JSON.parse(command(["pattern-sample"]));
  assert.equal(feed.assets.length,18);assert.equal(feed.links.length,23);
  const imported=JSON.parse(command(["ingest",path],JSON.stringify(feed)));
  assert.equal(imported.applied,63);
  assert.equal(imported.discovery.centers,18);
  assert.equal(imported.discovery.scanned,46);
  assert.equal(imported.discovery.scope_truncated,false);
  const recent=JSON.parse(command(["patterns",path]));
  assert.equal(recent.centers,18);
  assert.equal(recent.output,8);
  assert.deepEqual(recent.patterns.map(({shape,count})=>({shape,count})),imported.discovery.patterns);
  const result=JSON.parse(command(["patterns",path,"53","105","106"]));
  assert.equal(result.patterns.length,2);
  await launch(["open",path,"0"],async url=>{
    const p=await makePage(browser,url,true);
    await pickView(p,"抽象网");await waitText(p,"当前范围没有概念");
    await pickView(p,"从直接关系发现共性");
    await waitText(p,"发现 2 种重复结构");
    assert.equal(await p.locator(".pattern-edge").count(),4);
    await press(p,"查看财务对账的直接关系 #51");await waitText(p,"工作室业务登记 #1");
    await press(p,"关闭");
    await pickView(p,"已存概念");await waitText(p,"当前范围没有概念");
    assert.equal(await p.locator("#rev").innerText(),"版本 1");
    await p.close();
  });
}

async function verifyWorkspace(browser){
  command(["create",dir]);
  const inventory=JSON.parse(command(["sample"]));
  inventory.assets[0].name="本机演练官网";
  const ingested=JSON.parse(command(["ingest",dir],JSON.stringify(inventory)));
  assert.equal(ingested.applied,55);
  const serve=fn=>launch(["open",dir,"0"],fn);
  await serve(async url=>{
    const {origin}=new URL(url);
    const denied=await fetch(origin+"/rpc",{method:"POST",headers:{origin,"content-type":"application/json"},body:'"workspace"'});
    assert.equal(denied.status,403);
    const p=await makePage(browser,url);
    await waitText(p,"本机工作区");assert.equal(await readTitle(p),"本机演练官网");
    assert.equal(await p.getByText("变更维护方").count(),0);
    await pickView(p,"查询投影");await waitText(p,"关联 1 台设备");
    assert.equal(await p.getByRole("button",{name:"示例"}).count(),0);
    assert.doesNotMatch(await p.locator("body").innerText(),/财务对账|商城下单|工作室官网/);
    await pickView(p,"退出投影");
    assert.equal(await readTitle(p),"本机演练官网");
    await press(p,"分层管理");await press(p,"添加层级");
    await p.getByLabel("层级名称").fill("归档 <b>核对</b>");
    await p.getByRole("checkbox",{name:/数据与副本/}).check();
    await press(p,"保存层级");await waitText(p,"已写入版本 2");
    await press(p,"分层管理");await press(p,"调整所在层");
    await p.getByRole("checkbox",{name:/归档/}).check();
    await press(p,"保存位置");await waitText(p,"归档 <b>核对</b>");
    assert.equal(await p.locator("#identity b").count(),0);
    await p.close();
    const atlas=await openAtlas(browser,url,"layers");
    assert.equal(await readTitle(atlas),"本机演练官网");
    await atlas.close();
  });
  await serve(async url=>{
    const p=await makePage(browser,url,true);
    await waitText(p,"归档 <b>核对</b>");
    await press(p,"分层管理");
    await p.getByRole("button",{name:/归档 .*高度/}).click();
    await press(p,"删除此层");await press(p,"确认删除");await waitText(p,"层内还有对象");
    await press(p,"关闭");
    await press(p,"分层管理");
    await p.getByRole("button",{name:/硬件与设备 高度/}).click();
    await p.getByRole("checkbox",{name:/数据与副本/}).check();
    await press(p,"保存层级");await waitText(p,"层级不能循环");
    await press(p,"关闭");
    const updated={...inventory,assets:[{id:80,name:"第二台设备",kind:"device"}],links:[],sequence:2};
    command(["ingest",dir],JSON.stringify(updated));
    await press(p,"同步内核");await waitText(p,"版本 4");
    await press(p,"查找资源");await waitText(p,"第二台设备");
    await p.close();
  });
  const result=JSON.parse(command(["query",dir],'{"read":{"op":"search","term":"本机演练","limit":1}}\n'));
  assert.equal(result.answer.nodes[0].layers.length,2);
}
async function verifyResourceTasks(browser){
  // Synthetic Git references, isolated owner. Real project reads are
  // covered separately by docs/experiments/pilot/exercise.py.
  const base=realpathSync(temporary),workspace=join(base,"pilot");
  const manifest=join(base,"manifest.json");
  const makeCopy=(letter,i)=>{
    const path=join(base,"copy-"+letter);
    mkdirSync(join(path,".git/refs/heads"),{recursive:true});
    writeFileSync(join(path,".git/HEAD"),"ref: refs/heads/main\n");
    writeFileSync(join(path,".git/refs/heads/main"),String(i+1).repeat(40)+"\n");
    return {name:"副本 "+letter,path,release:!i};
  };
  const repo=makeCopy("本机",2).path;
  const local=join(base,"single");
  const actual=(op,...args)=>JSON.parse(command(["pilot",op,local,...args]));
  actual("local",repo);
  await launch(["pilot","serve",local,"0"],async url=>{
    const p=await browser.newPage({viewport:{width:1380,height:912}});
    p.setDefaultTimeout(7500);
    p.on("pageerror",err=>errors.push(err.message));
    await p.goto(url);
    await waitText(p,"读取本机版本");
    assert.equal(actual("list").tasks.length,0);
    assert.equal(await p.getByLabel("选择读取目标").locator("option").count(),1);
    assert.doesNotMatch(await p.locator("body").innerText(),/跟随当前发布|运维团队|SQLite|变更维护方/);
    await press(p,"在图中查看");await waitText(p,"包含副本");
    await press(p,"资源任务");await waitText(p,"读取本机版本");
    assert.equal(actual("list").tasks.length,0);
    await press(p,"读取本机版本");await waitText(p,"已核对两端回执");
    assert.equal(await p.locator(".pt-version strong").innerText(),"3".repeat(10));
    const request=await p.locator(".pt-report>.pt-line code").first().innerText();
    assert.equal(actual("receipt",request).role,"selected");
    await p.setViewportSize({width:320,height:740});
    assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
    writeFileSync(join(repo,".git/refs/heads/main"),"4".repeat(40)+"\n");
    await press(p,"读取本机版本");await waitText(p,"4444444444");
    assert.equal(await p.locator(".pt-version strong").innerText(),"4".repeat(10));
    assert.equal(actual("receipt",request).commit,"3".repeat(40));
    await p.close();
  });
  assert.equal(actual("local",repo).catalog.release,null);
  assert.equal(actual("list").tasks.length,2);
  console.log("Local checkout OK · explicit target, live HEAD, old receipt, restart, 320px and no implicit read");
  const copies=["A","B"].map(makeCopy);
  writeFileSync(manifest,JSON.stringify({project:"页面样本",dependency:"素材库",host:"设备 21",
    relay:"纯中继",relay_builds:false,copies}));
  const admin=(op,...args)=>JSON.parse(command(["pilot",op,workspace,...args]));
  admin("init",manifest);
  const serve=fn=>launch(["pilot","serve",workspace,"0"],fn);
  const open=async url=>{
    const p=await browser.newPage({viewport:{width:1380,height:912}});
    p.setDefaultTimeout(7500);
    p.on("pageerror",err=>errors.push(err.message));
    await p.goto(url);
    await waitText(p,"核对依赖并读版本");
    return p;
  };
  await serve(async url=>{
    const p=await open(url);
    await waitText(p,"等候首次核对");
    admin("switch","102");
    await press(p,"核对依赖并读版本");await waitText(p,"副本 B · 读取时的发布副本");
    assert.equal(await p.locator(".pt-version strong").innerText(),"2".repeat(10));
    assert.match(await p.locator(".pt-proof").innerText(),/副本 B/);
    assert.doesNotMatch(await p.locator(".pt-proof").innerText(),/副本 A/);
    const request=await p.locator(".pt-report>.pt-line code").first().innerText();
    assert.equal(admin("receipt",request).registration.replica,102);
    await press(p,"执行轨迹");await waitText(p,"请求目标端");
    await press(p,"后台复核");await waitText(p,"本次核对 3 项");
    await press(p,"重新核对当前登记");await waitText(p,"核对记录已更新");
    assert.equal(admin("list").tasks.length,1);
    await p.getByLabel("选择读取目标").selectOption({label:"只读 副本 A"});
    await press(p,"核对依赖并读版本");await waitText(p,"副本 A · 用户指定的副本");
    assert.equal(await p.locator(".pt-version strong").innerText(),"1".repeat(10));
    await press(p,"变更维护方");await press(p,"取消");
    assert.equal(admin("list").tasks.length,2);
    await press(p,"变更维护方");await press(p,"确认变更");
    await waitText(p,"维护方 · 本人");await waitText(p,"运维团队 → 本人");
    await press(p,"在图中查看");await waitText(p,"包含副本");
    const revision=await p.locator("#rev").innerText();
    assert.equal(await p.locator("#space canvas").getAttribute("data-aligned"),"true");
    for(const id of [101,102]){
      const tag=p.locator(`#tags .tag[data-object="${id}"]`);
      assert.equal(await tag.getAttribute("data-hosts"),"21");
      assert.equal(await tag.locator(".host-names").innerText(),"设备 21");
    }
    assert.deepEqual(await p.locator("#tags .tag:not(.machine)[data-hosts]").evaluateAll(
      tags=>tags.map(tag=>+tag.dataset.object).sort((a,b)=>a-b)),[101,102]);
    await press(p,"核对连线 副本 A 位于 设备 21");
    assert.equal(await p.locator("#modal .statement button").last().innerText(),"设备 21");
    await press(p,"关闭");
    await pickView(p,"全景");await readyGraph(p);
    await press(p,"立体");
    for(const [name,value] of [["完整球体","0"],["半球剖面","40"],["分层展开","100"]]){
      await press(p,name);
      await p.waitForFunction(v=>document.querySelector("#network canvas")?.dataset.unfold===v,value);
    }
    await pickView(p,"返回上个对象");
    assert.equal(await p.locator("#rev").innerText(),revision);
    assert.equal(await p.locator("#space canvas").getAttribute("data-aligned"),"true");
    assert.equal(admin("list").tasks.length,3);
    await press(p,"副本 A 包含副本 · 副本");
    await press(p,"选中这份副本");
    await waitText(p,"尚未发起读取");
    assert.equal(await p.getByLabel("选择读取目标").inputValue(),"101");
    assert.equal(admin("list").tasks.length,3);
    assert.equal(await p.locator(".pt-version").count(),0);
    await press(p,"在图中查看");await waitText(p,"包含副本");
    await pickView(p,"定位副本 A");
    assert.equal(await readTitle(p),"副本 A");
    await press(p,"资源任务");await waitText(p,"核对副本登记");
    await press(p,"核对副本登记");await waitText(p,"本次核对 6 项");
    await press(p,"结果与依据");await waitText(p,"核对编号");
    for(const width of [1440,1120,940,820,620,390,360,320]){
      await p.setViewportSize({width,height:810});
      assert.ok(await p.evaluate(()=>document.documentElement.scrollWidth<=innerWidth+1),"overflow at "+width);
    }
    await p.setViewportSize({width:390,height:844});
    await press(p,"核对依赖并读版本");await waitText(p,"已核对两端回执");
    const head=await p.locator("#pt-detail").boundingBox();
    assert.ok(head.y>=-1&&head.y<200);
    const extra=join(base,"added.json");
    writeFileSync(extra,JSON.stringify(makeCopy("C",2)));
    admin("add",extra);
    admin("switch","103");
    await press(p,"核对副本登记");await waitText(p,"已修正 3 项");
    await waitText(p,"仅登记");
    const destination=p.getByLabel("选择读取目标");
    await destination.selectOption("current");
    assert.ok(await destination.locator('option[value="103"]').isDisabled());
    assert.ok(await p.getByRole("button",{name:"核对依赖并读版本"}).isDisabled());
    assert.equal(admin("list").tasks.length,6);
    assert.equal(admin("receipt",request).registration.replica,102);
    await p.close();
  });
  await serve(async url=>{
    const atlas=await openAtlas(browser,url,"sphere");
    await press(atlas,"资源任务");await waitText(atlas,"核对依赖并读版本");
    assert.equal(admin("list").tasks.length,6);
    await atlas.close();
    const p=await open(url);
    await waitText(p,"维护方 · 本人");
    await waitText(p,"核对了 3 份登记");
    await press(p,"核对依赖并读版本");await waitText(p,"副本 C · 读取时的发布副本");
    assert.equal(await p.locator(".pt-version strong").innerText(),"3".repeat(10));
    await waitText(p,"仅确认项目的登记依赖");
    await waitText(p,"副本 C 自身的依赖未证实");
    admin("turnover","101");
    await press(p,"核对依赖并读版本");await waitText(p,"未完成");
    assert.equal(await p.locator(".pt-version").count(),0);
    assert.ok(await p.getByRole("button",{name:"核对依赖并读版本"}).isDisabled());
    assert.equal(admin("list").tasks.length,8);
    await p.close();
  });
  // Optional local model. No model process is needed for the ordinary regression.
  const port=process.env.COGNITION_PILOT_MODEL_PORT;
  if(port)await launch(["pilot","serve",workspace,"0",port,"qwen2.5-1.5b-local"],async url=>{
    const p=await open(url);
    p.setDefaultTimeout(30000);
    await press(p,"问本机助手");
    await p.getByLabel("你的问题").fill("请读取页面样本的当前发布版本，给我完整提交号。");
    await press(p,"交给本机助手");await waitText(p,"问题中的目标与本次授权不符");
    const stopped=admin("list").tasks[0],record=admin("log",stopped.task);
    assert.equal(stopped.state,"incomplete");
    assert.equal(record.verified.length,0);
    assert.equal(record.log.actions.at(-1).event.tool.result.reason,"scope_mismatch");
    await press(p,"执行轨迹");await waitText(p,"问题中的目标与本次授权不符");
    await press(p,"问本机助手");
    await p.getByLabel("本次允许助手做什么").selectOption("102");
    await p.getByLabel("你的问题").fill("只读「副本 B」的 Git 版本，给我请求编号，再核对该副本是否依赖素材库。");
    await press(p,"交给本机助手");await waitText(p,"本机助手已交付");
    await waitText(p,"副本 B · 用户指定的副本");
    assert.equal(await p.locator(".pt-version strong").innerText(),"2".repeat(10));
    const delivery=admin("log",admin("list").tasks[0].task);
    const answer=delivery.log.actions.find(a=>a.event.delivery)?.event.delivery.text;
    assert.match(answer,/副本 B → 素材库/);
    assert.ok(answer.includes(delivery.verified[0].request));
    await p.close();
    console.log("Local assistant OK · explicit scope, stop reason, exact copy and evidence delivery");
  });
  console.log("Resource tasks OK · role switch, pinned copy, receipts, assignment, new copy, independent path, dual graph, mobile, restart and device replacement");
}
(async()=>{
  let browser;
  try{
    browser=await chromium.launch({channel:"chrome",args:["--enable-unsafe-swiftshader"]});
    if(process.env.COGNITION_PILOT_ONLY){await verifyResourceTasks(browser);assert.deepEqual(errors,[]);return}
    if(!process.env.COGNITION_ATLAS_ONLY&&!process.env.COGNITION_SCALE_ONLY){
      await launch(["serve","0"],url=>verifyPatterns(browser,url));
      await verifyPatternWorkspace(browser);
      if(process.env.COGNITION_PATTERNS_ONLY){assert.deepEqual(errors,[]);console.log("Pattern discovery OK");return}
    }
    if(!process.env.COGNITION_ATLAS_ONLY){
      await verifyLayout();await verifyScale(browser);
      if(process.env.COGNITION_SCALE_ONLY){assert.deepEqual(errors,[]);return}
    }
    await launch(["serve","0"],url=>verifyAtlas(browser,url));
    if(process.env.COGNITION_ATLAS_ONLY){assert.deepEqual(errors,[]);return}
    await launch(["serve","0"],url=>verifySample(browser,url));
    await launch(["serve","0"],url=>verifyProjections(browser,url));
    await verifyWorkspace(browser);
    await verifyContinuation(browser);
    await verifyResourceTasks(browser);
    assert.deepEqual(errors,[]);
    console.log("Cognition page OK · 3D, mapping, dependency projections, alternatives, directed paths, receipts, version checks, undo, fallback, private workspace, restart and 140-device continuation");
  }finally{
    await browser?.close();
    rmSync(temporary,{recursive:true,force:true});
  }
})().catch(err=>{console.error(err.stack.replace(/#[a-f0-9]{32}/gi,"#hidden"));process.exitCode=1});
