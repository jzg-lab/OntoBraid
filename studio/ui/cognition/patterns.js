// Local discovery sits beside saved concepts. Only the kernel decides which
// relations are live and whether a comparison still has two distinct centers.
import {$,el,icon,button,actions,datum,title,note,type,verb,options,show,close,rpc,
  sameVersion,evidence,describe,control} from "./view.js";

const label=kind=>type({class:{entity:kind}})[1];
const key=pattern=>JSON.stringify(pattern.shape);
const limit=128;

export async function discover(at,sample,scene,req,rebase){
  const scope=req.scope||(sample.demo?"sample":"catalog");
  const batches=rebase?[]:req.batches||[];
  let centers,limited=false,after;
  if(scope==="sample"&&sample.demo)centers=sample.info.discovery;
  else if(scope==="catalog"){
    const {answer}=await rpc({read:{op:"centers",at,after:batches.at(-1),limit}});
    sameVersion(answer.at,at);
    centers=answer.nodes.map(n=>n.id);
    after=answer.after;
    limited=answer.truncated||batches.length>0;
  }else{
    centers=scene.view.nodes.filter(n=>n.class.entity).map(n=>n.id);
    limited=scene.view.truncated;
  }
  const request={at,centers,budget:{scans:16384,output:128}};
  const empty={at,until:scene.view.until,patterns:[],centers:0,incomplete:[],output:0,scanned:0,reused_scans:0,refreshed:0};
  const before=centers.length?(await rpc({patterns:request})).patterns:empty;
  sameVersion(before.at,at);
  let report=before;
  if(req.omit!=null&&!rebase){
    report=(await rpc({patterns_without:{request,relation:req.omit}})).patterns;
    sameVersion(report.at,at);
  }
  const patterns=before.patterns.map(original=>({
    original,current:report.patterns.find(p=>key(p)===key(original))
  }));
  const index=Math.max(0,Math.min(rebase?0:req.pattern||0,patterns.length-1));
  const n=patterns[index]?.original.examples.length||0;
  const page=Math.max(0,Math.min(rebase?0:req.page||0,Math.ceil(n/2)-1));
  return {report,before,scope,patterns,index,limited,page,batches,after};
}

function summary(shape){
  const incoming=shape.direction==="incoming";
  const center=label(shape.center),other=label(shape.neighbor);
  const from=incoming?"多个"+other:"同一个"+center;
  const to=incoming?"同一个"+center:"多个"+other;
  const relation=shape.kind==="requires"?"直接依赖":verb(shape.kind);
  return {center,other,relation,text:from+relation+to};
}

function card(node,kind,cb,center){
  const n={...node,class:{entity:kind}};
  const open=button(el("span","",el("strong","",node.name),el("small","",label(kind))),type(n)[0],
    ()=>cb.local(n),"pattern-node"+(center?" hub":""));
  open.title=node.name+" · 打开实体网";
  open.setAttribute("aria-label","打开"+node.name);
  return open;
}

function arm(edge,shape,left,cb,omit){
  const incoming=shape.direction==="incoming";
  const backwards=incoming!==left;
  const open=button(el("span","",verb(shape.kind)),null,()=>cb.patternProof(edge.relation),
    "pattern-edge"+(backwards?" reverse":""));
  open.dataset.relation=String(edge.relation);
  open.setAttribute("aria-label","查看"+edge.node.name+"的直接关系 #"+edge.relation);
  open.title="查看原关系 #"+edge.relation;
  open.append(el("i"));
  const peer=card(edge.node,shape.neighbor,cb);
  return el("div","pattern-arm"+(left?"":" right")+(omit===edge.relation?" omitted":""),
    ...(left?[peer,open]:[open,peer]));
}

function group(example,shape,report,cb,omitted){
  const left=[],right=[];
  example.neighbors.forEach((edge,i)=>{
    (i%2?right:left).push(arm(edge,shape,i%2===0,cb,omitted));
  });
  const center=card(example.center,shape.center,cb,true);
  const partial=report.incomplete.includes(example.center.id);
  const caption=example.participants>example.neighbors.length||partial?
    el("small","rest",(partial?"至少 ":"")+example.participants+" 个"+label(shape.neighbor)+" · 图示 "+example.neighbors.length+" 个"):null;
  return el("div","pattern-group"+(left.length>1?" multiple":""),el("div","pattern-fan",...left),center,el("div","pattern-fan",...right),caption);
}

