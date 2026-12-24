// A resource can have several direct hosts. Never infer a host through a
// dependency, copy, collapsed bundle or through another object's placement.
export function deployments(groups,facts){
  const nodes=new Map(groups.flatMap(g=>g.nodes.map(n=>[n.id,n])));
  const devices=[...nodes.values()].filter(n=>n.class.entity==="device").sort((a,b)=>a.id-b.id);
  const hosts=new Map();
  for(const doc of facts){
    const f=doc.fact;
    if(f.type!=="link"||f.kind!=="hosted_on"||!nodes.has(f.source)||
       nodes.get(f.source).class.entity==="device"||nodes.get(f.target)?.class.entity!=="device")continue;
    if(!hosts.has(f.source))hosts.set(f.source,new Map());
    if(!hosts.get(f.source).has(f.target))hosts.get(f.source).set(f.target,doc);
  }
  if(!hosts.size)return null;
  const byNode=new Map();
  for(const [id,set] of hosts)byNode.set(id,devices.filter(d=>set.has(d.id)));
  for(const d of devices)byNode.set(d.id,[d]);
  return {devices,byNode,evidence:hosts};
}

// Allocate space bottom-up. Each registered occurrence gets one position.
// A shared service can bridge adjacent machines without cloning the node.
export function deviceShelves(ranks,{devices,byNode}){
  const index=new Map(devices.map((d,i)=>[d.id,i]));
  const widths=devices.map(()=>1);
  const levels=ranks.map(rank=>{
    const used=devices.map(()=>0),trays=[];
    for(const g of rank){
      const parts=new Map();
      for(const node of g.nodes){
        const owners=byNode.get(node.id)||[],key=owners.map(h=>h.id).join(",");
        if(!parts.has(key))parts.set(key,{g,owners,nodes:[]});
        parts.get(key).nodes.push(node);
      }
      for(const tray of parts.values()){
        const {owners,nodes}=tray;
        const slots=owners.map(h=>index.get(h.id));
        const lo=slots[0],hi=slots.at(-1);
        if(slots.length===1){
          tray.offset=used[lo];used[lo]+=nodes.length;
        }
        trays.push({...tray,lo,hi});
      }
    }
    used.forEach((n,i)=>widths[i]=Math.max(widths[i],n));
    for(const tray of trays){
      const {owners,lo,hi}=tray;
      if(owners.length<2)continue;
      if(hi-lo+1!==owners.length||tray.nodes.length>owners.length||used.slice(lo,hi+1).some(Boolean)){
        // A span here would falsely include a third device or cover another
        // placement. Keep a separate labelled platform and the original links.
        tray.lo=tray.hi=undefined;
      }else for(let i=lo;i<=hi;i++)used[i]=1;
    }
    return {trays,used};
  });
  const edges=[0];
  for(const width of widths)edges.push(edges.at(-1)+width);
  const total=edges.at(-1),stride=3.94;
  return levels.map(({trays,used})=>{
    const standalone=!used.some(Boolean);
    const side=trays.filter(t=>t.lo==null).reduce((n,t)=>n+t.nodes.length,0);
    let offset=standalone?(total-side)/2:total+.24;
    return trays.map(({g,nodes,owners,lo,hi,offset:start})=>{
      let left,span=nodes.length;
      if(lo==null){left=offset;offset+=span}
      else if(lo===hi)left=edges[lo]+start+(widths[lo]-used[lo])/2;
      else{left=edges[lo];span=edges[hi+1]-left}
      const x=(left+span/2-total/2)*stride;
      const width=span*stride-.46;
      const coords=nodes.map((_,i)=>[(i-(nodes.length-1)/2)*span*stride/nodes.length,0]);
      return {g,nodes,owners,x,z:standalone?-.72:0,width,depth:3.04,coords};
    });
  });
}

// The device view is a projection over the supplied scene. It only includes
// directly placed programs. Keep code, libraries and other links in the full
// relationship view. A program with two hosts has two placements and one ID.
export function devicePlan(groups,facts,focus){
  const hosts=deployments(groups,facts);
  const project=groups.find(g=>g.nodes.some(n=>n.id===focus&&n.class.entity==="project"));
  if(!hosts||!project)return null;
  const devices=groups.filter(g=>g.nodes.some(n=>n.class.entity==="device"));
  const computers=new Set(devices.filter(g=>g.id==="computers").flatMap(g=>g.nodes.map(n=>n.id)));
  const machines=hosts.devices.sort((a,b)=>Number(computers.has(a.id))-Number(computers.has(b.id))||
    a.name.split(" ").at(-1).localeCompare(b.name.split(" ").at(-1),"en",{numeric:true}));
  const rows=groups.filter(g=>["services","apps"].includes(g.id)).map(g=>({...g,
    nodes:g.nodes.filter(n=>hosts.evidence.has(n.id))})).filter(g=>g.nodes.length);
  if(!rows.length)return null;
  const linked=new Set(facts.filter(d=>d.fact.type==="link"&&d.fact.source===focus).map(d=>d.fact.target));
  const columns=machines.map(device=>{
    const levels=rows.map(g=>g.nodes.filter(n=>hosts.evidence.get(n.id).has(device.id)));
    // Limit project lines to the top directly linked row of each device.
    const top=levels.filter(nodes=>nodes.some(n=>linked.has(n.id))).at(-1)||[];
    return {device,computer:computers.has(device.id),programs:levels.flat(),top};
  });
  const levels=[{id:"machines",name:"设备",depth:0,nodes:machines},...rows,
    {...project,nodes:project.nodes.filter(n=>n.id===focus)}];
  return {columns,levels,hosts,project:levels.at(-1).nodes[0],
    members:new Set(levels.flatMap(g=>g.nodes.map(n=>n.id)))};
}

// Each column keeps its X coordinate at every height, including empty layers.
export function stackShelves(plan,columns){
  const step=4.35;
  const span=columns.map(c=>Math.max(1,...plan.levels.map(g=>g.nodes.filter(n=>c.programs.includes(n)).length)));
  const width=step*span.reduce((a,b)=>a+b,0);
  return plan.levels.map((g,index)=>{
    if(index===plan.levels.length-1)return [{g,nodes:g.nodes,x:0,z:0,width:Math.min(width,5.4),depth:2.8,coords:[[0,0]]}];
    let x=-width/2;
    return columns.flatMap((c,i)=>{
      const nodes=index===0?[c.device]:g.nodes.filter(n=>c.programs.includes(n));
      const size=span[i]*step;
      x+=size;
      if(!nodes.length)return [];
      return [{g,nodes,owners:[c.device],x:x-size/2,z:0,width:size-.38,depth:2.94,
        coords:nodes.map((_,j)=>[(j-(nodes.length-1)/2)*step,0])}];
    });
  });
}
