import {registeredLevels,drawLayers} from "./strata.js";
import {prepareOrbit,projectLayers} from "./orbit.js";
import {el,kind} from "./view.js";
import {arrangeNetwork,prepareLayout} from "./layout.js";

const ink=["#356e6a","#8272a2","#a06d4f","#51769e","#69834d","#967081","#457d86","#85744d"];
const soft=["#846b58","#957b69","#a38a74","#746255","#906f5c","#907767","#a08166","#7c695c","#988573"];
// Draw ordinary edges before cross-cluster edges (2) and the focus (3).
const flatStrokes=[1,2,3],spatialStrokes=[...soft.map((_,i)=>4+i),2,3];
const amber="#d9570c",cream="#fffcf7",tau=Math.PI*2;
const clamp=(x,min,max)=>Math.max(min,Math.min(max,x));
const defaults=()=>({zoom:1,x:0,y:0,angle:.36,tilt:-.29,spatial:false,unfold:0,only:false,separate:false});

function unfoldControl(host,seek){
  const bar=el("div","unfold"),slider=el("input"),steps=el("div","unfold-steps");
  slider.type="range";slider.min=0;slider.max=100;slider.step=1;
  slider.setAttribute("aria-label","球面展开程度");
  slider.onpointerdown=()=>seek(slider.valueAsNumber/100,false);
  slider.oninput=()=>seek(slider.valueAsNumber/100,false);
  const stops=[[0,"完整球体"],[40,"半球剖面"],[100,"分层展开"]];
  for(const [position,title] of stops){
    const b=el("button","",title);
    b.type="button";b.onclick=()=>seek(position/100,true);
    steps.append(b);
  }
  bar.append(slider,steps);host.append(bar);
  let value=-1,pressed;
  return pose=>{
    if(bar.hidden===pose.spatial)bar.hidden=!pose.spatial;
    const next=Math.round(pose.unfold*100);
    if(next===value)return;
    value=next;slider.value=value;
    slider.style.setProperty("--progress",value+"%");
    const stop=stops.findIndex(([at])=>at===value);
    slider.setAttribute("aria-valuetext",stop<0?(value<40?"打开球面 ":"展平球面 ")+value+"%":stops[stop][1]);
    if(stop!==pressed){
      stops.forEach((_,i)=>steps.children[i].setAttribute("aria-pressed",String(stop===i)));
      pressed=stop;
    }
  };
}

// Reuse exactly the visible objects of a projection. Membership is retained
// in the concept view, without drawing entity-to-entity edges there.
export function topology(s,mode){
  if(s.atlas)return s.atlas;
  const view=s.scene.view,concept=mode==="concept";
  const include=n=>mode!=="space"||n.class!=="concept";
  let nodes=view.nodes.filter(include);
  const arcs=[];
  const instances=new Set();
  for(const {fact:f} of view.facts){
    if(f.type!=="link")continue;
    if(concept){
      if(f.kind==="concept_of"){
        if(s.selected.class==="concept"&&s.selected.id!==f.target)continue;
        instances.add(f.source);
      }else if(s.nodes.get(f.source)?.class!=="concept"||s.nodes.get(f.target)?.class!=="concept")continue;
    }else if(mode==="space"&&f.kind==="concept_of")continue;
    arcs.push([f.source,f.target,f.id]);
  }
  if(concept)nodes=nodes.filter(n=>n.class==="concept"||instances.has(n.id));
  if(!concept)s.scene.bundles.forEach((b,i)=>arcs.push([b.source,b.target,"bundle-"+i]));
  const ids=new Set(nodes.map(n=>n.id));
  const layers=s.scene.levels.map(({level,depth})=>({name:level.name,depth,
    objects:nodes.filter(n=>n.layers.includes(level.id)).map(n=>n.id)})).filter(l=>l.objects.length);
  return {nodes,layers,arcs:arcs.filter(([a,b])=>ids.has(a)&&ids.has(b)),truncated:view.truncated};
}

// Put a hard upper bound on pixel buffers even on a high-DPI external monitor.
export const pixelRatio=(w,h)=>Math.min(devicePixelRatio,2,Math.sqrt(4200000/Math.max(1,w*h)));

