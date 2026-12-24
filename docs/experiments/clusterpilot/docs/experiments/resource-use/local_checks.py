"""Offline only. Inject faults into our own synthetic input, reread the isolated sink."""

import json
import tempfile
from pathlib import Path

import online

# isort: split
from provider import RemoteError
from workspace import compact
from world import Graph

import copies
from copy_check import EXPECTED
from copy_host import Host, deliver
from registry import SCRATCH, SEEDS, Catalog

ROOT = online.ROOT


def interrupt(row, cut):
    # Replies up to the interruption are recorded actions. Usage is synthetic
    # and is never added to online totals.
    steps = iter(row["turns"][:cut])

    def send(_):
        item = next(steps, None)
        if item is None:
            raise RemoteError("injected")
        return {
            "model": "replay",
            "choices": [{"message": {"content": compact(item["action"])}}],
            "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        }

    r = copies.run(send, row["job"], row["prefix"])
    assert r["status"] == "injected"
    assert len(r["turns"]) == cut
    for now, original in zip(r["turns"], row["turns"]):
        assert now["reply"] == original["reply"]
    return r


def replay_loss(row, cut):
    r = interrupt(row, cut)
    return {
        "receipt": bool(r["receipt"]),
        "sink": bool(r["delivery"]),
        "model_answer": False,
    }


def losses():
    out = []
    seen = set()
    for p in sorted((ROOT / "evidence/copy-first").glob("*.json")):
        r = json.loads(p.read_text())
        seed = r["job"]["seed"]
        if (
            seed in seen
            or not r["delivery"]
            or any(t.get("repair") for t in r["turns"])
        ):
            continue
        seen.add(seed)
        at = r["delivery_turn"]
        results = {
            name: replay_loss(r, n)
            for name, n in [
                ("before_first_tool", 0),
                ("after_inspect", at - 1),
                ("after_receipt", at),
            ]
        }
        for key, record in results.items():
            assert record["sink"] == record["receipt"] == (key == "after_receipt")
        out.append({"seed": seed, "source": str(p.relative_to(ROOT)), "cuts": results})
    assert seen == set(SEEDS)
    return out


def local(seed):
    c = Catalog(seed, "current")
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp, Graph() as graph:
        path = Path(tmp)
        h = Host(c, graph, path, "1234")
        projects = h.call({"members": h.hint})["归类成员"]
        data = h.call({"inspect": projects[0]})
        preview = next(r[0] for r in data["副本"] if r[1] == "预览")
        live = next(r[0] for r in data["副本"] if r[1] == "发布")
        assert h.call({"read": preview}) == {"error": "outside_request"}
        assert h.ticket is None
        assert "verified" in h.call({"read": live})
        ticket = h.ticket
        receipt = h.receipt
        assert (path / "delivered.json").is_file()
        file = path / "receiver.json"
        original = file.read_text()

        def rerun(mutate):
            data = json.loads(original)
            mutate(data)
            file.write_text(compact(data))
            return c.sample(path, ticket)

        def change_generation(data):
            for reg in data["copies"]:
                if reg["replica"] == ticket["registration"]["replica"]:
                    reg["generation"] += 1

        refused = {
            "replaced": rerun(change_generation),
            "expired": rerun(lambda r: r.update(now=45)),
            "revoked": rerun(lambda r: r.update(floor=2)),
            "permission_changed": rerun(lambda r: r.update(grants=[])),
        }
        assert refused == {
            "replaced": {"error": "stale"},
            "expired": {"error": "stale"},
            "revoked": {"error": "denied"},
            "permission_changed": {"error": "denied"},
        }
        file.write_text(original)
        p, wrong, host = h.bound[preview]
        other = dict(ticket, registration=c.inventory[wrong])
        assert c.sample(path, other) == {"error": "denied"}
        # Explicitly permit both in a separate control to create a valid
        # receipt for the other local directory. Only the old commit matches.
        pair = json.loads(original)
        pair["grants"].append(f"slot-{wrong}")
        file.write_text(compact(pair))
        other_receipt = c.sample(path, other)
        assert other_receipt["host"] == host and other_receipt["project"] == p
        assert other_receipt["revision"]["commit"] == receipt["revision"]["commit"]
        assert other_receipt["revision"]["branch"] != receipt["revision"]["branch"]
        with tempfile.TemporaryDirectory(dir=SCRATCH) as empty:
            sink = Path(empty)
            for invalid, now in [
                (other_receipt, 22),
                (dict(receipt, request="different"), 22),
                (receipt, 45),
                (dict(receipt, observed=30), 22),
                ({"error": "no_result"}, 22),
            ]:
                assert deliver(sink, ticket, invalid, now) is None
                assert not (sink / "delivered.json").exists()
        return {
            "seed": seed,
            "receiver": refused,
            "issued": receipt,
            "different_copy": other_receipt,
            "sink_rejections": 5,
        }


def usage(seed):
    counts = []
    for case in ("hidden", "current", "moved", "unrelated", "expired"):
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp, Graph() as g:
            c = Catalog(seed, case)
            h = Host(c, g, Path(tmp), "4567")
            before = g.query("usage")
            assert not before["used"]
            members = []
            if h.hint:
                members = h.call({"members": h.hint})["归类成员"]
                h.call({"members": h.hint})
            after = g.query("usage")
            assert after["used"] == ({str(c.concept): 1} if h.hint else {})
            assert after["questions"] == 1
            assert len(members) == int(case not in ("expired", "hidden"))
            counts.append(
                {
                    "case": case,
                    "opened_twice": bool(h.hint),
                    "matches": len(members),
                    "target_in_members": h.projects[str(EXPECTED[seed][0])] in members,
                    "before": before,
                    "after": after,
                }
            )
    return counts


def checks():
    SCRATCH.mkdir(exist_ok=True)
    return {
        "identity": [local(s) for s in SEEDS],
        "concepts": usage(83),
        "interruptions": losses(),
    }


if __name__ == "__main__":
    print(json.dumps(checks(), ensure_ascii=False, indent=2))
