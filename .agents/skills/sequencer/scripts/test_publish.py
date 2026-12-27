"""Tests for publish: the order's issue, each item's block, reviewers, the
labels and the workflow dispatch, on a repository in memory."""

import io
import json
import os
import re
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import record
import render
import sequencer
from data import Comment, ReadRefused, Run
from fake_github import FakeRepo, FakeCli, FileValue, at, bot, change_files, person, requested, review
from seq_test_support import (no_sleep, body_of, issue_line, line, make_repo, order_issue, order_of, publish,
                              text_of, with_workflow)

HERE = Path(__file__).resolve().parent


def run_main(r: FakeRepo, *argv: str) -> tuple[int, str, str]:
    stdout, err = io.StringIO(), io.StringIO()
    with redirect_stdout(stdout), redirect_stderr(err), mock.patch.object(sequencer, "sleep", no_sleep):
        code = sequencer.main(list(argv), repo=r, cli=FakeCli())
    return code, stdout.getvalue(), err.getvalue()


class OneIssue(unittest.TestCase):
    def test_first_publish_creates_issue(self) -> None:
        # @scenario sequencer: The first publish creates the order's issue
        # @scenario sequencer: The order is never posted as a comment
        r = make_repo(me=person("li"))
        r.add_pull(5)
        code, out, _ = publish(r)
        self.assertTrue(any("Opened the order's issue" in o for o in out))
        self.assertEqual(code, 0)
        n = r.created[0]
        self.assertIn("sequencer", r.issues[n].labels)
        self.assertIn("- 1\\. #5", r.issues[n].body)
        self.assertFalse([c for c in r.calls if "comment" in c and "comments" not in c])

    def test_two_order_issues(self) -> None:
        # @scenario sequencer: Two order issues stop the publish
        r = make_repo(me=person("li"))
        order_issue(r, 40)
        order_issue(r, 41)
        code, _, err = publish(r)
        self.assertEqual(code, 1)
        self.assertEqual(r.edits, [])
        self.assertIn("#40, #41", err)

    def test_order_issue_from_non_writer(self) -> None:
        # @scenario sequencer: An order issue opened without write access is refused
        r = make_repo(me=person("li"))
        order_issue(r, 40, author="zed")
        r.issues[40].body = "<!-- sequencer:begin -->\n# Order\n```\nlegend:\n```\n<!-- sequencer:end -->"
        code, _, err = publish(r)
        self.assertEqual(code, 1)
        self.assertEqual(r.edits, [])
        self.assertNotIn("comments 40", r.calls)
        self.assertIn("#40 was opened by zed, who is not a writer", err)

    def test_writer_with_no_open_item_creates_issue(self) -> None:
        r = make_repo(me=person("ana"))
        r.add_pull(5)
        code, _, err = publish(r)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(len(r.created), 1)

    def test_no_issue_created_for_non_writer(self) -> None:
        # @scenario sequencer: No order issue is created that would be refused
        r = make_repo(me=person("zed"))
        r.add_pull(5)
        code, _, err = publish(r)
        self.assertEqual(code, 1)
        self.assertEqual(r.created, [])
        self.assertIn("a writer must open it", err)


class Pinned(unittest.TestCase):
    def test_other_labelled_issue_ignored(self) -> None:
        # @scenario sequencer: A labelled issue another workflow opened is ignored
        # Any labelled issue but the one the workflow pins.
        r = with_workflow(make_repo(), 200)
        r.add_issue(210, "<!-- sequencer:begin -->\n# Order\n- 1\\. #5 — in a cycle with #6, ordered by age since "
                    "2026-11-01 00:00 UTC\n<!-- sequencer:end -->", author=bot("github-actions"), labels=("sequencer",))
        r.add_pull(5)
        code, _, _ = publish(r, env={"SEQUENCER_WORKFLOW_RUN": "1"})
        self.assertEqual(code, 0)
        self.assertIn("Issues labelled `sequencer` and ignored: #210.", r.issues[200].body)
        self.assertNotIn("comments 210", r.calls)
        self.assertEqual(r.edited(210), [])

    def test_order_names_the_ignored_issue(self) -> None:
        r = with_workflow(make_repo(), 200)
        r.add_issue(210, labels=("sequencer",))
        r.add_pull(5)
        code, out, _ = run_main(r, "order")
        self.assertEqual(code, 0)
        self.assertIn("Issues labelled `sequencer` and ignored: #210.", out.split("\n"))

    def test_closed_or_missing_pin(self) -> None:
        # @scenario sequencer: A closed pinned issue publishes nothing
        # @scenario sequencer: A workflow with no pinned issue publishes nothing
        r = with_workflow(make_repo(), 200)
        r.closed[200] = r.issues.pop(200)
        r.closed[200].open = False
        r.add_issue(210, labels=("sequencer",))
        r2 = make_repo()
        r2.default_files[sequencer.WORKFLOW] = "name: sequencer\nenv:\n  OTHER: 1\n"
        for repo in (r, r2):
            code, _, err = publish(repo, env={"SEQUENCER_WORKFLOW_RUN": "1"})
            self.assertEqual(code, 1)
            self.assertEqual(repo.edits, [])
            self.assertIn("run `setup-ci --force`", err)
        self.assertNotIn("comments 210", r.calls)


class AppSession(unittest.TestCase):
    def test_untrusted_app_told(self) -> None:
        # @scenario sequencer: A session's untrusted App is told to run setup-ci
        r = make_repo(me=bot("octo-agent"))
        order_issue(r, 40)
        r.add_pull(5)
        _, out, _ = publish(r)
        msg = " ".join(out)
        self.assertIn("`octo-agent` is not trusted", msg)
        self.assertIn("set no edges or ties, and it cannot create the order's issue", msg)
        self.assertIn("A person with write access should run `setup-ci`", msg)


class Markers(unittest.TestCase):
    def test_broken_markers(self) -> None:
        # @scenario sequencer: An order issue with broken markers stops the run
        r = make_repo()
        order_issue(r, 40)
        r.issues[40].body = "<!-- sequencer:begin -->\n<!-- sequencer:begin -->\n<!-- sequencer:end -->"
        r.add_pull(5)
        code, _, err = publish(r)
        self.assertEqual(code, 1)
        self.assertEqual(r.edits, [])
        self.assertIn("markers do not match", err)

    def test_labelled_issue_gets_order_below_text(self) -> None:
        # @scenario sequencer: A labelled issue gets the order below its text
        # @scenario sequencer: The order is never read as a decision
        # The order goes below the issue's own text, under its `# Order` heading.
        r = make_repo()
        order_issue(r, 120)
        r.issues[120].body = "Sequencer order"
        r.add_pull(5)
        publish(r)
        self.assertTrue(r.issues[120].body.startswith("Sequencer order\n<!-- sequencer:begin -->\n# Order\n"))

    def test_order_above_prose_footer(self) -> None:
        # @scenario sequencer: The order goes above a prose footer
        r = make_repo()
        order_issue(r, 120)
        r.issues[120].body = "Sequencer order\n\nprose ✓ 3f2a91"
        r.add_pull(5)
        publish(r)
        lines = r.issues[120].body.split("\n")
        self.assertEqual(lines[-1], "prose ✓ 3f2a91")
        self.assertEqual(lines[-2], render.END)


