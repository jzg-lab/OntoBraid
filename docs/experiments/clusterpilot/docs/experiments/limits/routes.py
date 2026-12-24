"""Native path checks. This file has no evaluator or access to a model."""

from common import compact


def ask(k, src, dst, reverse=False, scans=100000, output=512):
    request = {
        "op": "dependency_route",
        "from": {"at": k.at, "id": src},
        "to": {"at": k.at, "id": dst},
        "reverse": reverse,
        "budget": {"scans": scans, "output": output},
    }
    val = k.line(compact(request))
    return val["value"], val["us"]
