"""Isolated, read-only tools. Never imports a grader or emits the final decision."""

import json
import sys
import tempfile
import time
from contextlib import contextmanager
from pathlib import Path

import replica_sites
import routing
from sources import ledgers, question

ROOT = Path(__file__).resolve().parent
sys.path[1:1] = [
    str(ROOT.parent / n) for n in ("front-agent", "cognition", "resource-use")
]

from adapter import Reader
from pages import setup
from workspace import SCRATCH, compact, write

__all__ = [
    "CAP",
    "HOPS",
    "METHODS",
    "ROOT",
    "SCOPES",
    "TOOLS",
    "compact",
    "messages",
    "width",
    "workspace",
]

METHODS = ("page", "split", "batch", "bundle", "free")
HOPS = ("onehop", "branches")
CAP = 18
TOOLS = {
    "page": '{"page":"库名"} 从库名开始反查所有登记依赖的第一页。',
    "more": '{"more":"next的值"} 读下一页，页内引用可指向前页对象。',
    "walk": '{"walk":"对象引用","direction":"incoming或outgoing"} 查此对象的一跳入边或出边。',
    "relation": '{"relation":"关系引用"} 核对已见的关系。',
    "graph": '{"graph":"库名"} 程序反查该库的所有可见依赖并合并各页。',
    "log": '{"log":"库名"} 查该库运行记录。可加字段 "project":"项目名" 限定项目。',
    "change": '{"change":"库名"} 查该库变更单。可加字段 "project":"项目名" 限定项目。',
    "bundle": '{"bundle":"库名"} 程序合并依赖图各页，并取该库运行记录和变更单。',
}
BASE = tuple(TOOLS)
TOOLS.update(
    {
        "find": '{"find":"库名"} 按名称定位目标库，只返回该库。',
        "up": '{"up":"对象引用"} 只查本轮已见对象的直接入边和源节点。',
    }
)
SCOPES = {
    **routing.OPTIONS,
    "page": ("page", "more", "walk", "relation", "log", "change"),
    "split": ("graph", "log", "change"),
    "batch": ("graph", "log", "change"),
    "bundle": ("bundle",),
    "free": BASE,
    **{m: ("find", "up", "log", "change") for m in HOPS},
}


def width(method):
    return (
        3 if method in ("batch", "free", "branches", "select", *routing.SEPARATE) else 1
    )


def messages(case, method):
    definitions = routing.HINT if method in routing.METHODS else TOOLS
    menu = "\n".join(definitions[k] for k in SCOPES[method])
    amount = "1 到 3" if width(method) == 3 else "1"
    prompt = f"""你是刚接入的只读资源助手。独立查证，只根据本任务工具实际返回作答。每轮只输出一个 JSON 对象，不加 Markdown。
查询格式 {{"ask":[工具对象]}}，每轮可放 {amount} 个工具对象，整个任务最多 {CAP} 个。库名用用户指定的准确名称。可用工具如下。
{menu}
返回按请求顺序。graph 是登记反查，objects 为 [引用,类型,名称]，links 为 [引用,源,关系,目标]。requires 是依赖，has_copy 是有副本。truncated 为真就还没查完。每个 project 从项目沿有向边走到目标库，服务或副本不是项目。名单按全部可见登记，切走也要列，不能拿台账补登记外项目。
有登记项目时，须核对每个项目的 log 和 change。台账每行是 [记录号,项目,日,事件]，只认第24到30天（含）的访问成功、完成回切（在用）、完成切走（已迁）。按两表最新有效日判断。同日相反为未知。proof 仅列最新有效日全部有效记录号，冲突也要列全。无有效事件报未知，proof 为空。
最终直接输出 {{"answer":[{{"project":"项目名","via":["关系引用"],"state":"在用或已迁或未知","proof":["记录号"]}}],"outside":"未知"}}。via 从项目到库依次列完整关系引用。每个项目一次，查完无项目用空数组。outside 表示可见登记以外无法确认。"""
    return [
        {"role": "system", "content": prompt},
        {"role": "user", "content": question(case)},
    ]


class ReadOnly(Reader):
    max_calls = 22  # the Rust process accepts 24 requests including two stamps

    def __init__(self, path, task, case, prefix):
        super().__init__(path, task, "limited" if case.limited else "full", prefix)
        self.reads = []

    def request(self, data):
        result = super().request(data)
        if "read" in data:
            self.reads.append(
                [data["read"]["op"], result.get("answer", {}).get("scanned", 0)]
            )
        return result


