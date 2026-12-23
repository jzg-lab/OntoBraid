"""Compute paired deltas and descriptive intervals. No benchmark libraries required."""

from collections import defaultdict
from statistics import mean
import random


def paired(values, cluster=None):
    gain = sum(x > 0 for x in values)
    loss = sum(x < 0 for x in values)
    if cluster is None:
        cluster = range(len(values))
    groups = defaultdict(list)
    for key, v in zip(cluster, values, strict=True):
        groups[key].append(v)
    # Cluster the repeated wordings when available. The contexts themselves
    # overlap too, so these are descriptive, not population confidence bounds.
    data = [(sum(g), len(g)) for g in groups.values()]
    rng = random.Random(431)
    dist = []
    for _ in range(2000):
        diff = n = 0
        for a, b in rng.choices(data, k=len(data)):
            diff += a
            n += b
        dist.append(diff / n)
    dist.sort()
    return dict(
        n=len(values),
        clusters=len(data),
        gained=gain,
        lost=loss,
        delta_pct=round(100 * mean(values), 3),
        interval=[round(100 * dist[i], 3) for i in [49, 1949]],
    )


def paired_items(a, b, group=None):
    if a.keys() != b.keys():
        raise ValueError("unpaired question keys")
    results = {}
    for hop in ["sh", "mh"]:
        ks = sorted(k for k, t in a.items() if "_" + hop + "_" in t["group"])
        results[hop] = paired(
            [b[k]["hit"] - a[k]["hit"] for k in ks],
            [group[k] for k in ks] if group else None,
        )
    return results
