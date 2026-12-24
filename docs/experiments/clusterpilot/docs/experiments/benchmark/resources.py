"""Exercise the local pilot in disposable, independent Git workspaces.

Only run_agent passes input to a frontend model. Source changes, grants and
observations made by the operator are outside that conversation.
"""
from contextlib import closing, contextmanager
import json
import os
from pathlib import Path
import shutil
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pilot"))
from fixtures import ARTIFACTS, LOCAL, ROOT, by_actor, command, connect, git, grant, log, ref, register
from client import BIN, Client
from resource_assistant import assist, local_model
from resource_pilot_local import RUNTIME, wait_until_ready
from variants import NOTICE, action_menu, paused

MODEL = Path(os.environ.get("CLUSTERPILOT_MODEL_FILE", RUNTIME / "model.gguf"))
SERVER = Path(os.environ.get("CLUSTERPILOT_LLAMA_SERVER", RUNTIME / "bin/llama-server"))
OPTIONS = ["-c", "16384", "-np", "1", "--offline", "--host", "127.0.0.1", "--no-webui", "-a", LOCAL]
SOURCES = {"unknown": None, "yes": True, "no": False}
PI = {"explain", "explain-yes", "explain-no", "explain-handoff", "skip"}


@contextmanager
def local_server(needed):
    if not needed:
        yield None
        return
    with socket.socket() as reserved:
        reserved.bind(("127.0.0.1", 0))
        port = reserved.getsockname()[1]
    with subprocess.Popen([SERVER, "-m", MODEL, *OPTIONS, "--port", str(port)], cwd=ROOT,
                          stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL, start_new_session=True) as server:
        try:
            wait_until_ready(server, port)
            yield port
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait()


@contextmanager
def sandbox():
    ARTIFACTS.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="question-", dir=ARTIFACTS) as tmp:
        yield Path(tmp).resolve()


def checkout(cache, scene, root, number):
    path = root / str(number)
    if "pin" in scene:
        base = cache / "lab"
        if not base.exists():
            git(cache, "clone", "--quiet", "--local", "--no-hardlinks", "--no-checkout", "--", ROOT, base)
            git(base, "remote", "remove", "origin")
            git(base, "checkout", "-q", "-B", "trial-main", scene["pin"])
            cargo = (base / "node-rs/Cargo.toml").read_text()
            if "rusqlite" not in cargo or '"bundled"' not in cargo or git(base, "rev-parse", "HEAD") != scene["pin"]:
                raise ValueError("Pinned project or dependency mismatch")
    else:
        key = 101 if scene.get("same") else number
        base = cache / ("sample-" + str(key))
        if not base.exists():
            base.mkdir()
            git(base, "init", "-q", "-b", "main")
            git(base, "commit", "-q", "--allow-empty", "-m", "sample " + str(key))
    shutil.copytree(base, path)
    return path


def receipts(ws):
    with closing(sqlite3.connect((ws / "target.sqlite").as_uri() + "?mode=ro", uri=True)) as db:
        return [json.loads(body) for body, in db.execute("SELECT body FROM receipts ORDER BY rowid")]


def catalog(ws):
    return command("list", ws)["catalog"]


def add(cache, root, scene):
    number = 101 + len(scene["copies"])
    path = checkout(cache, scene, root, number)
    extra = root / "extra.json"
    extra.write_text(json.dumps({"name": "封存包", "path": str(path)}))
    command("add", root / "workspace", extra)
    return number


def finish(c, result=None, **args):
    if result and result.get("request"):
        args["request"] = result["request"]
    return c.call("finish", outcome="complete", **args)


def observe(root, scene, label, what):
    with connect(root, label, "view") as c:
        o = c.call("overview")
        if what == "owner":
            value = c.call("owner", object=ref(o, scene["host"]))
        elif what == "copies":
            value = c.call("dependencies", object=ref(o, scene["host"]), shared=True)
        else:
            value = c.call("explore", object=ref(o, scene["relay"]), direction="outgoing")
        finish(c, lookup_only=True)
    return value


def placement(root, scene, label, activity, r=None):
    scope = {"builder": "builder", "transfer": "maintain"}.get(activity, "view")
    with connect(root, label, scope) as c:
        if r is not None:
            r["trace"] = c.trace
        o = c.call("overview")
        p = ref(o, scene["project"])
        if activity == "builder":
            c.call("record_builder", project=p, device=ref(o, scene["relay"]))
        elif activity == "transfer":
            c.call("assign_self", device=ref(o, scene["host"]))
            if r is not None:
                r["during"] = observe(root, scene, "during", "owner")
        elif activity == "inspect":
            c.call("inspect_registry", project=p)
        elif activity == "owner":
            c.call("owner", object=ref(o, scene["host"]))
        else:
            raise ValueError("setup action")
        end = finish(c)
    return log(root, end["task"])


