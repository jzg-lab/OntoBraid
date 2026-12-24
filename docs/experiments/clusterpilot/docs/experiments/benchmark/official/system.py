"""One front end, five memory settings. Never consume a task path or answer key."""

import json
import re
import sys
import time
from pathlib import Path
from src.interface import ContinualLearningSystem, Response
from src.usage import UsageEvent
from src.registry import register_system
from recall import Graph, Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from transfer.public import run as base

sha = base.p.fingerprint
check = base.p.check
PLAN = json.loads((HERE / "plan.json").read_text())
MODEL = PLAN["model"]
check(MODEL == base.MODEL, "frontend drift")


def sample_query(schema):
    # Reuse the frozen DDL-to-SQL transform without ever opening a DB.
    tables = re.findall(
        r'CREATE TABLE\s+["`]?([a-zA-Z_0-9]+)["`]?\s*\((.*?)\)', schema, re.I | re.S
    )
    pieces = []
    for table, columns in tables[:45]:
        names = re.findall(
            r'(?:^|,)\s*["`]?([a-zA-Z_0-9]+)["`]?\s+(?:INTEGER|BIGINT|REAL|TEXT|NUMERIC|FLOAT)',
            columns,
            re.I,
        )
        names = [
            c
            for c in names
            if not re.search(
                "user|reviewer|customer|account|email|address|body|description|content",
                c,
                re.I,
            )
        ]
        if names:
            sample = " || ', ' || ".join(
                f"""'{n}=' || ifnull(substr("{n}",1,38),'NULL')""" for n in names[:14]
            )
            pieces.append(
                f"""SELECT '{table}' AS tbl,(SELECT {sample} FROM "{table}" LIMIT 1) AS sample"""
            )
    check(pieces, "no parseable tables")
    return " UNION ALL ".join(pieces)


def allowed(sql):
    return re.match(r"^(SELECT|WITH)\b", sql, re.I) and not re.search(
        r"\b(UPDATE|DELETE|REPLACE\s+INTO|INSERT|CREATE|ATTACH|DETACH|DROP|PRAGMA|load_extension|readfile|writefile|randomblob|zeroblob)\b",
        sql,
        re.I,
    )


