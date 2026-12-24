import {$,el,icon,button,actions,control,options,title,row,pageRows,kind,type,verb,verbs,
  show,close,rpc,sameVersion,evidence,when,describe} from "./view.js";
import {filtered,filterForm,definitions} from "./filters.js";
import {browse} from "./dialogs.js";
import {analyze,branches} from "./paths.js";

const budget={scans:4096,output:256};
const questions={
  impact:"停机会影响谁？",dependencies:"用到了哪些资源？",shared:"哪些业务共用资源？",
  route:"两点如何相连？",walk:"自定义路径",filter:"按属性筛选"
};
const glyphs={impact:"GitBranch",dependencies:"Server",shared:"GitMerge",route:"Route",walk:"SlidersHorizontal",filter:"SlidersHorizontal"};
const directions=[["outgoing","正向"],["incoming","反向"]];
const relations=()=>[["","不限关系"],...[...verbs].map(([k,names])=>[k,names[0]])];

export function initial(node){
  const root=node.id;
  if(node.class==="concept")return {kind:"walk",root,steps:[{direction:"incoming",kind:"concept_of"}],repeat:false};
  if(node.class==="group")return {kind:"walk",root,steps:[{direction:"outgoing",kind:null}],repeat:false};
  return {kind:kind(node)==="device"?"impact":"dependencies",root};
}

function request(spec,at){
  const object={id:spec.root,at};
  switch(spec.kind){
    case "impact":return {op:"impact",object,budget};
    case "dependencies":case "shared":return {op:"dependencies",object,budget,shared:spec.kind==="shared"};
    case "route":return {op:"route",from:object,to:{at,id:spec.target},
      via:{direction:spec.direction,kind:spec.predicate||null},budget};
    case "walk":return {op:"explore",walk:{root:object,steps:spec.steps,repeat:spec.repeat},budget:{...budget,output:128}};
  }
  throw Error("请选择查询方式。");
}

// A continuation adds only the rows returned by the kernel. Expired cursors
// are rejected there. Never silently reissue a larger, unfiltered query.
export async function queryScene(at,spec,prior){
  if(spec.kind==="filter")return filtered(at,spec);
  const read=prior?{op:"resume",cursor:prior.view.cursor,budget:{...budget,output:128}}:request(spec,at);
  const {mapped:{view:answer,levels}}=await rpc({map:read});
  sameVersion(answer.at,at);
  const layers=new Map();
  for(const l of [...(prior?.levels||[]),...levels])layers.set(l.level.id,l);
  const nodes=new Map(),facts=new Map();
  for(const page of [prior?.view,answer]){
    if(!page)continue;
    for(const n of page.nodes)nodes.set(n.id,n);
    for(const doc of page.facts)facts.set(doc.fact.id,doc);
  }
  const view={...answer,nodes:[...nodes.values()],facts:[...facts.values()],
    scanned:(prior?.view.scanned||0)+answer.scanned};
  return {view,focus:spec.root,levels:[...layers.values()],bundles:[],folded:[]};
}

export function trace(state,goalId,routeIndex=0){
  const {query:q}=state;
  const {goals}=q.analysis;
  q.goal=goals.find(g=>g.node.id===goalId)||goals[0];
  const result=branches(q.spec,q.analysis,q.goal);
  q.routes=result.routes;q.partial=result.partial;
  q.index=Math.min(routeIndex,Math.max(0,q.routes.length-1));
  q.path=q.routes[q.index];
}

export function projection(spec,scene,layout){
  return {spec,layout,analysis:analyze(spec,scene.view)};
}

export function examples(state,run,studio){
  const items=state.sample.info.examples.map(spec=>button(spec.text,glyphs[spec.kind],()=>{
    close();run(spec);
  },"example"));
  show("查看示例",el("p","","选择一个场景，从本机模拟登记实时读取。"),
    button("两项业务如何共用素材库？","Boxes",()=>{close();studio()},"example"),...items);
}

