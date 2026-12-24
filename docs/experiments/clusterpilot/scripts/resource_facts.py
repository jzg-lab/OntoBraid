"""Small, task-local evidence projections. Never treat a cached claim as authority to read."""
from datetime import date, datetime, timezone


def effective_records(records, day):
    """ISO calendar dates. Once explicitly superseded a record does not revive on expiry."""
    today = date.fromisoformat(day)
    current = {}
    seen = set()
    for entry in records:
        key = entry["编号"]
        start = date.fromisoformat(entry["生效"])
        end = date.fromisoformat(entry["截止"]) if "截止" in entry else None
        previous = entry.get("取代")
        if (not key or key in seen or (end and end <= start)
                or ("取代" in entry and previous not in seen)):
            raise ValueError("invalid timeline")
        seen.add(key)
        if start <= today:
            current.pop(previous, None)
            if not end or today < end:
                current[key] = entry
    return list(current.values())


def check_current(client, project, device, topic):
    """Resolve one condition through the MCP session. No owner credentials or direct DB access."""
    if topic not in ("owner", "builder"):
        raise ValueError("unknown fact source")
    result = client.call("verify_fact", project=project["ref"], device=device["ref"], topic=topic)
    expected = "graph_owner" if topic == "owner" else "builder_registry"
    value = result.get("value")
    if (result.get("error") or not result.get("fact_check") or result.get("source") != expected
            or result.get("subject") != device["name"] or result.get("project") != project["name"]
            or result.get("known") is not (value is not None)
            or type(result.get("observed")) is not int or type(result.get("version")) is not int
            or (topic == "builder" and value is not None and type(value) is not bool)
            or (topic == "owner" and value not in ("本人", "运维团队", None))):
        raise ValueError("current fact unavailable")
    return result


def fact_text(result):
    value = result["value"]
    if result["source"] == "builder_registry":
        state = {True: "明确负责构建", False: "明确不负责构建", None: "是否负责构建未知"}[value]
    else:
        state = "由" + value + "维护" if value else "维护人未知"
    return result["subject"] + state


def describe(result):
    source = "维护分工" if result["source"] == "graph_owner" else "构建登记"
    when = datetime.fromtimestamp(result["observed"], timezone.utc).isoformat(timespec="seconds")
    return (fact_text(result) + "。\n" + source + " · 版本 " + str(result["version"])
            + " · 核验于 " + when + "\n核验编号 " + result["fact_check"])
