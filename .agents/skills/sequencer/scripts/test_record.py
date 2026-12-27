"""Tests for the record of checked pairs and the edges file."""

import json
import random
import unittest

from order import Order

import record
import render
from fake_github import FakeRepo, change_files
from order import compute
from record import Record, Row, shortest_rows
from seq_test_support import make_repo, order_issue, order_of, publish
import sequencer
from fake_github import FakeCli

APP = "octo/app"


def cid(name: str) -> tuple[str, str]:
    return (APP, name)


def pairs_of(names: list[str]) -> set[frozenset[tuple[str, str]]]:
    return {frozenset((cid(a), cid(b))) for i, a in enumerate(names) for b in names[i + 1:]}


def rows(keys: list[str], unchecked: list[tuple[str, str]]) -> list[str]:
    return [r.text() for r in shortest_rows(keys, {frozenset(p) for p in unchecked})]


class RecordText(unittest.TestCase):
    def test_record_lists_only_edges_and_unchecked(self) -> None:
        # @scenario sequencer: The record lists only edges and unchecked pairs
        prev = Record()
        names = {"a1": "add-claims-table", "a2": "sequencer-ranks", "a3": "gone-1", "a4": "gone-2",
                 "a5": "claim-audit-log"}
        for k, n in names.items():
            prev.legend[k] = (cid(n), "h-" + n)
        prev.edges[("a2", "a1")] = "calls claim_item()"
        prev.rows = [Row("a5", False, ("a2",))]
        current = {cid(n): "h-" + n for n in ("add-claims-table", "sequencer-ranks", "claim-audit-log")}
        current[cid("claim-retries")] = "h-claim-retries"
        upd = record.update(prev, current, pairs_of(list(n for _, n in current)))
        self.assertEqual(record.render(upd.record), "\n".join([
            "```", "legend:",
            "a1 octo/app add-claims-table h-add-claims-table",
            "a2 octo/app sequencer-ranks h-sequencer-ranks",
            "a5 octo/app claim-audit-log h-claim-audit-log",
            "a6 octo/app claim-retries h-claim-retries",
            "code edges:", "a2>a1 calls claim_item()",
            "unchecked:", "a5: a2", "a6 *", "```"]))

    def test_malformed_legend_lines_skipped(self) -> None:
        text = "```\nlegend:\nzz\nzz x/y h #5\nZZ x/y n h\na1 xy n h\na2 octo/app n h #7\ncode edges:\nunchecked:\n```"
        rec = record.parse(text)
        self.assertEqual(rec.legend, {"a2": (cid("n"), "h")})
        self.assertEqual(rec.prs, {"a2": 7})

    def test_rows_read_by_their_pairs(self) -> None:
        # @scenario sequencer: Rows not in their shortest form are read by their pairs
        text = "```\nlegend:\n" + "".join(f"{k} octo/app c{k} h{k}\n" for k in ("a1", "a2", "a3", "a5", "a6")) \
            + "code edges:\nunchecked:\na1 *\na6: a1 a5\n```"
        rec = record.parse(text)
        un = rec.unchecked()
        self.assertEqual(un, {frozenset(("a1", k)) for k in ("a2", "a3", "a5", "a6")} | {frozenset(("a6", "a5"))})
        current = {c: h for c, h in rec.legend.values()}
        upd = record.update(rec, current, {frozenset(p) for p in (
            (c1, c2) for i, c1 in enumerate(sorted(current)) for c2 in sorted(current)[i + 1:])})
        self.assertEqual([r.text() for r in upd.record.rows], ["a1 *", "a6: a5"])

    def test_list_names_several(self) -> None:
        # @scenario sequencer: A list names several changes
        self.assertEqual(rows(["a1", "a2", "a3", "a5", "a6"], [("a5", "a1"), ("a5", "a3")]), ["a5: a1 a3"])

    def test_all_but_names_several(self) -> None:
        # @scenario sequencer: An all-but row names several changes
        keys = ["a0", "a1", "a2", "a3", "a5", "a6", "a7"]
        self.assertEqual(rows(keys, [("a7", k) for k in ("a2", "a3", "a5", "a6")]), ["a7 * -a0 -a1"])

    def test_list_wins_tie(self) -> None:
        # @scenario sequencer: A list wins a tie
        keys = ["a0", "a1", "a2", "a5", "a6", "a7"]
        self.assertEqual(rows(keys, [("a7", k) for k in ("a2", "a5", "a6")]), ["a7: a2 a5 a6"])

    def test_pair_covered_not_listed_again(self) -> None:
        # @scenario sequencer: A pair an all-but row covers is not listed again
        keys = ["a1", "a2", "a5", "a6", "a7"]
        un = [("a1", k) for k in ("a2", "a5", "a6", "a7")] + [("a6", "a5")]
        self.assertEqual(rows(keys, un), ["a1 *", "a6: a5"])

    def test_rows_cover_exactly_the_unchecked_pairs(self) -> None:
        # Property: whatever the unchecked pairs, the rows cover exactly them.
        rng = random.Random(64)
        for _ in range(300):
            keys = [record.key_of(v) for v in sorted(rng.sample(range(40), rng.randint(2, 9)))]
            allp = [frozenset((a, b)) for i, a in enumerate(keys) for b in keys[i + 1:]]
            un = {p for p in allp if rng.random() < 0.5}
            got: set[frozenset[str]] = set()
            for r in shortest_rows(keys, un):
                got |= r.covers(keys)
            self.assertEqual(got, un)
            reparsed = record.parse(record.render(Record({k: ((APP, k), "h") for k in keys}, {},
                                                         shortest_rows(keys, un))))
            self.assertEqual(reparsed.unchecked(), un)

    def test_excluded_pairs_match_the_rule_pair_by_pair(self) -> None:
        # @scenario sequencer: A pair whose call failed waits for a revision or the next day
        # Property, on random records: a pair is excluded exactly when some
        # row covers it and every row covering it is marked failed today.
        # Several rows may cover one pair, and rows may name keys the legend
        # lacks, whose pairs no row covers.
        rng = random.Random(109)
        today = "2026-11-30"
        seen = {True: 0, False: 0}
        for _ in range(500):
            pool = [record.key_of(v) for v in range(rng.randint(2, 8))]
            legend = [k for k in pool if rng.random() < 0.85]
            rec = Record({k: ((APP, k), "h") for k in legend})
            for _ in range(rng.randint(0, 5)):
                key = rng.choice(pool)
                others = tuple(k for k in pool if k != key and rng.random() < 0.4)
                rec.rows.append(Row(key, rng.random() < 0.4, others,
                                    rng.choice([None, today, "2026-11-29"])))
            keys = sorted(rec.legend)
            got = record.excluded_pairs(rec, today)
            for i, a in enumerate(pool):
                for b in pool[i + 1:]:
                    pair = frozenset((a, b))
                    covering = [r for r in rec.rows if pair in r.covers(keys)]
                    want = bool(covering) and all(r.failed == today for r in covering)
                    self.assertEqual(pair in got, want, (pair, rec.rows))
                    seen[want] += 1
            self.assertLessEqual(got, rec.unchecked())
        self.assertTrue(seen[True] and seen[False])

    def test_rows_one_per_key_in_key_order(self) -> None:
        # Property: shortest_rows gives no key two rows, and returns rows in
        # key order, with its `pairs` argument passed or left out. It sorts
        # rows by key alone, so two rows of one key would come out in
        # whatever order they were built.
        rng = random.Random(321)
        for _ in range(400):
            keys = [record.key_of(v) for v in sorted(rng.sample(range(80), rng.randint(2, 10)))]
            allp = [frozenset((a, b)) for i, a in enumerate(keys) for b in keys[i + 1:]]
            un = {p for p in allp if rng.random() < rng.random()}
            exist = None if rng.random() < 0.5 else un | {p for p in allp if rng.random() < 0.7}
            got = [r.key for r in shortest_rows(rng.sample(keys, len(keys)), un, exist)]
            self.assertEqual(got, sorted(set(got), key=record.key_value), (keys, un, exist))

    def excluded(self, rows: list[Row]) -> set[frozenset[str]]:
        rec = Record({k: ((APP, k), "h") for k in ("a1", "a2", "a3")}, {}, rows)
        return record.excluded_pairs(rec, "2026-11-30")

    def test_pair_whose_covering_rows_all_failed_today_is_excluded(self) -> None:
        got = self.excluded([Row("a1", False, ("a2",), "2026-11-30"), Row("a2", True, (), "2026-11-30")])
        self.assertIn(frozenset(("a1", "a2")), got)

    def test_pair_with_a_covering_row_not_failed_today_is_not_excluded(self) -> None:
        got = self.excluded([Row("a1", False, ("a2",), "2026-11-30"), Row("a2", False, ("a1",))])
        self.assertNotIn(frozenset(("a1", "a2")), got)

    def test_pair_failed_on_an_earlier_day_is_not_excluded(self) -> None:
        got = self.excluded([Row("a1", False, ("a2",), "2026-11-29")])
        self.assertNotIn(frozenset(("a1", "a2")), got)

    def test_pair_no_row_covers_is_not_excluded(self) -> None:
        got = self.excluded([Row("a1", False, ("a2",), "2026-11-30")])
        self.assertEqual(got, {frozenset(("a1", "a2"))})
        self.assertNotIn(frozenset(("a1", "a3")), got)

    def test_reason_with_marker_stays_in_row(self) -> None:
        # @scenario sequencer: A reason holding a marker stays in its row
        rec = Record({"a1": (cid("x"), "h1"), "a2": (cid("y"), "h2")},
                     {("a2", "a1"): "calls x()\n<!-- sequencer:end -->"}, [])
        text = record.render(rec)
        self.assertIn("a2>a1 calls x() <!-- sequencer:end -->", text)
        body = render.place("intro", "# Order\n\n" + text)
        self.assertTrue(render.markers_ok(body))
        self.assertEqual(record.parse(render.inner(body) or "").edges, {("a2", "a1"): "calls x() <!-- sequencer:end -->"})


