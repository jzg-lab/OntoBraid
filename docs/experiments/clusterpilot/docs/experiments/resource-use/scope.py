"""Task-specific result presentation. Only project complete authorized reverse reads."""

from collections import defaultdict

from pages import PageReader


def paths(answer, root, entity):
    forward = defaultdict(list)
    for doc in answer["facts"]:
        f = doc["fact"]
        forward[f["source"]].append(f["target"])
    keep = {n["id"] for n in answer["nodes"] if n["class"] == {"entity": entity}}
    todo = list(keep)
    while todo:
        node = todo.pop()
        for target in forward[node]:
            if target not in keep:
                keep.add(target)
                todo.append(target)
    keep.add(root)
    return dict(
        answer,
        nodes=[n for n in answer["nodes"] if n["id"] in keep],
        facts=[
            d
            for d in answer["facts"]
            if d["fact"]["source"] in keep and d["fact"]["target"] in keep
        ],
    )


class ScopeReader(PageReader):
    def __init__(self, path, task, case, prefix):
        super().__init__(path, task, "native", prefix)
        self.strategy = case
        self.raw = self.sent = 0
        self.unfinished = {}
        self.complete = set()
        self.note = None

    def prepare(self, d):
        q = super().prepare(d)
        if q["op"] == "dependencies":
            q["budget"] = {"scans": 96, "output": 8 if self.strategy == "eight" else 96}
        return q

    def request(self, data):
        result = super().request(data)
        if "answer" not in result:
            return result
        q = data["read"]
        a = result["answer"]
        root = None
        if q["op"] == "dependencies" and q["shared"]:
            if a["nodes"][0]["class"] != {"entity": "project"}:
                root = q["object"]["id"]
        elif q["op"] == "resume":
            root = self.unfinished.pop(q["cursor"], None)
        if root is None:
            return result
        self.raw += len(a["facts"])
        if a["truncated"]:
            self.unfinished[a["cursor"]] = root
        else:
            self.complete.add(root)
            if self.strategy == "focused" and q["op"] == "dependencies":
                result["answer"] = paths(a, root, "project")
                self.note = {
                    "范围": "可见登记中从项目到该资源的路径",
                    "省略非项目路径关系": len(a["facts"])
                    - len(result["answer"]["facts"]),
                }
        self.sent += len(result["answer"]["facts"])
        return result

    def call(self, d):
        self.note = None
        result = super().call(d)
        if self.note and "error" not in result:
            result["scope"] = self.note
        return result

    def close_record(self):
        return dict(
            super().close_record(),
            raw_links=self.raw,
            shown_links=self.sent,
            complete=[self.objects[i] for i in sorted(self.complete)],
        )
