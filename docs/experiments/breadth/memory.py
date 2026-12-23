"""MemoryAgentBench. No metadata beyond the task family enters the adapter."""

import ast
from answer import batch
from shared import Pair, W, collections, json, re
import pyarrow.parquet as pq


def data():
    for split in [
        "Conflict_Resolution",
        "Test_Time_Learning",
        "Accurate_Retrieval",
        "Long_Range_Understanding",
    ]:
        for i, row in enumerate(pq.read_table(W / (split + ".parquet")).to_pylist()):
            yield split + "." + str(i), row


def passages(text, n=100):
    tokens = text.split()
    return [" ".join(tokens[i : i + n]) for i in range(0, len(tokens), n - 15)]


def choose(pair, context, qs, source):
    if source.startswith("icl_"):
        samples = re.findall(r"(?s)(.+?)\nlabel: (\d+)(?:\n|$)", context)
        texts = [t.strip() for t, _ in samples]
        for _, order in pair.rank(texts, qs, 9):
            vote = collections.Counter()
            for i, j in enumerate(order):
                vote[samples[j][1]] += 1 / (i + 2)
            yield None, vote.most_common(1)[0][0] if vote else "", order
    elif source.startswith("eventqa"):
        docs = passages(context, 85)
        prefixes = [q.split("Below is a list")[0] for q in qs]
        for q, (_, top) in zip(qs, pair.rank(docs, prefixes, 4), strict=True):
            choices = ast.literal_eval(q[q.index("[") : q.rindex("]") + 1])
            ids = sorted({p + h for p in top for h in (0, 1, 2) if p + h < len(docs)})
            passage = " ".join(docs[i] for i in ids)
            rank = pair.rank(choices, [passage], 1)[0][1]
            yield None, choices[rank[0]] if rank else "", ids
    elif source.startswith("recsys"):
        docs = re.split(r"Dialogue \d+:", context)[1:]
        for q, (_, top) in zip(qs, pair.rank(docs, qs, 30), strict=True):
            candidates = collections.Counter()
            for i, t in enumerate(top):
                for line in docs[t].splitlines():
                    if not line.startswith("System:"):
                        continue
                    for name in re.findall(
                        r"\b(?:[A-Z][\w’'.-]* (?:of |the |and |a |to |in |on |for )?){1,6}\(\d{4}\)",
                        line,
                    ):
                        name = re.sub(r" \(\d{4}\)$", "", name)
                        if name.lower() not in q.lower():
                            candidates[name] += 1 / (2 + i)
            yield (
                None,
                "\n".join(
                    f"{i + 1}. {s}"
                    for i, (s, _) in enumerate(candidates.most_common(5))
                ),
                top,
            )
    elif source.startswith("factconsolidation"):
        docs = [t for t in context.splitlines() if re.match(r"^\d+\.", t)]
        assert docs
        first = pair.rank(docs, qs, 12)
        follow = [
            q + " " + " ".join(docs[i].partition(".")[2] for i in top[:2])
            for q, (_, top) in zip(qs, first)
        ]
        second = pair.rank(docs, follow, 12)
        for q, (_, top), (_, near) in zip(qs, first, second, strict=True):
            loc = sorted(set(top[:7] + near[:7]))
            facts = "\n".join(docs[i] for i in loc)
            prompt = (
                "Answer using the numbered facts ONLY, even if they differ from the real world. "
                "Larger serial numbers replace earlier facts about the same relation. Follow the chain of relations. "
                "Give just the final short answer.\n"
                + facts
                + "\nQuestion: "
                + q
                + "\nAnswer:"
            )
            yield prompt, 20, loc
    elif source.startswith(("ruler", "detective")):
        det = source.startswith("detective")
        queries = [q.split("Now Answer the Question:")[-1].strip() for q in qs]
        docs = passages(context)
        for q, (_, top) in zip(queries, pair.rank(docs, queries, 4), strict=True):
            context = "\n".join(docs[t][:720] for t in top)
            inst = (
                "Copy the correct option, including its letter and full text."
                if det
                else "Give a short phrase, no explanation."
            )
            yield (
                "Use the excerpts to answer. "
                + inst
                + "\n"
                + context
                + "\nQuestion: "
                + q
                + "\nAnswer:",
                40,
                top,
            )


def run():
    pair = Pair()
    jobs = []
    direct = []
    for name, row in data():
        source = row["metadata"]["source"]
        if source.startswith(("longmemeval", "infbench")):
            continue
        qs = row["questions"]
        for i, (prompt, v, idx) in enumerate(choose(pair, row["context"], qs, source)):
            key = name + "." + str(i)
            info = dict(source=source, top=idx)
            if prompt is None:
                direct.append(dict(key=key, prediction=v, **info))
            else:
                jobs.append((key, prompt, v, info))
        assert i + 1 == len(qs)
        print(name, len(jobs), len(direct), flush=True)
    pair.close()
    path = W / "mab-direct.jsonl"
    raw = "".join(json.dumps(x) + "\n" for x in direct)
    if path.exists():
        assert path.read_text() == raw
    else:
        with path.open("x") as f:
            f.write(raw)
    batch(jobs, W / "mab-pred.jsonl")


if __name__ == "__main__":
    run()
