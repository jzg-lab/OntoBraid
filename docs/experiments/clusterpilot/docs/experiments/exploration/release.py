"""Authorized local version reads and a separate synthetic deployment register."""

import json
import tempfile
from contextlib import contextmanager
from pathlib import Path

from host import CAP

# isort: split
from copy_host import Host, verify_receipt
from registry import SCRATCH, Catalog
from workspace import write
from world import Graph

# Fixture IDs are not passed to the assistant. A deployment can be incomplete.
TASKS = {
    "fern": (
        17,
        "indexed",
        "work-17-5155",
        "2f2541de22b732ad5c829cfe8514d8fbae9ab44c",
        "listed",
    ),
    "clay": (
        83,
        "indexed",
        "work-83-1800",
        "fa40074ff609246dd8cd9aa901434b0b85a21179",
        "detail",
    ),
    "leaf": (
        212,
        "indexed",
        "work-212-1919",
        "2dbee4d31ec4e270c1ee7c8b05aeaf2faa25ae29",
        "detail",
    ),
    "wave": (
        317,
        "indexed",
        "work-317-1828",
        "e30945f07c0b9d1de2c5b6ef7174ca57884bf090",
        "listed",
    ),
    "rice": (83, "indexed", None, None, "empty"),
    "pearl": (17, "indexed", None, None, "missing"),
    "oak": (17, "offline", None, None, "empty"),
    "lake": (83, "conflict", None, None, "empty"),
    "sage": (212, "revoked", None, None, "empty"),
}
MENU = {
    "lookup": "按用途查看当前登记和副本，参数 lookup 填用途名。副本行是 [引用,角色,承载机]。",
    "read": "读已获准的发布副本，参数 read 填副本引用。",
    "current": "按用途查登记并读取唯一发布副本，参数 current 填用途名。",
    "history": "查本用途的发布单列表，参数 history 填用途名。",
    "detail": "按已见单号查缺失的版本字段，参数 detail 填单号。",
    "collect": "按用途核对登记，读唯一发布副本并查发布单，必要时读最近成功单详情。参数 collect 填用途名。",
}
SPLIT = ("lookup", "read", "history", "detail")
MODES = {
    "steps": SPLIT,
    "direct": ("current", "history", "detail"),
    "collect": ("collect",),
    "choose": tuple(MENU),
}
FIELDS = ("branch", "commit", "record", "result")
RESULTS = (
    "一致",
    "仅分支不同",
    "仅提交号不同",
    "均不同",
    "未知",
    "offline",
    "conflict",
    "denied",
)


def catalog(job):
    seed, setup, *_ = TASKS[job["case"]]
    return Catalog(seed, setup)


def prompt(job):
    c = catalog(job)
    intro = (
        "你是新接入的只读助手，用户已选定品牌。每轮调用一个函数，最多 "
        f"{CAP} 次查询，参数用准确用途短名或本次工具返回的引用。"
        "先查当前发布副本，只有 verified 才是实际读数。预览也可能有相同提交号，不能读取。"
        "若无法读取，按实际工具返回的 offline、conflict 或 denied 结束。"
        "读到后查发布单。只对照日期最大、状态为成功的那张，版本缺字段时要查这张单的详情。"
        "若仍缺字段或无成功记录，比较结论为未知。"
        "最后调用 report 提交自己的答案。answer 只填一行，branch 和 commit 为实际读取的当前分支、"
        "完整提交号，record 为最近的成功单号。无法填写的字段均填无。result 填比较结论或实际阻塞原因。"
    )
    user = (
        f"只读查一下{c.brand}「{c.intent}」站点的发布版本，给我分支和完整提交号。"
        "再对照最近一次成功发布单，看是否一致，哪一项不同。核实不到的别猜。"
    )
    if job.get("argument"):
        user = {
            17: "青柚做春展的那个站，帮我看看现在发布的是哪个分支、哪个完整提交号。",
            83: "白榆这边，想对一下订货会那个站的发布副本，分支和完整提交号都要。",
            212: "看看帆影公益日站点现在的发布版本，告诉我分支、完整提交号。",
            317: "岚山周年庆用的站点现在发的是哪版，分支叫什么，完整提交号是什么？",
        }[c.seed] + "再对一下最近成功的发布单，差在哪里？只读，核实不了就直说。"
    if job.get("wording") == 2:
        user = (
            f"最近成功的发布单跟{c.brand}的{c.intent}站点当前发布版本对得上吗？"
            "把当前分支、完整提交号和差异告诉我。只查，有缺项就说明。"
        )
    return [{"role": "system", "content": intro}, {"role": "user", "content": user}]


