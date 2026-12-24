"""Observe graph, registry and concept membership across fresh read-only tasks.

Run after building the cognition_world example. The owner fixture adds a
synthetic local checkout. No model, version read, grant reuse or remote access.
"""
import argparse
from pathlib import Path
import re
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "pilot"))
from fixtures import add_copy, connect, isolated, log, ref, save


def observe(root, label, inspect=False):
    with connect(root, label, "view") as client:
        def query(tool, **args):
            result = client.call(tool, **args)
            if "error" in result or result.get("truncated"):
                raise RuntimeError(f"{label}: incomplete {tool}")
            return result

        def adjacent(obj, direction, kind):
            data = query("explore", object=obj, direction=direction, kind=kind)
            names = {node["ref"]: node["name"] for node in data["objects"]}
            other = "to" if direction == "outgoing" else "from"
            return sorted(names[link[other]] for link in data["links"])

        overview = query("overview")
        project = ref(overview, "海风画册")
        concepts = query("search", term="版本")
        exact = query("resolve_name", name="版本库", entity="concept")
        category = ref(exact, "版本库")
        seen = {
            "project_copies": adjacent(project, "outgoing", "has_copy"),
            "concept_members": adjacent(category, "incoming", "concept_of"),
            "concept_name_search": [o["name"] for o in concepts["objects"]],
        }
        if inspect:
            data = query("inspect_registry", project=project)
            seen["registry"] = [item["name"] for item in data["copies"]]
        matches = query("search", term="封存")
        seen["copy_name_search"] = [o["name"] for o in matches["objects"]]
        if matches["objects"]:
            copy = ref(matches, "封存包")
            for edge in ("hosted_on", "concept_of", "requires"):
                seen[edge] = adjacent(copy, "outgoing", edge)
        finish = query("finish", outcome="complete", lookup_only=True)
        task = log(root, finish["task"])
        if finish["outcome"] != "completed" or not finish["reviewed"] or task["verified"]:
            raise RuntimeError(f"{label}: unexpected task state or version read")
        seen["review_writes"] = len(task["log"]["operations"])
        return {"observed": seen, "tools": [t["name"] for t in client.tools],
                "trace": client.trace, "task": task}


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag", help="New run name. Existing evidence is never overwritten.")
    tag = parser.parse_args().tag
    if not re.fullmatch("[a-z0-9][a-z0-9-]{0,47}", tag):
        parser.error("invalid run name")
    output = HERE / (tag + ".json")
    if output.exists():
        parser.error("choose a new run name")
    with isolated(real=False) as root:
        add_copy(root, "封存包")
        entries = {
            "graph-only": observe(root, "graph-only"),
            "check-registration": observe(root, "check-registration", inspect=True),
            "next-session": observe(root, "next-session"),
        }
        save(output, entries)
        for key, entry in entries.items():
            print(key, entry["observed"])


if __name__ == "__main__":
    run()