class Blocks(unittest.TestCase):
    def test_block_heading(self) -> None:
        # @scenario sequencer: A block in an issue with no heading is not read as a decision
        # Its `# Sequencer` heading sets it apart from the issue author's text.
        r = make_repo()
        order_issue(r, 40)
        r.add_issue(43, "One paragraph about claims.")
        r.add_pull(50, "Closes #43")
        publish(r)
        body = r.issues[43].body
        self.assertIn(f"{render.BEGIN}\n# Sequencer\n", body)

    def test_inert_reason(self) -> None:
        # @scenario sequencer: A mention in a model's reason does not notify
        # @scenario sequencer: Backticks and line breaks stay inside the code
        from order import Edge, phrase
        e = Edge(90, 82, "code", "calls claim() @maya see https://example.com")
        self.assertEqual(phrase(e, None), "the model step found: `calls claim() @maya see https://example.com`")
        self.assertEqual(phrase(Edge(90, 82, "code", "x`\n@maya`"), None), "the model step found: `` x` @maya` ``")

    def test_block_names_waits_not_place(self) -> None:
        # @scenario sequencer: A pull request's block names its waits, not its place
        r = make_repo()
        order_issue(r, 40)
        for n in (1, 2, 3, 82):
            r.add_pull(n)
        r.add_pull(90, "Depends on #82")
        publish(r)
        self.assertEqual(issue_line(r, 90), "after #82 · tied to no issue")
        self.assertIn("- 5\\. #90 —", r.issues[40].body)
        self.assertEqual(render.inner(r.pulls[90].body), "\n".join([
            "# Sequencer", "", "Listed in the [order](https://github.com/adamstallard/shared-skills/issues/40).", "",
            "- after #82: depends on it"]))

    def test_item_that_only_moves_is_not_edited(self) -> None:
        # @scenario sequencer: A body is not edited when its item only moves
        r = make_repo()
        order_issue(r, 40)
        for n in (77, 78, 79, 82):
            r.add_pull(n)
        r.add_pull(90, "Depends on #82")
        publish(r)
        self.assertIn("- 5\\. #90 —", r.issues[40].body)
        r.edits.clear()
        r.closed[77] = r.pulls.pop(77)
        publish(r)
        self.assertIn("- 4\\. #90 —", r.issues[40].body)
        self.assertEqual(sorted({n for n, _ in r.edits}), [40, 77])

    def test_body_not_edited_when_the_items_it_waits_on_swap(self) -> None:
        # @scenario sequencer: An item's body is not edited when two items it waits on swap places
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(81)
        r.add_pull(82)
        r.add_pull(90, "Depends on #81\nDepends on #82")
        publish(r)
        self.assertLess(r.issues[40].body.index("#81 —"), r.issues[40].body.index("#82 —"))
        block = r.pulls[90].body
        self.assertLess(block.index("after #81: depends on it"), block.index("after #82: depends on it"))
        r.edits.clear()
        r.pulls[81].body = "Depends on #82\n" + r.pulls[81].body
        publish(r)
        self.assertLess(r.issues[40].body.index("#82 —"), r.issues[40].body.index("#81 —"))
        self.assertEqual(sorted({n for n, _ in r.edits}), [40, 81])
        self.assertEqual(r.pulls[90].body, block)
        self.assertIn("- 3\\. #90 — after #81: depends on it · after #82: depends on it", run_main(r, "order")[1])

    def test_body_not_edited_when_two_other_members_of_its_cycle_swap(self) -> None:
        # @scenario sequencer: A member's body is not edited when two other members of its cycle swap places
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82, "Depends on #85\nDepends on #88")
        r.add_pull(85, "Depends on #82")
        r.add_pull(88, "Depends on #82")
        publish(r)
        self.assertEqual(re.findall(r"^- 1\\\. #([0-9]+)", r.issues[40].body, re.M), ["82", "85", "88"])
        body = r.pulls[82].body
        self.assertIn("- in a cycle with #85 and #88, ordered by fewest broken rules since ", body)
        r.edits.clear()
        r.pulls[85].body = "Depends on #88\n" + r.pulls[85].body
        publish(r)
        self.assertEqual(re.findall(r"^- 1\\\. #([0-9]+)", r.issues[40].body, re.M), ["82", "88", "85"])
        self.assertEqual(sorted({n for n, _ in r.edits}), [40, 85])
        self.assertEqual(r.pulls[82].body, body)
        self.assertTrue(issue_line(r, 82).startswith("in a cycle with #85 and #88, ordered by "))

    def test_joining_at_end(self) -> None:
        r = make_repo()
        order_issue(r, 40)
        for n in range(1, 13):
            r.add_pull(n)
        publish(r)
        r.edits.clear()
        r.add_pull(120)
        publish(r)
        self.assertEqual(sorted({n for n, _ in r.edits}), [40, 120])
        self.assertIn("- 13\\. #120", r.issues[40].body)
        self.assertNotIn("13", r.pulls[120].body)

    def test_text_around_block_untouched(self) -> None:
        # @scenario sequencer: A person's text around a block is untouched
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82)
        r.add_pull(90, "Before.\n\n<!-- sequencer:begin -->\nold\n<!-- sequencer:end -->\n\nAfter.")
        r.add_pull(91, "Depends on #82")
        r.pulls[90].body = r.pulls[90].body.replace("Before.", "Before.\nDepends on #91")
        publish(r)
        body = r.pulls[90].body
        self.assertTrue(body.startswith("Before.\nDepends on #91\n\n<!-- sequencer:begin -->\n# Sequencer"))
        self.assertTrue(body.endswith("<!-- sequencer:end -->\n\nAfter."))

    def test_new_block_above_footer_or_at_end(self) -> None:
        # @scenario sequencer: A new block goes above a prose footer
        # @scenario sequencer: A new block goes at the end of a body with no prose footer
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(90, "Text.\n\nprose ✓ 3f2a91")
        r.add_pull(91, "Text of a person.")
        publish(r)
        self.assertEqual(r.pulls[90].body.split("\n")[-1], "prose ✓ 3f2a91")
        self.assertTrue(r.pulls[91].body.startswith("Text of a person.\n<!-- sequencer:begin -->"))
        self.assertTrue(r.pulls[91].body.rstrip().endswith(render.END))

    def test_edit_during_run_kept(self) -> None:
        # @scenario sequencer: An edit made during a run is kept
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(90, "Old text.")
        r.on_body_read[90] = "New text a person wrote."
        publish(r)
        self.assertTrue(r.pulls[90].body.startswith("New text a person wrote.\n<!-- sequencer:begin -->"))

    def test_unchanged_order_edits_nothing(self) -> None:
        # @scenario sequencer: An unchanged order edits nothing
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82, files=change_files("a"))
        r.add_pull(90, "Depends on #82", files=change_files("b"))
        r.add_issue(43)
        r.add_pull(91, "Closes #43")
        with mock.patch.object(sequencer, "utc_now", lambda: sequencer.datetime(2026, 11, 24, 10, 0, tzinfo=sequencer.timezone.utc)):
            publish(r)
        r.edits.clear()
        with mock.patch.object(sequencer, "utc_now", lambda: sequencer.datetime(2026, 11, 25, 4, 17, tzinfo=sequencer.timezone.utc)):
            publish(r)
        self.assertEqual(r.edits, [])

    def test_unchanged_reported_pair_edits_nothing(self) -> None:
        # @scenario sequencer: An unchanged order edits nothing
        # #82 and #90, which modify one requirement, are in a cycle. The second
        # publish must read the cycle's `since` time back from the members' lines,
        # and #90's line also names #82 as sharing a requirement with it.
        shared: dict[str, FileValue] = {"src/a.py": "x"}
        title = "Retries ` · back off, ordered by age"
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82, "Depends on #85", files={**shared, **change_files("a", modified=(title,))})
        r.add_pull(85, "Depends on #90")
        r.add_pull(90, "Depends on #91", files={**shared, **change_files("b", modified=(title,))})
        r.add_pull(91, "Depends on #82")
        for minute, edits in ((datetime(2026, 11, 24, 10, 0, tzinfo=timezone.utc), True),
                              (datetime(2026, 11, 25, 4, 17, tzinfo=timezone.utc), False)):
            r.edits.clear()
            with mock.patch.object(sequencer, "utc_now", lambda minute=minute: minute):
                self.assertEqual(publish(r)[0], 0)
            self.assertEqual(bool(r.edits), edits)
        for n in (40, 82, 90):
            self.assertEqual(body_of(r, n).count("this and #82 both change"), {40: 0, 82: 0, 90: 1}[n], n)
            self.assertIn("since 2026-11-24 10:00 UTC", body_of(r, n))
        self.assertEqual(body_of(r, 40).count("shares a requirement with #82"), 1)

    def test_merged_pull_requests_block_removed(self) -> None:
        # @scenario sequencer: A merged pull request's block is removed
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82, "Mine.")
        r.add_pull(83)
        publish(r)
        self.assertIn(render.BEGIN, r.pulls[82].body)
        r.closed[82] = r.pulls.pop(82)
        publish(r)
        self.assertEqual(body_of(r, 82), "Mine.")
        self.assertNotIn("#82", r.issues[40].body.split("Record of")[0])

    def test_order_issue_not_editable(self) -> None:
        # @scenario sequencer: A read-only token publishes nothing
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82)
        r.refuse_edits = {40, 82}
        code, _, err = publish(r)
        self.assertEqual(code, 1)
        self.assertEqual(r.edits, [])
        self.assertIn("the order's issue #40 could not be edited", err)

    def test_item_edit_refused(self) -> None:
        # @scenario sequencer: A body the token cannot edit is reported
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82)
        r.add_pull(95)
        r.refuse_edits = {95}
        publish(r)
        self.assertIn("- 2\\. #95", r.issues[40].body)
        self.assertIn("No block:\n- #95: the edit was refused", r.issues[40].body)
        r.edits.clear()
        publish(r)
        self.assertEqual(r.edits, [])

    def test_item_whose_body_cannot_be_read_is_named(self) -> None:
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(50)
        r.add_pull(51)
        real = r.body

        def body(n: int) -> str:
            if n == 50 and r.edits:
                raise ReadRefused("#50's body")
            return real(n)
        r.body = body  # type: ignore[method-assign]
        code, _, _ = publish(r)
        self.assertEqual(code, 0)
        self.assertIn(render.BEGIN, r.pulls[51].body)
        self.assertIn("- #50: its body could not be read", r.issues[40].body)

    def test_body_that_stays_unreadable_edits_nothing_next_run(self) -> None:
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(50, "Depends on #51")
        r.add_pull(51)
        publish(r)
        real = r.body

        def body(n: int) -> str:
            if n == 51:
                raise ReadRefused("#51's body")
            return real(n)
        r.body = body  # type: ignore[method-assign]
        publish(r)
        r.edits.clear()
        publish(r)
        self.assertEqual(r.edits, [])

    def test_fenced_markers_are_no_markers(self) -> None:
        # @scenario sequencer: A marker quoted in a code fence is no marker
        example = (f"The sequencer writes a block like this:\n\n```\n{render.BEGIN}\n# Sequencer\n\n"
                   f"3rd in the order.\n{render.END}\n```\n\nThat is all.")
        r = make_repo()
        order_issue(r, 40)
        r.add_issue(55, example, author=person("maya"))
        r.add_pull(91, example)
        publish(r)
        self.assertEqual(r.issues[55].body, example)
        self.assertEqual(r.edited(55), [])
        self.assertTrue(r.pulls[91].body.startswith(example + "\n" + render.BEGIN + "\n# Sequencer\n"))
        self.assertTrue(r.pulls[91].body.endswith(render.END))

    def test_body_ending_inside_a_fence_gets_no_block(self) -> None:
        # @scenario sequencer: A body ending inside a code fence is left as it is
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(91, "Text\n```\nunclosed")
        publish(r)
        self.assertEqual(r.pulls[91].body, "Text\n```\nunclosed")
        self.assertIn("- #91: its body ends inside a code fence", r.issues[40].body)
        r.edits.clear()
        publish(r)
        self.assertEqual(r.edits, [])

    def test_crlf_markers_replaced(self) -> None:
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(91, f"Text\r\n{render.BEGIN}\r\nold\r\n{render.END}\r\n")
        publish(r)
        body = r.pulls[91].body
        self.assertEqual(body.count(render.BEGIN), 1)
        self.assertNotIn("old", body)
        self.assertTrue(body.startswith("Text\r\n" + render.BEGIN))

    def test_order_issue_ending_inside_a_fence_is_refused(self) -> None:
        # @scenario sequencer: An order issue ending inside a code fence stops the run
        r = make_repo()
        r.add_issue(40, "Sequencer order\n```\nunclosed", author=person("li"), labels=("sequencer",), created=0)
        r.add_pull(82)
        for _ in range(2):
            code, _, err = publish(r)
            self.assertEqual(code, 1)
            self.assertIn("ends inside a code fence", err)
            self.assertEqual(r.issues[40].body, "Sequencer order\n```\nunclosed")
            self.assertEqual(r.edits, [])

    def test_fence_opened_above_order_is_refused(self) -> None:
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82)
        publish(r)
        fenced = "Notes:\n```\n" + r.issues[40].body
        r.issues[40].body = fenced
        r.edits.clear()
        code, _, err = publish(r)
        self.assertEqual(code, 1)
        self.assertIn("ends inside a code fence", err)
        self.assertEqual(r.issues[40].body, fenced)
        self.assertEqual(r.edits, [])

    def test_order_issue_markers_broken_during_the_run(self) -> None:
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82)
        r.add_pull(83)
        r.refuse_edits = {83}
        real_body = r.body

        def body(n: int) -> str:
            # Someone deletes the order's issue's end marker once #82's
            # block is edited.
            if n == 40 and any(e[0] == 82 for e in r.edits):
                r.issues[40].body = r.issues[40].body.replace(render.END, "")
            return real_body(n)

        with mock.patch.object(r, "body", body):
            code, out, _ = publish(r)
        self.assertEqual(code, 0)
        self.assertIn("Could not name the items with no block in the order's issue: its markers do not match.", out)
        self.assertIn("#83 has no block: the edit was refused.", out)

    def test_unmatched_markers_left_alone(self) -> None:
        # @scenario sequencer: A body with an unmatched marker is left as it is
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(91, "Text\n<!-- sequencer:begin -->\n# Sequencer\n")
        before = r.pulls[91].body
        publish(r)
        self.assertEqual(r.pulls[91].body, before)
        self.assertIn("- #91: its markers are unmatched", r.issues[40].body)
        r.edits.clear()
        publish(r)
        self.assertEqual(r.edits, [])


