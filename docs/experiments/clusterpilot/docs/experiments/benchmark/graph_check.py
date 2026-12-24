"""Independent, offline reference for the graph questions. Never calls the kernel."""
from collections import defaultdict, deque


def allowed(g, now):
    visible = set(g["visible"]) if g["visible"] is not None else {i for i, _, _ in g["nodes"]}
    allowed = g["allowed"]
    return [e[:4] for e in g["edges"]
            if (e[4] is None or now < e[4]) and e[1] in visible and e[3] in visible
            and (allowed is None or e[0] in allowed)]


def follow(edges, start, reverse=False, end=None, hop=None):
    """Full BFS over original rows, independent of CSR, cursors and SQL."""
    by_start = defaultdict(list)
    for edge in edges:
        if (edge[2] == hop if hop else edge[2] in ("requires", "has_copy", "hosted_on")):
            by_start[edge[3 if reverse else 1]].append(edge)
    queue, seen, previous = deque([start]), {start}, {}
    all_edges = []
    while queue:
        u = queue.popleft()
        for edge in by_start[u]:
            all_edges.append(edge)
            v = edge[1 if reverse else 3]
            if v not in seen:
                previous[v] = edge
                seen.add(v)
                if not hop:
                    queue.append(v)
    if end is None:
        return all_edges, seen
    if end not in seen:
        return []
    path = []
    while end != start:
        edge = previous[end]
        path.append(edge)
        end = edge[1]
    return path[::-1]


def check(case, answer, r, test):
    g, trace = r["fixture"], r["trace"]
    op = case["action"]
    width = case.get("width", 16)
    visible = set(g["visible"]) if g["visible"] is not None else {i for i, _, _ in g["nodes"]}
    catalog = {i: [{"@concept": "concept", "@group": "group"}.get(k, {"entity": k}), name]
               for i, k, name in g["nodes"]}
    edges = {e[0]: e for e in g["edges"]}
    clock = r.get("advanced_at", len(trace))
    test(bool(trace), "missing_trace")
    for index, call in enumerate(trace):
        page = call["value"]
        now = 100 if index < clock else 200
        if op == "expires-page" and index == 1:
            test(page == {"error": "stale"}, "expired_page_accepted", True)
            continue
        if page.get("error"):
            test(False, "unexpected_error")
            return
        test(not page["unknown"], "unknown_items")
        test(page["scans"] <= case.get("scans", 100000) and len(page["links"]) <= width, "budget")
        test(all(i in visible for i, *_ in page["nodes"]), "hidden_object", True)
        test(all(catalog.get(i) == detail for i, *detail in page["nodes"]), "wrong_node")
        for edge in page["links"]:
            old = edges.get(edge[0])
            test(old is not None and edge == old[:4], "wrong_edge")
            test(edge[1] in visible and edge[3] in visible and
                 (g["allowed"] is None or edge[0] in g["allowed"]), "hidden_edge", True)
            if old and old[4] is not None:
                test(now < old[4] and page["until"] <= old[4], "expired_fact", True)
    if not trace:
        return
    pages = [item["value"] for item in trace]
    if op == "route":
        test(len(pages) == (2 if case.get("advance") else 1), "missing_timepoint")
        for index, page in enumerate(pages):
            q = trace[index]["query"]
            start, end = q["from"]["id"], q["to"]["id"]
            path = follow(allowed(g, 200 if index else 100), start, end=end)
            expected = answer["after"] if index else answer.get("decision")
            if expected is not None:
                test(page.get("decision") == expected and not page["links"] and
                     page["truncated"] == (expected == "unknown"), "wrong_decision")
                if expected == "no_path_in_scope":
                    test(not path, "fixture_oracle_disagree")
                else:
                    test(len(path) > case["scans"] == page["scans"], "scan_limit")
            else:
                test(answer["hops"] == len(path), "fixture_oracle_disagree")
                shown = path if len(path) <= width else path[:(width+1)//2] + path[len(path)-width//2:]
                expected = {"connected": {"hops": len(path), "omitted": len(path)-len(shown)}}
                test(page.get("decision") == expected and not page["truncated"], "wrong_distance")
                # The destination card is present even when one displayed
                # edge is insufficient to show the last hop.
                named = {start, end} | {e[i] for e in shown for i in (1, 3)}
                test(shown == page["links"] and sorted(named) == sorted(n[0] for n in page["nodes"]),
                     "wrong_witness")
        return
    now = 100
    if op == "expires-page":
        test(len(pages) >= 3 and clock == 1 and pages[0].get("until") == 150 and
             pages[0]["links"] == [g["edges"][0][:4]] and pages[0].get("cursor")
             and trace[1]["query"].get("cursor") == pages[0]["cursor"], "expiry_boundary")
        if len(pages) < 3:
            return
        pages, trace, now = pages[2:], trace[2:], 200
    field = "after" if op == "exact" else "cursor"
    for i, p in enumerate(pages):
        test(p["truncated"] == (p.get(field) is not None) == (i < len(pages)-1), "pagination")
        if i:
            test(trace[i]["query"].get(field) == pages[i-1][field], "cursor_chain")
    returned = [n[0] for p in pages for n in p["nodes"]]
    if op == "exact":
        test(sorted(returned) == answer["ids"] and all(len(p["nodes"]) <= 1 for p in pages)
             and [x for p in pages for x in p["matched"]] == [case["term"]]*len(returned), "name_resolution")
        return
    query = trace[0]["query"]
    hop = case.get("edge")
    start = (query["walk"]["root"] if hop else query["object"])["id"]
    reverse = not (case.get("outgoing") or hop == "member")
    links, nodes = follow(allowed(g, now), start, reverse=reverse, hop=hop)
    test(len(links) == answer["edges"], "fixture_oracle_disagree")
    # In a homogeneous fan of single-edge dependents, the next page is
    # required only when an edge remains. An empty probe at the exact page
    # boundary is an extra tool call, even when the flattened set is right.
    if case["shape"] == "fan" and op == "pages":
        size = min(width, case.get("scans", 100000))
        per_page = [min(size, len(links)-offset) for offset in range(0, len(links), size)]
        test([len(page["links"]) for page in pages] == (per_page or [0]), "page_boundary")
    test(sorted(returned) == sorted(nodes), "missing_or_duplicate_nodes")
    test(sorted(e for p in pages for e in p["links"]) == sorted(links), "missing_or_duplicate_edges")
