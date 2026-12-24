"""Export only the known manual lab trials. No paths, prompts, grants, databases or page URLs."""
import argparse
import re

from fixtures import ARTIFACTS, batch, command, log, save


def export(folder, name):
    if not re.fullmatch(r"(ui[0-9]{2}|integration[0-9]+)", name):
        raise ValueError("Use a private lab fixture, never a user workspace.")
    root = ARTIFACTS / name
    data = command("list", root / "workspace")
    assert data["catalog"]["project"] == "ClusterPilot"
    assert len(data["tasks"]) < 50, "Use an explicit task list for larger trials."
    records = [log(root, r["task"]) for r in reversed(data["tasks"])]
    for row in records:
        for receipt in row["verified"]:
            assert receipt == command("receipt", root / "workspace", receipt["request"])
    save(folder / (name + ".json"), {"project": "ClusterPilot",
         "environment": "isolated-project", "tasks": records})
    print(name, len(records), "tasks,", sum(len(r["verified"]) for r in records), "receipts")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("tag")
    parser.add_argument("fixtures", nargs="+")
    args = parser.parse_args()
    out = batch(args.tag)
    for fixture in args.fixtures:
        export(out, fixture)