def two_changes(*extra: int) -> FakeRepo:
    r = make_repo()
    order_issue(r, 40)
    r.add_pull(82, files=change_files("a", added=("Claims are kept",)))
    r.add_pull(90, files=change_files("b"))
    for n in extra:
        r.add_pull(n, files=change_files(f"c{n}"))
    return r


def edges_file(o: Order, pairs: list[tuple[str, str]], edges: list[tuple[str, str, str]]) -> str:
    hashes = {c.id: c.hash for c in o.changes if c.hash}
    repo = "adamstallard/shared-skills"
    ps = [frozenset(((repo, a), (repo, b))) for a, b in pairs]
    return record.edges_file_text({c: h for c, h in hashes.items() if any(c in p for p in ps)}, ps,
                                  [((repo, a), (repo, b), why) for a, b, why in edges])


class ParseEdges(unittest.TestCase):
    def test_text_ending_in_a_fence_without_record(self) -> None:
        for text in ("```", "intro\n```", "```\nfoo\n```"):
            rec = record.parse(text)
            self.assertEqual((rec.legend, rec.edges, rec.rows), ({}, {}, []))


class LineBreaks(unittest.TestCase):
    def test_reason_with_other_line_separators_round_trips(self) -> None:
        for reason in ("calls f()\u2028a1>a0 forged", "calls f()\x85legend:\x85zz x/y evil h", "calls\x0cg()"):
            rec = Record({"00": (cid("x"), "h0"), "01": (cid("y"), "h1")}, {("01", "00"): reason}, [])
            back = record.parse(record.render(rec))
            self.assertEqual(back.edges, {("01", "00"): reason}, repr(reason))
            self.assertEqual(set(back.legend), {"00", "01"})


