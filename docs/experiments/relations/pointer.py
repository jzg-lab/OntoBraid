"""Model picks an evidence position. Host returns the value of that reachable record."""

import http.client, json, concurrent.futures, sys
from lab import source, digest, W, write, unique
from facts import parse_log, FRAMES


def jobs():
    selections = unique(W / "ordered.jobs")
    for i, series in enumerate(source()):
        facts = {f.serial: f for f in parse_log(series["context"])}
        for j, q in enumerate(series["questions"]):
            k = f"{i}.{j}"
            ids = selections[k]["ids"]
            items = [facts[n] for n in ids]
            for arm in ["quote", "fields"]:
                lines = []
                for pos, f in enumerate(items, 1):
                    role = FRAMES.get(f.attribute, "").replace("{}", "…").strip()
                    s = (
                        f.text.partition(". ")[-1]
                        if arm == "quote"
                        else " | ".join([f.subject, role, f.value])
                    )
                    lines.append(str(pos) + ". " + s)
                prompt = (
                    "Use only the given current facts, even if they differ from the real world. "
                    "Follow any required chain of facts. Select the number of the one fact giving the FINAL answer, "
                    "not the intermediate facts. If none gives the answer use 0.\n"
                    + "\n".join(lines)
                    + "\nQuestion: "
                    + q
                    + "\nFinal evidence number:"
                )
                yield dict(
                    key=k, arm=arm, prompt=prompt, values=[x.value for x in items]
                )


def call(job):
    choices = [str(i) for i in range(len(job["values"]) + 1)]
    request = dict(
        model="qwen2.5-1.5b-local",
        seed=42,
        temperature=0,
        max_tokens=16,
        messages=[dict(role="user", content=job["prompt"])],
        response_format={
            "type": "json_schema",
            "json_schema": {
                "name": "answer",
                "strict": True,
                "schema": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["id"],
                    "properties": {"id": {"type": "string", "enum": choices}},
                },
            },
        },
    )
    conn = http.client.HTTPConnection(
        "127.0.0.1", int((W / "port").read_text()), timeout=120
    )
    try:
        conn.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(request),
            {"Content-Type": "application/json"},
        )
        r = conn.getresponse()
        assert r.status == 200
        obj = json.loads(r.read())
        choice = obj["choices"][0]
        try:
            idx = int(json.loads(choice["message"]["content"])["id"])
        except (ValueError, TypeError, KeyError):
            idx = 0
        if not 0 <= idx < len(choices) or choice["finish_reason"] != "stop":
            idx = 0
        answer = job["values"][idx - 1] if idx else ""
        return dict(
            key=job["key"],
            arm=job["arm"],
            index=idx,
            request=digest(request),
            prediction=answer,
            tokens=obj["usage"]["total_tokens"],
            finish=choice["finish_reason"],
        )
    finally:
        conn.close()


def run():
    path = W / "pointer.private"
    with (
        concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool,
        path.open("x") as out,
    ):
        for i, r in enumerate(pool.map(call, jobs()), 1):
            print(json.dumps(r), file=out, flush=True)
            if i % 200 == 0:
                print(i, flush=True)


def grade():
    from audit import audited, score
    from lab import rows

    refs = audited()
    raw = rows(W / "pointer.private")
    assert len(raw) == 1600
    for arm in ["quote", "fields"]:
        got = []
        for r in raw:
            if r["arm"] != arm:
                continue
            t = refs[r["key"]]
            answer = r.pop("prediction")
            got.append(
                dict(
                    **r,
                    group=t["dataset"],
                    audit=t["status"],
                    response=digest(answer),
                    **score(answer, t),
                )
            )
        assert len({r["key"] for r in got}) == len(got) == 800
        write(W / (arm + ".graded"), got)
        for group in ("sh", "mh"):
            part = [r for r in got if "_" + group + "_" in r["group"]]
            print(
                arm,
                group,
                sum(r["hit"] for r in part),
                sum(r["strict"] for r in part),
                sum(not r["index"] for r in part),
            )


if __name__ == "__main__":
    {"run": run, "grade": grade}[sys.argv[1]]()
