// Deterministic graph layout. Only dense integer indices cross the worker
// boundary. Positions are illustrative and never used as graph assertions.
export function arrangeNetwork({ids,projects,ends}){
  const n=ids.length,pi=Math.PI;
  const edges=Array.from({length:n},()=>[]);
  for(let k=0;k<ends.length;k+=2){
    const a=ends[k],b=ends[k+1];
    if(a===b)continue;
    edges[a].push(b);edges[b].push(a);
  }
  function jitter(i){
    let x=Math.imul((i+13561)^(i>>>16),0x7feb352d);
    x=Math.imul(x^(x>>>15),0x846ca68b);
    return ((x^(x>>>16))>>>0)/4294967296;
  }
  const order=Array.from(ids,(_,i)=>i).sort((a,b)=>edges[b].length-edges[a].length||ids[a]-ids[b]);
  const root=new Int32Array(n).fill(-1),parent=new Int32Array(n).fill(-1);
  const queue=[],children=Array.from({length:n},()=>[]);
  const groups=[];
  function seed(i){
    if(root[i]!==-1)return;
    root[i]=groups.length;
    groups.push({key:i,members:[],ties:new Map()});
    queue.push(i);
  }
  // Prefer recognizable business anchors. A star of projects around one
  // database must not turn into thousands of independent layout regions.
  const cap=Math.min(40,Math.ceil(n/18)+1);
  for(const i of order)if(groups.length<cap&&projects[i]&&edges[i].length>=2&&!edges[i].some(j=>root[j]>=0))seed(i);
  if(n>120&&groups.length<cap){
    // In a graph of equally connected services, taking the first 40 IDs
    // puts all anchors together. Spread them by shortest-path distance.
    const reach=new Uint16Array(n).fill(65535),frontier=new Uint32Array(n);
    function mark(start){
      let read=0,write=0;
      frontier[write++]=start;reach[start]=0;
      while(read<write){
        const i=frontier[read++],d=reach[i]+1;
        for(const j of edges[i])if(reach[j]>d){reach[j]=d;frontier[write++]=j}
      }
    }
    for(const i of queue)mark(i);
    const target=Math.min(cap,Math.max(5,Math.ceil(Math.sqrt(n)/2.8)));
    while(groups.length<target){
      let best=-1,score=0;
      for(const i of order){
        if(edges[i].length<6)break;
        if(reach[i]<3)continue;
        const weight=reach[i]*Math.log2(edges[i].length+2);
        if(weight>score){score=weight;best=i}
      }
      if(best<0)break;
      seed(best);mark(best);
    }
  }
  let cursor=0;
  function expand(){
    while(cursor<queue.length){
      const i=queue[cursor++];
      groups[root[i]].members.push(i);
      for(const j of edges[i]){
        if(root[j]!==-1)continue;
        parent[j]=i;children[i].push(j);root[j]=root[i];queue.push(j);
      }
    }
  }
  expand();
  // Components too small for their own anchor still keep every real arc.
  // Pack overflow components and isolates in a neutral region, with no links
  // between them. This bounds the packing cost for an inventory of solos.
  let loose=-1;
  for(const i of order)if(root[i]===-1){
    if((edges[i].length&&groups.length<48)||loose===-1){
      seed(i);
      if(!edges[i].length||groups.length>=48)loose=root[i];
    }else {root[i]=loose;queue.push(i)}
    expand();
  }
  const x=new Float32Array(n),y=new Float32Array(n),z=new Float32Array(n);
  const size=new Float32Array(n).fill(1);
  for(let k=n-1;k>=0;k--){
    const i=queue[k];
    if(parent[i]>=0)size[parent[i]]+=size[i];
  }
  const angle=new Float32Array(n),arc=new Float32Array(n),radius=new Float32Array(n);
  const dx=new Float32Array(n),dy=new Float32Array(n);
  for(const [gi,g] of groups.entries()){
    const count=g.members.length;
    const R=Math.max(34,Math.sqrt(count)*12.5);
    g.r=R;
    if(gi===loose){
      g.members.forEach((i,k)=>{
        const t=k*2.39996,r=R*Math.sqrt(k/count);
        x[i]=r*Math.cos(t);y[i]=r*Math.sin(t);
      });
    }else{
      angle[g.key]=jitter(ids[g.key])*6.28;
      arc[g.key]=pi*2;
      const chain=count>100&&g.members.every(i=>edges[i].length<=2);
      if(chain){
        let node=g.members.find(i=>edges[i].length===1)??g.key;
        const used=new Set();
        while(node!=null){
          const ordinal=used.size,i=node;
          used.add(i);
          const cols=Math.ceil(Math.sqrt(count)),row=Math.floor(ordinal/cols);
          // Fold long paths into a serpentine grid instead of a radial line.
          x[i]=((row%2?cols-ordinal%cols-1:ordinal%cols)-(cols-1)*.5)*19;
          y[i]=(row-(cols-1)*.5)*19;
          node=edges[i].find(j=>root[j]===gi&&!used.has(j));
        }
      }else for(const i of g.members){
        const kids=children[i];
        let t=angle[i]-arc[i]*.5;
        for(const j of kids){
          const span=arc[i]*size[j]/(size[i]-1);
          arc[j]=span;
          angle[j]=t+span*(.41+.18*jitter(ids[j]));t+=span;
          const leaves=kids.length>18||radius[i]>R*.88;
          radius[j]=leaves?R*Math.sqrt(.045+.9*jitter(ids[j]+39)):
            Math.min(R*.96,radius[i]+(i===g.key?.49:.36)*R*(.77+.46*jitter(ids[j]+13)));
          x[j]=radius[j]*Math.cos(angle[j]);y[j]=radius[j]*Math.sin(angle[j]);
        }
      }
    }
    // Relax nearby points and real links. A cell keeps at most 10 occupants,
    // bounding work even for an adversarial clique or a single long chain.
    const grid=new Map(),cell=18,iterations=count>1200?22:34;
    for(let step=0;step<iterations;step++){
      grid.clear();
      for(const i of g.members){
        dx[i]=dy[i]=0;
        const u=Math.floor(x[i]/cell),v=Math.floor(y[i]/cell);
        const key=u*65536+v;
        for(let a=-1;a<=1;a++)for(let b=-1;b<=1;b++){
          const near=grid.get(key+a*65536+b);
          if(!near)continue;
          for(const j of near){
            let vx=x[j]-x[i],vy=y[j]-y[i];
            if(Math.abs(vx)+Math.abs(vy)<.01){vx=jitter(ids[i])-.5;vy=jitter(ids[j])-.5}
            const d=Math.sqrt(vx*vx+vy*vy)||1;
            if(d>cell)continue;
            const f=.23*(cell-d)/d;
            dx[i]-=vx*f;dy[i]-=vy*f;dx[j]+=vx*f;dy[j]+=vy*f;
          }
        }
        const bucket=grid.get(key);
        if(!bucket)grid.set(key,[i]);else if(bucket.length<10)bucket.push(i);
        for(const j of edges[i]){
          if(root[j]!==gi){
            if(step===0)g.ties.set(root[j],1+(g.ties.get(root[j])||0));
            continue;
          }
          const vx=x[j]-x[i],vy=y[j]-y[i],d=Math.sqrt(vx*vx+vy*vy)||1;
          const hub=i===g.key||j===g.key;
          const length=hub&&count>48&&edges[g.key].length>2?
            R*(edges[g.key].length<40?.26+.44*jitter(ids[i===g.key?j:i]+118):
              Math.sqrt(.045+.9*jitter(ids[i===g.key?j:i]+39))):
            17+Math.min(R*.48,Math.sqrt(Math.max(edges[i].length,edges[j].length))*5);
          const f=.084*(d-length)/d/Math.sqrt(edges[i].length);
          dx[i]+=vx*f;dy[i]+=vy*f;
        }
      }
      for(const i of g.members){
        if(i===g.key)continue;
        x[i]+=Math.min(7,Math.max(-7,dx[i]));
        y[i]+=Math.min(7,Math.max(-7,dy[i]));
      }
    }
    let reach=1;
    for(const i of g.members)reach=Math.max(reach,Math.hypot(x[i],y[i]));
    for(const i of g.members){
      x[i]*=R/reach;y[i]*=R/reach;
      z[i]=R*((jitter(ids[i]+72)-.5)*.93+.17*Math.sin(x[i]*.029));
    }
  }
  const placed=[];
  for(const g of [...groups].sort((a,b)=>b.r-a.r||a.key-b.key)){
    let score=Infinity;
    const choices=placed.length?Math.min(600,86+placed.length*9):1;
    for(let k=0;k<choices;k++){
      const t=2.39996*k+.27;
      const cx=Math.cos(t)*1.33,cy=Math.sin(t);
      let r=0;
      for(const other of placed){
        const buffer=(g.r+other.r)*.98+23;
        const a=cx*cx+cy*cy,b=cx*other.x+cy*other.y;
        const d=b*b-a*(other.x**2+other.y**2-buffer**2);
        if(d>0)r=Math.max(r,(b+Math.sqrt(d))/a);
      }
      let cost=r;
      for(const [id,ties] of g.ties){
        const other=groups[id];
        if(other.x!=null)cost+=Math.hypot(cx*r-other.x,cy*r-other.y)*Math.min(4,ties)*.27;
      }
      if(cost<score){score=cost;g.x=cx*r;g.y=cy*r}
    }
    placed.push(g);
    const lift=38*(jitter(ids[g.key]+87)-.5);
    for(const i of g.members){x[i]+=g.x;y[i]+=g.y;z[i]+=lift}
  }
  return {x,y,z,root,anchors:Int32Array.from(groups,g=>g.key),loose};
}

// Build a short-lived worker from this pure function. The development host
// serves just one self-contained HTML document, including the layout source.
export function prepareLayout(input,apply,fail){
  if(input.ids.length<96||typeof Worker==="undefined"){
    apply(arrangeNetwork(input));
    return ()=>{};
  }
  const script="onmessage=e=>{const r=("+arrangeNetwork.toString()+")(e.data);postMessage(r,[r.x.buffer,r.y.buffer,r.z.buffer,r.root.buffer,r.anchors.buffer])}";
  const url=URL.createObjectURL(new Blob([script],{type:"text/javascript"}));
  let worker;
  const stop=()=>{worker?.terminate();URL.revokeObjectURL(url)};
  try{
    worker=new Worker(url);
    worker.onmessage=e=>{stop();apply(e.data)};
    worker.onerror=e=>{e.preventDefault();stop();fail(e)};
    worker.postMessage(input);
  }catch(e){stop();fail(e)}
  return stop;
}
