"""Edge cases of reach's rules: bug-hunter's regression tests, and tests
that pin behaviour no scenario test reached."""

import json
import unittest
from datetime import timedelta
from pathlib import Path

from fake_reach import (COMMUNITY, REACH, TODAY, FakeGitHub, FakeWeb, add_attempt, hook_problems, run)
from reach_model import opt_out_comment, parse_attempt, window_of
from reach_text import NOT_A_QUESTION, add_to_section, check_no_at, close_sections, outside_fences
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
        gh.items[(REACH, 1)].body = (f"# Join reach\n\n## Watched issues\n\n- https://github.com/maint/proj/issues/4\n\n"
                                     f"{NOT_A_QUESTION}\n")
        gh.add_issue("maint/proj", 4, "ideas", author="maint")
        opted(gh, "maint/proj")
        c = gh.add_comment("maint/proj", 4, "ana", "I'd like to help")
        r = run(gh, "reply", "--comment", c.url)
        self.assertEqual(r.code, 1)
        self.assertIn("opt-out list", r.err)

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
        gh.items[(REACH, 1)].body = (f"# Join reach\n\n## Watched issues\n\n- https://github.com/maint/proj/issues/4\n\n"
                                     f"{NOT_A_QUESTION}\n")
        gh.add_issue("maint/proj", 4, "ideas", author="maint")
        opted(gh, "maint")
        c = gh.add_comment("maint/proj", 4, "ana", "I'd like to help")
        r = run(gh, "reply", "--comment", c.url)
        self.assertEqual(r.code, 1)
        self.assertIn("maint opted out", r.err)

    def test_negated_offer_is_not_joining(self) -> None:
        from reach_model import joins
        for text in ("This helped me a lot. I'm not able to contribute right now, sorry.",
                     "I don't want to join anything though", "I am not willing to help"):
            self.assertFalse(joins(text), text)
        self.assertTrue(joins("I'm not sure how, but I want to help"))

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
    def reply(self, comment: str) -> int:
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7, ways=("try it | 5 minutes | shell",))
        c = gh.add_comment(REACH, 1, "ana", comment)
        return run(gh, "reply", "--comment", c.url).code

    def test_curly_apostrophe_joins(self) -> None:
        self.assertEqual(self.reply("I’d love to help!"), 0)

    def test_but_clause_joins(self) -> None:
        self.assertEqual(self.reply("I don't code but I'd like to help"), 0)

    def test_bold_label_with_colon_outside(self) -> None:
        from reach_model import reward_of
        self.assertEqual(window_of("**Window**: 90 days\n"), 90)
        self.assertEqual(reward_of("- **Reward**: a badge\n"), "a badge")

    def test_each_complaining_reply_is_harm(self) -> None:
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


if __name__ == "__main__":
    unittest.main()
