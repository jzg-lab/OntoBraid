"""Deterministic synthetic source and a narrow Python adapter over the Rust kernel."""

import json
import random
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PROJECTS = ["官网", "文档站", "结算服务", "分析台", "工单系统", "图片库"]
HOSTS = ["东京机", "大阪机", "首尔机", "香港中继"]
MODES = ("full", "lazy", "hybrid")
TASKS = ("stable", "switch", "reverse", "offline")


def dumps(x):
    return json.dumps(x, ensure_ascii=False, separators=(",", ":"))


def obj(uid, kind, name):
    return dict(type="object", id=uid, name=name, **{"class": {"entity": kind}})


def link(uid, src, kind, dst):
    return {"type": "link", "id": uid, "source": src, "kind": kind, "target": dst}


def purpose(uid, live):
    return {
        "type": "attribute",
        "object": uid,
        "field": "用途",
        "value": "发布" if live else "预览",
    }


class HostFault(ValueError):
    pass


class Graph:
    def __init__(self, cwd=None):
        self.proc = subprocess.Popen(
            [str(ROOT / "target/debug/cognition-lab")],
            cwd=cwd,
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            encoding="utf-8",
        )

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.proc.stdin.close()
        self.proc.stdout.close()
        if self.proc.wait(timeout=5):
            raise RuntimeError("host failed")

    def query(self, op, **args):
        self.proc.stdin.write(dumps(dict(op=op, **args)) + "\n")
        self.proc.stdin.flush()
        data = json.loads(self.proc.stdout.readline())
        if isinstance(data, dict) and "fault" in data:
            raise HostFault(data["fault"])
        return data

    def store(self, fs):
        if fs:
            self.query("write", facts=fs)
        return len(fs)

    def overview(self):
        r = self.query("overview")
        assert not r["truncated"]
        return [[n["id"], n["name"], n["class"]["entity"]] for n in r["nodes"]]

    def nearby(self, uid):
        found = []
        for direction in ("incoming", "outgoing"):
            data = self.query(
                "walk", id=uid, steps=[{"direction": direction, "kind": None}]
            )
            assert not data["truncated"]
            names = {n["id"]: n["name"] for n in data["nodes"]}
            for d in data["facts"]:
                f = d["fact"]
                other = f["target"] if f["source"] == uid else f["source"]
                found.append([f["source"], f["kind"], f["target"], names[other]])
        return found

    def role(self, uid):
        f = self.query("details", id=uid).get("fields", {}).get("用途")
        return f["value"]["fact"]["value"] if f else None


class World:
    def __init__(self, seed, task):
        rng = random.Random(seed)
        ids = iter(rng.sample(range(100, 999), 22))
        self.host = {h: next(ids) for h in HOSTS}
        self.project = {p: next(ids) for p in PROJECTS}
        self.devices = [obj(i, "device", h) for h, i in self.host.items()]
        self.parts = {}
        self.previous = {}
        self.live = {}
        self.task = task
        self.slot = {}
        for n, (p, i) in enumerate(self.project.items()):
            h = self.host[HOSTS[n % 3]]
            a, b = next(ids), next(ids)
            self.parts[p] = [
                obj(i, "project", p),
                link(i, i, "relay", self.host[HOSTS[-1]]),
            ]
            for slot in (a, b):
                self.parts[p].extend(
                    [
                        obj(slot, "replica", f"副本{slot}"),
                        link(slot, i, "has_copy", slot),
                        link(slot + 1000, slot, "hosted_on", h),
                    ]
                )
                self.slot[slot] = (p, h)
            self.previous[p] = rng.choice([a, b])
            self.live[p] = self.previous[p]
            if task == "switch" and p == PROJECTS[0]:
                self.live[p] = a + b - self.previous[p]
        self.answer = (
            [self.project[p] for p in self.at_host(HOSTS[0])]
            if task == "reverse"
            else []
            if task == "offline"
            else [self.live[PROJECTS[0]]]
        )

    def at_host(self, h):
        return [
            p
            for p in self.project
            if any(row == (p, self.host[h]) for row in self.slot.values())
        ]

    def attributes(self, p, record):
        return [
            purpose(s, s == record[p])
            for s, (name, h) in self.slot.items()
            if name == p
        ]

    def begin(self, g, mode):
        self.loaded = set()
        fs = self.devices.copy()
        for p, part in self.parts.items():
            if mode != "lazy":
                self.loaded.add(p)
                fs += part
            if mode == "full":
                fs += self.attributes(p, self.previous)
        return g.store(fs)

    def sync(self, g, name):
        if self.task == "offline":
            return {"登记": "暂不可用"}, 0
        ps = [name] if name in self.project else self.at_host(name)
        fs = []
        result = []
        for p in ps:
            if p not in self.loaded:
                fs += self.parts[p]
                self.loaded.add(p)
            fs += self.attributes(p, self.live)
            result.append([p, self.project[p]])
        return {"当前登记完整范围": name, "项目": result}, g.store(fs)

    def check(self, g, slot):
        if slot not in self.slot:
            return "not_replica"
        p, h = self.slot[slot]
        try:
            return g.query(
                "check",
                id=slot,
                project=self.project[p],
                host=h,
                grants=[f"slot-{s}" for s in self.slot],
            )
        except HostFault:
            return "unverified"
