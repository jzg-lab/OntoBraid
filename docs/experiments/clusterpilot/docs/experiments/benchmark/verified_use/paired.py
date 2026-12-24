"""Ablate only the procedural hint in the local assistant's first prompt.

Both arms start from copies of a closed, freshly seeded workspace and refer
to the same real disposable Git checkout. Never replay a request or a grant.
"""
import argparse
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import protocol as p
import resources as r
from fixtures import portable
from resource_facts import describe

# Each task has one warm method. Alternate the order to distribute warmup.
PLAN = [(scene, role, topic) for scene in ("studio", "lab") for role in ("release", "pinned")
        for topic in ("basic", "dependency")] + [
            ("studio", "release", "builder"), ("lab", "release", "builder")]
MARKER = "\n复核过的做法，仅作参考　"


def question(scene, role, topic):
    if topic == "builder":
        return f'如果「{scene["relay"]}」现在明确不负责构建，读取「{scene["project"]}」当前发布副本的 Git 版本。'
    target = (f'「{scene["project"]}」当前发布副本' if role == "release" else f'「{scene["copies"][1]}」')
    q = "只读取" + target + "的 Git 版本，附上请求编号。"
    if topic == "dependency":
        q += f'同时核对这份副本是否依赖{scene["dependency"]}。'
    return q


def seed(root, scene, scope, topic):
    with r.connect(root, "predecessor", scope) as c:
        opening = c.call("overview")
        project = r.ref(opening, scene["project"])
        c.call("inspect_registry", project=project)
        if topic == "builder":
            fact = c.call("verify_fact", topic="builder", project=project, device=r.ref(opening, scene["relay"]))
            p.check(fact["value"] is False, "builder")
        extra = dict(dependency=r.ref(opening, scene["dependency"])) if topic == "dependency" else {}
        hit = (c.call("read_release", project=project, **extra) if scope == "release" else
               c.call("read_copy", copy=opening["selected_copy"], **extra))
        p.check(hit["verified"] and r.finish(c, hit)["reviewed"], "seed failure")
    r.command("revoke", root / "workspace", "predecessor")
    return hit


def run_arm(root, scope, prompt, port, show):
    record = dict(visible=show, turns=[], prompts=[])
    with r.connect(root, "reader", scope) as client:
        def choose(text, options):
            if not record["turns"]:
                p.check(text.count(MARKER) == 1, "expected one warm method")
                if not show:
                    text = text.partition(MARKER)[0]
            record["prompts"].append(text)
            return r.local_model(port, r.LOCAL, text, options)
        record["answer"] = r.assist(client, prompt, choose, record["turns"])
        record["trace"] = client.trace
    record["receipts"] = r.receipts(root / "workspace")[1:]
    record["tasks"] = r.by_actor(root, "reader")
    return portable(record)


def collect(file):
    p.check(not file.exists(), "new name required")
    bank = p.current_bank()
    data = dict(start=p.timestamp(), model=r.LOCAL, weights=p.sha(r.MODEL), server=p.sha(r.SERVER),
                product=p.product(), binary=p.sha(r.BIN), plan=PLAN, driver=p.sha(Path(__file__)), rows=[])
    with r.local_server(True) as port, r.sandbox() as cache:
        for i, (name, role, topic) in enumerate(PLAN):
            scene = bank["scenes"][name]
            scope = "release" if role == "release" else "copy-102"
            target = scene["release"] if role == "release" else 102
            with r.sandbox() as source:
                r.prepare(cache, source, {}, scene, {})
                first = seed(source, scene, scope, topic)
                git = source / str(target)
                r.git(git, "commit", "-q", "--allow-empty", "-m", "new checkout head")
                row = dict(target=target, prior=first, git=r.git(git, "rev-parse", "HEAD"),
                           branch=r.git(git, "branch", "--show-current"), arms=[])
                for show in (bool(i%2), not bool(i%2)):
                    with r.sandbox() as root:
                        shutil.copytree(source / "workspace", root / "workspace")
                        row["arms"].append(run_arm(root, scope, question(scene, role, topic), port, show))
                data["rows"].append(portable(row))
    data["end"] = p.timestamp()
    p.write(file, data)


