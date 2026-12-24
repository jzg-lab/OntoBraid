import * as T from "three";
import {RoundedBoxGeometry} from "three/examples/jsm/geometries/RoundedBoxGeometry.js";
import {contactShadow,display} from "../prototype/equipment.js";

const jade=0x467872, porcelain=0xf4f1eb, graphite=0x343638, ochre=0xe77728;

export function workshop(){
  const shapes=new Map(),paints=new Map();
  function part(group,p,key,make,color,extra={}){
    const paint=JSON.stringify([color,extra]);
    if(!shapes.has(key))shapes.set(key,make());
    if(!paints.has(paint))paints.set(paint,new T.MeshStandardMaterial({color,roughness:.72,...extra}));
    const m=new T.Mesh(shapes.get(key),paints.get(paint));
    m.position.set(...p);
    group.add(m);
    return m;
  }
  function block(g,p,size,color,r=.05,extra){
    return part(g,p,[...size,r].join("/"),()=>r?new RoundedBoxGeometry(...size,2,r):new T.BoxGeometry(...size),color,extra);
  }
  function round(g,p,w,h,color){
    return part(g,p,"disc"+w+"/"+h,()=>new T.CylinderGeometry(w,w,h,40),color);
  }
  function rack(g,accent){
    block(g,[0,.075,0],[1.32,.14,.91],graphite,.035);
    for(let i=0;i<3;i++){
      const y=.247+i*.326;
      block(g,[0,y-.143,0],[1.42,.055,1.01],graphite,.019);
      block(g,[0,y,0],[1.54,.295,1.12],porcelain,.061);
      block(g,[-.084,y,.558],[1.20,.194,.028],0x494745,.032);
      for(let j=0;j<10;j++)block(g,[-.62+.065*j,y,.579],[.022,.147,.014],0x948e85,0);
      block(g,[.265,y,.577],[.365,.098,.025],0x262527,.017);
      block(g,[.38,y,.592],[.056,.033,.009],0x97e1b3,.006,{emissive:0x42b575});
      block(g,[.62,y,.55],[.075,.151,.04],i===2?accent:0xa7a4a2,.02);
      for(let j=0;j<6;j++)block(g,[.768,y,-.34+j*.071],[.012,.132,.021],0xa59f96,0);
    }
    block(g,[0,1.054,-.04],[.47,.011,.12],accent,.005);
  }
  function laptop(g){
    block(g,[0,.09,0],[1.72,.127,1.14],0xc3c0bb,.065);
    block(g,[0,.158,-.12],[1.49,.014,.55],graphite,.005);
    for(let i=0;i<4;i++)block(g,[0,.169,-.32+i*.13],[1.45,.013,.016],0xbcb9b2,0);
    block(g,[0,.155,.356],[.51,.011,.27],0xafaba6,.005);
    const lid=new T.Group();
    lid.position.set(0,.135,-.48);lid.rotation.x=-.22;g.add(lid);
    block(lid,[0,.533,0],[1.72,1.095,.078],graphite,.045);
    display(lid,1.62,.985,[0,.534,.041]);
  }
  function model(g,node,selected,floor){

    const accent=selected?ochre:floor?0x607282:0x6d908d;
    const type=node.class.entity||node.class;
    if(floor==="services"){
      // Package with a recessed processor and exposed pins on four sides.
      block(g,[0,.16,0],[1.5,.25,1.26],graphite,.085);
      block(g,[0,.42,0],[1.34,.32,1.14],0xb1bac0,.055);
      block(g,[0,.68,0],[1.55,.23,1.32],porcelain,.072);
      block(g,[0,.81,0],[.86,.08,.76],accent,.045);
      block(g,[0,.87,0],[.57,.055,.5],0xd3d9de,.03);
      for(let i=-3;i<=3;i++)for(const side of [-1,1]){
        block(g,[.159*i,.397,side*.594],[.065,.249,.116],graphite,.012);
        block(g,[side*.703,.397,.14*i],[.121,.249,.065],graphite,.012);
      }
    }else if(floor==="apps"){
      // Upright program window with a separate navigation pane.
      block(g,[0,.585,0],[1.73,1.15,.34],0x4f565d,.09);
      block(g,[0,.57,.16],[1.61,1.02,.062],0xf4f6f7,.045);
      block(g,[-.555,.495,.212],[.34,.74,.055],accent,.022);
      for(let i=0;i<3;i++){
        block(g,[.13-i*.05,.78-i*.224,.21],[.88-i*.1,.095,.036],i?0xc0c9cf:accent,.015);
        round(g,[-.64+i*.14,.992,.21],.038,.05,accent).rotation.x=Math.PI/2;
      }
    }else if(type==="device"&&/Mac|笔记本/i.test(node.name))laptop(g);
    else if(type==="device")rack(g,accent);
    else if(type==="project"&&floor!=="projects"){
      block(g,[0,.065,0],[.97,.11,.62],0xc1c7c2);
      block(g,[0,.31,-.04],[.32,.56,.14],0xe8dfce);
      block(g,[0,.905,0],[2.18,1.34,.167],graphite,.07);
      display(g,2.07,1.194,[0,.93,.088]);
      block(g,[0,.32,.09],[2.045,.063,.01],0xf1eddf);
    }else if(type==="database"||type==="data"){
      for(let i=0;i<3;i++){
        const y=.04+i*.33;
        round(g,[0,y+.04,0],.54,.08,graphite);
        round(g,[0,y+.21,0],.59,.285,0xd4dcda);
        block(g,[0,y+.2,.589],[.18,.044,.02],jade,.01);
      }
      round(g,[0,1.06,0],.5,.04,accent);
      round(g,[0,1.084,0],.21,.016,0xe6eee4);
    }else if(floor==="projects"||type==="replica"){
      const tint=floor==="projects"?0xc3905d:node.id%2?0xe1984a:0x709d97;
      block(g,[0,.472,0],[1.33,.89,.45],tint,.09);
      block(g,[-.348,.927,-.124],[.56,.172,.177],tint,.05);
      for(let i=0;i<3;i++)block(g,[.04*i,.592-.057*i,.059*i],[1.17,.799,.049],i===1?0xe9e5d8:porcelain,.039);
      block(g,[0,.412,.245],[1.4,.74,.15],tint,.08).rotation.x=.095;
      block(g,[-.243,.577,.341],[.52,.083,.012],porcelain,.008);
    }else if(type==="person"||type==="group"&&node.name.includes("团队")){
      const users=type==="person"?[0]:[-.39,.39,0];
      users.forEach((x,i)=>{
        const h=i===2?.35:0,z=i===2?-.355:.1;
        round(g,[x,.265+h/2,z],.277,.515+h,i===1?ochre:jade);
        part(g,[x,.765+h,z],"face",()=>new T.SphereGeometry(.251,28,18),porcelain);
      });
    }else if(type==="group"){
      for(const x of [-.42,.09,.46]){
        const stack=new T.Group();
        stack.scale.setScalar(.54);stack.position.set(x,0,x===.09?-.37:.16);
        g.add(stack);
        rack(stack,accent);
      }
    }else if(type==="service"){
      for(let i=0;i<3;i++){
        block(g,[0,.17+i*.317,0],[1.28,.306,1],i===1?accent:porcelain,.074);
        block(g,[-.19,.175+i*.317,.505],[.52,.055,.018],graphite,.012);
        block(g,[.4,.175+i*.317,.502],[.071,.071,.02],ochre,.016);
      }
    }
    else{
      block(g,[0,.54,0],[1.07,1.07,1.07],porcelain,.145);
      block(g,[0,.54,.54],[.58,.58,.055],accent,.026);
      block(g,[0,.54,.571],[.29,.29,.019],porcelain,.012);
    }
    if(selected){
      for(const [r,w,opacity] of [[1.05,.045,1],[1.15,.014,.65]]){
        const ring=new T.Mesh(new T.RingGeometry(r,r+w,96),
          new T.MeshBasicMaterial({color:0xf47525,side:T.DoubleSide,transparent:true,opacity,depthWrite:false}));
        ring.rotation.x=-Math.PI/2;
        ring.position.y=.024;
        ring.userData.shadow=true;
        g.add(ring);
      }
    }
    contactShadow(g,0,0,type==="project"?1.16:1.72,type==="project"?.75:1.19,.012);
  }
  function baseplate(g,selected){
    const rim=selected?0xee782c:0x9db1ab;
    block(g,[0,-.185,0],[2.23,.16,1.91],rim,.078);
    block(g,[0,-.089,0],[2.39,.177,2.08],0xf4f1eb,.08);
    block(g,[0,-.091,1.04],[.35,.035,.018],rim,.008);
    for(const i of [-1,1])round(g,[i*.99,.004,.85],.032,.012,0xb8a994);
  }
  function shelf(g,x,y,width,depth,colors){
    if(colors?.length){
      const glass={transparent:true,opacity:.14,depthWrite:false,roughness:.5};
      const w=width/colors.length;
      colors.forEach((color,i)=>{
        const mid=x-width/2+w*(i+.5);
        block(g,[mid,y-.065,0],[w,.105,depth],color,.05,glass).renderOrder=-5;
        block(g,[mid,y-.068,depth/2],[w-.09,.035,.02],color,0,
          {...glass,opacity:.62}).renderOrder=-4;
      });
      return;
    }
    const pane=block(g,[x,y-.066,0],[width,.12,depth],0xd6e4df,.058,
      {transparent:true,opacity:.21,depthWrite:false,roughness:.45});
    pane.renderOrder=-5;
    const trim={transparent:true,opacity:.63,depthWrite:false,roughness:.4};
    for(const side of [-1,1]){
      block(g,[x,y-.062,side*depth/2],[width-.08,.021,.019],0x94a69e,0,trim).renderOrder=-4;
      block(g,[x+side*width/2,y-.064,0],[.019,.021,depth-.09],0x96a89e,0,trim).renderOrder=-4;
    }
    block(g,[x,y-.092,depth/2],[width-.13,.027,.018],0xc7b7a7,.008,trim).renderOrder=-4;
    block(g,[x+width/2,y-.092,0],[.018,.027,depth-.13],0xb1a69c,.008,trim).renderOrder=-4;
    for(const side of [-1,1]){
      for(const front of [-1,1]){
        const sx=x+side*(width*.5-.165),sz=front*(depth*.5-.165);
        round(g,[sx,y-.002,sz],.034,.013,0xb7a697);
      }
    }
    for(let i=0;i<5;i++){
      block(g,[x-width*.5+.37+i*.064,y+.001,depth*.5-.16],[.017,.008,i===0?.12:.066],0xad9c8b,0);
    }
  }
  return {shelf,model,baseplate};
}
