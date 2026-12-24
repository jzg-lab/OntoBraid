// No network. Check the owner's two-space identity and freshness boundaries.
import assert from "node:assert/strict";
import test from "node:test";
import {readFile} from "node:fs/promises";
import {allowed,catalog,inventory,reading,sample,localHost,serviceGroups,attachObservations} from "../ui/cognition/world/catalog.js";
import {directoryScene} from "../ui/cognition/world/directory.js";

const registry=JSON.parse(await readFile(new URL("../deploy/web/workspace/project.json",import.meta.url),"utf8"));
const scene={view:{
  nodes:registry.filter(f=>f.type==="object").map(f=>({...f,layers:registry.filter(d=>d.type==="layer"&&d.object===f.id).map(d=>d.layer)})),
  facts:registry.filter(f=>f.type==="link").map(fact=>({fact}))
}};
function details(){
  const result=new Map();
  for (const fact of registry.filter(f=>f.type==="attribute")) {
    if (!result.has(fact.object)) result.set(fact.object,{fields:{}});
    result.get(fact.object).fields[fact.field]={value:{fact}};
  }
  return result;
}
const row=id=>({id,resource_agents:["management"]});
const list={source:"A",agent:"management",nodes:["Mac","C","B","D","A","extra"].map(row),
  names:{B:"东京 C",C:"香港 B",extra:"香港 B"}};
const make=(info=details())=>catalog(scene,info,inventory(structuredClone(list)));
test("directory identity survives reordering, renames, duplicate labels, missing and added devices",()=>{
  const {devices,objects,home,hosts}=make();
  assert.equal(home.key,"A");
  assert.equal(objects.get(31).row.id,"B");
  assert.equal(objects.get(32).row.id,"C");
  assert.equal(devices.length,6);
  assert.equal(devices.filter(d=>d.location).length,4);
  assert.equal(objects.get(33).location.area,"国家");
  assert.equal(objects.get(21).location,null);
  assert.equal(objects.get("inventory:extra").inventoryOnly,true);
  assert.equal(allowed(home),false);
  assert.equal(allowed(objects.get(33)),false);
  assert.deepEqual(hosts.get(44).map(n=>n.key),["B"]);
  assert.deepEqual(objects.get(31).projects[0].via.map(n=>n.id),[41,44]);
  assert.deepEqual(objects.get(31).programs.map(n=>n.id),[41,44]);
  assert.equal(catalog(scene,details(),null).devices.filter(allowed).length,0);
});
test("reject conflicting identifiers, invalid coordinates and a foreign directory",()=>{
  const info=details();
  info.get(31).fields["设备编号"].value={fact:{...info.get(31).fields["设备编号"].value.fact,value:"C"}};
  info.get(32).fields["示意纬度"].conflict=true;
  const {objects}=make(info);
  for(const id of [31,32])assert.equal(allowed(objects.get(id)),false);
  assert.equal(objects.get(32).location,null);
  for(const change of [{source:"B"},{agent:"observer"},{nodes:[row("C"),row("C")]},{nodes:[{...row("C"),source:"B"}]}])
    assert.throws(()=>inventory({...list,...change}));
});
const resources={cpu_threads:2,os:"linux",arch:"x86_64",memory_available_bytes:4,memory_total_bytes:8,
  disk_available_bytes:5,disk_total_bytes:10};
test("capacity is scoped to one target, grant, clock and valid measurements",()=>{
  const device=make().objects.get(32),now=Date.now();
  const stamp=new Date(now).toISOString();
  const record={agent:"management",node:"C",action:"resources",source:"A",request_id:"fixture",
    result:"ok",sampled_at:stamp,at:stamp,resources};
  device.row.capacity=record;
  assert.deepEqual(reading(device,now),resources);
  assert.equal(reading(device,now+120000),null);
  assert.equal(reading(device,now-10001),null);
  for (const change of [{source:"B"},{node:"B"},{agent:"observer"},{action:"hostname"},{sampled_at:"invalid"},
    {request_id:null},{result:"forbidden"},{resources:{...resources,memory_available_bytes:64}}]) {
    device.row.capacity={...record,...change};
    assert.equal(reading(device,now),null);
  }
  device.row.capacity=record;
  device.row.resource_agents=[];
  assert.equal(reading(device,now),null);
});
test("a broken device connection never repeats a capacity request",async t=>{
  const fake=t.mock.method(globalThis,"fetch",async()=>{throw new TypeError("disconnected")});
  const device=make().objects.get(31);
  assert.equal(await sample(device,new AbortController().signal),"未取得有效采样");
  assert.equal(fake.mock.callCount(),1);
  assert.equal(reading(device),null);
});
test("refuse mismatched, revoked, failed, stale and cancelled replies",async t=>{
  const device=make().objects.get(31),controller=new AbortController();
  let reply,remove=false;
  const fake=t.mock.method(globalThis,"fetch",async(path,request)=>{
    assert.equal(path,"/api/resources");
    assert.deepEqual(JSON.parse(request.body),{node:"B"});
    if(remove)device.row.resource_agents=[];
    return Response.json(reply);
  });
  const ok={node:"B",request_id:"local",sampled_at:new Date().toISOString(),resources};
  for (const mismatch of [{node:"C"},{source:"B"},{agent:"observer"},{error:"forbidden"},{sampled_at:"1999-01-01"}]) {
    reply={...ok,...mismatch};
    assert.ok(await sample(device,controller.signal));
    assert.equal(reading(device),null);
  }
  reply=ok;
  assert.equal(await sample(device,controller.signal),"");
  assert.deepEqual(reading(device),resources);
  remove=true;
  assert.ok(await sample(device,controller.signal));
  assert.equal(reading(device),null);
  assert.ok(await sample(device,controller.signal));
  assert.equal(fake.mock.callCount(),7);
  device.row.resource_agents=["management"];
  controller.abort();
  assert.ok(await sample(device,controller.signal));
});

