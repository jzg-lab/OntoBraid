// Coordinates live only in this renderer. Every placement keeps its object ID.
import * as T from "three";
import {pixelRatio} from "./network.js";
import {workshop} from "./models.js";
import {deviceShelves,stackShelves} from "./deployment.js";
import {mountMapping} from "./mapping.js";
import {verb,describe,el,button} from "./view.js";

const point=(...args)=>new T.Vector3(...args);
const tones=[0x408779,0x577fab,0x8975aa,0xb27b54,0x66864f,0x9a6275];
const initial=stack=>({angle:stack?.105:.59,tilt:stack?.305:.47,scale:1,x:0,y:0,front:false});

export function groupsOf(scene){
  const groups=new Map(scene.levels.map(({level,depth})=>[level.id,{...level,depth,nodes:[]}]));
  for(const node of scene.view.nodes){
    if(node.class==="concept")continue;
    for(const id of node.layers.length?node.layers:[null]){
      if(!groups.has(id))groups.set(id,{id,name:id||"未分层",depth:0,nodes:[]});
      groups.get(id).nodes.push(node);
    }
  }
  return [...groups.values()].filter(g=>g.nodes.length).sort((a,b)=>a.depth-b.depth);
}

function arrange(groups,hidden){
  const rows=new Map();
  for(const g of groups){
    if(hidden.has(g.id))continue;
    if(!rows.has(g.depth))rows.set(g.depth,[]);
    rows.get(g.depth).push({...g,nodes:[...g.nodes].sort((a,b)=>a.id-b.id)});
  }
  return [...rows.values()];
}

// Batch identical opaque parts (notably the perforated chassis). Instance
// IDs still resolve to real objects when a person points at a server.
function batchParts(art,targets){
  art.updateMatrixWorld(true);
  const buckets=new Map();
  art.traverse(m=>{
    if(!m.isMesh||m.material.transparent||m.material.map)return;
    const key=m.geometry.id+"/"+m.material.id;
    if(!buckets.has(key))buckets.set(key,[]);
    buckets.get(key).push(m);
  });
  for(const materials of buckets.values()){
    if(materials.length<3)continue;
    const {geometry,material}=materials[0];
    const batch=new T.InstancedMesh(geometry,material,materials.length);
    batch.userData.nodes=materials.map(m=>m.userData.node);
    materials.forEach((m,i)=>{batch.setMatrixAt(i,m.matrixWorld);m.removeFromParent()});
    batch.instanceMatrix.needsUpdate=true;
    art.add(batch);
  }
  art.traverse(m=>{
    if(m.userData.node!=null||m.userData.nodes?.some(n=>n!=null))targets.push(m);
  });
}

function retire(root){
  const owned=new Set();
  root.traverse(m=>{
    if(m.geometry)owned.add(m.geometry);
    if(m.isInstancedMesh)owned.add(m);
    if(m.material?.map)owned.add(m.material.map);
    if(m.material)owned.add(m.material);
  });
  for(const r of owned)r.dispose();
  root.clear();
}

function cable(a,b,lane,deployed){
  const same=Math.abs(a.y-b.y)<.2;
  if(deployed&&!same){
    // Route alongside a column. A shared service branches to each device.
    const side=Math.abs(a.x-b.x)<.05?(Math.abs(a.y-b.y)>5?-1:1):Math.sign(b.x-a.x);
    const start=a.clone().add(point(.85*side,-.18,-.3));
    const end=b.clone().add(point(.67*side,.88,-.28));
    const bend=point((.74+.14*lane)*side,0,-.3);
    return new T.CubicBezierCurve3(start,start.clone().lerp(end,.18).add(bend),
      end.clone().lerp(start,.18).add(bend),end);
  }
  const start=a.clone().add(point(0,.39,-.27)),end=b.clone().add(point(0,.41,-.27));
  if(a.equals(b)){
    return new T.CubicBezierCurve3(start,start.clone().add(point(2.4,1.1,-.2)),
      end.clone().add(point(.7,2.4,-.23)),end);
  }
  const bend=same?point(0,1.73+.4*lane,-.68):point((a.x-b.x)*.115+lane*.64,.22,-.92);
  const c1=start.clone().lerp(end,.35).add(bend);
  const c2=end.clone().lerp(start,.32).add(bend);
  if(!same&&Math.abs(a.x-b.x)<.65){
    c1.x+=1.38+lane*.23;c2.x+=1.38+lane*.23;
  }
  return new T.CubicBezierCurve3(start,c1,c2,end);
}

