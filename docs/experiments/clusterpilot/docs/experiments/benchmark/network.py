"""Build synthetic graphs and ask the existing Rust benchmark binary. No grade book."""
import json
from pathlib import Path
import subprocess

KERNEL = Path(__file__).resolve().parents[1] / "limits/target/release/cognition-limits"


def graph(case):
    shape = case["shape"]
    size = case.get("size", 0)
    g = dict(nodes=[], edges=[], aliases={}, visible=None, allowed=None, mapped=case.get("mapped", False))

    def obj(kind, name=None):
        key = len(g["nodes"]) + 1
        g["nodes"].append([key, kind, name or kind + "-" + str(key)])
        return key

    def edge(s, t, kind="requires", until=None):
        g["edges"].append([len(g["edges"]) + 1, s, kind, t, until])

    source = root = 1
    target = None
    if shape in ("diamonds", "portfolio"):
        from portfolio import make
        root, source, target = make(case, g, obj, edge)
    elif shape in ("chain", "short", "detour", "noise", "restricted", "masked", "expires", "boundary"):
        length = size if shape == "chain" else (3 if shape in ("short", "detour") else 2)
        source = obj("project", "官网")
        prev = obj("replica")
        edge(source, prev, "has_copy")
        for i in range(2, length + 1):
            target = obj("database", "订单库") if i == length else obj("service")
            edge(prev, target, until={"boundary": 100, "expires": 150}.get(shape))
            prev = target
        root = target
        if shape == "restricted":
            g["visible"] = [source, target]
        if shape == "masked":
            g["allowed"] = [1]
        if shape in ("short", "detour"):
            edge(source, target, until=99 if shape == "detour" else None)
        if shape == "noise":
            for _ in range(size):
                edge(obj("device"), target, "relay")
    elif shape == "relay":
        source, target = obj("project"), obj("device")
        edge(source, target, "relay")
        edge(target, source, "builds")
    elif shape in ("fan", "empty", "stale-page"):
        root = obj("database")
        for i in range(2 if shape == "stale-page" else size):
            edge(obj("project"), root, until=150 if shape == "stale-page" and not i else None)
    elif shape == "cycle":
        root, a, b = obj("database"), obj("replica"), obj("replica")
        edge(a, root)
        edge(b, root)
        edge(root, a)
        edge(a, a)
        edge(b, root)
        edge(obj("project"), a, "has_copy")
        edge(obj("project"), b, "has_copy")
    elif shape in ("migration", "migration-limited"):
        root = obj("database")
        edge(obj("project"), root)
        for kind in ("replica", "service"):
            mid = obj(kind)
            edge(mid, root)
            edge(obj("project"), mid, "has_copy" if kind == "replica" else "requires")
        edge(obj("device"), root, "relay")
        if shape == "migration-limited":
            g.update(visible=[1, 2, 3, 4, 5, 7], allowed=[1, 2, 3, 5, 6])
    elif shape == "concept":
        root = obj("@concept", "版本库")
        for _ in range(3):
            edge(obj("replica"), root, "concept_of")
        obj("project", "版本库")
        g["visible"] = [1, 2, 3, 5]
    elif shape == "poly":
        root = obj("replica")
        edge(root, obj("@concept", "版本库"), "concept_of")
        edge(root, obj("@concept", "归档件"), "concept_of")
        edge(root, obj("device"), "hosted_on")
    elif shape == "groups":
        root = obj("@group", "海外设备")
        a = obj("device")
        edge(root, a, "member")
        edge(root, obj("device"), "member")
        edge(obj("@group", "构建组"), a, "member")
    elif shape == "names":
        obj("device", "东京机 21")
        obj("device", "值班机")
        obj("device", "东京机 210")
        obj("project", "东京机 21")
        obj("device", "东京机 21")
        g.update(aliases={"2": ["东京机 21"]}, visible=[1, 2, 3, 4])
    else:
        raise ValueError("Unsupported graph")
    if case.get("swap"):
        source, target = target, source
    return g, root, source, target


def run(case, record):
    g, root, src, dst = graph(case)
    record["fixture"] = g
    record["trace"] = []
    budget = {"output": case.get("width", 16), "scans": case.get("scans", 100000)}
    with subprocess.Popen([KERNEL], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          text=True, encoding="utf8") as proc:
        def send(payload):
            proc.stdin.write((payload if isinstance(payload, str) else json.dumps(payload)) + "\n")
            proc.stdin.flush()
            return json.loads(proc.stdout.readline())

        def ask(**query):
            out = send(query)
            record["trace"].append(dict(query=query, **out))
            return out["value"]

        def ref(node):
            return {"at": record["init"]["at"], "id": node}

        def advance():
            if send("advance") is not True:
                raise ValueError("fixture clock")
            record["advanced_at"] = len(record["trace"])

        def more(value):
            return ask(op="resume", cursor=value["cursor"], budget=budget)

        try:
            record["init"] = send(g)
            op = case["action"]
            if op == "route":
                request = {"op": "dependency_route", "from": ref(src), "to": ref(dst),
                           "budget": budget, "reverse": case.get("reverse", False)}
                ask(**request)
                if case.get("advance"):
                    advance()
                    ask(**request)
            elif op == "exact":
                after = None
                for _ in range(len(g["nodes"]) + 1):
                    reply = ask(op="resolve_name", term=case["term"], limit=1, after=after,
                                **{"class": {"entity": "device"}})
                    after = reply.get("after")
                    if after is None:
                        break
            else:
                if op == "hop":
                    direction = "outgoing" if case.get("outgoing") or case["edge"] == "member" else "incoming"
                    steps = [{"kind": case["edge"], "direction": direction}]
                    request = dict(op="explore", budget=budget, walk=dict(root=ref(root), steps=steps, repeat=False))
                else:
                    request = dict(op="dependencies", budget=budget, object=ref(root), shared=True)
                value = ask(**request)
                if op == "expires-page" and value.get("cursor") is not None:
                    advance()
                    more(value)
                    value = ask(**request)
                for _ in range(len(g["edges"]) + 2):
                    if value.get("cursor") is None:
                        break
                    value = more(value)
        finally:
            if proc.poll() is None:
                proc.stdin.write("finish\n")
                proc.stdin.close()
            if proc.wait(timeout=15):
                raise RuntimeError("Kernel experiment failed")
