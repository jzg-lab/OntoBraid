"""Offline checks for the first real checkout. No live services or grants."""
import collections
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent / "first"


def load(name):
    return json.loads((HERE / name).read_text(encoding="utf8"))


def check(condition, problem):
    if not condition:
        raise ValueError(problem)


def verify_read(record, expected):
    entry = record["entry"]
    check(entry["state"] == "completed", "incomplete read")
    check(len(record["verified"]) == 1, "expected one target receipt")
    receipt = record["verified"][0]
    tools = [a["event"]["tool"] for a in record["log"]["actions"] if "tool" in a["event"]]
    sent, = [t["result"] for t in tools if t["name"] == "dispatch"]
    result, = [t["result"] for t in tools if t["name"] == "read_copy"]
    check(receipt["task"] == entry["task"] and receipt["actor"] == entry["actor"], "task mismatch")
    check(sent["request"] == receipt["request"] == result["request"], "request mismatch")
    check(sent["copy"] == receipt["registration"]["replica"] == 101, "wrong copy")
    check(sent["mode"] == receipt["role"] == result["role"] == "selected", "wrong role")
    check(receipt["branch"] == result["branch"] == "main", "wrong branch")
    check(receipt["commit"] == result["commit"] == expected, "wrong revision")
    check(result["verified"] and not record["log"]["operations"], "invalid read-only task")
    return receipt["request"]


def verify_release(folder, checksum, counts, manifest="SHA256SUMS"):
    path = HERE.parent / folder
    raw = (path / manifest).read_bytes()
    check(hashlib.sha256(raw).hexdigest() == checksum, "release manifest changed")
    files = {name: digest for digest, name in (line.split("  ") for line in raw.decode().splitlines())}
    project = (path / "project.json").read_bytes()
    check(len(files) == 13 and files["project.json"] == hashlib.sha256(project).hexdigest(), "project changed")
    facts = json.loads(project)
    objects = {f["id"] for f in facts if f["type"] == "object"}
    edges = [f for f in facts if f["type"] == "link"]
    direct = {1} | {e["target"] for e in edges if e["source"] == 1}
    observed = (len(objects), len(edges), sum(f["type"] == "level" for f in facts), len(direct))
    check(observed == counts, "unexpected published graph")
    seen = direct
    for _ in range(3):
        seen = seen | {e["target"] for e in edges if e["source"] in seen} | {
            e["source"] for e in edges if e["target"] in seen}
    check(seen == objects, "incomplete four-hop view")
    print(f"OK · {folder}/{manifest}, {len(objects)} objects, {len(edges)} links, "
          f"{counts[2]} levels, {len(direct)}/{len(seen)} objects at depths 1/4")
    return files


def main():
    env = load("observations.json")
    hashes = env["frontend_sha256"]
    check(len(hashes["observed"]) == 4 and hashes["observed"] == hashes["eb1232f"], "old frontend")
    check(all(v != hashes["72411ad"][k] for k, v in hashes["observed"].items()), "candidate changed")
    check(env["remote_reads"][-1]["error"] == "unreachable", "remote result changed")
    failed = load("interrupted.json")
    check(failed["entry"]["state"] == "interrupted" and not failed["verified"]
          and not failed["log"]["operations"], "interrupted attempt changed")
    writer = load("organize-1797905570.json")
    reader = load("handoff-1797905570.json")
    check(writer["scope"] == "learn" and reader["scope"] == "recall+copy-101", "scope")
    change = writer["detail"]
    check(change["entry"]["state"] == "completed" and not change["verified"], "writer result")
    review = change["entry"]["review"]
    check(review["knowledge"]["paired"] and review["knowledge"]["current"] ==
          len(change["log"]["operations"]) == 23, "knowledge changes")
    count = collections.Counter(f["verdict"] for f in review["review"]["findings"])
    check(count == {"consistent": 3, "missing_evidence": 23}, "review evidence")
    check(reader["detail"]["entry"]["actor"] != change["entry"]["actor"], "identity reused")
    details = [x["reply"] for x in reader["trace"] if x["tool"] == "details"]
    check(any(x.get("note", {}).get("source") == "agent" for x in details if x.get("note")), "note")
    check(any(x["fields"].get("静态文件匹配的源码提交", {}).get("value", "").startswith("eb1232f")
              for x in details), "web facts not retrieved")
    observed = verify_read(reader["detail"], env["local_head"])
    check(reader["trace"][-1]["args"]["request"] == observed, "finish receipt")
    page = verify_read(load("page.json"), env["local_head"])
    check(len({observed, page, env["remote_reads"][-1]["request_id"]}) == 3, "request reuse")
    print("OK · frontend 4/4, remote unavailable, interrupted attempt, 23 edits, two independent local reads")