export function createNetwork(host,page,cb,settings){
  const {nodes,arcs}=page;
  const count=nodes.length,links=arcs.length,positions=new Map(nodes.map((n,i)=>[n.id,i]));
  const ends=new Uint32Array(links*2),degree=new Uint32Array(count);
  const ids=Uint32Array.from(nodes,n=>n.id);
  const projects=Uint8Array.from(nodes,n=>kind(n)==="project"||n.class==="concept");
  arcs.forEach(([a,b],i)=>{
    const s=positions.get(a),t=positions.get(b);
    ends[2*i]=s;ends[2*i+1]=t;degree[s]++;degree[t]++;
  });
  const stack=registeredLevels(page,positions);
  let reserved=[];
  const boundary=new Set(page.boundary?.map(id=>positions.get(id)));
  const input={ids,projects,ends};
  const canvas=el("canvas");
  canvas.tabIndex=0;
  canvas.setAttribute("aria-label","关系点图。方向键移动，立体模式下旋转，加减键缩放，回车查看周围。");
  const pending=el("p","pending-graph","正在排列 "+count+" 个对象…");
  host.replaceChildren(canvas,pending);
  const ctx=canvas.getContext("2d");
  const px=new Float32Array(count),py=new Float32Array(count),radii=new Float32Array(count);
  const visible=new Uint8Array(count),priority=new Uint8Array(count),tone=new Uint8Array(count);
  const arcStyle=new Uint8Array(links),labels=[],colors=[...ink,"#948c83"];
  const ranked=Array.from(ids,(_,i)=>i).sort((a,b)=>degree[b]-degree[a]||ids[a]-ids[b]);
  let pose={...defaults(),...settings},layout,box,motion,lastUnfold,rotated=false;
  const sync=stack?unfoldControl(host,seek):null;
  sync?.(pose);
  let w=0,h=0,unit=1,selected=-1,hover=-1,active=null,frame,drag,pinch,disposed=false;
  let path=[],pathLinks=new Set(),picking=false,draws=0,toLocate,restore;
  let isQuery=false;
  const channels=[],channelOf=new Int32Array(links).fill(-1);
  // Several groups can exchange hundreds of links. Share a middle segment
  // at overview scale but keep both actual endpoints and every relation ID.
  function findChannels(){
    if(links<160)return;
    const pairs=new Map();
    for(let k=0;k<links;k++){
      const a=layout.root[ends[k*2]],b=layout.root[ends[k*2+1]];
      if(a===b||a===layout.loose||b===layout.loose)continue;
      const key=Math.min(a,b)*count+Math.max(a,b);
      if(!pairs.has(key))pairs.set(key,[]);
      pairs.get(key).push(k);
    }
    for(const bundle of pairs.values()){
      if(bundle.length<16)continue;
      const root=layout.root[ends[bundle[0]*2]];
      for(const k of bundle)channelOf[k]=channels.length;
      channels.push({root,bundle});
    }
  }
  function curveCenters(){
    const strength=pose.spatial&&stack||pose.separate||pose.only?0:clamp(2.25-pose.zoom,0,1);
    if(!strength||!channels.length)return 0;
    for(const c of channels){
      let ax=0,ay=0,bx=0,by=0;
      for(const k of c.bundle){
        const i=2*k,rev=layout.root[ends[i]]!==c.root;
        const a=ends[rev?i+1:i],b=ends[rev?i:i+1];
        ax+=px[a];ay+=py[a];bx+=px[b];by+=py[b];
      }
      const n=c.bundle.length;
      c.ax=ax/n;c.ay=ay/n;c.bx=bx/n;c.by=by/n;
    }
    return strength;
  }
  const fingers=new Map();
  const schedule=()=>{if(!frame&&!disposed)frame=requestAnimationFrame(tick)};
  function seek(target,animate){
    if(!pose.spatial||!stack)return;
    hover=-1;
    const delta=target-pose.unfold;
    motion=animate&&delta&&!matchMedia("(prefers-reduced-motion: reduce)").matches?
      {from:pose.unfold,delta,start:performance.now(),duration:320+Math.abs(delta)*1570}:null;
    if(!motion)pose.unfold=target;
    schedule();
  }
  function tick(now){
    frame=null;
    if(motion){
      const t=clamp((now-motion.start)/motion.duration,0,1);
      pose.unfold=motion.from+motion.delta*t*t*(3-2*t);
      if(t===1)motion=null;
      else schedule();
    }
    paint();
    sync?.(pose);
  }
  function center(){
    return [w/2,h/2+(w<600?7:0)];
  }
  function prepare(a){
    if(disposed)return;
    pending.remove();
    layout=a;findChannels();
    const x1=Math.min(...a.x),x2=Math.max(...a.x),y1=Math.min(...a.y),y2=Math.max(...a.y);
    box={x:(x1+x2)/2,y:(y1+y2)/2,w:Math.max(80,x2-x1),h:Math.max(80,y2-y1)};
    if(stack)prepareOrbit(stack,a,box,nodes);
    for(let i=0;i<count;i++)tone[i]=a.root[i]===a.loose?ink.length:a.root[i]%ink.length;
    if(toLocate!=null)locate(toLocate);
    schedule();
  }
  const cancel=prepareLayout(input,prepare,()=>{
    if(disposed)return;
    // Worker policies vary across hosts. Keep navigation usable without a worker.
    canvas.dataset.layout="main";
    prepare(arrangeNetwork(input));
  });
  canvas.dataset.layout??=count>=96&&typeof Worker!=="undefined"?"worker":"main";
  function project(){
    if(pose.spatial&&stack){
      const result=projectLayers(stack,box,pose,w,h,...center(),px,py,radii,visible,degree);
      unit=result.unit;return result.shown;
    }
    const {x,y,z}=layout;
    const portrait=h>w*1.1&&box.w>box.h;
    const bw=portrait?box.h:box.w,bh=portrait?box.w:box.h;
    const spanX=Math.max(70,w-(w>700?114:48)),spanY=Math.max(66,h-(h>420?110:78));
    const scale=Math.min(spanX/bw,spanY/bh,2.8);
    const sx=Math.min(spanX/bw,scale*1.19),sy=Math.min(spanY/bh,scale*1.17);
    unit=scale*pose.zoom;
    const [cx,cy]=center();
    const ct=Math.cos(pose.angle),st=Math.sin(pose.angle);
    const cp=Math.cos(pose.tilt),sp=Math.sin(pose.tilt);
    const distance=Math.max(bw,bh)*1.65;
    const base=clamp(Math.sqrt(w*h/(count||1))*.085,.79,4.1);
    let shown=0;
    for(let i=0;i<count;i++){
      let a=portrait?y[i]-box.y:x[i]-box.x,b=portrait?box.x-x[i]:y[i]-box.y;
      let perspective=1;
      if(pose.spatial){
        const d=z[i]*ct-a*st;
        a=a*ct+z[i]*st;
        perspective=distance/(distance-d*cp-b*sp);
        b=b*cp-d*sp;
      }
      px[i]=cx+unit*pose.x+a*perspective*sx*pose.zoom;
      py[i]=cy+unit*pose.y+b*perspective*sy*pose.zoom;
      const r=base*(.67+Math.min(2,Math.sqrt(degree[i])*.26)+(projects[i]?.6:0));
      radii[i]=clamp(r*Math.pow(perspective,1.7)*Math.sqrt(pose.zoom),.77,15);
      visible[i]=px[i]>-18&&px[i]<w+18&&py[i]>-18&&py[i]<h+18;
      shown+=visible[i];
    }
    return shown;
  }
  function wires(){
    priority.fill(0);
    const spread=curveCenters();
    const layered=pose.spatial&&stack;
    const focus=hover<0||pose.only?selected:hover;
    if(selected>=0)priority[selected]=3;
    if(hover>=0)priority[hover]=4;
    for(const i of path)if(priority[i]<2)priority[i]=2;
    let shown=0;
    for(let k=0;k<links;k++){
      const a=ends[k*2],b=ends[k*2+1];
      const emphasize=active!=null&&!pose.only?arcs[k][2]===active:
        (!isQuery||hover>=0&&!pose.only)&&(focus===a||focus===b);
      const route=pathLinks.has(arcs[k][2]);
      if(emphasize){
        if(!priority[a])priority[a]=1;
        if(!priority[b])priority[b]=1;
      }
      if((pose.only&&!emphasize&&!route)||Math.min(px[a],px[b])>w||Math.max(px[a],px[b])<0||
        Math.min(py[a],py[b])>h||Math.max(py[a],py[b])<0){arcStyle[k]=0;continue}
      arcStyle[k]=route||emphasize?3:layout.root[a]!==layout.root[b]?2:layered?4+tone[a]:1;
      shown++;
    }
    const fade=(active!=null||hover>=0)?(layered?.45:.51):layered?.52:1;
    // Keep the focus stroke last. Within a spatial cluster the connections
    // share its hue, so dense areas don't turn into a grey wash.
    for(const style of layered?spatialStrokes:flatStrokes){
      ctx.beginPath();
      for(let k=0;k<links;k++){
        if(arcStyle[k]!==style)continue;
        const a=ends[k*2],b=ends[k*2+1];
        if(a===b){ctx.moveTo(px[a]+11,py[a]-6);ctx.arc(px[a]+5,py[a]-6,6,0,tau)}
        else if(style===2&&spread&&channelOf[k]>=0){
          const c=channels[channelOf[k]],rev=layout.root[a]!==c.root;
          const i=rev?b:a,j=rev?a:b,midX=(c.ax+c.bx)/2,midY=(c.ay+c.by)/2;
          const s=spread*.98,r=1-s;
          ctx.moveTo(px[i],py[i]);
          ctx.quadraticCurveTo(r*px[i]+s*(c.ax*.84+midX*.16),r*py[i]+s*(c.ay*.84+midY*.16),
            r*(px[i]+px[j])/2+s*midX,r*(py[i]+py[j])/2+s*midY);
          ctx.quadraticCurveTo(r*px[j]+s*(c.bx*.84+midX*.16),r*py[j]+s*(c.by*.84+midY*.16),px[j],py[j]);
        }else {ctx.moveTo(px[a],py[a]);ctx.lineTo(px[b],py[b])}
      }
      ctx.lineWidth=style===3?degree[focus]>240?.85:layered?1.35:1.9:style===2?1.12:clamp(.9*Math.sqrt(pose.zoom),.63,1.3);
      ctx.strokeStyle=style>=4?soft[style-4]:style===3?layered?"#ce814e":"#e66923":layered?"#907767":style===2?"#52787a":"#5f7776";
      const density=clamp(count*3/(links||1),.12,1)*clamp(Math.sqrt(3000/(links||1))*Math.sqrt(pose.zoom),.33,1);
      ctx.globalAlpha=style===3?degree[focus]>240?.23:degree[focus]>70?.48:.94:
        fade*density*(style===2?.49:Math.min(.49,.24+.061*pose.zoom));
      ctx.stroke();
    }
    ctx.globalAlpha=1;
    return shown;
  }
  function tintRegions(){
    const {size}=stack.camera;
    if(pose.only||pose.zoom>2.5||layout.anchors.length>48)return;
    const centers=Array.from(layout.anchors,()=>({x:0,y:0,n:0}));
    for(let i=0;i<count;i++){
      if(!visible[i]||nodes[i].class==="concept")continue;
      const c=centers[layout.root[i]];
      c.x+=px[i];c.y+=py[i];c.n++;
    }
    ctx.globalAlpha=.025+.047*stack.camera.spread;
    centers.forEach(({x,y,n},j)=>{
      if(n<4||layout.loose===j)return;
      const r=Math.max(15,Math.min(.47,1.28*Math.sqrt(n/count))*size);
      const c=soft[j%ink.length],g=ctx.createRadialGradient(x/n,y/n,0,x/n,y/n,r);
      g.addColorStop(0,c);g.addColorStop(1,c+"00");
      ctx.fillStyle=g;ctx.fillRect(x/n-r,y/n-r,r*2,r*2);
    });
    ctx.globalAlpha=1;
  }
  function dots(){
    const circle=(i,r)=>{ctx.moveTo(px[i]+r,py[i]);ctx.arc(px[i],py[i],r,0,tau)};
    const layered=pose.spatial&&stack;
    const palette=layered?soft:colors;
    const shade=layered&&pose.unfold<.9;
    for(let k=0;k<palette.length;k++){
      ctx.beginPath();
      for(let i=0;i<count;i++)if(visible[i]&&!priority[i]&&tone[i]===k&&(!shade||stack.orbit.depth[i]>=0))circle(i,radii[i]);
      ctx.fillStyle=palette[k];
      ctx.globalAlpha=pose.only?.16:hover>=0||active!=null?.48:layered?.91:.86;
      ctx.fill();
      if(shade){
        ctx.beginPath();
        for(let i=0;i<count;i++)if(visible[i]&&!priority[i]&&tone[i]===k&&stack.orbit.depth[i]<0)circle(i,radii[i]);
        ctx.globalAlpha*=.69+.31*stack.camera.spread;ctx.fill();
      }
    }
    ctx.globalAlpha=1;
    if(layered)for(const d of stack.duplicates){
      ctx.beginPath();ctx.arc(d.x,d.y,radii[d.i]+1,0,tau);
      ctx.strokeStyle=priority[d.i]?amber:palette[tone[d.i]];ctx.lineWidth=1.5;ctx.stroke();
    }
    if(layered)for(const i of stack.orbit.concepts){
      if(!visible[i]||priority[i])continue;
      const r=Math.max(4.5,radii[i]+1.6);
      ctx.beginPath();ctx.moveTo(px[i],py[i]-r);ctx.lineTo(px[i]+r,py[i]);
      ctx.lineTo(px[i],py[i]+r);ctx.lineTo(px[i]-r,py[i]);ctx.closePath();
      ctx.fillStyle=cream;ctx.fill();ctx.strokeStyle="#8b4926";ctx.lineWidth=1.5;ctx.stroke();
    }
    for(const i of boundary){
      if(!visible[i])continue;
      ctx.beginPath();circle(i,radii[i]+2.1);ctx.strokeStyle="#45413f";ctx.lineWidth=1;ctx.stroke();
    }
    for(const level of [1,2,3,4]){
      ctx.beginPath();
      for(let i=0;i<count;i++){
        if(priority[i]!==level||!visible[i])continue;
        const r=Math.max(radii[i]+1,level>=3?7:3.7);
        if(level>=3){
          ctx.beginPath();circle(i,r+7);ctx.fillStyle="#e96c1b21";ctx.fill();
          ctx.beginPath();circle(i,r+4);ctx.lineWidth=1.6;ctx.strokeStyle=amber;ctx.stroke();
          ctx.beginPath();
        }
        circle(i,r);
      }
      ctx.fillStyle=level>=3?amber:"#ec772c";ctx.fill();
      ctx.strokeStyle=cream;ctx.lineWidth=level>=3?2.4:1.1;ctx.stroke();
    }
  }
  function names(){
    labels.length=0;
    const seen=new Set();
    const compact=w<580;
    const globe=pose.spatial&&stack&&!pose.only&&pose.zoom<1.4&&pose.unfold<.75;
    const max=globe?(compact?3:pose.unfold>.15?4:10):Math.min(54,Math.max(6,Math.round(w*h/26500)));
    function tag(i,level){
      if(!visible[i]||seen.has(i)||labels.length>=max)return;
      seen.add(i);
      const chosen=level===3,hub=level>=2;
      const font=compact?11:chosen?14:hub?13:12;
      ctx.font=(hub?"600 ":"500 ")+font+"px -apple-system, BlinkMacSystemFont, 'PingFang SC', sans-serif";
      const name=nodes[i].name,text=name.length>14?name.slice(0,13)+"…":name;
      const width=Math.ceil(ctx.measureText(text).width)+(chosen?22:hub?17:11),height=font+(chosen?13:hub?10:7);
      const gap=Math.max(radii[i]+4,chosen?15:7);
      const x=px[i],y=py[i];
      let rect;
      for(const [dx,dy] of (globe?[[0,-1],[0,1],[1,0],[-1,0]]:[[0,1],[0,-1],[1,0],[-1,0]])){
        const a=Math.round(x+dx*(gap+width/2)-width/2),b=Math.round(y+dy*(gap+height/2)-height/2);
        if(a<3||b<3||a+width>w-3||b+height>h-3)continue;
        if(reserved.some(r=>r.x<a+width+3&&r.x+r.w+3>a&&r.y<b+height+3&&r.y+r.h+3>b))continue;
        if(labels.some(r=>r.x<a+width+5&&r.x+r.w+5>a&&r.y<b+height+5&&r.y+r.h+5>b))continue;
        if(!chosen&&[selected,hover].some(j=>px[j]>a-11&&px[j]<a+width+11&&py[j]>b-11&&py[j]<b+height+11))continue;
        rect={x:a,y:b,w:width,h:height,i};break;
      }
      if(!rect)return;
      labels.push(rect);
      const {x:a,y:b}=rect;
      ctx.beginPath();ctx.roundRect(a+.5,b+.5,width,height,chosen?8:6);
      ctx.fillStyle=chosen?"#b8470c":hub?"#fffdfaf5":"#fffdfae6";ctx.fill();
      if(hub&&!chosen&&!globe){ctx.lineWidth=1;ctx.strokeStyle="#ded7cf";ctx.stroke()}
      ctx.fillStyle=chosen?"white":priority[i]?"#b34a10":hub?"#383531":"#555350";
      ctx.textAlign="center";ctx.textBaseline="middle";
      ctx.fillText(text,a+width/2,b+height/2+1);
    }
    tag(hover,3);tag(selected,3);
    for(const i of path)tag(i,2);
    if(globe&&count<32)for(const i of ranked)if(nodes[i].class.entity==="device")tag(i,2);
    if(pose.spatial&&stack&&degree[selected]<12){
      for(const i of ranked)if(priority[i]&&(projects[i]||!globe&&w>=580))tag(i,1);
    }
    if(!pose.only&&pose.spatial&&stack&&w>590){
      let concepts=0;
      for(const i of ranked)if(nodes[i].class==="concept"){tag(i,2);if(++concepts>=3)break}
    }
    if(globe&&!compact&&pose.unfold<.23&&stack.camera.size*2+165<w){
      const {ox,oy,size}=stack.camera;
      ctx.save();
      ctx.font="540 13px -apple-system, BlinkMacSystemFont, 'PingFang SC', sans-serif";
      ctx.textAlign="left";ctx.textBaseline="middle";
      ctx.globalAlpha=clamp((.23-pose.unfold)/.13,0,1);
      for(const side of [-1,1]){
        const list=[...layout.anchors].filter(i=>projects[i]&&nodes[i].class!=="concept"&&
          !seen.has(i)&&visible[i]&&(px[i]-ox)*side>0)
          .sort((i,j)=>(px[j]-px[i])*side).slice(0,3).sort((i,j)=>py[i]-py[j]);
        list.forEach((i,order)=>{
          const y=oy+size*(order-(list.length-1)/2)*.61;
          const name=nodes[i].name,text=name.length>9?name.slice(0,8)+"…":name;
          const width=ctx.measureText(text).width+22;
          const start=ox+side*(size+Math.min(48,w*.043)),x=side===1?start:start-width;
          if(x<4||x+width>w-4||y<17||y>h-17||
            [...reserved,...labels].some(r=>r.x<x+width&&r.x+r.w>x&&r.y<y+14&&r.y+r.h>y-14))return;
          const bend=ox+side*(Math.sqrt(size*size-(y-oy)**2)+11);
          ctx.beginPath();ctx.moveTo(start,y);ctx.lineTo(bend,y);ctx.lineTo(px[i],py[i]);
          ctx.strokeStyle=soft[tone[i]]+"77";ctx.lineWidth=.9;ctx.stroke();
          ctx.beginPath();ctx.arc(px[i],py[i],radii[i]+2,0,tau);ctx.strokeStyle=soft[tone[i]];ctx.stroke();
          ctx.beginPath();ctx.arc(x+9,y,3,0,tau);ctx.fillStyle=soft[tone[i]];ctx.fill();
          ctx.fillStyle="#394341";ctx.fillText(text,x+18,y+.5);
          labels.push({i,x,y:y-13,w:width,h:26});seen.add(i);
        });
      }
      ctx.restore();
    }
    if(!pose.only&&(!globe||count<32))for(const i of layout.anchors){
      if(pose.spatial&&stack&&pose.zoom<1.68&&(!projects[i]||labels.length>12))continue;
      if(layout.root[i]!==layout.loose&&(!compact||labels.length<5))tag(i,2);
    }
    if(hover>=0||pose.zoom>1.34||count<45||pose.only){
      for(const i of ranked)if(priority[i])tag(i,1);
    }
    if(!pose.only&&(count<32||pose.zoom>1.37)){
      const minDegree=pose.zoom>2.15||count<32?0:5;
      for(const i of ranked){
        if(degree[i]<minDegree||labels.length>=max)break;
        tag(i,0);
      }
    }
  }
  function paint(){
    if(!layout||disposed)return;
    const resized=pose.width!==canvas.clientWidth||pose.height!==canvas.clientHeight;
    w=canvas.clientWidth;h=canvas.clientHeight;pose.width=w;pose.height=h;
    if(!w||!h)return;
    const res=pixelRatio(w,h);
    if(canvas.width!==Math.floor(w*res)||canvas.height!==Math.floor(h*res)){
      canvas.width=Math.floor(w*res);canvas.height=Math.floor(h*res);
    }
    ctx.setTransform(res,0,0,res,0,0);ctx.clearRect(0,0,w,h);
    const changing=draws&&pose.unfold!==lastUnfold;
    const follow=changing&&!pose.only&&!resized&&pose.zoom>1.02&&visible[selected];
    const oldX=px[selected],oldY=py[selected];
    let shown=project();
    if(follow){
      // At detail scale keep the selected object under the same screen point.
      pose.x+=(oldX-px[selected])/unit;pose.y+=(oldY-py[selected])/unit;
      shown=project();
    }else if((!draws||resized||changing||rotated&&pose.only)&&selected>=0){
      if(pose.only){focusDirect(true);shown=project()}
      else if(!visible[selected]){
        // A saved camera offset cannot be replayed verbatim across portrait
        // and landscape layouts. Keep the selected object within the viewport.
        pose.zoom=1;pose.x=pose.y=0;shown=project();
      }
    }
    lastUnfold=pose.unfold;rotated=false;
    const layered=pose.spatial&&stack;
    reserved=[];
    const badge=document.getElementById("scope");
    if(badge.offsetWidth)reserved.push({x:badge.offsetLeft,y:badge.offsetTop,w:badge.offsetWidth,h:badge.offsetHeight});
    if(layered){
      drawLayers(ctx,stack,w,h,pose.zoom,reserved);
      tintRegions();
    }
    const drawn=wires();
    dots();names();
    Object.assign(canvas.dataset,{nodes:count,edges:links,visible:shown,drawn,labels:labels.length,
      draws:++draws,zoom:pose.zoom.toFixed(2),selected:ids[selected]??"",
      x:Math.round(px[selected]),y:Math.round(py[selected]),spatial:pose.spatial,
      unfold:layered?Math.round(pose.unfold*100):""});
    canvas.dataset.channels=String(channels.length);
    const levels=layered?stack.rows.length:0;
    canvas.dataset.levels=String(levels);
    cb.change(pose,layered?0:channels.length,levels,drawn);
  }
  function hit(x,y,limit){
    if(pose.spatial&&stack){
      const ghost=stack.duplicates.find(d=>Math.hypot(d.x-x,d.y-y)<Math.max(4,radii[d.i]+2));
      if(ghost)return ghost.i;
    }
    const label=labels.find(r=>x>=r.x&&x<=r.x+r.w&&y>=r.y&&y<=r.y+r.h);
    if(label)return label.i;
    let found=-1,best=Infinity;
    for(let i=0;i<count;i++){
      if(!visible[i])continue;
      const d=Math.hypot(x-px[i],y-py[i]);
      if(d<best&&d<=Math.max(radii[i]+3,limit)){best=d;found=i}
    }
    return found;
  }
  function locate(id){
    const i=positions.get(id);
    if(i==null)return;
    if(!layout){toLocate=id;return}
    toLocate=null;
    if(!w||!h){w=host.clientWidth;h=host.clientHeight}
    project();
    const [cx,cy]=center();
    pose.x+=(cx-px[i])/unit;pose.y+=(cy-py[i])/unit;
    pose.zoom=clamp(pose.zoom,1.6,3);schedule();
  }
  function focusDirect(projected=false){
    if(!layout||!w)return;
    if(!projected)project();
    const keep=new Set(path.length?path:[selected]);
    if(!isQuery){
      for(let k=0;k<links;k++){
        const a=ends[2*k],b=ends[2*k+1];
        if(a===selected)keep.add(b);
        if(b===selected)keep.add(a);
      }
    }
    keep.delete(-1);
    if(!keep.size)return;
    const anchors=[...keep],xs=anchors.map(i=>px[i]),ys=anchors.map(i=>py[i]);
    const x1=Math.min(...xs),x2=Math.max(...xs),y1=Math.min(...ys),y2=Math.max(...ys);
    const [cx,cy]=center();
    pose.x+=(cx-(x1+x2)/2)/unit;pose.y+=(cy-(y1+y2)/2)/unit;
    pose.zoom=clamp(pose.zoom*Math.min(w*.67/(x2-x1||1),h*.64/(y2-y1||1)),.52,12);
  }
  function open(i){
    if(i<0||picking)return;
    picking=true;
    cb.enter(nodes[i]);
    setTimeout(()=>picking=false,440);
  }
  function zoom(factor,x,y){
    if(!layout||!w)return;
    const [cx,cy]=center();
    const centered=x==null;
    if(centered){
      x=visible[selected]?px[selected]:cx;
      y=visible[selected]?py[selected]:cy;
    }
    const next=clamp(pose.zoom*factor,.42,15);
    if(factor>1&&next>=5.5){
      const target=centered&&visible[selected]?selected:hit(x,y,34);
      if(target>=0){open(target);return}
    }
    const lock=centered&&visible[selected]&&factor>1?.42:1;
    pose.x+=(x-cx)*(pose.zoom/next*lock-1)/unit;
    pose.y+=(y-cy)*(pose.zoom/next*lock-1)/unit;
    if(centered&&factor<1&&next<=1.01){pose.x=0;pose.y=0}
    pose.zoom=next;hover=-1;schedule();
  }
  function turn(dx,dy){
    if(pose.spatial){
      rotated=true;
      pose.angle+=dx*.007;pose.tilt=clamp(pose.tilt-dy*.007,stack?-.535:-1.42,stack?.71:1.42);
    }else {pose.x+=dx/unit;pose.y+=dy/unit}
    schedule();
  }
  function point(e){
    const box=canvas.getBoundingClientRect();
    return {x:e.clientX-box.left,y:e.clientY-box.top};
  }
  function span(){
    const [a,b]=[...fingers.values()];
    return {d:Math.hypot(a.x-b.x,a.y-b.y)||1,x:(a.x+b.x)/2,y:(a.y+b.y)/2};
  }
  canvas.onpointerdown=e=>{
    if(e.button!==0&&e.button!==1)return;
    const pt=point(e);
    fingers.set(e.pointerId,pt);canvas.setPointerCapture(e.pointerId);
    if(fingers.size===1)drag={...pt,id:e.pointerId,pan:e.shiftKey||e.button===1};
    if(fingers.size===2){drag=null;pinch=span()}
    hover=-1;cb.mark(null);
  };
  canvas.onpointermove=e=>{
    const pt=point(e);
    if(fingers.has(e.pointerId))fingers.set(e.pointerId,pt);
    if(fingers.size===2&&pinch){
      const next=span();
      zoom(next.d/pinch.d,next.x,next.y);pinch=next;return;
    }
    if(!drag){
      if(e.pointerType==="touch")return;
      const i=hit(pt.x,pt.y,7);
      if(i!==hover){
        hover=i;canvas.style.cursor=i<0?"grab":"pointer";
        canvas.title=i<0?"":nodes[i].name+" · 双击查看周围";
        cb.mark(nodes[i]?.id??null);schedule();
      }
      return;
    }
    if(drag.id!==e.pointerId)return;
    const dx=pt.x-drag.x,dy=pt.y-drag.y;
    if(!drag.moved&&Math.hypot(dx,dy)<4)return;
    drag.moved=true;drag.x=pt.x;drag.y=pt.y;canvas.style.cursor="grabbing";
    if(drag.pan){pose.x+=dx/unit;pose.y+=dy/unit;schedule()}
    else turn(dx,dy);
  };
  function end(e){
    fingers.delete(e.pointerId);if(fingers.size<2)pinch=null;
    if(drag?.id===e.pointerId)drag=null;
    canvas.style.cursor="grab";
  }
  canvas.onpointerup=e=>{
    const click=drag?.id===e.pointerId&&!drag.moved;
    end(e);
    if(click){
      const {x,y}=point(e),i=hit(x,y,e.pointerType==="touch"?16:9);
      if(i>=0)cb.select(nodes[i]);
    }
  };
  canvas.onpointercancel=canvas.onlostpointercapture=end;
  canvas.onpointerleave=()=>{if(hover!==-1){hover=-1;cb.mark(null);schedule()}};
  canvas.ondblclick=e=>{const {x,y}=point(e);open(hit(x,y,14))};
  canvas.addEventListener("wheel",e=>{
    e.preventDefault();
    const {x,y}=point(e);
    zoom(Math.exp(clamp(-e.deltaY*(e.deltaMode?.036:.0024),-.63,.63)),x,y);
  },{passive:false});
  function reset(){
    motion=null;pose={...defaults(),spatial:pose.spatial,unfold:pose.unfold};
    restore=null;hover=-1;schedule();
  }
  canvas.onkeydown=e=>{
    const keys={ArrowLeft:()=>turn(-34,0),ArrowRight:()=>turn(34,0),ArrowUp:()=>turn(0,-34),
      ArrowDown:()=>turn(0,34),"+":()=>zoom(1.5),"=":()=>zoom(1.5),"-":()=>zoom(1/1.5),Home:reset,Enter:()=>open(selected)};
    if(Object.hasOwn(keys,e.key)){e.preventDefault();keys[e.key]()}
  };
  const size=new ResizeObserver(schedule);size.observe(host);
  return {page,zoom,reset,locate,pose:()=>({...pose}),rotate:()=>turn(112,0),
    set(activeId,query){
      const changed=selected!==positions.get(activeId);
      selected=positions.get(activeId)??-1;
      isQuery=!!query?.path;
      path=(query?.path?.ids||[]).map(id=>positions.get(id)).filter(i=>i!=null);
      pathLinks=new Set(query?.path?.docs.map(d=>d.fact.id));
      if(pose.only&&draws&&(isQuery||changed))focusDirect();
      else if(selected>=0&&draws&&!visible[selected])locate(activeId);
      schedule();
    },
    dimension(spatial){pose.spatial=spatial;sync?.(pose);reset()},
    unbundle(){pose.separate=!pose.separate;schedule()},
    only(){
      if(pose.only)pose={...(restore||defaults()),spatial:pose.spatial,unfold:pose.unfold};
      else {restore={...pose};pose.only=true;focusDirect()}
      hover=-1;schedule();
    },
    highlight(id){active=id;schedule()},
    dispose(){
      disposed=true;cancel();cancelAnimationFrame(frame);size.disconnect();
      canvas.width=canvas.height=1;host.replaceChildren();
    }};
}
