"""Follow-up on terse action selection after the first response."""

import sys

from choices import LABELS, LIMIT, points
from choices import request as baseline
from common import LOCAL, local, measured, run_batch, schedule


def jobs(on_device):
    assert on_device
    cells = [
        {
            "kind": "progression",
            "index": i,
            "target": stage,
            "swapped": False,
            "fmt": "constrained",
            "variant": v,
        }
        for i in range(len(LABELS))
        for stage in range(1, len(points(i)[1]) + 1)
        for v in ("remove", "order", "done", "available")
    ]
    return schedule(cells, (LOCAL,), 3, 3103)


def request(j):
    msg, settings = baseline(dict(j, variant="rule"))
    v = j["variant"]
    if v == "remove":
        msg[0]["content"] = msg[0]["content"].removeprefix("从项目端开始查，")
    if v == "order":
        query = points(j["index"])[0]
        msg[1]["content"] = msg[1]["content"].removeprefix(query) + query
    if v == "done":
        msg[0]["content"] = msg[0]["content"].replace(
            "从项目端开始查，按实际结果决定下一步。",
            "选择下一步，已有记录表示已经执行。",
        )
    if v == "available":
        prop = settings["response_format"]["json_schema"]["schema"]["properties"][
            "action"
        ]
        prop["enum"] = prop["enum"][j["target"] :]
    return msg, settings


def run(j, send):
    msg, settings = request(j)
    t = measured(send, j["model"], msg, settings, LIMIT)
    return {"turns": [t], "status": t.get("error", "answer")}


if __name__ == "__main__":
    run_batch(sys.argv[1], jobs(True), run, local, 1)
