"""Follow only a shared query requested by the assistant for the selected resource."""

from delivery import emit


def follow(reader, turns, name, output, grow):
    """The host knows the task type and requested database name, not the projects."""
    target = None
    pages = []
    for turn in turns:
        if "reply" not in turn:
            continue
        action = turn["action"]
        reply = reader.call(action)
        if "error" in reply:
            return {"status": "stopped"}
        expected = turn["reply"]
        if "dependencies" in action and "next" not in expected:
            # A formerly truncated query can now return a cursor.
            assert {k: v for k, v in reply.items() if k != "next"} == expected
        else:
            assert reply == expected
        if "find" in action:
            hits = [
                ref
                for ref, kind, title in reply["objects"]
                if kind == "database" and title == name
            ]
            target = hits[0] if len(hits) == 1 and not reply["truncated"] else None
        if target and action == {"dependencies": target, "shared": True}:
            pages.append(reply)
            break
    if not pages:
        return {"status": "no_match" if reader.calls else "no_action"}
    return finish(reader, pages, target, output, grow)


def finish(reader, pages, target, output, grow):
    """Only continue a single validated reverse dependency query."""
    prefix = reader.calls
    while pages[-1]["truncated"] and reader.calls < 8:
        token = pages[-1].get("next")
        if not token:
            break
        if grow:
            query = reader.pending[token]
            budget = query["budget"]
            query["budget"] = dict(
                budget, output=min(budget["output"] * 2, budget["scans"], 512)
            )
        reply = reader.call({"more": token})
        if "error" in reply:
            return {"status": "stopped"}
        pages.append(reply)
    complete = not pages[-1]["truncated"]
    result = emit(reader, pages, target, output, complete)
    if result is None:
        return {"status": "stopped"}
    return {
        "status": "complete" if complete else "partial",
        "model_tools": prefix,
        "local_tools": reader.calls - prefix,
        "tools": reader.calls,
        "scans": reader.scans,
        "page_sizes": [len(p["links"]) for p in pages],
        "result": result,
    }
