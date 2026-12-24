import {$,el,icon,button,actions,datum,title,note,row,pageRows,type,levelName,verb,show,close,control,evidence,describe} from "./view.js";
import {definitions,filterForm} from "./filters.js";
import {results} from "./projection.js";
import {ownerName} from "./dialogs.js";

function factsOf(sample){
  return [...sample.changes,...sample.history.operations].sort((a,b)=>b.revision-a.revision);
}
function history(state,undo){
  const {sample,selected}=state,parts=[];
  for(const action of sample.history.actions){
    const receipt=action.event.execution;
    if(!receipt)continue;
    const role=selected.id===receipt.relay?"中继":selected.id===receipt.executor?"执行方":
      selected.id===receipt.initiator?"发起方":null;
    if(role)parts.push(title("任务回执"),datum(receipt.request+" · "+role,"模拟时刻 "+receipt.observed,
      "仅说明该次任务的角色，不能据此推断长期部署或构建位置。"));
  }
  if(sample.demo&&selected.class==="concept"){
    for(const result of sample.info.definitions.filter(r=>r.concept===selected.id)){
      parts.push(title("整理依据"),datum(result.field,"预设词表 · "+result.changed+" 条变更",result.note));
    }
  }
  const revision=sample.changes.at(-1)?.revision;
  if(!state.query&&sample.changes.length){
    parts.push(title("本机修改"),actions(button("撤销版本 "+revision,"Undo2",()=>{
      const count=sample.changes.filter(d=>d.revision===revision).length;
      show("撤销最近一次修改",el("p","","将还原本机版本 "+revision+" 中的 "+count+" 项修改，并保留这次操作的记录。"),
        actions(button("确认撤销","Undo2",()=>undo({undo:state.at}),"primary"),button("取消",null,close)));
    })));
  }
  if(sample.decisions.length){
    parts.push(title("最近的后台整理"));
    const names={wiki:"Wiki 草案",proposed:"概念候选",check:"建议补查",unknown:"待核对",manual_exception:"保留人工调整",defined:"提炼概念",reused:"复用定义",kept:"保留原状",placed:"调整所在层"};
    for(const d of sample.decisions)parts.push(datum(d.subject+" · "+(names[d.result]||d.result),"版本 "+d.revision,d.note));
  }
  if(factsOf(sample).length)parts.push(title("工作区变更记录"));
  for(const entry of factsOf(sample)){
    const {before,after}=entry.delta;
    const doc=after||before,f=doc.fact;
    const name=f.type==="level"?f.level.name:f.type==="layer"?levelName(state.scene.levels,f.layer):
      f.type==="link"?verb(f.kind):f.type;
    const actor=entry.actor==="reviewer"?"后台核对":entry.actor==="registry"?"所有者登记":"前台";
    const change=before?after?"更新":"移除":"新增";
    parts.push(datum(change+" · "+name,"版本 "+entry.revision+" · "+actor,
      f.type==="link"&&f.id===20?"独立登记核对后移除了误记的构建关系。":after?.evidence));
  }
  return parts.length?parts:[el("p","","暂无分层修改或后台整理记录。")];
}

function fields({details,selected,nodes}){
  const parts=[];
  for(const [name,field] of Object.entries(details.fields||{})){
    const value=field.value?.fact;
    const display=field.conflict?"定义或单位有冲突":value?
      String(value.value)+(value.unit?" "+value.unit:""):selected.class==="concept"?"共同定义":"待核对";
    parts.push(datum(name+" · "+display,value?field.value.evidence:null));
    for(const {fact} of field.definitions){
      const def=fact.definition;
      const owner=nodes.get(fact.object)||details.nodes.find(n=>n.id===fact.object);
      parts.push(el("p","",def.meaning+(def.unit?"（"+def.unit+"）":"")+
        (owner&&owner.id!==selected.id?" · 来自「"+owner.name+"」":"")));
    }
    if(!value&&selected.class!=="concept"&&!field.conflict)parts.push(note(
      field.valid_until!=null?"读数已过期，等待重新核对。":"尚未取得读数，保留未知。"));
  }
  const wiki=details.facts.find(d=>d.fact.type==="wiki");
  if(wiki)parts.push(title("备注"),el("p","",wiki.fact.text));
  if(!parts.length)parts.push(el("p","","这个对象暂无已登记的属性。"));
  return parts;
}