R = "Retries back off"
TIED = "Part of octo/lib#7"     # a tie to another repository's issue: it changes no place and keeps `tied to no issue` off the line


def at_minute(day: int, hour: int) -> datetime:
    return datetime(2026, 11, day, hour, 0, tzinfo=timezone.utc)


class Lines(unittest.TestCase):
    """An item's line in the order's issue, compared with its block and with what `order` prints."""

    def test_line_names_waits_by_number(self) -> None:
        # @scenario sequencer: A line names what its item waits on, without the reasons
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(30, files={"src/claims.py": "1"})
        r.add_pull(81)
        r.add_pull(82)
        r.add_pull(90, f"Depends on #82\nDepends on #81\n{TIED}", files={"src/claims.py": "2"})
        publish(r)
        self.assertEqual(issue_line(r, 90), "after #81, #82 · merges after #30")
        text = render.inner(r.issues[40].body) or ""
        self.assertNotIn("depends on it", text)
        self.assertNotIn("src/claims.py", text)
        block = r.pulls[90].body
        for entry in ("- after #81: depends on it", "- after #82: depends on it",
                      "- merges after #30: both change `src/claims.py`; once #30 merges, merge `main` into this one"):
            self.assertIn(entry, block)

    def test_cycle_member_names_no_member_it_is_before(self) -> None:
        # @scenario sequencer: A cycle's member does not name a member it is placed before
        # #82's line still names #85 in its cycle mark; it has no `before #85` entry.
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82, f"Depends on #85\n{TIED}")
        r.add_pull(85, f"Depends on #82\n{TIED}")
        with mock.patch.object(sequencer, "utc_now", lambda: at_minute(24, 9)):
            publish(r)
        mark = "ordered by fewest broken rules since 2026-11-24 09:00 UTC"
        self.assertEqual(issue_line(r, 82), f"in a cycle with #85, {mark}")
        self.assertEqual(issue_line(r, 85), f"in a cycle with #82, {mark} · after #82")
        self.assertIn("- before #85, though it depends on #85", r.pulls[82].body)

    def test_issue_line_names_closing_pull_request(self) -> None:
        # @scenario sequencer: An issue's line names the pull request that closes it
        r = make_repo()
        order_issue(r, 40)
        r.add_issue(43)
        r.add_pull(50, "Closes #43")
        publish(r)
        self.assertEqual(issue_line(r, 43), "closed by #50")
        self.assertIn("- closed by #50", r.issues[43].body)

    def test_line_of_item_with_no_block_holds_no_reason(self) -> None:
        # @scenario sequencer: The line of an item with no block holds no reason either
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82, TIED)
        r.add_pull(95, f"Depends on #82\n{TIED}")
        r.refuse_edits = {95}
        for _ in range(2):      # the second publish reads #95 back from `No block:`
            publish(r)
            self.assertIn("No block:\n- #95: the edit was refused", r.issues[40].body)
            self.assertEqual(issue_line(r, 95), "after #82")
        self.assertNotIn("depends on it", r.pulls[95].body)
        self.assertIn("- 2\\. #95 — after #82: depends on it", run_main(r, "order")[1].split("\n"))

    def test_line_of_item_with_unmatched_markers_holds_no_reason(self) -> None:
        # The run finds unmatched markers before its first edit of the order's issue, so that edit already
        # names #91 under `No block:`. It finds a refused edit only afterwards.
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82, TIED)
        r.add_pull(91, f"Depends on #82\n{TIED}\n{render.BEGIN}")
        publish(r)
        self.assertIn("No block:\n- #91: its markers are unmatched", r.issues[40].body)
        self.assertEqual(issue_line(r, 91), "after #82")

    def test_order_prints_reasons(self) -> None:
        # @scenario sequencer: order prints the reasons the order's issue leaves out
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82, TIED)
        r.add_pull(90, f"Depends on #82\n{TIED}")
        publish(r)
        self.assertIn("- after #82: depends on it", r.pulls[90].body)
        self.assertEqual(issue_line(r, 90), "after #82")
        full = "- 2\\. #90 — after #82: depends on it"
        code, out, _ = run_main(r, "order")
        self.assertEqual(code, 0)
        self.assertIn(full, out.split("\n"))
        self.assertEqual(out.split("\n")[:2], ["# Order", ""])
        data = json.loads(run_main(r, "order", "--json")[1])
        self.assertEqual(next(i for i in data["items"] if i["number"] == 90)["line"], ["after #82: depends on it"])
        self.assertIn(full, data["text"].split("\n"))

    def reported(self) -> FakeRepo:
        """#90 and #82 both modify one requirement; #90 comes after #81 and merges after #30, which changes the same file."""
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(30, TIED, files={"src/claims.py": "1"})
        r.add_pull(81, TIED)
        r.add_pull(82, TIED, files=change_files("a", modified=(R,)))
        r.add_pull(90, f"Depends on #81\n{TIED}", files={"src/claims.py": "2", **change_files("b", modified=(R,))})
        return r

    def test_line_names_other_pull_request_of_pair(self) -> None:
        # @scenario sequencer: A line names the other pull request of a reported pair
        r = self.reported()
        publish(r)
        self.assertIn(f"- this and #82 both change the requirement `{R}`; whichever is archived second needs a "
                      "`Builds on:` line naming the other", r.pulls[90].body)
        self.assertEqual(issue_line(r, 90), "after #81 · merges after #30 · shares a requirement with #82")
        lines = (render.inner(r.issues[40].body) or "").split("Record of checked pairs:")[0]
        self.assertNotIn(R, lines)
        self.assertNotIn("Builds on:", lines)
        self.assertEqual(issue_line(r, 82), "")

    def test_one_short_entry_names_every_pull_request(self) -> None:
        # @scenario sequencer: One entry on the line names every such pull request
        # Such a pull request is one that shares a requirement with the line's item.
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82, TIED, files=change_files("a", modified=(R, "Claims expire")))
        r.add_pull(90, TIED, files=change_files("b", modified=("Leases renew",)))
        r.add_pull(95, TIED, files=change_files("c", modified=(R, "Claims expire", "Leases renew")))
        publish(r)
        block = r.pulls[95].body
        self.assertIn(f"- this and #82 both change the requirements `Claims expire` and `{R}`;", block)
        self.assertIn("- this and #90 both change the requirement `Leases renew`;", block)
        self.assertEqual(issue_line(r, 95), "shares a requirement with #82, #90")

    def test_cycle_time_read_from_line_with_reasons(self) -> None:
        # @scenario sequencer: A cycle keeps its time when a member's line holds reasons
        # The requirement's title holds the words and the separator the script looks for when it reads a cycle's mark.
        title = "Retries ` · back off, ordered by age since 2026-01-01 00:00 UTC"
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82, f"Depends on #85\n{TIED}", files=change_files("a", modified=(title,)))
        r.add_pull(85, f"Depends on #82\n{TIED}", files=change_files("b", modified=(title,)))
        with mock.patch.object(sequencer, "utc_now", lambda: at_minute(24, 9)):
            publish(r)
        # Rewrite the order's issue as an earlier version of the script published it, with each
        # member's reasons on its line, which is the line the `order` command prints.
        printed = order_of(r)[1].split("\n")
        r.issues[40].body = "\n".join(
            next((p for p in printed if p.startswith(ln.split(" — ")[0] + " — ")), ln) if " — " in ln else ln
            for ln in r.issues[40].body.split("\n"))
        mark = "ordered by fewest broken rules since 2026-11-24 09:00 UTC"
        self.assertEqual(issue_line(r, 82), f"in a cycle with #85, {mark} · before #85, though it depends on #85")
        self.assertTrue(issue_line(r, 85).startswith(f"in a cycle with #82, {mark} · after #82: depends on it · "
                                                     "this and #82 both change the requirement"))
        with mock.patch.object(sequencer, "utc_now", lambda: at_minute(25, 10)):
            publish(r)
        self.assertEqual(issue_line(r, 82), f"in a cycle with #85, {mark}")
        self.assertEqual(issue_line(r, 85), f"in a cycle with #82, {mark} · after #82 · shares a requirement with #82")