test("local focus follows an unambiguous host, projects with multiple hosts keep their starting point",()=>{
  const data=make(),tokyo=data.objects.get(32),project=data.objects.get(1);
  assert.equal(localHost(data,data.objects.get(42)),tokyo);
  assert.equal(localHost(data,project),null);
  assert.equal(localHost(data,project,tokyo),tokyo);
  assert.equal(localHost(data,data.objects.get(41),tokyo),data.objects.get(31));
  assert.equal(localHost(data,{id:493},tokyo),null);
});

test("unverified scopes and old records never join a current deployment",()=>{
  const data=make(),device=data.objects.get(32),other=data.objects.get(31);
  device.programs.push(...[109,110,111,112].map(id=>({id,name:"web",layers:["services"]})));
  const item=(id,identity,current=true,running=1)=>({id,scope:"studio",source:"compose",identity,current,running});
  const items=[item(109,"one"),item(110,"two",true,0),item(111,null),item(112,"old",false),item(41,"foreign")];
  attachObservations(data,{device:32,items});
  assert.equal(other.programs.find(n=>n.id===41).observation,undefined);
  const list=filter=>serviceGroups(device,filter).map(g=>g.items.map(n=>n.id));
  assert.deepEqual(list(),[[109],[110],[111],[42]]);
  assert.deepEqual(list("running"),[[109],[111]]);
  assert.deepEqual(list("stopped"),[[110]]);
  assert.deepEqual(list("history"),[[112]]);
});

test("an interrupted local continuation is marked as partial, not an empty host",async()=>{
  const view={nodes:[scene.view.nodes.find(n=>n.id===32)],facts:[],until:90,at:{}};
  const output=await directoryScene({view},async req=>({nodes:[],facts:[],until:60,truncated:req.op==="explore"}));
  assert.equal(output.view.partial,true);
  assert.equal(output.view.truncated,true);
  assert.equal(output.view.until,60);
});

test("the live directory reader includes an independent machine and continues through 1001 programs",async t=>{
  const {existsSync}=await import("node:fs");
  if(!existsSync(new URL("../node-rs/target/debug/clusterpilot-cognition",import.meta.url))) {
    t.skip("Build clusterpilot-cognition for the SQLite fixture");return;
  }
  const {inspect}=await import("../docs/experiments/self-project/discovery/reader.mjs");
  const extra=[];
  const add=(id,entity,level)=>extra.push({type:"object",id,name:"sample "+id,class:{entity},aliases:[]},
    {type:"layer",object:id,layer:level});
  const link=(id,source,kind,target)=>extra.push({type:"link",id,source,target,kind,until:null});
  for(let i=0;i<1000;i++){add(10000+i,"service","services");link(12000+i,10000+i,"hosted_on",32)}
  add(14000,"device","hosts");add(14001,"project","projects");add(14002,"service","services");
  link(14003,14002,"hosted_on",14000);link(14004,14001,{related:"使用"},14002);
  await inspect(extra,async({at,read,home})=>{
    assert.ok(home.objects.get(32).programs.length<1001);
    const view={nodes:scene.view.nodes,facts:scene.view.facts,at,until:Infinity};
    const actual=catalog(await directoryScene({view},read),details(),null);
    assert.equal(actual.partial,false);
    assert.equal(actual.objects.get(32).programs.length,1001);
    const independent=actual.objects.get(14000);
    assert.deepEqual(independent.programs.map(n=>n.id),[14002]);
    assert.equal(independent.projects[0].project.id,14001);
    assert.equal(independent.projects[0].via[0].id,14002);
  });
});
