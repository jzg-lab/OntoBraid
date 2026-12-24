import {$,el,button,title,type,row,levelName,verb,describe,evidence,icon} from "./view.js";
import {distances} from "./paths.js";

const svgNS="http://www.w3.org/2000/svg";
function svg(tag,attrs={}){
  const e=document.createElementNS(svgNS,tag);
  for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);
  return e;
}
function at(e,x,y){
  e.style.left=x+"px";e.style.top=y+"px";
  return e;
}
function canvas(w,h){
  const grid=el("div","plot");
  grid.style.width=w+"px";grid.style.height=h+"px";
  const svgLayer=svg("svg",{width:w,height:h,"aria-hidden":"true",class:"wires"});
  grid.append(svgLayer);
  return grid;
}
function node(n,box,style,state,cb,caption){
  const b=button(el("span","",el("strong","",n.name),caption?el("small","",caption):null),type(n)[0],()=>cb.pick(n),style);
  if(state.query?.spec.kind==="filter"&&n.id!==state.query.spec.root){
    const pending=state.scene.view.unknown?.includes(n.id);
    b.classList.toggle("pending",!!pending);
    const text=b.querySelector("small");
    if(text)text.textContent=pending?"待核对":"符合条件";
  }
  b.dataset.object=n.id;
  b.title=n.name;
  b.setAttribute("aria-label",n.name);
  b.setAttribute("aria-current",String(state.selected.id===n.id));
  b.style.width=box.w+"px";b.style.height=box.h+"px";
  return at(b,box.x,box.y);
}

// Compute the point and tangent of the same Bézier used for the hit area.
function sample(curve,t){
  const a=1-t;
  return ["x","y"].map(axis=>curve[0][axis]*a**3+3*curve[1][axis]*a*a*t+
    3*curve[2][axis]*a*t*t+curve[3][axis]*t**3);
}
function wire(grid,state,cb,doc,curve,style="",caption="",offset=0){
  const f=doc.fact,summary=describe(state.nodes,f);
  const group=svg("g",{class:"wire "+style,"data-edge":f.id,"data-from":f.source,"data-to":f.target});
  const d=curve.map(({x,y},i)=>(i===0?"M":i===1?"C":" ")+x+" "+y).join("");
  const line=svg("path",{d,class:"stroke"});
  const hit=svg("path",{d,class:"hit"});
  const [x,y]=sample(curve,.84),[ax,ay]=sample(curve,.83);
  const arrow=svg("path",{d:"M-5 -4L5 0L-5 4L-3 0Z",class:"tip",
    transform:"translate("+x+" "+y+") rotate("+Math.atan2(y-ay,x-ax)*180/Math.PI+")"});
  const name=svg("title");name.textContent=summary;
  group.append(name,line,arrow,hit);
  grid.firstChild.append(group);
  const open=()=>evidence(state,doc,cb.pick);
  hit.addEventListener("click",open);
  cb.hover(hit,f.id);
  if(caption){
    const [cx,cy]=sample(curve,.5);
    const b=button(caption,null,open,"edge-name "+style);
    b.dataset.edge=f.id;b.title=summary;b.setAttribute("aria-label","查看关系 "+summary);
    cb.hover(b,f.id);
    grid.append(at(b,cx,cy+offset));
  }
}

