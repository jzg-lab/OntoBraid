"""Extend the isolated experiment bridge, leaving product code and frozen baselines intact."""

from pathlib import Path
import sys
import subprocess
import os

HERE = Path(__file__).resolve().parent
OLD = HERE.parent / "official"


def build(work):
    src = (OLD / "graph.rs").read_text()
    # Optional whole local topic for semantic candidate reranking. We still bound
    # candidates to a single resource and stage, never to the workspace at large.
    src = (
        src.replace(
            "let mut counts = BTreeMap::new();",
            """let limit = start["pool"].as_u64().unwrap_or(3).min(20) as usize;
    let mut counts = BTreeMap::new();""",
        )
        .replace("good.len() < 3", "good.len() < limit")
        .replace("good.len() == 3", "good.len() == limit")
    )
    assert "let limit =" in src and "good.len() == limit" in src
    engine = work / "engine"
    (engine / "examples/ascent.rs").write_text(src)
    subprocess.run(
        ["cargo", "build", "--locked", "--offline", "--example", "ascent"],
        cwd=engine,
        check=True,
        env={**os.environ, "RUSTUP_TOOLCHAIN": "1.100.1"},
    )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