@register_system("clusterpilot_local")
class Analyst(ContinualLearningSystem):
    # Set by the local runner. No credentials in run parameters or captured traces.
    name = "clusterpilot_local"

    def __init__(self, arm):
        self.arm = arm
        self.epoch = 0
        self.vector = None
        self.graph = None
        self.schema = None
        self.new = True

    def reset(self):
        if self.vector:
            self.vector.close()
        self.schema = self.graph = self.vector = None
        self.history = []
        self.new = True

    def begin(self, q):
        notice = q.prompt.startswith("NOTICE:")
        if notice:
            self.reset()
        self.n = q.instance_index + 1
        self.question = (
            q.prompt.split("You have access to a SQLite database")[0]
            .split(f"Question {self.n}/40\n\n")[-1]
            .strip()
        )
        check(self.question and len(self.question) < 4000, "question boundary")
        if self.new:
            self.epoch += 1
            folder = self.folder / str(self.epoch)
            folder.mkdir()
            if self.arm in ("graph", "review"):
                self.graph = Graph(self.root, folder, self.arm == "review")
            if self.arm == "mem0":
                self.vector = Vector(self.root, folder)
            self.new = False
        hits = self.history
        warnings = []
        candidates = None
        if self.graph:
            data = self.graph.recall(self.n, sorted(base.keywords(self.question))[:50])
            self.schema = data["schema"]
            hits, warnings, candidates = data["good"], data["bad"], data["candidates"]
        elif self.vector:
            hits = self.vector.search(self.question)
        self.good = [[d["question"], d["sql"]] for d in hits]
        self.bad = [[d["question"], d["sql"]] for d in warnings]
        self.row = dict(
            n=self.n,
            qid=int(q.instance_id),
            question=sha(self.question),
            notice=notice,
            cold=self.schema is None,
            epoch=self.epoch,
            hits=[x["n"] for x in hits],
            warnings=[x["n"] for x in warnings],
            candidates=candidates,
            queries=[],
            turns=[],
        )
        self.messages = []
        self.original = q.prompt
        self.ddl = self.final = self.scalar_sql = None
        self.began = time.monotonic()

    def respond(self, q):
        start = time.monotonic()
        used = q.metadata["queries_used"]
        if not used:
            self.begin(q)
        self.kind, content = self.decide(used)
        timeout = time.monotonic() - start > 60 or (
            self.row["turns"] and self.row["turns"][-1].get("error") == "deadline"
        )
        if timeout:
            self.kind, content = "answer", ""
        self.content = content
        action = "ANSWER" if self.kind == "answer" else "QUERY"
        return Response(
            action=q.response_schema(action=action, content=content),
            metadata={"latency_timeout": bool(timeout)},
        )

    def decide(self, used):
        if self.schema is None:
            return ("probe", sample_query(self.ddl)) if self.ddl else ("ddl", ".schema")
        if self.final is not None:
            return "answer", self.final
        if not self.messages:
            prompt = re.sub(
                r"Queries used so far this question: \d+/",
                f"Queries used so far this question: {used}/",
                self.original,
            )
            prompt += "\nObserved schema and formats:\n" + self.schema
            if self.good:
                prompt += (
                    "\nPreviously successful examples, no answers:\n"
                    + json.dumps(self.good)
                )
            if self.bad:
                prompt += (
                    "\nPrior failed attempt. Its result was wrong; check assumptions before reusing:\n"
                    + json.dumps(self.bad)
                )
            self.messages = [
                dict(role="system", content=base.SYSTEM),
                dict(role="user", content=prompt),
            ]
        a = base.ask(self.send, self.messages, self.row["turns"])
        t = self.row["turns"][-1]
        self.record_usage_event(
            UsageEvent(
                call_type="completion", model=MODEL, total_tokens=t.get("tokens")
            )
        )
        if not a:
            return "answer", ""
        content = a["content"].strip()
        if a["action"] == "answer":
            return "answer", content
        if used >= 15 or not allowed(content):
            self.row["stopped"] = "budget" if used >= 15 else "guard"
            return "answer", ""
        self.messages.append(dict(role="assistant", content=json.dumps(a)))
        return a["action"], content

    def observe(self, observation, next_query=None):
        if observation.instance_complete:
            self.complete(
                bool(re.match(r"^Question \d+: CORRECT!", observation.content))
            )
            return
        text = observation.content.split("\n\n", 1)[1]
        self.row["queries"].append(
            dict(
                kind=self.kind,
                sql=sha(self.content),
                result=sha(text),
                error=text.startswith("ERROR:"),
            )
        )
        if self.kind == "ddl":
            self.ddl = text
        elif self.kind == "probe":
            self.schema = (
                self.ddl + "\nFirst-row format samples (not exhaustive):\n" + text
            )
        elif self.kind == "scalar" and base.scalar(text) is not None:
            self.final = base.scalar(text)
            self.scalar_sql = self.content
        else:
            self.messages.append(dict(role="user", content=observation.content[:3900]))

    def complete(self, correct):
        row = self.row
        row.update(
            correct=correct,
            submitted=sha(self.content),
            schema=sha(self.schema),
            automatic=self.scalar_sql is not None,
        )
        note = None
        if self.scalar_sql is not None:
            note = dict(
                n=self.n,
                question=self.question,
                sql=self.scalar_sql,
                query=sha(self.scalar_sql),
                ok=correct,
            )
            if correct and self.arm == "history":
                self.history.append(note)
            elif correct and self.vector:
                self.vector.add(note)
        if self.graph:
            row["graph"] = self.graph.finish(
                self.schema,
                note,
                dict(
                    correct=correct,
                    query=sha(self.scalar_sql),
                    submitted=row["submitted"],
                    observations=[r["result"] for r in row["queries"]],
                ),
            )
            self.schema = None
        row["elapsed_ms"] = round(1000 * (time.monotonic() - self.began))
        self.emit(row)
