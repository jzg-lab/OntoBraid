"""Independent audit of every project, event reference and directed edge in a bundle."""

import argparse
from collections import Counter

import bundle_trial as trial
from bundles import Grouped, fixture
from common import REMOTE, SESSIONS, compact, digest, read
from graph import opened
from oracle import claims, reachable


def submitted(row):
    if row["status"] != "answer":
        return None
    action = row["turns"][-1]["action"]
    return trial.submitted(row["job"], action)


def validate(grouped, g, root, ledgers, report):
    nodes, links, _ = reachable(g, root)
    expectations = claims(nodes, ledgers)
    event_index = {v[0]: v for source in ledgers.values() for v in source}
    assert len(event_index) == sum(map(len, ledgers.values()))
    edge_index = {
        f"e{k}": [f"e{k}", f"n{s}", kind, f"n{t}"] for k, s, kind, t in links.values()
    }
    if not grouped.covered:
        assert grouped.project_report(report) is None and not grouped.map
        return None, {}, {}
    assert grouped.host.full and grouped.host.tables == {"change", "log"}
    projection = grouped.summary
    assert (
        projection["projects"] == len(expectations) and projection["truncated"] is False
    )
    groups = projection["groups"]
    assert (
        len({tuple(types) for _, _, types in groups}) == len(groups) == len(grouped.map)
    )
    assert [tag for tag, _, _ in groups] == list(grouped.map)
    expected_states = {}
    lines = {}
    for tag, count, kinds in groups:
        members = grouped.map[tag]
        assert len(members) == count > 0
        for key, title, path, proof in members:
            assert (
                key not in lines
                and key in expectations
                and nodes[int(key[1:])][2] == title
            )
            center = key
            seen = {key}
            for edge in path:
                assert (
                    edge_index[edge[0]] == edge
                    and edge[1] == center
                    and edge[3] not in seen
                )
                center = edge[3]
                seen.add(center)
            assert center == f"n{root}"
            state, refs = expectations[key]
            assert sorted(proof) == sorted(event_index[r] for r in refs)
            assert sorted({event_index[r][3] for r in refs}) == kinds
            assert expected_states.setdefault(tag, state) == state
            lines[key] = [key, title, state, path, proof]
    assert lines.keys() == expectations.keys()
    rows = grouped.project_report(report)
    if rows is not None:
        assert len(rows) == len(lines) and len({r[0] for r in rows}) == len(rows)
        for r in rows:
            assert r[:2] + r[3:] == lines[r[0]][:2] + lines[r[0]][3:]
    return rows, expected_states, lines


def replay(raw):
    j = raw["job"]
    g, root, ledgers, _ = fixture(j)
    with opened(g) as k:
        grouped = Grouped(k, j, root, ledgers)
        trial.play(j, grouped, saved=raw)
        rows, states, lines = validate(grouped, g, root, ledgers, submitted(raw))
    item = score(raw)
    assert item["success"] == (rows is not None and rows == sorted(lines.values()))
    if rows is not None:
        assert item["bad_state"] == sum(r[2] != lines[r[0]][2] for r in rows)
        assert item["bad_groups"] == sum(
            v["state"] != states[v["group"]] for v in submitted(raw)["answer"]
        )
    return rows


def score(row):
    h = row["host"]
    j = row["job"]
    projection = h["projection"]
    answer = submitted(row)
    required = (
        {tag: (n, events) for tag, n, events in projection["groups"]}
        if projection
        else {}
    )
    missing = set(required)
    bad_groups = bad_state = duplicates = extra = 0
    valid = bool(
        h["coverage"]
        and isinstance(answer, dict)
        and set(answer) == {"answer", "outside"}
        and answer["outside"] == "未知"
        and isinstance(answer["answer"], list)
    )
    if valid:
        for entry in answer["answer"]:
            if (
                not isinstance(entry, dict)
                or set(entry) != {"group", "state"}
                or type(entry.get("group")) is not str
                or entry.get("state") not in ("在用", "已迁", "未知")
            ):
                valid = False
                continue
            key = entry["group"]
            if key not in required:
                extra += 1
                continue
            if key not in missing:
                duplicates += 1
                continue
            missing.remove(key)
            count, events = required[key]
            active = bool(set(events) & {"完成回切", "访问成功"})
            removed = "完成切走" in events
            expect = "未知" if active == removed else ("在用" if active else "已迁")
            if entry["state"] != expect:
                bad_groups += 1
                bad_state += count
    complete = bool(valid and not missing and not duplicates and not extra)
    assert complete == (h["rendered"] is not None)
    usage = [t["usage"] for t in row["turns"] if "usage" in t]
    return {
        **j,
        "n": row["n"],
        "success": complete and bad_groups == 0,
        "status": row["status"],
        "report": answer is not None,
        "complete": complete,
        "missing_groups": len(missing) if answer is not None else None,
        "duplicates": duplicates,
        "extra_groups": extra,
        "bad_groups": bad_groups,
        "bad_state": bad_state,
        "model_calls": len(row["turns"]),
        "usage_count": len(usage),
        "tokens": sum(u["total_tokens"] for u in usage),
        "ms": row["ms"],
        "actions": [
            x[0]
            for t in row["turns"]
            if t.get("reply")
            for x in t["action"]["ask"][: len(t["reply"])]
        ],
        **{
            k: h[k]
            for k in (
                "projects",
                "groups",
                "bytes",
                "output_bytes",
                "tools",
                "pages",
                "reads",
                "scans",
                "coverage",
                "ledger_bytes",
            )
        },
    }


