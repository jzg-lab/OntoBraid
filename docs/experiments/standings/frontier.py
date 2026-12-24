"""Check the related LongMemEval-V2 page's small-tier ranking metric from its public points."""

from math import log
import json
from measure import W, put, sha


def lafs(points, conf):
    start, end = conf["tMin"], conf["tMax"]
    bounds = sorted(
        {start, end} | {p["latency"] for p in points if start < p["latency"] < end}
    )
    result = 0.0
    for a, b in zip(bounds, bounds[1:]):
        best = max(
            [conf["floorAccuracy"]]
            + [v["accuracy"] for v in points if v["latency"] <= a]
        )
        result += log(b / a) * best
    return result / log(end / start)


def check():
    src = W / "sources"
    page = json.loads((src / "v2-board.json").read_bytes())
    ref = []
    entries = {}
    for s in page["systems"]:
        result = s["results"].get("small")
        if not result:
            continue
        if s["role"] == "reference":
            ref.extend(result["operatingPoints"])
        if s["role"] == "submission":
            entries[s["name"]] = result
    baseline = lafs(ref, page["lafs"])
    out = {}
    for name, r in entries.items():
        ours = lafs(ref + r["operatingPoints"], page["lafs"]) - baseline
        published = r["lafsGain"]
        assert abs(ours - published) <= 0.005
        out[name] = dict(
            gain=published,
            computed=ours,
            peak=max(v["accuracy"] for v in r["operatingPoints"]),
        )
    put(
        "related",
        dict(
            small=out,
            sources={
                k: sha(src / k)
                for k in (
                    "v2-board.html",
                    "v2-board.js",
                    "v2-board.json",
                    "agentrun.html",
                    "long-v2.md",
                )
            },
        ),
    )
    print(out)


if __name__ == "__main__":
    check()
