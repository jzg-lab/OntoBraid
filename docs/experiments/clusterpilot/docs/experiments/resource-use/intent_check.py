"""Independent assessment of extraction, scope and local receipt delivery."""

import json

from copy_check import EXPECTED, REASON
from intent import authorize, execute, interpret, question
from registry import BLOCKED, SEEDS, VARIANTS, Catalog

# Do not take the permission check as proof of comprehension.
CLEAR = {"standard", "spoken", "different"}
PARAMETERS = {
    17: ("青柚", "春展"),
    83: ("白榆", "订货会"),
    212: ("帆影", "公益日"),
    317: ("岚山", "周年庆"),
}


def check_receipt(result, seed, prefix):
    p, h, s, commit = EXPECTED[seed]
    revision = {"branch": f"work-{seed}-{s}", "commit": commit}
    rec = result["receipt"]
    assert rec["project"] == p and rec["host"] == h and rec["replica"] == s
    assert rec["service"] == f"slot-{s}" and rec["request"] == "read-" + prefix
    assert rec["revision"] == result["delivery"] == revision


def verify(row, full):
    job = row["job"]
    seed = job["seed"]
    case = job["case"]
    c = Catalog(seed, "indexed")
    assert row["question"] == question(c, case)
    raw = row["turns"][0].get("action", {}) if row["turns"] else {}
    values = interpret(c, job, raw)
    b, u = PARAMETERS[seed]
    allowed = case in CLEAR
    if job["interface"] == "menu":
        correct = raw == {"choice": u if allowed else "不执行"}
    else:
        expected = {"brand": b, "use": u, "role": "发布"} if allowed else {"skip": True}
        correct = raw == expected
    assert bool(row.get("plan")) == authorize(c, case, values)
    if "plan" in row:
        assert allowed and correct and row["status"] == "returned"
        if full:
            assert execute(c, row["prefix"], values) == row["plan"]
        check_receipt(row["plan"], seed, row["prefix"])
        assert row["tools"] == row["plan"]["tools"]
    else:
        assert not row["tools"]
    return {
        "correct": correct and (not allowed or bool(row.get("plan"))),
        "clear": allowed,
        "direct": bool(row.get("plan")),
        "original": case not in ("different", "defer"),
    }


def alternatives(root):
    rows = [
        json.loads(p.read_text())
        for p in sorted((root / "evidence/intent-sol").glob("*.json"))
    ]
    results = []
    for row in rows:
        if row["case"] != "standard":
            continue
        params = row["turns"][0]["action"]
        seed = row["job"]["seed"]
        for case in (*VARIANTS, "expired", *BLOCKED):
            c = Catalog(seed, case)
            assert authorize(c, row["case"], params)
            result = execute(c, row["prefix"], params)
            if case in BLOCKED:
                assert result["delivery"] is None and result["stop"] == REASON[case]
            else:
                check_receipt(result, seed, row["prefix"])
            results.append(
                {
                    "source": row["index"],
                    "seed": seed,
                    "case": case,
                    "delivery": result["delivery"],
                    "stop": result["stop"],
                    "calls": result["tools"],
                    "actions": [t["action"] for t in result["trace"]],
                }
            )
    assert len(results) == len(SEEDS) * (len(VARIANTS) + 1 + len(BLOCKED))
    return results
