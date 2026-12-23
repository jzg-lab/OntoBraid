"""Cross-check the last kernel against the same inputs and the same host checkout."""

import gzip
import json
import subprocess
import sys
from pathlib import Path

from grade import HERE, W, host, sha

# isort: split
from lab import digest, unique


def write_once(path, record):
    with path.open("x") as f:
        json.dump(record, f, sort_keys=True, indent=2)
        f.write("\n")


def inputs(dest):
    candidate = W / "final"
    previous = W / "repeat"
    protocol = json.loads((dest / "protocol.json").read_text())
    checks = {}
    for name in [
        "live.jobs",
        "after.jobs",
        "priority.jobs",
        "literal.jobs",
        "shuffled.jobs",
        "focused.jobs",
        "length.jobs",
        "choices.jsonl",
        "paths-local.jsonl",
        "terminal-local.jsonl",
        "residual-plan.jsonl",
        "closed.jobs",
        "loose.jobs",
        "closed-ready.jsonl",
        "loose-ready.jsonl",
    ]:
        ver = sha(candidate / name)
        assert ver == sha(previous / name)
        if (W / name).exists():
            assert ver == sha(W / name)
        checks[name] = ver
    for name, value in protocol["qa"]["inputs"].items():
        assert checks[name + ".jobs"] == value
    for name in ["project.jsonl.gz", "published.jsonl.gz", "example.jsonl"]:
        assert sha(candidate / name) == sha(dest / name)
        checks[name] = sha(candidate / name)

    def normalized(data):
        for row in data.values():
            for mode in row["modes"].values():
                mode.pop("micros")
        return data

    final = normalized(unique(candidate / "walks-measured.jsonl"))
    with gzip.open(dest / "walks.jsonl.gz") as f:
        frozen = normalized({r["key"]: r for r in map(json.loads, f)})
    assert len(final) == 800 and final == frozen
    assert all(
        normalized(unique(p / "walks-measured.jsonl")) == final for p in (previous, W)
    )
    kernel = HERE.parents[2] / "src/cognition"
    target = W / "host/node-rs/src/cognition"
    assert sorted(p.name for p in kernel.iterdir()) == sorted(
        p.name for p in target.iterdir()
    )
    sources = {}
    for p in sorted(kernel.iterdir()):
        raw = p.read_bytes()
        if p.name in {"mod.rs", "scenarios.rs"}:
            raw = raw.replace(b'#[cfg(feature = "resources")]\n', b"")
        assert raw == (target / p.name).read_bytes(), p.name
        sources[p.name] = sha(p)
    tree = subprocess.check_output(
        ["git", "-C", kernel, "rev-parse", "HEAD:src/cognition"], text=True
    ).strip()
    assert tree == "d52baa4c65435b8690bc992806bb03ae9bf818ad"
    assert not subprocess.check_output(
        ["git", "-C", kernel, "status", "--short", "--", "."]
    )
    selection = json.loads((W / "final-control/selection.json").read_text())
    assert len(selection) == 200 and digest(selection) == protocol["host"]["selection"]
    write_once(
        dest / "final-inputs.json",
        {
            "inputs": checks,
            "walks": digest(final),
            "source": sources,
            "tree": tree,
            "selection": digest(selection),
            "recheck": json.loads((previous / "recheck-inputs.json").read_text()),
            "model": protocol["host"]["runs"]["initialpaths"]["model"]["weights"],
        },
    )


def indexed(dest):
    check = json.loads((dest / "final-inputs.json").read_text())
    target = W / "host/node-rs/src/cognition"
    for name, expected in check["source"].items():
        p = HERE.parents[2] / "src/cognition" / name
        assert p.name == name and sha(p) == expected
        assert (
            p.read_bytes().replace(b'#[cfg(feature = "resources")]\n', b"")
            == (target / name).read_bytes()
        )
    result = host(dest, "indexed-comparison.json", "indexed-host", "final-control")
    assert result["comparison"]["new"] == "indexedpaths"
    assert result["selection"] == check["selection"]
    write_once(dest / "indexed-host.json", {"host": result})


if __name__ == "__main__":
    {"inputs": inputs, "host": indexed}[sys.argv[1]](Path(sys.argv[2]))
