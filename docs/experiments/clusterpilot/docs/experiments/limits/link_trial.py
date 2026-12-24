"""A new assistant manually chooses between reading pages and checking two known objects."""

import argparse
import time

from agent import extend, extract
from common import (
    DESCRIPTIONS,
    LOCAL,
    REMOTE,
    fields,
    local,
    measured,
    remote,
    replay_turn,
    run_batch,
    schedule,
)
from graph import opened
from host import convert
from menu import STRING, STRINGS, fn
from pair import pair_graph
from routes import ask
from verdict import project
from worlds import CASES, STATES, fixture

LIMIT = 512
CAP = 4
SCANS = 64
WIDTH = 16
ADDITIONAL = {
    "crowd_in": (5, 0, 512, "plain"),
    "crowd_out": (5, 512, 0, "plain"),
    "crowd_both": (5, 512, 512, "plain"),
    "gap_in": (5, 0, 512, "gap"),
    "gap_out": (5, 512, 0, "gap"),
    "long": (32, 0, 0, "plain"),
    "border": (64, 0, 0, "plain"),
    "same": (4, 0, 0, "plain"),
}
LABELS = (*CASES, *ADDITIONAL)
MODES = {
    "bound": ("dependency_route",),
    "staged": ("dependency_route",),
    "flat": ("dependency_route",),
    "pages": ("dependencies", "more"),
    "route": ("dependency_route",),
    "choose": ("dependencies", "more", "dependency_route"),
}


def workspace(name):
    if name in CASES:
        return fixture(name, 17)
    g, s, t = pair_graph(*ADDITIONAL[name], seed=17)
    if name == "same":
        a = len(g["nodes"]) + 1
        g["nodes"].append([a, "database", "档案库"])
        g["edges"].append([len(g["edges"]) + 1, s, "requires", a, None])
    return g, s, t


def jobs(on_device=False):
    cells = [
        {"case": case, "method": m}
        for case in LABELS
        for m in ("pages", "route", "choose")
    ]
    return schedule(cells, (LOCAL,) if on_device else REMOTE, 1, 4852)


def options(j):
    tools = []
    for op in MODES[j["method"]]:
        if op == "dependency_route":
            desc = (
                DESCRIPTIONS[op]
                + "decision 的 connected 是依赖，no_path_in_scope 是未见，unknown 是未查完。shown 按顺序列已展示关系号。"
            )
            props = {"from": STRING, "to": STRING, "reverse": {"type": "boolean"}}
            if j["method"] == "bound":
                desc += "两端已选好，只填 reverse。"
                props = {"reverse": {"type": "boolean"}}
        elif op == "dependencies":
            desc = (
                "从项目对象号正查。"
                + DESCRIPTIONS[op]
                + "本工具固定 shared 为假。links 为 [关系号,源,关系,目标]。"
            )
            props = {"project": STRING}
        else:
            desc = DESCRIPTIONS["resume"]
            props = {"next": STRING}
        tools.append(fn(op, desc, fields(props)))
    tools.append(
        fn(
            "report",
            "交卷，via 填展示的证明路径关系号，omitted 填其省略跳数。",
            fields(
                {
                    "state": {"type": "string", "enum": list(STATES)},
                    "via": STRINGS,
                    "omitted": {"type": "integer"},
                }
            ),
        )
    )
    return {"tools": tools, "tool_choice": "required", "parallel_tool_calls": False}


def goal(src, dst):
    system = (
        "你是空会话只读助手。按指定的对象号实际查证，不能猜。只认 requires、has_copy、hosted_on，从项目正向依赖到库。"
        "每次最多返回16条，扫描64条。每轮一个查询，最多四次，另有一次单独的 report。若某端查不完而允许反查，请从另一端再查。"
        "找到路径即是依赖，查全可见登记都没路径是未见，仍不能确认是未查完。via 按项目到库列一条已证实路径上的展示关系号。"
        "connected 即使省略中段也是依赖，保留 omitted，禁止虚构未显示的边。没路径时 via 为空数组，无省略时 omitted 为0。"
    )
    user = f"已选择项目 n{src}、目标库 n{dst}。登记中这个项目依赖这个库吗？在这次预算内尽量查明，附依据。"
    return [{"role": "system", "content": system}, {"role": "user", "content": user}]


