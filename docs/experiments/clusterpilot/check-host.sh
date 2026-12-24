#!/bin/bash
# Check both historical source fingerprints against the relocated records.
# Read Git objects only, even when the supplied project has uncommitted changes.
set -euo pipefail
umask 077
if [[ $# -gt 1 ]]; then
  echo 'usage: bash check-host.sh [/path/to/ClusterPilot]' >&2
  exit 2
fi
here=$(cd "$(dirname "$0")" && pwd -P)
old=550ec533f3e20cf492504ef2e9afd1d1818409a9
last=f37bbe76d1d82330fb8119b7dd771deafeebf1ab
python=${PYTHON39:-python3}
scratch=$(mktemp -d "${TMPDIR:-/tmp}/cognition-replay.XXXXXXXX")
scratch=$(cd "$scratch" && pwd -P)
trap 'rm -rf -- "$scratch"' EXIT
if [[ $# == 1 ]]; then
  repo=$(cd "$1" && pwd -P)
else
  repo="$scratch/host.git"
  git clone -q --bare "$here/../../../bench/editions/clusterpilot.bundle" "$repo"
  old=host-550ec533
  last=host-f37bbe76
  test "$(git -C "$repo" rev-parse "$old^{tree}")" = 61cdd4959d49d4dffcff65992db6b5f0a7ab6673
  test "$(git -C "$repo" rev-parse "$last^{tree}")" = 6cb9231b22b5f2c466e1604460947feaee5fef76
fi
for rev in "$old" "$last"; do
  git -C "$repo" cat-file -e "$rev^{commit}"
done
mkdir "$scratch/docs"
cp -R "$here/docs/experiments" "$scratch/docs/"
cd "$scratch/docs/experiments/benchmark"
check_source() {
  # These inputs are exactly the files read by protocol.product() and study.LOCKS.
  git -C "$repo" archive "$1" -- node-rs/Cargo.toml node-rs/Cargo.lock \
    node-rs/src/cognition node-rs/examples/cognition_world.rs node-rs/examples/world \
    pi/governance pi/package-lock.json ui/package-lock.json scripts/pilot_mcp.py \
    scripts/resource_assistant.py scripts/resource_pilot_local.py |
    tar -xf - -C "$scratch"
}
check_source "$old"
"$python" -B -S transfer/verify.py
# Fresh source set. Files such as governance modules are enumerated by glob.
rm -rf -- "$scratch/node-rs" "$scratch/pi" "$scratch/ui" "$scratch/scripts"
check_source "$last"
git -C "$repo" archive "$last" -- scripts/resource_facts.py | tar -xf - -C "$scratch"
"$python" -B -S -m unittest -q
"$python" -B -S verified_use/report.py --strict
"$python" -B -S grounding/public_audit.py
