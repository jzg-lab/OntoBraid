"""Exercise the read-only front-end boundary with real fixture references."""

import json
import sys
import tempfile
from pathlib import Path

from common import ROOT

sys.path.insert(0, str(ROOT.parent / "front-agent"))
from adapter import DESCRIPTIONS, TOOLS, Reader
from workspace import SCRATCH, fixture, register, world

sys.path.pop(0)


def term(reader, name):
    matches = reader.call({"find": name})
    assert not matches["truncated"] and len(matches["objects"]) == 1
    return matches["objects"][0][0]


def main():
    assert json.loads(world("read-tools")) == DESCRIPTIONS
    exposed = {
        "search",
        "resolve_name",
        "explore",
        "dependencies",
        "dependency_route",
        "resume",
        "relation",
    }
    assert all(
        TOOLS.count(text) == int(op in exposed) for op, text in DESCRIPTIONS.items()
    )
    pair_description = next(
        line for line in TOOLS.splitlines() if line.startswith('{"from"')
    )
    assert (
        "truncated 为 true 表示尚未查完，不能排除。" in DESCRIPTIONS["dependency_route"]
    )
    assert pair_description.count("truncated 为 true") == 1
    assert "只切换 reverse，from 和 to 保持原值" in pair_description
    assert "同端重查不会翻页" in pair_description
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as d:
        base = Path(d) / "simple"
        fixture(base)
        with Reader(base, "front-type", "limited", "exact") as r:
            q = {"exact": "归档库", "entity": "database"}
            assert r.call(q)["objects"] == [["nexact1", "database", "归档库"]]
            assert not r.call({**q, "entity": "project"})["objects"]
            assert not r.call({**q, "exact": "归档"})["objects"]
            assert not r.call({"exact": "展厅预览", "entity": "project"})["objects"]
            assert "error" in r.call({"exact": "归档库", "entity": 1})
        with Reader(base, "front-pair", "limited", "pair") as r:
            source = term(r, "刊物排版")
            dest = term(r, "归档库")
            assert not r.call({"find": "展厅预览"})["objects"]
            q = {"from": source, "to": dest}
            a = r.call(q)
            assert a == {
                "decision": "connected",
                "hops": 2,
                "omitted": 0,
                "truncated": False,
                "shown": ["epair1", "epair2"],
            }
            assert r.call({**q, "reverse": True}) == a
            assert set(r.objects) == {25, 23}
            assert r.call({"relation": a["shown"][0]})["links"] == [
                ["epair1", source, "has_copy", "npair3"]
            ]
            assert r.call({"relation": a["shown"][1]})["links"] == [
                ["epair2", "npair3", "requires", dest]
            ]
            assert r.call({"from": dest, "to": source}) == {
                "decision": "no_path_in_scope",
                "truncated": False,
                "shown": [],
                "hops": None,
                "omitted": 0,
            }
        with Reader(base, "front-other", "full", "other") as r:
            assert "error" in r.call({"relation": "epair1"})
            assert "error" in r.call({"from": source, "to": dest})
            assert "error" in r.call(
                {"from": term(r, "刊物排版"), "to": term(r, "归档库"), "reverse": 1}
            )
        # The first page cannot settle identity, and a chosen object must
        # retain its identity when the user later sees the complete list.
        twins = Path(d) / "twins"
        assets = [
            (101, "project", "画册"),
            (102, "database", "DC07"),
            (103, "database", "DC070"),
            (104, "service", "DC07"),
            (105, "database", "dc07"),
            (106, "database", "DC07"),
        ]
        register(twins, assets, [(201, 101, "requires", 106)], "setup-busy")
        with Reader(twins, "multiple", "native", "same") as r:
            project = term(r, "画册")
            a = r.call({"exact": "DC07", "entity": "database"})
            assert a["truncated"] and len(a["objects"]) == 2 and a["next"]
            b = r.call({"more": a["next"]})
            assert not b["truncated"] and len(b["objects"]) == 1 and "next" not in b
            assert "error" in r.call({"more": a["next"]})
            matches = a["objects"] + b["objects"]
            assert [r.resolve(r.objects, ref) for ref, _, _ in matches] == [
                102,
                105,
                106,
            ]
            for i, (ref, _, _) in enumerate(matches):
                result = r.call({"from": project, "to": ref, "reverse": True})
                assert result["decision"] == (
                    "connected" if i == 2 else "no_path_in_scope"
                )
        with Reader(base, "native-pages", "native", "pages") as r:
            root = term(r, "归档库")
            page = r.call({"dependencies": root, "shared": True})
            while page["truncated"]:
                page = r.call({"more": page["next"]})
            assert "next" not in page and set(r.links) == {31, 32, 33, 34, 36}
            assert r.calls == 4 and r.scans >= 5
        # The same walk tool may narrow the first hop, then continue from
        # those replicas. A page break must not lose their original IDs.
        branches = Path(d) / "branches"
        assets = [
            (101, "project", "画册"),
            (102, "database", "目标库"),
            (103, "replica", "草稿"),
            (104, "replica", "预览"),
            (105, "replica", "存档"),
            (106, "service", "排版"),
            (107, "service", "无关"),
        ]
        register(
            branches,
            assets,
            [
                (201, 101, "has_copy", 103),
                (202, 101, "has_copy", 104),
                (203, 101, "has_copy", 105),
                (204, 101, "requires", 107),
                (205, 104, "relay", 102),
                (206, 105, "requires", 106),
                (207, 106, "requires", 102),
            ],
            "setup-busy",
        )
        with Reader(branches, "branch-pages", "native", "branch") as r:
            project = term(r, "画册")
            database = term(r, "目标库")
            walk = {"walk": project, "direction": "outgoing"}
            first = r.call({**walk, "kinds": ["has_copy", None]})
            second = r.call({"more": first["next"]})
            assert len(first["links"]) == 2 and second["truncated"]
            third = r.call({"more": second["next"]})
            assert not third["truncated"] and "next" not in third
            assert set(r.links) == {201, 202, 203, 205, 206}
            assert 107 not in r.objects
            assert third["links"] == [
                [r.links[206], r.objects[105], "requires", r.objects[106]]
            ]
            assert (
                r.call({"from": r.objects[104], "to": database})["decision"]
                == "no_path_in_scope"
            )
            proof = r.call({"from": r.objects[105], "to": database})
            assert proof["decision"] == "connected" and proof["shown"] == [
                r.links[206],
                r.links[207],
            ]
            assert "error" in r.call({"more": second["next"]})
        with Reader(branches, "narrow", "native", "narrow") as r:
            walk = {"walk": term(r, "画册"), "direction": "outgoing"}
            page = r.call({**walk, "kinds": ["has_copy"]})
            assert page["truncated"]
            last = r.call({"more": page["next"]})
            assert not last["truncated"] and set(r.links) == {201, 202, 203}
            for invalid in ([], [None] * 3, "has_copy", [1], ["invalid"]):
                assert "error" in r.call({**walk, "kinds": invalid})
        with Reader(base, "incoming-filter", "limited", "narrow") as r:
            root = term(r, "归档库")
            page = r.call(
                {
                    "walk": root,
                    "direction": "incoming",
                    "kinds": ["requires", "has_copy"],
                }
            )
            assert not page["truncated"] and set(r.links) == {31, 33, 34, 36}
            assert 22 not in r.objects
        long = Path(d) / "long"
        assets = [(101, "project", "画册"), (102, "database", "底稿")] + [
            (i, "service", f"节点{i}") for i in range(103, 173)
        ]
        # 57 outgoing leaves plus a four-hop chain. Reverse remains cheap.
        links = [(201 + k, 101, "requires", k + 103) for k in range(57)]
        links.extend(
            [
                (258, 101, "requires", 160),
                (259, 160, "requires", 161),
                (260, 161, "requires", 162),
                (261, 162, "requires", 102),
            ]
        )
        register(long, assets, links, "setup-busy")
        with Reader(long, "front-ends", "native", "route") as r:
            q = {"from": term(r, "画册"), "to": term(r, "底稿")}
            a = r.call(q)
            assert a == {
                "decision": "unknown",
                "truncated": True,
                "shown": [],
                "hops": None,
                "omitted": 0,
            }
            assert r.call({**q, "reverse": True}) == {
                "decision": "connected",
                "truncated": False,
                "hops": 4,
                "omitted": 2,
                "shown": ["eroute1", "eroute2"],
            }
            assert r.links == {258: "eroute1", 261: "eroute2"}
            assert r.call({"relation": "eroute2"})["links"][0][-1] == q["to"]
    print(
        "tool descriptions, name pages, dependencies, direction, scoped walks, references, unknown and omitted OK"
    )


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    main()
