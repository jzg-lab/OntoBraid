"""Synthetic facts, independent current registration, and local checkout fixtures."""

import json
import random
import subprocess
from pathlib import Path

from workspace import compact, write
from world import link, obj

ROOT = Path(__file__).resolve().parent
SCRATCH = ROOT / "scratch"
TARGET = ROOT / "target/release/target"
SEEDS = (17, 83, 212, 317)
BRANDS = (
    "青柚",
    "白榆",
    "帆影",
    "岚山",
    "晴野",
    "鸣沙",
    "棠溪",
    "山麦",
    "松针",
    "赤陶",
)
USES = ("春展", "订货会", "公益日", "周年庆", "招募", "沙龙")
VARIANTS = ("hidden", "current", "moved", "unrelated", "indexed")
BLOCKED = ("offline", "conflict", "revoked")


class Catalog:
    def __init__(self, seed, case):
        rng = random.Random(seed)
        self.seed, self.case = seed, case
        pos = SEEDS.index(seed)
        self.brand = BRANDS[pos]
        self.intent = USES[pos]
        self.group = 901 + pos
        self.concept = 980 + pos
        self.facts, self.copies, self.inventory, self.live = [], {}, {}, {}
        self.labels = {}
        ids = iter(rng.sample(range(1000, 9000), 350))
        hosts = [next(ids) for _ in range(50)]
        self.facts.extend(obj(h, "device", f"机位{k + 1}") for k, h in enumerate(hosts))
        for j, brand in enumerate(BRANDS):
            group = 901 + j
            self.facts.append(
                {
                    "type": "object",
                    "id": group,
                    "class": "group",
                    "name": brand + "站点",
                }
            )
            projects = sorted(next(ids) for _ in range(10))
            names = rng.sample(range(10, 100), 10)
            for i, project in enumerate(projects):
                host = hosts[j * 5 + i % 5]
                self.labels[project] = (
                    f"站点-{names[i]}" if i < 6 else f"后台-{names[i]}"
                )
                self.facts.append(obj(project, "project", self.labels[project]))
                if i < 6:
                    self.connect(group, "member", project)
                self.connect(project, "relay", hosts[(j * 5 + 4) % 50])
                slots = sorted([next(ids), next(ids)])
                self.copies[project] = slots
                self.live[project] = rng.choice(slots)
                for slot in slots:
                    self.inventory[slot] = {
                        "project": project,
                        "replica": slot,
                        "host": host,
                        "service_key": f"slot-{slot}",
                        "node": "node",
                        "generation": 1,
                        "version": 1,
                        "until": 45,
                    }
                    self.facts.append(obj(slot, "replica", f"副本{slot}"))
                    self.connect(project, "has_copy", slot)
                    self.connect(slot, "hosted_on", host)
            if j == pos:
                self.candidates = projects[:6]
        # Only the independent registry knows today's bindings. Vary the
        # position within the sorted group, not the visibility of the group.
        remaining = [u for u in USES if u != self.intent]
        rng.shuffle(remaining)
        remaining.insert((0, 2, 4, 5)[pos], self.intent)
        self.assignments = dict(zip(self.candidates, remaining))
        current = self.candidates[remaining.index(self.intent)]
        self.previous = self.candidates[(remaining.index(self.intent) + 1) % 6]
        if case == "conflict":
            self.assignments[self.previous] = self.intent
        self.hint = (
            self.intent if case != "unrelated" else self.assignments[self.previous]
        )
        self.facts.append(
            {
                "type": "object",
                "id": self.concept,
                "class": "concept",
                "name": self.brand + "·" + self.hint + "入口",
            }
        )
        member = self.previous if case in ("moved", "unrelated") else current
        self.connect(member, "concept_of", self.concept)
        if case == "expired":
            self.facts[-1]["until"] = 19
        self.show = case not in ("hidden", "indexed", "offline", "conflict", "revoked")
        self.indexed = case == "indexed" or case in BLOCKED
        self.grants = [f"slot-{self.live[p]}" for p in self.candidates]

    def connect(self, s, kind, d):
        self.facts.append(link(10000 + len(self.facts), s, kind, d))

    def match(self, use):
        if self.case == "offline":
            return None
        return [p for p, label in self.assignments.items() if use == label]

    def checkout(self, root, slot):
        record = self.inventory[slot]
        git = root / record["service_key"] / ".git"
        refs = git / "refs/heads"
        refs.mkdir(parents=True)
        # Intentionally equal commits for both checkouts, distinct branches.
        branch = f"work-{self.seed}-{slot}"
        commit = f"{random.Random(record['project'] + self.seed * 10000).getrandbits(160):040x}"
        (git / "HEAD").write_text(f"ref: refs/heads/{branch}\n")
        (refs / branch).write_text(commit + "\n")

    def receiver(self, root):
        slots = [s for p in self.candidates for s in self.copies[p]]
        for slot in slots:
            self.checkout(root, slot)
        write(
            root / "receiver.json",
            {
                "now": 21,
                "floor": 2 if self.case == "revoked" else 1,
                "copies": [self.inventory[s] for s in slots],
                "grants": self.grants,
            },
        )

    @staticmethod
    def sample(root, request):
        return json.loads(
            subprocess.check_output(
                [TARGET], cwd=root, input=compact(request), text=True, timeout=10
            )
        )
