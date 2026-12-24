import {
  createElement,ArrowLeft,Boxes,Network,List,Search,RefreshCw,Layers3,Plus,Minus,Scan,X,
  Database,Server,Users,UserRound,Folder,Monitor,Package,ChevronRight,ArrowRight,Undo2,GitBranch,
  Waypoints,MoveRight,Check,BookOpen,Pencil,Trash2,FlaskConical,
  Box,ChevronDown,ChevronLeft,Maximize2,Minimize2,Eye,EyeOff,Compass,Route,ArrowDown,ArrowUp,
  ArrowUpRight,ChevronUp,SlidersHorizontal,GitMerge,TriangleAlert,LocateFixed,
  Globe,MessageCircle,Play,PanelLeft,Cpu,MapPin,FolderOpen
} from "lucide";

const icons={ArrowLeft,Boxes,Network,List,Search,RefreshCw,Layers3,Plus,Minus,Scan,X,Database,Server,Users,
  UserRound,Folder,Monitor,Package,ChevronRight,ArrowRight,Undo2,GitBranch,Waypoints,MoveRight,Check,
  BookOpen,Pencil,Trash2,FlaskConical,
  Box,ChevronDown,ChevronLeft,Maximize2,Minimize2,Eye,EyeOff,Compass,Route,ArrowDown,ArrowUp,
  ArrowUpRight,ChevronUp,SlidersHorizontal,GitMerge,TriangleAlert,LocateFixed,
  Globe,MessageCircle,Play,PanelLeft,Cpu,MapPin,FolderOpen};
export const $=id=>document.getElementById(id);
export function el(tag,style,...content){
  const e=document.createElement(tag);
  if(style)e.className=style;
  e.append(...content.filter(c=>c!=null));
  return e;
}
export function icon(name){
  const glyph=createElement(icons[name]);
  glyph.setAttribute("aria-hidden","true");
  return glyph;
}
document.querySelectorAll("[data-icon]").forEach(e=>e.replaceWith(icon(e.dataset.icon)));
export function button(text,name,fn,style){
  const b=el("button",style,name?icon(name):null,text);
  b.type="button";b.onclick=fn;
  return b;
}
export const actions=(...buttons)=>el("div","actions",...buttons);
export const datum=(title,info,text)=>el("div","datum",el("strong","",title),
  info?el("small","",info):null,text?el("p","",text):null);
export const title=text=>el("h3","",text);
export const note=text=>el("p","note",text);
export const kind=node=>node.class.entity||node.class;
const types=new Map(Object.entries({
  device:["Server","设备"],group:["Users","集合"],person:["UserRound","个人"],project:["Monitor","项目"],
  database:["Database","数据库"],service:["Package","服务"],replica:["Folder","副本"],
  concept:["Network","概念"],data:["Database","数据"]
}));
export const type=node=>types.get(kind(node))||["Boxes",kind(node)];
export const verbs=new Map(Object.entries({
  has_copy:["包含副本","所属项目"],hosted_on:["部署在","承载"],requires:["依赖","依赖此项"],
  builds:["构建","由其构建"],relay:["中转","经此中转"],owner:["直接维护","指定维护方"],
  default_owner:["默认维护","默认维护方"],member:["包含","属于"],concept_of:["归入概念","对应实例"],
  excluded:["排除","不由其维护"],summary:["概括","由其概括"]
}));
export const verb=(predicate,reverse=false)=>predicate.related||
  verbs.get(predicate)?.[reverse?1:0]||"有关联";
