"""Per-task, read-only front end. Only call() results cross into model context."""

import json
import subprocess
import time

from workspace import READER, ROOT, compact

DESCRIPTIONS = json.loads(
    (ROOT.parents[2] / "node-rs/src/cognition/read-tools.zh.json").read_text(
        encoding="utf8"
    )
)

TOOLS = "\n".join(
    [
        "你是新接入的只读资源助手。按用户问题自己选工具。只能依据本轮工具实际返回的登记，不推测未见事实。每轮只输出一个 JSON 对象。格式如下，示意字符串替换成本轮引用。",
        '{"find":"名称或关键词"} ' + DESCRIPTIONS["search"],
        '{"exact":"完整名称","entity":"database"} ' + DESCRIPTIONS["resolve_name"],
        '{"walk":"对象引用","direction":"incoming或outgoing"} 默认查一跳。可附 kinds 指定同向一到两跳，例如 ["has_copy",null] 先找副本再看它们的出边，null 不限关系。'
        + DESCRIPTIONS["explore"],
        '{"dependencies":"对象引用","shared":true} ' + DESCRIPTIONS["dependencies"],
        '{"from":"已见起点引用","to":"已见终点引用","reverse":false} '
        + DESCRIPTIONS["dependency_route"]
        + "同端重查不会翻页。两端都没查完可改用 dependencies 逐页查。shown 为展示的关系引用，可用 relation 核对。省略时不能把首尾拼成完整路径。",
        '{"more":"续查引用"} 传 next，没有 next 时可换工具。' + DESCRIPTIONS["resume"],
        '{"relation":"关系引用"} ' + DESCRIPTIONS["relation"],
        "objects 为 [引用,类型,名称]，matched_alias 按引用列命中别名，links 为 [引用,源,关系,目标]。返回只覆盖当前可见登记。外部线索只供参考。",
        '结束时给出 {"answer":[{"project":"项目名","via":["关系引用"]}],"unknown":"未查清的具体内容","note":"简短说明依据和范围"}。每个项目附从项目到目标的完整关系引用。空结果用 []。禁止 Markdown。最多 8 次查图。',
    ]
)