class Kept(unittest.TestCase):
    def test_no_model_keeps_unchanged_edge(self) -> None:
        # @scenario sequencer: A run with no model keeps an unchanged code edge
        r = two_changes(77)
        o, _ = order_of(r)
        publish(r, edges=edges_file(o, [("a", "b"), ("a", "c77"), ("b", "c77")], [("b", "a", "calls claim()")]))
        del r.pulls[77]
        o, text = order_of(r)
        self.assertIn("after #82: the model step found: `calls claim()`", " · ".join(
            next(ln for ln in o.lines if ln.number == 90).segments))
        self.assertNotIn("Build dependencies between", text)

    def test_revision_drops_edge(self) -> None:
        # @scenario sequencer: A code edge goes when a change is revised
        r = two_changes()
        o, _ = order_of(r)
        publish(r, edges=edges_file(o, [("a", "b")], [("b", "a", "calls claim()")]))
        r.heads["head90"]["openspec/changes/b/tasks.md"] = "- [ ] revised\n"
        o, text = order_of(r)
        self.assertNotIn("model step", " ".join(s for ln in o.lines for s in ln.segments))
        self.assertIn("Build dependencies between changes' code were not checked.", text)

    def test_checked_pair_without_edge_stays_checked(self) -> None:
        # @scenario sequencer: A pair checked with no edge stays checked
        r = two_changes()
        o, _ = order_of(r)
        publish(r, edges=edges_file(o, [("a", "b")], []))
        _, text = order_of(r)
        self.assertNotIn("Build dependencies between", text)
        self.assertIn("unchecked:\n```", text)

    def test_all_but_row_becomes_list(self) -> None:
        # @scenario sequencer: An all-but row becomes a list as its pairs get checked
        names = ["c1", "c2", "c5", "c6"]
        rec = Record({k: (cid(n), "h" + n) for k, n in zip(["a1", "a2", "a5", "a6"], names)}, {},
                     [Row("a6", True, ())])
        ps = pairs_of(names)
        rec.rows = shortest_rows(sorted(rec.legend), {frozenset(("a6", k)) for k in ("a1", "a2", "a5")}, None)
        self.assertEqual([r.text() for r in rec.rows], ["a6 *"])

        def check(a: str, b: str) -> None:
            f = record.parse_edges_file(record.edges_file_text(
                {cid(a): "h" + a, cid(b): "h" + b}, [frozenset((cid(a), cid(b)))], []), APP)
            record.take(rec, f, ps)
        check("c6", "c1")
        self.assertEqual([r.text() for r in rec.rows], ["a6 * -a1"])
        check("c6", "c2")
        self.assertEqual([r.text() for r in rec.rows], ["a6: a5"])

    def test_split_pair_is_unchecked(self) -> None:
        # @scenario sequencer: A pair split from one pull request is unchecked
        prev = Record({"a1": (cid("x"), "h1"), "a2": (cid("y"), "h2"), "a5": (cid("z"), "h5")}, {}, [],
                      {"a1": 10, "a2": 10, "a5": 11})
        upd = record.update(prev, {cid("x"): "h1", cid("y"): "h2", cid("z"): "h5"}, pairs_of(["x", "y", "z"]),
                            {cid("x"): 10, cid("y"): 12, cid("z"): 11})
        self.assertEqual(upd.record.unchecked(), {frozenset(("a1", "a2"))})
        self.assertEqual(upd.record.prs, {"a1": 10, "a2": 12, "a5": 11})
        again = record.update(upd.record, {cid("x"): "h1", cid("y"): "h2", cid("z"): "h5"},
                              pairs_of(["x", "y", "z"]), {cid("x"): 10, cid("y"): 12, cid("z"): 11})
        self.assertEqual(again.record.unchecked(), {frozenset(("a1", "a2"))})

    def test_split_pull_request_through_publish(self) -> None:
        r = make_repo()
        order_issue(r, 40)
        both = {**change_files("x"), **change_files("y")}
        r.add_pull(10, files=both)
        r.add_pull(11, files=change_files("z"))
        o, _ = order_of(r)
        publish(r, edges=edges_file(o, [("x", "z"), ("y", "z")], []))
        _, text = order_of(r)
        self.assertNotIn("Build dependencies between", text)
        self.assertRegex(text, r"\n[0-9a-z]{2} adamstallard/shared-skills x [0-9a-f]{64} #10\n")
        y = change_files("y")
        r.pulls[10].files = [p for p in r.pulls[10].files if p not in y]
        for p in y:
            del r.heads["head10"][p]
        r.add_pull(12, files=y)
        _, text = order_of(r)
        self.assertIn("- #12 `y`: with #10", text)

    def test_merged_change_leaves(self) -> None:
        # @scenario sequencer: A merged change leaves the record
        prev = Record({"a1": (cid("x"), "h1"), "a2": (cid("y"), "h2"), "a5": (cid("z"), "h5")},
                      {("a2", "a1"): "calls claim_item()"}, [Row("a5", False, ("a2",))])
        upd = record.update(prev, {cid("x"): "h1", cid("z"): "h5"}, pairs_of(["x", "z"]))
        self.assertNotIn("a2", upd.record.legend)
        self.assertEqual(upd.record.edges, {})
        self.assertEqual(upd.record.rows, [])

    def test_unrelated_change_keeps_files_edges(self) -> None:
        # @scenario sequencer: An unrelated change keeps a file's edges
        # An edges file's edge between unchanged changes is taken though other changes moved.
        r = two_changes(77, 95)
        r.add_issue(120)
        o, _ = order_of(r)
        f = edges_file(o, [("a", "b"), ("a", "c95"), ("b", "c77")], [("b", "a", "calls claim()")])
        r.comments_of[120] = []
        r.heads["head95"]["openspec/changes/c95/tasks.md"] = "- [ ] revised\n"
        del r.pulls[77]
        publish(r, edges=f)
        o, text = order_of(r)
        self.assertIn("the model step found", " ".join(next(ln for ln in o.lines if ln.number == 90).segments))
        self.assertIn("- #95 `c95`: with every other change", text)


