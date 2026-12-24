import {currentCapacity, reasons} from "../../capacity.js";
import {isDesktop} from "../../topology.js";

// Only read the management service via the existing, logged-in owner session.
export async function owner(action, data = {}, signal) {
  const response = await fetch("/api/" + action, {
    method: "POST", headers: {"Content-Type":"application/json"}, redirect: "error",
    body: JSON.stringify(data), signal: signal ?? AbortSignal.timeout(16000)
  });
  if (response.status === 401) {
    location.replace("/");
    throw Error("登录已到期");
  }
  const reply = await response.json();
  if (!response.ok) throw Error(reply.error || "管理机未返回结果");
  return reply;
}

export function inventory(reply) {
  if (reply.source !== "A" || reply.agent !== "management" || !Array.isArray(reply.nodes))
    throw Error("设备目录的来源不符");
  const rows = new Map();
  for (const node of reply.nodes) {
    if (!/^[A-Za-z0-9_-]{1,64}$/.test(node.id) || typeof node.id !== "string" ||
        rows.has(node.id) || node.source != null && node.source !== "A")
      throw Error("设备目录的编号或来源不符");
    rows.set(node.id, node);
  }
  return {rows, names:reply.names ?? {}, observed:reply.observed_at, at:reply.at};
}

function field(answer, id, name) {
  const entry = answer?.fields?.[name], fact = entry?.value?.fact;
  if (!entry?.conflict && fact?.object === id && fact.type === "attribute") return fact.value;
}

// Device identity comes from the reviewed release, never a name, nickname,
// position in a list, or a URL supplied by the browser.
export function catalog(scene, details, live) {
  const objects = new Map(scene.view.nodes.map(node => [node.id, node]));
  const devices = [], projects = [], counts = new Map();
  for (const node of objects.values()) {
    if (node.class.entity === "project") projects.push(node);
    if (node.class.entity !== "device") continue;
    const get = name => field(details.get(node.id), node.id, name);
    const key = get("设备编号"), role = get("设备职责");
    const lon = get("示意经度"), lat = get("示意纬度"), place = get("地区"), area = get("定位范围");
    const located = typeof place === "string" && place && Number.isFinite(lon) && Math.abs(lon) <= 180 &&
      Number.isFinite(lat) && Math.abs(lat) <= 90;
    const device = {...node, key, role, computer:node.layers.includes("computers"),
      location:located ? {lon,lat,place,area} : null, programs:[], projects:[]};
    counts.set(key, (counts.get(key) ?? 0) + 1);
    devices.push(device);
    objects.set(node.id, device);
  }
  const matched = new Set();
  for (const device of devices) {
    if (counts.get(device.key) !== 1 || typeof device.key !== "string") {
      device.key = null;
      continue;
    }
    matched.add(device.key);
    device.home = device.key === "A";
    device.relay = device.role === "备用中继";
    device.row = live?.rows.get(device.key);
  }
  for (const [key,row] of live?.rows ?? []) {
    if (matched.has(key)) continue;
    const extra = {id:"inventory:"+key, name:Object.hasOwn(live.names,key) && typeof live.names[key]==="string" ? live.names[key] : key,
      class:{entity:"device"}, computer:isDesktop(row.kind), row, key, inventoryOnly:true, programs:[], projects:[]};
    devices.push(extra);
    objects.set(extra.id, extra);
  }
  devices.sort((a,b)=>Number(b.home===true)-Number(a.home===true) ||
    Number(a.computer)-Number(b.computer) || String(a.key).localeCompare(String(b.key),"en",{numeric:true}));

  const links = scene.view.facts.map(doc => doc.fact).filter(f =>
    f.type === "link" && objects.has(f.source) && objects.has(f.target));
  const hosts = new Map();
  for (const {source,kind,target} of links) {
    const device = objects.get(target), app = objects.get(source);
    if (kind !== "hosted_on" || !device.programs || app.class.entity === "device") continue;
    if (!hosts.has(source)) hosts.set(source,[]);
    if (!hosts.get(source).includes(device)) {
      hosts.get(source).push(device);
      device.programs.push(app);
    }
  }
  // Keep the intermediate program to explain why a project appears on a host.
  const uses = new Map(projects.map(project=>[project.id,new Map()]));
  for (const {source,target} of links) {
    const indexed=uses.get(source);
    if (!indexed) continue;
    const item=objects.get(target);
    for (const device of item.programs?[item]:hosts.get(target)??[]) {
      if (!indexed.has(device)) indexed.set(device,new Set());
      indexed.get(device).add(item);
    }
  }
  for (const project of projects) {
    for (const [device,via] of uses.get(project.id)) device.projects.push({project,via:[...via]});
  }
  return {objects,devices,projects,links,hosts,live,home:devices.find(d=>d.home),truncated:scene.view.truncated,partial:scene.view.partial};
}

