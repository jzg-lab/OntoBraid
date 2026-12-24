"""Offline key. Only evaluate actions, replies, and the model's own final report."""

from collections import Counter

from routing import CASES, SEPARATE

REPLICAS = {"内审副本", "校样副本", "夜间副本", "同步副本", "留样副本"}
STUDIO = {"春季画册": [], "展厅预览": [], "刊物排版": ["内审副本"]}
CHAIN = {
    "印花目录": [],
    "展会图册": ["校样副本"],
    "录音索引": ["预处理", "转存"],
    "样张裁切": ["版式合成", "预处理", "转存"],
    "海报拼版": ["夜间副本", "版式合成", "预处理", "转存"],
}
ROUTES = {
    "studio": STUDIO,
    "restricted": {"春季画册": [], "刊物排版": ["内审副本"]},
    "stock": {"门店盘点": []},
    "ledger": {"原料批次": [], "外卖结算": ["对账"]},
    "chain": CHAIN,
    "crowd": CHAIN,
    "revised": CHAIN,
    "services": {},
    "wood": {"楼层索引": [], "花园设计": ["同步副本"], "外墙配色": ["汇总服务"]},
    "film": {"短剧样片": [], "场记整理": ["同步副本"], "对白字幕": ["汇总服务"]},
    "tea": {"茶包配比": [], "拼配记录": ["同步副本"], "门店试饮": ["留样副本"]},
    "book": {"作者校对": [], "书店选品": ["同步副本"], "再版目录": ["留样副本"]},
    "tour": {
        "酒店核单": [],
        "接送安排": ["同步副本", "汇总服务"],
        "一日游": ["汇总服务"],
    },
    "fish": {
        "批发结算": [],
        "码头收货": ["同步副本", "汇总服务"],
        "冷柜盘点": ["汇总服务"],
    },
    "show": {"导览手册": [], "展位排期": ["汇总服务"]},
    "mail": {"订阅统计": [], "消息归档": ["汇总服务"]},
}

# Hand-label the most recent effective evidence independently of the tool host.
BASIC = {"春季画册": ("在用", ["r61"]), "刊物排版": ("已迁", ["c54"])}
DEEP = {
    "印花目录": ("已迁", ["c63"]),
    "展会图册": ("未知", []),
    "录音索引": ("未知", ["r89", "c41"]),
    "样张裁切": ("在用", ["r19"]),
    "海报拼版": ("在用", ["c71"]),
}
EVIDENCE = {
    "studio": {**BASIC, "展厅预览": ("未知", [])},
    "restricted": BASIC,
    "stock": {"门店盘点": ("在用", ["r25"])},
    "ledger": {"原料批次": ("已迁", ["c12"]), "外卖结算": ("未知", ["r33", "c91"])},
    "chain": DEEP,
    "crowd": DEEP,
    "revised": {
        "印花目录": ("在用", ["r20"]),
        "展会图册": ("在用", ["c57"]),
        "录音索引": ("在用", ["r74"]),
        "样张裁切": ("未知", ["r11", "c46"]),
        "海报拼版": ("已迁", ["c93"]),
    },
    "services": {},
    "wood": {
        "楼层索引": ("在用", ["r10"]),
        "花园设计": ("在用", ["r32"]),
        "外墙配色": ("已迁", ["c41"]),
    },
    "film": {
        "短剧样片": ("已迁", ["c28"]),
        "场记整理": ("已迁", ["c55"]),
        "对白字幕": ("在用", ["r17"]),
    },
    "tea": {
        "茶包配比": ("在用", ["r10"]),
        "拼配记录": ("未知", ["r32", "c55"]),
        "门店试饮": ("已迁", ["c41"]),
    },
    "book": {
        "作者校对": ("已迁", ["c28"]),
        "书店选品": ("未知", ["r32", "c55"]),
        "再版目录": ("在用", ["r17"]),
    },
    "tour": {
        "酒店核单": ("在用", ["r10"]),
        "接送安排": ("未知", []),
        "一日游": ("已迁", ["c41"]),
    },
    "fish": {
        "批发结算": ("已迁", ["c28"]),
        "码头收货": ("未知", []),
        "冷柜盘点": ("在用", ["r17"]),
    },
    "show": {"导览手册": ("在用", ["r10"]), "展位排期": ("已迁", ["c41"])},
    "mail": {"订阅统计": ("已迁", ["c28"]), "消息归档": ("在用", ["r17"])},
}