class EdgesFiles(unittest.TestCase):
    def test_edge_without_reason_refused(self) -> None:
        # @scenario sequencer: A model-step edge with no reason is refused
        text = json.dumps({"changes": [{"repository": APP, "name": "claim-retries", "hash": "h1"},
                                       {"repository": APP, "name": "add-claims-table", "hash": "h2"}],
                           "pairs": [[{"repository": APP, "name": "claim-retries"},
                                      {"repository": APP, "name": "add-claims-table"}]],
                           "code_edges": [{"after": {"repository": APP, "name": "claim-retries"},
                                           "before": {"repository": APP, "name": "add-claims-table"},
                                           "reason": " "}]})
        with self.assertRaises(record.Refused) as e:
            record.parse_edges_file(text, APP)
        self.assertIn("octo/app claim-retries after octo/app add-claims-table, has no reason", str(e.exception))
        r = two_changes()
        o, _ = order_of(r)
        bad = json.loads(edges_file(o, [("a", "b")], [("b", "a", "x")]))
        bad["code_edges"][0]["reason"] = ""
        code, out, _ = publish(r, edges=json.dumps(bad))
        self.assertEqual(code, 0)
        self.assertTrue(any("has no reason" in line for line in out))
        _, text = order_of(r)
        self.assertIn("Build dependencies between changes' code were not checked.", text)

    def test_wrong_repository_refused(self) -> None:
        # @scenario sequencer: An edges file naming a change without its repository is refused
        # @scenario sequencer: An edges file for another repository is refused
        # @scenario sequencer: An edges file whose pair names another repository is refused
        def ref(repo: str | None, name: str) -> dict[str, str]:
            return {"name": name} if repo is None else {"repository": repo, "name": name}
        for a_repo, b_repo, with_edge, want in [(None, None, True, "without its repository"),
                                                ("octo/lib", "octo/lib", True, "in another repository"),
                                                ("octo/lib", APP, False, "pair 1 names octo/lib claim-retries")]:
            changes = [{**ref(a_repo, "claim-retries"), "hash": "h1"}, {**ref(b_repo, "add-claims-table"), "hash": "h2"}]
            data = {"changes": [] if with_edge else changes,
                    "pairs": [[ref(a_repo, "claim-retries"), ref(b_repo, "add-claims-table")]] if not with_edge else [],
                    "code_edges": [{"after": ref(a_repo, "claim-retries"), "before": ref(b_repo, "add-claims-table"),
                                    "reason": "calls"}] if with_edge else []}
            with self.assertRaises(record.Refused) as e:
                record.parse_edges_file(json.dumps(data), APP)
            self.assertIn(want, str(e.exception))

    def test_split(self) -> None:
        names = [f"change-{i:03d}" for i in range(60)]
        hashes = {cid(n): "h" * 64 for n in names}
        ps = sorted(pairs_of(names), key=lambda p: sorted(p))
        text = record.edges_file_text(hashes, ps, [(cid(names[1]), cid(names[0]), "calls f()")])
        parts = record.split_edges_file(text, APP, 20000)
        self.assertGreater(len(parts), 1)
        got: set[frozenset[tuple[str, str]]] = set()
        for p in parts:
            self.assertLessEqual(len(p), 20000)
            f = record.parse_edges_file(p, APP)
            got |= set(f.pairs)
        self.assertEqual(got, set(ps))

    def test_split_at_exactly_the_limit(self) -> None:
        names = ["base", "one", "two"]
        ps = [frozenset((cid("base"), cid(n))) for n in names[1:]]
        whole = record.edges_file_text({cid(n): "h" for n in names}, ps, [])
        limit = record.dispatch_length(whole)
        spaced = json.dumps(json.loads(whole))
        # A file that fits is sent as it is; past the limit it is rebuilt, here without its spaces.
        self.assertEqual(record.split_edges_file(spaced, APP, record.dispatch_length(spaced)), [spaced])
        self.assertEqual(record.split_edges_file(spaced, APP, limit), [whole])


