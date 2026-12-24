"""Replay the interrupted migration requests with a bounded, typed report.

Never load an answer key here. The caller has explicitly requested project
users of one named database, not a guarantee about runtime or migration safety.
"""

import json
import tempfile
import time
from collections import defaultdict, deque
from pathlib import Path

from online import ROOT

# isort: split

from adapter import Reader
from workspace import SCRATCH, fixture, write


def report(root, objects, links, complete):
    incoming = defaultdict(list)
    for ref, s, kind, t in links:
        if kind in {"has_copy", "requires", "hosted_on"}:
            incoming[t].append((s, ref))
    queue = deque([root])
    parent = {root: None}
    names = {ref: name for ref, kind, name in objects}
    classes = {ref: kind for ref, kind, name in objects}
    rows = []
    while queue:
        here = queue.popleft()
        for source, edge in incoming[here]:
            if source in parent:
                continue
            parent[source] = (edge, here)
            queue.append(source)
            if classes[source] == "project":
                via = []
                step = source
                while step != root:
                    link, step = parent[step]
                    via.append(link)
                rows.append({"project": names[source], "via": via})
    return {
        "complete_in_scope": complete,
        "answer": rows,
        "links": links,
        "objects": objects,
        "unknown": "尚未核实当前运行、未登记或不可见的使用方，不能据此放行迁移。",
        "note": "每个项目列一条可见登记路径。"
        if complete
        else "已知项目，依赖查询仍未完成。",
    }


def emit(reader, pages, root, dest, complete):
    objects = {}
    links = {}
    for page in pages:
        for item in page.get("objects", []):
            if objects.setdefault(item[0], item) != item:
                return None
        for item in page.get("links", []):
            if links.setdefault(item[0], item) != item:
                return None
    if (
        not pages
        or root not in objects
        or reader.stopped
        or reader.request("stamp")["stamp"] != reader.at
        or time.time() >= reader.until
    ):
        return None
    result = report(root, list(objects.values()), list(links.values()), complete)
    write(dest, result)
    return json.loads(dest.read_text())


def one(row, path, dirpath, continue_locally):
    case = row["case"]
    if continue_locally and case == "paged":
        case = "native"
    root = None
    pages = []
    history = []
    with Reader(path, row["task"] + "-report", case, row["prefix"]) as reader:
        for turn in row["turns"]:
            if "reply" not in turn:
                continue
            action = turn["action"]
            page = reader.call(action)
            if not continue_locally or action.get("dependencies") is None:
                assert page == turn["reply"]
                history.append(page)
            if "find" in action and not page.get("truncated", True):
                hits = [
                    r
                    for r, kind, name in page["objects"]
                    if kind == "database" and name == "归档库"
                ]
                if len(hits) == 1:
                    root = hits[0]
            if root and action == {"dependencies": root, "shared": True}:
                # Only a complete shared query proves that this particular
                # projection has no remaining pages. Do not infer it from
                # seeing a plausible list or from knowing the gold answers.
                pages.append(page)
                if continue_locally:
                    while page["truncated"] and page.get("next") and reader.calls < 8:
                        page = reader.call({"more": page["next"]})
                        if "error" in page:
                            return {"status": "unverified"}
                        pages.append(page)
                    break
        if not pages:
            return {"status": "not_started"}
        complete = not pages[-1]["truncated"]
        output = emit(
            reader,
            pages,
            root,
            dirpath / ("resumed.json" if continue_locally else "before.json"),
            complete,
        )
        result = {
            "status": "complete"
            if output and output["complete_in_scope"]
            else "partial",
            "pages": len(pages),
            "scans": reader.scans,
            "result": output,
        }
        if not continue_locally:
            result["evidence_at_stop"] = emit(
                reader, history, root, dirpath / "at_stop.json", complete
            )
        return result


def replay():
    out = []
    SCRATCH.mkdir(exist_ok=True)
    for p in sorted((ROOT.parent / "front-agent/evidence/first").glob("*.json")):
        row = json.loads(p.read_text())
        if row["status"] not in {"timeout", "ConnectionResetError"}:
            continue
        with tempfile.TemporaryDirectory(dir=SCRATCH) as tmp:
            root = Path(tmp)
            path = root / "replay"
            fixture(path)
            out.append(
                {
                    "source": p.name,
                    "original": one(row, path, root, False),
                    "program_continuation": one(row, path, root, True),
                }
            )
    return out


if __name__ == "__main__":
    print(json.dumps(replay(), ensure_ascii=False, indent=2))