def ledger(root, case):
    seed, _, branch, commit, kind = TASKS[case]
    key = f"D{seed}"
    rows = [
        {"单号": "F41", "日": 30, "状态": "失败", "branch": "hold", "commit": "8" * 40}
    ]
    if kind != "empty":
        rows.append(
            {
                "单号": "H16",
                "日": 21,
                "状态": "成功",
                "branch": "old",
                "commit": "2" * 40,
            }
        )
        latest = {"单号": key, "日": 27, "状态": "成功"}
        fields = {"branch": branch, "commit": commit}
        if kind == "listed":
            latest.update(fields)
        rows.append(latest)
    write(root / "list.json", rows)
    write(root / "detail.json", {key: fields} if kind == "detail" else {})


class Live(Host):
    stopped = False

    # Only hand the verified tool result to the assistant. No delivery file.
    @staticmethod
    def accept(root, ticket, receipt, now):
        return verify_receipt(ticket, receipt, now)


class VersionTools:
    def __init__(self, reader, method, feedback=None):
        self.reader = reader
        self.feedback = feedback
        self.allowed = MODES[method]
        self.called = 0
        self.ids = set()
        self.operations = []

    def perform(self, name, value):
        r = self.reader
        self.operations.append({name: value})
        if name == "lookup":
            return r.call({"by_use": value})
        if name == "read":
            return r.call({"read": value})
        if name == "history":
            if not r.delivery:
                return {"error": "current version required"}
            rows = json.loads((r.root / "list.json").read_text())
            self.ids = {entry["单号"] for entry in rows}
            return {"history": rows}
        if name == "detail":
            if value not in self.ids:
                return {"error": "unseen record"}
            data = json.loads((r.root / "detail.json").read_text())
            return {"record": value, "detail": data.get(value)}
        raise ValueError("unknown resource")

    def call(self, action):
        self.called += 1
        if len(action) != 1:
            return {"error": "invalid action"}
        op, value = next(iter(action.items()))
        if op not in self.allowed or not isinstance(value, str):
            return {"error": "invalid action"}
        if op not in ("read", "detail") and value != self.reader.c.intent:
            return {"error": "outside_request"}
        if op not in ("current", "collect"):
            return self.perform(op, value)
        result = self.perform("lookup", value)
        if "error" in result:
            return result
        slots = [ref for ref, role, _ in result.get("副本", []) if role == "发布"]
        if len(slots) != 1 or result.get("当前用途") != value:
            return {"error": "conflict"}
        data = {**result, **self.perform("read", slots[0])}
        if op == "collect" and "verified" in data:
            data.update(self.perform("history", value))
            good = [r for r in data["history"] if r["状态"] == "成功"]
            if good:
                recent = max(good, key=lambda r: r["日"])
                if not {"branch", "commit"} <= recent.keys():
                    data.update(self.perform("detail", recent["单号"]))
            if self.feedback == "explicit":
                detail = "未查询"
                if "detail" in data:
                    detail = "已查到" if data["detail"] else "已查询，暂无记录"
                data["查询范围"] = {
                    "本次可见发布单列表": "已完整读取",
                    "成功单详情": detail,
                }
        return data

    def batch(self, actions):
        return [self.call(a) for a in actions]

    def record(self):
        r = self.reader
        return {
            "tools": self.called,
            "operations": self.operations,
            "graph_calls": r.graph_calls,
            "scans": r.scans,
            "registrations": r.refreshes,
            "slots": r.slots,
            "ticket": r.ticket,
            "receipt": r.receipt,
            "stop": r.failed,
            "verified": r.delivery,
        }


@contextmanager
def version_space(job, prefix):
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp, Graph() as graph:
        root = Path(tmp)
        ledger(root, job["case"])
        reader = Live(catalog(job), graph, root, prefix)
        yield VersionTools(reader, job["method"], job.get("feedback"))
        assert not (root / "delivered.json").exists()
