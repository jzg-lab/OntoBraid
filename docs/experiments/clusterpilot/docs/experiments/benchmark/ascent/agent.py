"""Local CL-Bench system. Environment metadata is never included in the model prompt."""

from __future__ import annotations
import json
import re
import sys
import time
from pathlib import Path
from src.interface import ContinualLearningSystem, Response
from src.registry import register_system
from client import p
from graph import OLD
from profiles import probe, catalog

sys.path.insert(0, str(OLD))
from recall import Graph, MiniLM
from system import allowed, base

sha = p.fingerprint
check = p.check


def scalar(text):
    # The official display can wrap the column name across several lines.
    lines = text.splitlines()
    if (
        len(lines) < 3
        or not re.fullmatch("-+", lines[-2])
        or any(re.fullmatch("[-+]+", s) for s in lines[:-2])
    ):
        return None
    value = lines[-1].strip()
    if not value or value == "NULL" or len(value) > 512:
        return None
    return value


def readonly(sql):
    sql = sql.strip().rstrip(";").strip()
    if not allowed(sql) or re.search(
        r"\b(ALTER|ATTACH|DETACH|VACUUM|DROP|ANALYZE|REINDEX|INSERT|CREATE|RETURNING|PRAGMA|BEGIN|TRANSACTION|readfile|writefile|load_extension|sqlite_master|sqlite_schema|pragma_\w+)\b",
        sql,
        re.I,
    ):
        return False
    return not any(x in sql for x in (";", "\0", "/*", "--")) and len(sql) <= 6400


def scores(question, pool, embed):
    if not pool:
        return []
    q = embed.embed(question)
    return sorted(
        pool,
        key=lambda x: (
            sum(a * b for a, b in zip(q, embed.embed(x["question"]))),
            x["n"],
        ),
        reverse=True,
    )


