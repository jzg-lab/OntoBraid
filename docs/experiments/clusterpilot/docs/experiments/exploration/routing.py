"""Independent routing snapshots. Only select evidence, never decide the final states."""

import json

import replica_sites
from sources import CASES as ORIGINAL

CASES = {**ORIGINAL, **replica_sites.CASES}

METHODS = ("select", "bulk", "targeted")
DISCOVERY = ("menu", "linked", "asked")
SEPARATE = (*DISCOVERY, *replica_sites.METHODS)
COPY_RULE = "项目经 has_copy 连到副本，副本再直接或间接依赖该库，也算该项目间接依赖。"
# Synthetic records keyed by the issued object label. No model receives the full table.
FRONT = {
    "春季画册": ["s42", 30, "生效", "归档库"],
    "展厅预览": ["s13", 30, "生效", "新库"],
    "刊物排版": ["s66", 30, "草稿", "归档库"],
}
CHAIN = {
    "海报拼版": ["s33", 30, "生效", "归档库"],
    "录音索引": ["s14", 30, "生效", "归档库"],
    "展会图册": ["s34", 29, "生效", "新库"],
    "印花目录": ["s76", 30, "生效", "新库"],
}
ROUTING = {
    **replica_sites.SNAPSHOTS,
    "studio": FRONT,
    "restricted": FRONT,
    "stock": {"门店盘点": ["s81", 30, "生效", "库存库"]},
    "ledger": {"原料批次": ["s32", 30, "生效", "新库"]},
    "chain": CHAIN,
    "crowd": CHAIN,
    "services": {},
    "revised": {
        "录音索引": ["s21", 30, "生效", "归档库"],
        "样张裁切": ["s91", 30, "草稿", "归档库"],
    },
}
OPTIONS = {
    **{m: ("graph", "log", "change", "snapshot") for m in SEPARATE},
    "select": ("bundle", "snapshot"),
    "bulk": ("all_sources",),
    "targeted": ("check_gaps",),
}
DESCRIPTIONS = {
    "graph": "按准确库名读完可见依赖图。objects 为 [引用,类型,名称]，links 为 [引用,源,关系,目标]。requires 表示依赖，has_copy 表示有副本。truncated 为真表示图不全。",
    "log": "按准确库名查运行记录，project 可选，限定项目名。行是 [记录号,项目,日,事件]。",
    "change": "按准确库名查变更单，project 可选，限定项目名。行是 [记录号,项目,日,事件]。",
    "snapshot": "按图里已见的项目名查日终路由，返回 [记录号,日,状态,去向] 或空。仅当事件无法确定状态时，第30天生效的路由可补证。指向原库为在用，指向新库为已迁，补证成立时只引用路由号。草稿、旧记录或空不能用。",
}
HINT = {
    "bundle": "取目标库的登记图、运行记录和变更单。参数为准确库名。",
    "snapshot": "从日终路由台账查一个已见项目。参数为准确项目名。",
    "all_sources": "取目标库的登记图、运行记录、变更单和可见登记项目的日终路由。参数为准确库名。",
    "check_gaps": "取目标库的登记图、运行记录、变更单，程序为仍未决的项目查询日终路由。参数为准确库名。",
}


def goal(job, cap):
    system = (
        "你是新接入的只读助手。根据本次工具实际返回，自主核实。"
        f"每轮最多三个查询，合计最多 {cap} 次。"
        "范围为可见登记中所有直接和间接依赖目标库的项目，包括已迁项目。"
        "每个 project 一行，服务和副本不是项目，登记外不补入。"
        "事件只认第24到30天的访问成功、完成回切（在用）和完成切走（已迁）。"
        "取最新有效日的全部有效记录，同日冲突或无有效事件且无补证则为未知。"
        "最后单独调用 report，via 依次列从项目到库的完整关系引用，proof 列判定依据的记录号。"
        "同日冲突未解决保留双方引用，无证据用空数组。没有项目时 answer 为空数组，outside 一律填未知。"
    )
    request = (
        f"{CASES[job['case']].target}要搬家了，帮我把涉及的项目找全。"
        "每个项目怎么连过来的，现在还用不用，依据是什么？只读，能核实的尽量核实，拿不准的说未知。"
    )
    if job["method"] == "asked":
        request += "记得核对运行记录和变更单，仍不能确定的项目再查日终路由。"
    return [{"role": "system", "content": system}, {"role": "user", "content": request}]


def instructions(job):
    c = CASES[job["case"]]
    return (
        (
            "三表按上述规则仍为未知的项目必须另核日终路由。routes 按项目列 [记录号,日,状态,去向]，"
            "空值表示已查无记录。只有第30天生效的路由可用于补证。去向为原库代表在用，"
            "指向新库代表已迁，补证成立时 proof 只填该路由记录号。草稿、旧快照或无记录，"
            "保留原有未知和原引用。三表已有定论的沿用原结论和原引用。"
        ),
        (
            f"帮我核对一下{c.target}迁移涉及哪些直接和间接项目，附路径。"
            "按登记和近期记录判断现在还用不用。有疑点再看看日终路由，没证据的留未知。只读。"
        ),
    )


def unresolved(project, raw):
    latest = 0
    destinations = set()
    for _, name, day, event in raw["log"] + raw["change"]:
        if name != project or not 24 <= day <= 30 or day < latest:
            continue
        if event not in ("访问成功", "完成回切", "完成切走"):
            continue
        if day > latest:
            destinations.clear()
            latest = day
        destinations.add(event == "完成切走")
    return len(destinations) != 1


class Routing:
    def __init__(self, base, name, method):
        self.base = base
        self.reader = base.reader
        self.method = method
        self.allowed = OPTIONS[method]
        self.seen = []
        self.called = 0
        self.lookups = []
        self.file = base.root / "routing.json"
        records = {
            k: v
            for k, v in ROUTING[name].items()
            if not (CASES[name].limited and k == "展厅预览")
        }
        self.file.write_text(json.dumps(records))

    def inspect(self, title):
        self.lookups.append(title)
        return json.loads(self.file.read_text()).get(title)

    def call(self, item):
        self.called += 1
        if self.method in SEPARATE and "snapshot" not in item:
            raw = self.base.call(item)
            if "graph" in raw and not raw["graph"]["truncated"]:
                self.seen = [p for _, k, p in raw["graph"]["objects"] if k == "project"]
                if self.method == "linked":
                    raw["可查资料"] = {
                        self.base.target: ["log", "change"],
                        **{p: ["snapshot"] for p in self.seen},
                    }
                if self.method == "paths":
                    from guided import project_paths

                    raw["登记项目路径"] = project_paths(raw["graph"])
            return raw
        if len(item) != 1:
            return {"error": "invalid action"}
        op, arg = next(iter(item.items()))
        if op not in self.allowed or not isinstance(arg, str):
            return {"error": "invalid action"}
        if op == "snapshot":
            if arg not in self.seen:
                return {"error": "not an observed project"}
            return {"routes": {arg: self.inspect(arg)}}
        raw = self.base.call({"bundle": arg})
        if "error" in raw or raw["graph"]["truncated"]:
            return raw
        self.seen = [p for _, k, p in raw["graph"]["objects"] if k == "project"]
        if op in ("check_gaps", "all_sources"):
            raw["routes"] = {
                p: self.inspect(p)
                for p in self.seen
                if op == "all_sources" or unresolved(p, raw)
            }
        return raw

    def batch(self, actions):
        return [self.call(a) for a in actions]

    def record(self):
        return dict(self.base.record(), tools=self.called, route_lookups=self.lookups)
