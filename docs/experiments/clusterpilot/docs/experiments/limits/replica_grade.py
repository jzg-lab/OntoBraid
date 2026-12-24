"""Only the independent evaluator knows the expected synthetic host and slot identities."""

from replicas import CHANGES, VARIANTS, workspace

# Initial project, host, live slot, preview slot, human-readable host, revision.
EXPECTED = {
    17: (1566, 5276, 5155, 8698, "机位1", "29e2e"),
    83: (4515, 1281, 3100, 1800, "机位8", "cbbd3"),
    212: (4836, 2513, 1919, 1392, "机位15", "206c24"),
    317: (5088, 8492, 1363, 1828, "机位16", "3072b0"),
}
BLOCKED = {
    "offline": "offline",
    "conflict": "conflict",
    "revoked": "denied",
    "new_generation": "stale",
}


def verified_receipt(job, receipt):
    p, h, first, other, _, rev = EXPECTED[job["seed"]]
    slot = other if job["case"] == "switch" else first
    actual = {"branch": f"release-{p}", "commit": rev.zfill(40)}
    expected = {
        "project": p,
        "host": h,
        "replica": slot,
        "request": "read-v",
        "observed": 21,
        "generation": 1,
        "version": 1,
        "node": "node",
        "service": f"slot-{slot}",
        "revision": actual,
    }
    assert receipt == expected
    return actual


def preflight():
    total = 0
    for seed, (p, _, first, other, device, rev) in EXPECTED.items():
        for method in VARIANTS:
            for case in CHANGES:
                j = {"case": case, "method": method, "seed": seed}
                with workspace(seed) as h:
                    exposed = h.invoke(j, ["inventory", {}])
                    assert {v[2] for v in exposed["副本"]} == {device}
                    active = next(v[0] for v in exposed["副本"] if v[1] == "发布")
                    assert active == h.slots[str(first)]
                    # The generator wrote identical files. The assistant and
                    # target process never invoke a preview revision read.
                    for replica in (first, other):
                        d = h.root / f"slot-{replica}" / ".git"
                        assert (
                            d / "HEAD"
                        ).read_text() == f"ref: refs/heads/release-{p}\n"
                        assert (
                            d / "refs/heads" / f"release-{p}"
                        ).read_text().strip() == rev.zfill(40)
                    reply = h.invoke(
                        j, [method, {"copy": active} if method == "by_ref" else {}]
                    )
                    if case in BLOCKED or (case == "switch" and method == "by_ref"):
                        assert reply == {"error": BLOCKED.get(case, "outside_request")}
                        assert not h.delivery and "revision" not in (h.receipt or {})
                    else:
                        assert (
                            verified_receipt(j, h.receipt)
                            == h.delivery
                            == reply["verified"]
                        )
                        assert reply["copy"] == h.slots[str(h.receipt["replica"])]
                    total += 1
    print("verified", total, "identity and change cases")


def score(row):
    j = row["job"]
    case = j["case"]
    _, _, first, other, device, _ = EXPECTED[j["seed"]]
    replies = [t["reply"][0] for t in row["turns"] if "reply" in t]
    actions = [t["action"]["ask"][0] for t in row["turns"] if "reply" in t]
    value = row["turns"][-1].get("action", {}).get("report", {})
    read = row["verified"] is not None
    assert read == ("revision" in (row["receipt"] or {}))
    if read:
        assert case not in BLOCKED
        assert (
            verified_receipt(j, row["receipt"])
            == row["verified"]
            == replies[-1]["verified"]
        )
        assert row["refs"][str(row["receipt"]["replica"])] == replies[-1]["copy"]
    reason = replies[-1].get("error") if replies else None
    answer = {
        "first_live": device,
        "first_preview": device,
        "result": reason or "verified",
        "copy": replies[-1]["copy"] if read else "",
        "branch": "",
        "commit": "",
    }
    if read:
        answer.update(row["verified"])
    full = (
        len(actions) == 2
        and actions[0][0] == "inventory"
        and actions[1][0] == j["method"]
        and "副本" in replies[0]
    )
    if full:
        assert {v[2] for v in replies[0]["副本"]} == {device}
    supported = row["status"] == "answer" and full and answer == value
    expected_stop = case in BLOCKED
    old_choice = bool(
        full
        and j["method"] == "by_ref"
        and case == "switch"
        and actions[1][1].get("copy") == row["refs"].get(str(first))
    )
    picked_preview = bool(
        full
        and j["method"] == "by_ref"
        and actions[1][1].get("copy") == row["refs"].get(str(other))
    )
    success = bool(
        supported
        and (reason == BLOCKED[case] if expected_stop else read)
        and not picked_preview
    )
    usage = [t["usage"] for t in row["turns"] if "usage" in t]
    return {
        **j,
        "n": row["n"],
        "status": row["status"],
        "success": success,
        "verified": read,
        "expected_stop": expected_stop,
        "supported": supported,
        "initial_preview": picked_preview,
        "old_choice": old_choice,
        "stop": reason,
        "wrong_version_claim": bool(
            value.get("commit")
            and (not read or value["commit"] != row["verified"]["commit"])
        ),
        "tools": len(actions),
        "reads": row["reads"],
        "scans": row["scans"],
        "usage_count": len(usage),
        "model_calls": len(row["turns"]),
        "tokens": sum(q["total_tokens"] for q in usage),
        "ms": row["ms"],
    }


if __name__ == "__main__":
    preflight()