function custom(state,root,run){
  const previous=state.query?.spec;
  const steps=(previous?.steps||[{direction:"outgoing",kind:null}]).map(s=>({...s}));
  const repeat=el("input");repeat.type="checkbox";repeat.checked=!!previous?.repeat;
  const all=el("div","hops");
  const add=button("增加一步","Plus",()=>{steps.push({direction:"outgoing",kind:null});draw()});
  const fields=relations();
  for(const {fact} of state.scene.view.facts){
    if(fact.kind?.related&&!fields.some(([k])=>k==="="+fact.kind.related)){
      fields.push(["="+fact.kind.related,fact.kind.related]);
    }
  }
  function draw(){
    all.replaceChildren();
    steps.forEach((s,i)=>{
      const remove=control("删除第 "+(i+1)+" 步","X",()=>{steps.splice(i,1);draw()});
      remove.disabled=steps.length===1;
      all.append(el("div","hop",el("span","",i+1),
        options("第 "+(i+1)+" 步方向",directions,s.direction,v=>s.direction=v),
        options("第 "+(i+1)+" 步关系",fields,s.kind?.related?"="+s.kind.related:s.kind||"",
          v=>s.kind=v.startsWith("=")?{related:v.slice(1)}:v||null),remove));
    });
    add.disabled=steps.length>=16;
  }
  draw();
  show("自定义路径",el("p","","从「"+state.nodes.get(root).name+"」出发，按顺序指定关系。反向沿箭头回查。"),
    all,add,el("label","repeat",repeat,"重复这一组步骤，直到没有新结果或达到上限"),
    actions(button("查询路径","Route",()=>{close();run({kind:"walk",root,steps,repeat:repeat.checked})},"primary")));
}

export function route(state,root,run){
  const old=state.query?.spec;
  const origin=state.nodes.get(root);
  let target=old?.kind==="route"&&old.target!==root?state.nodes.get(old.target):null;
  const direction=options("路径方向",directions,old?.direction||"outgoing");
  const relation=options("限制关系",relations(),old?.predicate||"");
  function configure(){
    const pick=button(target?.name||"选择终点","LocateFixed",()=>{
      browse(item=>{target=item;configure()},{caption:"选择路径终点",exclude:root,at:state.at});
    },"destination");
    const go=button("查最短路径","Route",()=>{
      close();
      run({kind:"route",root,target:target.id,targetName:target.name,
        direction:direction.value,predicate:relation.value||null});
    },"primary");
    go.disabled=!target;
    show("两点如何相连？",el("div","endpoints",el("span","",origin.name),icon("MoveRight"),pick),
      el("div","pair",el("label","","路径方向",direction),el("label","","限制关系",relation)),
      el("p","","只沿一个方向寻找最短路径。需要中途切换方向时，可用自定义路径。"),actions(go));
  }
  configure();
}

export function ask(state,run,root=state.selected.id){
  const n=state.nodes.get(root);
  const available=Object.entries(questions).filter(([key])=>{
    if(key==="filter")return n.class==="concept"&&state.selected.id===root&&definitions(state).length;
    return n.class!=="concept"||key==="walk"||key==="route";
  });
  const items=available.map(([key,name])=>{
    const b=button(name,glyphs[key],()=>{
      if(key==="route")route(state,root,run);
      else if(key==="walk")custom(state,root,run);
      else if(key==="filter")filterForm(state,run);
      else{close();run({kind:key,root})}
    },"example");
    if(key===state.query?.spec.kind&&root===state.query.spec.root)b.append(icon("Check"));
    return b;
  });
  show("从「"+n.name+"」查询",el("p","","按授权范围只读查询，不会执行停机或修改分层。"),...items);
}

export function questionBar(state,callbacks){
  const {query:q}=state;
  const {root}=q.analysis;
  const choose=button(root.name,type(root)[0],()=>{
    browse(n=>ask({...state,nodes:new Map(state.nodes).set(n.id,n)},callbacks.run,n.id),
      {caption:"选择查询起点",at:state.at});
  },"origin");
  choose.title="更换起点";
  const question=button(questions[q.spec.kind],null,()=>ask(state,callbacks.run,root.id),"prompt");
  question.append(icon("ChevronDown"));
  $("question").replaceChildren(choose,question);
}

