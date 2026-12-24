import {$,el,icon,button,notify,options} from "./view.js";
import {distances} from "./paths.js";
import {createSpace,groupsOf} from "./space.js";
import {deployments,devicePlan} from "./deployment.js";
import {diagram,showList} from "./diagram.js";
import {memberships} from "./mapping.js";
import {createNetwork,topology} from "./network.js";
import {questionBar} from "./projection.js";
import {patternDiagram} from "./patterns.js";

// Temporary grouping never modifies node.layers. In a host projection
// only a registered hosted_on link can put a resource beside a device.
function groupProjection(state){
  const {scene,query:q}=state;
  if(!q?.grouping||q.grouping==="levels")return groupsOf(scene);
  const byHost=q.grouping==="host";
  const depth=distances(q.analysis.index,q.spec.root,true);
  const groups=new Map();
  function add(id,name,rank,node){
    if(!groups.has(id))groups.set(id,{id,name,depth:rank,nodes:[]});
    groups.get(id).nodes.push(node);
  }
  for(const node of scene.view.nodes){
    if(node.class==="concept")continue;
    if(!byHost){
      const rank=depth.get(node.id);
      add("hop-"+rank,rank==null?"路径省略":rank?rank+" 跳":"查询起点",rank??depth.size,node);
      continue;
    }
    if(node.class.entity==="device"){add("hosts","设备",0,node);continue}
    const devices=new Set((q.analysis.index.forward.get(node.id)||[])
      .filter(d=>d.fact.kind==="hosted_on").map(d=>d.fact.target));
    if(!devices.size)add("other","无直接部署登记",2,node);
    for(const id of devices)add("host-"+id,state.nodes.get(id).name,1,node);
  }
  return [...groups.values()].sort((a,b)=>a.depth-b.depth);
}

