#!/bin/sh
# Only the verified, loopback model. Invoke from a fresh BENCH_ROOT.
set -eu
umask 077
: "$BENCH_ROOT" "$STANDINGS_OUT" "$READER" "$SCORER"
X=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
F="$X/../live-paths"
cd "$BENCH_ROOT"
test -d "$STANDINGS_OUT"
infer() {
    test ! -e port
    batch="$1"
    shift
    test ! -e "$batch-infer.log"
    echo "$batch started $(date -u +%FT%TZ)"
    "$READER" "$X/local_jsonl.py" "$batch" "$@" >"$batch-infer.log" 2>&1
    tail -1 "$batch-infer.log"
}
for tag in "$@";do
  case "$tag" in
    dialogues)
        infer dialogues direct hybrid nearby dated
        "$SCORER" "$X/measure.py" dialogues ;;
    nonlinear|controls)
        infer "$tag" "$tag"
        "$SCORER" "$X/score_paths.py" "$tag" ;;
    second)
        infer second second
        "$SCORER" "$X/second.py" grade ;;
    facts)
        infer recheck closed loose
        "$SCORER" "$F/recheck.py" grade "$BENCH_ROOT/check"
        test ! -e "$STANDINGS_OUT/facts.jsonl.gz"
        cp check/recheck.jsonl.gz "$STANDINGS_OUT/facts.jsonl.gz" ;;
    retrieval)
        infer retrieval fragment record both link
        "$SCORER" "$X/measure.py" retrieval ;;
    mystery)
        infer mystery verbatim letter balanced
        "$SCORER" "$X/options.py" grade ;;
    observations)
        infer observations notes sources
        "$SCORER" "$X/measure.py" observations ;;
    named)
        infer named personal grounded
        "$SCORER" "$X/measure.py" named ;;
    extract)
        infer extract extract
        "$SCORER" "$X/reading.py" grade ;;
    minimal)
        infer minimal minimal
        "$SCORER" "$X/minimal_grade.py" ;;
    rank-small|rank-medium)
        infer "$tag" "$tag"
        "$SCORER" "$X/chunks_grade.py" "${tag#rank-}" ;;
    polarity)
        "$READER" -S "$X/joint.py" verify
        infer polarity inverted binary ;;
    listwise)
        test ! -e port && test ! -e listwise-infer.log || exit 1
        "$READER" -S "$X/joint.py" verify
        "$READER" "$X/narrative.py" listwise >listwise-infer.log 2>&1
        "$READER" -S "$X/joint.py" grade ;;
    small-qa|medium-qa|conversational)
        infer "answer-$tag" "$tag"
        "$SCORER" "$X/measure.py" "$tag" ;;
    narrative)
        test ! -e port && test ! -e narrative-infer.log || exit 1
        "$READER" "$X/narrative.py" >narrative-infer.log 2>&1
        "$SCORER" "$X/measure.py" narrative ;;
    chronological)
        infer chronological chronological
        "$SCORER" "$X/chronological.py" score ;;
    binding)
        infer binding attribution speakers calendar opinion
        "$SCORER" "$X/measure.py" binding ;;
    projected|rotate|crossing|form|repeat)
        infer "$tag" "$tag"
        "$SCORER" "$X/$tag.py" grade ;;
    *) echo "Unknown local batch $tag" >&2; exit 2 ;;
  esac
  echo "$tag ended $(date -u +%FT%TZ)"
done
