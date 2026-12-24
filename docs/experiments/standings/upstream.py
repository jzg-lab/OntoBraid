"""Verify the executed CL-Bench files against the public commit manifest. No network."""

import hashlib
import json
from measure import W, sha, put, digest

REV = "5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26"


def run():
    manifest = json.loads((W / "cl-tree.json").read_text())
    assert manifest["sha"] == REV and not manifest["truncated"]
    files = {}
    for entry in manifest["tree"]:
        path = entry["path"]
        if entry["type"] != "blob" or not (
            path.startswith(
                (
                    "src/runs/",
                    "src/runtime/",
                    "src/tasks/blind_spectrum_monitoring/",
                    "src/tasks/cohort_studies/",
                    "src/tasks/sales_prediction/",
                    "src/tasks/exploitable_poker/",
                    "data/cohort_studies/",
                    "data/sales_prediction/",
                    "data/blind_spectrum_monitoring/",
                )
            )
            or path in ["src/interface.py", "uv.lock"]
        ):
            continue
        file = W / "cl" / path
        content = file.read_bytes()
        assert len(content) == entry["size"]
        # Git uses this serialization for the identifier of an ordinary blob.
        assert (
            hashlib.sha1(f"blob {len(content)}\0".encode() + content).hexdigest()
            == entry["sha"]
        )
        files[path] = sha(file)
    hashes = {
        name: sha(W / "sources" / name)
        for name in [
            "supermemory.html",
            "mastra.html",
            "exabase.html",
            "zep.html",
            "honcho.html",
            "byterover.html",
            "2610.36308.html",
            "cboard.html",
            "lboard.html",
            "mboard.html",
            "2410.10813.pdf",
            "mab-new.pdf",
        ]
    }
    put(
        "origins",
        dict(commit=REV, files=len(files), digest=digest(files), sources=hashes),
    )
    print("verified", len(files))


if __name__ == "__main__":
    run()