function conceptPlan(parent,state,cb){
  const {view}=state.scene;
  const concepts=view.nodes.filter(n=>n.class==="concept");
  const selected=state.selected;
  const maps=view.facts.filter(({fact:f})=>f.kind==="concept_of"&&
    (selected.class!=="concept"||f.target===selected.id));
  const ids=new Set(maps.map(d=>d.fact.source));
  const entities=view.nodes.filter(n=>ids.has(n.id));
  if(!concepts.length){
    const empty=el("div","empty",icon("Network"),el("h2","","当前范围没有概念"),
      el("p","","可以先从实体的直接关系中找出重复出现的结构。"),
      button("从直接关系发现共性","GitMerge",()=>cb.discover()),button("查找概念","Search",cb.findConcept));
    return empty;
  }
  const compact=parent.clientWidth<620;
  const stacked=compact&&concepts.length<=3&&entities.length>2;
  const nw=compact?116:174,nh=compact?90:135,ew=compact?86:126,eh=compact?76:96;
  const w=stacked?parent.clientWidth-1:Math.max(parent.clientWidth-1,
    concepts.length*(nw+(compact?26:155)),entities.length*(ew+12)+20);
  const h=Math.max(parent.clientHeight-1,stacked?Math.max(entities.length*60+48,concepts.length*128):compact?306:472);
  const grid=canvas(w,h);
  grid.classList.add("semantic");
  if(stacked)grid.classList.add("stacked");
  const boxes=new Map();
  const top=h*(compact?.253:.29),bottom=h*(compact?.756:.736);
  const cs=el("div","concepts"),es=el("div","crosslinks");
  const step=Math.min(w/Math.max(concepts.length,1),compact?225:438);
  const unit=Math.min((w-12)/Math.max(entities.length,1),177);
  const position=(i,n,delta)=>w/2+(i-(n-1)*.5)*delta;
  concepts.forEach((n,i)=>{
    const box=stacked?{x:65,y:(i+.5)*(h-30)/concepts.length,w:103,h:77}:
      {x:position(i,concepts.length,step),y:top,w:nw,h:nh};
    boxes.set(n.id,box);
    const count=new Set(view.facts.filter(d=>d.fact.kind==="concept_of"&&d.fact.target===n.id).map(d=>d.fact.source)).size;
    const b=node(n,box,"concept tone"+(i%3),state,cb,count+" 个关联实例");
    cs.append(b);
  });
  entities.forEach((n,i)=>{
    const box=stacked?{x:w-60,y:(i+.5)*(h-30)/entities.length,w:104,h:46}:
      {x:position(i,entities.length,unit),y:bottom,w:ew,h:eh};
    boxes.set(n.id,box);
    es.append(node(n,box,"instance",state,cb,compact?null:type(n)[1]));
  });
  const count=concepts.length;
  for(const doc of maps){
    const f=doc.fact;
    const a=boxes.get(f.source),b=boxes.get(f.target);
    if(!a||!b)continue;
    const k=concepts.findIndex(c=>c.id===f.target);
    const active=selected.id===f.source||selected.id===f.target;
    if(stacked){
      const u=a.x-a.w/2,v=b.x+b.w/2;
      const y=a.y+((k+.5)/count-.5)*a.h*.58,ty=b.y+(a.y/h-.5)*b.h*.7;
      wire(grid,state,cb,doc,[{x:u,y},{x:(u+v)/2,y},{x:(u+v)/2,y:ty},{x:v,y:ty}],
        "bridge"+(active?" on":""));
      continue;
    }
    const x=a.x+((k+.5)/count-.5)*a.w*.53;
    const tx=b.x+(a.x-w/2)/w*b.w*.76;
    const y=a.y-eh/2,ty=b.y+nh/2-3;
    wire(grid,state,cb,doc,[{x,y},{x,y:y+(ty-y)*.58},{x:tx,y:ty+(y-ty)*.48},{x:tx,y:ty}],
      "bridge tone"+(k%3)+(active?" on":""));
  }
  const relations=view.facts.filter(d=>d.fact.type==="link"&&state.nodes.get(d.fact.source)?.class==="concept"
    &&state.nodes.get(d.fact.target)?.class==="concept");
  const pairs=new Map();
  for(const doc of relations){
    const f=doc.fact,a=boxes.get(f.source),b=boxes.get(f.target);
    const key=[f.source,f.target].sort().join("/");
    const ord=pairs.get(key)||0;pairs.set(key,ord+1);
    if(stacked){
      const sign=b.y>a.y?1:-1;
      const y=a.y+sign*a.h/2,ty=b.y-sign*b.h/2;
      wire(grid,state,cb,doc,[{x:a.x,y},{x:a.x,y:(y+ty)/2},{x:b.x,y:(y+ty)/2},{x:b.x,y:ty}],
        "semantic-link",verb(f.kind));
      continue;
    }
    const sign=b.x>a.x?1:-1;
    const x=a.x+sign*nw*.47,tx=b.x-sign*nw*.47;
    const lift=Math.abs(a.x-b.x)>step*1.1?-nh*.96:compact?-nh*.76:0;
    const v=lift-ord*35;
    wire(grid,state,cb,doc,[{x,y:top},{x:x+(tx-x)/3,y:top+v},{x:tx-(tx-x)/3,y:top+v},{x:tx,y:top}],
      "semantic-link",verb(f.kind),compact?-16:-18);
  }
  if(entities.length){
    const label=selected.class==="concept"?"归入「"+selected.name+"」的实例":"当前范围的实例";
    grid.append(at(el("div","mapping-count",label+" · "+entities.length),w/2,stacked?h-17:bottom+eh/2+(compact?18:37)));
  }else grid.append(at(el("p","mapping-count","此范围内还没有关联实例。"),w/2,bottom));
  grid.append(cs,es);
  for(const b of [...cs.children,...es.children]){
    const mark=on=>{
      for(const l of grid.querySelectorAll(".wire")){
        const touches=l.dataset.from===b.dataset.object||l.dataset.to===b.dataset.object;
        l.classList.toggle("lit",on&&touches);l.classList.toggle("fade",on&&!touches);
      }
    };
    b.onpointerenter=b.onfocus=()=>mark(true);b.onpointerleave=b.onblur=()=>mark(false);
  }
  return grid;
}

