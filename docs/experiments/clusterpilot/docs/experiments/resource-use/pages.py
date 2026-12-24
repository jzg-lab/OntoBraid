"""Run the same read-only assignment in fresh workspaces. No answer keys here."""

import json
import random
import tempfile
from pathlib import Path

from adapter import Reader
from run import session
from workspace import SCRATCH, fixture, register

SEEDS = (17, 83, 212)


def setup(path, shape, seed):
    if shape == "small":
        fixture(path)
        return
    assert shape in ("deep", "busy", "empty")
    labels = [
        ("database", "归档库"),
        ("project", "印花目录"),
        ("service", "转存"),
        ("service", "预处理"),
        ("replica", "校样副本"),
        ("project", "展会图册"),
        ("project", "录音索引"),
        ("service", "版式合成"),
        ("replica", "夜间副本"),
        ("project", "海报拼版"),
        ("service", "封面预取"),
        ("project", "外卖结算"),
        ("database", "账目库"),
        ("service", "对账"),
        ("project", "原料批次"),
        ("project", "样张裁切"),
    ]
    edges = [
        (2, "requires", 1),
        (3, "requires", 1),
        (4, "requires", 3),
        (5, "requires", 1),
        (6, "has_copy", 5),
        (7, "requires", 4),
        (8, "requires", 4),
        (9, "requires", 8),
        (10, "has_copy", 9),
        (11, "requires", 1),
        (12, "requires", 14),
        (14, "requires", 13),
        (15, "requires", 13),
        (16, "requires", 8),
    ]
    if shape == "empty":
        edges = [(src, k, 13 if dst == 1 else dst) for src, k, dst in edges]
    if shape in ("busy", "empty"):
        for i in range(56):
            labels.append(("service", f"格式转换-{i + 1}"))
            edges.append((len(labels), "requires", 1))
    rng = random.Random(seed)
    ids = rng.sample(range(101, 101 + len(labels)), len(labels))
    links = rng.sample(range(201, 201 + len(edges)), len(edges))
    register(
        path,
        [(i, *a) for i, a in zip(ids, labels)],
        [(i, ids[s - 1], k, ids[t - 1]) for i, (s, k, t) in zip(links, edges)],
        "setup-deep" if shape == "deep" else "setup-busy",
    )


class PageReader(Reader):
    def __init__(self, path, task, case, prefix):
        super().__init__(path, task, "paged" if case == "paged" else "native", prefix)
        self.wide = case == "wide"

    def prepare(self, d):
        request = super().prepare(d)
        if request["op"] == "dependencies" and self.wide:
            request["budget"]["output"] = 8
        return request

    def close_record(self):
        return dict(super().close_record(), scans=self.scans)


def jobs(models):
    options = {}
    if models[-1] == "projection":
        return [
            {
                "model": models[0],
                "seed": seed,
                "shape": shape,
                "case": case,
                "json_mode": True,
            }
            for shape, seed in [("busy", 83), ("busy", 317), ("empty", 212)]
            for case in ("eight", "bulk", "focused")
        ]
    if models[-1] == "json":
        models, options = models[:-1], {"json_mode": True}
    return [
        dict(model=m, shape=shape, seed=seed, case=case, **options)
        for m in models
        for seed in SEEDS
        for shape in ("small", "deep")
        for case in ("paged", "native", "wide")
    ]


def response_type(data):
    """Classify formatting without logging unstructured model output."""
    try:
        content = data["choices"][0]["message"].get("content") or ""
    except (IndexError, KeyError, TypeError, AttributeError):
        return "schema"
    if not isinstance(content, str) or not content.strip():
        return "empty"
    try:
        return "object" if isinstance(json.loads(content), dict) else "non-object"
    except ValueError:
        if content.lstrip().startswith(chr(96) * 3):
            return "fenced"
        try:
            json.JSONDecoder().raw_decode(content.lstrip())
            return "trailing"
        except ValueError:
            return "mixed" if "{" in content else "text"


def run(send, job, prefix):
    from scope import ScopeReader

    formats = []

    def request(data):
        if job.get("json_mode"):
            data = dict(data, response_format={"type": "json_object"})
        response = send(data)
        formats.append(response_type(response))
        return response

    SCRATCH.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
        path = Path(tmp) / "work"
        setup(path, job["shape"], job["seed"])
        row = session(
            request,
            job["model"],
            path,
            job["case"],
            "A",
            job["seed"],
            prefix,
            {},
            ScopeReader if job["shape"] in ("busy", "empty") else PageReader,
        )
        return dict(row, formats=formats)
