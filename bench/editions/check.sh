#!/bin/bash
# Check the portable archives alone or compare with the original Git history.
set -euo pipefail
umask 077
export LC_ALL=C
if [[ $# -gt 1 ]]; then
  echo 'usage: bash bench/editions/check.sh [/path/to/ClusterPilot]' >&2
  exit 2
fi
if [[ $# == 1 ]]; then source_repo=$(cd "$1" && pwd -P); fi
cd "$(dirname "$0")/../.."
work=$(mktemp -d "${TMPDIR:-/tmp}/ontobraid-check.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
bundle=bench/editions/clusterpilot.bundle
echo "cbd7c666c0d7372668b48ccf9e98ab33407fe482df74a6f957f61efaa105a098  $bundle" | shasum -a 256 -c -
git clone -q --bare "$bundle" "$work/selected.git"
git -C "$work/selected.git" fsck --full
test "$(git -C "$work/selected.git" tag | wc -l)" -eq 75
latest=96e1e3cbdd87ba0b04d6d7190cf109092874a307
previous=162562d58b6d97b15c15372b765bb3b102eb6856
test "$(git rev-parse HEAD:docs/experiments/clusterpilot/docs/experiments)" = "$latest"
test "$(git rev-parse HEAD:docs/experiments/clusterpilot/docs/frontend/figures)" = fa02d36c1dae8050a76a61ae9b605c65f6659f8d
TMPDIR="$work" bash bench/editions/restore.sh --check
printf 'Checked 384 and 408 case editions and %d source snapshots.\n' "$(git -C "$work/selected.git" tag | wc -l)"
[[ $# == 1 ]] || exit 0
{
  git ls-tree -r HEAD:docs/experiments/clusterpilot/docs/frontend/figures | awk '{print $3}'
  git ls-tree -r "$previous" | awk '{print $3}'
  git ls-tree -r "$latest" | awk '{print $3}'
  git -C "$work/selected.git" rev-list --objects --no-object-names --all
} | sort -u > "$work/available"
# Include overwritten drafts, excluding the host's independent deployment receipts.
git -C "$source_repo" rev-list --objects --no-object-names --full-history \
    4d144edd13610feac8e13b130a20788491a7d224 -- \
    docs/experiments ':(exclude)docs/experiments/self-project' node-rs/src/cognition \
    node-rs/examples/cognition{,_probe}.rs docs/architecture/cognition-{kernel,formalism}.md \
    node-rs/src/access.rs node-rs/examples/cognition_world.rs node-rs/examples/world pi/governance \
    docs/architecture/resource-model.md docs/delivery/cognition-handoff.md docs/frontend/resource-graph.md \
    'docs/frontend/figures/cognition-*' 'scripts/cognition_dev.*' scripts/test_cognition_dev.py \
    scripts/resource_assistant.py scripts/resource_facts.py 'scripts/resource_pilot*' scripts/pilot_mcp.py \
    tests/pilot_fixture.py tests/check_cognition.cjs ':(glob)ui/cognition/*.js' ':(glob)ui/cognition/*.css' \
    ui/cognition/build.mjs ui/cognition/index.html |
  git -C "$source_repo" cat-file --batch-check='%(objecttype) %(objectname)' |
  awk '$1=="blob"{print $2}' | sort -u > "$work/expected"
comm -23 "$work/expected" "$work/available" > "$work/missing"
printf 'Source blobs %d, missing %d\n' "$(wc -l < "$work/expected")" "$(wc -l < "$work/missing")"
test "$(wc -l < "$work/expected")" -eq 21885
test ! -s "$work/missing" || { cat "$work/missing" >&2; exit 1; }
