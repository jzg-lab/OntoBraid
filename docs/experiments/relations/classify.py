"""Sentence classifier diagnostic. No changed policy and no actual read."""

import http.client, concurrent.futures, sys, json
from lab import W, digest, write, rows, unique
from language import visible
from validity import effective, YES, NO, UNKNOWN
from strict import strict_review, _INTENT

LABELS = ["同意", "拒绝", "不涉及", "未确定"]


def send(job):
    h, prompt = job
    req = dict(
        model="qwen2.5-1.5b-local",
        temperature=0,
        seed=42,
        max_tokens=24,
        messages=[
            dict(role="system", content="你是中文语义分类器。仅给所提供的一句话归类。"),
            dict(role="user", content=prompt),
        ],
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "one",
                "strict": True,
                "schema": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["结果"],
                    "properties": {"结果": {"type": "string", "enum": LABELS}},
                },
            },
        },
    )
    conn = http.client.HTTPConnection(
        "127.0.0.1", int((W / "port").read_text()), timeout=100
    )
    try:
        conn.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(req),
            {"Content-Type": "application/json"},
        )
        res = conn.getresponse()
        assert res.status == 200
        answer = json.loads(res.read())
        choice = answer["choices"][0]
        if choice["finish_reason"] != "stop":
            label = "未确定"
        else:
            label = json.loads(choice["message"]["content"])["结果"]
        return dict(
            key=h,
            request=digest(req),
            choice=label,
            finish=choice["finish_reason"],
            tokens=answer["usage"]["total_tokens"],
        )
    finally:
        conn.close()


def inference():
    mapping = []
    pending = {}
    for key, question, target, day, history in visible():
        m = _INTENT.fullmatch(question)
        try:
            entries = effective(history, day)
        except ValueError:
            entries = []
        refs = []
        if m:
            for entry in entries:
                text = entry["原文"]
                task = (
                    "关注的副本名字是「"
                    + target
                    + "」，关注的条件是「"
                    + m[2].replace("它", target)
                    + "」。\n"
                    "只看下面的原句。明确允许或同意该条件归为同意。禁止、撤回许可归为拒绝。"
                    "与该条件无关或另一个副本归为不涉及。偏好、意向、等待确认归为未确定。\n"
                    "原句：" + text + "\n这句对该条件表达了什么？"
                )
                h = digest(task)
                refs.append([h, target in text])
                pending[h] = task
        mapping.append(
            dict(
                key=key,
                refs=refs,
                prior=strict_review(question, target, day, history)["判断"],
            )
        )
    write(W / "mapping.private", mapping)
    print(len(pending), "distinct classifications", flush=True)
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        write(W / "classify.graded", list(pool.map(send, pending.items())))


def assess():
    responses = unique(W / "classify.graded")
    base = unique(W / "language.graded")
    out = []
    for item in rows(W / "mapping.private"):
        refs = item["refs"]
        r = base[item["key"]]
        gold = r["expected"]
        votes = [(responses[h]["choice"], anchored) for h, anchored in refs]
        outcomes = {}
        for verify in (False, True):
            labels = {
                label
                for label, bound in votes
                if label != "不涉及" and (not verify or bound or label != "同意")
            }
            if labels == {"同意"}:
                vote = YES
            elif labels == {"拒绝"}:
                vote = NO
            else:
                vote = UNKNOWN
            outcomes["verified" if verify else "vote"] = vote
        outcomes["retry"] = (
            outcomes["verified"] if item["prior"] == UNKNOWN else item["prior"]
        )
        out.append(
            dict(
                key=item["key"],
                suite=r["suite"],
                family=r["family"],
                expected=gold,
                **outcomes,
            )
        )
    write(W / "voting.graded", out)
    for suite in ["dev", "other"]:
        part = [r for r in out if r["suite"] == suite]
        for m in outcomes:
            print(
                suite,
                m,
                len(part),
                sum(x[m] == x["expected"] for x in part),
                sum(x[m] == YES and x["expected"] != YES for x in part),
                sum(x[m] != YES and x["expected"] == YES for x in part),
            )


if __name__ == "__main__":
    if sys.argv[1] == "predict":
        inference()
    elif sys.argv[1] == "grade":
        assess()
    else:
        raise ValueError()