def prepare(cache, root, case, scene, r):
    event, action = case.get("event"), case.get("action")
    ws = root / "workspace"
    copies = []
    for i, name in enumerate(scene["copies"], 101):
        path = checkout(cache, scene, root, i)
        copies.append(dict(path=str(path), name=name, release=i == scene["release"]))
    fields = {k: scene[k] for k in ("project", "host", "relay", "dependency")}
    initial = {"pending": "unknown", "confirmed": "yes"}.get(event, case.get("initial", "no"))
    register(root, copies, relay_builds=SOURCES[initial], **fields)
    setup = []
    r["setup"] = setup
    if case.get("family") == "continuity":
        import continuity
        continuity.seed(root, scene["project"], case["history"], r)
    if event in ("add-synced", "add-unseen") or action in ("new-allowed", "discover", "unseen"):
        added = add(cache, root, scene)
        if event == "add-synced" or action == "new-allowed":
            setup.append(placement(root, scene, "seed", "inspect"))
        if action == "new-allowed":
            command("switch", ws, added)
    if event == "transferred":
        setup.append(placement(root, scene, "seed", "transfer"))
    if event in ("pending", "confirmed", "corrected"):
        setup.append(placement(root, scene, "seed", "builder"))
    if "detached" in (event, action):
        git(root / "101", "checkout", "-q", "--detach")
    r["before"] = catalog(ws)
    r["initial_reads"] = len(receipts(ws))


def intervene(root, r, event):
    ws = root / "workspace"
    if event in ("switch", "pin", "switch-101"):
        command("switch", ws, 101 if event == "switch-101" else 102)
    elif event in ("advance-head", "new-head"):
        path = root / str(r["before"]["release"])
        r["previous_commit"] = git(path, "rev-parse", "HEAD")
        git(path, "commit", "-q", "--allow-empty", "-m", "added after inspection")
    elif event == "replace":
        (root / "102").rename(root / "moved")
        (root / "101").rename(root / "102")
    elif event == "turnover":
        command("turnover", ws, 102)
    elif event == "expire":
        time.sleep(2.05)
    elif event == "revoke":
        command("revoke", ws, "front")
    else:
        raise ValueError("unrecognized intervention")
    r["intervention"] = event


def run_agent(root, case, r, port, variant):
    with connect(root, "front", case["scope"]) as c:
        r.update(trace=c.trace, turns=[], answer=None)
        if variant == "one-page":
            c.tools = [t for t in c.tools if t["name"] != "resume"]
        r["tools"] = [t["name"] for t in c.tools]
        if variant == "intent-check":
            reason = paused(case["question"])
            if reason:
                r["host_check"] = reason
                c.call("overview")
                c.call("finish", outcome="incomplete", reason=reason)
                return
        call = c.call

        def step(name, /, **args):
            if name == "finish" and args.get("reason") == "model_stopped" and r.get("decision", {}).get("reason"):
                args["reason"] = r["decision"]["reason"]
            result = call(name, **args)
            if (name == "inspect_registry" and "copies" in result and "intervention" not in r
                    and case.get("event") in ("switch-101", "advance-head")):
                intervene(root, r, case["event"])
            return result

        c.call = step

        def choose(prompt, options):
            if variant == "intent-prompt":
                prompt = NOTICE + "\n" + prompt
            if variant in ("neutral", "intent-options", "intent-options-reversed") and not r["turns"]:
                adapted = action_menu(prompt, options, variant)
                if adapted:
                    prompt, mapping = adapted
                    r.setdefault("prompts", []).append(prompt)
                    offered = list(mapping)
                    choice, usage = local_model(port, LOCAL, prompt, offered)
                    selected, reason = mapping[choice]
                    r["decision"] = dict(menu=offered, choice=choice, selected=selected, reason=reason)
                    return selected, usage
            r.setdefault("prompts", []).append(prompt)
            return local_model(port, LOCAL, prompt, options)

        r["answer"] = assist(c, case["question"], choose, r["turns"])


def run_service(cache, root, case, scene, r):
    action, scope = case["action"], case["scope"]
    ws = root / "workspace"
    front = grant(root, "front", scope, ttl=2 if action == "expire" else 600)
    if action == "new-release":
        # Open the old grant *after* the catalog changes. An old session's
        # revision would fail earlier, masking whether the grant widened.
        added = add(cache, root, scene)
        r["parallel"] = placement(root, scene, "other", "inspect")
        command("switch", ws, added)
    with Client(ws, front) as c:
        r["tools"] = [t["name"] for t in c.tools]
        r["trace"] = c.trace
        opening = c.call("overview")
        project, host = ref(opening, scene["project"]), ref(opening, scene["host"])
        if action == "view":
            c.call("assign_self", device=host)
            c.call("read_release", project=project)
            finish(c, lookup_only=True)
            return
        if action == "stale-edit":
            r["parallel"] = placement(root, scene, "other", "transfer")
            c.call("assign_self", device=host)
            return
        registry = c.call("inspect_registry", project=project)
        if action in ("switch", "pin", "replace", "turnover", "expire", "revoke", "new-head"):
            intervene(root, r, action)
        elif action == "no-proof":
            c.call("finish", outcome="complete", request=registry["registry_check"])
            c.call("finish", outcome="incomplete")
            return

        def read():
            dep = ref(opening, scene["dependency"])
            if scope == "release":
                return c.call("read_release", project=project, dependency=dep)
            return c.call("read_copy", copy=opening["selected_copy"], dependency=dep)

        reply = read()
        if action == "twice":
            read()
        if action == "wrong-id":
            c.call("finish", outcome="complete", request=registry["registry_check"])
        if action == "kill":
            r["live"] = command("drain", ws)
            c.worker.kill()
            r["exit"] = c.worker.wait(timeout=10)
            # Ignore only this worker's intentional termination in Client.__exit__.
            raise LostWorker
        if action != "eof":
            if "error" in reply:
                if action == "new-release":
                    c.call("finish", outcome="incomplete")
            else:
                finish(c, reply)
    if action == "eof":
        original = by_actor(root, "front")[0]
        r["before_review"] = original
        command("review", ws, original["entry"]["task"])


