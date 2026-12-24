"""Re-run all sales diagnostics with the upstream schedule's explicit replicate mode."""

import json
from statistics import mean
from growth import Aligned, Plain
from sales import Seller, Files

# isort: split
from streams import W, digest
from src.runs.benchmark import run_benchmark_runs
from src.runs.common import RunMode


def run(name, system, mode, persist):
    system.mode = mode
    data = json.loads((W / (name + ".json")).read_text())
    batch, traces = run_benchmark_runs(
        task_class=Files,
        task_params={"schedule": "default"},
        system_class=system,
        system_params={"persist": persist},
        runs=5,
        max_workers=1,
        system_name=system.name,
        task_name="sales_prediction",
        run_group_id="replicate-" + name,
        run_mode=RunMode.REPLICATE,
    )
    assert len(traces) == 5
    for res, trace, original in zip(batch.results, traces, data["runs"], strict=True):
        assert len(res.instance_outcomes) == 12 and trace["status"] == "completed"
        rewards = [t.reward for t in res.instance_outcomes]
        assert original["rewards"] == rewards and original["score"] == sum(rewards)
        assert original["ids"] == digest([t.instance_id for t in res.instance_outcomes])
        assert original["interactions"] == len(trace["interactions"])
    return {
        "mode": "replicate",
        "digest": digest(data),
        "average": mean(x["score"] for x in data["runs"]),
    }


if __name__ == "__main__":
    entries = {}
    for m in ["only", "recent", "history", "shared"]:
        key = "retail-" + m
        entries[key] = run(key, Seller, m, m in ["history", "shared"])
    for m in ["global", "family", "local", "product", "smooth", "list"]:
        key = "growth-" + m
        entries[key] = run(
            key, Aligned if m != "list" else Plain, "smooth" if m == "list" else m, True
        )
    entries["product-list"] = run("growth-product", Plain, "product", True)
    with (W / "sales-replicate.json").open("x") as out:
        json.dump(entries, out, sort_keys=True, indent=2)
    print("replicate checked", len(entries))