function scopeSelect(state,cb){
  const scopes=[["near","当前对象附近"],["catalog","登记实体"]];
  if(state.sample.demo)scopes.unshift(["sample","工作室样本"]);
  const select=options("查找共性的范围",scopes,state.discovery.scope,scope=>cb.discover(scope));
  return select;
}

export function patternDiagram(state,cb){
  const {report,before,patterns,index,page,limited,batches,after,scope}=state.discovery;
  const area=$("patterns");
  const pair=patterns[index];
  const info=el("div","pattern-heading");
  const sample=scopeSelect(state,cb);
  const header=el("div","pattern-top",sample,el("span","",
    (limited?"本页 ":"")+report.centers+" 个中心 · 只看直连"));
  if(scope==="catalog"&&limited){
    const prev=control("上一批中心","ChevronLeft",()=>cb.batch(batches.slice(0,-1)));
    const next=control("下一批中心","ChevronRight",()=>cb.batch([...batches,after]));
    prev.disabled=!batches.length;next.disabled=!after;
    header.append(el("div","pattern-step",prev,el("small","","第 "+(batches.length+1)+" 批"),next));
  }
  const content=el("div","pattern-content",header,info);
  area.replaceChildren(content);
  area.scrollTop=0;
  const missing=report.incomplete.length>0;
  const hint=$("hint");
  hint.textContent="点击对象看周围，点击连线看依据";
  $("legend").replaceChildren(el("span","key","已登记关系"));
  if(report.omitted!=null){
    $("legend").append(el("span","key map-key","推演中忽略"));
    const restore=button("恢复原图","Undo2",()=>cb.compare(null));
    content.insertBefore(el("div","trial-line",el("span","","推演中 · 忽略关系 #"+report.omitted),restore),info);
  }
  if(!pair){
    const why=missing||report.sampled?"本次读取已到上限，尚未查全。":"同类的直接关系需要在至少两个不同的中心出现。";
    info.append(icon("GitMerge"),el("h2","","这里还没发现重复结构"),el("p","",why));
    if(state.discovery.scope==="near")info.append(actions(button("查看登记实体","Search",()=>cb.discover("catalog"))));
    hint.textContent="可以更换查看范围";
    return;
  }
  const {original,current}=pair;
  const s=summary(original.shape);
  const changed=report.omitted!=null;
  const incomplete=missing||report.sampled;
  const caption=!current?incomplete?"推演未查全":"推演后不再重复":
    (missing?"至少 ":"")+current.count+" 个"+s.center+"符合";
  const prev=control("上一种共性","ChevronLeft",()=>cb.selectPattern(index-1));
  const next=control("下一种共性","ChevronRight",()=>cb.selectPattern(index+1));
  prev.disabled=index===0;next.disabled=index>=patterns.length-1;
  const step=el("div","pattern-step",prev,el("small","",index+1+" / "+patterns.length),next);
  info.append(step,el("h2","",s.text),el("p","",caption+(changed?" · 下图为原始关系对照":" · 尚未建为概念")));
  const examples=original.examples.slice(page*2,page*2+2);
  const graph=el("div","pattern-groups",...examples.map(e=>group(e,original.shape,before,cb,report.omitted)));
  if(original.examples.length>2||examples.some(e=>e.neighbors.length>2))content.classList.add("compact");
  if(original.examples.length>2){
    const back=control("上一组实例","ChevronLeft",()=>cb.pagePattern(-1));
    const more=control("下一组实例","ChevronRight",()=>cb.pagePattern(1));
    back.disabled=page===0;more.disabled=page+1>=Math.ceil(original.examples.length/2);
    content.append(el("div","pattern-step",back,el("small","","实例 "+(page*2+1)+"–"+(page*2+examples.length)+" / "+original.examples.length),more));
  }
  content.append(graph);
  if(missing||report.sampled)content.append(note(missing?"只查完部分中心，数量为下限。":"只展示部分结构或依据，可打开对象查看其他关系。"));
}