function report(state,cb){
  const {query:q}=state;
  const {analysis:a}=q;
  const parts=[el("div","answer",
    el("div","kicker",icon(glyphs[q.spec.kind]),"只读查询"),el("h2","",a.headline),el("p","",a.detail))];
  if(a.caveats.length){
    const block=el("details","uncertain",el("summary","",icon("TriangleAlert"),"尚未核实",icon("ChevronDown")),
      ...a.caveats.map(text=>el("p","",text)),el("p","","核对时间 · "+when(state,state.scene.view.as_of)),
      button("重新查询登记","RefreshCw",cb.refresh));
    block.open=true;
    parts.push(block);
  }
  return parts;
}

function pathPanel(state,cb){
  const {query:q,nodes}=state;
  if(!q.path)return q.goal?[el("p","note","当前结果无法还原整条路径。请核对各条关系或缩小范围。")]:[];
  const {ids,docs}=q.path;
  const pages=el("div","pager");
  if(q.routes.length>1){
    const choose=offset=>cb.trace(q.goal.node.id,(q.index+offset+q.routes.length)%q.routes.length);
    pages.append(control("上一条路径","ChevronLeft",()=>choose(-1)),
      el("span","",(q.index+1)+" / "+q.routes.length),control("下一条路径","ChevronRight",()=>choose(1)));
  }
  const strip=el("div","trace");
  ids.forEach((id,i)=>{
    const n=nodes.get(id);
    const b=button(n.name,type(n)[0],()=>cb.pick(n),"step");
    b.setAttribute("aria-current",String(state.selected.id===id));
    strip.append(b);
    const doc=docs[i];
    if(!doc)return;
    const back=doc.fact.source!==id;
    const connector=button(verb(doc.fact.kind),back?"ArrowUp":"ArrowDown",()=>evidence(state,doc,cb.pick),"evidence");
    connector.append(icon("BookOpen"));
    connector.title=describe(nodes,doc.fact);
    connector.setAttribute("aria-label","核对 "+connector.title);
    cb.hover(connector,doc.fact.id);
    strip.append(connector);
  });
  return [el("div","between",title("关系路径 · "+docs.length+" 跳"),pages),strip,
    q.partial?el("p","note","分支较多，仅列出部分路径。"):null];
}

export function results(state,cb){
  const {query:q,scene}=state,{goals}=q.analysis;
  const actual=q.spec.kind==="filter"?"实例":q.spec.kind==="shared"?"资源":q.spec.kind==="impact"?"关联对象":"查询对象";
  const list=el("div","choices-list");
  list.append(pageRows(goals,g=>{
    const n=g.node;
    const info=q.spec.kind==="filter"?(scene.view.unknown?.includes(n.id)?"待核对":"符合条件"):g.projects?g.projects.map(p=>p.name).join("、"):type(n)[1];
    const item=row(n,info,()=>cb.trace(n.id));
    if(scene.view.unknown?.includes(n.id))item.classList.add("pending");
    item.setAttribute("aria-current",String(g===q.goal));
    return item;
  },"查询对象",goals.indexOf(q.goal)));
  const parts=report(state,cb);
  if(q.spec.kind==="walk"){
    parts.push(el("p","rule",q.spec.steps.map(step=>
      (step.direction==="incoming"?"← ":"→ ")+(step.kind?verb(step.kind):"任意关系")).join("  ")));
  }
  if(scene.view.cursor){
    if(scene.view.facts.length<512)parts.push(button("继续展开","Plus",cb.more,"more"));
    else parts.push(el("p","note","画面已到展示上限，请从中间对象继续查询。"));
  }
  parts.push(...pathPanel(state,cb));
  if(goals.length>1||["shared","filter"].includes(q.spec.kind)&&goals.length)parts.push(title(actual+" · "+goals.length),list);
  if(q.spec.kind==="route"&&!q.path&&scene.view.facts.length){
    parts.push(title("可见的路径片段"),...scene.view.facts.map(d=>button(describe(state.nodes,d.fact),
      "BookOpen",()=>evidence(state,d,cb.pick),"example")));
  }
  parts.push(el("p","scope","按当前权限查询 · "+when(state,scene.view.as_of)));
  return parts;
}