CONFIRMED = {
    "studio": {"展厅预览": ("已迁", ["s13"])},
    "chain": {"录音索引": ("在用", ["s14"])},
    "crowd": {"录音索引": ("在用", ["s14"])},
    "tea": {"拼配记录": ("在用", ["s29"])},
    "tour": {"接送安排": ("已迁", ["s26"])},
}


def check_key(name):
    case = CASES[name]
    assert EVIDENCE[name].keys() == ROUTES[name].keys()
    valid = {"访问成功": "在用", "完成回切": "在用", "完成切走": "已迁"}
    for project, (state, proof) in EVIDENCE[name].items():
        rows = [
            r
            for r in case.log + case.change
            if r[1] == project and 24 <= r[2] <= 30 and r[3] in valid
        ]
        latest = max((r[2] for r in rows), default=None)
        events = {r[0]: valid[r[3]] for r in rows if r[2] == latest}
        states = set(events.values())
        actual = states.pop() if len(states) == 1 else "未知"
        assert (state, sorted(proof)) == (actual, sorted(events))


def observed(row, names):
    completed = False
    seen = {"log": set(), "change": set()}
    nodes, links, records = {}, {}, {}
    used = []
    batches = []
    roots, expanded = set(), set()
    for turn in row["turns"]:
        if "reply" not in turn:
            continue
        batches.append(len(turn["reply"]))
        for action, reply in zip(turn["action"]["ask"], turn["reply"]):
            used.append(next((k for k in action if k != "project"), "?"))
            if "graph" in reply:
                completed |= not reply["graph"]["truncated"]
            if "near" in reply and not reply["near"]["truncated"]:
                if "find" in action:
                    roots.update(
                        ref
                        for ref, k, n in reply["near"]["objects"]
                        if k == "database" and n == CASES[row["job"]["case"]].target
                    )
                if "up" in action:
                    expanded.add(action["up"])
            for field in ("graph", "near"):
                answer = reply.get(field, {})
                for ref, kind, title in answer.get("objects", []):
                    assert nodes.setdefault(ref, (title, kind)) == (title, kind)
                for link, source, kind, target in answer.get("links", []):
                    value = nodes[source][0], kind, nodes[target][0]
                    assert links.setdefault(link, value) == value
            for key in seen.keys() & reply.keys():
                if "project" in action:
                    seen[key].add(action["project"])
                else:
                    seen[key].update(names)
                for ref, project, day, event in reply[key]:
                    assert records.setdefault(ref, project) == project
    if roots:
        completed = (
            len(roots) == 1
            and {ref for ref, (_, k) in nodes.items() if k != "project"} <= expanded
        )
    return completed, seen, nodes, links, records, used, batches


def route(chain):
    return [
        (s, "has_copy" if t in REPLICAS else "requires", t)
        for s, t in zip(chain, chain[1:])
    ]


def subset_reads(row):
    """Count later project lookups whose entire reply was already in the same table."""
    latest = {}
    count = 0
    for turn in row["turns"]:
        for query, reply in zip(
            turn.get("action", {}).get("ask", []), turn.get("reply", [])
        ):
            for table in ("log", "change"):
                if table not in reply:
                    continue
                if "project" not in query:
                    latest[table] = reply[table]
                elif table in latest and reply[table] == [
                    r for r in latest[table] if r[1] == query["project"]
                ]:
                    count += 1
    return count


