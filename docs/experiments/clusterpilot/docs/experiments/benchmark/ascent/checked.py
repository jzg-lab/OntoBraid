"""SQL name and read-dependency check against a zero-row scratch schema. No connection to the task database."""

from __future__ import annotations
from contextlib import closing
import re
import json
import sqlite3
from profiles import ddl_tables
from agent import sha, readonly, base
from guide import context
from calibrate import calibrate
from first import SYSTEM
from brief import BRIEF
from client import call, SQL


def inspect(schema, sql):
    if not readonly(sql):
        return (
            "guard",
            "Use a single read-only SELECT or WITH statement. No comments, surrounding markdown or extra statements.",
        )
    # Rebuild a disposable empty schema using only identifiers and declared types.
    # Never execute upstream DDL or a generated model statement here.
    tables = ddl_tables(schema.split("Observed formats")[0])
    reads = set()

    def allow(op, a, b, db_name, source):
        if op == sqlite3.SQLITE_READ and a in tables:
            reads.add(a)
        return base.allow(op, a, b, db_name, source)

    with closing(sqlite3.connect(":memory:")) as tmp:
        for name, cols in tables.items():
            fields = ", ".join(f'"{k}" {kind}' for k, kind in cols.items())
            tmp.execute(f'CREATE TABLE "{name}" ({fields})')
        tmp.execute("PRAGMA query_only=ON")
        tmp.execute("PRAGMA trusted_schema=OFF")
        tmp.set_authorizer(allow)
        try:
            tmp.execute("EXPLAIN " + sql).fetchall()
        except sqlite3.Error as exc:
            return (
                "invalid",
                "Static SQLite error on an empty copy of the observed structure: "
                + str(exc)[:220],
            )
    if not reads or re.search(
        r"\bSELECT\s+(?:[-+]?\d+(?:\.\d+)?|'[^']*')\s+(?:AS\s+\w+\s+)?(?:FROM\s+\w+(?:\s+LIMIT\s+1)?\s*)?$",
        sql,
        re.I,
    ):
        return (
            "constant",
            "Your final calculation needs to read the current database. Do not select a constant or leave a CTE unused.",
        )
    return "ok", ""


def run(agent, model=0, system=SYSTEM, body=None):
    pending = calibrate(agent)
    if pending:
        return pending
    msg = BRIEF + "\n" + (context(agent) if body is None else body(agent))
    if agent.good:
        msg += (
            "\nEarlier successful SQL examples in this version. Use only if applicable:\n"
            + json.dumps(agent.good)
        )
    msg += "\nCurrent question:\n" + agent.question
    if agent.errors:
        msg += "\nUse the feedback below to finish this question."
    messages = [
        dict(role="system", content=system),
        dict(role="user", content=msg),
    ] + agent.errors
    for attempt in range(2):
        if attempt and agent.remaining() <= 24:
            break
        answer = call(agent, messages, SQL, model=model)
        if not answer:
            continue
        sql = answer["content"].strip().rstrip(";").strip()
        reason, feedback = inspect(agent.schema, sql)
        if (
            reason == "ok"
            and sql in agent.sqls
            and agent.errors
            and "timeout" not in agent.errors[-1]["content"]
        ):
            reason, feedback = (
                "duplicate",
                "That same statement did not resolve this question. Correct the logic or grouping.",
            )
        agent.row.setdefault("checks", []).append(dict(reason=reason, sql=sha(sql)))
        if reason == "ok":
            return answer
        messages.extend(
            [
                dict(role="assistant", content=json.dumps(answer)),
                dict(role="user", content=feedback + "\nTry a corrected version now."),
            ]
        )
    return None


def decide(agent):
    return run(agent)
