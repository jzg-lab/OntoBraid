#!/bin/sh
# Run after the serial batches have released BENCH_ROOT/port.
set -eu
umask 077
: "$BENCH_ROOT" "$READER" "$SCORER" "$STANDINGS_OUT"
X=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
cd "$BENCH_ROOT"
test ! -e port || exit 1
check_input() {
    "$READER" -S - "$X" "$1" <<'PY'
import json,sys,hashlib
from pathlib import Path
assert __debug__
for name, expected in json.loads((Path(sys.argv[1])/(sys.argv[2]+"-lock.json")).read_bytes()).items():
    with open(name,"rb") as f:
        assert hashlib.file_digest(f,"sha256").hexdigest()==expected
PY
}
case "$1" in
  index)
    test ! -e turn-index-infer.log
    check_input turn-index
    "$READER" "$X/local_jsonl.py" turn-index turn-index >turn-index-infer.log 2>&1
    tail -1 turn-index-infer.log
    "$SCORER" "$X/from_turns.py" prepare
    ;;
  answer)
    test ! -e turns-infer.log
    check_input turns
    "$READER" "$X/local_jsonl.py" turns own wide date brief linked joined merged computed >turns-infer.log 2>&1
    tail -1 turns-infer.log
    "$SCORER" "$X/from_turns.py" grade
    ;;
  ten)
    test ! -e ten-infer.log
    check_input ten
    "$READER" "$X/local_jsonl.py" ten ten_plain ten_date ten_merged ten_computed >ten-infer.log 2>&1
    tail -1 ten-infer.log
    "$SCORER" "$X/from_turns.py" grade_ten
    ;;
  *) exit 2 ;;
esac