export const row=(node,info,fn)=>{
  const label=el("span","",el("strong","",node.name),el("small","",info));
  const b=button(label,null,()=>fn(node),"row");
  b.prepend(el("span","glyph",icon(type(node)[0])));
  b.append(icon("ChevronRight"));
  return b;
};
// Keep the sidebar bounded even when an object has hundreds of neighbours.
// The graph and query still retain the entire authorized result.
export function pageRows(items,render,caption,selected=0){
  const host=el("div","paged-rows"),count=items.length,limit=20;
  let start=Math.floor(Math.max(0,selected)/limit)*limit;
  function showPage(){
    const end=Math.min(count,start+limit);
    host.replaceChildren();
    if(count>limit){
      const step=delta=>{
        start+=delta*limit;showPage();
        host.firstChild.scrollIntoView({block:"nearest"});
        const controls=host.querySelectorAll("button");
        const focus=controls[delta>0?1:0];
        (focus.disabled?controls[delta>0?0:1]:focus).focus({preventScroll:true});
      };
      const prev=control("上一页"+caption,"ChevronLeft",()=>step(-1));
      const next=control("下一页"+caption,"ChevronRight",()=>step(1));
      prev.disabled=!start;next.disabled=end===count;
      host.append(el("div","pager group-pages",prev,el("span","",(start+1)+"–"+end+" / "+count),next));
    }
    host.append(...items.slice(start,end).map(render));
  }
  showPage();return host;
}
export const levelName=(levels,id)=>levels.find(r=>r.level.id===id)?.level.name||id;
let timer;
export function notify(text,persistent=false){
  const p=$("notice");
  clearTimeout(timer);p.textContent=text;p.hidden=false;
  if(!persistent)timer=setTimeout(()=>p.hidden=true,3200);
}
export function problem(error){
  const p=$("problem");
  if($("modal").open){p.textContent=error.message;p.hidden=false}
  else notify(error.message,true);
}
export function show(text,...nodes){
  $("modal-title").textContent=text;
  $("body").replaceChildren(...nodes.filter(n=>n!=null));
  $("problem").hidden=true;
  if(!$("modal").open)$("modal").showModal();
  $("modal").scrollTop=0;
}
export function close(){$("modal").close()}
$("close").onclick=close;
const errors=new Map(Object.entries({
  assistant_unavailable:"未收到本机助手的结果。请检查模型服务，并在最近任务中核对是否已读取。",
  assistant_busy:"本机助手正在处理其他问题。可先同步任务记录。",
  stale:"数据已有变化，请同步内核后重试。",denied:"本次操作超出了本机演示的权限。",
  conflict:"存在冲突，未保存此次修改。",confirmation_required:"这项修改需要额外确认。",
  "level cycle":"层级不能循环依赖。","missing parent level":"还有其他层依赖这一层，请先更改它们的下层。",
  "level still occupied":"层内还有对象，请先移出它们。","level":"层级信息不合法。",
  inventory_busy:"正在自检，请稍后同步。",inventory_unavailable:"未取得最新摘要，请核对设备授权和采集状态。",
  invalid_request:"请求无效。",storage_unavailable:"暂时无法访问存储。"
}));
export async function rpc(message){
  let res;
  const headers={"Content-Type":"application/json"};
  if(/^#[a-f0-9]{32}$/.test(location.hash))headers["X-Workspace-Key"]=location.hash.slice(1);
  try{
    res=await fetch("/rpc",{method:"POST",headers,redirect:"error",referrerPolicy:"no-referrer",
      body:JSON.stringify(message),signal:AbortSignal.timeout(10000)});
  }catch{throw failure("offline","连接中断，请先同步内核并核对结果。")}
  if(res.status===403)throw failure("denied","请使用启动终端本次提供的本机链接。");
  if(!res.ok)throw failure("offline","本机内核不可用，请检查服务。");
  const reply=await res.json();
  if(reply.error)throw failure(reply.error);
  return reply;
}
export function sameVersion(at,current){
  if(["subject","workspace","revision","policy"].some(k=>at[k]!==current[k]))throw failure("stale");
}
function failure(code,message){
  return Object.assign(Error(message||errors.get(code)||"内核拒绝了此请求，请检查输入。"),{code});
}

export function control(name,symbol,fn,style){
  const b=button("",symbol,fn,style);
  b.title=name;b.setAttribute("aria-label",name);
  return b;
}
export function options(label,pairs,value,fn){
  const input=el("select");
  input.setAttribute("aria-label",label);
  for(const [v,name] of pairs)input.add(new Option(name,v));
  input.value=value;
  input.onchange=()=>fn?.(input.value);
  return input;
}
export function when(state,time){
  if(time==null)return "时间未知";
  return state.sample.demo?"模拟时刻 "+time:new Date(time*1000).toLocaleString("zh-CN");
}
export function describe(nodes,f){
  return [nodes.get(f.source)?.name,verb(f.kind),nodes.get(f.target)?.name].join(" ");
}
export function evidence(state,doc,visit){
  const {nodes}=state;
  const f=doc.fact;
  if(f.type==="agreement"){
    show("共同条件",datum(f.meaning,f.condition,doc.evidence||"当前范围未提供依据"),
      ...f.parties.map(p=>row(nodes.get(p.object),p.role,item=>{close();visit(item)})),
      note("版本 "+doc.revision+" · "+when(state,doc.observed)));
    return;
  }
  const source=nodes.get(f.source),target=nodes.get(f.target);
  if(!source||!target)return;
  const open=n=>{close();visit(n)};
  show("关系依据",
    el("div","statement",button(source.name,type(source)[0],()=>open(source)),
      el("span","",verb(f.kind),icon("MoveRight")),button(target.name,type(target)[0],()=>open(target))),
    datum("登记来源",null,doc.evidence||"当前范围未提供依据"),
    datum("记录时间",null,when(state,doc.observed)),
    f.until!=null?datum("有效至",null,when(state,f.until)):null,
    datum("版本 "+doc.revision,"当前查询使用版本 "+state.at.revision),
    actions(button("查看"+target.name,"ArrowRight",()=>open(target),"primary"),
      button("查看"+source.name,null,()=>open(source))));
}
