// Inward in the sphere, upward in the stack. Group by registered depth.
// A second placement gets an outline, never an extra edge or object ID.
export function registeredLevels(page,positions){
  if(!page.layers?.length)return null;
  const groups=new Map(),seen=new Set();
  for(const {name,depth,objects} of page.layers){
    if(!groups.has(depth))groups.set(depth,{depth,names:[],indices:new Set()});
    const g=groups.get(depth);
    g.names.push(name);
    for(const id of objects){
      const i=positions.get(id);
      if(i==null||page.nodes[i].class==="concept")continue;
      g.indices.add(i);seen.add(i);
    }
  }
  const rows=[...groups.values()].filter(g=>g.indices.size).sort((a,b)=>a.depth-b.depth);
  if(rows.length<2||rows.length>8)return null;
  for(const concept of [false,true]){
    const other=new Set();
    page.nodes.forEach((node,i)=>{
      if(!seen.has(i)&&(node.class==="concept")===concept)other.add(i);
    });
    if(other.size)rows.push({names:[concept?"抽象网":"未分层"],indices:other,abstract:concept});
  }
  const rank=new Int8Array(positions.size).fill(-1),duplicates=[];
  rows.forEach(({indices},r)=>{
    for(const i of indices){
      if(rank[i]<0)rank[i]=r;
      else duplicates.push({i,r});
    }
  });
  return {rows,rank,duplicates};
}

const {PI,min,max,abs,hypot,sin,cos,acos,atan2}=Math;
const ink="#92785f";
function stroke(ctx,alpha,width=1,dashed=false,color=ink){
  ctx.strokeStyle=color;ctx.lineWidth=width;ctx.globalAlpha=alpha;
  if(dashed)ctx.setLineDash([3,5]);
  ctx.stroke();
  if(dashed)ctx.setLineDash([]);
  ctx.globalAlpha=1;
}

// Analytic silhouette of the retained sphere. When the cut reaches the
// horizon, a circular arc meets the projected ellipse at two tangents.
// No second hemisphere, convex hull, sorting or offscreen buffer.
function shell(ctx,camera,r){
  const {ox,oy,normal,angle}=camera;
  const nx=-normal[0],ny=-normal[1],nz=abs(normal[2]);
  const d=hypot(nx,ny),limit=-cos(angle);
  ctx.beginPath();
  if(d<1e-6||limit>=d){
    ctx.arc(ox,oy,r,0,PI*2);
  }else{
    const theta=atan2(ny,nx),a=acos(limit/d),s=sin(angle);
    const b=acos(min(1,limit*nz/(d*s)));
    ctx.arc(ox,oy,r,theta+a,theta+PI*2-a);
    ctx.ellipse(ox+r*limit*nx,oy+r*limit*ny,r*s*nz,r*s,theta,-b,b);
  }
  ctx.closePath();
}
function contour(ctx,outline){
  ctx.beginPath();
  for(let k=0;k<outline.length;k+=2)ctx.lineTo(outline[k],outline[k+1]);
  ctx.closePath();
}

function caption(ctx,plate,w,h,index,total,section,cam,rects){
  const {outline,g,label}=plate;
  const small=w<560;
  ctx.font="550 "+(small?11:12)+"px -apple-system, BlinkMacSystemFont, 'PingFang SC', sans-serif";
  const name=label.length>13?label.slice(0,12)+"…":label;
  const text=small?name.slice(0,5):name+"  ·  "+g.indices.size;
  const width=Math.ceil(ctx.measureText(text).width)+(small?9:15),height=small?19:24;
  let at=0,best=-Infinity;
  // In the cutaway the outermost solid is the bottom row in the stack.
  const fraction=(total-1-index)/(total-1);
  const y0=cam.oy+(fraction-.5)*cam.size*1.52;
  for(let k=0;k<outline.length;k+=2){
    const score=section?outline[k]-abs(outline[k+1]-y0)*.91:-outline[k];
    if(score>best){best=score;at=k}
  }
  const ax=outline[at],ay=outline[at+1];
  const x=section?min(w-width-5,cam.ox+cam.size+12):max(5,ax-width-17);
  const y=max(4,min(h-height-4,(section?y0:ay)-height/2));
  if(ax<0||ax>w||ay<0||ay>h||x+width>w||
    rects.some(r=>r.x<x+width+4&&r.x+r.w+4>x&&r.y<y+height+2&&r.y+r.h+2>y))return;
  const mid=y+height/2,start=section?x:x+width;
  if(section?start>ax:start<ax){
    ctx.beginPath();ctx.moveTo(start,mid);ctx.lineTo((start+ax)*.5,mid);ctx.lineTo(ax,ay);
    stroke(ctx,.48,.9,g.depth==null);
  }
  ctx.beginPath();ctx.roundRect(x,y,width,height,6);
  ctx.fillStyle="#fffdfaee";ctx.fill();
  ctx.fillStyle="#603f2c";ctx.textBaseline="middle";ctx.textAlign="center";
  ctx.fillText(text,x+width/2,mid+.5);
  rects.push({x,y,w:width,h:height});
}

export function drawLayers(ctx,stack,w,h,zoom,rects){
  const cam=stack.camera,{ox,oy,size,opening,spread,t}=cam;
  const {plates}=stack;
  ctx.save();
  for(let j=0;j<plates.length;j++){
    const plate=plates[j],{g,outline}=plate;
    const r=plate.radius*size,outer=j===0,air=g.depth==null;
    if(t<.61){
      const fade=1-max(0,(t-.4)/.21);
      shell(ctx,cam,r);
      if(outer){
        // Only the outer surface carries colour. Avoid stacking translucent
        // fills or white highlights as the number of inner layers grows.
        const rim=ctx.createRadialGradient(ox-r*.28,oy-r*.38,r*.15,ox,oy,r);
        for(const [at,color] of [[0,"#ffffff96"],[.66,"#fff6ed52"],[.96,"#f9d5b53a"],
          [1,"#ffe8d43a"]])rim.addColorStop(at,color);
        ctx.globalAlpha=fade;
        ctx.fillStyle=rim;ctx.fill();ctx.globalAlpha=1;
      }
      stroke(ctx,fade*(outer?.24:.12+.12*opening),outer?.95:.72,air,outer?"#c08b61":ink);
    }
    if(!opening)continue;
    contour(ctx,outline);
    if(spread>0&&!air){
      ctx.fillStyle=ink;ctx.globalAlpha=spread*.032;ctx.fill();ctx.globalAlpha=1;
    }
    stroke(ctx,opening*(air?.51:outer?.29+.14*spread:.23+.19*spread),.96,air);
  }
  if(t>.85){
    ctx.beginPath();
    const last=plates.findLast(p=>p.g.depth!=null);
    const first=plates[0].outline;
    for(let i=first.length/8;i<first.length;i+=first.length/4){
      ctx.moveTo(first[i],first[i+1]);ctx.lineTo(last.outline[i],last.outline[i+1]);
    }
    stroke(ctx,.24*(t-.85)/.15,.85,true);
  }
  const section=t>=.32&&t<.53;
  if((section||t>=.765)&&zoom<=1.38){
    for(let i=plates.length-1;i>=0;i--)caption(ctx,plates[i],w,h,i,plates.length,section,cam,rects);
  }
  ctx.restore();
}
