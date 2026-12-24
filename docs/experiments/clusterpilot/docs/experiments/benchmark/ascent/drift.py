"""A non-scored check of the actual schema delivered by the upstream baseline and sequential paths."""

from pathlib import Path
import sys
from trial import setup
from graph import HERE


def observe(index):
    from src.interface import Response
    from src.tasks.database_exploration.task import DatabaseExploration
    from agent import sha

    t = DatabaseExploration(schedule="default", run_index=0)
    try:
        if index is None:
            q = t.reset()
            states = {}
            for n in range(1, 22):
                if n in (1, 21):
                    result = t.step(
                        Response(
                            action=q.response_schema(action="QUERY", content=".schema")
                        )
                    )
                    states[str(n)] = dict(
                        schema=sha(result.observation.content.split("\n\n", 1)[1]),
                        notice=q.prompt.startswith("NOTICE:"),
                        id_hash=sha(q.instance_id),
                    )
                    q = result.next_query
                q = t.step(
                    Response(action=q.response_schema(action="ANSWER", content=""))
                ).next_query
            return states
        q = t.reset_baseline_instance(index)
        result = t.step(
            Response(action=q.response_schema(action="QUERY", content=".schema"))
        )
        obs = dict(
            schema=sha(result.observation.content.split("\n\n", 1)[1]),
            notice=q.prompt.startswith("NOTICE:"),
            id_hash=sha(q.instance_id),
        )
        t.step(Response(action=q.response_schema(action="ANSWER", content="")))
        return obs
    finally:
        t.evaluate()


if __name__ == "__main__":
    w = Path(sys.argv[1]).resolve()
    setup(w)
    import protocol as p

    stages = observe(None)
    isolated = observe(20)
    p.check(
        stages["21"]["id_hash"] == isolated["id_hash"]
        and stages["1"]["schema"] != stages["21"]["schema"],
        "baseline control",
    )
    info = dict(
        run=stages,
        one_isolated=isolated,
        isolated_uses_post_schema=isolated["schema"] == stages["21"]["schema"],
        isolated_uses_pre_schema=isolated["schema"] == stages["1"]["schema"],
        files={
            n: p.sha(w / "meta/src" / n)
            for n in [
                "interface.py",
                "runs/baseline.py",
                "tasks/database_exploration/task.py",
            ]
        },
    )
    target = HERE / "drift.json"
    if "--save" in sys.argv:
        p.write(target, info)
    p.check(p.read(target) == info, "change in baseline behavior")
    print(
        "isolated post-stage schema matches sequential post-stage:",
        info["isolated_uses_post_schema"],
    )
