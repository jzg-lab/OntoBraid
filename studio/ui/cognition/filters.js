import {el,button,options,actions,show,close,rpc,sameVersion} from "./view.js";

// Use the concept's own field definitions, never an arbitrary measurement
// from a neighboring device. Units travel with the comparison.
export function definitions(state){
  const fields=[];
  for(const [field,entry] of Object.entries(state.details.fields||{})){
    if(entry.conflict)continue;
    const def=entry.definitions.find(d=>d.fact.object===state.selected.id)?.fact.definition;
    if(def)fields.push({field,...def});
  }
  return fields;
}

export function filterForm(state,run){
  const fields=definitions(state);
  const selector=options("筛选字段",fields.map((def,i)=>[String(i),def.field]),"0",draw);
  const content=el("div","filter");
  const previous=state.query?.spec.condition;
  const old=fields.findIndex(f=>f.field===previous?.field);
  if(old>=0)selector.value=String(old);
  function draw(){
    const def=fields[Number(selector.value)];
    const numeric=def.format==="number",flag=def.format==="flag";
    const modes=numeric?[["at_least","至少"],["at_most","至多"],["equals","等于"]]:[["equals","等于"]];
    const test=def.field===previous?.field?Object.entries(previous.test)[0]:null;
    const op=options("比较方式",modes,test?.[0]||modes[0][0]);
    const value=flag?options("属性值",[["true","是"],["false","否"]],String(test?.[1]??true)):el("input");
    if(!flag){
      value.type=numeric?"number":"text";value.setAttribute("aria-label","属性值");value.required=true;
      if(numeric)value.step="1";
      value.value=test?.[1]??"";value.placeholder=numeric?"输入数值":"输入内容";
    }
    const go=button("筛选实例","Search",()=>{
      if(!value.reportValidity())return;
      const wanted=flag?value.value==="true":numeric?Number(value.value):value.value.trim();
      if(numeric&&!Number.isSafeInteger(wanted)||wanted===""){value.focus();return}
      const condition={field:def.field,unit:def.unit||null,test:{[op.value]:wanted}};
      const text=[def.field,op.selectedOptions[0].text,flag?value.selectedOptions[0].text:wanted,def.unit||""].join(" ").trim();
      close();
      run({kind:"filter",root:state.selected.id,condition,text,direction:"incoming"});
    },"primary");
    value.onkeydown=e=>{if(e.key==="Enter")go.click()};
    content.replaceChildren(el("p","",def.meaning),el("div","pair",el("label","","比较方式",op),
      el("label","",def.unit?"属性值（"+def.unit+"）":"属性值",value)),
      el("p","","按当前概念的可见实例筛选。缺少读数、单位不符或定义冲突时单独标为待核对。"),actions(go));
  }
  draw();show("筛选「"+state.selected.name+"」的实例",el("label","","筛选字段",selector),content);
}

export async function filtered(at,spec){
  const root={id:spec.root,at};
  const walk={root,steps:[{direction:"incoming",kind:"concept_of"}],repeat:false};
  const {mapped:{view,levels}}=await rpc({map:{op:"explore",walk,budget:{scans:256,output:128}}});
  sameVersion(view.at,at);
  const candidates=view.nodes.filter(n=>n.id!==root.id).map(n=>n.id);
  view.candidates=candidates.length;
  delete view.cursor;
  if(candidates.length){
    const {answer}=await rpc({read:{op:"filter",at,candidates,conditions:[spec.condition]}});
    sameVersion(at,answer.at);
    const keep=new Set([root.id,...answer.nodes.map(n=>n.id),...(answer.unknown||[])]);
    view.facts=view.facts.filter(d=>keep.has(d.fact.source));
    view.nodes=view.nodes.filter(n=>keep.has(n.id));
    view.unknown=answer.unknown||[];
    view.until=Math.min(view.until,answer.until);
    view.scanned+=answer.scanned;
  }
  return {focus:root.id,view,levels,bundles:[],folded:[]};
}