function links(state,callbacks){
  const select=callbacks.pick;
  const page=state.atlas&&new Set(state.atlas.nodes.map(n=>n.id));
  const {scene,selected,nodes}=state,parts=[],connections=[],bridges=[],summaries=[],agreements=[];
  for(const doc of scene.view.facts){
    const f=doc.fact;
    if(f.type==="agreement"&&f.parties.some(p=>p.object===selected.id)){
      agreements.push(f);
      continue;
    }
    if(f.type!=="link"||f.source!==selected.id&&f.target!==selected.id)continue;
    const reverse=f.target===selected.id;
    const peer=nodes.get(reverse?f.source:f.target);
    if(!peer)continue;
    const list=f.kind==="concept_of"?bridges:connections;
    list.push({peer,f,reverse,doc});
  }
  function makeLink({peer,f,reverse,doc}){
    const info=control(peer.name+"的关系依据","BookOpen",()=>evidence(state,doc,select),"proof");
    const text=reverse&&f.kind?.related?"来自对方 · "+verb(f.kind):verb(f.kind,reverse);
    const meaning=f.kind==="concept_of"&&!reverse?"查看共同定义":text+" · "+type(peer)[1];
    const target=row(peer,meaning+(page&&!page.has(peer.id)?" · 跨页查看":""),select);
    target.title=describe(nodes,f);
    const item=el("div","relation",target,info);
    item.dataset.edge=f.id;
    item.dataset.object=peer.id;
    callbacks.hover(item,f.id);
    return item;
  }
  for(const f of scene.bundles){
    if(f.source!==selected.id&&f.target!==selected.id)continue;
    const peer=nodes.get(f.target===selected.id?f.source:f.target);
    if(peer)summaries.push({f,peer});
  }
  if(agreements.length)parts.push(title("多方关系"),pageRows(agreements,f=>datum(f.meaning,f.condition,
    f.parties.map(p=>(nodes.get(p.object)?.name||"待核对")+" · "+p.role).join("，")),"多方关系"));
  const groupName=selected.class==="concept"?"对应实例":"关联概念";
  if(bridges.length)parts.push(title(groupName),pageRows(bridges,makeLink,groupName));
  if(state.plan&&selected.class.entity==="device"){
    const programs=state.plan.columns.find(c=>c.device===selected)?.programs||[];
    const running=connections.filter(c=>programs.includes(c.peer)&&c.f.kind==="hosted_on");
    const rest=connections.filter(c=>!running.includes(c));
    parts.push(title("已登记程序 · "+running.length),pageRows(running,makeLink,"已登记程序"));
    if(rest.length)parts.push(title("其他关系"),pageRows(rest,makeLink,"其他关系"));
  }else if(connections.length)parts.push(title("直接关系"),pageRows(connections,makeLink,"直接关系"));
  if(summaries.length)parts.push(title("折叠后的连接"),pageRows(summaries,({f,peer})=>
    row(peer,verb(f.kind,f.target===selected.id)+" · "+f.count+" 条汇总",select),"汇总"));
  if(!parts.length)parts.push(el("p","",state.query?"这次投影没有包含其他连接。可打开对象查看周围关系。":"当前范围内没有已登记的连接。"));
  if(state.preview)parts.unshift(note("仅列出原画面内的关系。点「查看周围」从这里继续。"));
  if(scene.view.truncated)parts.push(note("已达到读取上限，当前只展示部分连接。"));
  return parts;
}

function machines(state,cb){
  const {columns,project}=state.plan;
  const servers=columns.filter(c=>!c.computer).length;
  const counts=[servers+" 台服务器",columns.length-servers+" 台电脑"];
  const heading=el("h1","",project.name);
  const summary=el("div","machine-count",...counts.map(v=>el("span","",v)));
  $("identity").replaceChildren(heading,summary);
  $("tabs").hidden=true;
  const parts=[title("设备上的程序")];
  for(const {device,computer,programs} of columns){
    const open=button(el("strong","",device.name),computer?"Monitor":"Server",()=>cb.pick(device),"machine-name");
    open.append(icon("ChevronRight"));
    const list=el("div","programs",...programs.map(p=>button(p.name,null,()=>cb.pick(p))));
    if(!programs.length)list.append(el("small","","未登记程序"));
    const item=el("section","machine-item",open,list);
    item.onpointerenter=()=>cb.mark(device.id);
    item.onpointerleave=()=>cb.mark(null);
    parts.push(item);
  }
  parts.push(el("p","machine-note","仅列出本项目已登记的程序。切换到「全部关系」可查看代码和依赖。"));
  $("content").replaceChildren(...parts);
  $("rev").textContent="项目快照";
  $("range").textContent="全部关系 · "+state.scene.view.nodes.length+" 个对象";
}

