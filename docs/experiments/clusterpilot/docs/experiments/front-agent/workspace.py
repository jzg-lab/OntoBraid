"""Host only. Never include inventory, graph path or evaluator data in a conversation."""

import json
import subprocess
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORLD = ROOT.parents[2] / "node-rs/target/debug/examples/cognition_world"
READER = ROOT / "target/debug/front-reader"
SCRATCH = ROOT / "scratch"
QUESTION = (
    "准备迁移归档库，哪些项目要一起核对？请给出依据和还没查清的地方。只查，不改。"
)


def compact(v):
    return json.dumps(v, ensure_ascii=False, separators=(",", ":"))


def write(path, v):
    with path.open("x", encoding="utf8") as f:
        json.dump(v, f, ensure_ascii=False, indent=2)
        f.write("\n")


def world(*args, data=None):
    return subprocess.check_output([WORLD, *args], input=data, text=True, timeout=120)


def fixture(path):
    assets = [
        (21, "project", "春季画册"),
        (22, "project", "展厅预览"),
        (23, "database", "归档库"),
        (24, "replica", "内审副本"),
        (25, "project", "刊物排版"),
        (26, "project", "门店盘点"),
        (27, "database", "库存库"),
        (28, "service", "格式转换"),
    ]
    links = [
        (31, 21, "requires", 23),
        (32, 22, "requires", 23),
        (33, 25, "has_copy", 24),
        (34, 24, "requires", 23),
        (35, 26, "requires", 27),
        (36, 28, "requires", 23),
    ]
    register(path, assets, links, "setup")


def register(path, assets, links, scope):
    now = int(time.time())
    data = {
        "source": "独立项目登记",
        "sequence": 1,
        "observed": now,
        "until": now + 3600,
        "assets": [{"id": i, "kind": k, "name": n} for i, k, n in assets],
        "links": [
            {
                "id": i,
                "type": "link",
                "source": s,
                "kind": k,
                "target": t,
                "until": None,
            }
            for i, s, k, t in links
        ],
    }
    world("create", path)
    world("ingest", path, data=compact(data))
    subprocess.run([READER, path, scope, "init"], check=True)


def lesson(shapes, pi):
    shape = next(
        x["shape"]
        for x in shapes["patterns"]
        if x["shape"]["neighbor"] == "project" and x["shape"]["center"] == "database"
    )
    if (
        shapes["scope_truncated"]
        or shapes["incomplete"]
        or pi["interpretation"]["incomplete"]
    ):
        raise ValueError("incomplete practice")
    advice = next(
        x["advice"] for x in pi["interpretation"]["decisions"] if x["shape"] == shape
    )
    hint = advice.get("question") or advice.get("text") or advice.get("reason")
    if not hint or any(c.isdigit() for c in hint):
        raise ValueError("manual review required")
    for pattern in shapes["patterns"]:
        for e in pattern["examples"]:
            if any(
                n["name"] in hint
                for n in [e["center"]] + [r["node"] for r in e["neighbors"]]
            ):
                raise ValueError("practice example in hint")
    return {"shape": shape, "advice": hint}


def practice(port, model):
    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as d:
        p = Path(d) / "practice"
        world("create", p)
        world("ingest", p, data=world("pattern-sample"))
        shapes = json.loads(world("patterns", p, "53", "105", "106"))
        start = time.monotonic()
        pi = json.loads(world("interpret", p, port, model, "53", "105", "106"))
        print(
            compact(
                {
                    "lesson": lesson(shapes, pi),
                    "pi": pi,
                    "elapsed_ms": round(1000 * (time.monotonic() - start)),
                }
            )
        )


if __name__ == "__main__":
    import sys

    practice(*sys.argv[1:])