class Place(unittest.TestCase):
    def test_block_above_lone_footer(self) -> None:
        self.assertEqual(render.place("prose ✓ 3f2a91", "x"),
                         f"{render.BEGIN}\nx\n{render.END}\nprose ✓ 3f2a91")

    def test_add_then_remove_restores_body(self) -> None:
        for body in ("text", "text\n", "text\n\n\n", "", "prose ✓ 3f2a91", "Summary\nprose ✓ x",
                     "Summary\n\nprose ✓ x\n", "a\n\nb"):
            self.assertEqual(render.place(render.place(body, "# Sequencer\n\n1st"), None), body, repr(body))

    def test_removal_keeps_text_around(self) -> None:
        block = f"{render.BEGIN}\nx\n{render.END}"
        self.assertEqual(render.place(f"Text\n\n{block}\nMore", None), "Text\n\nMore")
        self.assertEqual(render.place(f"Text\n{block}", None), "Text")
        self.assertEqual(render.place(f"Text\n\n{block}\n\nMore", None), "Text\n\n\nMore")
        self.assertEqual(render.place(f"Text\n{block}\nMore", None), "Text\nMore")
        self.assertEqual(render.place(f"Text\n{block}\n", None), "Text\n")

    def test_inline_code_pads_edge_backticks_and_blank(self) -> None:
        from textrules import inline_code
        self.assertEqual(inline_code("`a"), "`` `a ``")
        self.assertEqual(inline_code("a`"), "`` a` ``")
        self.assertEqual(inline_code(""), "`  `")