export function inspector(state,tab,cb){
  if(state.plan&&state.selected.id===state.plan.project.id){machines(state,cb);return}
  $("tabs").hidden=false;
  const {selected,scene,owner,at,query}=state;
  const [symbol,category]=type(selected);
  const layers=selected.layers.map(id=>levelName(scene.levels,id)).join("、");
  const sub=el("div","subline",category+(layers&&layers!==category?" / "+layers:""));
  const head=[el("div","node-title",el("div","portrait",icon(symbol)),
    el("div","",sub,el("h1","",selected.name)))];
  const buttons=[];
  if(state.plan){
    const home=button("全部设备","ArrowLeft",()=>cb.pick(state.plan.project),"device-home");
    head.unshift(home);
    for(const host of state.plan.columns.filter(c=>c.programs.some(n=>n.id===selected.id)))
      head.push(button("位于 "+host.device.name,host.computer?"Monitor":"Server",()=>cb.pick(host.device),"host-link"));
    const note=state.details.facts.find(d=>d.fact.type==="wiki");
    if(note)head.push(el("p","device-detail",note.fact.text));
  }
  if(owner&&!state.plan){
    const via=owner.facts.some(d=>d.fact.kind==="default_owner")?"集合默认":"单独指定";
    const line=el("p","owner",icon("Users"),"维护方 · "+ownerName(owner)+(owner.decision?.owner?"（"+via+"）":""));
    if(!query&&state.sample.demo&&selected.id===21)line.append(control("变更维护方","Pencil",cb.transfer));
    head.push(line);
  }
  if(selected.class==="concept"){
    const def=Object.keys(state.details.fields||{});
    head.push(el("p","owner","共同定义 · "+(def.join("、")||"暂未登记")));
  }
  if(state.atlas||state.preview){
    buttons.push(button("查看周围","Boxes",()=>cb.local(),"primary"),button("查询关联","Waypoints",cb.ask));
  }else if(!query){
    if(selected.class.entity==="device")buttons.push(button("影响范围","GitBranch",cb.impact,"primary"));
    else buttons.push(button("查询关联","Waypoints",cb.ask,"primary"));
    const group=selected.class==="group"?selected:state.nodes.get(scene.view.facts.find(d=>
      d.fact.kind==="member"&&d.fact.target===selected.id)?.fact.source);
    if(group&&state.mode==="space"){
      buttons.push(button((scene.folded.includes(group.id)?"展开":"折叠")+group.name,"Boxes",()=>cb.fold(group.id)));
    }else if(selected.class.entity==="device"){
      buttons.push(button("两点路径","Route",cb.route));
    }else if(selected.class==="concept"&&definitions(state).length){
      buttons.push(button("筛选实例","SlidersHorizontal",()=>filterForm(state,cb.run)));
    }else if(selected.class.entity==="project"){
      buttons.push(button("查看部署","Server",()=>cb.run({kind:"dependencies",root:selected.id})));
    }
  }else if(selected.id!==query.spec.root||tab!=="results"){
    buttons.push(button("从此查询","Waypoints",cb.ask),button("打开对象","ArrowUpRight",()=>cb.visit(selected)));
  }
  if(buttons.length)head.push(actions(...buttons));
  $("identity").replaceChildren(...head);
  for(const item of $("tabs").children){
    item.hidden=(item.dataset.tab==="results"&&!query);
    item.setAttribute("aria-pressed",String(item.dataset.tab===tab));
  }
  const content=tab==="results"?results(state,cb):tab==="links"?links(state,cb):
    tab==="fields"?fields(state):history(state,cb.submit);
  $("content").replaceChildren(...content.filter(Boolean));
  $("rev").textContent="版本 "+at.revision;
  $("range").textContent=state.atlas?"本页 · "+state.atlas.nodes.length+" 个对象":(scene.view.truncated?"部分结果":query?"只读投影":"局部")+" · "+scene.view.nodes.length+" 个对象";
}