class Tools:
    def __init__(self, k, src, dst, method):
        self.k = k
        self.src = src
        self.dst = dst
        self.menu = MODES[method]
        self.method = method
        self.pending = {}
        self.seq = 0
        self.reads = 0
        self.scans = 0

    def call(self, action):
        name, args = action
        if name not in self.menu:
            return {"error": "unknown operation"}
        if name == "dependency_route":
            if self.method in ("bound", "staged", "flat") and set(args) == {"reverse"}:
                args = {**args, "from": f"n{self.src}", "to": f"n{self.dst}"}
            if (
                set(args) != {"from", "to", "reverse"}
                or args["from"] != f"n{self.src}"
                or args["to"] != f"n{self.dst}"
                or type(args["reverse"]) is not bool
            ):
                return {"error": "invalid endpoints"}
            a, _ = ask(self.k, self.src, self.dst, args["reverse"], SCANS, WIDTH)
            result = project(a, self.src, self.dst, "ids")
            if self.method == "flat":
                decision = result["decision"]
                summary = decision["connected"] if isinstance(decision, dict) else {}
                result["decision"] = "connected" if summary else decision
                result["hops"] = summary.get("hops")
                result["omitted"] = summary.get("omitted", 0)
        else:
            if name == "dependencies" and args == {"project": f"n{self.src}"}:
                cursor = None
            elif (
                name == "more"
                and set(args) == {"next"}
                and type(args["next"]) is str
                and args["next"] in self.pending
            ):
                cursor = self.pending.pop(args["next"])
            else:
                return {"error": "unknown reference"}
            a, _ = self.k.query(self.src, WIDTH, SCANS, cursor=cursor, outgoing=True)
            nodes, links = convert(a)
            result = {"nodes": nodes, "links": links, "truncated": a["truncated"]}
            if a["cursor"]:
                self.seq += 1
                ref = f"q{self.seq}"
                self.pending[ref] = a["cursor"]
                result["next"] = ref
        self.reads += 1
        self.scans += a["scans"]
        return result


def run(j, send=None, saved=None, *, sample=workspace, menu=options, tools=Tools):
    g, s, t = sample(j["case"])
    settings = menu(j)
    history = goal(s, t)
    limit = j.get("limit", LIMIT)
    if j.get("format") == "auto":
        settings["tool_choice"] = "auto"
    if j.get("format") == "space":
        form = settings["tools"][-1]["function"]
        form["parameters"]["properties"]["via"] = STRING
        form["description"] += "via 用空格分隔关系号，没有关系号填空字符串。"
    turns = []
    status = "limit"
    with opened(g) as k:
        host = tools(k, s, t, j["method"])
        start = time.monotonic()
        for i in range(CAP + 1):
            if saved is not None:
                turn = replay_turn(saved, i, history, settings, limit)
            else:
                turn = measured(send, j["model"], history, settings, limit, extract)
            turns.append(turn)
            if "error" in turn:
                status = turn["error"]
                break
            action = turn["action"]
            if "report" in action:
                status = "answer"
                break
            if len(action["ask"]) != 1:
                status = "format"
                break
            if i >= CAP:
                break
            reply = [host.call(action["ask"][0])]
            if saved is not None:
                assert reply == turn["reply"]
            else:
                turn["reply"] = reply
            extend(history, action["ask"], reply)
        elapsed = round(1000 * (time.monotonic() - start))
        if saved is not None:
            assert len(saved["turns"]) == len(turns) and saved["status"] == status
            assert saved["reads"] == host.reads and saved["scans"] == host.scans
        return {
            "turns": turns,
            "status": status,
            "reads": host.reads,
            "scans": host.scans,
            "ms": elapsed,
        }


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("tag")
    cli.add_argument("--local", action="store_true")
    args = cli.parse_args()
    run_batch(
        args.tag,
        jobs(args.local),
        run,
        local if args.local else remote(),
        1 if args.local else 3,
    )
