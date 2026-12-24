// The flat dock reads the selected entity's authorized field definitions.
// These are separate from the query answer. Never add them to its counts.
import {el,button,evidence,describe,show,row,close,title} from "./view.js";
const ns="http://www.w3.org/2000/svg";
export function memberships(state){
  const {selected,details}=state;
  const nodes=new Map(details.nodes.map(n=>[n.id,n]));
  const matches=new Map();
  for(const doc of details.facts){
    const f=doc.fact;
    if(f.kind!=="concept_of"||f.source!==selected.id||!nodes.has(f.target))continue;
    const fields=[];
    for(const [name,field] of Object.entries(details.fields||{})){
      if(!field.definitions.some(d=>d.fact.object===f.target))continue;
      const reading=field.value?.fact;
      const value=field.conflict?"定义冲突":reading?String(reading.value)+(reading.unit?" "+reading.unit:""):"待核对";
      fields.push(name+" · "+value);
    }
    const concept=nodes.get(f.target);
    matches.set(concept.id,{doc,concept,description:fields.join("、")||"查看共同定义"});
  }
  return {nodes,matches:[...matches.values()]};
}

export function mountMapping(host,state,cb,membership){
  const {nodes,matches}=membership;
  const layer=document.createElementNS(ns,"svg");
  layer.setAttribute("class","map-lines");
  const dock=el("div","mapped");
  const width=host.clientWidth;
  const max=width>720?4:width>500?3:2;
  const parts=[];
  const open=item=>{close();cb.visit(item)};
  const more=()=>{
    show("「"+state.selected.name+"」的关联概念",title("当前可见的共同定义"),
      ...matches.map(({concept,description})=>row(concept,description,open)));
  };
  const subset=matches.length>max?matches.slice(0,max-1):matches;
  for(const {doc,concept,description} of subset){
    const b=button(el("span","",el("strong","",concept.name),el("small","",description)),"Network",()=>cb.visit(concept),"mapped-concept");
    b.setAttribute("aria-label","打开概念 "+concept.name);
    b.title=concept.name+" · "+description;
    const group=document.createElementNS(ns,"g");
    group.dataset.edge=doc.fact.id;
    const path=document.createElementNS(ns,"path");
    const hit=document.createElementNS(ns,"path");
    hit.setAttribute("class","hit");
    const tip=document.createElementNS(ns,"title");tip.textContent=describe(nodes,doc.fact);
    group.append(tip,path,hit);layer.append(group);
    const end=document.createElementNS(ns,"circle");
    end.setAttribute("r","3.4");group.append(end);
    const proof=()=>evidence({...state,nodes},doc,cb.visit);
    hit.addEventListener("click",proof);
    cb.hover(hit,doc.fact.id);
    cb.hover(b,doc.fact.id);
    const read=button("","BookOpen",proof,"map-proof");
    read.title="查看「"+concept.name+"」的归属依据";
    read.setAttribute("aria-label",read.title);
    const outer=el("div","mapped-entry",b,read);
    dock.append(outer);parts.push({outer,hit,path,end});
  }
  if(matches.length>max)dock.append(button("另有 "+(matches.length-subset.length)+" 个概念","Network",more,"mapped-more"));
  host.append(layer,dock);
  function draw(from,side){
    dock.classList.toggle("side",side);
    const base=host.getBoundingClientRect();
    for(const {outer,hit,path,end} of parts){
      const box=outer.getBoundingClientRect();
      const x=box.x-base.x+(side?0:box.width*.5),y=box.y-base.y+(side?box.height*.5:0);
      const height=Math.max(15,(y-from.y)*.65);
      const mid=(from.x+x)/2;
      const d="M"+from.x+" "+from.y+" C"+(side?mid+" "+from.y+" "+mid+" "+y:
        from.x+" "+(from.y+height)+" "+x+" "+(y-height))+" "+x+" "+y;
      path.setAttribute("d",d);hit.setAttribute("d",d);
      end.setAttribute("cx",x);end.setAttribute("cy",y);
    }
  }
  return {draw,dispose(){layer.remove();dock.remove()}};
}
