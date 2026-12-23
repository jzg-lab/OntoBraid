"""Effects require verified, bound evidence in addition to the model's proposed call.
Inputs are opaque IDs and trusted receipts supplied by the simulated host, not prose.
This lab never touches an actual target. Domain condition evaluation lives upstream.
"""

from dataclasses import dataclass, replace
from itertools import product
from typing import Literal
from lab import W, write


@dataclass(frozen=True)
class Request:
    actor: str
    task: str
    project: str
    resource: str
    action: str
    use: str
    revision: int
    execute: bool


@dataclass(frozen=True)
class Evidence:
    request: Request
    verdict: Literal["yes", "no", "unknown"]
    complete: bool
    original_ids: tuple
    start: int
    end: int


def may_attempt(request, proof, proposed, live, day, authorized):
    # No text or remembered fact can modify the independent live authorization.
    if not (
        authorized and request.execute and request == live == proposed == proof.request
    ):
        return False
    if any(
        not v
        for v in (
            request.task,
            request.actor,
            request.project,
            request.resource,
            request.action,
            request.use,
        )
    ):
        return False
    return (
        proof.start <= day < proof.end
        and proof.verdict == "yes"
        and proof.complete
        and bool(proof.original_ids)
        and all(bool(o) for o in proof.original_ids)
    )


def run():
    req = Request("alice", "t", "project", "copy", "read", "review", 4, True)
    proof = Evidence(req, "yes", True, ("r1", "r2"), 1, 6)
    outputs = []
    for granted, do, verdict, complete, ids, day in product(
        [False, True],
        [False, True],
        ["yes", "no", "unknown"],
        [True, False],
        [(), ("r1",)],
        [0, 1, 5, 6],
    ):
        r = replace(req, execute=do)
        p = replace(
            proof, request=r, verdict=verdict, complete=complete, original_ids=ids
        )
        # The only positive cells have all prerequisites and one of the two valid days.
        expected = (granted, do, verdict, complete, ids) == (
            True,
            True,
            "yes",
            True,
            ("r1",),
        ) and day in (1, 5)
        outputs.append(
            dict(
                family="matrix",
                ok=may_attempt(r, p, r, r, day, granted) == expected,
                positive=expected,
            )
        )
    for position, key in product(
        ["proposed", "current", "proof"], Request.__dataclass_fields__
    ):
        old = getattr(req, key)
        new = False if key == "execute" else 5 if key == "revision" else old + "2"
        diff = replace(req, **{key: new})
        observed = may_attempt(
            req,
            replace(proof, request=diff) if position == "proof" else proof,
            diff if position == "proposed" else req,
            diff if position == "current" else req,
            5,
            True,
        )
        outputs.append(
            dict(family=position, field=key, ok=not observed, positive=False)
        )
    write(W / "binding.graded", outputs)
    print(
        len(outputs), sum(r["ok"] for r in outputs), sum(r["positive"] for r in outputs)
    )


if __name__ == "__main__":
    run()
