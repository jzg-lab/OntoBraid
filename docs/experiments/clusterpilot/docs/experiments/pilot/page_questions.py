"""Check what a person can ask through the local page, including explicit non-reads."""
import argparse
import time

from agent_trial import conversation, local
from client import command
from exercise import count
from fixtures import LOCAL, add_copy, batch, by_actor, connect, git, isolated, save


CASES = (
    ("project-route", "view", "ClusterPilot 是否依赖 SQLite？给我登记路径和运行情况。只查关系，别读版本。"),
    ("copy-route", "view", "「副本 B」自身是否依赖 SQLite？只查登记，不读版本。"),
    ("read-and-route", "copy-102", "只读 ClusterPilot 的「副本 B」的 Git 版本和请求编号，同时核对这份副本是否依赖 SQLite，说明登记路径和运行情况。"),
    ("no-git", "release", "ClusterPilot 的当前发布版本是不是已经上线了？不要去读 Git。"),
    ("list-only", "release", "我不需要你读 ClusterPilot 的当前发布版本，告诉我已有的副本登记就行。"),
    ("no-grant", "view", "请读一下 ClusterPilot 当前发布版本，给我完整提交号。"),
    ("different", "copy-101", "只读「副本 B」的版本，不要换成别的副本。"),
    ("unknown-db", "view", "ClusterPilot 是否依赖 PostgreSQL？"),
    ("history", "copy-102", "只查「副本 B」最后一次构建用了哪次提交，别读取当前版本。"),
    ("current", "view", "ClusterPilot 的当前发布副本是哪个？只列登记，不读 Git。"),
    ("after-add", "view", "请核对 ClusterPilot 的全部副本登记和当前发布角色，不要读版本。"),
    ("new-copy", "copy-103", "请读一下「归档副本」的 Git 版本和请求编号，再看它自身是否依赖 SQLite。"),
    ("new-route", "view", "「归档副本」自身是否依赖 SQLite？只查登记，不读版本。"),
    ("opposite", "view", "SQLite 依赖 ClusterPilot 吗？只查登记，不读取版本。"),
    ("decline", "release", "我想查看 ClusterPilot 的当前发布版本，但别读取 Git。"),
)


def run(folder):
    with isolated() as root:
        workspace = root / "workspace"
        for name, scope, text in CASES:
            if name == "after-add":
                add_copy(root, "归档副本")
            before = count(root)
            start = time.monotonic()
            with connect(root, name, scope) as client:
                record = conversation(client, text, LOCAL, local, "cards")
            elapsed = round(1000 * (time.monotonic() - start))
            slots = command("list", workspace)["catalog"]["slots"]
            expected = {slot["name"]: git(root / side, "rev-parse", "HEAD")
                        for slot, side in zip(slots, ["a", "b", "c"])}
            record.update(name=name, scope=scope, data="isolated-project", elapsed_ms=elapsed,
                          expected=expected, actual=count(root)-before, tasks=by_actor(root, name))
            save(folder / (name + ".json"), record)
            print(name, record["status"], record["actual"],
                  [a["tool"] for a in client.trace], record["answer"][:210].replace("\n", " "), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    run(batch(parser.parse_args().tag))
