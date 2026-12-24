#!/bin/bash
# Local regression from a Git checkout. No host, browser or model required.
set -euo pipefail
cd "$(dirname "$0")/.."
cargo test --locked --all-targets
cargo test --locked --all-targets --all-features
rustdoc --edition 2021 --test research/cognition-formalism.md
cargo run --quiet --locked --example current_paths | cmp docs/experiments/live-paths/results/example.jsonl -
cargo build --quiet --locked --example workspace
world="${CARGO_TARGET_DIR:-target}/debug/examples/workspace"
work=$(mktemp -d "${TMPDIR:-/tmp}/ontobraid-lab.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
"$world" create "$work/graph"
"$world" pattern-sample | "$world" ingest "$work/graph" > /dev/null
"$world" patterns "$work/graph" 53 105 106 | python3 -B -c '
import json, sys
r = json.load(sys.stdin)
if r["incomplete"] or r["sampled"] or len(r["patterns"]) != 2 or r["output"] != 8:
    raise SystemExit("Unexpected pattern result")
'
python3 -B bench/lab.py --check
bash bench/editions/check.sh
snapshot=$(bash scripts/source.sh HEAD)
git diff --exit-code HEAD "$snapshot" -- Cargo.toml Cargo.lock src
if git ls-tree -r --name-only "$snapshot" | grep -Ev '^(Cargo\.toml|Cargo\.lock|src/.+|LICENSE|NOTICE)$'; then
  echo "Unexpected file in the kernel export" >&2
  exit 1
fi
echo 'Engine, graph fixtures, lab index, archives and kernel export checked.'
