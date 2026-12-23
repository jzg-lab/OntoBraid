"""Audit the archived release-mode samples, including old-writer compatibility."""

import json
from pathlib import Path
from statistics import median


def require(ok, label):
    if not ok:
        raise ValueError(label)


def scale(root, name):
    records = json.loads((root / (name + ".json")).read_text())
    require(len(records) == 3, "missing chain length")
    output = {}
    modes = ("ordinary", "quiet", "lookup", "observation", "route", "route-checked")
    for n, data in zip((256, 1024, 4096), records, strict=True):
        require(data["stale"] is True and len(data["rows"]) == 30, "partial scale run")
        output[n] = {}
        for mode in modes:
            rows = [r for r in data["rows"] if r["mode"] == mode]
            require(sorted(r["run"] for r in rows) == list(range(5)), mode)
            require(
                all(
                    r["n"] == n
                    and r["calls"] == (1 if mode.startswith("route") else n // 64)
                    and r["ns"] > 0
                    for r in rows
                ),
                "unexpected scan",
            )
            output[n][mode] = round(median(x["ns"] for x in rows) / 1e6, 3)
    return output


def writers(root):
    data = json.loads((root / "writer.json").read_text())
    require(
        data.pop("mixed")
        == {
            "previous_database": True,
            "unrelated": 11,
            "dispute": "stale",
            "cleared": True,
            "withdrawn": "stale",
            "revision": 1,
        },
        "mixed writers",
    )
    require(set(data) == {"base", "lazy", "plain", "active"}, "missing variant")
    out = {}
    for mode, rows in data.items():
        require(len(rows) == 5, "incomplete writer results")
        for r in rows:
            require(r["n"] == 1024 and r["final"] >= r["first"] > r["empty"] > 0, mode)
            require(
                r.get("changes") == ([1024, 3072] if mode == "active" else None),
                "unexpected change rows",
            )
            require(all(r[k] > 0 for k in ("new_ns", "refresh_ns", "repeat_ns")), mode)
        out[mode] = {k: median(r[k] for r in rows) for k in rows[0] if k != "changes"}
    return out


def audit(root):
    runs = {name: scale(root, name) for name in ("scale-first", "scale-final")}
    runs["writer"] = writers(root)
    return runs


if __name__ == "__main__":
    print(json.dumps(audit(Path(__file__).parent / "results"), indent=2))
