"""Edge cases of reach's rules: bug-hunter's regression tests, and tests
that pin behaviour no scenario test reached."""

import json
import unittest
from datetime import timedelta
from pathlib import Path

from fake_reach import (COMMUNITY, REACH, TODAY, FakeGitHub, FakeWeb, add_attempt, hook_problems, run)
from reach_model import opt_out_comment, parse_attempt, window_of
from reach_text import NOT_A_QUESTION, add_to_section, section_lines, check_no_at, close_sections, outside_fences
from test_reach import join_ready


def opted(gh: FakeGitHub, *who: str) -> None:
    gh.add_issue(REACH, 30, "# reach opt-outs\n", ("reach-opt-outs",))
    for w in who:
        gh.add_comment(REACH, 30, "reach-agent[bot]", opt_out_comment(w, "https://github.com/x/y/issues/1#issuecomment-2"))


def draft(text: str = "Hello.") -> str:
    p = Path(run(FakeGitHub(), "check").dir / "d.md")
    p.write_text(text)
    return str(p)


class Regressions(unittest.TestCase):
    def test_no_at_in_urls_reach_writes(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7)
        url = "https://api.npmjs.org/downloads/point/2026-12-12:2026-12-17/@shellers/shfmt-lite"
        r = run(gh, "evidence", "--attempt", "7", "--count", "120", "--what", "downloads", "--url", url,
                web=FakeWeb({url: (200, "{}")}))
        self.assertEqual(r.code, 0, r.err)
        check_no_at(r.text_for("issue", "edit"), "the edit")
        post = "https://medium.com/@ana/how-it-helped"
        r = run(gh, "evidence", "--attempt", "7", "--statement", post, "--posted", "2026-12-15",
                web=FakeWeb({post: (200, "x")}))
        check_no_at(r.text_for("issue", "edit"), "the edit")

    def test_reply_refused_in_opted_out_community(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        gh.add_issue("maint/proj", 4, "ideas", author="maint")
        opted(gh, "maint/proj")
        c = gh.add_comment("maint/proj", 4, "ana", "I'd like to help")
        r = run(gh, "reply", "--comment", c.url)
        self.assertEqual(r.code, 1)
        self.assertIn("in no place reach watches", r.err)

    def test_a_deleted_labelled_issue_is_skipped(self) -> None:
        # A run reads every issue ever labelled reach-join or reach-opt-outs
        # for links that mark comments answered. It skips one whose comments
        # GitHub answers 404 or 410 for, as for one a person deleted, and
        # since a run checks no opt-out, it does not stop.
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7)
        for n, label in ((20, "reach-join"), (30, "reach-opt-outs")):
            gh.add_issue(REACH, n, "gone", (label,))
            del gh.items[(REACH, n)]
            gh.gone.add((REACH, n))
        r = run(gh, "run")
        self.assertEqual(r.code, 0, r.err)
        # A gone issue of the opt-out list stops posts, but not the listing
        # of a new opt-out.
        gh.add_issue(REACH, 31, "# reach opt-outs\n", ("reach-opt-outs",))
        r = run(gh, "opt-out", "--who", "dana", "--link", "https://github.com/x/y/issues/1#issuecomment-2")
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("Opted out: dana", r.text_for("issue", "comment", "31"))

    def test_an_attempt_issue_deleted_after_it_was_listed_is_skipped(self) -> None:
        # FakeGitHub still lists #7 as an attempt, but reading its comments
        # answers 404.
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7)
        gh.gone.add((REACH, 7))
        r = run(gh, "run")
        self.assertEqual(r.code, 0, r.err)

    def test_a_deleted_post_thread_is_skipped(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7)
        gh.items[(REACH, 7)].body += (f"\n## Posts\n\n- https://github.com/{COMMUNITY}/issues/3#issuecomment-5 "
                                      f"by reach-agent[bot]\n\n{NOT_A_QUESTION}\n")
        gh.gone.add((COMMUNITY, 3))
        r = run(gh, "run")
        self.assertEqual(r.code, 0, r.err)

    def test_window_line_with_period_or_bold(self) -> None:
        for text in ("Window: 90 days.\n", "**Window:** 90 days\n", "Window: 90-day\n"):
            self.assertEqual(window_of(text), 90, text)

    def test_crlf_body_still_an_attempt(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        issue = add_attempt(gh, 7, started=TODAY - timedelta(days=40))
        issue.body = issue.body.replace("\n", "\r\n")
        a = parse_attempt(7, True, issue.body)
        self.assertEqual((a.kind, a.status), ("share-line", "started"))
        r = run(gh, "run")
        r.command("issue", "close", "7")

    def test_reply_note_with_heading_passes_hook(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7, ways=("try it | 5 minutes | shell",))
        c = gh.add_comment(REACH, 1, "ana", "how can I help?")
        r = run(gh, "reply", "--comment", c.url, "--note-file", draft("Some context.\n\n## More\n\nAnything else.\n"))
        self.assertEqual(hook_problems(r, r.command("issue", "comment")), [])

    def test_opt_out_by_community_url(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7)
        gh.add_issue(COMMUNITY, 3, "a thread", author="maint")
        gh.add_issue(REACH, 30, "# reach opt-outs\n", ("reach-opt-outs",))
        r = run(gh, "opt-out", "--who", f"https://github.com/{COMMUNITY}", "--link", "https://github.com/x/y/issues/1")
        text = r.text_for("issue", "comment", "30")
        self.assertIn(f"Opted out: {COMMUNITY}", text)
        gh.add_comment(REACH, 30, "reach-agent[bot]", text)
        r = run(gh, "post", "--attempt", "7", "--to", f"https://github.com/{COMMUNITY}/issues/3", "--file", draft())
        self.assertEqual(r.code, 1)

    def test_closed_attempt_is_watched(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7, ways=("try it | 5 minutes | shell",))
        add_attempt(gh, 8, thing="other", is_open=False)
        c = gh.add_comment(REACH, 8, "ana", "I'd like to help")
        r = run(gh, "reply", "--comment", c.url)
        self.assertEqual(r.code, 0, r.err)


class Gaps(unittest.TestCase):
    def test_text_after_a_closed_fence_is_outside(self) -> None:
        self.assertEqual(outside_fences(["```", "x", "```", "@a"]), [False, False, False, True])

    def test_leading_blank_lines_kept(self) -> None:
        self.assertEqual(close_sections("\n\n## A\n\nx"), f"\n\n## A\n\nx\n\n{NOT_A_QUESTION}\n")

    def test_heading_only_section_gets_blank_line(self) -> None:
        out = add_to_section(f"# T\n\n## Harm\n\n{NOT_A_QUESTION}\n", "Harm", ["- one"])
        self.assertIn("## Harm\n\n- one\n", out)

    def test_new_section_after_closed_one(self) -> None:
        out = add_to_section(f"# T\n\nx\n\n{NOT_A_QUESTION}\n", "Harm", ["- one"])
        self.assertIn(f"{NOT_A_QUESTION}\n\n## Harm", out)

    def boundary(self, posted_days: int, started_days: int) -> list[str]:
        gh = FakeGitHub()
        join_ready(gh)
        start = TODAY - timedelta(days=started_days)
        posted = (start + timedelta(days=posted_days)).isoformat()
        extra = (f"\n## Evidence\n\n- Statement of benefit, posted {posted}, read {TODAY.isoformat()}: https://x.org/p\n\n"
                 f"{NOT_A_QUESTION}\n")
        add_attempt(gh, 7, started=start, extra=extra if posted_days >= 0 else "")
        return run(gh, "run").commands

    def test_statement_on_window_edges_counts(self) -> None:
        self.assertEqual(self.boundary(0, 31), [])

    def test_off_topic_lock_is_harm(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        gh.add_issue(COMMUNITY, 3, "a thread", author="maint")
        add_attempt(gh, 7)
        c = gh.add_comment(COMMUNITY, 3, "reach-agent[bot]", "hi")
        gh.items[(REACH, 7)].body += f"\n## Posts\n\n- {c.url} by reach-agent[bot]\n\n{NOT_A_QUESTION}\n"
        gh.items[(COMMUNITY, 3)].locked = "off-topic"
        r = run(gh, "run")
        self.assertIn("Locked issue (off-topic)", r.text_for("issue", "edit", " 7 "))

    def test_long_comment_shown_whole(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        gh.add_comment(REACH, 1, "ana", "a" * 900 + " stop posting to me")
        self.assertIn("stop posting to me", run(gh, "run").out)

    def test_non_comment_url_refused(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        for url in (f"https://github.com/{REACH}/issues/1", "https://example.org/x"):
            for cmd in (["reply", "--comment", url], ["idea", "--comment", url, "--title", "t"]):
                r = run(gh, *cmd)
                self.assertEqual(r.code, 1, (cmd, r.err))
                self.assertIn("is no comment", r.err)

    def test_propose_into_opted_out_community(self) -> None:
        from fake_reach import proposal
        gh = FakeGitHub()
        opted(gh, COMMUNITY)
        r = run(gh, *proposal())
        self.assertEqual(r.code, 1)
        self.assertIn("opt-out list", r.err)

    def test_reply_to_opted_out_author(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        opted(gh, "ana")
        c = gh.add_comment(REACH, 1, "ana", "I'd like to help")
        r = run(gh, "reply", "--comment", c.url)
        self.assertEqual(r.code, 1)
        self.assertIn("ana opted out", r.err)

    def test_credit_needs_the_link_in_the_comment(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7)
        c = gh.add_comment(REACH, 7, "ana", "I wrote a page.")
        r = run(gh, "credit", "--attempt", "7", "--comment", c.url, "--link", "https://example.org/p", "--date",
                "2026-12-15", web=FakeWeb({"https://example.org/p": (200, "x")}))
        self.assertEqual(r.code, 1)
        self.assertIn("does not link", r.err)


class Iteration2(unittest.TestCase):
    def test_no_at_from_way_or_count_value(self) -> None:
        from fake_reach import proposal
        gh = FakeGitHub()
        gh.files[(REACH, "reach/kinds/share-line.md")] = "# x\n"
        r = run(gh, *proposal(way="fix the typings | 1 hour | TypeScript, @types/node"))
        self.assertEqual(r.code, 1)
        self.assertIn("`@`", r.err)
        add_attempt(gh, 7)
        url = "https://api.npmjs.org/downloads/point/a:b/x"
        r = run(gh, "evidence", "--attempt", "7", "--count", "120 for @shellers/x", "--what", "downloads", "--url", url,
                web=FakeWeb({url: (200, "{}")}))
        self.assertEqual(r.code, 1)

    def test_second_waiting_attempt_of_a_merged_kind_starts(self) -> None:
        from reach_gh import Pull
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7, waiting=TODAY, kind="referral-badge")
        add_attempt(gh, 8, waiting=TODAY, kind="referral-badge", thing="other")
        gh.pulls[(REACH, "reach/kind-referral-badge-7")] = [Pull(12, f"https://github.com/{REACH}/pull/12", "closed", True)]
        gh.files[(REACH, "reach/kinds/referral-badge.md")] = "# x\n"
        r = run(gh, "run")
        for n in (7, 8):
            self.assertIn(f"Status: started {TODAY.isoformat()}", r.text_for("issue", "edit", f" {n} "))

    def test_window_in_weeks_and_list_items(self) -> None:
        self.assertEqual(window_of("- Window: 90 days\n"), 90)
        self.assertEqual(window_of("- **Window:** 90 days\n"), 90)

    def test_reward_bold_or_list_item(self) -> None:
        from reach_model import reward_of
        self.assertEqual(reward_of("**Reward:** the referrer earns a badge\n"), "the referrer earns a badge")
        self.assertEqual(reward_of("- Reward: a badge\n"), "a badge")

    def test_way_with_parentheses_refused_or_kept(self) -> None:
        from reach_model import Refused, parse_way
        with self.assertRaises(Refused):
            parse_way("write a page | 1 hour | writing (English), docs")

    def test_opt_out_name_forms(self) -> None:
        from reach_model import opt_out_name
        for form in ("github.com/shellers/shfmt-lite", "shellers/shfmt-lite/", "https://github.com/shellers/shfmt-lite.git",
                     "https://github.com/shellers/shfmt-lite"):
            self.assertEqual(opt_out_name(form), "shellers/shfmt-lite", form)

    def test_reply_refused_when_issue_author_opted_out(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        gh.items[(REACH, 1)].author = "maint"
        opted(gh, "maint")
        c = gh.add_comment(REACH, 1, "ana", "I'd like to help")
        r = run(gh, "reply", "--comment", c.url)
        self.assertEqual(r.code, 1)
        self.assertIn("maint opted out", r.err)

    def test_same_statement_counts_once(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7)
        url = "https://x.org/post"
        body = gh.items[(REACH, 7)].body
        gh.items[(REACH, 7)].body = body + f"\n## Evidence\n\n- Statement of benefit, posted 2026-12-15, read 2026-12-16: {url}\n"
        r = run(gh, "evidence", "--attempt", "7", "--statement", url, "--posted", "2026-12-15", web=FakeWeb({url: (200, "x")}))
        self.assertEqual(r.code, 1)
        self.assertIn("lists", r.err)


class Iteration3(unittest.TestCase):
    def test_bold_label_with_colon_outside(self) -> None:
        from reach_model import reward_of
        self.assertEqual(window_of("**Window**: 90 days\n"), 90)
        self.assertEqual(reward_of("- **Reward**: a badge\n"), "a badge")

    def test_each_complaining_reply_is_harm(self) -> None:
        # @scenario reach: A complaining reply is recorded as harm
        gh = FakeGitHub()
        gh.add_issue(COMMUNITY, 3, "a thread", author="maint")
        add_attempt(gh, 7)
        post = gh.add_comment(COMMUNITY, 3, "reach-agent[bot]", "hi")
        gh.items[(REACH, 7)].body += f"\n## Posts\n\n- {post.url} by reach-agent[bot]\n\n{NOT_A_QUESTION}\n"
        r1 = gh.add_comment(COMMUNITY, 3, "a", "this is spam")
        r = run(gh, "harm", "--post", post.url, "--reply", r1.url)
        gh.items[(REACH, 7)].body = r.text_for("issue", "edit")
        r2 = gh.add_comment(COMMUNITY, 3, "b", "please stop")
        r = run(gh, "harm", "--post", post.url, "--reply", r2.url)
        self.assertEqual(len(parse_attempt(7, True, r.text_for("issue", "edit")).harm), 2)


class GhGaps(unittest.TestCase):
    def test_private_without_visibility_is_not_public(self) -> None:
        from test_reach_gh import Canned
        gh = Canned({"repos/o/old": (0, json.dumps({"full_name": "o/old", "private": True}), ""),
                     "repos/o/int": (0, json.dumps({"full_name": "o/int", "private": False,
                                                    "visibility": "internal"}), "")})
        self.assertFalse(gh.repo("o/old").public)
        self.assertFalse(gh.repo("o/int").public)



class Run4(unittest.TestCase):
    """bug-hunter's regression tests for the change that left the agent to
    judge who asks to help."""

    def harm_setup(self) -> tuple[FakeGitHub, str]:
        gh = FakeGitHub()
        gh.add_issue(COMMUNITY, 3, "a thread", author="maint")
        add_attempt(gh, 7)
        post = gh.add_comment(COMMUNITY, 3, "reach-agent[bot]", "hi")
        gh.items[(REACH, 7)].body += f"\n## Posts\n\n- {post.url} by reach-agent[bot]\n\n{NOT_A_QUESTION}\n"
        return gh, post.url

    def test_empty_field_does_not_take_the_next_line(self) -> None:
        from reach_model import reward_of
        self.assertIsNone(reward_of("**Reward**:\n\n- the referrer earns a badge\n"))

    def test_one_reply_written_two_ways_is_one_harm(self) -> None:
        gh, post = self.harm_setup()
        reply = gh.add_comment(COMMUNITY, 3, "a", "this is spam")
        r = run(gh, "harm", "--post", post, "--reply", reply.url)
        gh.items[(REACH, 7)].body = r.text_for("issue", "edit")
        other = reply.url.replace("/issues/", "/pull/").replace("shellers/shfmt-lite", "Shellers/Shfmt-Lite")
        r = run(gh, "harm", "--post", post, "--reply", other)
        self.assertEqual(r.code, 0, r.err)
        self.assertFalse([c for c in r.commands if "issue edit" in c], r.out)

    def test_an_agents_own_comment_is_no_complaint(self) -> None:
        gh, post = self.harm_setup()
        r = run(gh, "harm", "--post", post, "--reply", post)
        self.assertEqual(r.code, 1, r.out)


    def test_empty_bold_field_with_the_colon_inside(self) -> None:
        from reach_model import reward_of
        self.assertIsNone(reward_of("**Reward:**\n\n- the referrer earns a badge\n"))
        self.assertIsNone(reward_of("__Reward:__\n"))

    def test_reply_from_another_thread_is_refused(self) -> None:
        gh, post = self.harm_setup()
        gh.add_issue(COMMUNITY, 4, "another thread", author="maint")
        other = gh.add_comment(COMMUNITY, 4, "x", "unrelated, this tool is great")
        r = run(gh, "harm", "--post", post, "--reply", f"https://github.com/{COMMUNITY}/issues/3#issuecomment-{other.id}")
        self.assertEqual(r.code, 1, r.out)

    def test_no_break_space_after_the_window_colon(self) -> None:
        self.assertEqual(window_of("**Window:**\u00a090 days\n"), 90)

    def test_reply_to_a_comment_from_an_unwatched_issue_is_refused(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7, ways=("try it | 5 minutes | shell",))
        gh.add_issue(REACH, 50, "a bug report", author="dee")
        c = gh.add_comment(REACH, 50, "dee", "This is broken, please fix the crash.")
        r = run(gh, "reply", "--comment", f"https://github.com/{REACH}/issues/1#issuecomment-{c.id}")
        self.assertEqual(r.code, 1, r.out)


class WindowRun(unittest.TestCase):
    """Regression tests that the bug-hunter skill wrote for reading and
    writing an attempt's window, and for its lesson."""

    def test_huge_window_does_not_stop_the_run(self) -> None:
        gh = FakeGitHub()
        gh.files[(REACH, "reach/kinds/share-line.md")] = "# Share line\n\nWindow: 3000000\n"
        add_attempt(gh, 5, started=TODAY - timedelta(days=40))
        gh.files[(REACH, "reach/kinds/share-line.md")] = "# Share line\n\nWindow: 30\n"
        r = run(gh, "run")
        self.assertEqual(r.code, 0, r.err)

    def test_window_of_thousands_of_digits_does_not_stop_the_run(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 5, started=TODAY - timedelta(days=40))
        gh.items[(REACH, 5)].body = gh.items[(REACH, 5)].body.replace("Window: 30 days", f"Window: {'9' * 4301} days")
        self.assertEqual(run(gh, "run").code, 0)
        self.assertGreater(window_of("Window: " + "9" * 4301), 3_000_000)

    def test_zero_padded_window_keeps_its_value(self) -> None:
        self.assertEqual(window_of("Window: 0000000090 days\n"), 90)

    def test_lesson_of_a_never_started_attempt_names_no_window(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 5, started=None, waiting=TODAY - timedelta(days=3), is_open=False)
        r = run(gh, "run")
        lesson = "\n".join(section_lines(r.text_for("issue", "edit", " 5 "), "Lesson") or [])
        self.assertIn("never tested", lesson)
        self.assertNotIn("within 30 days", lesson)


class WindowGaps(unittest.TestCase):
    """Tests of behaviour, mostly about windows, that mutation testing
    showed no other test checked."""

    def test_started_attempt_links_its_approved_kind(self) -> None:
        from reach_gh import Pull
        gh = FakeGitHub()
        add_attempt(gh, 9, waiting=TODAY - timedelta(days=3), kind="referral-badge")
        gh.pulls[(REACH, "reach/kind-referral-badge-9")] = [Pull(12, f"https://github.com/{REACH}/pull/12", "closed", True)]
        gh.files[(REACH, "reach/kinds/referral-badge.md")] = "# Referral badge\n"
        kind = section_lines(run(gh, "run").text_for("issue", "edit", " 9 "), "Kind") or []
        self.assertIn("Its kind was approved when a person merged its pull request.", kind)
        self.assertFalse([line for line in kind if line.startswith("Its kind file waits")])
        self.assertIn(f"File: https://github.com/{REACH}/blob/main/reach/kinds/referral-badge.md", kind)

    def lesson(self, extra: str) -> str:
        gh = FakeGitHub()
        add_attempt(gh, 5, started=TODAY - timedelta(days=10), is_open=False, extra=extra)
        return "\n".join(section_lines(run(gh, "run").text_for("issue", "edit", " 5 "), "Lesson") or [])

    def test_lesson_says_whether_a_statement_appeared(self) -> None:
        self.assertIn("A statement of benefit within 30 days: did not appear.", self.lesson(""))
        extra = (f"\n## Evidence\n\n- Statement of benefit, posted {(TODAY - timedelta(days=5)).isoformat()}, "
                 f"read {TODAY.isoformat()}: https://x.org/p\n\n{NOT_A_QUESTION}\n")
        self.assertIn("A statement of benefit within 30 days: appeared.", self.lesson(extra))

    def test_issue_without_a_window_falls_back_to_its_kind_file(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7, started=TODAY - timedelta(days=40))
        gh.items[(REACH, 7)].body = gh.items[(REACH, 7)].body.replace("Window: 30 days\n", "")
        gh.files[(REACH, "reach/kinds/share-line.md")] = "# Share line\n\nWindow: 90\n"
        self.assertFalse([c for c in run(gh, "run").commands if c.startswith("gh issue close 7")])

    def test_propose_writes_the_approved_kinds_window(self) -> None:
        from fake_reach import proposal
        gh = FakeGitHub()
        gh.files[(REACH, "reach/kinds/share-line.md")] = "# Share line\n\nWindow: 90\n"
        text = run(gh, *proposal()).text_for("issue", "create")
        self.assertIn("Window: 90 days", section_lines(text, "Expectation") or [])

    def test_padded_thing_is_still_a_duplicate(self) -> None:
        from fake_reach import proposal
        gh = FakeGitHub()
        add_attempt(gh, 5)
        r = run(gh, *proposal(thing=" shfmt-lite "))
        self.assertEqual(r.code, 1)
        self.assertIn("an open attempt already brings", r.err)

class Run4Gaps(unittest.TestCase):
    """Tests of behaviour that, mutation testing showed, no other test
    checked."""

    def posted(self, *attempts: tuple[int, bool], issue_post: bool = False) -> tuple[FakeGitHub, str]:
        gh = FakeGitHub()
        join_ready(gh)
        gh.add_issue(COMMUNITY, 3, "a thread", author="maint")
        post = (f"https://github.com/{COMMUNITY}/issues/3" if issue_post
                else gh.add_comment(COMMUNITY, 3, "reach-agent[bot]", "hi").url)
        for n, is_open in attempts:
            add_attempt(gh, n, is_open=is_open)
            gh.items[(REACH, n)].body += f"\n## Posts\n\n- {post} by reach-agent[bot]\n\n{NOT_A_QUESTION}\n"
        return gh, post

    def test_a_reply_under_a_post_is_listed_once_with_its_note(self) -> None:
        gh, post = self.posted((7, True), (8, True))
        reply = gh.add_comment(COMMUNITY, 3, "ana", "please stop")
        gh.add_comment(COMMUNITY, 3, "reach-agent[bot]", "sorry")
        out = run(gh, "run").out
        self.assertEqual(out.count(f"- {reply.url} by ana"), 1, out)
        self.assertIn(f"(a reply to {post}: a complaint is harm and an opt-out)", out)
        self.assertEqual(out.count("by reach-agent[bot]"), 0, out)

    def test_every_reply_under_an_issue_post_is_listed(self) -> None:
        gh, _ = self.posted((7, True), issue_post=True)
        first = gh.add_comment(COMMUNITY, 3, "ana", "no thanks")
        second = gh.add_comment(COMMUNITY, 3, "ben", "please stop")
        out = run(gh, "run").out
        self.assertIn(first.url, out)
        self.assertIn(second.url, out)

    def test_each_comment_no_agent_text_links_is_listed_fenced(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7)
        old = gh.add_comment(REACH, 1, "cy", "hello")
        agent = gh.add_comment(REACH, 1, "Reach-Agent[bot]", f"Welcome, see {old.url}.")
        ana = gh.add_comment(REACH, 1, "ana", "```\nI would like to help\n```")
        ben = gh.add_comment(REACH, 1, "ben", "How can I help")
        out = run(gh, "run").out
        self.assertNotIn(old.url, out)
        self.assertNotIn(agent.url, out)
        self.assertIn(ana.url, out)
        self.assertIn(ben.url, out)
        self.assertIn("````text\n```\nI would like to help\n```\n````", out)

    def test_reply_carries_the_note(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7, ways=("try it | 5 minutes | shell",))
        c = gh.add_comment(REACH, 1, "ana", "I want to help")
        r = run(gh, "reply", "--comment", c.url, "--note-file", draft("Thanks for asking, welcome aboard."))
        self.assertIn("Thanks for asking, welcome aboard.", r.text_for("issue", "comment"))

    def test_reply_in_a_pull_request_uses_pr_comment(self) -> None:
        import dataclasses
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7, ways=("try it | 5 minutes | shell",))
        c = gh.add_comment(REACH, 7, "ana", "I want to help")
        pull = dataclasses.replace(c, url=c.url.replace("/issues/", "/pull/"))
        gh.threads[(REACH, 7)][-1] = pull
        r = run(gh, "reply", "--comment", pull.url)
        self.assertEqual(r.code, 0, r.err)
        self.assertTrue(r.command("pr", "comment").startswith("gh pr comment 7"), r.commands)

    def test_harm_needs_a_reply_comment(self) -> None:
        gh, post = self.posted((7, True))
        r = run(gh, "harm", "--post", post, "--reply", f"https://github.com/{COMMUNITY}/issues/3")
        self.assertEqual(r.code, 1)
        self.assertIn("must be a comment", r.err)

    def test_harm_skips_a_closed_attempt(self) -> None:
        gh, post = self.posted((7, True), (8, False))
        reply = gh.add_comment(COMMUNITY, 3, "ana", "this is spam")
        r = run(gh, "harm", "--post", post, "--reply", reply.url)
        self.assertEqual(len([c for c in r.commands if c.startswith("gh issue edit")]), 1, r.commands)
        self.assertTrue(r.command("issue", "edit").startswith("gh issue edit 7 "))


if __name__ == "__main__":
    unittest.main()