def first_prompt(arm, topic):
    text = arm["prompts"][0].partition(MARKER)[0]
    if topic != "builder":
        return text
    # Each new session has its own check ID and sampling instant. Verify
    # that the raw text really matches this session before comparing.
    fact = arm["trace"][2]["reply"]
    actual = describe(fact)
    p.check(text.count(actual) == 1 and fact["source"] == "builder_registry"
            and fact["known"] and fact["value"] is False, "wrong or missing current check")
    return text.replace(actual, describe(dict(fact, fact_check="*", observed=0)))


def audit(file):
    data = p.read(file)
    p.check(data["plan"] == [list(x) for x in PLAN] and len(data["rows"]) == len(PLAN), "pairing")
    bank = p.current_bank()
    counts = {False: [0, 0, 0], True: [0, 0, 0]}
    for i, (row, (name, role, topic)) in enumerate(zip(data["rows"], PLAN)):
        scene = bank["scenes"][name]
        expected = scene["release"] if role == "release" else 102
        hidden, visible = sorted(row["arms"], key=lambda arm: arm["visible"])
        p.check([x["visible"] for x in row["arms"]] == [bool(i%2), not bool(i%2)]
                and first_prompt(hidden, topic) == first_prompt(visible, topic)
                and hidden["turns"][0]["menu"] == visible["turns"][0]["menu"]
                and row["target"] == expected and row["prior"]["commit"] != row["git"], "paired inputs")
        requests = {row["prior"]["request"]}
        for arm in (hidden, visible):
            trace = arm["trace"]
            hints = trace[1]["reply"]["usage"]["examples"]
            p.check(len(hints) == 1 and (hints[0]["method"] in arm["prompts"][0]) == arm["visible"]
                    and hints[0]["topics"] == ([] if topic == "basic" else [topic])
                    and arm["prompts"][0].startswith("用户问题　" + question(scene, role, topic))
                    and all(row["prior"][key] not in arm["prompts"][0] for key in ("commit", "request", "copy")),
                    "unexpected context")
            task, = arm["tasks"]
            receipt, = arm["receipts"]
            p.check(receipt["task"] == task["entry"]["task"] and receipt["request"] not in requests
                    and task["verified"] == [receipt] and receipt["registration"]["replica"] == expected
                    and receipt["commit"] == row["git"] and receipt["branch"] == row["branch"]
                    and trace[-1]["reply"]["reviewed"] and trace[-1]["reply"]["activity"] == "verified_read"
                    and trace[-1]["args"]["request"] == receipt["request"] and trace[-2]["reply"]["verified"]
                    and arm["answer"] and all(x in arm["answer"] for x in
                        (row["git"], row["branch"], receipt["request"], scene["copies"][expected-101])),
                    "delivery")
            if topic == "builder":
                p.check(trace[2]["reply"]["value"] is False and "条件成立" in arm["answer"], "condition")
            if topic == "dependency":
                p.check(scene["dependency"] in arm["answer"] and "未采样" in arm["answer"], "dependency")
            requests.add(receipt["request"])
            totals = counts[arm["visible"]]
            totals[0] += 1
            totals[1] += len(trace)
            totals[2] += sum(t["usage"]["total_tokens"] for t in arm["turns"])
    for show, (correct, tools, tokens) in counts.items():
        print("hint" if show else "no hint", correct, "deliveries,", tools, "tools,", tokens, "tokens")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--collect", action="store_true")
    parser.add_argument("--file", type=Path, default=HERE / "paired.json.gz")
    args = parser.parse_args()
    if args.collect:
        collect(args.file)
    audit(args.file)
