"""A separate official client runs fixed calls against disposable local Git clones."""
import argparse
import json
import subprocess

from client import BIN, HERE, command
from exercise import check_read, count
from fixtures import batch, by_actor, grant, isolated, save


def run(folder):
    with isolated() as root:
        for name, scope, action in (("graph", "view", "view"), ("copy", "copy-102", "read_copy"),
                                    ("role", "release", "read_release")):
            before = count(root)
            key = grant(root, name, scope)
            output = subprocess.check_output(["node", HERE/"sdk_check.cjs", BIN,
                                              root/"workspace", key, action], timeout=30)
            record = json.loads(output)
            record.update(tasks=by_actor(root, name), actual=count(root)-before, scope=scope)
            save(folder/(name+".json"),record)
            print(name,record["client"],record["version"],record["status"],record["actual"],
                  [row["tool"] for row in record["trace"]],flush=True)
            assert record["status"]=="finished" and len(record["tasks"]) == 1
            task = record["tasks"][0]
            if name != "graph":
                check_read(root, record["trace"][-2]["reply"], task, "a" if name=="role" else "b",
                           "release" if name=="role" else "selected")
            assert record["actual"] == int(name != "graph")
            command("revoke", root/"workspace", name)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    run(batch(parser.parse_args().tag))
