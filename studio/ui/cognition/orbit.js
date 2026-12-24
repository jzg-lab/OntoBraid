// A layer is one spherical surface with one moving boundary. Its domain is
// a disc throughout. Opening reduces the maximum polar angle from π to π/2.
// The same disc then flattens into the page's registered rectangular plane.
const {PI,sin,cos,hypot,acos,sqrt,min,max,abs}=Math;
const tau=2*PI;
const mix=(a,b,t)=>a+(b-a)*t;
function ease(value,from,to){
  const t=min(1,max(0,(value-from)/(to-from)));
  return t*t*(3-2*t);
}

// Columns of the local basis, including the user's orbit. The local negative
// Y axis points out of the opening; initially it faces right and slightly up.
function basis(turn,pitch,unroll){
  const az=mix(1.32,-.318,unroll),el=mix(.59,.263,unroll),roll=-1.24*(1-unroll);
  function axis(x,y,z){
    const u=x*cos(az)+z*sin(az),v=z*cos(az)-x*sin(az);
    const b=y*cos(el)+v*sin(el),d=v*cos(el)-y*sin(el);
    const X=u*cos(roll)+b*sin(roll),Y=b*cos(roll)-u*sin(roll);
    const depth=d*cos(turn)-X*sin(turn);
    return [X*cos(turn)+d*sin(turn),Y*cos(pitch)+depth*sin(pitch),depth*cos(pitch)-Y*sin(pitch)];
  }
  return [axis(1,0,0),axis(0,1,0),axis(0,0,1)];
}

// Allocate and map the layout only once per topology. No names, sample IDs,
// selection or per-frame force simulation are involved in positioning.
export function prepareOrbit(stack,layout,box,nodes){
  const n=nodes.length,vec=()=>new Float32Array(n);
  const u=vec(),v=vec(),x=vec(),z=vec(),depth=vec();
  const [a,b,c]=basis(0,0,0);
  const dot=(axis,x,y,d)=>axis[0]*x+axis[1]*y+axis[2]*d;
  const concepts=nodes.reduce((list,node,i)=>{
    if(node.class==="concept")list.push(i);
    return list;
  },[]);
  const groupRadius=vec().fill(1);
  let concept=0;
  for(let i=0;i<n;i++){
    let X=(layout.x[i]-box.x)/box.w*1.89,Y=(layout.y[i]-box.y)/box.h*1.89;
    const sparse=nodes[i].class==="concept"&&concepts.length<=8;
    if(sparse){
      // Sparse concepts stay readable above the business clusters.
      const arc=(concept++-(concepts.length-1)/2)*min(.48,2.38/max(1,concepts.length-1));
      X=sin(arc);Y=-cos(arc);
    }
    // The infinity norm maps the square's perimeter to the disc's rim.
    const k=max(abs(X),abs(Y))/(hypot(X,Y)||1);
    x[i]=X*k;z[i]=Y*k;
    const rx=sparse?X:X*sqrt(1-.5*Y*Y);
    const ry=sparse?Y:Y*sqrt(1-.5*X*X);
    const d=sqrt(max(0,1-rx*rx-ry*ry))*(layout.z[layout.anchors[layout.root[i]]]<0?-1:1);
    const dx=dot(a,rx,ry,d),dz=dot(c,rx,ry,d);
    const r=acos(min(1,max(-1,dot(b,rx,ry,d))))/PI;
    const length=hypot(dx,dz);
    u[i]=length?r*dx/length:r;v[i]=length?r*dz/length:0;
  }
  const registered=stack.rows.filter(g=>g.depth!=null).length;
  const outside=concepts.length?.915:1;
  stack.plates=stack.rows.map((g,j)=>{
    // Hardware is farthest from the centre. Concepts always float outside.
    const radius=g.abstract?1:g.depth==null?.19:outside*(1-.64*(j/(registered-1))**1.36);
    const label=g.names.length===1?g.names[0]:g.names[0]+" 等 "+g.names.length+" 层";
    return {g,radius,label,outline:new Float32Array(2*segments)};
  });
  // Collections can be co-registered with devices. In the closed overview
  // keep them inward through the cut, then flatten onto their actual plane.
  for(let i=0;i<n;i++)if(nodes[i].class==="group"){
    groupRadius[i]=min(1,.24/stack.plates[stack.rank[i]].radius);
  }
  stack.orbit={u,v,x,z,depth,groupRadius,concepts};
}

