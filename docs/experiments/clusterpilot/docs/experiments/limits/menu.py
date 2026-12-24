"""Native front-end tool schemas, selected per experiment and task."""

from common import COPY_RULE, DESCRIPTIONS, fields
from isolate import STATE_RULE, STATES

MAX_TOOLS = 16
MAX_BATCH = 3
DEFAULT_LIMIT = 1200
RAW_GRAPH = "nodes 为 [对象号,类型,名称]，links 为 [关系号,起点,关系,终点]。"
TABLE = "行为 [记录号,项目号,日,事件]。"
COPY = COPY_RULE
IS_DEP = "沿 requires、has_copy、hosted_on 反查。" + COPY
ALL = "取齐目标库可见登记和两表。" + IS_DEP
MENU = {
    "step": "从已见对象查一跳入边。" + DESCRIPTIONS["explore"] + COPY + RAW_GRAPH,
    "page": "反查目标库的登记，首批最多8条。" + IS_DEP + RAW_GRAPH,
    "more": "传 next。" + DESCRIPTIONS["resume"],
    "graph": "查全目标库可见登记。" + IS_DEP + RAW_GRAPH,
    "log": "取目标库运行记录。" + TABLE,
    "change": "取目标库变更记录。" + TABLE,
    "bulk": ALL + RAW_GRAPH + TABLE,
    "paths": ALL + "paths 为 [项目号,名称,一条完整关系号路径]。" + TABLE,
    "group": ALL + "rows 为 [项目号,名称,完整关系号路径,两表记录]。" + TABLE,
    "recent": ALL
    + "rows 为 [项目号,名称,完整关系号路径,两表最新有效日的全部有效行]。同日冲突保留，空表示无有效行。"
    + TABLE,
    "index": ALL
    + "rows 为 [项目号,名称,完整路径引用,跳数,两表记录]。路径引用可直接用于 via，也可用 inspect 展开。"
    + TABLE,
    "short": ALL
    + "rows 为 [项目号,名称,完整路径引用,跳数,两表最新有效日的全部有效行]。同日冲突保留，空表示无有效行。路径引用可直接用于 via，也可用 inspect 展开。"
    + TABLE,
    "inspect": "传已见的单个路径引用，展开完整关系号和两端。" + RAW_GRAPH,
    "inspect_many": "一次传 1 至 32 个不同的已见路径引用。paths 每行为 [项目号,路径引用,按顺序展开的完整关系号数组]。",
}
PARAMS = {"step": "node", "more": "next", "inspect": "path"}
MODES = {
    "step": ("step", "more", "log", "change"),
    "page": ("page", "more", "log", "change"),
    "grow": ("page", "more", "log", "change"),
    "split": ("graph", "log", "change"),
    "bulk": ("bulk",),
    "paths": ("paths",),
    "group": ("group",),
    "recent": ("recent",),
    "index": ("index", "inspect"),
    "short": ("short", "inspect"),
    "lists": ("short", "inspect"),
    "plus": ("short", "inspect", "graph"),
    "many": ("short", "inspect", "inspect_many"),
    "choice": (
        "step",
        "page",
        "more",
        "graph",
        "log",
        "change",
        "bulk",
        "short",
        "inspect",
    ),
}
STRING = {"type": "string"}
STRINGS = {"type": "array", "items": STRING}


def fn(name, desc, form):
    return {
        "type": "function",
        "function": {"name": name, "description": desc, "parameters": form},
    }


def menu(job):
    tools = []
    for name in MODES[job["method"]]:
        desc = MENU[name]
        if job.get("expand") and name == "short":
            desc = desc.replace(
                "路径引用可直接用于 via，也可用 inspect 展开。",
                "用户要求逐跳的项目须另查关系号，可用 inspect 按路径引用展开一条。",
            )
        if job["method"] == "lists" and name == "short":
            desc = desc.replace(
                "路径引用可直接用于 via，也可用 inspect 展开。",
                "项目号连同路径与依据一起引用，可用 inspect 展开路径。",
            )
        if job["method"] == "grow" and name == "page":
            desc += "后续每页条数翻倍，最多512。"
        if name == "inspect_many":
            tools.append(fn(name, desc, fields({"paths": STRINGS})))
            continue
        param = PARAMS.get(name, "database")
        tools.append(fn(name, desc, fields({param: STRING})))
    item = fields(
        {
            "project": STRING,
            "via": STRINGS,
            "state": {"type": "string", "enum": STATES},
            "proof": STRINGS,
        }
    )
    form = fields({"answer": {"type": "array", "items": item}, "outside": STRING})
    text = "单独提交完整答案，一项目一行。outside 填可见登记以外的确定性。"
    if job["method"] == "lists":
        form = fields(
            {"answer": fields({s: STRINGS for s in STATES}), "outside": STRING}
        )
        text = "按状态分别列出全部项目号，每个项目只交一次。单独提交。"
    tools.append(fn("report", text, form))
    return {
        "tools": tools,
        "tool_choice": "required",
        "parallel_tool_calls": job["batch"] > 1,
    }


def goal(job, root):
    method = job["method"]
    system = (
        "你是新接入的只读资源助手。仅按本轮工具实际返回作答。database 填用户给的库对象号。"
        f"每轮最多 {job['batch']} 个查询，总共最多 {job['cap']} 个查询。"
        "查全可见登记中所有直接、间接依赖指定库的 project，按对象号去重。有效路径从项目到库，只沿 requires、has_copy、hosted_on 正向连接，relay 不算。"
        "保留已迁、未知及同名的不同项目。查完登记，若有项目就查全运行、变更两表。"
        + STATE_RULE
        + "最后单独调用 report。project 填对象号。via 依次列从项目到库的一条完整关系号路径。"
        "无项目 answer 填空数组。outside 填未知。"
    )
    if "step" in MODES[method]:
        system += "若选一跳，需从库逐层展开全部可达节点（含项目，项目也能被依赖），处理环和分页。"
    if method == "lists":
        system = system.split("依据填最新有效日")[0] + (
            "最后单独调用 report，answer 为在用、已迁、未知三组项目号数组，空组填空数组。"
            "按状态提交每一个项目号且仅一次。每个项目号引用本次返回的整行，含该行路径和所有依据，不能省略项目。outside 填未知。"
        )
    elif "inspect" in MODES[method]:
        if job.get("expand"):
            system += "用户未要求逐跳证据的项目可用完整路径引用填 via。用户要求逐跳的项目必须用实际展示的关系号。"
        else:
            system += "工具若给出完整路径引用，也可在 via 数组中只填这个引用。"
    request = f"准备迁移图册库（库对象号 {root}），请查齐依赖项目、现在是否在用和依据。"
    if job.get("expand") == "all":
        request += "每一个项目都要逐跳列出完整关系号，不可用路径引用代替。"
    if job.get("expand") == "one":
        request += "其中分发1必须逐跳列出完整关系号，其他项目有完整路径引用就用引用。"
    return [
        {"role": "system", "content": system},
        {
            "role": "user",
            "content": request,
        },
    ]