export function createSpace(parent,tags,cb,onLost){
  const canvas=document.createElement("canvas");
  const gl=canvas.getContext("webgl2",{alpha:true,antialias:true});
  if(!gl)return null;
  const renderer=new T.WebGLRenderer({canvas,context:gl,alpha:true,antialias:true});
  renderer.setPixelRatio(pixelRatio(parent.clientWidth,parent.clientHeight));
  canvas.tabIndex=0;
  canvas.setAttribute("aria-label","三维关系图，方向键旋转，加减键缩放，Home 复位");
  parent.prepend(canvas);
  const scene=new T.Scene(),camera=new T.PerspectiveCamera(32,1,.1,1800);
  const key=new T.DirectionalLight(0xfff0de,2.35),fill=new T.DirectionalLight(0xe4efff,1.28);
  key.position.set(-5,9,5);fill.position.set(6,5,-4);
  const art=new T.Group();
  scene.add(new T.HemisphereLight(0xfffdf7,0xdac6b5,1.8),key,fill,art);
  const labels=[],targets=[],lines=[],bodies=[],caster=new T.Raycaster(),corners=[];
  let mapping,source,pinch,reflow;
  const fingers=new Map();
  function fingerSpan(){
    const [a,b]=[...fingers.values()];
    return Math.hypot(a.x-b.x,a.y-b.y)||1;
  }
  let pose=initial(),origin,drag,frame,selected,hovered,callback,disposed,inspecting;
  const schedule=()=>{if(!frame)frame=requestAnimationFrame(()=>{frame=null;draw()})};

  function label(css,text,p,priority,fn){
    const e=document.createElement(fn?"button":"span");
    e.className=css;e.textContent=text;e.title=text;
    if(fn)e.onclick=fn;
    tags.append(e);
    labels.push({e,p,priority});
    return e;
  }
  function highlight(id,object=null){
    if(id===hovered&&object===inspecting)return;
    hovered=id;inspecting=object;
    const map=callback?.hosts?.byNode,owners=map?.get(object);
    if(map)for(const {e} of labels){
      if(!e.dataset.object)continue;
      const same=owners?.some(h=>map.get(Number(e.dataset.object))?.includes(h));
      e.classList.toggle("same-device",!!same);
      e.classList.toggle("dim-device",!!owners&&!same);
    }
    for(const l of lines){
      const on=l.id===id,host=owners?.some(h=>h.id===l.host);
      l.material.color.setHex(on?0xe85a09:host?0x317a70:l.color);
      l.material.opacity=on||host?1:owners?.07:id!=null?Math.min(.23,l.opacity):l.opacity;
      l.label?.classList.toggle("hot",on);
    }
    schedule();
  }
  function mark(id){
    cb.mark(id);
    if(callback?.hosts&&(id!=null||inspecting!=null))highlight(null,id);
  }
  function build(state,options){
    const stack=!!options.columns;
    if(stack!==!!callback?.columns)pose=initial(stack);
    callback={...options,query:!!state.query};
    mapping?.dispose();mapping=null;source=null;
    retire(art);labels.length=targets.length=lines.length=bodies.length=corners.length=0;tags.replaceChildren();
    hovered=inspecting=null;selected=state.selected.id;
    const ranks=arrange(options.groups,options.hidden),centers=new Map();
    const hosts=options.hosts;
    const compact=!stack&&hosts&&parent.clientWidth<480;
    reflow=hosts&&!stack?()=>{if((parent.clientWidth<480)!==compact)build(state,options)}:null;
    const tone=h=>stack?0x82909a:tones[hosts.devices.indexOf(h)%tones.length];
    const selectedHost=stack?hosts.byNode.get(selected):null;
    canvas.dataset.aligned=String(!!hosts);
    const {shelf,model,baseplate}=workshop();
    const query=state.query,activeIds=new Set(query?.path?.docs.map(d=>d.fact.id));
    const bright=new Set(query?.path?.ids);
    const include=(x,y,z)=>corners.push(point(x,y,z));
    // A layer is an XZ footprint. Small ranks describe a zigzag in depth,
    // bigger ones occupy two or more rows. This is presentation only.
    function slots(count,r){
      if(count===1)return [[0,(r%2?-.75:.3)]];
      if(count===2)return [[-2.5,1.08],[2.5,-1.08]];
      if(count===3)return [[-3.66,1.32],[-.91,-1.74],[3.15,.76]];
      if(count===4)return [[-3.76,1.48],[-2.18,-1.76],[2.14,1.78],[3.87,-1.53]];
      const cols=Math.ceil(Math.sqrt(count*1.34)),rows=Math.ceil(count/cols);
      return Array.from({length:count},(_,i)=>{
        const row=Math.floor(i/cols),n=Math.min(cols,count-row*cols);
        return [(i%cols-(n-1)/2)*3.23+.56*(row%2-.5),(row-(rows-1)/2)*3.16];
      });
    }
    function freeShelves(rank,r){
      const layouts=rank.map(g=>{
        const coords=slots(g.nodes.length,r);
        const xs=coords.map(p=>p[0]),zs=coords.map(p=>p[1]);
        const x1=Math.min(...xs),x2=Math.max(...xs),z1=Math.min(...zs),z2=Math.max(...zs);
        return {coords,w:x2-x1+3.2,d:z2-z1+2.95,cx:(x1+x2)*.5,cz:(z1+z2)*.5};
      });
      let offset=-(layouts.reduce((v,l)=>v+l.w,0)+.74*(rank.length-1))*.5;
      return rank.map((g,i)=>{
        const {coords,w,d,cx,cz}=layouts[i];
        const x0=offset+w*.5,z0=rank.length>1?(i%2?-.81:.81):cz;
        offset+=w+.74;
        return {g,nodes:g.nodes,x:x0,z:z0,width:w,depth:d,coords:coords.map(([x,z])=>[x-cx,z-cz])};
      });
    }
    const rows=stack?stackShelves(state.plan,options.columns):hosts?deviceShelves(ranks,hosts):ranks.map(freeShelves);
    const turn=stack?0:compact?.49:hosts?.34:0,c=Math.cos(turn),s=Math.sin(turn);
    const place=(x,y,z)=>point(x*c+z*s,y,z*c-x*s);
    rows.forEach((row,r)=>{
      const y=r*options.spacing*(stack?1:compact?1.98:hosts?1.21:1.12);
      const named=new Set();
      if(stack){
        const g=state.plan.levels[r];
        const rail=label("floor-title",g.name,point(0,y+.46,0),-1);
        rail.prepend(el("small","","L"+(g.depth+1)));
        rail.dataset.level=g.id;
        labels.at(-1).rail=true;
      }
      row.sort((a,b)=>a.x-b.x);
      row.forEach(({g,nodes,owners,x:x0,z:z0,width:w,depth:d,coords})=>{
        const plane=new T.Group();
        plane.rotation.y=turn;
        plane.position.copy(place(x0,y-.28,z0));
        art.add(plane);
        if(stack){
          const active=owners?.some(h=>selectedHost?.includes(h));
          shelf(plane,0,0,w,d,[active?0xcf6426:0x86939e]);
        }else shelf(plane,0,0,w,d,owners?.map(tone));
        for(const a of [-1,1])for(const b of [-1,1])corners.push(place(x0+a*w/2,y-.46,z0+b*d/2));
        if(!stack&&options.labels&&!named.has(g)){
          named.add(g);
          const e=label("shelf",g.name,place(x0-w*.5+(hosts?-.65:.3),y-.36,z0+d*.5),3);
          e.dataset.level=g.id||"";
        }
        nodes.forEach((node,j)=>{
          const {x,z}=place(x0+coords[j][0],y,z0+coords[j][1]);
          const base=new T.Group();
          base.position.set(x,y,z);
          base.rotation.y=stack?-.34:turn*.65;
          const height=node.class.entity==="project"?1.6:1.1;
          bodies.push([point(x,y+height/2,z),point(x+.98,y+height/2,z),point(x,y+height,z)]);
          art.add(base);
          const focus=node.id===selected;
          base.scale.setScalar(stack?(r===0?1.34:1.13):node.class==="group"?1.1:1.04);
          baseplate(base,focus);
          model(base,node,focus,stack?g.id:null);
          for(const side of [-1,1])include(x+side*1.14,y+(node.class.entity==="project"?1.77:1.39),z-.57);
          base.traverse(m=>{if(m.isMesh&&!m.userData.shadow)m.userData.node=node.id});
          if(!centers.has(node.id))centers.set(node.id,[]);
          centers.get(node.id).push(base.position.clone());
          if(options.labels||focus){
            const name=node.name+(state.scene.folded.includes(node.id)?"  +":"");
            const device=node.class.entity==="device";
            const located=!stack&&owners?.length&&!device;
            const anchor=stack?point(x,y-.58,z+1.32):point(x+.51,y-(compact?.86:hosts?.49:.32),z+.87);
            const pick=()=>cb.pick(node);
            const tag=label("tag",located?"":name,anchor,focus?0:1,located?null:pick);
            const target=located?button(name,null,pick,"resource-name"):tag;
            if(located)tag.append(target);
            tag.setAttribute("aria-current",String(focus));
            target.setAttribute("aria-label","定位"+node.name);
            Object.assign(tag.dataset,{object:node.id,x,y,z,level:g.id||""});
            if(stack&&owners?.length){
              tag.dataset.hosts=owners.map(h=>h.id).join(",");
              tag.classList.toggle("machine",device);
              tag.classList.toggle("chosen-column",!!owners.some(h=>selectedHost?.includes(h)));
              if(!device)tag.setAttribute("aria-description","位于"+owners[0].name);
            }else if(owners?.length){
              const location=el("span","host-names");
              for(const h of owners){
                const doc=hosts.evidence.get(node.id)?.get(h.id);
                const text=doc?button(h.name,null,()=>cb.proof(doc)):el("span","");
                if(doc){
                  text.setAttribute("aria-label","核对连线 "+describe(state.nodes,doc.fact));
                  text.title="查看依据 · "+describe(state.nodes,doc.fact);
                  text.dataset.edge=doc.fact.id;
                  text.onpointerenter=text.onfocus=()=>mark(h.id);
                  text.onpointerleave=text.onblur=()=>mark(node.id);
                }
                text.style.setProperty("--host","#"+tone(h).toString(16).padStart(6,"0"));
                location.append(text);
              }
              tag.dataset.hosts=owners.map(h=>h.id).join(",");
              if(owners.length>1)tag.classList.add("shared");
              if(owners.length>2)location.classList.add("many");
              if(device){tag.classList.add("machine");tag.prepend(location)}
              else{
                const hint=verb("hosted_on")+" "+owners.map(h=>h.name).join("、");
                tag.title=name+" · "+hint;target.setAttribute("aria-description",hint);
                tag.append(location);
              }
            }
            tag.classList.toggle("linked",bright.has(node.id));
            tag.onpointerenter=target.onfocus=()=>mark(node.id);
            tag.onpointerleave=tag.onfocusout=()=>mark(null);
          }
        });
      });
    });
    batchParts(art,targets);
    if(options.dock&&centers.has(selected)){
      source=centers.get(selected)[0].clone().add(point(.21,-.05,1));
      mapping=mountMapping(parent,state,cb,options.dock);
    }
    const paired=new Map();
    const top=new Set(options.columns?.flatMap(c=>c.top.map(n=>n.id)));
    const priority=doc=>query?activeIds.has(doc.fact.id):doc.fact.source===selected||doc.fact.target===selected;
    function drawEdge(doc){
      const edge=doc.fact;
      if(!centers.has(edge.source)||!centers.has(edge.target))return;
      if(stack&&edge.kind!=="hosted_on"&&(edge.source!==state.plan.project.id||!top.has(edge.target)))return;
      // Use the nearest pair of visible placements. A second placement must
      // not duplicate the relationship or imply another registered device.
      let from,to,dist=Infinity;
      for(const a of centers.get(edge.source))for(const b of centers.get(edge.target)){
        const d=a.distanceToSquared(b);
        if(d<dist){dist=d;from=a;to=b}
      }
      const key=[edge.source,edge.target].sort().join("/");
      const lane=paired.get(key)||0;paired.set(key,lane+1);
      const active=stack?edge.source===selected&&selected!==state.plan.project.id||
        selectedHost?.some(h=>h.id===edge.target||hosts.byNode.get(edge.target)?.includes(h)):priority(doc);
      if(options.only&&!active||lines.length>=options.limit)return;
      const deployed=hosts&&edge.kind==="hosted_on"&&hosts.byNode.get(edge.source)?.some(h=>h.id===edge.target);
      let curve;
      if(stack){
        const start=from.clone().add(point(0,-.26,-.76));
        const end=to.clone().add(point(0,.96,-.76));
        // Put host links behind their own column and keep the project fan
        // above the highest programs. No derived app-to-program edges.
        if(deployed){
          const side=from.y-to.y>options.spacing*1.5?1.55:0;
          curve=new T.CubicBezierCurve3(start,start.clone().add(point(side*1.35,-1,0)),
            end.clone().add(point(side*1.35,1,0)),end);
        }else{
          curve=new T.CubicBezierCurve3(start,point(start.x,start.y-1.6,start.z),
            point(end.x,start.y-.25,end.z),end);
        }
      }else curve=cable(from,to,lane,deployed);
      const color=active?0xe96717:stack?0x8493a0:query?0x9d958b:0x708881;
      const opacity=stack?(active?1:deployed?.88:.62):hosts?(deployed||options.only?1:active?.55:.13):active?1:query?.51:.71;
      const material=new T.MeshBasicMaterial({color,transparent:true,opacity,depthWrite:false});
      const radius=stack?(active?.038:.025):hosts&&!deployed?(active?.022:.015):active?.036:.022;
      const line=new T.Mesh(new T.TubeGeometry(curve,36,radius,7,false),material);
      line.renderOrder=active?3:2;
      const arrow=new T.Mesh(new T.ConeGeometry(active?.108:.087,active?.255:.218,12),material);
      const t=from.y===to.y?.57:from.y>to.y?.60:.53;
      arrow.position.copy(curve.getPoint(t));
      arrow.quaternion.setFromUnitVectors(point(0,1,0),curve.getTangent(t).normalize());
      arrow.renderOrder=line.renderOrder;
      art.add(line,arrow);
      const points=curve.getPoints(42);
      corners.push(...points.filter((_,i)=>i%6===0));
      const open=()=>cb.proof(doc);
      const tooltip=describe(state.nodes,edge);
      const item={id:edge.id,open,points,color,opacity,material,tooltip,host:deployed?edge.target:null};
      if(options.labels&&(!hosts||options.only&&!deployed||edge.count)&&(active||ranks.length<3||edge.count)){
        const name=edge.count?verb(edge.kind)+" × "+edge.count:verb(edge.kind);
        const e=label("verb"+(active?" active":""),name,curve.getPoint(t>.55?.405:.66),active?2:4,open);
        e.title=tooltip;e.dataset.edge=edge.id;
        e.setAttribute("aria-label","核对连线 "+tooltip);
        cb.hover(e,edge.id);item.label=e;
        labels.at(-1).alternatives=[.31,.71,.46,.22,.78].map(u=>curve.getPoint(u));
      }
      lines.push(item);
    }
    const edges=state.scene.view.facts.filter(d=>d.fact.type==="link"&&centers.has(d.fact.source)&&centers.has(d.fact.target));
    state.scene.bundles.forEach((b,i)=>{
      if(centers.has(b.source)&&centers.has(b.target))edges.push({fact:{...b,id:"bundle-"+i}});
    });
    edges.sort((a,b)=>Number(priority(b))-Number(priority(a)));
    edges.forEach(drawEdge);
    canvas.dataset.capped=String(!stack&&edges.filter(d=>!options.only||priority(d)).length>lines.length);
    // One joint label for all parties. Do not convert a condition into
    // pairwise assertions. Draw it only when every party is in view.
    let paths=lines.length;
    for(const doc of state.scene.view.facts){
      const f=doc.fact;
      if(f.type!=="agreement"||options.only&&!f.parties.some(p=>p.object===selected)||!f.parties.every(p=>centers.has(p.object)))continue;
      if(paths+f.parties.length>options.limit){
        canvas.dataset.capped="true";continue;
      }
      paths+=f.parties.length;
      const locs=f.parties.map(p=>centers.get(p.object)[0]);
      const joint=locs.reduce((p,x)=>p.add(x),point()).divideScalar(locs.length).add(point(.3,1.56,0));
      corners.push(joint);
      const pin=label("joint",f.meaning,joint,1,()=>cb.proof(doc));
      pin.title=f.condition||f.meaning;
      const paint=new T.LineDashedMaterial({color:0x735d92,dashSize:.14,gapSize:.085});
      for(const p of locs){
        const thread=new T.Line(new T.BufferGeometry().setFromPoints([joint,p]),paint);
        thread.computeLineDistances();art.add(thread);
      }
    }
    labels.sort((a,b)=>a.priority-b.priority);
    origin=corners.length?new T.Box3().setFromPoints(corners).getCenter(point()):null;
    draw();
    return canvas.dataset.capped==="true";
  }

  let measuredWidth,measuredHeight;
  function draw(){
    const w=parent.clientWidth,h=parent.clientHeight;
    if(!w||!h||disposed)return;
    const dpi=pixelRatio(w,h);
    if(renderer.getPixelRatio()!==dpi)renderer.setPixelRatio(dpi);
    if(canvas.width!==Math.floor(w*dpi)||canvas.height!==Math.floor(h*dpi))renderer.setSize(w,h,false);
    if(!origin){renderer.clear();return}
    const {angle,tilt,scale}=pose;
    const aligned=!!callback.hosts;
    const margin=callback.columns?(w<520?63:105):aligned?(w>=750?244:w>=670?192:0):w>=750?123:0;
    const side=!!mapping&&h<437&&w>445&&matchMedia("(min-width:781px) and (max-height:660px)").matches;
    const rail=side?174:0;
    const foot=mapping&&!side?(h>490?106:73):0;
    const top=callback.query&&!side&&w<820?28:0;
    const back=point(Math.sin(angle)*Math.cos(tilt),Math.sin(tilt),Math.cos(angle)*Math.cos(tilt));
    const right=point(Math.cos(angle),0,-Math.sin(angle)),up=point().crossVectors(back,right);
    const focal=h*.5/Math.tan(camera.fov*Math.PI/360);
    const halfW=Math.max(27,(w-margin-rail-28)*.5),halfH=Math.max(26,(h-(callback.columns?74:44)-foot-top)*.5);
    // Fit the perspective frustum against actual world-space corners, including
    // curves in front of the target, then center the projected footprint.
    let distance=focal/109;
    const diff=point();
    for(const p of corners){
      diff.subVectors(p,origin);
      const near=diff.dot(back);
      distance=Math.max(distance,near+focal*Math.max(Math.abs(diff.dot(right))/halfW,Math.abs(diff.dot(up))/halfH),near+1);
    }
    let x1=Infinity,x2=-Infinity,y1=Infinity,y2=-Infinity;
    for(const p of corners){
      diff.subVectors(p,origin);
      const k=focal/(distance-diff.dot(back));
      const x=k*diff.dot(right),y=-k*diff.dot(up);
      x1=Math.min(x1,x);x2=Math.max(x2,x);y1=Math.min(y1,y);y2=Math.max(y2,y);
    }
    const fit=Math.min(halfW*2/(x2-x1||1),halfH*2/(y2-y1||1),1.34);
    camera.position.copy(origin).addScaledVector(back,distance);
    camera.lookAt(origin);
    camera.zoom=scale*fit;
    const dx=pose.x+margin*(aligned?.5:.41)-rail*.5-(x1+x2)*camera.zoom*.5;
    const dy=pose.y-(callback.columns?12:4)-foot*.5+top*.5-(y1+y2)*camera.zoom*.5;
    camera.setViewOffset(w,h,-dx,-dy,w,h);
    camera.updateMatrixWorld();
    renderer.render(scene,camera);
    Object.assign(canvas.dataset,{camera:"perspective",angle:pose.angle.toFixed(3),scale:pose.scale.toFixed(2),
      links:lines.length,calls:renderer.info.render.calls,triangles:renderer.info.render.triangles,
      geometries:renderer.info.memory.geometries,textures:renderer.info.memory.textures});
    function project(p){
      const pos=p.clone().project(camera);
      return {x:(pos.x+1)*w/2,y:(1-pos.y)*h/2};
    }
    if(mapping)mapping.draw(project(source),side);
    for(const line of lines)line.screen=line.points.map(project);
    const occupied=bodies.map(([c,r,t])=>{
      const {x,y}=project(c);
      return {x,y,a:Math.abs(project(r).x-x)+2,b:Math.abs(project(t).y-y)+4};
    });
    if(w!==measuredWidth||h!==measuredHeight||labels.some(l=>!l.a)){
      // Read text extents once after a rebuild or resize, never per orbit step.
      for(const l of labels)l.e.hidden=false;
      for(const l of labels){l.a=l.e.offsetWidth/2+(aligned&&w<480?1:3);l.b=l.e.offsetHeight/2+2}
      measuredWidth=w;measuredHeight=h;
    }
    const taken=[];
    const panel=document.getElementById("layers");
    if(aligned&&!panel.hidden){
      const rect=panel.getBoundingClientRect(),area=parent.getBoundingClientRect();
      taken.push({x:rect.left-area.left+rect.width/2,y:rect.top-area.top+rect.height/2,
        a:rect.width/2+2,b:rect.height/2+1});
    }
    let verbs=0;
    for(const {e,p,priority,a,b,alternatives,rail} of labels){
      if(rail){
        const {y}=project(p);
        e.hidden=y<b||y>h-b;
        e.style.top=Math.round(y)+"px";
        taken.push({x:a+10,y,a,b});
        continue;
      }
      const avoid=priority>=2;
      if(alternatives&&verbs>=6){e.hidden=true;continue}
      const viable=(r,x,y)=>Math.abs(x-r.x)>=r.a+a||Math.abs(y-r.y)>=r.b+b;
      const choices=avoid?[0]:[0,2*b+1,-2*b-1,4*b+2,-4*b-2];
      const shifts=!avoid&&aligned&&w<520?[0,4,-4,8,-8,12,-12,16,-16]:[0];
      let found;
      for(const anchor of alternatives?[p,...alternatives]:[p]){
        const {x,y}=project(anchor);
        if(x < -a||x>w+a||y < -b||y>h+b)continue;
        const cy=Math.max(b,Math.min(h-b,y));
        vertical:for(const offset of choices)for(const shift of shifts){
          const cx=Math.max(a,Math.min(w-a,x+shift));
          if(cy+offset<b||cy+offset>h-b||!taken.every(r=>viable(r,cx,cy+offset)))continue;
          if(avoid&&!occupied.every(r=>viable(r,cx,cy+offset)))continue;
          found={x:cx,y:cy+offset,a,b};break vertical;
        }
        if(found)break;
      }
      e.hidden=!found;
      if(!found)continue;
      if(alternatives)verbs++;
      taken.push(found);
      e.style.left=Math.round(found.x)+"px";e.style.top=Math.round(found.y)+"px";
    }
  }

  function hit(e){
    const rect=canvas.getBoundingClientRect();
    const x=e.clientX-rect.left,y=e.clientY-rect.top;
    caster.setFromCamera({x:x/rect.width*2-1,y:1-y/rect.height*2},camera);
    const target=caster.intersectObjects(targets,false)[0];
    if(target)return {node:target.object.userData.nodes?.[target.instanceId]??target.object.userData.node};
    // Match the projected cable with a constant hit radius in screen pixels.
    let best=e.pointerType==="touch"?13:7,found;
    for(const l of lines){
      const path=l.screen||[];
      for(let i=1;i<path.length;i++){
        const a=path[i-1],b=path[i],dx=b.x-a.x,dy=b.y-a.y;
        const t=Math.min(1,Math.max(0,((x-a.x)*dx+(y-a.y)*dy)/(dx*dx+dy*dy||1)));
        const d=Math.hypot(x-a.x-t*dx,y-a.y-t*dy);
        if(d<best){best=d;found=l}
      }
    }
    return found;
  }
  function zoom(factor){
    if(factor<1&&pose.scale*factor<.55&&!callback?.query){cb.leaveDetail();return}
    const next=Math.max(.48,Math.min(4,pose.scale*factor));
    pose.x*=next/pose.scale;pose.y*=next/pose.scale;pose.scale=next;schedule();
  }
  function rotate(dx,dy){
    pose.front=false;pose.angle+=dx;pose.tilt=Math.min(1.25,Math.max(.07,pose.tilt+dy));schedule();
    callback?.camera(false);
  }
  function set(camera){
    pose={...camera};callback?.camera(pose.front);schedule();
  }
  function reset(){set(initial(!!callback?.columns))}
  canvas.onpointerdown=e=>{
    if(e.button!==0&&e.button!==1)return;
    canvas.setPointerCapture(e.pointerId);
    fingers.set(e.pointerId,{x:e.clientX,y:e.clientY});
    if(fingers.size>=2){drag=null;pinch=fingerSpan();return}
    drag={x:e.clientX,y:e.clientY,pose:{...pose},pan:e.shiftKey||e.button===1||pose.front&&pose.scale>1,id:e.pointerId};
  };
  canvas.onpointermove=e=>{
    if(fingers.has(e.pointerId))fingers.set(e.pointerId,{x:e.clientX,y:e.clientY});
    if(pinch&&fingers.size===2){
      const next=fingerSpan();zoom(next/pinch);pinch=next;return;
    }
    if(!drag){
      if(e.pointerType==="touch"||!origin)return;
      const target=hit(e);
      canvas.style.cursor=target?"pointer":"grab";
      canvas.title=target?.tooltip||"";
      cb.light(target?.id??null);
      mark(target?.node??null);
      return;
    }
    if(drag.id!==e.pointerId)return;
    const dx=e.clientX-drag.x,dy=e.clientY-drag.y;
    if(Math.hypot(dx,dy)>4)drag.moved=true;
    if(!drag.moved)return;
    canvas.style.cursor="grabbing";
    if(drag.pan){pose.x=drag.pose.x+dx;pose.y=drag.pose.y+dy;schedule()}
    else{
      pose.angle=drag.pose.angle;pose.tilt=drag.pose.tilt;
      rotate(-dx*.008,dy*.006);
    }
  };
  canvas.onpointerleave=()=>{cb.light(null);mark(null)};
  function end(e){
    fingers.delete(e.pointerId);if(fingers.size<2)pinch=null;
    if(drag?.id===e.pointerId)drag=null;
    canvas.style.cursor="grab";
  }
  canvas.onpointerup=e=>{
    const click=drag?.id===e.pointerId&&!drag.moved;
    end(e);
    if(!click||!origin)return;
    const item=hit(e);
    if(item?.node!=null)cb.byId(item.node);else item?.open();
  };
  canvas.onpointercancel=canvas.onlostpointercapture=end;
  canvas.addEventListener("wheel",e=>{e.preventDefault();zoom(Math.exp(-e.deltaY*.0014))},{passive:false});
  canvas.onkeydown=e=>{
    const keys={ArrowLeft:()=>rotate(-.15,0),ArrowRight:()=>rotate(.15,0),ArrowUp:()=>rotate(0,.09),
      ArrowDown:()=>rotate(0,-.09),"+":()=>zoom(1.18),"=":()=>zoom(1.18),"-":()=>zoom(1/1.18),Home:reset};
    if(Object.hasOwn(keys,e.key)){e.preventDefault();keys[e.key]()}
  };
  canvas.addEventListener("webglcontextlost",onLost);
  const size=new ResizeObserver(()=>{if(!disposed&&parent.clientWidth)reflow?.();schedule()});
  size.observe(parent);
  return {build,zoom,reset,highlight,rotate:()=>rotate(Math.PI/4,0),pose:()=>({...pose}),set,
    front:()=>set({...initial(!!callback?.columns),...(!pose.front?{front:true,angle:0,tilt:.148}:{})}),
    dispose(){
      disposed=true;mapping?.dispose();size.disconnect();cancelAnimationFrame(frame);retire(art);
      canvas.removeEventListener("webglcontextlost",onLost);
      renderer.dispose();if(!gl.isContextLost())renderer.forceContextLoss();
      canvas.remove();tags.replaceChildren();
    }};
}