if __name__ == "__main__":
    main()
    old = verify_release("online", "6d9f14d4f66ab391ea9d63ab2c282dbd4827b12d03630bf0ca0374f018c4c16d",
                         (10, 12, 4, 5))
    new = verify_release("devices", "438318c7f6f27d027ccb7379a7927413e9e46b886aeb3afd67bd49e579bc857f",
                         (17, 24, 6, 9))
    for asset in ("index.html", "style.css", "static/app.js", "static/scene.js"):
        check(old["public/" + asset] == new["public/" + asset], "home preview changed")
    print("OK · web15 retained all four web13 home preview assets")
    manifest = (HERE.parent / "orbit" / "SHA256SUMS").read_bytes()
    check(hashlib.sha256(manifest).hexdigest() == "2a012ce0a043c9b47760c5007f77a049ed5ff5de21886ccd5cc2799a0a27c7c6",
          "web16 manifest changed")
    orbit = {name: digest for digest, name in (line.split("  ") for line in manifest.decode().splitlines())}
    check(orbit.keys() == new.keys() and {name for name in orbit if orbit[name] != new[name]} == {
        "link_gateway.py", "current_receipts.py", "public/static/cognition.js"
    }, "unexpected web16 changes")
    print("OK · web16 retained the web15 snapshot and all other web assets")
    spaces = verify_release("spaces", "69945f04a16669774cabea2c331e726873385a15716dd451ff4b0f1ba2efd71c",
                            (17, 24, 6, 9))
    check(spaces.keys() == orbit.keys() and {k for k in spaces if spaces[k] == orbit[k]} == {
        "exit-catalog.json", "public/index.html", "public/style.css"
    }, "unexpected web17 manifest difference")
    facts = load("../spaces/project.json")
    check([f for f in facts if f["type"] in {"object", "link", "level", "layer"}] ==
          [f for f in load("../devices/project.json") if f["type"] in {"object", "link", "level", "layer"}],
          "web17 graph structure changed")
    devices = {f["id"]: {} for f in facts if f["type"] == "object" and f["class"].get("entity") == "device"}
    for fact in facts:
        if fact["type"] == "attribute" and fact["object"] in devices:
            fields = devices[fact["object"]]
            check(fact["field"] not in fields, "ambiguous device attribute")
            fields[fact["field"]] = fact["value"]
    expected = {"A": ("北京", "城市"), "B": ("香港", "城市"), "C": ("东京", "城市"),
                "D": ("土耳其", "国家"), "Mac": (None, None)}
    indexed = {d["设备编号"]: d for d in devices.values()}
    check(len(indexed) == len(devices) and indexed.keys() == expected.keys(), "ambiguous device identity")
    for key, item in indexed.items():
        check((item.get("地区"), item.get("定位范围")) == expected[key], "unexpected device region")
        for field, limit in (("示意经度", 180), ("示意纬度", 90)):
            check(field not in item if key == "Mac" else abs(item[field]) <= limit, "unexpected map point")
    check(indexed["A"]["设备职责"] == "管理" and indexed["D"]["设备职责"] == "备用中继", "role changed")
    print("OK · web17 preserved deployment links, five device IDs, four indicative locations, Mac unlocated")
    final = verify_release("spaces", "b7986790c2e84c9142b03d6f66459b019ba694e4774d9417882b765fdc0ee82a",
                           (17, 24, 6, 9), "SHA256SUMS.web18")
    check(final.keys() == spaces.keys() and {k for k in final if final[k] != spaces[k]} == {
        "link_gateway.py", "current_receipts.py", "public/static/cognition.js"
    }, "unexpected web18 changes")
    print("OK · web18 changed only graph navigation and release tools, same snapshot and executables")
    retry = verify_release("spaces", "a8b2cd3262cee48ae89f5020bfff418f4eae8296f1ec9e6575c6e71c99801df1",
                           (17, 24, 6, 9), "SHA256SUMS.web19")
    check(retry.keys() == final.keys() and {k for k in retry if retry[k] != final[k]} == {
        "link_gateway.py", "current_receipts.py"
    }, "unexpected web19 changes")
    print("OK · web19 matches web18 except the two release tools")
    services = verify_release("spaces", "580dbc0981a1b8e0f28dd5b0022da8723b70173140e616ddc5f313d82a96529e",
                              (17, 24, 6, 9), "SHA256SUMS.web20")
    check(services.keys() == retry.keys() and {k for k in services if services[k] != retry[k]} == {
        "clusterpilot-cognition", "link_gateway.py", "current_receipts.py",
        "public/cognition.html", "public/static/cognition.css", "public/static/cognition.js"
    }, "unexpected web20 changes")
    print("OK · web20 retained gateway, device management, catalog and project snapshot")