function flowPlan(parent,state,cb){
  const {scene,query:q}=state;
  const nodes=scene.view.nodes;
  const vertical=parent.clientWidth<680;
  const distance=distances(q.analysis.index,q.spec.root,true);
  const ranks=new Map();
  const on=new Set(q.path?.ids),ink=new Set(q.path?.docs.map(d=>d.fact.id));
  for(const n of nodes){
    const rank=distance.get(n.id)??Number.MAX_SAFE_INTEGER;
    if(!ranks.has(rank))ranks.set(rank,[]);
    ranks.get(rank).push(n);
  }
  const cols=[...ranks].sort(([a],[b])=>a-b).map(([,items])=>items);
  const max=Math.max(...cols.map(c=>c.length));
  const nw=vertical?Math.min(143,Math.floor((parent.clientWidth-62)/2)):152,nh=vertical?49:68;
  const w=vertical?parent.clientWidth-1:Math.max(parent.clientWidth-1,cols.length*(nw+74)+26);
  const spine=q.path?.ids||[q.spec.root];
  const side=nodes.filter(n=>!spine.includes(n.id));
  const rows=Math.max(side.length,spine.length);
  const h=Math.max(parent.clientHeight-1,vertical?rows*(nh+32)+52:max*(nh+58)+84);
  const grid=canvas(w,h);
  const boxes=new Map(),buttons=[];
  function place(n,x,y){
    const box={x,y,w:nw,h:nh};
    boxes.set(n.id,box);
    buttons.push(node(n,box,"flow-node"+(on.has(n.id)?" on":""),state,cb,type(n)[1]));
  }
  if(vertical){
    // In a narrow viewport give the active path a full, unbroken column.
    // Other returned objects remain visible next to it with their own edges.
    grid.classList.add("columnar");
    const mid=h/2+22,dy=Math.min((h-51)/rows,132);
    [...new Set(spine)].forEach((id,i)=>place(state.nodes.get(id),side.length?w*.25:w/2,mid+dy*(i-(spine.length-1)/2)));
    side.forEach((n,i)=>place(n,w*.75,mid+dy*(i-(side.length-1)/2)));
  }else{
    const delta=Math.min(w/cols.length,324);
    cols.forEach((items,r)=>{
      const step=Math.min((h-75)/items.length,154);
      items.sort((a,b)=>+on.has(b.id)-+on.has(a.id)||a.id-b.id);
      items.forEach((n,j)=>place(n,w/2+delta*(r-(cols.length-1)/2),h/2+15+step*(j-(items.length-1)/2)));
    });
  }
  const used=new Map();
  for(const doc of scene.view.facts){
    const f=doc.fact;
    if(f.type!=="link")continue;
    const a=boxes.get(f.source),b=boxes.get(f.target);
    const key=[f.source,f.target].sort().join("/");
    const ord=used.get(key)||0;used.set(key,ord+1);
    if(vertical){
      const active=ink.has(f.id);
      let curve;
      const sign=b.y>a.y?1:-1;
      if(a.x!==b.x){
        const sx=a.x+(b.x>a.x?1:-1)*nw/2,tx=b.x+(b.x>a.x?-1:1)*nw/2;
        curve=[{x:sx,y:a.y},{x:w/2,y:a.y},{x:w/2,y:b.y},{x:tx,y:b.y}];
      }else if(Math.abs(a.y-b.y)<145&&a.y!==b.y){
        const y=a.y+sign*nh/2,ty=b.y-sign*nh/2;
        curve=[{x:a.x,y},{x:a.x,y:(y+ty)/2},{x:b.x,y:(y+ty)/2},{x:b.x,y:ty}];
      }else{
        const sx=a.x-nw/2;
        const via=Math.max(2,sx-32-ord*6);
        curve=[{x:sx,y:a.y},{x:via,y:a.y},{x:via,y:b.y},{x:sx,y:b.y}];
      }
      wire(grid,state,cb,doc,curve,active?"on":"other",active?verb(f.kind):"");
      continue;
    }
    const parallel=a.x===b.x;
    const col=parallel?!vertical:vertical;
    const major=col?"y":"x",minor=col?"x":"y";
    const sign=b[major]>a[major]?1:-1;
    const x=a[major]+sign*(col?nh:nw)*.5,tx=b[major]-sign*(col?nh:nw)*.5;
    const offset=parallel?Math.min(nw*.55,38)+ord*18:ord*27;
    const p=(u,v)=>({[major]:u,[minor]:v});
    const curve=[p(x,a[minor]),p((x+tx)/2,a[minor]+offset),p((x+tx)/2,b[minor]+offset),p(tx,b[minor])];
    const active=ink.has(f.id);
    wire(grid,state,cb,doc,curve,active?"on":"other",active||scene.view.facts.length<6?verb(f.kind):"",col?0:-17);
  }
  grid.append(...buttons);
  return grid;
}