export function stage(cb){
  let view,disposeDiagram,hidden=new Set(),labels=true,spacing=2.88,collapsed=false;
  let current,groups=[],webgl=true,cloud,cloudKey,cloudMode,lastPose;
  let hosts,align=true,machinePage=0,perPage=0;
  const capacity=()=>Math.max(2,Math.floor(($("stage").clientWidth-84)/118));
  const resize=new ResizeObserver(()=>{
    if(current?.plan&&view&&capacity()!==perPage){machinePage=0;draw()}
  });
  resize.observe($("stage"));
  function devicePage(){
    const {columns}=current.plan;
    perPage=capacity();
    const pages=Math.ceil(columns.length/perPage);
    const at=columns.findIndex(c=>c.device.id===current.selected.id||c.programs.includes(current.selected));
    if(at!==-1)machinePage=Math.floor(at/perPage);
    machinePage=Math.min(machinePage,pages-1);
    const select=step=>{
      const target=columns[(machinePage+step)*perPage].device;
      cb.pick(target);
    };
    const prev=button("","ChevronLeft",()=>select(-1)),next=button("","ChevronRight",()=>select(1));
    prev.disabled=!machinePage;next.disabled=machinePage===pages-1;
    prev.setAttribute("aria-label","上一组设备");next.setAttribute("aria-label","下一组设备");
    const start=machinePage*perPage,items=columns.slice(start,start+perPage);
    $("machine-pages").replaceChildren(prev,el("span","", (start+1)+"–"+(start+items.length)+" / "+columns.length),next);
    $("machine-pages").hidden=pages<=1;
    return items;
  }
  let only=false,lens=false,lensPage=0,lastId;
  let mapping=new URLSearchParams(location.search).get("view")==="mapping";
  const narrow=()=>matchMedia("(max-width: 1050px)").matches;
  function camera(front){
    const b=$("camera");
    b.setAttribute("aria-pressed",String(front));
    b.title=front?"切换立体视角":"正视图";
    b.setAttribute("aria-label",b.title);
  }
  function draw(){
    if(current.plan){
      const columns=devicePage();
      view.build(current,{hidden:new Set(),labels:true,spacing:3.95,groups:current.plan.levels,camera,
        hosts:current.plan.hosts,columns,limit:64});
      $("hint").textContent="拖动旋转 · 点设备查看程序";
      $("legend").replaceChildren();
      return;
    }
    const links=memberships(current);
    const bridge=$("bridge");
    bridge.hidden=!links.matches.length;
    bridge.setAttribute("aria-pressed",String(mapping));
    bridge.title=mapping?"收起关联概念":"把所选实体连接到概念与读数";
    const dock=mapping&&links.matches.length?links:null;
    const capped=view.build(current,{hidden,labels,spacing,groups,camera,dock,only,limit:36,
      hosts:align?hosts:null});
    if(hosts){
      $("hint").textContent=align?"拖动旋转 · 悬停查看同机资源":"拖动旋转 · 滚轮缩放 · 点线查依据";
      $("legend").replaceChildren(el("span","key","直接关系"),
        el("span","key muted",align?"部署关系":"其他联系"));
    }
    $("scope").querySelector(".cap")?.remove();
    $("scope").hidden=!capped&&!lens;
    if(capped)$("scope").append(el("span","cap","仅绘部分连线，可在列表核对其他关系"));
  }
  $("bridge").onclick=()=>{mapping=!mapping;draw()};
  function layers(){
    const panel=$("layers");
    const count=hidden.size;
    const toggle=button("图层"+(count?" · "+(groups.length-count)+"/"+groups.length:""),"Layers3",()=>{
      if(narrow())panel.classList.toggle("expanded");
      else collapsed=!collapsed;
      layers();
    },"layer-trigger");
    const open=narrow()?panel.classList.contains("expanded"):!collapsed;
    toggle.setAttribute("aria-expanded",String(open));
    toggle.append(icon(open?"ChevronUp":"ChevronDown"));
    panel.replaceChildren(toggle);
    if(!open)return;
    if(hosts){
      const b=button("按设备对齐","Server",()=>{align=!align;layers();draw()},"label-toggle align-hosts");
      b.setAttribute("aria-pressed",String(align));
      b.title="同机资源排在设备上方，多机资源显示所有已知设备";
      panel.append(b);
    }
    if(current.query){
      const types=[["levels","按登记分层"],["distance","按相距跳数"]];
      if(current.scene.view.facts.some(d=>d.fact.kind==="hosted_on"))types.push(["host","按部署设备"]);
      const select=options("投影分组",types,current.query.grouping||"levels",grouping=>{
        current.query.grouping=grouping;
        hidden.clear();
        cb.render();
      });
      panel.append(select);
    }
    const choices=el("div","layer-list");
    for(const g of [...groups].reverse()){
      const visible=!hidden.has(g.id);
      const item=button(el("span","",g.name),null,()=>{
        visible?hidden.add(g.id):hidden.delete(g.id);layers();draw();
      },"layer");
      item.prepend(el("small","","L"+(g.depth+1)));item.append(icon(visible?"Eye":"EyeOff"));
      item.title=(visible?"隐藏":"显示")+g.name+" · "+g.nodes.length+" 个位置";
      item.setAttribute("aria-pressed",String(visible));
      item.setAttribute("aria-label",(visible?"隐藏":"显示")+g.name);
      const pinned=g.nodes.some(n=>n.id===current.selected.id)&&
        !groups.some(other=>other.id!==g.id&&!hidden.has(other.id)&&other.nodes.some(n=>n.id===current.selected.id));
      if(visible&&(pinned||groups.length-count<=1)){
        item.disabled=true;item.title="保留所选对象的最后一个可见位置";
      }
      choices.append(item);
    }
    const slider=el("input");
    slider.type="range";slider.min="2.32";slider.max="4.12";slider.step="0.04";slider.value=spacing;
    slider.setAttribute("aria-label","图层间距");
    slider.oninput=()=>{spacing=Number(slider.value);draw()};
    const text=button(labels?"隐藏标注":"显示标注",labels?"Eye":"EyeOff",()=>{labels=!labels;layers();draw()},"label-toggle");
    panel.append(choices);
    if(new Set(groups.map(g=>g.depth)).size>1)panel.append(el("label","spacing","层距",slider));
    panel.append(text);
    if(count)panel.append(button("显示全部","Layers3",()=>{hidden.clear();layers();draw()},"label-toggle"));
  }

  function layouts(s,layout){
    const box=$("layouts");
    box.hidden=!s.query;
    if(!s.query){box.replaceChildren();return}
    const choices=[["space","三维","Boxes"],["flow","路径图","GitBranch"],["list","清单","List"]];
    const controls=choices.map(([key,name,symbol])=>{
      const b=button(name,symbol,()=>cb.layout(key));
      b.disabled=key==="space"&&(!webgl||s.hasConcepts);
      if(b.disabled)b.title=key==="space"&&s.hasConcepts?"概念与实体的映射在路径图中查看":"请缩小查询范围或使用清单";
      b.setAttribute("aria-pressed",String(key===layout));
      return b;
    });
    box.replaceChildren(el("div","switch",...controls),button("退出投影","X",cb.exit,"leave"));
  }
  function fallback(){
    view?.dispose();view=null;webgl=false;
    if(!current)return;
    if(current.query)current.query.layout="flow";
    cb.render();
    notify("三维渲染暂不可用，已保留同一批对象的平面关系图。");
  }
  function graphOptions(pose,channels,levels,count){
    const focus=$("scope").querySelector(".visible-count");
    if(focus){
      focus.hidden=!pose.only||count==null;
      const name=(current.query?"路径":"直连")+" · 当前画面 "+count+" 条";
      if(!focus.hidden&&focus.textContent!==name)focus.textContent=name;
    }
    const free=$("scope").querySelector(".free-space");
    if(free)free.hidden=!pose.spatial||levels!==0;
    const control=$("scope").querySelector(".channel");
    if(control){
      control.hidden=!channels||pose.zoom>=2.25||pose.only;
      const name=pose.separate?"收拢跨群连线":"展开跨群连线";
      if(control.textContent!==name)control.textContent=name;
    }
    for(const [id,on] of [["planar",!pose.spatial],["spatial",pose.spatial],["focus-lines",pose.only]]){
      const button=$(id);
      if(button.getAttribute("aria-pressed")!==String(on))button.setAttribute("aria-pressed",String(on));
    }
    $("rotate").hidden=!pose.spatial;
    const shape=levels===0?"自由布局":levels==null?"正在排列":pose.unfold<.32?"实体由外向内聚合":pose.unfold<.53?"半球剖面":"按登记分层";
    const note=pose.spatial?shape+" · 拖动旋转":"拖动平移 · 双击进入局部";
    const hint=note+" · "+Math.round(pose.zoom*100)+"%";
    if($("hint").textContent!==hint)$("hint").textContent=hint;
  }
  function points(s,mode,data,settings){
    const key=s.atlas||s.scene;
    if(!cloud||cloudKey!==key||cloudMode!==mode){
      cloud?.dispose();cloudKey=key;cloudMode=mode;
      cloud=createNetwork($("network"),data,{
        select:mode==="space"?cb.inspectPoint:cb.pick,mark:cb.mark,change:graphOptions,
        enter(node){
          if(s.atlas||mode==="concept"||mode==="flow"&&s.hasConcepts){cb.local(node);return}
          if(!webgl){cb.pick(node);notify("当前环境保留平面点图，右侧可核对关系。");return}
          if(node.id!==current.selected.id&&!current.query){cb.local(node);return}
          lens=true;lensPage=0;
          if(current.query){
            current.query.layout="space";
            if(node.id!==current.selected.id){cb.pick(node);return}
          }
          cb.render();
        }
      },mode==="concept"?{spatial:false}:settings?.cloud||lastPose||(s.query?{spatial:mode==="space"}:null));
      graphOptions(cloud.pose());
    }
    cloud.set(s.selected.id,s.query);
  }
  function dropCloud(){
    lastPose=cloud?.pose()||lastPose;
    cloud?.dispose();cloud=null;cloudKey=null;
  }
  function leaveDetail(){
    if(lens){lens=false;lensPage=0;cb.render()}
    else if(!current.query)cb.overview();
  }
  // One object can have many placements. Reserve room for the subject and
  // path first, then page through actual neighbors. Never add implied edges.
  function cutaway(s,all){
    const order=new Set([s.selected.id,...(s.query?.path?.ids||[])]);
    const direct=new Set(order);
    for(const {fact:f} of s.scene.view.facts){
      if(f.type!=="link")continue;
      if(direct.has(f.source))order.add(f.target);
      if(direct.has(f.target))order.add(f.source);
    }
    const byId=new Map();
    for(const g of all)for(const n of g.nodes){
      if(!byId.has(n.id))byId.set(n.id,[]);
      byId.get(n.id).push({g,n});order.add(n.id);
    }
    const subject=byId.get(s.selected.id)?.[0];
    const rest=[...order].flatMap(id=>byId.get(id)||[]).filter(p=>p!==subject);
    const count=Math.max(1,Math.ceil(rest.length/11));
    lensPage=Math.min(lensPage,count-1);
    const shown=rest.slice(lensPage*11,lensPage*11+11);
    if(subject)shown.unshift(subject);
    const set=new Set(shown);
    groups=all.map(g=>({...g,nodes:g.nodes.filter(n=>byId.get(n.id).some(p=>p.g===g&&set.has(p)))})).filter(g=>g.nodes.length);
    const step=delta=>{lensPage+=delta;hidden.clear();cb.render()};
    const prev=button("","ChevronLeft",()=>step(-1)),next=button("","ChevronRight",()=>step(1));
    prev.disabled=!lensPage;next.disabled=lensPage===count-1;
    prev.setAttribute("aria-label","上一组位置");next.setAttribute("aria-label","下一组位置");
    $("scope").append(button("返回点图","ArrowLeft",leaveDetail),
      el("span","","局部 "+shown.length+" / "+(rest.length+(subject?1:0))+" 个位置"));
    if(count>1)$("scope").append(prev,el("span","",lensPage+1+" / "+count),next);
  }
  function scope(s,data,mode){
    const panel=$("scope");
    const page=s.atlas;
    const limited=data.truncated||page?.start!=null||page?.after!=null;
    const caption=el("span","",(limited?"本页 · ":"")+data.nodes.length.toLocaleString()+" 个对象　"+
      (page&&limited?"页内 ":"")+data.arcs.length.toLocaleString()+" 条连接");
    caption.title="点大小随连接数变化，颜色区分邻近的点群。连线只表示两两关系，方向和依据请点选后查看。";
    const visible=el("strong","visible-count"),free=el("span","free-space","自由布局 · 无分层示意");
    visible.hidden=free.hidden=true;
    panel.append(caption,visible,free);
    if(data.truncated)panel.append(el("strong","","部分连接"));
    if(data.arcs.length>=160){
      const b=button("展开跨群连线",null,()=>cloud?.unbundle(),"channel");
      b.hidden=true;b.title="密集的跨群连线共用中段，放大后自动分开";
      panel.append(b);
    }
    if(page?.boundary.length)panel.append(el("strong","","外圈标记跨页连接"));
    if(page?.start!=null)panel.append(button("首页","ArrowLeft",()=>cb.page(null)));
    if(page?.after!=null)panel.append(button("下一页","ArrowRight",()=>cb.page(page.after)));
    if(!page&&webgl&&(mode==="space"||mode==="flow"&&!s.hasConcepts)){
      panel.append(button("局部模型","Boxes",()=>{if(s.query)s.query.layout="space";lens=true;lensPage=0;cb.render()}));
    }
  }
  function render(s,settings){
    const {query:q,mode}=s;
    const changed=current?.scene!==s.scene;
    if(changed){
      if(!(s.atlas&&s.atlas===current?.atlas))lastPose=null;
      lens=!!(settings?.model||settings?.lens);lensPage=settings?.lensPage||0;only=!!settings?.only;
    }
    if(lastId!==s.selected.id&&!settings)lensPage=0;
    lastId=s.selected.id;
    current=s;
    groups=groupProjection(s);
    const positions=groups.reduce((n,g)=>n+g.nodes.length,0);
    s.hasConcepts=s.scene.view.nodes.some(n=>n.class==="concept");
    if(q?.layout==="space"&&(!webgl||s.hasConcepts))q.layout="flow";
    const layout=q?q.layout:mode;
    const isSpace=layout==="space";
    const data=layout==="list"||s.discovery?null:topology(s,layout);
    s.plan=webgl&&s.equipment&&!q?devicePlan(groups,s.scene.view.facts,s.sample.focus):null;
    if(s.plan&&!s.plan.members.has(s.selected.id))s.plan=null;
    if(changed)machinePage=0;
    $("map").classList.toggle("equipment",!!s.plan);
    $("inspector").classList.toggle("equipment",!!s.plan);
    $("device-view").hidden=!s.sample.published||!isSpace||!!q||!webgl;
    $("by-machine").setAttribute("aria-pressed",String(!!s.plan));
    $("by-relation").setAttribute("aria-pressed",String(!s.plan));
    $("machine-pages").hidden=true;
    $("back").hidden=!!s.plan;
    const dense=isSpace&&!s.plan&&(positions>16||data.arcs.length>36);
    if(!dense)lens=false;
    const graph=layout==="atlas"||isSpace&&(!webgl||dense&&!lens)||
      (layout==="flow"||layout==="concept")&&(data.nodes.length>42||data.arcs.length>64);
    const space=isSpace&&!graph,flat=!graph&&(layout==="concept"||layout==="flow");
    $("map").dataset.layout=graph?"points":layout;
    $("map").classList.toggle("querying",!!q);
    for(const b of $("modes").children){
      const active=s.discovery?"concept":q?layout==="list"?"list":"projection":mode;
      b.setAttribute("aria-pressed",String(b.dataset.mode===active));
      b.disabled=false;
    }
    $("scope").replaceChildren();
    $("scope").hidden=!graph&&!lens;
    if(lens)cutaway(s,groups);
    hosts=space&&!q?deployments(groups,s.scene.view.facts):null;
    if(graph)scope(s,data,layout);
    $("bridge").hidden=true;
    $("space").hidden=!space;$("flat").hidden=!flat;$("listing").hidden=layout!=="list";
    $("network").hidden=!graph;
    $("layers").hidden=!!s.plan||!space||!groups.length;
    $("depth").hidden=!!s.plan||!!q||!!s.atlas||!!s.discovery;
    $("organize").hidden=!!q||mode==="concept"||!!s.discovery;
    const toggle=$("discover"),caption=s.discovery?"已存概念":"发现共性";
    toggle.hidden=mode!=="concept"&&!s.discovery;
    toggle.replaceChildren(icon(s.discovery?"Network":"GitMerge"),caption);
    toggle.setAttribute("aria-label",caption);
    $("patterns").hidden=!s.discovery;
    if(!s.discovery)$("patterns").replaceChildren();
    $("examples").hidden=!s.sample.demo;
    $("question").hidden=!q;
    if(q)questionBar(s,cb);else $("question").replaceChildren();
    $("controls").querySelector(".transform").hidden=!space&&!graph;
    $("rotate").hidden=!space;$("camera").hidden=!space;
    $("dimensions").hidden=!graph||layout==="concept";
    $("focus-lines").hidden=!!s.plan||(!space&&!graph)||!data?.arcs.length||!!q&&!q.path;
    $("focus-lines").textContent=q?"只看路径":"只看直连";
    $("focus-lines").setAttribute("aria-pressed",String(only));
    $("hint").textContent=space?"拖动旋转 · 滚轮缩放 · 点线查依据":
      layout==="list"?"每个对象只列一次":q?"沿箭头核对原始关系":"点概念查定义，点实例返回实体网";
    $("legend").replaceChildren();
    if(graph){
      $("legend").append(el("span","key",q?"当前路径":"直接关系"),el("span","dot-key","点越大，连接越多"));
    }else if(space||layout==="flow"){
      $("legend").append(el("span","key",q?"当前路径":"直接关系"),el("span","key muted","其他联系"));
    }else if(layout==="concept"){
      $("legend").append(el("span","key","概念联系"),el("span","key map-key","实例归属"));
    }
    layouts(s,layout);
    disposeDiagram?.();disposeDiagram=null;
    if(!flat)$("flat").replaceChildren();
    if(layout!=="list")$("listing").replaceChildren();
    if(!space){
      $("layers").replaceChildren();
      if(view){view.dispose();view=null}
    }
    if(!graph){
      dropCloud();
      if(changed)lastPose=settings?.cloud||null;
    }
    if(settings){
      hidden=new Set(settings.hidden||[]);
      if("mapping" in settings)mapping=settings.mapping;
      if("align" in settings)align=settings.align;
      if(settings.spacing)spacing=settings.spacing;
      if("labels" in settings)labels=settings.labels;
      $("layers").classList.remove("expanded");
    }
    const valid=new Set(groups.map(g=>g.id));
    hidden=new Set([...hidden].filter(id=>valid.has(id)));
    const active=groups.filter(g=>g.nodes.some(n=>n.id===s.selected.id));
    if(active.length&&active.every(g=>hidden.has(g.id)))hidden.delete(active[0].id);
    if(space){
      if(!view){
        try{view=createSpace($("space"),$("tags"),{...cb,leaveDetail},fallback)}
        catch(err){console.warn("3D renderer unavailable",err)}
        if(!view){fallback();return}
      }
      if(settings?.pose)view.set(settings.pose);
      else if(settings?.reset)view.reset();
      if(!s.plan)layers();
      draw();
    }else if(graph)points(s,layout,data,settings);
    else if(s.discovery)patternDiagram(s,cb);
    else if(flat)disposeDiagram=diagram(s,cb);
    else showList(s,cb);
  }

  function widen(){
    const active=document.body.classList.toggle("wide");
    const b=$("widen");
    b.replaceChildren(icon(active?"Minimize2":"Maximize2"));
    b.title=active?"显示详情":"展开画布";b.setAttribute("aria-label",b.title);
  }
  $("widen").onclick=widen;
  $("reset").onclick=()=>(cloud||view)?.reset();
  $("zoomin").onclick=()=>cloud?cloud.zoom(1.48):view?.zoom(1.22);
  $("zoomout").onclick=()=>cloud?cloud.zoom(1/1.48):view?.zoom(1/1.22);
  $("camera").onclick=()=>view?.front();
  $("rotate").onclick=()=>(cloud||view)?.rotate();
  $("planar").onclick=()=>cloud?.dimension(false);
  $("spatial").onclick=()=>cloud?.dimension(true);
  $("focus-lines").onclick=()=>{
    if(cloud){cloud.only();return}
    only=!only;$("focus-lines").setAttribute("aria-pressed",String(only));draw();
  };
  matchMedia("(max-width: 1050px)").addEventListener("change",()=>{if(view)layers()});
  const capture=()=>({pose:view?.pose(),cloud:cloud?.pose()||lastPose,lens,lensPage,only,hidden:[...hidden],mapping,spacing,labels,align});
  function dispose(){
    disposeDiagram?.();view?.dispose();dropCloud();view=null;current=null;groups=[];hidden.clear();
    lastPose=null;lens=false;lensPage=0;only=false;
    $("bridge").hidden=$("dimensions").hidden=$("focus-lines").hidden=$("scope").hidden=true;
    for(const id of ["tags","flat","listing","patterns","layouts","layers","question","scope"])$(id).replaceChildren();
  }
  return {render,capture,dispose,widen,locate:id=>cloud?.locate(id),light:id=>(cloud||view)?.highlight(id)};
}