export function serviceGroups(device,filter="current") {
  const groups=new Map();
  for(const node of device.programs) {
    const observation=node.observation;
    if(filter==="history"?(!observation||observation.current):observation&&!observation.current)continue;
    if(filter==="running"&&!observation?.running)continue;
    if(filter==="stopped"&&(!observation||observation.running))continue;
    const scope=observation?.scope,source=observation?.source;
    const group=source==="compose"?scope:source==="systemd"?"系统服务":
      node.layers.includes("resources")?"其他资源":"已登记程序";
    const key=JSON.stringify([source,group,source==="compose"?observation?.identity:null]);
    if(!groups.has(key))groups.set(key,{key,group,source,items:[]});
    groups.get(key).items.push(node);
  }
  const order=g=>g.source==="compose"?0:g.source==="systemd"?1:g.group==="其他资源"?3:2;
  const sorted=[...groups.values()].sort((a,b)=>order(a)-order(b));
  for(const g of sorted)if(g.source==="systemd")g.items.sort((a,b)=>
    Number(!!b.observation.running)-Number(!!a.observation.running)||a.name.localeCompare(b.name,"en"));
  return sorted;
}

export function localHost(data,node,previous) {
  if(node?.programs)return node;
  const hosts=data.hosts.get(node?.id);
  if(hosts)return hosts.find(d=>d.id===previous?.id)??(hosts.length===1?hosts[0]:null);
  const related=data.devices.filter(d=>d.projects.some(({project})=>project.id===node?.id));
  return related.find(d=>d.id===previous?.id)??(related.length===1?related[0]:null);
}

export function attachObservations(data,sample) {
  if(!sample)return;
  const device=data.objects.get(sample.device);
  if(!device?.programs||device.inventoryOnly)return;
  data.discovery=sample;
  device.discovery=sample;
  const items=new Map(sample.items.map(item=>[item.id,item]));
  for(const node of device.programs)if(items.has(node.id))node.observation=items.get(node.id);
}

export function allowed(device) {
  return !!device?.row && device.key!=="A" && !device.relay && device.row.id===device.key &&
    Array.isArray(device.row.resource_agents) && device.row.resource_agents.includes("management");
}

export function reading(device, now = Date.now()) {
  if (!allowed(device)) return null;
  const data = currentCapacity(device.row,"A","management",now);
  if (!data || !Number.isInteger(data.cpu_threads) || data.cpu_threads < 1 || !device.row.capacity.request_id) return null;
  for (const kind of ["memory","disk"]) {
    const available=data[kind+"_available_bytes"], total=data[kind+"_total_bytes"];
    if (!Number.isFinite(available) || !Number.isFinite(total) || available<0 || total<=0 || available>total) return null;
  }
  return data;
}

export async function sample(device, signal) {
  if (signal.aborted) return "本次采样已取消";
  if (!allowed(device)) return "未获资源读取授权";
  const row=device.row;
  try {
    const result=await owner("resources",{node:device.key},signal);
    if (signal.aborted || row!==device.row || !allowed(device)) return "本次结果已失效";
    if (result.node!==device.key || !result.request_id || result.agent!=null && result.agent!=="management" ||
        result.source!=null && result.source!=="A" || result.action!=null && result.action!=="resources")
      throw Error("无法核实采样回执");
    row.capacity={...result,source:"A",agent:"management",action:"resources",
      result:result.error || result.result || "ok",at:new Date().toISOString()};
    if (row.capacity.result!=="ok") return reasons[row.capacity.result] || "采样失败";
    if (!reading(device)) return "样本已过期或不完整";
    return "";
  } catch (error) {
    return error.name==="TimeoutError" ? "采样超时" : "未取得有效采样";
  }
}