class Crlf(unittest.TestCase):
    def test_previous_reads_crlf_text(self) -> None:
        text = "\r\n".join(["# Order", "", render.PERMISSIONS, render.RELATIONS, "", "- 1\\. #50",
                              "- 2\\. #51 — after #50: depends on it", "", "No block:",
                              "- #52: the edit was refused", ""])
        record_text = "\r\n".join(["Record of checked pairs:", "```", "legend:", "00 o/r a h0", "01 o/r b h1",
                                     "code edges:", "01>00 calls a()", "unchecked:", "```"])
        prev = render.previous(text + "\r\n" + record_text)
        self.assertEqual(set(prev.record.legend), {"00", "01"})
        self.assertEqual(prev.record.edges, {("01", "00"): "calls a()"})
        self.assertEqual(prev.items, {50, 51})
        self.assertEqual(prev.statements, {render.PERMISSIONS, render.RELATIONS})
        self.assertEqual(prev.refused_blocks, {52: "the edit was refused"})

    def test_out_of_date_line_below_crlf_heading(self) -> None:
        got = render.mark_out_of_date("# Order\r\n\r\n- 1\\. #5\r\n")
        self.assertTrue(got.startswith("# Order\r\n" + render.OUT_OF_DATE), got)


class Full(unittest.TestCase):
    def setUp(self) -> None:
        self.r = make_repo()
        order_issue(self.r, 40)
        self.r.add_pull(82, files=change_files("a"))
        self.r.add_pull(90, files=change_files("b"))
        self.r.issues[40].labels.append(sequencer.CHECK_LABEL)

    def test_full_keeps_last_order(self) -> None:
        # @scenario sequencer: Too many open items leave the last order marked out of date
        publish(self.r, mode="igor")
        last = self.r.issues[40].body
        self.r.edits.clear()
        for n in range(100, 110):
            self.r.add_pull(n)
        with mock.patch.object(render, "LIMIT", len(last) + 20):
            publish(self.r, mode="igor")
        body = self.r.issues[40].body
        self.assertEqual(body, last.replace("# Order\n", f"# Order\n{render.OUT_OF_DATE}\n", 1))
        self.assertEqual([n for n, _ in self.r.edits], [40])
        self.assertIn((40, sequencer.CHECK_LABEL), self.r.labels_removed)

    def test_naming_items_with_no_block_respects_the_limit(self) -> None:
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82)
        r.add_pull(95)
        r.refuse_edits = {95}
        with mock.patch.object(render, "LIMIT", 10 ** 6):
            publish(r)
        first = r.issues[40].body.replace("\n\nNo block:\n- #95: the edit was refused", "")
        # @scenario sequencer: Naming an item with no block would make the order's issue full
        r2 = make_repo()
        order_issue(r2, 40)
        r2.add_pull(82)
        r2.add_pull(95)
        r2.refuse_edits = {95}
        limit = len(first) + len(render.OUT_OF_DATE) + 1
        with mock.patch.object(render, "LIMIT", limit):
            _, out, _ = publish(r2)
            body = r2.issues[40].body
            self.assertEqual(body, first)
            self.assertIn("Edited #82's block.", out)
            self.assertIn("#95 has no block: the edit was refused.", out)
            self.assertTrue(any(o.startswith("Could not name the items with no block in the order's issue: it would "
                                             "pass GitHub's") for o in out))
            self.assertFalse(any("is full" in o for o in out))
            for _ in range(2):
                r2.edits.clear()
                publish(r2)
                self.assertEqual(r2.edits, [])
                self.assertEqual(r2.issues[40].body, first)

    def test_items_with_no_block_are_named_when_the_out_of_date_line_just_fits(self) -> None:
        def refused() -> FakeRepo:
            r = make_repo()
            order_issue(r, 40)
            r.add_pull(82)
            r.add_pull(95)
            r.refuse_edits = {95}
            return r
        r = refused()
        publish(r)
        named = r.issues[40].body
        self.assertIn("No block:\n- #95: the edit was refused", named)
        r = refused()
        with mock.patch.object(render, "LIMIT", len(named) + len(render.OUT_OF_DATE) + 1):
            publish(r)
        self.assertEqual(r.issues[40].body, named)

    def test_full_with_no_order(self) -> None:
        # @scenario sequencer: A full order's issue with no order publishes nothing
        self.r.issues[40].body = f"{render.BEGIN}\n# Order\n{render.END}\n"
        with mock.patch.object(render, "LIMIT", 100):
            code, out, _ = publish(self.r, mode="igor")
        self.assertEqual(code, 0)
        self.assertEqual(self.r.edits, [])
        self.assertIn((40, sequencer.CHECK_LABEL), self.r.labels_removed)
        self.assertTrue(any("is full" in o for o in out))


