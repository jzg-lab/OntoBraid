#!/bin/sh
# Rescore a complete, private set of frozen replies without running a reader.
# The separate directory is created with mode 0700. No external API or judge.
set -eu
umask 077
: "${BENCH_ROOT:?}" "${SCORER:?}" "${READER:?}" "${RANKER:?}" "${REPLAY_OUT:?}"
X=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
F="$X/../live-paths"
cd "$BENCH_ROOT"
case "$REPLAY_OUT" in "$BENCH_ROOT"/*) ;; *) echo 'Use a fresh private destination under BENCH_ROOT' >&2; exit 1 ;; esac
export STANDINGS_OUT="$REPLAY_OUT"
record() {
  printf '%s %s\n' "$(date -u +%FT%TZ)" "$*"
  "$SCORER" "$X/$1.py" ${2:+"$2"}
}
check() {
 "$READER" -S - "$X" "$REPLAY_OUT" "$1" <<'PY'
import gzip,sys
from pathlib import Path
src=Path(sys.argv[1])/"results"
out=Path(sys.argv[2])
def read(path):
    return gzip.open(path).read() if path.suffix==".gz" else path.read_bytes()
checked=set()
for item in sorted(out.iterdir()):
    if item.name=="SHA256SUMS": continue
    assert item.is_file() and not item.is_symlink()
    assert read(src/item.name)==read(item),item.name
    checked.add(item.name)
if sys.argv[3]=="complete":
    assert (checked|{"SHA256SUMS"})=={p.name for p in src.iterdir()}
print("matched",len(checked),sys.argv[3],flush=True)
PY
}
first() {
  mkdir "$REPLAY_OUT"
  for step in upstream frontier references handover; do record "$step";done
  for arm in categories small medium original dialogues retrieval observations small-qa medium-qa conversational; do
      record measure "$arm"
  done
  for step in events direction movies movie_links options;do record "$step" grade;done
  for mode in nonlinear controls; do record score_paths "$mode";done
  record second freeze
  record second grade
  record dependence
  # The fitted model and selected threshold are inputs, not new training.
  "$SCORER" - "$X" <<'PY'
import sys,json,hashlib
from pathlib import Path
with Path("sentence.cbm").open("rb") as f:
    assert hashlib.file_digest(f,"sha256").hexdigest()==json.loads((Path(sys.argv[1])/"results/calibration.json").read_bytes())["model"]
PY
  cp "$X/results/calibration.json" "$REPLAY_OUT/"
  "$RANKER" "$X/citations.py" grade
  for step in releases delivered;do record "$step";done
  record dual grade
  for step in allocate aligned published overlap;do record "$step";done
  record calendar_ranks grade
  check base
}
last() {
  test ! -e port
  test -d "$REPLAY_OUT" && test -f "$REPLAY_OUT/medium-calendar.jsonl.gz" || exit 1
  check base
  for arm in narrative binding named;do record measure "$arm";done
  record abstention
  record from_turns grade
  record from_turns grade_ten
  record chronological score
  for mode in projected rotate crossing reading form repeat;do record "$mode" grade;done
  record retention grade
  record minimal_grade
  for size in small medium;do record chunks_grade "$size"; done
  record joint grade
  record pair_rank grade
  record turn_retrieval grade
  mkdir "$REPLAY_OUT/work"
  ln -s "$F/results/questions.jsonl.gz" "$REPLAY_OUT/work/questions.jsonl.gz"
  "$SCORER" "$F/recheck.py" grade "$REPLAY_OUT/work"
  mv "$REPLAY_OUT/work/recheck.jsonl.gz" "$REPLAY_OUT/facts.jsonl.gz"
  unlink "$REPLAY_OUT/work/questions.jsonl.gz"
  rmdir "$REPLAY_OUT/work"
  record temporal_check
  record visibility
  record inventory
  "$READER" -S "$X/report.py" --freeze
  check complete
}
case "${1:-all}" in
  base) first ;;
  finish) last ;;
  all) first; last ;;
  *) exit 2 ;;
esac
