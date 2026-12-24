// Work only on the versioned documents returned by one authorized query.
// No connection is reconstructed from placement, names or coincident layers.
export function linkIndex(view){
  const forward=new Map(),reverse=new Map(),ids=new Set(view.nodes.map(n=>n.id));
  const add=(map,id,doc)=>{
    if(!map.has(id))map.set(id,[]);
    map.get(id).push(doc);
  };
  for(const doc of view.facts){
    const f=doc.fact;
    if(f.type!=="link"||!ids.has(f.source)||!ids.has(f.target))continue;
    add(forward,f.source,doc);add(reverse,f.target,doc);
  }
  return {forward,reverse};
}

export function distances(index,root,both=false){
  const queue=[root],d=new Map([[root,0]]);
  for(let i=0;i<queue.length;i++){
    const id=queue[i];
    for(const dir of both?["forward","reverse"]:["forward"]){
      for(const {fact:f} of index[dir].get(id)||[]){
        const next=dir==="forward"?f.target:f.source;
        if(!d.has(next)){d.set(next,d.get(id)+1);queue.push(next)}
      }
    }
  }
  return d;
}

// Find representative simple paths. Check the step phase again when a
// repeated custom walk reuses an edge. A filter must not invent a shortcut.
export function paths(index,from,to,steps,repeat=false,limit=8){
  const queue=[{ids:[from],docs:[]}],routes=[];
  let work=0;
  for(let i=0;i<queue.length;i++){
    const {ids,docs}=queue[i];
    const step=steps[repeat?docs.length%steps.length:docs.length];
    if(!step)continue;
    const back=step.direction==="incoming";
    for(const doc of (back?index.reverse:index.forward).get(ids.at(-1))||[]){
      if(++work>4096)return {routes,partial:true};
      const f=doc.fact;
      if(step.kind!=null&&JSON.stringify(step.kind)!==JSON.stringify(f.kind))continue;
      const next=back?f.source:f.target;
      if(ids.includes(next)&&repeat&&steps.length===1)continue;
      const result={ids:ids.concat(next),docs:docs.concat(doc)};
      if(next===to){
        if(routes.length===limit)return {routes,partial:true};
        routes.push(result);
      }else if(!ids.includes(next)||!repeat||docs.length<steps.length)queue.push(result);
    }
  }
  return {routes,partial:false};
}

const is=(node,kind)=>node.class.entity===kind;
function sharing(index,root,nodes){
  const projects=nodes.filter(n=>is(n,"project"));
  const used=projects.map(p=>[p,distances(index,p.id)]);
  const candidates=is(root,"project")
    ?nodes.filter(n=>!is(n,"project")&&used.find(([p])=>p.id===root.id)[1].has(n.id))
    :[root];
  return candidates.map(node=>({
    node,projects:used.filter(([,reach])=>reach.has(node.id)).map(([p])=>p)
  })).sort((a,b)=>b.projects.length-a.projects.length);
}

export function analyze(spec,view){
  const index=linkIndex(view),root=view.nodes.find(n=>n.id===spec.root);
  const rest=view.nodes.filter(n=>n.id!==spec.root);
  const devices=rest.filter(n=>is(n,"device")),business=rest.filter(n=>is(n,"project"));
  const count=rest.length;
  let headline,detail,goals=rest.map(node=>({node})),groups=[];
  const caveats=[];
  if(view.truncated)caveats.push("达到本次读取上限，仅展示已返回的部分。");
  switch(spec.kind){
    case "impact":{
      headline=business.length===1?business[0].name+"可能受影响":business.length?
        business.length+" 个项目可能受影响":count?count+" 个对象可能受影响":
          view.coverage_complete?"已核范围内未发现依赖":"影响尚未核实";
      detail="沿承载和依赖关系反查，找到 "+count+" 个关联对象。";
      if(!view.coverage_complete)caveats.push("登记范围尚未核全。备用路径、在途任务和未登记依赖仍需核对。");
      else if(view.coverage)detail+=" "+view.coverage;
      goals.sort((a,b)=>Number(is(b.node,"project"))-Number(is(a.node,"project")));
      break;
    }
    case "dependencies":{
      headline=devices.length?"关联 "+devices.length+" 台设备":"当前范围未找到设备";
      detail=count?"沿依赖、副本和承载关系找到 "+count+" 个对象。同一设备只计一次。":"当前没有可见的下游登记。";
      goals.sort((a,b)=>Number(is(b.node,"device"))-Number(is(a.node,"device")));
      break;
    }
    case "shared":{
      const candidates=sharing(index,root,view.nodes);
      groups=candidates.filter(g=>g.projects.length>=2);
      headline=groups.length?(is(root,"project")?groups.length+" 个资源被多个项目共用":
        groups[0].projects.length+" 个项目共用"+root.name):"当前范围尚未证实共用";
      detail="按资源身份合并，同一项目经过多条路径也只计一次。";
      goals=groups.length?groups:candidates.filter(g=>g.projects.length);
      break;
    }
    case "filter":{
      const unknown=new Set(view.unknown);
      headline=(count-unknown.size)+" 个实例符合条件";
      detail=spec.text+"。已检查 "+view.candidates+" 个实例，"+(view.candidates-count)+" 个不符合。";
      if(unknown.size)caveats.push(unknown.size+" 个实例的读数缺失、过期或口径不一致，未计入符合项。");
      goals.sort((a,b)=>+unknown.has(a.node.id)-+unknown.has(b.node.id));
      break;
    }
    case "route":{
      const c=view.decision?.connected;
      headline=c?"最短路径 · "+c.hops+" 跳":view.decision==="no_path_in_scope"?"当前方向未找到路径":"路径尚未核实";
      detail=(spec.direction==="incoming"?"逆向":"正向")+"追踪至"+(spec.targetName||view.nodes.find(n=>n.id===spec.target)?.name||"所选对象")+"。";
      if(c?.omitted)caveats.push("路径中间省略 "+c.omitted+" 跳。两端没有直接连接。");
      goals=c&&!c.omitted?goals.filter(g=>g.node.id===spec.target):[];
      break;
    }
    case "walk":
      headline="沿指定关系找到 "+count+" 个对象";
      detail="按 "+spec.steps.length+" 步规则"+(spec.repeat?"循环展开":"依次展开")+"，保留每一步的中间对象。";
      goals.reverse();
      break;
  }
  return {index,root,headline,detail,goals,caveats,groups};
}

export function branches(spec,analysis,goal){
  if(!goal)return {routes:[],partial:false};
  const {index}=analysis;
  if(goal.projects){
    let partial=false;
    const routes=[];
    // Reserve room for each project before showing alternate routes.
    const options=goal.projects.map(p=>{
      const result=paths(index,goal.node.id,p.id,[{direction:"incoming"}],true,4);
      partial ||= result.partial;
      return result.routes;
    });
    for(let i=0;i<4;i++)for(const p of options)if(p[i])routes.push(p[i]);
    return {routes,partial};
  }
  const steps=spec.steps||[{direction:spec.kind==="impact"?"incoming":spec.direction||"outgoing"}];
  const result=paths(index,spec.root,goal.node.id,steps,spec.steps?spec.repeat:true);
  if(spec.kind==="impact")result.routes.sort((a,b)=>b.docs.length-a.docs.length);
  return result;
}
