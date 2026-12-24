"""A narrower two-turn interface for a local assistant, with no answer key."""

import random
from collections import defaultdict, deque

from host import compact
from routing import CASES, COPY_RULE
from sources import question

VIEWS = ("tables", "explained", "timeline")

PICK = "从本次可见名称里选出用户要查的数据库。只填 bundle 字段。选不出来就选跳过。"
RULES = """请根据下面的三份工具资料作答。只列从 project 到目标库可达的项目，每个一次。登记决定名单，包含已迁的项目。via 填项目到库的全部关系编号，按顺序填写。objects 是 [引用,类型,名称]，links 是 [关系编号,源,类型,目标]。
log 和 change 是 [记录号,项目,日,事件]。只看第24至30天（含）的访问成功、完成回切、完成切走。每个项目按两张表中最新有效日判断。成功访问或完成回切为在用，完成切走为已迁，同日相反为未知。proof 填这一天的所有有效记录号。无有效记录填未知，proof 用空数组。outside 是可见登记之外，填未知。
answer 每行填 project 项目名、via、state 状态、proof。没有项目时 answer 用空数组。"""


def choices(job):
    case = CASES[job["case"]]
    names = ["归档库", "库存库" if case.shape == "small" else "账目库"]
    if case.shape == "copies":
        names = [case.target, "异地存档"]
    random.Random(case.seed + 86).shuffle(names)
    return [*names, "跳过"]


def start(job):
    return [
        {"role": "system", "content": PICK + compact(choices(job))},
        {"role": "user", "content": question(CASES[job["case"]])},
    ]


def schema(job, picking):
    def obj(props):
        return {
            "type": "object",
            "properties": props,
            "required": list(props),
            "additionalProperties": False,
        }

    if picking:
        form = obj(
            {
                "ask": {
                    "type": "array",
                    "items": obj({"bundle": {"enum": choices(job)}}),
                    "minItems": 1,
                    "maxItems": 1,
                }
            }
        )
    else:
        text = {"type": "string"}
        refs = {"type": "array", "items": text, "maxItems": 12}
        row = obj(
            {
                "project": text,
                "via": refs,
                "state": {"enum": ["在用", "已迁", "未知"]},
                "proof": refs,
            }
        )
        form = obj(
            {"answer": {"type": "array", "items": row, "maxItems": 12}, "outside": text}
        )
    return {
        "response_format": {
            "type": "json_schema",
            "json_schema": {
                "name": "select_database" if picking else "migration_report",
                "strict": True,
                "schema": form,
            },
        }
    }


def project_paths(g):
    """Read only the completed visible subgraph. Return one directed path per project."""
    if g["truncated"]:
        raise ValueError("incomplete graph")
    nodes = {i: (k, n) for i, k, n in g["objects"]}
    root = g["objects"][0][0]
    incoming = defaultdict(list)
    for link, source, _, dest in g["links"]:
        incoming[dest].append((link, source))
    queue = deque([root])
    paths = {root: []}
    while queue:
        dest = queue.popleft()
        for link, source in incoming[dest]:
            if source not in paths:
                paths[source] = [link, *paths[dest]]
                queue.append(source)
    return [
        {"project": title, "via": paths[ref]}
        for ref, (kind, title) in nodes.items()
        if kind == "project" and ref in paths
    ]


def grouped(raw):
    g = raw["graph"]
    if g["truncated"]:
        return raw
    projects = project_paths(g)
    kept = set()
    for item in projects:
        kept.update(item["via"])
        for table in ("log", "change"):
            item[table] = [entry for entry in raw[table] if entry[1] == item["project"]]
    return {
        "目标库": g["objects"][0][2],
        "可见登记项目": projects,
        "省略的非路径关系数": len(g["links"]) - len(kept),
        "未匹配项目的台账行数": sum(
            len(raw[k]) - sum(len(p[k]) for p in projects) for k in ("log", "change")
        ),
    }


def timeline(raw):
    view = grouped(raw)
    if "可见登记项目" not in view:
        return compact(view)
    projects = view["可见登记项目"]
    lines = [
        f"目标库 {view['目标库']}，可见登记项目共 {len(projects)} 个。",
        f"另有非路径关系 {view['省略的非路径关系数']} 条，未匹配项目的台账记录 {view['未匹配项目的台账行数']} 条。",
    ]
    for item in projects:
        lines.append(f"project {item['project']}，via {compact(item['via'])}")
        records = [
            (day, table, ref, event)
            for table in ("log", "change")
            for ref, _, day, event in item[table]
        ]
        for day, table, ref, event in sorted(records, key=lambda r: -r[0]):
            lines.append(f"  {table} 第{day}天 {event}，记录号 {ref}")
    return "\n".join(lines)


def finish(job, reply):
    method = job["method"]
    view = compact(grouped(reply) if method == "grouped" else reply)
    rules = RULES
    if method in ("explained", "timeline"):
        rules += "\n" + COPY_RULE
    if method == "timeline":
        view = timeline(reply)
    return [
        {"role": "system", "content": rules},
        {
            "role": "user",
            "content": question(CASES[job["case"]]) + "\n" + view,
        },
    ]
