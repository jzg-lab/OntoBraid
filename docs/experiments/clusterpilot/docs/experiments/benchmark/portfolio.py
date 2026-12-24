"""Composed graph fixtures. Inputs are registry rows, never expected answers."""
def make(case, graph, obj, edge):
    if case["shape"] == "diamonds":
        # Each layer doubles path count but adds only three objects and four
        # original links. A local exploration must finish without listing paths.
        at = origin = obj("project", "结算单")
        for i in range(case["size"]):
            a, b = obj("service"), obj("service")
            merge = obj("database" if i+1 == case["size"] else "service")
            edge(at, a)
            edge(at, b)
            edge(a, merge)
            edge(b, merge)
            at = merge
        if case.get("feedback"):
            edge(at, origin)
        if case.get("restricted"):
            graph["visible"] = [n[0] for n in graph["nodes"] if n[0] % 3 != 2]
        return at, origin, at

    for kind, name in [
        ("project", "商城"), ("project", "仓储"), ("replica", "主站"), ("replica", "主站"),
        ("replica", "清点端"), ("service", "订单服务"), ("service", "收款服务"),
        ("database", "库存库"), ("database", "流水库"), ("device", "前置机"),
        ("device", "东区中继"), ("database", "库存库"), ("project", "历史对账"),
        ("service", "批处理"), ("device", "盘点机"),
    ]:
        obj(kind, name)
    rows = [
        (1,3,"has_copy"), (1,4,"has_copy"), (2,5,"has_copy"), (3,6), (4,7), (5,6),
        (6,8), (7,8), (7,9), (3,10,"hosted_on"), (4,10,"hosted_on"), (5,15,"hosted_on"),
        (11,10,"relay"), (11,1,"builds"), (13,12), (14,8), (14,14), (6,14),
        (6,14), (14,6), (10,15,"relay"), (4,9),
    ]
    for number, row in enumerate(rows, 1):
        edge(*row, until=100 if number in case.get("expire", []) else None)
    if case.get("hide"):
        graph["visible"] = [i for i in range(1,16) if i not in case["hide"]]
    if case.get("omit"):
        graph["allowed"] = [i for i in range(1,len(rows)+1) if i not in case["omit"]]
    if case.get("permuted"):
        # Reorder inserts without changing the identity of any object or link.
        graph["edges"].reverse()
        graph["nodes"].reverse()
    return case.get("anchor", 8), case.get("source", 1), case.get("target", 8)
