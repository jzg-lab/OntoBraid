"""Both clean history sizes. Retrieve with no original IDs or answer metadata."""

import sys
from shared import Pair, Path, W, json
import ijson
import numpy as np
from rank_bm25 import BM25Okapi

sys.path.insert(0, str(W / "long/src/retrieval"))
from eval_utils import evaluate_retrieval


def run(source, out):
    pair = Pair()
    with source.open("rb") as f, out.open("x") as dest:
        for index, row in enumerate(ijson.items(f, "item")):
            histories = row["haystack_sessions"]
            texts = [
                " ".join(t["content"] for t in h if t["role"] == "user")
                for h in histories
            ]
            q = row["question"]
            common, weighted = pair.rank(texts, [q], 10)[0]
            bm = BM25Okapi([t.split(" ") for t in texts])
            baseline = np.argsort(bm.get_scores(q.split(" ")))[::-1][:10].tolist()
            ids = []
            for name, h in zip(row["haystack_session_ids"], histories, strict=True):
                if "answer" in name and not any(
                    t.get("has_answer") for t in h if t["role"] == "user"
                ):
                    name = name.replace("answer", "noans")
                ids.append(name)
            gold = sorted(set(name for name in ids if "answer" in name))
            skip = (
                "abs"
                if "_abs" in row["question_id"]
                else (
                    "no_target"
                    if not any(
                        t.get("has_answer")
                        for h in histories
                        for t in h
                        if t["role"] == "user"
                    )
                    else None
                )
            )
            if not skip:
                assert gold
            data = dict(
                index=index,
                category=row["question_type"],
                skip=skip,
                n=len(ids),
                evidence=[i for i, name in enumerate(ids) if name in gold],
            )
            for label, order in [
                ("common", common),
                ("weighted", weighted),
                ("flat", baseline),
            ]:
                data[label] = dict(top=order)
                if not skip:
                    for k in (5, 10):
                        data[label][str(k)] = list(
                            map(float, evaluate_retrieval(order, gold, ids, k=k))
                        )
            print(json.dumps(data, separators=(",", ":")), file=dest, flush=True)
            if (index + 1) % 50 == 0:
                print(index + 1, flush=True)
    pair.close()
    assert index == 499


if __name__ == "__main__":
    run(Path(sys.argv[1]), Path(sys.argv[2]))
