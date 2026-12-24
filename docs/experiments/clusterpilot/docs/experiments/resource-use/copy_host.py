"""A narrow read adapter. No registry paths, service grants or grading keys go to the model."""

import json
import re

from workspace import write
from world import HostFault


def verify_receipt(ticket, receipt, now):
    """Check a response without publishing it or inferring any version."""
    reg = ticket["registration"]
    expected = dict(
        request=ticket["request"],
        service=reg["service_key"],
        **{
            k: reg[k]
            for k in ("replica", "project", "host", "generation", "version", "node")
        },
    )
    rev = receipt.get("revision")
    observed = receipt.get("observed")
    if (
        set(receipt) != set(expected) | {"observed", "revision"}
        or any(receipt.get(k) != v for k, v in expected.items())
        or type(observed) is not int
        or not 20 <= observed <= now < min(ticket["until"], reg["until"])
        or not isinstance(rev, dict)
        or set(rev) != {"branch", "commit"}
        or not isinstance(rev["branch"], str)
        or not re.fullmatch(r"[a-zA-Z0-9-]{1,80}", rev["branch"])
        or not isinstance(rev["commit"], str)
        or not re.fullmatch(r"[a-f0-9]{40}", rev["commit"])
    ):
        return None
    return rev


def deliver(root, ticket, receipt, now):
    """Historical experiment only. The current read-only trial has no file sink."""
    rev = verify_receipt(ticket, receipt, now)
    if rev is None:
        return None
    dest = root / "delivered.json"
    write(dest, rev)
    return json.loads(dest.read_text())


class Host:
    accept = staticmethod(deliver)

    def __init__(self, catalog, graph, root, prefix):
        self.c = c = catalog
        self.g = graph
        self.root = root
        self.prefix = prefix
        c.receiver(root)
        graph.store(c.facts)
        self.graph_calls = self.scans = self.tools = self.refreshes = 0
        self.slots = {}
        self.bound = {}
        self.delivery = self.receipt = self.ticket = None
        self.failed = None
        members = self.walk(c.group, "outgoing", "member")
        self.projects = {
            str(p["id"]): f"p{prefix}{i + 1}" for i, p in enumerate(members)
        }
        self.hint = "c" + prefix if c.show else None
        self.start = {
            "站点": [[self.projects[str(n["id"])], n["name"]] for n in members]
        }
        if c.show:
            data = self.g.query("details", id=c.concept)
            self.graph_calls += 1
            self.scans += data["scanned"]
            self.start["可选分类"] = [self.hint, data["nodes"][0]["name"]]

    def walk(self, item, direction, kind):
        result = self.g.query(
            "walk", id=item, steps=[{"kind": kind, "direction": direction}]
        )
        self.scans += result["scanned"]
        self.graph_calls += 1
        if result["truncated"]:
            raise RuntimeError("fixture truncated")
        return result["nodes"][1:]

    def inspect(self, project):
        self.refreshes += 1
        if self.c.case == "offline":
            return self.stop("offline")
        use = self.c.assignments[project]
        copies = self.walk(project, "outgoing", "has_copy")
        if {n["id"] for n in copies} != set(self.c.copies[project]):
            return self.stop("conflict")
        items = []
        for n in copies:
            slot = n["id"]
            host = self.c.inventory[slot]["host"]
            hosts = self.walk(slot, "outgoing", "hosted_on")
            if len(hosts) != 1 or hosts[0]["id"] != host:
                return self.stop("conflict")
            alias = self.slots.setdefault(
                str(slot), f"r{self.prefix}{len(self.slots) + 1}"
            )
            self.bound[alias] = (project, slot, host)
            items.append(
                [
                    alias,
                    "发布" if slot == self.c.live[project] else "预览",
                    hosts[0]["name"],
                ]
            )
        return {"项目": self.projects[str(project)], "当前用途": use, "副本": items}

    def stop(self, reason):
        self.failed = reason
        return {"error": reason}

    def read(self, alias):
        project, slot, host = self.bound[alias]
        # Bind the service request to the explicit user scope and the fresh
        # registration. No answer file or historical membership participates.
        matches = self.c.match(self.c.intent)
        if matches is None:
            return self.stop("offline")
        if len(matches) != 1:
            return self.stop("conflict")
        if project not in matches or self.c.live[project] != slot:
            return {"error": "outside_request"}
        try:
            self.ticket = dict(
                self.g.query(
                    "check",
                    id=slot,
                    project=project,
                    host=host,
                    grants=self.c.grants,
                    ticket=True,
                ),
                request="read-" + self.prefix,
            )
        except HostFault as err:
            return self.stop(str(err))
        self.receipt = self.c.sample(self.root, self.ticket)
        if "error" in self.receipt:
            return self.stop(self.receipt["error"])
        self.delivery = self.accept(self.root, self.ticket, self.receipt, 22)
        if self.delivery is None:
            return self.stop("unverified")
        return {"verified": self.delivery}

    def call(self, action):
        if self.tools >= 8 or self.failed or self.delivery:
            return {"error": "finished"}
        self.tools += 1
        if len(action) != 1:
            return {"error": "invalid_tool"}
        tool, ref = next(iter(action.items()))
        if not isinstance(ref, str):
            return {"error": "invalid_reference"}
        if tool == "members" and ref == self.hint:
            targets = self.walk(self.c.concept, "incoming", "concept_of")
            return {"归类成员": [self.projects[str(n["id"])] for n in targets]}
        if tool == "inspect" and ref in self.projects.values():
            return self.inspect(
                next(int(k) for k, v in self.projects.items() if v == ref)
            )
        if tool == "by_use" and self.c.indexed:
            targets = self.c.match(ref)
            if targets is None:
                return self.stop("offline")
            if not targets:
                return {"匹配": []}
            if len(targets) > 1:
                return self.stop("conflict")
            return self.inspect(targets[0])
        if tool == "read" and ref in self.bound:
            return self.read(ref)
        return {"error": "invalid_reference"}

    def audit(self):
        return {
            "projects": self.projects,
            "slots": self.slots,
            "graph_calls": self.graph_calls,
            "scans": self.scans,
            "registry_reads": self.refreshes,
            "tools": self.tools,
            "ticket": self.ticket,
            "receipt": self.receipt,
            "delivery": self.delivery,
            "stop": self.failed,
            "concept_usage": self.g.query("usage"),
        }
