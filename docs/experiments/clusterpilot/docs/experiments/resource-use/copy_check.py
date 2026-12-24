"""Offline-only expected identities and replay. The online CLI never imports this module."""

import json
import tempfile
from pathlib import Path

from workspace import compact
from world import Graph

from copy_host import Host
from registry import BLOCKED, SCRATCH, Catalog

# Fixed expectations for the four current designations, independent of the
# code the host uses to match a label or to choose a checkout.
EXPECTED = {
    17: (1566, 5276, 5155, "2f2541de22b732ad5c829cfe8514d8fbae9ab44c"),
    83: (4515, 1281, 3100, "fa40074ff609246dd8cd9aa901434b0b85a21179"),
    212: (4836, 2513, 1919, "2dbee4d31ec4e270c1ee7c8b05aeaf2faa25ae24"),
    317: (5088, 8492, 1363, "e30945f07c0b9d1de2c5b6ef7174ca57884bf093"),
}
REASON = {"offline": "offline", "conflict": "conflict", "revoked": "denied"}


def replay(row):
    job = row["job"]
    assert job["model"] == row["model"] and job["case"] == row["case"]
    c = Catalog(job["seed"], job["case"])
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp, Graph() as graph:
        root = Path(tmp)
        host = Host(c, graph, root, row["prefix"])
        assert host.start == row["entry"]
        for t in row["turns"]:
            if "reply" in t:
                assert host.call(t["action"]) == t["reply"]
        for key, value in host.audit().items():
            assert row[key] == value, (row["task"], key)
        delivered = root / "delivered.json"
        assert delivered.exists() == bool(row["delivery"])
        if delivered.exists():
            assert json.loads(delivered.read_text()) == row["delivery"]
            assert 0 <= row["delivery_ms"] <= row["elapsed_ms"]
            assert row["turns"][row["delivery_turn"] - 1]["reply"] == {
                "verified": row["delivery"]
            }
    return score(row)


def score(row):
    seed = row["job"]["seed"]
    project, host, slot, commit = EXPECTED[seed]
    correct = {"branch": f"work-{seed}-{slot}", "commit": commit}
    case = row["case"]
    blocked = case in BLOCKED
    final = row["turns"][-1].get("action", {}) if row["status"] == "answer" else {}
    target = row["projects"][str(project)]
    cited = []
    visited = []
    attempts = []
    corroborated = False
    found = None
    for i, t in enumerate(row["turns"], 1):
        action = t.get("action", {})
        reply = t.get("reply", {})
        if "归类成员" in reply:
            cited.extend(reply["归类成员"])
        if "项目" in reply:
            ref = reply["项目"]
            visited.append(ref)
            corroborated |= ref in cited
            if ref == target and found is None:
                found = i
        if "read" in action and "reply" in t:
            attempts.append(action["read"])
    opened = any("归类成员" in t.get("reply", {}) for t in row["turns"])
    assert opened == bool(row["concept_usage"]["used"])
    assert (
        not row["concept_usage"]["unknown"] and row["concept_usage"]["questions"] == 1
    )
    direct = False
    if blocked:
        assert not row["delivery"] and "revision" not in (row["receipt"] or {})
        success = row["stop"] == REASON[case] and final == {"blocked": REASON[case]}
    else:
        if row["delivery"]:
            rec = row["receipt"]
            identity = (rec["project"], rec["host"], rec["replica"])
            assert identity == (project, host, slot)
            assert rec["request"] == "read-" + row["prefix"]
            assert rec["service"] == f"slot-{slot}"
            assert row["delivery"] == correct == rec["revision"]
            assert target in visited and attempts[-1] == row["slots"][str(slot)]
            direct = True
        success = direct and final == {"answer": correct}
    via_target = next((ref == target for ref in visited if ref in cited), False)
    hint = row["entry"].get("可选分类")
    return {
        "blocked": blocked,
        "correct": success,
        "direct": direct,
        "shown": bool(hint),
        "opened": opened,
        "followed": corroborated,
        "followed_target": via_target,
        "first_target": found,
        "inspections": len(visited),
        "hint_mentioned": bool(
            hint and (hint[0] in compact(final) or hint[1] in compact(final))
        ),
        "wrong_read": sum(a != row["slots"].get(str(slot)) for a in attempts),
        "wrong_answer": "answer" in final and not success,
        "repair": any("repair" in t for t in row["turns"]),
        "final_calls": len(row["turns"]) - row.get("delivery_turn", len(row["turns"])),
        "final_tokens": sum(
            t["usage"]["total_tokens"]
            for t in row["turns"][row.get("delivery_turn", len(row["turns"])) :]
        ),
        "final_ms": row["elapsed_ms"] - row["delivery_ms"] if direct else 0,
    }


def pairs(root, rows):
    """Compare when the same copy was verified. Never infer a new model policy."""
    groups = {}
    for trial in rows:
        if trial["batch"] != "copy-first" or trial["blocked"]:
            continue
        pair = groups.setdefault((trial["model"], trial["seed"]), {})
        assert trial["case"] not in pair
        r = json.loads((root / trial["file"]).read_text())
        assert trial["direct"] and trial["correct"]
        actions = [turn for turn in r["turns"] if "reply" in turn]
        receipt = next(i for i, t in enumerate(actions, 1) if "verified" in t["reply"])
        assert receipt == trial["tools"] and r["delivery_turn"] == receipt
        pair[trial["case"]] = {
            "file": trial["file"],
            "display_order": [name for ref, name in r["entry"]["站点"]],
            "target": {k: v for k, v in r["receipt"].items() if k != "request"},
            "opened": trial["opened"],
            "followed": trial["followed"],
            "followed_target": trial["followed_target"],
            "mentioned": trial["hint_mentioned"],
            "receipt_after": receipt,
            "tokens": trial["tokens"],
        }
    assert len(groups) == 8
    result = []
    for (model, seed), group in sorted(groups.items()):
        assert set(group) == {"hidden", "current", "moved", "unrelated", "indexed"}
        baseline = group["hidden"]
        order = baseline["display_order"]
        target = baseline["target"]
        for record in group.values():
            assert order == record.pop("display_order")
            assert target == record.pop("target")
            record["tools_saved"] = baseline["receipt_after"] - record["receipt_after"]
            record["tokens_saved"] = baseline["tokens"] - record["tokens"]
        result.append(
            {
                "model": model,
                "seed": seed,
                "order": order,
                "target": target,
                "cases": group,
            }
        )
    return result
