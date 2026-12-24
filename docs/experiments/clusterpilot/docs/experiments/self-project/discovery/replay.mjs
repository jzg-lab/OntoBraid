// Offline feasibility test. "scope" stands for a reviewed deployment identity,
// NOT a Compose project label, process ID, container ID or inferred business name.
import assert from "node:assert/strict";
import {inspect, onDevice} from "./reader.mjs";

const tokyo = 32;
const object = (id, name, entity) => ({type:"object", id, name, class:{entity}, aliases:[]});
const layer = (object, layer) => ({type:"layer", object, layer});
const link = (id, source, kind, target) => ({type:"link", id, source, kind, target, until:null});
const hosted = (id, target, name) => [
  object(id, name, "service"), layer(id, "services"), link(id + 5000, id, "hosted_on", target)
];
const baseline = await inspect([], async ({home,programs}) => {
  const rows = Object.fromEntries(home.devices.map(d => [d.key,programs(d.id).map(n=>n.name)]));
  assert.deepEqual(rows.C, ["东京节点服务"]);
  assert.deepEqual(rows.B, ["香港节点服务","观察端"]);
  return rows;
});

// Only sanitized synthetic service records enter the replay. A single observed
// service may have several instances. Preserve the instance count outside the graph.
const records = [
  ["systemd","node-1","东京节点服务","n1"],
  ["compose","studio-1","web","w1"],
  ["compose","studio-1","web","w2"],
  ["compose","studio-1","worker","q1"],
  ["systemd","cache-1","Redis","r1"]
];
const stable = (device, [source,scope,slot]) => JSON.stringify([device,source,scope,slot]);
// Only this already verified service has an existing identity in the sample.
const baselineKey = stable(tokyo, records[0]);
const known = new Map([[baselineKey,42]]);
function normalize(device, rows) {
  const services = new Map();
  for (const row of rows) {
    const key = stable(device,row);
    if (!known.has(key)) known.set(key, 1000 + known.size);
    if (!services.has(key)) services.set(key, {
      key, deployment:JSON.stringify([device,row[0],row[1]]), id:known.get(key), name:row[2], instances:new Set()
    });
    services.get(key).instances.add(row[3]);
  }
  return [...services.values()];
}
const first = normalize(tokyo,records);
assert.deepEqual(first.map(s => s.instances.size), [1,2,1,1]);
const additions = first.filter(s => s.id !== 42).flatMap(s => hosted(s.id,tokyo,s.name));
const pending = await inspect(additions, async ({home,programs}) => {
  const device = home.objects.get(tokyo);
  assert.equal(device.programs.length,4);
  // Seeing a new service on the same host never implies it is part of ClusterPilot.
  assert.deepEqual(device.projects.map(r => r.via.map(n => n.id)), [[42]]);
  return {instances:records.length, services:programs(tokyo).map(n=>n.name), alreadyLinked:device.projects[0].via.map(n=>n.name),
    registration:first.map(({id,key,name}) => ({id,key,name}))};
});

// For this task only, ask about unresolved services from the same deployment
// together. Ungrouped items wait for evidence. A grouping alone assigns nothing.
function questions(rows, answered) {
  const groups = new Map();
  for (const service of rows) {
    if (service.key === baselineKey || answered.includes(service.key)) continue;
    if (!groups.has(service.deployment)) groups.set(service.deployment,[]);
    groups.get(service.deployment).push(service);
  }
  return [...groups.values()].filter(group => group.length > 1);
}
const groups = questions(first,[]);
assert.equal(groups.length,1);
const [selected] = groups;
// The simulated human answer covers these two roles only.
const answer = {project:110, name:"客户相册", keys:selected.map(s => s.key)};
const recalled = rows => rows.filter(s => answer.keys.includes(s.key));
const next = normalize(tokyo, [...records].reverse().map(([source,scope,slot,instance]) =>
  [source,scope,slot,"restarted-" + instance]));
assert.deepEqual(recalled(next).map(s=>s.id).sort(),selected.map(s=>s.id).sort());
const [newWeb] = normalize(tokyo,[["compose","studio-2","web","w3"]]);
const exceptions = [newWeb,...normalize(31,records),...normalize(tokyo,[["compose","studio-1","export","e1"]])];
assert.equal(recalled(exceptions).length,0);
const again = [...next,newWeb];
assert.equal(questions(again,answer.keys).length,0);
const confirmed = await inspect([
  ...additions, ...hosted(newWeb.id,tokyo,newWeb.name), object(answer.project,answer.name,"project"), layer(answer.project,"projects"),
  ...recalled(next).map(({id},i) => link(7000+i,answer.project,{related:"用户确认使用"},id))
], async ({home}) => {
  const device = home.objects.get(tokyo);
  const via = device.projects.find(r => r.project.id === answer.project).via;
  assert.equal(device.programs.filter(p=>p.name==="web").length,2);
  assert.ok(!via.some(n=>n.id===newWeb.id));
  assert.deepEqual(via.map(n=>n.name).sort(),["web","worker"]);
  return {simulatedAnswer:answer.name, via:via.map(n=>n.name).sort(), keys:answer.keys,
    newWeb:{id:newWeb.id,key:newWeb.key,name:newWeb.name},
    firstQuestions:groups.length, repeatQuestions:questions(again,answer.keys).length,
    otherHostOrNewRoleMatches:recalled(exceptions).length};
});

// A separate project with no link to the startup project. Query the authorized
// device layer and then only that device, without inventing a connecting edge.
const independent = await inspect([
  object(86,"独立主机","device"),layer(86,"hosts"),...hosted(2500,86,"web"),
  object(111,"独立项目","project"),layer(111,"projects"),link(8000,111,{related:"站点"},2500)
], async ctx => {
  assert.equal(ctx.home.truncated,false);
  assert.equal(ctx.home.objects.has(86),false);
  assert.equal(ctx.home.objects.has(111),false);
  const hosts = await ctx.read({op:"plane",plane:{layer:"hosts"},limit:32});
  const projects = await ctx.read({op:"plane",plane:{layer:"projects"},limit:32});
  assert.ok(!hosts.truncated && !projects.truncated);
  assert.ok(projects.nodes.some(n => n.id === 111));
  const host = hosts.nodes.find(n=>n.id===86);
  const local = await onDevice(ctx,host.id);
  assert.deepEqual(local.ids,[2500]);
  return {homeTruncated:ctx.home.truncated, homeContainsHost:ctx.home.objects.has(86),
    hostInLayer:host.name, localServiceIds:local.ids, projects:projects.nodes.map(n=>n.name)};
});

const scale = [];
for (const added of [0,30,200,300,1000]) {
  const extra = Array.from({length:added},(_,i) => hosted(1000+i,tokyo,"worker-"+i)).flat();
  scale.push(await inspect(extra, async ctx => {
    const inHome = ctx.programs(tokyo).length;
    const local = await onDevice(ctx,tokyo);
    assert.deepEqual(local.ids,[42,...Array.from({length:added},(_,i)=>1000+i)]);
    if (inHome < local.ids.length) assert.equal(ctx.home.truncated,true);
    return {added,inHome,truncated:ctx.home.truncated,fromDevice:local.ids.length,pages:local.pages};
  }));
}
console.log(JSON.stringify({baseline,pending,confirmed,independent,scale},null,2));
