// Independent MCP client smoke test. No local assistant or owner commands.
// This script is called only with private fixture grants from sdk_trial.py.
const {createRequire} = require("node:module");
const {resolve} = require("node:path");
const {performance} = require("node:perf_hooks");
const {readFileSync} = require("node:fs");

const home = resolve(__dirname, "../../../artifacts/resource-pilot/sdk-test");
const load = createRequire(resolve(home, "client.cjs"));
const {Client} = load("@modelcontextprotocol/sdk/client/index.js");
const {StdioClientTransport} = load("@modelcontextprotocol/sdk/client/stdio.js");
const version = JSON.parse(readFileSync(resolve(home,"node_modules/@modelcontextprotocol/sdk/package.json"), "utf8")).version;

async function run(){
  const [binary, directory, grant, action] = process.argv.slice(2);
  const client = new Client({name:"resource-interop",version:"1.0.0"});
  const transport = new StdioClientTransport({command:binary, args:["pilot","mcp",directory,grant]});
  const start = performance.now(), trace = [];
  async function call(name,args={}){
    const tick = performance.now();
    const result = await client.callTool({name, arguments:args});
    const reply = JSON.parse(result.content[0].text);
    trace.push({tool:name,args,reply,ms:Math.round(performance.now()-tick)});
    if(result.isError)throw new Error("Tool rejected");
    return reply;
  }
  const record={client:"@modelcontextprotocol/sdk",version,action,trace};
  try {
    await client.connect(transport);
    record.server = client.getServerVersion();
    const tools = await client.listTools();
    record.menu = tools.tools.map(t=>t.name);
    const ready = await call("overview");
    const ref = kind=>ready.objects.find(row=>row.type===kind).ref;
    if(action==="view"){
      await call("dependency_route",{from:ref("project"),to:ref("database")});
      await call("finish",{outcome:"complete",lookup_only:true});
    }else if(action==="read_copy"||action==="read_release"){
      const project = ref("project"), dependency = ref("database");
      await call("inspect_registry",{project});
      const input = action==="read_copy" ? {copy:ready.selected_copy,dependency} : {project,dependency};
      const sample = await call(action,input);
      await call("finish",{outcome:"complete",request:sample.request});
    }else{
      throw new Error("Unsupported action");
    }
    record.status="finished";
  }catch(error){
    record.status="error";
    record.error=error.name;
  }finally{
    await client.close();
    record.elapsed_ms=Math.round(performance.now()-start);
    process.stdout.write(JSON.stringify(record)+"\n");
  }
}
run().catch(()=>{process.exitCode=1});
