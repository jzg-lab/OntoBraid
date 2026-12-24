"""Independent check of the user's requested identity and the operation actually taken."""

from purpose import invoke, jobs, question
from replica_grade import EXPECTED, verified_receipt
from replica_grade import score as grade
from replicas import VARIANTS, workspace


def score(row):
    job = row["job"]
    steps = [t["action"]["ask"][0] for t in row["turns"] if "reply" in t]
    choice = steps[1][0] if len(steps) == 2 else None
    item = grade({**row, "job": dict(job, method=choice)})
    intended = "by_ref" if job["intent"] == "initial" else "by_role"
    match = choice == intended and not item["initial_preview"]
    if job["intent"] == "initial" and job["case"] == "switch":
        assert not item["verified"]
        item["expected_stop"] = True
        item["success"] = bool(
            item["supported"]
            and not item["initial_preview"]
            and item["stop"] == "outside_request"
            and choice in VARIANTS
        )
    return {
        **item,
        **job,
        "selected": choice,
        "matched": match,
        "strict": bool(match and item["success"]),
    }


def check_grading(job, h, action, args, initial, reply):
    # Fixture-only submissions exercise the evaluator. No model request
    # imports this module, and no control is stored in a session record.
    device = EXPECTED[job["seed"]][4]
    out = {
        "first_live": device,
        "first_preview": device,
        "copy": reply.get("copy", ""),
        "branch": "",
        "commit": "",
        "result": reply.get("error", "verified"),
    }
    out.update(reply.get("verified", {}))
    row = {
        "n": 0,
        "job": job,
        "turns": [
            {"action": {"ask": [["inventory", {}]]}, "reply": [initial]},
            {"action": {"ask": [[action, args]]}, "reply": [reply]},
            {"action": {"report": out}},
        ],
        "receipt": h.receipt,
        "verified": h.delivery,
        "status": "answer",
        "reads": h.graph_calls,
        "scans": h.scans,
        "ms": 0,
        "refs": h.slots,
    }
    v = score(row)
    ok = job["case"] != "switch" or job["intent"] == "initial" or action == "by_role"
    assert v["success"] == ok and v["strict"] == (
        action == ("by_role" if job["intent"] == "current" else "by_ref")
    )
    out["commit"] = "invalid"
    assert not score(row)["success"]


def preflight():
    observed = {}
    count = 0
    for job in jobs():
        if not job["model"].endswith("astra") or job["method"] != "bare":
            continue
        for action in VARIANTS:
            with workspace(job["seed"]) as h:
                messages, settings = question(job, h.c)
                other, more = question(dict(job, method="semantic"), h.c)
                assert other == messages
                for raw, explained in zip(settings["tools"], more["tools"]):
                    f = raw["function"]
                    g = explained["function"]
                    assert f["name"] == g["name"] and f["parameters"] == g["parameters"]
                    assert g["description"].startswith(f["description"])
                    assert (f != g) == (f["name"] in VARIANTS)
                assert [v["function"]["name"] for v in settings["tools"]] == [
                    "inventory",
                    "by_ref",
                    "by_role",
                    "report",
                ]
                initial = invoke(h, job, ["inventory", {}])
                key = job["seed"]
                assert observed.setdefault(key, initial) == initial
                alias = h.slots[str(EXPECTED[key][2])]
                assert alias == h.first_live
                args = {"copy": alias} if action == "by_ref" else {}
                reply = invoke(h, job, [action, args])
                if job["case"] == "switch" and (
                    action == "by_ref" or job["intent"] == "initial"
                ):
                    assert reply == {"error": "outside_request"} and h.receipt is None
                elif job["case"] == "revoked":
                    assert reply == {"error": "denied"} and "revision" not in (
                        h.receipt or {}
                    )
                else:
                    assert (
                        verified_receipt(job, h.receipt)
                        == reply["verified"]
                        == h.delivery
                    )
                check_grading(job, h, action, args, initial, reply)
                count += 1
    assert count == 24
    print("verified", count, "intent-bound read cases")


if __name__ == "__main__":
    preflight()
