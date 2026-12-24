#!/bin/bash
# Reconstruct the historical edition in a new directory with a private Git index.
set -euo pipefail
cd "$(dirname "$0")/../.."
dest=$(mktemp -d "${TMPDIR:-/tmp}/ontobraid-384.XXXXXXXX")
dest=$(cd "$dest" && pwd -P)
export GIT_INDEX_FILE="$dest/index"
git read-tree 96e1e3cbdd87ba0b04d6d7190cf109092874a307
git apply --cached --unidiff-zero bench/editions/384.patch
gzip -dc bench/editions/384.paths.gz | git update-index --force-remove -z --stdin
test "$(git write-tree)" = 162562d58b6d97b15c15372b765bb3b102eb6856
git checkout-index --all --prefix="$dest/experiments/"
echo "$dest/experiments"
