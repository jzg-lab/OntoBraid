"""Local model. Only query, instructions and retrieved context go to inference."""

import concurrent.futures
import http.client
import time
from shared import Pair, W, digest, json, re


def complete(job):
    key, prompt, limit, info = job
    start = time.monotonic()
    data = dict(key=key, request=digest(prompt), **info)
    conn = http.client.HTTPConnection(
        "127.0.0.1", int((W / "port").read_text()), timeout=150
    )
    try:
        req = dict(
            model="qwen2.5-1.5b-local",
            temperature=0,
            seed=42,
            max_tokens=limit,
            messages=[dict(role="user", content=prompt)],
        )
        conn.request(
            "POST",
            "/v1/chat/completions",
            json.dumps(req),
            {"Content-Type": "application/json"},
        )
        res = conn.getresponse()
        obj = json.loads(res.read())
        if res.status != 200:
            return data | dict(error=res.status, prediction="")
        choice = obj["choices"][0]
        data.update(
            prediction=choice["message"]["content"].strip(),
            finish=choice["finish_reason"],
            usage=obj["usage"],
        )
    except Exception as e:
        data.update(error=type(e).__name__, prediction="")
    finally:
        conn.close()
    return data | dict(ms=round(1000 * (time.monotonic() - start)))


def batch(jobs, out):
    done = set()
    if out.exists():
        done = {x["key"] for x in map(json.loads, out.open())}
    todo = [x for x in jobs if x[0] not in done]
    assert len(set(j[0] for j in jobs)) == len(jobs)
    print(out.name, len(todo), "pending", flush=True)
    with (
        out.open("a") as f,
        concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool,
    ):
        for i, res in enumerate(pool.map(complete, todo)):
            print(json.dumps(res, ensure_ascii=False), file=f, flush=True)
            if i % 100 == 0:
                print(out.name, i, res.get("error", "ok"), flush=True)


def dialogues(pair):
    data = json.loads((W / "loco/data/locomo10.json").read_text())
    for ix, episode in enumerate(data):
        history = episode["conversation"]
        docs = []
        refs = []
        for key, turns in history.items():
            if re.fullmatch(r"session_\d+", key):
                for t in turns:
                    docs.append(
                        history[key + "_date_time"]
                        + " "
                        + t["speaker"]
                        + ": "
                        + t["text"]
                        + " "
                        + t.get("blip_caption", "")
                    )
                    refs.append(t["dia_id"])
        questions = [row["question"] for row in episode["qa"]]
        for j, (question, (common, weighted)) in enumerate(
            zip(questions, pair.rank(docs, questions, 10), strict=True)
        ):
            top = weighted[:5]
            context = "\n".join(docs[i][:1000] for i in sorted(top))
            prompt = (
                "Use only the dated dialogue. Resolve relative dates from the speakers’ dates. "
                "Answer in a short phrase or comma-separated list, no explanation. "
                'If evidence is insufficient answer "Not mentioned".\n'
                + context
                + "\nQuestion: "
                + question
                + "\nAnswer:"
            )
            yield (
                f"loco.{ix}.{j}",
                prompt,
                48,
                dict(
                    common=[refs[i] for i in common],
                    weighted=[refs[i] for i in weighted],
                ),
            )


if __name__ == "__main__":
    pair = Pair()
    jobs = list(dialogues(pair))
    pair.close()
    batch(jobs, W / "loco-pred.jsonl")