class Tools:
    def __init__(self, reader, root, case, method):
        self.reader = reader
        self.root = root
        self.target = case.target
        self.method = method
        self.cursors = {}
        self.called = 0
        self.tables = 0

    def graph(self, join):
        hit = self.reader.call({"find": self.target})
        if "error" in hit:
            return hit
        refs = [i for i, k, n in hit["objects"] if n == self.target and k == "database"]
        if hit["truncated"] or len(refs) != 1:
            return {"error": "ambiguous or unavailable"}
        page = self.reader.call({"dependencies": refs[0], "shared": True})
        if "error" in page:
            return page
        if join:
            while page.get("next"):
                extra = self.reader.call({"more": page.pop("next")})
                if "error" in extra:
                    return extra
                for field in ("objects", "links", "unknown"):
                    if field in extra:
                        page.setdefault(field, []).extend(extra[field])
                page["truncated"] = extra["truncated"]
                if extra.get("next"):
                    page["next"] = extra["next"]
        return self.wrap("graph", page)

    def wrap(self, name, data):
        if "error" in data:
            return data
        if data.get("next"):
            self.cursors[data["next"]] = name
        return {name: data}

    def table(self, name, project):
        self.tables += 1
        rows = json.loads((self.root / (name + ".json")).read_text(encoding="utf8"))
        if project is not None:
            rows = [row for row in rows if row[1] == project]
        return {name: rows}

    def call(self, action):
        self.called += 1
        if self.reader.stopped or time.time() >= self.reader.until:
            self.reader.stopped = True
            return {"error": "stale"}
        keys = set(action) & set(SCOPES[self.method])
        if len(keys) != 1:
            return {"error": "invalid tool"}
        op = keys.pop()
        arg = action[op]
        if not isinstance(arg, str) or not arg or len(arg) > 80:
            return {"error": "invalid argument"}
        if op == "walk" and set(action) == {"walk", "direction"}:
            return self.wrap("near", self.reader.call(action))
        if len(action) != 1 and not (
            op in ("log", "change")
            and set(action) == {op, "project"}
            and isinstance(action["project"], str)
            and action["project"]
        ):
            return {"error": "invalid arguments"}
        if op == "more":
            kind = self.cursors.pop(arg, None)
            return (
                self.wrap(kind, self.reader.call(action))
                if kind
                else {"error": "invalid cursor"}
            )
        if op == "relation":
            return self.wrap("near", self.reader.call(action))
        if op == "up":
            return self.wrap(
                "near", self.reader.call({"walk": arg, "direction": "incoming"})
            )
        if arg != self.target:
            return {"error": "outside selected database"}
        if op == "find":
            return self.wrap("near", self.reader.call({"find": arg}))
        if op in ("page", "graph", "bundle"):
            out = self.graph(op != "page")
            if op == "bundle" and "error" not in out:
                for name in ("log", "change"):
                    out.update(self.table(name, None))
            return out
        if op in ("log", "change"):
            return self.table(op, action.get("project"))
        return {"error": "invalid tool"}

    def batch(self, actions):
        out = []
        for action in actions:
            out.append(self.call(action))
            if self.reader.stopped or out[-1].get("error") == "budget":
                break
        return out

    def record(self):
        return dict(
            self.reader.close_record(),
            tools=self.called,
            graph_reads=self.reader.reads,
            tables=self.tables,
            scans=self.reader.scans,
        )


@contextmanager
def workspace(job, prefix):
    if job.get("version"):
        from release import version_space

        with version_space(job, prefix) as session:
            yield session
        return
    case = routing.CASES[job["case"]]
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as folder:
        root = Path(folder)
        if case.shape == "copies":
            replica_sites.setup(root / "data", job["case"])
        else:
            setup(root / "data", case.shape, case.seed)
        for name, rows in ledgers(case).items():
            write(root / (name + ".json"), rows)
        with ReadOnly(root / "data", "explore-" + prefix, case, prefix) as reader:
            if job.get("routing"):
                mode = "split" if job["method"] in routing.SEPARATE else "bundle"
                yield routing.Routing(
                    Tools(reader, root, case, mode), job["case"], job["method"]
                )
                return
            yield Tools(
                reader, root, case, "bundle" if job.get("guided") else job["method"]
            )