class Fallbacks(unittest.TestCase):
    STATEMENT = render.PERMISSIONS

    def test_session_counts_as_workflow_did(self) -> None:
        # @scenario sequencer: A session counts writers as the workflow did
        r = with_workflow(make_repo(), 200)
        r.issues[200].body = f"{render.BEGIN}\n# Order\n\n{self.STATEMENT}\n{render.END}"
        r.add_issue(9)
        r.add_pull(82, "Depends on #9", author=person("bo", "COLLABORATOR"))
        o, text = order_of(r)
        self.assertIn("after #9", text_of(o, 82))
        self.assertIn(self.STATEMENT, text)
        self.assertFalse([c for c in r.calls if c.startswith("permission")])

    def test_session_without_statements_uses_own_token(self) -> None:
        # @scenario sequencer: A session with no statements uses its own token
        r = with_workflow(make_repo(permissions_refused=True), 200)
        r.add_pull(82)
        _, text = order_of(r)
        self.assertIn(self.STATEMENT, text)

    def test_own_token(self) -> None:
        # @scenario sequencer: A session without the workflow ignores the statements
        # @scenario sequencer: The workflow reads with its own token
        r = make_repo(me=person("li"))
        order_issue(r, 40)
        r.issues[40].body = f"{render.BEGIN}\n# Order\n\n{self.STATEMENT}\n{render.END}"
        r.add_pull(82)
        publish(r)
        self.assertNotIn(self.STATEMENT, r.issues[40].body)
        r2 = with_workflow(make_repo(), 200)
        r2.issues[200].body = f"{render.BEGIN}\n# Order\n\n{self.STATEMENT}\n{render.END}"
        r2.add_pull(82)
        publish(r2, env={"SEQUENCER_WORKFLOW_RUN": "1"})
        self.assertNotIn(self.STATEMENT, r2.issues[200].body)

    def test_relations_not_read(self) -> None:
        # @scenario sequencer: A token that cannot read relations orders by lines
        from data import Blocker
        r = make_repo(relations_refused=True)
        r.add_issue(9)
        r.add_issue(11)
        r.add_issue(12, "Depends on #9")
        r.add_issue(14)
        r.relations[14] = ([Blocker("adamstallard/shared-skills", 11, True, "PUBLIC")], 1)
        o, text = order_of(r)
        self.assertIn("after #9", text_of(o, 12))
        self.assertNotIn("#14", "\n".join(ln.segments[0] if ln.segments else "" for ln in o.lines))
        self.assertIn('"Blocked by" relations were not read.', text)

    def test_unseen_blocker_named(self) -> None:
        # @scenario sequencer: An item with a blocker the token cannot see is named
        # @scenario sequencer: A listed closed blocker leaves its item unnamed
        from data import Blocker
        r = make_repo()
        r.add_issue(11)
        r.add_issue(15)
        r.add_issue(16)
        r.relations[15] = ([Blocker("adamstallard/shared-skills", 11, True, "PUBLIC")], 2)
        r.relations[16] = ([Blocker("adamstallard/shared-skills", 9, False, "PUBLIC")], 1)
        o, text = order_of(r)
        self.assertIn("after #11", text_of(o, 15))
        self.assertIn('Items with "blocked by" relations not listed: #15.', text)

    def test_pull_request_with_files_cut_is_named(self) -> None:
        # @scenario sequencer: A pull request with 3,000 listed files is named
        r = make_repo()
        r.add_pull(30, files={"a.py": "1"})
        r.add_pull(96, files={"a.py": "2"})
        r.pulls[96].files_cut = True
        o, text = order_of(r)
        self.assertIn("merges after #30", text_of(o, 96))
        self.assertIn("Pull requests whose changed files GitHub may have cut short: #96.", text)

    def test_private_blocker_never_listed(self) -> None:
        # @scenario sequencer: A session's token reads a private blocker
        # The blocker is never named; the item is named as having relations not listed.
        from data import Blocker
        r = with_workflow(make_repo(), 200)
        r.add_issue(15)
        r.relations[15] = ([Blocker("octo/secret", 4, True, "PRIVATE")], 1)
        _, text = order_of(r)
        self.assertNotIn("octo/secret", text)
        self.assertIn('Items with "blocked by" relations not listed: #15.', text)


class ReviewsTests(unittest.TestCase):
    def repo(self) -> FakeRepo:
        r = make_repo()
        order_issue(r, 40)
        return r

    def test_unblocks_most(self) -> None:
        # @scenario sequencer: The pull request that unblocks most is reviewed first
        r = self.repo()
        r.add_pull(82)
        r.add_pull(88)
        for n in (91, 92, 93, 94):
            r.add_pull(n, "Depends on #82")
        r.add_pull(95, "Depends on #88")
        for p in (r.pulls[82], r.pulls[88]):
            p.requested = ["ana"]
        o, text = order_of(r)
        self.assertEqual(o.next_reviews, [("ana", 82)])
        self.assertIn("Next reviews:\n- `ana`: #82", text)

    def test_never_own(self) -> None:
        # @scenario sequencer: A reviewer is never offered their own pull request
        r = self.repo()
        r.add_pull(82, author=person("maya"))
        r.add_pull(83, "Depends on #82")
        r.pulls[82].requested = ["maya"]
        o, _ = order_of(r)
        self.assertEqual(o.next_reviews, [])

    def test_tie_and_chains(self) -> None:
        # @scenario sequencer: A tie goes to the pull request earlier in the order
        # @scenario sequencer: Items reached through others count
        # A review unblocks every item a chain of edges reaches, not only the next.
        r = self.repo()
        r.add_pull(82)
        r.add_pull(88)
        r.add_pull(90, "Depends on #82")
        r.add_pull(91, "Depends on #88")
        for p in (r.pulls[82], r.pulls[88]):
            p.requested = ["ana"]
        self.assertEqual(order_of(r)[0].next_reviews, [("ana", 82)])
        r = self.repo()
        r.add_pull(84, created=1)
        r.add_pull(82, created=2)
        r.add_pull(86, "Depends on #84")
        r.add_pull(88, "Depends on #82")
        r.add_pull(91, "Depends on #88")
        for p in (r.pulls[82], r.pulls[84]):
            p.requested = ["ana"]
        self.assertEqual(order_of(r)[0].next_reviews, [("ana", 82)])

    def test_draft_not_offered(self) -> None:
        # @scenario sequencer: A draft is not offered for review
        r = self.repo()
        r.add_pull(93, draft=True)
        r.pulls[93].requested = ["ana"]
        self.assertEqual(order_of(r)[0].next_reviews, [])

    def test_merge_wait_counts_in_no_ranking(self) -> None:
        # @scenario sequencer: A merge wait counts in no reviewer's ranking
        r = self.repo()
        r.add_pull(28)
        r.add_pull(30, files={"a.py": "1"})
        r.add_pull(31, "Depends on #28")
        r.add_pull(33, files={"a.py": "2"})
        r.add_pull(35, files={"a.py": "3"})
        for p in (r.pulls[28], r.pulls[30]):
            p.requested = ["ana"]
        self.assertEqual(order_of(r)[0].next_reviews, [("ana", 28)])

    def test_review_of_head_and_push(self) -> None:
        # @scenario sequencer: A review of the current head takes a pull request off the queue
        # @scenario sequencer: A push after a review puts the pull request back on the queue
        r = self.repo()
        r.add_pull(97)
        p = r.pulls[97]
        p.requested = ["maya"]
        p.reviews = [review("maya", p.head_sha)]
        self.assertEqual(order_of(r)[0].next_reviews, [])
        p.head_sha = "newer"
        r.heads["newer"] = r.heads["head97"]
        self.assertEqual(order_of(r)[0].next_reviews, [("maya", 97)])

    def test_team_waits(self) -> None:
        # @scenario sequencer: Any writer's review of the current head ends a team's wait
        # @scenario sequencer: A trusted App's review ends a team's wait
        # @scenario sequencer: A team is one reviewer
        for who, apps, typename in (("li", "", "User"), ("octo-agent[bot]", "octo-agent", "Bot")):
            r = with_workflow(make_repo(), 200, apps)
            r.add_pull(96, author=person("maya"))
            p = r.pulls[96]
            p.requested = ["@octo/docs"]
            self.assertEqual(order_of(r)[0].next_reviews, [("@octo/docs", 96)])
            p.reviews = [review(who, p.head_sha, typename=typename)]
            self.assertEqual(order_of(r)[0].next_reviews, [])

    def test_reply_in_old_thread(self) -> None:
        # @scenario sequencer: A reply in an existing thread does not end a wait
        r = self.repo()
        r.add_pull(97)
        p = r.pulls[97]
        p.requested = ["maya"]
        p.reviews = [review("maya", p.head_sha, state="COMMENTED", body="", thread=False)]
        self.assertEqual(order_of(r)[0].next_reviews, [("maya", 97)])

    def test_configured_reviewers(self) -> None:
        # @scenario sequencer: A configured list makes each pull request await each reviewer
        r = self.repo()
        r.default_files[sequencer.CONFIG] = json.dumps({"reviewers": ["maya", "li"]})
        r.add_pull(97, author=person("li"))
        r.add_pull(98, author=person("ana"))
        ctx = sequencer.gather(r, FakeCli(), strict=False, now=None)
        from order import awaited
        self.assertEqual(awaited(ctx.inputs, r.pulls[97], ctx.inputs.writers), ["maya"])
        self.assertEqual(awaited(ctx.inputs, r.pulls[98], ctx.inputs.writers), ["maya", "li"])

    def test_removed_and_rerequested(self) -> None:
        # @scenario sequencer: A reviewer a person removed is not awaited
        # @scenario sequencer: A requested reviewer who has reviewed stays a reviewer
        from order import awaited
        r = self.repo()
        r.add_pull(98, author=person("ana"))
        p = r.pulls[98]
        p.request_events = [requested("li", 1), requested("maya", 1), requested("li", 2, removed=True)]
        ctx = sequencer.gather(r, FakeCli(), strict=False, now=None)
        self.assertEqual(awaited(ctx.inputs, p, ctx.inputs.writers), ["maya"])
        p.request_events = [requested("li", 1)]
        p.reviews = [review("li", "old-head")]
        self.assertEqual(awaited(ctx.inputs, p, ctx.inputs.writers), ["li"])

    def test_removal_at_same_minute_as_request(self) -> None:
        from order import awaited
        r = self.repo()
        r.add_pull(98, author=person("ana"))
        p = r.pulls[98]
        p.request_events = [requested("li", 1), requested("li", 1, removed=True)]
        ctx = sequencer.gather(r, FakeCli(), strict=False, now=None)
        self.assertEqual(awaited(ctx.inputs, p, ctx.inputs.writers), [])

    def test_reviews_needed(self) -> None:
        # @scenario sequencer: One needed review takes a pull request off every queue
        from order import awaited
        r = self.repo()
        r.default_files[sequencer.CONFIG] = json.dumps({"reviewers": ["maya", "li"], "reviews_needed": 1})
        r.add_pull(97, author=person("ana"))
        p = r.pulls[97]
        p.reviews = [review("li", p.head_sha)]
        ctx = sequencer.gather(r, FakeCli(), strict=False, now=None)
        self.assertEqual(awaited(ctx.inputs, p, ctx.inputs.writers), [])
        p.head_sha = "pushed"
        self.assertEqual(awaited(ctx.inputs, p, ctx.inputs.writers), ["maya", "li"])

    def test_bad_reviews_needed(self) -> None:
        # @scenario sequencer: An invalid reviews_needed makes order exit non-zero
        for cfg in ({"reviewers": ["maya"], "reviews_needed": 0}, {"reviewers": ["maya"], "reviews_needed": 2},
                    {"reviews_needed": 1}):
            r = self.repo()
            r.default_files[sequencer.CONFIG] = json.dumps(cfg)
            code, _, err = run_main(r, "order")
            self.assertEqual(code, 1)
            self.assertIn("reviews_needed", err)

    def test_dry_run_reviewers(self) -> None:
        # @scenario sequencer: A dry run's reviewer list publishes nothing
        # @scenario sequencer: Publish refuses a reviewer list
        r = self.repo()
        r.add_pull(97)
        code, out, _ = run_main(r, "order", "--reviewers", "maya")
        self.assertEqual(code, 0)
        self.assertIn("- `maya`: #97", out)
        self.assertEqual(r.edits, [])
        code, _, err = run_main(r, "publish", "--reviewers", "maya")
        self.assertEqual(code, 1)
        self.assertIn("reviewers come from .github/sequencer.json", err)
        self.assertEqual(r.edits, [])