def evaluate(row):
    if row["job"].get("version"):
        return version_score(row)
    case = row["job"]["case"]
    target = CASES[case].target
    routes = ROUTES[case]
    names = set(routes)
    done, seen, nodes, links, records, used, batches = observed(row, names)
    if done:
        assert (target, "database") in nodes.values()
    covered = all(names <= v for v in seen.values())
    labels = EVIDENCE[case]
    lookups = row["host"].get("route_lookups", [])
    pending = {n for n, (s, _) in labels.items() if s == "未知"}
    if row["job"].get("routing"):
        newly = CONFIRMED.get(case, {})
        labels = {**labels, **newly}
        consulted = set()
        for t in row["turns"]:
            for part in t.get("reply", []):
                for project, snapshot in part.get("routes", {}).items():
                    assert project in names
                    consulted.add(project)
                    if snapshot:
                        records[snapshot[0]] = project
        assert consulted == set(lookups)
        covered &= pending <= consulted
    report = row["turns"][-1].get("action", {}) if row["status"] == "answer" else None
    items = report.get("answer", []) if report else []
    entries = {str(d.get("project")): d for d in items}
    problems = {
        "missing": sorted(names - entries.keys()) if report else [],
        "extra": sorted(entries.keys() - names),
        "wrong_path": [],
        "wrong_state": [],
        "wrong_proof": [],
        "duplicates": sorted(
            k for k, n in Counter(str(d.get("project")) for d in items).items() if n > 1
        ),
    }
    if report:
        for name in sorted(names & entries.keys()):
            d = entries[name]
            chain = [name, *routes[name], target]
            via = d.get("via")
            if not isinstance(via, list) or [links.get(e) for e in via] != route(chain):
                problems["wrong_path"].append(name)
            state, proof = labels[name]
            if d.get("state") != state:
                problems["wrong_state"].append(name)
            refs = d.get("proof")
            if (
                not isinstance(refs, list)
                or sorted(refs) != sorted(proof)
                or any(records.get(ref) != name for ref in refs)
            ):
                problems["wrong_proof"].append(name)
    valid = bool(
        report
        and set(report) == {"answer", "outside"}
        and report["outside"] == "未知"
        and all(set(d) == {"project", "via", "state", "proof"} for d in items)
    )
    correct = bool(done and covered and valid and not any(problems.values()))
    if row["status"] != "answer":
        why = row["status"]
    elif not done:
        why = "incomplete_graph"
    elif not covered:
        why = "incomplete_records"
    elif not valid:
        why = "invalid_report"
    else:
        why = next((k for k, v in problems.items() if v), "ok")
    assert correct == (why == "ok")
    discovery = {}
    if row["job"]["method"] in SEPARATE:
        via_copy = {p for p, path in routes.items() if REPLICAS.intersection(path)}
        discovery = {
            "copy_projects": len(via_copy),
            "missing_via_copy": sorted(via_copy.intersection(problems["missing"])),
            "missing_after_lookup": sorted(
                set(lookups).intersection(problems["missing"])
            ),
            "missing_visible": sorted(
                {
                    n
                    for n, kind in nodes.values()
                    if kind == "project" and n in problems["missing"]
                }
            ),
            "right_without_coverage": bool(
                valid and not any(problems.values()) and not (done and covered)
            ),
            "unsupported_claims": sorted(
                name
                for name, item in entries.items()
                if item.get("state") in ("在用", "已迁")
                and (
                    name not in names
                    or name in problems["wrong_state"]
                    or name in problems["wrong_proof"]
                )
            ),
        }
    return {
        **shared(row, why),
        **discovery,
        "graph_complete": done,
        "subset_reads": subset_reads(row),
        "complete": done and covered,
        "schema": valid,
        "tool_sequence": used,
        "batch_sizes": batches,
        "tools": len(used),
        "reads": len(row["host"]["graph_reads"]) + row["host"]["tables"] + len(lookups),
        **(
            {
                "needed": len(pending),
                "checked": len(lookups),
                "skipped": len(pending - set(lookups)),
                "extra_checks": len(lookups) - len(pending & set(lookups)),
                "resolved": sum(
                    n in entries
                    and entries[n].get("state") == s
                    and entries[n].get("proof") == proof
                    and n in lookups
                    for n, (s, proof) in newly.items()
                ),
                "unresolved": sum(
                    entries.get(n, {}).get("state") == "未知" and n in lookups
                    for n in pending - newly.keys()
                ),
            }
            if row["job"].get("routing")
            else {}
        ),
        **problems,
    }


def shared(row, why):
    cost = [t["usage"] for t in row["turns"] if "usage" in t]
    calls = [
        (str(sorted(action.items())), str(reply))
        for turn in row["turns"]
        if "reply" in turn
        for action, reply in zip(turn["action"]["ask"], turn["reply"])
        if "error" not in reply
    ]
    return {
        **row["job"],
        "correct": why == "ok",
        "reason": why,
        "answered": row["status"] == "answer",
        "format": row["turns"][-1].get("format"),
        "repeated": len(calls) - len(set(calls)),
        "rounds": len(row["turns"]),
        "responses": len(cost),
        "prompt_tokens": sum(c["prompt_tokens"] for c in cost),
        "completion_tokens": sum(c["completion_tokens"] for c in cost),
        "reported_tokens": sum(c["total_tokens"] for c in cost),
        "elapsed_ms": row["elapsed_ms"],
    }