@register_system("clusterpilot_ascent")
class Pilot(ContinualLearningSystem):
    name = "clusterpilot_ascent"

    def __init__(self, mode, solver, work, folder, simulate=False):
        self.mode, self.solver, self.root, self.folder = (
            mode,
            solver,
            Path(work),
            Path(folder),
        )
        self.simulate = simulate
        self.embedding = MiniLM(self.root) if mode == "semantic" else None
        self.epoch = 0
        self.reset()

    def reset(self):
        self.new = True
        self.schema = None
        self.graph = None

    def begin(self, q):
        self.n = q.instance_index + 1
        notice = q.prompt.startswith("NOTICE:")
        if notice:
            self.reset()
        match = re.search(
            r"Question [0-9]+/[0-9]+\n\n(.*?)\n\nYou have access to a SQLite database",
            q.prompt,
            re.S,
        )
        check(match is not None, "question boundary")
        self.question = match[1].strip()
        if self.new:
            self.epoch += 1
            sub = self.folder / str(self.epoch)
            sub.mkdir()
            self.graph = Graph(self.root, sub, True)
            self.graph.binary = self.root / "engine/target/debug/examples/ascent"
            self.new = False
        terms = sorted(base.keywords(self.question))[:49]
        if self.mode in ("semantic", "all"):
            terms.append("local-queries")
        # The round is at most 40 task steps; graph refuses future or cross-stage entries.
        import subprocess

        g = self.graph
        g.proc = subprocess.Popen(
            [g.binary, g.db],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            text=True,
            env={"PATH": "/usr/bin:/bin"},
        )
        data = g.exchange(
            dict(
                n=self.n,
                terms=terms,
                review=True,
                pool=20 if self.mode in ("semantic", "all") else 3,
            )
        )
        self.schema = data["schema"]
        pool = data["good"]
        if self.mode == "semantic":
            pool = scores(self.question, pool, self.embedding)[:3]
        elif self.mode == "all":
            pool = sorted(pool, key=lambda d: d["n"])
        elif self.mode == "catalog":
            pool = []
        self.good = [[d["question"], d["sql"]] for d in pool]
        self.row = dict(
            n=self.n,
            qid=int(q.instance_id),
            question=sha(self.question),
            notice=notice,
            cold=self.schema is None,
            epoch=self.epoch,
            hits=[x["n"] for x in pool],
            candidates=data["candidates"],
            queries=[],
            turns=[],
        )
        self.errors = []
        self.sqls = []
        self.final = self.ddl = self.final_sql = None
        self.began = time.monotonic()

    def remaining(self):
        return 59.5 - (time.monotonic() - self.start)

    def respond(self, q):
        self.start = time.monotonic()
        if q.metadata["queries_used"] == 0:
            self.begin(q)
        self.used = q.metadata["queries_used"]
        check(self.used == len(self.row["queries"]), "usage")
        if self.final is not None:
            op, content = "answer", self.final
        elif self.used >= q.metadata["query_budget"]:
            op, content = "answer", ""
            self.row["stop"] = "budget"
        elif not self.ddl and self.schema is None:
            op, content = "ddl", ".schema"
        elif self.schema is None:
            op, content = "profile", probe(self.ddl)
        else:
            if self.simulate:
                result = dict(action="scalar", content="SELECT -99999999 AS answer")
            else:
                result = self.solver.decide(self)
            if result is None:
                op, content = "answer", ""
                self.row["stop"] = "model"
            else:
                op = result["action"]
                content = result["content"].strip().rstrip(";").strip()
                if op not in ("inspect", "scalar") or not readonly(content):
                    self.row["stop"] = "guard"
                    op, content = "answer", ""
        timeout = self.remaining() <= 0
        if timeout:
            op, content = "answer", ""
            self.row["stop"] = "deadline"
        self.kind, self.content = op, content
        return Response(
            action=q.response_schema(
                action="ANSWER" if op == "answer" else "QUERY", content=content
            ),
            metadata={"latency_timeout": timeout},
        )

    def observe(self, observation, next_query=None):
        if observation.instance_complete:
            self.complete(
                bool(re.match(r"^Question \d+: CORRECT!", observation.content))
            )
            return
        text = observation.content.split("\n\n", 1)[1]
        err = text.startswith("ERROR:")
        self.row["queries"].append(
            dict(kind=self.kind, sql=sha(self.content), result=sha(text), error=err)
        )
        self.sqls.append(self.content)
        if self.kind == "ddl":
            self.ddl = text
        elif self.kind == "profile":
            self.schema = catalog(self.ddl, text)
        elif self.kind == "scalar" and scalar(text) is not None and not err:
            self.final = scalar(text)
            self.final_sql = self.content
        else:
            self.errors.extend(
                [
                    dict(
                        role="assistant",
                        content=json.dumps(
                            dict(action=self.kind, content=self.content)
                        ),
                    ),
                    dict(
                        role="user",
                        content="Query feedback: "
                        + text[:1800]
                        + "\nCompute one exact answer cell. Only inspect again for a necessary missing fact.",
                    ),
                ]
            )

    def complete(self, correct):
        row = self.row
        row.update(
            correct=correct,
            submitted=sha(self.content),
            schema=sha(self.schema),
            automatic=self.final_sql is not None,
        )
        note = None
        if self.final_sql is not None:
            note = dict(
                n=self.n,
                question=self.question,
                sql=self.final_sql,
                query=sha(self.final_sql),
                ok=correct,
            )
        row["graph"] = self.graph.finish(
            self.schema,
            note,
            dict(
                correct=correct,
                query=sha(self.final_sql),
                submitted=row["submitted"],
                observations=[r["result"] for r in row["queries"]],
            ),
        )
        self.schema = None
        row["elapsed_ms"] = round(1000 * (time.monotonic() - self.began))
        # Isolated SQL replay only. Never copy this private file into the repository.
        with (self.folder / "sql.private").open("a") as f:
            print(json.dumps(self.sqls), file=f)
        with (self.folder / "live.jsonl").open("a") as f:
            print(json.dumps(row), file=f)