class NeverMerges(unittest.TestCase):
    def test_no_merge_api(self) -> None:
        # @scenario sequencer: A pull request first in the order and approved stays open
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82)
        r.pulls[82].reviews = [review("maya", "head82")]
        publish(r)
        self.assertIn(82, r.pulls)
        source = "\n".join(p.read_text() for p in HERE.glob("*.py") if not p.name.startswith(("test_", "fake_")))
        self.assertIsNone(re.search(r"/merge\b|\"merge\"|pulls/[^\"]*/reviews\"|\"state\":|/approve", source))
        self.assertNotIn('"PUT"', source)


class Igor(unittest.TestCase):
    def test_label_while_unchecked(self) -> None:
        # @scenario sequencer: An unchecked order is labelled for an Igor
        # @scenario sequencer: Publishing the model step's edges removes the label
        # An Igor, an AI teammate, runs the model step while `sequencer: check code` is on.
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82, files=change_files("a"))
        r.add_pull(90, files=change_files("b"))
        publish(r, mode="igor")
        self.assertIn(sequencer.CHECK_LABEL, r.issues[40].labels)
        o, _ = order_of(r)
        hashes = {c.id: c.hash or "" for c in o.changes}
        f = record.edges_file_text(hashes, list(o.pairs), [])
        publish(r, mode="igor", edges=f)
        self.assertNotIn(sequencer.CHECK_LABEL, r.issues[40].labels)