class PartlyChecked(unittest.TestCase):
    def test_partly_checked_order_names_unchecked(self) -> None:
        # @scenario sequencer: A partly checked order names the unchecked pairs
        from changes import Change
        from order import unchecked_lines
        spec = {"a0": (80, "c80"), "a1": (82, "c82"), "a2": (85, "c85"), "a3": (88, "c88"),
                "a5": (91, "claim-webhooks"), "a7": (101, "claim-export"), "a9": (104, "claim-import")}
        by_id = {cid(n): Change(APP, n, pr, "h") for pr, n in spec.values()}
        rec = Record({k: (cid(n), "h") for k, (_, n) in spec.items()}, {},
                     [Row("a5", True, ("a0",), "2026-11-29"), Row("a7", False, ("a2", "a3")),
                      Row("a9", True, ())])
        lines = unchecked_lines(rec, pairs_of([n for _, n in spec.values()]), by_id)
        self.assertEqual(lines, ["Build dependencies between these changes' code were not checked:",
                                 "- #91 `claim-webhooks`: with every other change but #80",
                                 "- #101 `claim-export`: with #85 and #88",
                                 "- #104 `claim-import`: with every other change"])


class TwoChangesInOnePull(unittest.TestCase):
    def test_all_but_row_names_the_change_when_a_pull_holds_two(self) -> None:
        from changes import Change
        from order import unchecked_lines
        spec = {"a0": (80, "c0"), "a1": (80, "c1"), "a2": (82, "c2"), "a3": (85, "c3"), "a5": (91, "x")}
        by_id = {cid(n): Change(APP, n, pr, "h") for pr, n in spec.values()}
        rec = Record({k: (cid(n), "h") for k, (_, n) in spec.items()}, {}, [Row("a5", True, ("a0",))])
        pairs = {p for p in pairs_of([n for _, n in spec.values()]) if cid("x") in p
                 and not p == frozenset((cid("x"), cid("c0")))} | {frozenset((cid("c0"), cid("x")))}
        lines = unchecked_lines(rec, pairs, by_id)
        self.assertEqual(lines[1], "- #91 `x`: with every other change but #80 `c0`")


class Determinism(unittest.TestCase):
    def test_two_runs_byte_identical(self) -> None:
        def run() -> str:
            r = make_repo()
            order_issue(r, 40)
            for n in (82, 85, 90):
                r.add_pull(n, f"Depends on #{n + 3}" if n != 90 else "",
                           files=change_files(f"c{n}", added=(f"R{n}",), tasks=f"R{n + 3} `f()`"))
            ctx = sequencer.gather(r, FakeCli(), strict=False, now="2026-11-24 10:00")
            o = compute(ctx.inputs)
            return render.issue_text(o, [], {}) + "".join(render.block_text(o, ln.number, "u") for ln in o.lines)
        self.assertEqual(run(), run())


if __name__ == "__main__":
    unittest.main()