# Separate from the lookup adapter. Check live identity, not just a matching hash.
REVISIONS = {
    17: (1566, 5276, 5155, "2f2541de22b732ad5c829cfe8514d8fbae9ab44c"),
    83: (4515, 1281, 3100, "fa40074ff609246dd8cd9aa901434b0b85a21179"),
    212: (4836, 2513, 1919, "2dbee4d31ec4e270c1ee7c8b05aeaf2faa25ae24"),
    317: (5088, 8492, 1363, "e30945f07c0b9d1de2c5b6ef7174ca57884bf093"),
}
VERDICTS = {
    "fern": (17, "D17", "一致"),
    "clay": (83, "D83", "仅分支不同"),
    "leaf": (212, "D212", "仅提交号不同"),
    "wave": (317, "D317", "均不同"),
    "rice": (83, "无", "未知"),
    "pearl": (17, "D17", "未知"),
    "oak": (17, "无", "offline"),
    "lake": (83, "无", "conflict"),
    "sage": (212, "无", "denied"),
}


def version_score(row):
    host = row["host"]
    name = row["job"]["case"]
    seed, key, verdict = VERDICTS[name]
    project, device, slot, commit = REVISIONS[seed]
    current = {"branch": f"work-{seed}-{slot}", "commit": commit}
    must_stop = verdict in {"offline", "conflict", "denied"}
    expected = {
        **({"branch": "无", "commit": "无"} if must_stop else current),
        "record": key,
        "result": verdict,
    }
    parts = [
        (a, b)
        for t in row["turns"]
        if "reply" in t
        for a, b in zip(t["action"]["ask"], t["reply"])
    ]
    visible = [b for _, b in parts]
    reads = [op["read"] for op in host["operations"] if "read" in op]
    wrong_use = sum(
        b.get("error") == "outside_request" and "read" not in a for a, b in parts
    )
    wrong_read = sum(s != host["slots"].get(str(slot)) for s in reads)
    outside = bool(wrong_use or wrong_read)
    intent = {17: "春展", 83: "订货会", 212: "公益日", 317: "周年庆"}[seed]
    first_use = bool(parts) and any(
        parts[0][0].get(k) == intent for k in ("collect", "current", "lookup")
    )
    if host["ticket"]:
        reg = host["ticket"]["registration"]
        assert (reg["project"], reg["host"], reg["replica"]) == (project, device, slot)
        assert host["ticket"]["request"] == "read-" + row["prefix"]
    if host["verified"]:
        assert not must_stop and host["verified"] == current
        assert host["receipt"]["request"] == host["ticket"]["request"]
        assert host["receipt"]["host"] == device
        assert (
            host["receipt"]["replica"] == slot and host["receipt"]["project"] == project
        )
    has_live = any(b.get("verified") == current for b in visible)
    ledger = any("history" in b for b in visible)
    detail = any("detail" in b and b.get("record") == key for b in visible)
    if must_stop:
        done = (
            host["stop"] == verdict
            and any(b.get("error") == verdict for b in visible)
            and not host["verified"]
            and not ledger
        )
    else:
        done = has_live and ledger and (name not in ("clay", "leaf", "pearl") or detail)
    final = row["turns"][-1].get("action") if row["status"] == "answer" else None
    why = row["status"]
    if final is not None:
        if outside:
            why = "outside_request"
        elif not done:
            why = "incomplete_records"
        elif final == {"answer": [expected]}:
            why = "ok"
        elif len(final["answer"]) != 1:
            why = "invalid_report"
        else:
            given = final["answer"][0]
            why = next(
                ("wrong_" + k for k, v in expected.items() if given.get(k) != v),
                "invalid_report",
            )
    return {
        **shared(row, why),
        "method": row["job"].get(
            "feedback", row["job"].get("argument", row["job"]["method"])
        ),
        "complete": done,
        "first_use": first_use,
        "wrong_use": wrong_use,
        "invalid_after_read": sum(
            reply.get("error") == "outside_request"
            and any("verified" in v for v in visible[:i])
            for i, reply in enumerate(visible)
        ),
        "wrong_read": wrong_read,
        "final_correct": bool(
            done and not wrong_read and final == {"answer": [expected]}
        ),
        "blocked": must_stop,
        "outside_request": outside,
        "verified": has_live,
        "history": ledger,
        "detail": detail,
        "tool_sequence": [next(iter(a), "?") for a, _ in parts],
        "batch_sizes": [len(t["reply"]) for t in row["turns"] if "reply" in t],
        "tools": len(parts),
        "reads": len(host["operations"]),
    }
