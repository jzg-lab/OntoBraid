// Exercise the actual owner reader and the web19 catalog against a temporary copy.
// All input comes from committed test data. No browser, external services or account.
import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {access, mkdtemp, readFile, rm, writeFile} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {createInterface} from "node:readline";
import {fileURLToPath} from "node:url";
import {catalog} from "../../../../ui/cognition/world/catalog.js";

const executable = fileURLToPath(new URL("../../../../node-rs/target/debug/clusterpilot-cognition", import.meta.url));
const snapshot = JSON.parse(await readFile(new URL("../spaces/project.json", import.meta.url), "utf8"));
await access(executable);

export async function inspect(extra, check) {
  const cwd = await mkdtemp(join(tmpdir(), "cp-service-replay-"));
  try {
    await writeFile(join(cwd, "project.json"), JSON.stringify([...snapshot, ...extra]));
    const child = spawn(executable, [], {cwd, env: {}, timeout: 15000, stdio: ["pipe", "pipe", "inherit"]});
    const closed = new Promise(resolve => {
      child.on("error", error => resolve(error));
      child.on("close", code => resolve(code));
    });
    const lines = createInterface({input: child.stdout})[Symbol.asyncIterator]();
    async function rpc(input) {
      child.stdin.write(JSON.stringify(input) + "\n");
      const line = await lines.next();
      if (line.done) throw Error("Read-only graph reader exited: " + await closed);
      const result = JSON.parse(line.value);
      assert.ok(!result.error, result.error);
      return result;
    }
    try {
      const {at, focus} = await rpc("workspace");
      assert.equal(focus,1);
      const read = async query => {
        const {answer} = await rpc({read:query});
        assert.deepEqual(answer.at, at);
        return answer;
      };
      // Same default query and equipment filter as world/index.js and world/panels.js.
      const {scene} = await rpc({project:{focus:{id:focus,at}, depth:4, budget:{scans:2048,output:256}, folded:[]}});
      const details = new Map();
      for (const {id, class:kind} of scene.view.nodes) {
        if (kind.entity === "device") details.set(id, await read({op:"details",object:{id,at},wiki:false}));
      }
      const home = catalog(scene, details, null);
      const programs = id => home.objects.get(id).programs.filter(p => !p.layers.includes("resources"));
      const result = await check({home, programs, read, at});
      child.stdin.end();
      assert.equal(await closed, 0);
      return result;
    } finally {
      if (!child.stdin.writableEnded) child.stdin.end();
      await closed;
    }
  } finally {
    await rm(cwd, {recursive:true, force:true});
  }
}

// Reuse the existing one-hop query and its continuation, independent of the home focus.
export async function onDevice({at, read}, id) {
  const budget = {scans:2048, output:128};
  const walk = {root:{id,at}, steps:[{direction:"incoming",kind:"hosted_on"}], repeat:false};
  let page = await read({op:"explore",walk,budget});
  const services = new Set();
  for (let pages = 1; pages <= 20; pages++) {
    for (const {fact} of page.facts) {
      assert.equal(fact.kind, "hosted_on");
      assert.equal(fact.target, id);
      services.add(fact.source);
    }
    if (!page.truncated) return {ids:[...services].sort((a,b) => a-b),pages};
    assert.ok(page.cursor, "Cannot claim complete coverage without a continuation");
    page = await read({op:"resume",cursor:page.cursor,budget});
  }
  throw Error("Fixture exceeded the replay page limit");
}