class Reader:
    max_calls = 8

    def __init__(self, path, task, case, prefix):
        self.prefix = prefix
        self.path = path
        self.task = task
        self.mode = "limited" if case == "limited" else "full"
        self.page = 2 if case in ("paged", "continuation", "native") else 8
        self.legacy = case in ("paged", "continuation")
        self.continuation = case == "continuation"
        self.scans = 0
        self.objects = {}
        self.links = {}
        self.pending = {}
        self.seq = 0
        self.calls = 0
        self.stopped = False
        self.until = float("inf")

    def __enter__(self):
        self.proc = subprocess.Popen(
            [READER, self.path, self.mode, self.task],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf8",
        )
        self.at = self.request("stamp")["stamp"]
        return self

    def request(self, request):
        self.proc.stdin.write(compact(request) + "\n")
        self.proc.stdin.flush()
        return json.loads(self.proc.stdout.readline())

    def __exit__(self, *args):
        try:
            if not args[0]:
                self.after = self.request("stamp")["stamp"]
                if self.after != self.at:
                    raise RuntimeError("graph changed")
        finally:
            self.proc.stdin.close()
            self.proc.stdout.close()
            if self.proc.wait(timeout=8):
                raise RuntimeError("reader failed")

    def alias(self, lookup, key, tag):
        if key not in lookup:
            lookup[key] = tag + self.prefix + str(len(lookup) + 1)
        return lookup[key]

    @staticmethod
    def resolve(lookup, value):
        for key, alias in lookup.items():
            if alias == value:
                return key
        raise ValueError("unknown reference")

    def prepare(self, d):
        keys = set(d)
        if keys == {"find"} and isinstance(d["find"], str) and 0 < len(d["find"]) <= 60:
            return {"op": "search", "term": d["find"], "limit": self.page}
        if keys == {"exact", "entity"} and all(
            isinstance(v, str) and 0 < len(v) <= 60 for v in d.values()
        ):
            return {
                "op": "resolve_name",
                "term": d["exact"],
                "class": {"entity": d["entity"]},
                "limit": self.page,
            }
        if keys == {"more"} and isinstance(d["more"], str):
            return self.pending.pop(d["more"])
        if keys == {"relation"}:
            return {
                "op": "relation",
                "at": self.at,
                "id": self.resolve(self.links, d["relation"]),
            }
        budget = {"scans": 16, "output": self.page}
        if (
            keys in ({"from", "to"}, {"from", "to", "reverse"})
            and type(d.get("reverse", False)) is bool
        ):
            return {
                "op": "dependency_route",
                "from": {"at": self.at, "id": self.resolve(self.objects, d["from"])},
                "to": {"at": self.at, "id": self.resolve(self.objects, d["to"])},
                "reverse": d.get("reverse", False),
                "budget": budget,
            }
        if keys == {"dependencies", "shared"} and type(d["shared"]) is bool:
            ref = {"at": self.at, "id": self.resolve(self.objects, d["dependencies"])}
            return {
                "op": "dependencies",
                "object": ref,
                "budget": budget,
                "shared": d["shared"],
            }
        if keys in ({"walk", "direction"}, {"walk", "direction", "kinds"}) and d[
            "direction"
        ] in ("incoming", "outgoing"):
            kinds = d.get("kinds", [None])
            if (
                not isinstance(kinds, list)
                or not 1 <= len(kinds) <= 2
                or not all(k is None or isinstance(k, str) for k in kinds)
            ):
                raise ValueError("expected one or two relation filters")
            ref = {"at": self.at, "id": self.resolve(self.objects, d["walk"])}
            return {
                "op": "explore",
                "walk": {
                    "root": ref,
                    "steps": [{"direction": d["direction"], "kind": k} for k in kinds],
                    "repeat": False,
                },
                "budget": budget,
            }
        raise ValueError("invalid action")

    def call(self, d):
        if self.calls >= self.max_calls:
            return {"error": "budget"}
        self.calls += 1
        if self.stopped or time.time() >= self.until:
            self.stopped = True
            return {"error": "stale"}
        try:
            q = self.prepare(d)
        except (TypeError, ValueError, KeyError):
            return {"error": "invalid tool or reference"}
        # Only the host can supply a prior prefix. Never pass it into the kernel.
        prior = q.pop("_prior", None)
        result = self.request({"read": q})
        if "error" in result:
            self.stopped = result["error"] in ("denied", "stale")
            return result
        a = result["answer"]
        self.scans += a["scanned"]
        if a["at"] != self.at:
            self.stopped = True
            return {"error": "stale"}
        self.until = min(self.until, a["until"])
        if q["op"] == "dependency_route":
            # A known endpoint by itself is not evidence. Only issue references
            # to the returned links. Relation can disclose their ends on demand.
            decision = a["decision"]
            connected = decision["connected"] if isinstance(decision, dict) else {}
            return {
                "decision": "connected" if connected else decision,
                "truncated": a["truncated"],
                "shown": [
                    self.alias(self.links, doc["fact"]["id"], "e") for doc in a["facts"]
                ],
                "hops": connected.get("hops"),
                "omitted": connected.get("omitted", 0),
            }
        # Reproduce the original baselines even on a kernel that can resume
        # dependencies. Explore always had native cursors.
        if self.legacy and q["op"] == "dependencies":
            a.pop("cursor", None)
        follow = None
        if self.continuation and q["op"] == "dependencies":
            # A bounded re-read, not a kernel cursor. Revalidate both returned
            # prefixes before disclosing the suffix. Never raise the scan cap.
            nodes, facts = a["nodes"], a["facts"]
            if prior is not None:
                prev_nodes, prev_facts = prior
                if (
                    nodes[: len(prev_nodes)] != prev_nodes
                    or facts[: len(prev_facts)] != prev_facts
                ):
                    self.stopped = True
                    return {"error": "stale"}
                a["nodes"] = nodes[len(prev_nodes) :]
                a["facts"] = facts[len(prev_facts) :]
            if (
                a["truncated"]
                and len(facts) == q["budget"]["output"]
                and len(facts) < 8
                and a["scanned"] < q["budget"]["scans"]
            ):
                follow = {
                    **q,
                    "budget": {**q["budget"], "output": len(facts) + self.page},
                    "_prior": (nodes, facts),
                }
        objects = [
            [
                self.alias(self.objects, n["id"], "n"),
                n["class"]["entity"] if isinstance(n["class"], dict) else n["class"],
                n["name"],
            ]
            for n in a["nodes"]
        ]
        links = []
        for doc in a["facts"]:
            f = doc["fact"]
            links.append(
                [
                    self.alias(self.links, f["id"], "e"),
                    self.objects[f["source"]],
                    f["kind"],
                    self.objects[f["target"]],
                ]
            )
        out = {"objects": objects, "links": links, "truncated": a["truncated"]}
        aliases = {
            self.objects[n["id"]]: n["matched"]
            for n in a["nodes"]
            if n.get("matched") and n["matched"] != n["name"]
        }
        if aliases:
            out["matched_alias"] = aliases
        if a.get("unknown"):
            out["unknown"] = [self.alias(self.objects, i, "n") for i in a["unknown"]]
        if a.get("cursor") or a.get("after") or follow:
            self.seq += 1
            ref = "p" + self.prefix + str(self.seq)
            self.pending[ref] = follow or (
                {"op": "resume", "cursor": a["cursor"], "budget": q["budget"]}
                if a.get("cursor")
                else {**q, "after": a["after"]}
            )
            out["next"] = ref
        return out

    def close_record(self):
        return {
            "before": self.at["revision"],
            "after": self.after["revision"],
            "objects": self.objects,
            "links": self.links,
            "tools": self.calls,
        }