export function discoveryPanel(state,cb){
  const {report,patterns,index,limited}=state.discovery;
  const probe=report.omitted!=null;
  const caption=probe?"只读推演":"抽象网";
  const head=el("div","node-title",el("div","portrait",icon("GitMerge")),
    el("div","",el("div","subline",caption),el("h1","","发现共性")));
  $("identity").replaceChildren(head,el("p","owner",
    (report.incomplete.length||report.sampled?"至少发现 ":"发现 ")+report.patterns.length+" 种重复结构，已存概念不变。"));
  const list=el("div","pattern-index");
  for(const [i,{original,current}] of patterns.entries()){
    const s=summary(original.shape);
    const number=current?current.count+" 个中心":report.sampled||report.incomplete.length?"未查全":"不再重复";
    const row=button(el("span","",el("strong","",s.text),el("small","",number)),null,()=>cb.selectPattern(i),"pattern-option");
    row.prepend(el("span","ordinal",String(i+1).padStart(2,"0")));
    row.append(icon("ChevronRight"));row.setAttribute("aria-pressed",String(i===index));
    list.append(row);
  }
  const content=$("content");
  content.replaceChildren(list);
  if(patterns.length){
    const {original:p,current}=patterns[index];
    const {center,other,relation}=summary(p.shape);
    const criterion=p.shape.direction==="incoming"?
      "至少两个不同的"+other+relation+"同一个"+center+"。":
      "同一个"+center+relation+"至少两个不同的"+other+"。";
    content.append(title("判断依据"),el("p","",criterion+"同一对象的重复连线只计一次。"));
    if(probe){
      const what=p.examples.find(e=>e.neighbors.some(n=>n.relation===report.omitted));
      if(!current&&!report.incomplete.length&&!report.sampled&&what){
        content.append(title("这次推演改变了什么"),el("p","","忽略这条关系后，可见范围内符合条件的"+center+"不足两个。其他直接关系仍然有效。"));
      }else if(current&&what){
        content.append(title("这次推演改变了什么"),el("p","","仍有 "+current.count+" 个"+center+"符合条件。"));
      }
    }else{
      const count=current.count;
      const enough=count>=5;
      content.append(title("是否形成概念"),el("p","",enough?
        "已达到 5 个不同中心的试行门槛。还需核对实际用途、已有概念和每项归属。":
        "当前找到 "+count+" 个不同的"+center+"。达到 5 个才考虑提炼新概念。"));
    }
    if(p.shape.kind==="requires"&&p.shape.direction==="incoming"){
      content.append(title("变更前核对"),el("p","","直接依赖能帮助找出需要核对的对象。间接影响、备用路径和切换能力还需另查。"));
      if(!probe){
        const buttons=p.examples.slice(state.discovery.page*2,state.discovery.page*2+2).map(e=>
          button("查"+e.center.name+"的使用方","GitMerge",()=>cb.run({kind:"shared",root:e.center.id})));
        content.append(actions(...buttons));
      }
    }
  }else content.append(note("没有发现共性时，仍可从实体网沿已登记的关系查阅。"));
  if(probe)content.append(note("仅本次对照忽略一条直接关系。其他页面和查询仍使用原登记。"));
  if(limited||report.incomplete.length||report.sampled)content.append(note(
    [limited?"仅比较当前批次。":"",report.incomplete.length?report.incomplete.length+" 个中心未查全。":"",report.sampled?"已省略部分例子或关系。":""].join("")));
  const detail=el("details","pattern-debug",el("summary","","查看读取范围"),
    datum("只读 · 未调用模型",report.centers+" 个中心 · 重查 "+report.refreshed+" 个",
      "扫描 "+report.scanned+" 项，复用 "+report.reused_scans+" 项，返回 "+report.output+" 条关系引用。"));
  content.append(detail);
  $("rev").textContent="版本 "+state.at.revision;
  $("range").textContent=probe?"本次推演未改图":"程序发现 · 仅限可见范围";
}

export async function patternEvidence(state,id,cb,fail){
  const wait=el("p","","正在核对原始登记…");
  show("关系依据",wait);
  try{
    const {answer}=await rpc({read:{op:"relation",at:state.at,id}});
    if(!wait.isConnected||!$("modal").open)return;
    sameVersion(state.at,answer.at);
    const doc=answer.facts[0];
    const nodes=new Map(answer.nodes.map(n=>[n.id,n]));
    evidence({...state,nodes},doc,cb.local);
    const omit=state.discovery.report.omitted;
    const trial=button(omit===id?"恢复原图":"推演忽略这条关系","Undo2",()=>{
      close();cb.compare(omit===id?null:id);
    });
    trial.setAttribute("aria-label",trial.textContent);
    trial.title=describe(nodes,doc.fact);
    $("body").append(el("div","trial-option",note("关系 #"+id+" · 只在对照中忽略，原登记保留。"),trial));
  }catch(err){if(wait.isConnected&&$("modal").open)fail(err)}
}
