"""Verify user-turn similarity and session-level selection on the same two histories."""

import json
import sys
import time
import ijson
from chunks import Embed, merge, sources
from measure import W, HERE, archive, byid, digest, sha
from pair_rank import pair, MiniLM, MODEL, FILES
from report import score_orders

LOCK = HERE / "turn-retrieval-lock.json"


def run():
    assert all(sha(MODEL / k) == v for k, v in FILES.items())
    encoder = Embed()
    model = MiniLM(MODEL)
    for tag in ("small", "medium"):
        source = sources(tag)[0]
        old = W / (tag + "-chunks.private")
        assert (
            sha(old)
            == json.loads((HERE / (tag + "-chunks-lock.json")).read_bytes())[old.name]
        )
        prior = byid(old)
        t0 = time.monotonic()
        n = 0
        with (
            source.open("rb") as f,
            (W / (tag + "-turn-retrieval.private")).open("x") as out,
        ):
            for i, row in enumerate(ijson.items(f, "item")):
                key = str(i)
                q = row["question"]
                assert digest(q) == prior[key]["question"]
                vector = encoder(q)
                rank = prior[key]["ranks"]
                options = []
                for group in row["haystack_sessions"]:
                    user = [t["content"] for t in group if t["role"] == "user"]
                    scored = [(float(encoder(text) @ vector), text) for text in user]
                    options.append(sorted(scored, key=lambda z: -z[0])[:3])
                assert len(options) == prior[key]["candidates"]
                order = sorted(
                    range(len(options)),
                    key=lambda j: -options[j][0][0] if options[j] else 2,
                )[:20]
                pools = dict(turns=order)
                for k in ("original", "fusion"):
                    pools[k] = merge([(rank[k], 1), (order, 1)])
                items = {}
                for j in dict.fromkeys(x for ids in pools.values() for x in ids):
                    items[str(j)] = [pair(model, q, txt) for _, txt in options[j]]
                    n += len(items[str(j)])
                result = dict(
                    key=key,
                    question=digest(q),
                    pairs=items,
                    empty=sum(not x for x in options),
                    orders={
                        a: score_orders(ids, items, messages=True)
                        for a, ids in pools.items()
                    },
                )
                print(json.dumps(result, allow_nan=False), file=out)
                if (i + 1) % 25 == 0:
                    encoder.db.commit()
                    out.flush()
                    print(tag, i + 1, n, round(time.monotonic() - t0, 1), flush=True)
        assert i == 499
    encoder.db.close()


def data():
    for tag in ("small", "medium"):
        records = byid(W / (tag + "-turn-retrieval.private"))
        assert len(records) == 500
        yield tag, records


def grade():
    locked = json.loads(LOCK.read_bytes())
    for tag, records in data():
        assert digest(records) == locked[tag]
        archive(tag + "-turn-retrieval", records.values())


if __name__ == "__main__":
    {"run": run, "grade": grade}[sys.argv[1]]()