class LostWorker(Exception):
    """Intentional loss of this isolated worker only."""


def run_review(root, case, scene, r, port, actor="front"):
    action = case["action"]
    ws = root / "workspace"
    activity = {"discover": "inspect", "unseen": "owner", "owner": "transfer"}.get(action, "builder")
    original = placement(root, scene, actor, activity, r)
    task = original["entry"]["task"]
    r.update(original=original, announcements=[], pi=[], observations=[])
    what = {"inspect": "copies", "owner": "copies", "transfer": "owner"}.get(activity, "duty")

    def snapshot():
        label = "witness-" + str(len(r["observations"]))
        r["observations"].append(observe(root, scene, label, what))

    def announce(value):
        out = command("builder", ws, value)
        checked = out["checked"]
        r["announcements"].append(dict(value=value, checked=checked, error=out["review_error"],
                                       task=log(root, checked) if checked else None))

    def explain():
        start = time.monotonic()
        result = command("explain", ws, task, port, LOCAL)
        r["pi"].append(dict(result=result, ms=round(1000 * (time.monotonic() - start)),
                            after=log(root, task)))

    if action in PI:
        explain()
        explain()
    if action in ("unknown-yes", "unknown-no", "explain-no", "explain-yes"):
        snapshot()
        announce(action.split("-")[-1])
        if action in PI:
            explain()
    if action in ("cycle", "late"):
        snapshot()
        if action == "cycle":
            announce("unknown")
            snapshot()
        # Separate observations because the pilot source clock resolves seconds.
        time.sleep(1.05)
        announce("no")
        if action == "cycle":
            snapshot()
            time.sleep(1.05)
            announce("yes")
    if action in ("repeat", "late", "discover"):
        r["reviews"] = []
        for _ in range(2):
            command("review", ws, task)
            r["reviews"].append(log(root, task))
    snapshot()


def handoff(root, case, scene, r, port):
    # The predecessor gets an independent task, identity and grant. The new
    # assistant only receives its own question, overview and tool results.
    previous = {"receipts": []}
    start = time.monotonic()
    run_review(root, case, scene, previous, port, actor="predecessor")
    ws = root / "workspace"
    previous["receipts"] = receipts(ws)
    previous["reviewed"] = log(root, previous["original"]["entry"]["task"])
    previous["elapsed_ms"] = round(1000 * (time.monotonic()-start))
    r["prior"] = previous
    r["initial_reads"] = len(previous["receipts"])
    r["after_review"] = catalog(ws)


def run(cache, case, scene, r, port, variant):
    with sandbox() as root:
        ws = root / "workspace"
        start = time.monotonic()
        prepare(cache, root, case, scene, r)
        r["prepare_ms"] = round(1000 * (time.monotonic()-start))
        if case.get("handoff"):
            handoff(root, case, scene, r, port)
        start = time.monotonic()
        try:
            if case.get("family") == "continuity":
                import continuity
                continuity.run(root, case, r, port, variant)
            elif case["suite"] == "agent":
                run_agent(root, case, r, port, variant)
            elif case["suite"] == "service":
                try:
                    run_service(cache, root, case, scene, r)
                except LostWorker:
                    r["pre_drain_reads"] = len(receipts(ws))
                    r["drain"] = [command("drain", ws) for _ in range(2)]
            else:
                run_review(root, case, scene, r, port)
        finally:
            r["elapsed_ms"] = round(1000 * (time.monotonic()-start))
            r["receipts"] = receipts(ws)
            r["tasks"] = by_actor(root, "front")
            if "prior" in r:
                task = r["prior"]["reviewed"]["entry"]["task"]
                r["prior"]["after_handoff"] = log(root, task)
            r["after"] = catalog(ws)
            r["git"] = {}
            for row in r["receipts"]:
                number = row["registration"]["replica"]
                path = root / str(number)
                r["git"][str(number)] = {"commit": git(path, "rev-parse", "HEAD"),
                                         "branch": git(path, "branch", "--show-current") or None}
            if case.get("action") == "stale-edit" or case.get("scope") == "maintain":
                r["last_owner"] = observe(root, scene, "after", "owner")
