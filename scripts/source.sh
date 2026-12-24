#!/bin/bash
# Build a parentless Git object for Cargo. Never publish or change a ref here.
set -euo pipefail
cd "$(dirname "$0")/.."
source_commit=$(git rev-parse --verify "${1:-HEAD}^{commit}")
work=$(mktemp -d "${TMPDIR:-/tmp}/ontobraid-source.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
export GIT_INDEX_FILE="$work/index"
git ls-tree -rz "$source_commit" -- Cargo.toml Cargo.lock src examples LICENSE NOTICE \
    studio/Cargo.toml studio/Cargo.lock studio/src studio/ui studio/pi research/resource-model.md |
  git update-index -z --index-info
tree=$(git write-tree)
export GIT_AUTHOR_NAME="OntoBraid source export" GIT_AUTHOR_EMAIL="source@localhost"
export GIT_COMMITTER_NAME="$GIT_AUTHOR_NAME" GIT_COMMITTER_EMAIL="$GIT_AUTHOR_EMAIL"
GIT_AUTHOR_DATE=$(git show -s --format=%cI "$source_commit")
export GIT_AUTHOR_DATE GIT_COMMITTER_DATE="$GIT_AUTHOR_DATE"
git -c commit.gpgSign=false commit-tree "$tree" -m "Cargo sources from https://github.com/jzg-lab/OntoBraid/tree/$source_commit"