def verify_inputs():
    base = {}
    tally = Counter()
    for j in sorted(
        (j for j in trial.jobs(False) if j["model"] == REMOTE[0]),
        key=lambda r: r["change"] != "none",
    ):
        g, root, ledgers, target = fixture(j)
        with opened(g) as k:
            grouped = Grouped(k, j, root, ledgers)
            results = trial.dispatch(grouped, [["collect", {"database": f"n{root}"}]])
            if j["axis"] == "projects" and j["size"] == 24576:
                assert (
                    results == [{"error": "page_cap"}]
                    and not grouped.covered
                    and not grouped.map
                )
                assert len(grouped.host.pages) == 256 and grouped.host.lookups == 0
                tally["page_cap"] += 1
                continue
            assert not grouped.host.fail
            _, states, lines = validate(grouped, g, root, ledgers, None)
            # Test the boundary using an offline synthetic report, never a model call.
            answer = [{"group": tag, "state": state} for tag, state in states.items()]
            correct = {"answer": answer, "outside": "未知"}
            assert grouped.project_report(correct) == sorted(lines.values())
            assert grouped.project_report(dict(correct, outside="已知")) is None
            assert (
                grouped.project_report(
                    dict(correct, answer=answer + [{"group": "no", "state": "未知"}])
                )
                is None
            )
            assert grouped.project_report(None) is None
            if answer:
                assert grouped.project_report(dict(correct, answer=answer[1:])) is None
                assert (
                    grouped.project_report(dict(correct, answer=answer + answer[:1]))
                    is None
                )
                key = answer[0]["group"]
                expanded = []
                start = 0
                while start is not None:
                    item = grouped.expand(key, start)
                    assert len(item["rows"]) <= 8
                    expanded += item["rows"]
                    start = item["next"]
                assert expanded == grouped.map[key]
            tally["complete"] += 1
            tally["projects"] += len(lines)
            if j["axis"] == "projects" and j["size"] in (96, 4096):
                key = (j["size"], j["seed"])
                if target is None:
                    base[key] = lines
                    continue
                old = base[key]
                assert old.keys() == lines.keys()
                assert old[target][2] == "在用" and len(old[target][-1]) == 1
                assert all(old[p] == lines[p] for p in lines if p != target)
                state, count = {
                    "old": ("在用", 1),
                    "conflict": ("未知", 2),
                    "duplicate": ("在用", 2),
                    "remove": ("未知", 0),
                }[j["change"]]
                assert (lines[target][2], len(lines[target][-1])) == (state, count)
                assert (
                    old[target][:2] == lines[target][:2]
                    and old[target][3] == lines[target][3]
                )
                if j["change"] == "old":
                    assert old == lines
                tally["compared"] += 1
    assert (
        tally["complete"] == 42 and tally["compared"] == 16 and tally["page_cap"] == 2
    )
    print(dict(tally))


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("--show", nargs=2, metavar=("TAG", "N"))
    args = cli.parse_args()
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    if args.show:
        tag, n = args.show
        if tag not in ("local-bundles", "remote-bundles", "local-keys"):
            raise SystemExit("unknown batch")
        row = next(r for r in read(SESSIONS / (tag + ".jsonl")) if r["n"] == int(n))
        items = replay(row)
        if items is None:
            raise SystemExit("No complete submitted groups to expand")
        assert row["host"]["rendered"] == digest(items)
        print(compact(items))
    else:
        verify_inputs()
