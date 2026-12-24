// Fixed protocol checks in a disposable workspace. No model, owner commands or old references.
const {createRequire} = require("node:module");
const {resolve} = require("node:path");
const {readFileSync} = require("node:fs");
const home = resolve(process.env.CLUSTERPILOT_SDK_HOME || resolve(__dirname, "../../../artifacts/resource-pilot/sdk-test"));
const load = createRequire(resolve(home, "client.cjs"));
const {Client} = load("@modelcontextprotocol/sdk/client/index.js");
const {StdioClientTransport} = load("@modelcontextprotocol/sdk/client/stdio.js");
const version = JSON.parse(readFileSync(resolve(home, "node_modules/@modelcontextprotocol/sdk/package.json"), "utf8")).version;

function only(rows) {
  if (rows.length !== 1) throw new Error("Ambiguous fixture");
  return rows[0];
}

async function run() {
  const [binary, directory, grant, action] = process.argv.slice(2);
  const client = new Client({name:"knowledge-interop", version:"1.0.0"});
  const transport = new StdioClientTransport({command:binary, args:["pilot","mcp",directory,grant]});
  const record = {client:"@modelcontextprotocol/sdk", version, action, trace:[]};
  async function call(name, args={}) {
    const result = await client.callTool({name, arguments:args});
    const reply = JSON.parse(result.content[0].text);
    record.trace.push({tool:name, args, reply});
    if (result.isError) throw new Error("Tool rejected");
    return reply;
  }
  try {
    await client.connect(transport);
    record.server = client.getServerVersion();
    record.menu = (await client.listTools()).tools.map(t => t.name);
    const opening = await call("overview");
    if (action === "create") {
      const target = only((await call("resolve_name", {entity:"replica",name:"远帆"})).objects);
      await call("write_knowledge", {evidence:"隔离打样记录，待核对", changes:[
        {op:"entity",id:"$a",entity:"打样单",name:"样张甲",aliases:["A-17"]},
        {op:"entity",id:"$b",entity:"打样单",name:"样张乙"},
        {op:"concept",id:"$c",name:"纸样复查",basis:["$a","$b"]},
        {op:"define",object:"$c",field:"已校色",format:"flag",meaning:"已与原样对照颜色"},
        {op:"concept_of",object:"$a",concept:"$c"},
        {op:"attribute",object:"$a",field:"已校色",value:false},
        {op:"relate",from:"$a",to:target.ref,predicate:"对应稿件"}
      ]});
      await call("finish", {outcome:"complete"});
    } else if (action === "read") {
      const concept = only((await call("resolve_name", {entity:"concept",name:"纸样复查"})).objects);
      const members = await call("explore", {object:concept.ref,direction:"incoming",kind:"concept_of"});
      const object = only(members.links).from;
      await call("details", {object});
      const route = await call("explore", {object,direction:"outgoing",predicate:"对应稿件"});
      const copy = only(route.links).to;
      // The owner asks for this specific copy only when the relation points to it.
      if (members.truncated || route.truncated || !opening.selected_copy || copy !== opening.selected_copy) {
        await call("finish", {outcome:"incomplete"});
      } else {
        const proof = await call("read_copy", {copy});
        await call("finish", {outcome:"complete",request:proof.request});
      }
    } else throw new Error("Unknown action");
    record.status = "finished";
  } catch (error) {
    record.status = "error";
    record.error = error.name;
  } finally {
    await client.close();
    process.stdout.write(JSON.stringify(record) + "\n");
  }
}
run().catch(() => { process.exitCode = 1; });