export function diagram(state,cb){
  const parent=$("flat");
  let width,height;
  const draw=()=>{
    if(!parent.clientWidth||width===parent.clientWidth&&height===parent.clientHeight)return;
    width=parent.clientWidth;height=parent.clientHeight;
    const plan=state.query?flowPlan(parent,state,cb):conceptPlan(parent,state,cb);
    parent.replaceChildren(plan);
    const focus=plan.querySelector('[aria-current="true"]');
    parent.scrollLeft=focus&&parent.scrollWidth>parent.clientWidth?focus.offsetLeft-parent.clientWidth/2:0;
    parent.scrollTop=focus&&parent.scrollHeight>parent.clientHeight?focus.offsetTop-parent.clientHeight/2:0;
  };
  draw();
  const size=new ResizeObserver(draw);size.observe(parent);
  return ()=>size.disconnect();
}

export function showList(state,cb){
  const {scene,selected}=state,list=$("listing");
  const groups=new Map();
  const path=new Set(state.query?.path?.ids);
  for(const n of scene.view.nodes){
    const label=type(n)[1];
    if(!groups.has(label))groups.set(label,[]);
    groups.get(label).push(n);
  }
  list.replaceChildren();
  if(scene.view.truncated)list.append(el("p","note","这次查询只返回了部分对象。"));
  for(const [label,items] of groups){
    list.append(title(label+" · "+items.length));
    for(const n of items){
      const layers=n.layers.map(id=>levelName(scene.levels,id));
      const status=state.query?.spec.kind==="filter"&&n.class!=="concept"?
        (scene.view.unknown?.includes(n.id)?"待核对 · ":"符合条件 · "):"";
      const b=row(n,status+(layers.join("、")||(n.class==="concept"?"抽象网":"未分层")),cb.pick);
      b.setAttribute("aria-current",String(n.id===selected.id));b.classList.toggle("in-path",path.has(n.id));
      list.append(b);
    }
  }
  if(scene.view.facts.length)list.append(title("关系依据 · "+scene.view.facts.length));
  for(const d of scene.view.facts){
    const f=d.fact;
    if(f.type!=="link"&&f.type!=="agreement")continue;
    const b=button(f.type==="link"?describe(state.nodes,f):f.meaning,"BookOpen",()=>evidence(state,d,cb.pick),"list-edge");
    b.dataset.edge=f.id;list.append(b);
  }
}