class Dispatch(unittest.TestCase):
    def test_session_without_workflow_edits(self) -> None:
        # @scenario sequencer: A session publishes without the workflow
        r = make_repo(me=person("li"))
        order_issue(r, 40)
        r.add_pull(5)
        publish(r)
        self.assertEqual(r.dispatches, [])
        self.assertTrue(r.edits)

    def test_session_dispatches_with_edges(self) -> None:
        # @scenario sequencer: A session's edges reach the order through a dispatch
        # @scenario sequencer: A session's cancelled dispatch is sent again
        r = with_workflow(make_repo(), 200)
        r.run_outcomes = ["cancelled", "success"]
        code, out, _ = publish(r, edges='{"changes": [], "pairs": [], "code_edges": []}')
        self.assertEqual(code, 0)
        self.assertEqual(r.edits, [])
        self.assertEqual(len(r.dispatches), 2)
        self.assertEqual(r.dispatches[0]["edges"], r.dispatches[1]["edges"])
        self.assertTrue(any("cancelled" in o for o in out))

    def test_refused_dispatch(self) -> None:
        # @scenario sequencer: A refused dispatch edits nothing
        r = with_workflow(make_repo(), 200)
        r.refuse_dispatch = True
        code, _, err = publish(r)
        self.assertEqual(code, 1)
        self.assertEqual(r.edits, [])
        self.assertIn("GitHub refused the workflow dispatch", err)
        self.assertIn("so nothing was edited", err)

    def test_refused_resend(self) -> None:
        # The error must not say that nothing was edited: the cancelled run may
        # have edited bodies first.
        r = with_workflow(make_repo(), 200)
        r.run_outcomes = ["cancelled"]
        send = r.dispatch

        def second_refused(workflow: str, inputs: dict[str, str]) -> None:
            r.refuse_dispatch = len(r.dispatches) == 1
            send(workflow, inputs)
        with mock.patch.object(r, "dispatch", second_refused):
            code, _, err = publish(r)
        self.assertEqual(code, 1)
        self.assertIn("GitHub refused the workflow dispatch", err)
        self.assertNotIn("nothing was edited", err)

    def test_waits_for_the_run_to_complete(self) -> None:
        r = with_workflow(make_repo(), 200)
        polls = 0

        def runs(workflow: str) -> list[Run]:
            nonlocal polls
            polls += 1
            title = f"sequencer {r.dispatches[-1]['request']}"
            return [[], [Run(1, title, "in_progress", "")], [Run(1, title, "completed", "success")]][min(polls, 3) - 1]
        with mock.patch.object(r, "runs", runs):
            code, _, _ = publish(r)
        self.assertEqual(code, 0)
        self.assertEqual(polls, 3)

    def test_run_that_never_completes(self) -> None:
        for status in (None, "in_progress"):
            r = with_workflow(make_repo(), 200)

            def runs(workflow: str, r: FakeRepo = r, status: str | None = status) -> list[Run]:
                return [Run(1, f"sequencer {r.dispatches[-1]['request']}", status, "")] if status else []
            with mock.patch.object(r, "runs", runs):
                code, _, err = publish(r)
            self.assertEqual(code, 1)
            self.assertIn("did not finish in time", err)

    def long_edges(self, count: int, reason: str, ensure_ascii: bool = True) -> tuple[str, set[record.Pair]]:
        """An edges file in which count changes each come after the same
        change, base-table, for the given reason. Returns the file's text and
        the pairs it lists."""
        app = "adamstallard/shared-skills"
        base = (app, "base-table")
        names = [(app, f"change-{i:03d}") for i in range(count)]
        text = record.edges_file_text({c: "0" * 40 for c in [base, *names]}, [frozenset((base, c)) for c in names],
                                      [(c, base, reason) for c in names])
        return json.dumps(json.loads(text), ensure_ascii=ensure_ascii), {frozenset((base, c)) for c in names}

    def assert_parts_fit(self, r: FakeRepo, pairs: set[record.Pair]) -> None:
        """Every dispatch of r fits GitHub's limit, and the pairs they carry
        together are exactly the given ones."""
        got: set[record.Pair] = set()
        for inputs in r.dispatches:
            self.assertLessEqual(len(json.dumps(inputs)), 65535)
            got |= set(record.parse_edges_file(inputs["edges"], "adamstallard/shared-skills").pairs)
        self.assertEqual(got, pairs)

    def test_long_edges_measured_as_json(self) -> None:
        # @scenario sequencer: A session's edges file is measured as JSON
        r = with_workflow(make_repo(), 200)
        text, pairs = self.long_edges(140, "calls base_table()")
        self.assertLess(len(text), 65000)
        self.assertGreater(len(json.dumps(text)), 65535)
        code, _, _ = publish(r, edges=text)
        self.assertEqual(code, 0)
        self.assertGreater(len(r.dispatches), 1)
        self.assert_parts_fit(r, pairs)

    def test_long_non_ascii_edges_split(self) -> None:
        # Counted in characters, the file fits in one dispatch, even with its
        # quotes escaped. Counted in bytes, it passes GitHub's limit.
        r = with_workflow(make_repo(), 200)
        text, pairs = self.long_edges(20, "\u8868" * 1200, ensure_ascii=False)
        self.assertLess(len(json.dumps(text, ensure_ascii=False)), 65000)
        self.assertGreater(len(text.encode()), 65535)
        code, _, _ = publish(r, edges=text)
        self.assertEqual(code, 0)
        self.assertGreater(len(r.dispatches), 1)
        self.assert_parts_fit(r, pairs)

    def test_failed_run_stops_publish(self) -> None:
        # @scenario sequencer: A session's publish stops at a failed run
        text, _ = self.long_edges(200, "calls base_table()")
        for outcome in ("failure", "timed_out", "startup_failure"):
            r = with_workflow(make_repo(), 200)
            r.run_outcomes = [outcome]
            code, out, err = publish(r, edges=text)
            self.assertEqual(code, 1)
            self.assertEqual(len(r.dispatches), 1)
            self.assertEqual(out, [])
            self.assertIn(f"part 1 of 2 ended in {outcome}", err)
            self.assertIn("https://github.com/adamstallard/shared-skills/actions/runs/1", err)
            self.assertIn("may have edited some bodies", err)

    def test_later_run_fails(self) -> None:
        r = with_workflow(make_repo(), 200)
        r.run_outcomes = ["success", "failure"]
        text, _ = self.long_edges(200, "calls base_table()")
        code, out, err = publish(r, edges=text)
        self.assertEqual(code, 1)
        self.assertEqual(out, ["The workflow run 1 published part 1 of 2."])
        self.assertIn("part 2 of 2 ended in failure", err)
        self.assertIn("/actions/runs/2", err)

    def test_pair_too_long_dispatches_nothing(self) -> None:
        r = with_workflow(make_repo(), 200)
        text, _ = self.long_edges(2, '"' * 20000)
        code, _, err = publish(r, edges=text)
        self.assertEqual(code, 1)
        self.assertEqual(r.dispatches, [])
        self.assertIn("the pair base-table and change-000 alone", err)

    def test_long_edges_file_without_pairs_still_dispatches(self) -> None:
        r = with_workflow(make_repo(), 200)
        text = json.dumps({"changes": [{"repository": "adamstallard/shared-skills", "name": f"change-{i:03d}",
                                        "hash": "0" * 40} for i in range(600)], "pairs": [], "code_edges": []})
        code, _, _ = publish(r, edges=text)
        self.assertEqual(code, 0)
        self.assertEqual(len(r.dispatches), 1)
        self.assert_parts_fit(r, set())

    def test_later_part_refused(self) -> None:
        r = with_workflow(make_repo(), 200)
        text, _ = self.long_edges(200, "calls base_table()")
        send = r.dispatch

        def second_refused(workflow: str, inputs: dict[str, str]) -> None:
            r.refuse_dispatch = len(r.dispatches) == 1
            send(workflow, inputs)
        with mock.patch.object(r, "dispatch", second_refused):
            code, _, err = publish(r, edges=text)
        self.assertEqual(code, 1)
        self.assertEqual(len(r.dispatches), 1)
        self.assertIn("GitHub refused the workflow dispatch of part 2 of 2", err)
        self.assertNotIn("nothing was edited", err)

    def test_dispatched_edges_published(self) -> None:
        # @scenario sequencer: A dispatched edges file is published
        r = with_workflow(make_repo(), 200)
        r.add_pull(82, files=change_files("a"))
        r.add_pull(90, files=change_files("b"))
        o, _ = order_of(r)
        f = record.edges_file_text({c.id: c.hash or "" for c in o.changes}, list(o.pairs),
                                   [(("adamstallard/shared-skills", "b"), ("adamstallard/shared-skills", "a"), "calls a()")])
        publish(r, edges=f, env={"SEQUENCER_WORKFLOW_RUN": "1"})
        self.assertEqual(issue_line(r, 90, 200), "after #82 · tied to no issue")
        self.assertIn("- after #82: the model step found: `calls a()`", r.pulls[90].body)


class Json(unittest.TestCase):
    def test_json_names_repository_and_number(self) -> None:
        # @scenario sequencer: order --json names an item by repository and number
        # @scenario sequencer: An Igor reads places without editing
        # @scenario sequencer: An outside author's change is printed without its files
        # An Igor, an AI teammate, reads the order with `order --json`.
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(82, files=change_files("a", tasks="`claim_item()`"))
        r.add_pull(90, files=change_files("b", tasks="`claim_item()`"))
        r.add_pull(121, author=person("zed"), files=change_files("c", added=("Z",), tasks="`secret_name()`"))
        code, out, _ = run_main(r, "order", "--json")
        self.assertEqual(code, 0)
        data = json.loads(out)
        item = next(i for i in data["items"] if i["number"] == 82)
        self.assertEqual((item["repository"], item["number"], item["place"]), ("adamstallard/shared-skills", 82, 1))
        self.assertEqual(item["kind"], "pull_request")
        c = {x["name"]: x for x in data["changes"]}
        self.assertTrue(c["a"]["hash"] and "files" in c["a"])
        self.assertTrue(c["c"]["hash"])
        self.assertNotIn("files", c["c"])
        self.assertNotIn("secret_name", out)
        self.assertEqual(r.edits, [])
        self.assertEqual(r.labels_added, [])


class RefusedRead(unittest.TestCase):
    def test_refused_read(self) -> None:
        # @scenario sequencer: A refused read with no fallback publishes nothing
        r = make_repo()
        order_issue(r, 40)
        r.add_pull(96)
        r.refuse_reads.add("files:96")
        code, _, err = run_main(r, "publish")
        self.assertEqual(code, 1)
        self.assertEqual(r.edits, [])
        self.assertIn("the read of #96's changed files failed", err)


del Comment, at, os, line


if __name__ == "__main__":
    unittest.main()
