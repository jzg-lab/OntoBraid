"""Regression checks using the archived numbers. No services or models required."""

import gzip
import json
import tempfile
from pathlib import Path
import unittest
from unittest import mock

import report as r


class Checks(unittest.TestCase):
    def test_leaders_follow_each_papers_column_order(self):
        import exhibit

        ref = r.read("references")["mab"]
        tops = exhibit.mab_leaders(ref)
        for k in ref["sea_columns"]:
            for name, row in r.table_projections(ref, k, 0).items():
                self.assertEqual(tops[name][k]["best"], row["best"])
        self.assertEqual(tops["sea"]["overall"]["names"], ["gpt-5.4-mini / SeaMem"])
        self.assertEqual(tops["authors"]["overall"]["names"], ["GPT-5-mini (400K)"])
        ref["sea"]["equal"] = ref["sea"]["gpt-5.4-mini / SeaMem (ours)"]
        self.assertEqual(len(exhibit.mab_leaders(ref)["sea"]["overall"]["names"]), 2)

    def test_equal_session_scores_keep_original_order(self):
        pool = list(range(19, -1, -1))
        pairs = {str(i): [dict(score=0.5)] for i in pool}
        self.assertTrue(all(v == pool for v in r.score_orders(pool, pairs).values()))
        pairs["0"].append(dict(score=2))
        orders = r.score_orders(pool, pairs)
        self.assertEqual(orders["max"][0], 0)
        self.assertEqual(orders["one"], pool)
        self.assertLess(orders["max_rrf"].index(0), 19)
        pairs["18"][0]["score"] = 1.0
        self.assertEqual(r.score_orders(pool, pairs)["one_rrf"], pool)
        pairs["19"] = []
        with self.assertRaises(AssertionError):
            r.score_orders(pool, pairs)
        self.assertEqual(r.score_orders(pool, pairs, messages=True)["max"][-1], 19)
        pairs["19"] = [dict(score=0.5)]
        pairs["0"][0]["score"] = float("nan")
        with self.assertRaises(AssertionError):
            r.score_orders(pool, pairs)

    def test_conversation_targets_do_not_change_between_candidate_sets(self):
        for tag, count in [("small", 436), ("medium", 375)]:
            base = r.pair_study(tag)
            self.assertEqual(
                base["arms"]["fusion"]["max_rrf"]["counts"]["5"]["all"], count
            )
            alt = r.pair_study(tag, turns=True)
            self.assertIsNone(alt["qa"])
            primary = alt["arms"]["fusion"]["max_rrf"]
            if tag == "small":
                self.assertEqual(primary["counts"]["5"]["all"], 442)
                self.assertEqual(primary["positions"]["5"]["position"], 2)
                groups = primary["breakdown"]
                overall = groups["all"]
                for by_size in (True, False):
                    rows = [
                        v
                        for k, v in groups.items()
                        if k != "all" and k.startswith("targets_") == by_size
                    ]
                    for field, value in overall.items():
                        self.assertEqual(sum(v[field] for v in rows), value)
                self.assertEqual(
                    overall["papr_only"], primary["vs_public"]["papr"]["worse"]
                )
                self.assertEqual(
                    overall["ours_only"], primary["vs_public"]["papr"]["better"]
                )
                self.assertEqual(overall["missing_one"], 16)
            else:
                self.assertEqual(primary["counts"]["5"]["all"], 372)
                self.assertNotIn("positions", primary)
                self.assertNotIn("breakdown", primary)
            for arms in alt["arms"].values():
                for m in arms.values():
                    self.assertEqual(
                        m["with_user"] + m["assistant_only"], m["counts"]["5"]["all"]
                    )
                    d = m["vs_chunks"]
                    self.assertEqual(
                        count + d["better"] - d["worse"], m["counts"]["5"]["all"]
                    )

    def test_candidate_choice_is_unique_and_bounded(self):
        import os

        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.dict(os.environ, {"BENCH_ROOT": d}),
        ):
            import joint

            self.assertEqual(joint.selections("A, b T."), ["A", "B", "T"])
            self.assertEqual(joint.selections("NONE."), [])
            for value in ("", "NO", "A,B,B", "A and T", "A,,B", "U", "A: because..."):
                self.assertIsNone(joint.selections(value))
            self.assertIsNone(joint.single("Yes, I think so"))
            self.assertEqual(joint.single("No."), 0)
            self.assertEqual(joint.single("Yes"), 2)

    def test_session_choices_keep_the_original_candidates(self):
        test = r.session_choices()
        self.assertIsNone(test["qa"])
        self.assertEqual(
            test["digits"],
            dict(valid=9982, same_symbol=8789, zero_twice=8765, same_meaning=33),
        )
        for tag in ("small", "medium"):
            initial = r.chunking(tag)["arms"]
            arms = test[tag]["arms"]
            positions = test[tag]["positions"]
            self.assertLessEqual(positions["nonempty_equal"], positions["equal"])
            self.assertLessEqual(positions["equal"], positions["valid_pair"])
            for key in ("shown_first", "shown_last"):
                self.assertLessEqual(positions[key], 10 * positions["valid_pair"])
            for name in ("forward", "reverse", "both"):
                self.assertEqual(
                    arms[name]["statistics"]["high"] + arms[name]["statistics"]["low"],
                    10000,
                )
            for depth in ("5", "10"):
                for code, old in [("original", "original"), ("digit", "grouped")]:
                    self.assertEqual(
                        arms[code]["counts"][depth], initial[old]["counts"][depth]
                    )
            self.assertEqual(
                arms["both"]["tokens"],
                arms["forward"]["tokens"] + arms["reverse"]["tokens"],
            )
            for m in arms.values():
                self.assertLessEqual(
                    m["counts"]["5"]["all"],
                    initial["original"]["limits"]["20"]["ceiling"],
                )

    def test_connections_must_identify_the_right_pair(self):
        trial = r.minimal()["results"]["dev"]
        counts = trial["trials"]
        for i, plain in enumerate(counts["overlap"]):
            self.assertLessEqual(abs(counts["shuffled"][i] - plain), 9)
            self.assertGreater(counts["bit"][i], plain)
        self.assertNotIn("shuffled", trial["metrics"])
        self.assertEqual(trial["metrics"]["bit"]["correct"], 3630)
        self.assertEqual(trial["metrics"]["full"]["correct"], 3694)

    def test_answer_format_and_retest_are_separate(self):
        first = r.form_diagnosis()
        self.assertEqual(first["losses"]["false_binary"], {"n": 130, "recovered": 76})
        self.assertNotIn("together", first["metrics"])
        repeat = r.repeat_reading()
        for arm, m in repeat["metrics"].items():
            groups = [repeat[t]["metrics"][arm] for t in ("binary", "other")]
            self.assertEqual(m["n"], 1200)
            self.assertEqual(m["correct"], sum(g["correct"] for g in groups))

    def test_reranking_cannot_recover_absent_history(self):
        for tag, initial in [("small", 421), ("medium", 367)]:
            trial = r.chunking(tag)
            self.assertEqual(sum(trial["ratings"].values()), 10000)
            for band, width in [("first", 5), ("later", 15)]:
                v = trial["relevance"][band].values()
                self.assertEqual(sum(x["n"] for x in v), 470 * width)
                self.assertTrue(all(0 <= x["strong"] <= x["n"] for x in v))
            original = trial["arms"]["original"]
            self.assertEqual(original["counts"]["5"]["all"], initial)
            self.assertNotIn("qa", trial)
            for name in ("grouped", "boost"):
                updated = trial["arms"][name]["counts"]["5"]
                self.assertLessEqual(
                    updated["all"], original["limits"]["20"]["ceiling"]
                )

    def test_notes_and_source_messages_have_distinct_coverage(self):
        t = r.independent_dialogues(r.read("references")["loco"])
        self.assertIsNone(t["official_position"])
        self.assertEqual(sum(t["construction"]["choices"].values()), 5882)
        self.assertEqual(t["construction"]["new_digits"], 211)
        self.assertEqual(t["construction"]["longer"], 2955)
        base = t["arms"]["wide"]
        rerun = t["arms"]["ten_plain"]
        self.assertEqual(base["read"], rerun["read"])
        self.assertEqual(base["cited"], rerun["cited"])
        self.assertLessEqual(t["wide_drift"], 1986)
        for k in ("ten_plain", "ten_merged"):
            dated = t["arms"]["ten_date" if k == "ten_plain" else "ten_computed"]
            self.assertEqual(t["arms"][k]["read"], dated["read"])
        brief, linked = (t["arms"][k] for k in ("brief", "linked"))
        self.assertEqual(brief["cited"], linked["cited"])
        self.assertLess(brief["read"], linked["read"])
        for arm in t["arms"].values():
            self.assertEqual(arm["refusal"]["correct"] + arm["refusal"]["missed"], 446)

    def test_unmarked_turns_are_kept_in_the_retrieval_denominator(self):
        if (r.RESULTS / "retention.jsonl.gz").exists():
            groups = r.retention()
            answered = r.allocations()
            for tag, count in [("small", 352), ("medium", 309)]:
                w = groups[tag]
                self.assertEqual(
                    (w["missing"]["unmarked"], w["missing"]["targets"]), (45, 890)
                )
                self.assertEqual(w["both"]["joint"]["n"], 470)
                self.assertEqual(w["both"]["complete_labels"]["n"], 438)
                self.assertEqual(w["both"]["joint"]["intact"], count)
                self.assertEqual(w["both"]["assistant"]["vs_original"]["worse"], 0)
                self.assertIsNone(answered[tag]["qa"])
                self.assertGreater(w["both"]["user"]["vs_adaptive"]["worse"], 0)

    def test_jsonl_allows_unicode_line_separator_in_physical_record(self):
        import os

        with (
            tempfile.TemporaryDirectory() as d,
            mock.patch.dict(os.environ, {"BENCH_ROOT": d}),
        ):
            from measure import byid

            text = "part1\u2028part2\u2029part3\u0085part4"
            path = Path(d) / "items.jobs"
            data = dict(key="a", prompt=text, request=r.digest(text))
            line = json.dumps(data, ensure_ascii=False) + "\n"
            path.write_text(line)
            self.assertEqual(byid(path), {"a": data})
            path.write_text(line + line)
            with self.assertRaises(AssertionError):
                byid(path)

    def test_retries_do_not_win_by_changing_the_denominator(self):
        if (r.RESULTS / "extraction.jsonl.gz").exists():
            t = r.reading()
            self.assertEqual({x["articles"] for x in t["metrics"].values()}, {1124})
            self.assertEqual(t["metrics"]["old"]["correct"], 799)
            self.assertEqual(t["metrics"]["exact"]["correct"], 424)
            self.assertEqual(t["extra"]["retry"], {"second": 81, "use": 21})
            self.assertEqual(t["changes"]["retry-vs-old"]["em"]["change"], 0)

    def test_retrieval_and_reader_denominators(self):
        if (r.RESULTS / "visibility.jsonl.gz").exists():
            t = r.visibility()
            self.assertEqual(t["paper"]["fc_multi"]["SeaMem"]["visible"], 50)
            m = t["internal"]["fc_multi"]
            self.assertEqual(m["priority"]["correct"], 54)
            self.assertEqual((m["loose"]["visible"], m["loose"]["correct"]), (65, 56))
            self.assertEqual(m["loose"]["program"]["n"], 12)
            self.assertEqual(m["loose"]["reader"]["n"], 88)
            self.assertEqual(m["closed"]["program"]["n"], 5)
            self.assertEqual(m["closed"]["correct"], 55)
            self.assertEqual(t["internal"]["fc_single"]["closed"]["correct"], 95)
            self.assertEqual(t["internal"]["doc_single"]["link"]["wrong_visible"], 11)

    def test_article_selection_is_distinct_from_answer_matching(self):
        if (r.RESULTS / "crossing.jsonl.gz").exists():
            trial = r.cross(r.read("references")["mab"])
            self.assertEqual((trial["same_answer"], trial["available"]), (100, 100))
            self.assertEqual((trial["ten"], trial["neighbors"]), (80, 95))
            selected = trial["arms"]["neighbors_103"]
            self.assertEqual(
                (selected["articles"], selected["hit"], selected["em"]), (85, 60, 48)
            )
            alternate = trial["arms"]["guided"]
            self.assertGreater(alternate["hit"], selected["hit"])
            self.assertLess(alternate["em"], selected["em"])

    def test_no_score_for_truncated_or_complete_answers(self):
        for key, n, reached in [
            ("small-qa", 500, 52),
            ("medium-qa", 500, 53),
            ("conversational", 300, 83),
            ("narrative", 100, 41),
        ]:
            if (r.RESULTS / ("answer-" + key + ".jsonl.gz")).exists():
                stats = r.unscored(key, n)
                self.assertEqual(stats["empty"], 0)
                self.assertEqual(stats["length"], reached)
                self.assertIsNone(stats["score"])

    def test_date_in_source_and_time_relative_to_question(self):
        from datetime import date
        import calendar_ranks as cal

        day = date(2026, 1, 1)
        self.assertEqual(cal.spans("yesterday, December 31", day), {date(2025, 12, 31)})
        self.assertEqual(cal.spans("two weeks ago", day), {date(2025, 12, 18)})
        self.assertEqual(cal.spans("last Tuesday", day), {date(2025, 12, 30)})
        self.assertEqual(len(cal.spans("past 3 days", day)), 3)
        self.assertEqual(len(cal.spans("last month", date(2024, 3, 2))), 29)
        self.assertEqual(cal.spans("2023-02-29 and a while back", day), set())
        self.assertEqual(cal.spans("31st of March 2024", day), {date(2024, 3, 31)})
        self.assertEqual(cal.spans("Feb 29", day), {date(2024, 2, 29)})
        self.assertEqual(cal.spans("last Thursday", day), {date(2025, 12, 25)})
        methods = cal.reorder(10, [day] * 10, {day}, {5}, {6})
        self.assertEqual(methods["recent"], methods["original"])
        self.assertEqual(methods["priority"][0], 5)
        self.assertEqual(methods["both"].count(6), 1)

    def test_reordered_questions_are_compared_by_identity(self):
        if (r.RESULTS / "chronological.jsonl.gz").exists():
            t = r.chronology()
            self.assertEqual(sum(x["changed"] for x in t.values()), 142)
            self.assertTrue(all(x["grade"] is None for x in t.values()))
        if (r.RESULTS / "overlap.jsonl.gz").exists():
            pair = r.shared_turns()
            self.assertEqual(pair["same_index"], 0)
            self.assertEqual(pair["temporal_totals"]["same_offset"], 165)
            self.assertEqual(pair["length_change"]["5"]["worse"], 54)
            self.assertEqual(pair["length_change"]["5"]["better"], 0)
            self.assertIsNone(pair["scored"])
        if (r.RESULTS / "medium-calendar.jsonl.gz").exists():
            for size in ("small", "medium"):
                study = r.calendar_study(size)
                self.assertEqual(study["anchored"]["n"], 23)
                self.assertEqual(study["time"]["n"], 127)
                self.assertEqual(
                    study["both"]["methods"]["both"]["movement"]["better"], 0
                )

    def test_loose_reference_precision_and_order(self):
        trial = r.rounded_place(37.65, [37.664, 12, 80])
        self.assertEqual(trial["range"], [2, 3])
        self.assertEqual(trial["position"], 3)
        if (r.RESULTS / "references.json").exists():
            table = r.read("references")["loco"]
            values = r.ordinary_columns(table)
            self.assertAlmostEqual(max(values.values()), 62.0277, places=4)
            table["Dialog 5"][0], table["Dialog 5"][1] = (
                table["Dialog 5"][1],
                table["Dialog 5"][0],
            )
            with self.assertRaises(AssertionError):
                r.ordinary_columns(table)

    def test_public_reports_keep_formatted_and_raw_answers_separate(self):
        if (r.RESULTS / "published.jsonl.gz").exists():
            published = r.published()
            case = published["long"]["detective"]["values"]
            self.assertEqual(
                [case[f]["sum"] for f in ("raw", "field", "expanded")], [0, 61, 67]
            )
            self.assertEqual(case["expanded"]["mismatch"], 0)
            rec = published["long"]["movie"]["values"]
            self.assertAlmostEqual(rec["raw"]["pct"], 14.083333)
            self.assertEqual(rec["ten"]["mismatch"], 0)
            bank = published["loom"]["banking"]["values"]
            self.assertEqual([bank[f]["sum"] for f in ("reported", "clean")], [95, 0])
            for name in ("fc_single", "fc_multi", "doc_single"):
                self.assertEqual(
                    published["loom"][name]["values"]["clean"]["mismatch"], 0
                )

    def test_visible_path_diagnostic_does_not_raise_reference_score(self):
        if (r.RESULTS / "current-review.jsonl.gz").exists():
            m = r.conflict_review()["fc_multi"]
            self.assertEqual(sum(g["n"] for g in m.values()), 100)
            self.assertEqual(sum(g["local"]["hit"] for g in m.values()), 56)
            self.assertEqual(m["match"]["local_miss_covered"], 7)
            self.assertEqual(m["different"]["local"]["exact"], 15)
            self.assertNotIn("latest", m["missing_edge"]["local"])

    def test_grouped_change_retains_pair_direction(self):
        x = r.group_change({"one": [1, 1], "two": [-1], "three": [0]})
        self.assertEqual((x["groups"], x["largest"], x["net"]), (3, 2, 1))
        self.assertEqual(x["range"], [-50, 66.666667])
        self.assertEqual(x["change"], 25)
        with self.assertRaises(AssertionError):
            r.group_change({"single": [1, -1]})

    def test_same_targets_all_and_any_are_separate(self):
        sizes = [1] * 50 + [2] * 420
        x = r.evidence_counts(sizes, [1] * 470)
        self.assertEqual((x["all"], x["any"], x["micro"]), (50, 470, 470))
        with self.assertRaises(AssertionError):
            r.evidence_counts(sizes, [2] * 470)
        with self.assertRaises(AssertionError):
            r.evidence_counts([0] * 470, [0] * 470)
        with self.assertRaises(AssertionError):
            r.evidence_counts([1] * 419, [1] * 419)

    def test_rotation_keeps_original_output_even_when_scoring_its_choice(self):
        if (r.RESULTS / "rotate.jsonl.gz").exists():
            groups = r.rotated(r.read("references")["mab"])
            v = groups["balanced"]
            self.assertEqual(v["hits"], [29, 28, 33, 28])
            self.assertEqual([v["voted"], v["steady"], v["steady_wrong"]], [29, 28, 11])
            self.assertEqual(groups["letter"]["voted"], 30)

    def test_five_session_ceiling_is_not_the_twenty_session_score(self):
        z = r.rerank_limit([6, 6, 1, 2, 4], [5, 4, 1, 1, 1], [6, 4, 1, 1, 4], 10)
        self.assertEqual(
            z, dict(n=5, at_five=1, too_many=2, missing=1, misplaced=1, ceiling=2)
        )
        with self.assertRaises(AssertionError):
            r.rerank_limit([2], [2], [1], 10)
        with self.assertRaises(AssertionError):
            r.rerank_limit([3], [1], [3], 6)
        with self.assertRaises(ValueError):
            r.rerank_limit([2], [1], [], 20)

    def test_external_retrieval_cannot_be_qa(self):
        if (r.RESULTS / "aligned.jsonl.gz").exists():
            trial = r.aligned()
            self.assertIsNone(trial["official_position"])
            self.assertEqual(trial["reference"]["total"], 3)
            self.assertEqual(trial["counts"]["papr"]["5"]["all"], 460)
            self.assertEqual(trial["qmg_any"]["chunked_cosine"]["470"]["5"], 464)
            self.assertEqual(trial["counts"]["original"]["5"]["any"], 462)
            self.assertNotIn("qa", trial)
            self.assertEqual(trial["changes"]["papr"]["better"], 1)
            self.assertEqual(trial["changes"]["papr"]["worse"], 40)
            self.assertEqual(trial["changes"]["cf"]["better"], 34)
            self.assertEqual(trial["changes"]["cf"]["worse"], 6)

    def test_drop_source_and_strict_margin(self):
        self.assertEqual(r.leave_out([[1, 1], [0, 0, 0], [1]]), [25, 100])
        self.assertEqual(r.lead_below(441, 500, 0.874), 4)
        self.assertEqual(r.lead_below(96, 100, 0.953), 1)
        self.assertEqual(r.lead_below(56, 100, 0.39), 17)
        self.assertEqual(r.lead_below(355, 419, 0.862), 0)
        with self.assertRaises(AssertionError):
            r.leave_out([[1]])

    def test_handover_is_scoped_and_can_fail(self):
        if (r.RESULTS / "handover.jsonl.gz").exists():
            a = r.handover()["total"]
            self.assertEqual(a["visited"]["exact"], a["fresh"]["n"])
            self.assertLess(a["visited"]["calls"], a["fresh"]["calls"])
            self.assertLess(a["lossy"]["exact"], a["checked"]["exact"])

    def test_legacy_printer_is_not_the_primary_result(self):
        if (r.RESULTS / "releases.json").exists():
            trials = {
                t: r.sessions(t, r.read("references")["long"])
                for t in ("small", "medium", "original")
            }
            a = r.releases(trials)
            self.assertGreater(
                a["printed"]["medium"]["mixed"]["recall_all@5"],
                trials["medium"]["arms"]["mixed"]["5"]["all"] / 100,
            )
            self.assertIsNone(trials["medium"]["qa"])
            self.assertIsNone(trials["medium"]["official_position"])

    def test_insertion_ties_and_unscored(self):
        self.assertEqual(
            r.place(9, [10, 9, 8]), {"best": 10, "position": 2, "tied": 1, "total": 4}
        )
        self.assertEqual(r.place(-2, [-3, -1])["position"], 2)
        self.assertIsNone(r.place(None, [0, 5]))
        with self.assertRaises(AssertionError):
            r.place(float("nan"), [6])

    def test_no_percent_of_missing(self):
        with self.assertRaises(TypeError):
            r.pct([None, 1])
        with self.assertRaises(AssertionError):
            r.pct([1.1])
        with mock.patch.object(r, "rows", return_value={"0": {"grade": 0}}):
            with self.assertRaises(AssertionError):
                r.unscored("small-qa", 1)

    def test_against_misaligned_pairs(self):
        with self.assertRaises(ValueError):
            r.paired([0.5, 1], [0.8])
        self.assertEqual(
            r.paired([0, 0.6, 1], [1, 0.6, 0]), dict(n=3, better=1, worse=1, change=0)
        )
        x = {"item": {"question": "a", "group": "bridge"}}
        y = {"item": {"question": "b", "group": "bridge"}}
        with self.assertRaises(AssertionError):
            r.keyed(x, y)

    def test_duplicate_keys_and_checksum_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            f = root / "items.jsonl.gz"
            f.write_bytes(
                gzip.compress(((json.dumps({"key": "0"}) + "\n") * 2).encode())
            )
            with self.assertRaises(AssertionError):
                r.rows("items", 2, root)
            check = root / "SHA256SUMS"
            check.write_text(r.sha(f) + "  " + f.name + "\n")
            r.verify(root, True)
            with self.assertRaises(AssertionError):
                (root / "unaccounted").touch()
                r.verify(root, True)
            with self.assertRaises(AssertionError):
                f.write_bytes(b"changed")
                r.verify(root)

    def test_recall_all_and_discount(self):
        self.assertAlmostEqual(r.ndcg([0, 1, 3], {0, 3}, 2), 0.5)
        self.assertAlmostEqual(
            r.ndcg([0, 1, 3], {0, 3}, 3), (1 + 1 / r.math.log2(3)) / 2
        )
        self.assertEqual(r.ndcg([2, 3], {0}, 2), 0)
        self.assertEqual(r.ndcg([2, 3], {2, 3}, 2), 1)

    def test_five_runs_are_not_four(self):
        with self.assertRaises(AssertionError):
            r.checks([1, 1, 1, 1], 1, 0)
        with self.assertRaises(AssertionError):
            r.checks([1, 1, 1, 1, 1], 1, 1)

    def test_no_official_rank_for_replacement_task(self):
        if (r.RESULTS / "streams.json").exists():
            items = r.bench_cl(r.read("references")["cl"])
            self.assertIsNone(items["overall"])
            self.assertIsNone(items["code"])
            self.assertIsNone(items["official_position"])
            self.assertIsNone(items["standings"]["growth-product"]["reference"])
            for method in ("interval-fill", "study-1", "cards-1"):
                result = items["standings"][method]
                self.assertGreater(min(result["runs"]), result["highest_run"])
                self.assertGreaterEqual(result["highest_run"], result["best"])
            self.assertAlmostEqual(
                items["standings"]["study-1"]["highest_run"], 0.147296
            )

    def test_database_model_calls_are_separate_from_local_reader(self):
        run = r.read("inventory")
        history = run["historical_database"]
        self.assertEqual(len({x["model"] for x in history.values()}), 4)
        self.assertEqual(history["challenge"]["calls"], 244)
        self.assertEqual(history["challenge"]["gained"], history["challenge"]["lost"])
        self.assertEqual(
            r.cost_info()["unique"], sum(x["unique"] for x in run["batches"].values())
        )


if __name__ == "__main__":
    unittest.main()
