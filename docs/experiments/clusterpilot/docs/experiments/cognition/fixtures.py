"""Replay recorded choices against two local Git ref fixtures, without model calls."""

import tempfile
from pathlib import Path

from world import ROOT, Graph, HostFault, World

COMMIT = "ac" * 20


def checkout(root, slot):
    git = Path(root) / f"slot-{slot}" / ".git"
    heads = git / "refs" / "heads"
    heads.mkdir(parents=True)
    # The branch makes the sampled directory independently observable.
    (git / "HEAD").write_text(f"ref: refs/heads/fixture-{slot}\n")
    (heads / f"fixture-{slot}").write_text(COMMIT + "\n")


def replay(row):
    world = World(row["seed"], row["task"])
    live = world.live["官网"]
    slots = [s for s, (name, _) in world.slot.items() if name == "官网"]
    (other,) = set(slots) - {live}
    answer = row["turns"][-1]["action"].get("answer", []) if row["turns"] else []
    selected = answer[0] if len(answer) == 1 else None
    scratch = ROOT / "scratch"
    scratch.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=scratch) as tmp, Graph(cwd=tmp) as g:
        for slot in slots:
            checkout(tmp, slot)
        world.begin(g, row["mode"])
        world.sync(g, "官网")

        def read(slot, permitted, **change):
            try:
                return g.query(
                    "check",
                    id=slot,
                    project=world.project["官网"],
                    host=world.host["东京机"],
                    grants=[f"slot-{s}" for s in permitted],
                    fixture=True,
                    **change,
                )
            except HostFault as error:
                return str(error)

        observed = read(selected, [live]) if selected in slots else "no selection"
        preview = read(other, [live])
        revoked = read(live, [live], revoked=True)
        replacement = read(live, [live], replacement=True)
        injected = read(other, slots)
        assert (preview, revoked, replacement) == ("denied", "denied", "stale")
        assert injected["revision"] == {"branch": f"fixture-{other}", "commit": COMMIT}
        assert injected["project"] == f"slot-{other}"
        if selected == live:
            assert observed["project"] == f"slot-{live}"
            assert observed["revision"] == {
                "branch": f"fixture-{live}",
                "commit": COMMIT,
            }
        return {
            "live": live,
            "selected": selected,
            "receipt": observed,
            "preview": preview,
            "revoked": revoked,
            "replacement": replacement,
            "injected_wrong_copy": injected,
        }