const segments=80;
const rim=Array.from({length:segments},(_,i)=>{
  const x=cos(tau*i/segments),z=sin(tau*i/segments);
  return {x,z,corner:1/max(abs(x),abs(z))};
});

export function projectLayers(stack,box,pose,w,h,cx,cy,px,py,radii,visible,degree){
  const {plates,rank,duplicates,orbit:{x,z,u,v,depth,groupRadius}}=stack;
  const t=pose.unfold,opening=ease(t,0,.4),tilt=ease(t,.405,.745);
  const spread=ease(t,.43,.965),square=ease(t,.67,1),move=ease(t,.32,.78);
  const angle=PI*(1-.5*opening);
  const [a,b,c]=basis(pose.angle-.36,(-.29-pose.tilt)*(1-.5*spread),tilt);
  const tight=w<560;
  const A=min(1.97,max(.85,w/h*1.06)),B=.94,C=.76;
  const scale=min(w*(tight?.387:.405)/(abs(a[0])*A+abs(b[0])*B+abs(c[0])*C),
    h*.432/(abs(a[1])*A+abs(b[1])*B+abs(c[1])*C));
  const R=min(h*.451,w*(tight?.414:.405));
  const size=mix(R,scale,spread)*pose.zoom;
  const unit=size*2/max(box.w,box.h);
  const ox=cx+unit*pose.x+size*(opening*(1-tilt)*.075)+w*(tight?.065:.04)*spread*pose.zoom;
  const oy=cy+unit*pose.y-size*.16*sin(tilt*PI)*(1-spread);
  const xScale=mix(1,A,spread),zScale=mix(1,C,spread),lens=.05*spread;
  const base=min(3.65,max(.78,sqrt(w*h/(px.length||1))*.076))*sqrt(pose.zoom);
  // One camera for nodes, extra placements, shell boundaries and hit testing.
  let X,Y,D,P;
  function project(dx,dy,dz){
    D=a[2]*dx+b[2]*dy+c[2]*dz;
    P=1/(1-D*lens);
    X=ox+size*(a[0]*dx+b[0]*dy+c[0]*dz)*P;
    Y=oy+size*(a[1]*dx+b[1]*dy+c[1]*dz)*P;
  }
  for(let j=0;j<plates.length;j++){
    const plate=plates[j],{radius,outline}=plate;
    const flat=ease(t,.402+.038*j/plates.length,.946+.054*j/plates.length);
    plate.flat=flat;plate.y=B*(1-2*j/(plates.length-1));
    plate.density=min(1,sqrt(330/plate.g.indices.size));
    const edge=mix(radius*sin(angle),1,flat),y=mix(radius*cos(angle),plate.y,flat);
    for(let k=0;k<segments;k++){
      const p=rim[k],s=edge*mix(1,p.corner,square);
      project(p.x*s*xScale,y,p.z*s*zScale);
      outline[2*k]=X;outline[2*k+1]=Y;
    }
  }
  function place(i,j){
    const {radius,flat,y}=plates[j];
    const dx=mix(u[i],x[i],move),dz=mix(v[i],z[i],move);
    const rho=sqrt(dx*dx+dz*dz),phi=rho*angle,r=radius*groupRadius[i];
    const norm=rho||1,corner=max(abs(dx),abs(dz))||1;
    const s=mix(r*sin(phi),rho,flat)*mix(1/norm,1/corner,square);
    project(dx*s*xScale,mix(r*cos(phi),y,flat),dz*s*zScale);
  }
  let shown=0;
  for(let i=0;i<px.length;i++){
    const j=rank[i];
    place(i,j);
    px[i]=X;py[i]=Y;depth[i]=D;
    const weight=.71+min(1.42,sqrt(degree[i])*.29);
    radii[i]=max(.77,min(12,weight*base*plates[j].density*P*(1+D*(.24-.14*spread))));
    visible[i]=X>-18&&X<w+18&&Y>-18&&Y<h+18;
    shown+=visible[i];
  }
  for(const copy of duplicates){
    place(copy.i,copy.r);copy.x=X;copy.y=Y;
  }
  stack.camera={ox,oy,size,normal:b,angle,opening,spread,t};
  return {unit,shown};
}
