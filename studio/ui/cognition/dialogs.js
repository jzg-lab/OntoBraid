import {$,el,button,actions,datum,title,note,row,type,levelName,show,close,problem,rpc,sameVersion} from "./view.js";

export function browse(select,{caption="查找资源",exclude,at,plane}={}){
  const input=el("input");
  input.type="search";input.setAttribute("aria-label","名称或别名");input.placeholder="名称或别名";
  const results=el("div");
  let serial=0;
  async function list(){
    const turn=++serial;
    const term=input.value.trim();
    const query=term?{op:"search",term}:plane?{op:"plane",plane}:{op:"overview"};
    try{
      const {answer}=await rpc({read:{...query,limit:80}});
      if(turn!==serial||!input.isConnected)return;
      if(at)sameVersion(at,answer.at);
      const found=answer.nodes.filter(n=>n.id!==exclude&&(!plane||n.class==="concept"));
      results.replaceChildren(...found.map(n=>row(n,type(n)[1],item=>{
        close();select(item);
      })));
      if(!found.length)results.append(el("p","","没有匹配的资源。"));
      if(answer.truncated)results.append(note("只展示部分结果，请缩小查找范围。"));
    }catch(e){if(input.isConnected)problem(e)}
  }
  input.oninput=()=>{results.replaceChildren();list()};
  show(caption,input,results);
  input.focus();list();
}

export function ownerName(answer){
  return answer.nodes.find(n=>n.id===answer.decision?.owner)?.name||
    (answer.decision==="conflict"?"存在冲突":"尚未确定");
}
export async function transfer({at,selected,owner},submit){
  const assigned=owner.decision?.owner===31;
  const change=assigned?{remove:{link:12}}:{put:{type:"link",id:12,source:31,kind:"owner",target:selected.id}};
  const batch={at,evidence:assigned?"恢复集合默认分工":"本人确认接管东京机 21",changes:[change]};
  const question={op:"owner",object:{at,id:selected.id}};
  show("预览维护分工",el("p","","正在检查本次变更…"));
  const body=$("body").firstChild;
  const {comparison}=await rpc({simulate:{batch,question}});
  if(!body.isConnected||!$("modal").open)return;
  const before=ownerName(comparison.before),after=ownerName(comparison.after);
  const send=button("确认变更","Check",()=>submit({apply:batch}),"primary");
  send.disabled=comparison.needs_confirmation||!comparison.after.decision?.owner;
  show("预览维护分工",datum(selected.name,before+" → "+after),
    el("p","",assigned?"移除指定维护方，恢复集合的默认分工。":"仅更改这台设备，其他服务器仍沿用原来的分工。"),
    el("p","","本次只修改本机样例的认知记录。设备和账号权限保持不变。"),
    actions(send,button("取消",null,close)));
}

function checkboxes(levels,selected){
  const group=el("div","choices");
  const boxes=levels.map(({level,depth})=>{
    const box=el("input");
    box.type="checkbox";box.value=level.id;box.checked=selected.includes(level.id);
    group.append(el("label","",box,level.name,el("small","","高度 "+(depth+1))));
    return box;
  });
  return {group,values:()=>boxes.filter(b=>b.checked).map(b=>b.value)};
}

export async function organize({at,selected},submit){
  show("分层管理",el("p","","正在读取层级…"));
  const body=$("body").firstChild;
  const {levels}=await rpc("levels");
  if(!body.isConnected||!$("modal").open)return;
  sameVersion(at,levels.at);
  const catalog=levels.levels;
  function save(evidence,changes){
    if(!changes.length){close();return}
    submit({apply:{at,evidence,changes}});
  }
  function edit(existing){
    const name=el("input"),description=el("input"),order=el("input");
    name.maxLength=60;name.value=existing?.name||"";name.required=true;
    description.maxLength=160;description.value=existing?.description||"";
    order.type="number";order.value=existing?.order||0;order.step=1;
    const parents=checkboxes(catalog.filter(r=>r.level.id!==existing?.id),existing?.parents||[]);
    const ok=button("保存层级","Check",()=>{
      if(!name.value.trim()||!order.reportValidity()){name.focus();return}
      const level={id:existing?.id||"layer-"+crypto.randomUUID(),name:name.value.trim(),
        description:description.value.trim(),order:Number(order.value),parents:parents.values()};
      save(existing?"修改分层":"添加分层",[{put:{type:"level",level}}]);
    },"primary");
    const remove=existing?button("删除此层","Trash2",()=>{
      show("删除空层",el("p","","删除「"+existing.name+"」。内核会检查该层是否还有对象或上层引用。"),
        actions(button("确认删除","Trash2",()=>save("删除空层",[{remove:{level:existing.id}}]),"danger"),
          button("取消",null,()=>edit(existing))));
    },"danger"):null;
    show(existing?"编辑层级":"添加层级",el("label","","层级名称",name),el("label","","说明",description),
      el("label","","同一高度的排列顺序",order),title("下方相连的层级"),
      el("p","","可选择多个下层。不选择时放在最底层。"),parents.group,
      actions(ok,button("返回",null,menu),remove));
    name.focus();
  }
  function placement(){
    const choices=checkboxes(catalog,selected.layers);
    show("调整所在层",el("p","",selected.name+" 可同时出现在多个层，仍然是同一个对象。"),
      choices.group,actions(button("保存位置","Check",()=>{
        const ids=choices.values();
        const changes=[
          ...selected.layers.filter(id=>!ids.includes(id)).map(id=>({remove:{layer:[selected.id,id]}})),
          ...ids.filter(id=>!selected.layers.includes(id)).map(layer=>({put:{type:"layer",object:selected.id,layer}}))
        ];
        save("调整对象所在层",changes);
      },"primary"),button("返回",null,menu)));
  }
  function menu(){
    show("分层管理",
      el("p","","保存会更新工作区。只想调整画面时，请使用画布左侧的图层。"),
      selected.class!=="concept"?datum(selected.name,selected.layers.map(id=>levelName(catalog,id)).join("、")||"未分层"):null,
      actions(selected.class!=="concept"?button("调整所在层","Layers3",placement,"primary"):null,
        button("添加层级","Plus",()=>edit())),
      title("层级与连接"),
      ...catalog.map(({level,depth})=>button(el("span","",el("strong","",level.name),
        el("small","","高度 "+(depth+1)+(level.parents.length?" · 下方为 "+level.parents.map(id=>levelName(catalog,id)).join("、"):" · 底层"))),
        "Pencil",()=>edit(level),"row")));
  }
  menu();
}
