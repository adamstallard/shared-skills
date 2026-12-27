"""Tests that a comment leaves the run's *To judge* list only once reach's
own text links it, and tests of edits, dates, windows and titles in
reach's issues."""

import unittest

from fake_reach import AGENT, COMMUNITY, REACH, FakeGitHub, FakeWeb, add_attempt, hook_problems, run
from reach_model import disclosure, opt_out_comment, parse_attempt, url_text
from reach_text import NOT_A_QUESTION, section_lines


def posted(gh: FakeGitHub, n: int) -> str:
    gh.add_issue(COMMUNITY, 3, "a thread", author="maint")
    post = gh.add_comment(COMMUNITY, 3, AGENT, "hi").url
    gh.items[(REACH, n)].body += f"\n## Posts\n\n- {post} by {AGENT}\n\n{NOT_A_QUESTION}\n"
    return post


class Links(unittest.TestCase):
    def test_post_linked_in_its_attempt(self) -> None:
        # @scenario reach: A post is linked in its attempt's issue
        gh = FakeGitHub()
        add_attempt(gh, 7)
        url = f"https://github.com/{COMMUNITY}/issues/3#issuecomment-55"
        r = run(gh, "record-post", "--attempt", "7", "--url", url)
        self.assertEqual(section_lines(r.text_for("issue", "edit", " 7 "), "Posts"), [f"- `{url}` by {AGENT}"])

    def test_opt_out_comment_marks_a_reply_answered(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7)
        posted(gh, 7)
        reply = gh.add_comment(COMMUNITY, 3, "dee", "stop posting to me")
        self.assertIn(reply.url, run(gh, "run").out)
        gh.add_issue(REACH, 30, "# reach opt-outs\n", ("reach-opt-outs",))
        r = run(gh, "opt-out", "--who", "dee", "--link", reply.url)
        gh.add_comment(REACH, 30, AGENT, r.text_for("issue", "comment"))
        self.assertNotIn(reply.url, run(gh, "run").out)

    def test_a_post_listed_as_inline_code_still_has_its_replies_listed(self) -> None:
        # @scenario reach: A listed post adds no reference to its thread
        # The post, in the community's issue 3, is listed in inline code, the
        # form GitHub adds no reference from, and its replies are still read.
        gh = FakeGitHub()
        add_attempt(gh, 7)
        gh.add_issue(COMMUNITY, 3, "a thread", author="maint")
        post = gh.add_comment(COMMUNITY, 3, AGENT, "hi").url
        r = run(gh, "record-post", "--attempt", "7", "--url", post)
        gh.items[(REACH, 7)].body = r.text_for("issue", "edit", " 7 ")
        self.assertIn(f"- `{post}` by {AGENT}", gh.items[(REACH, 7)].body)
        reply = gh.add_comment(COMMUNITY, 3, "dee", "nice tool")
        self.assertIn(reply.url, run(gh, "run").out)

    def test_a_pull_request_post_is_inline_code_too(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7)
        url = f"https://github.com/{COMMUNITY}/pull/4#issuecomment-56"
        r = run(gh, "record-post", "--attempt", "7", "--url", url)
        self.assertEqual(section_lines(r.text_for("issue", "edit", " 7 "), "Posts"), [f"- `{url}` by {AGENT}"])

    def test_a_statement_url_holding_a_backtick_is_read_back(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7)
        url = "https://example.org/a`b"
        r = run(gh, "evidence", "--attempt", "7", "--statement", url, "--posted", "2026-12-16",
                web=FakeWeb({url: (200, "it helped")}))
        body = r.text_for("issue", "edit", " 7 ")
        self.assertEqual([s.url for s in parse_attempt(7, True, body).statements], ["https://example.org/a%60b"])

    def test_an_opt_outs_inline_link_answers_the_reply(self) -> None:
        # @scenario reach: An opt-out's inline link answers the reply
        # The link marks the reply handled, so the next run no longer lists it.
        gh = FakeGitHub()
        add_attempt(gh, 7)
        posted(gh, 7)
        reply = gh.add_comment(COMMUNITY, 3, "dee", "stop posting to me")
        gh.add_issue(REACH, 30, "# reach opt-outs\n", ("reach-opt-outs",))
        text = run(gh, "opt-out", "--who", "dee", "--link", reply.url).text_for("issue", "comment")
        self.assertIn(f"Link: `{reply.url}`", text)
        gh.add_comment(REACH, 30, AGENT, text)
        self.assertNotIn(reply.url, run(gh, "run").out)

    def test_http_and_www_thread_links_are_inline_code(self) -> None:
        # Written bare, a link with http:// or www. would make GitHub add a
        # reference to reach's opt-out list in the community's thread.
        url = f"https://github.com/{COMMUNITY}/issues/3#issuecomment-9"
        for given in (url.replace("https://", "http://"), url.replace("https://", "https://www."),
                      url.replace("https://github.com", "HTTP://WWW.GITHUB.COM")):
            with self.subTest(given=given):
                self.assertIn(f"Link: `{url}`", opt_out_comment("dee", given, REACH))
        self.assertEqual(url_text("http://example.org/a"), "http://example.org/a")
        # A GitHub link that is not to a thread is kept as written.
        self.assertEqual(url_text("http://www.github.com/o/r"), "http://www.github.com/o/r")

    def test_a_comment_that_needs_nothing_is_dismissed(self) -> None:
        # @scenario reach: A comment that needs nothing is dismissed
        gh = FakeGitHub()
        add_attempt(gh, 7)
        posted(gh, 7)
        thanks = gh.add_comment(COMMUNITY, 3, "dee", "thanks")
        thanks2 = gh.add_comment(COMMUNITY, 3, "ben", "thanks")
        for n in (30, 31):
            gh.add_issue(REACH, n, "# reach dismissals\n", ("reach-dismissed",))
        gh.add_issue(REACH, 32, "# reach dismissals\n", ("reach-dismissed",), is_open=False)
        self.assertIn(thanks.url, run(gh, "run").out)
        r = run(gh, "dismiss", "--comment", thanks.url, "--comment", thanks.url, "--comment", thanks2.url)
        self.assertEqual(len(r.commands), 1, r.commands)
        self.assertTrue(r.command("issue", "comment").startswith("gh issue comment 31 "))
        text = r.text_for("issue", "comment")
        self.assertEqual(text.count(thanks.url), 1)
        self.assertIn(f"`{thanks.url}`", text)
        self.assertIn(f"`{thanks2.url}`", text)
        self.assertEqual(hook_problems(r, r.command("issue", "comment")), [])
        self.assertIn(disclosure(REACH), text)
        gh.add_comment(REACH, 31, AGENT, text)
        out = run(gh, "run").out
        self.assertNotIn(thanks.url, out)
        self.assertNotIn(thanks2.url, out)

    def test_a_dismissal_with_no_issue_open_opens_one(self) -> None:
        # @scenario reach: A dismissal with no issue open opens one
        # The join issue is closed because a dismissal must not need one.
        gh = FakeGitHub()
        gh.items[(REACH, 1)].open = False
        gh.add_issue(REACH, 30, "# reach dismissals\n", ("reach-dismissed",), is_open=False)
        gh.add_issue(COMMUNITY, 3, "a thread", author="maint")
        thanks = gh.add_comment(COMMUNITY, 3, "dee", "thanks")
        r = run(gh, "dismiss", "--comment", thanks.url)
        self.assertEqual(len(r.commands), 2, r.commands)
        self.assertIn("reach-dismissed", r.command("gh label create"))
        create = r.command("issue", "create")
        self.assertIn("--label reach-dismissed", create)
        self.assertEqual(hook_problems(r, create), [])
        self.assertTrue(r.text_for("issue", "create").rstrip().endswith(NOT_A_QUESTION))
        self.assertIn("run this `dismiss` command again", r.out)
        gh.add_issue(REACH, 31, r.text_for("issue", "create"), ("reach-dismissed",))
        self.assertIn(thanks.url, run(gh, "dismiss", "--comment", thanks.url).text_for("issue", "comment", " 31 "))

    def test_a_dismissal_outlives_its_issue_closing(self) -> None:
        # Found by bug-hunter: once a person closed the issue holding a
        # dismissal, no run read it, and the dismissed comment came back.
        gh = FakeGitHub()
        add_attempt(gh, 7)
        posted(gh, 7)
        thanks = gh.add_comment(COMMUNITY, 3, "dee", "thanks")
        gh.add_issue(REACH, 30, "# reach dismissals\n", ("reach-dismissed",))
        gh.add_comment(REACH, 30, AGENT, run(gh, "dismiss", "--comment", thanks.url).text_for("issue", "comment"))
        gh.items[(REACH, 30)].open = False
        self.assertNotIn(thanks.url, run(gh, "run").out)

    def test_dismiss_refuses_what_is_no_readable_comment(self) -> None:
        gh = FakeGitHub()
        gh.add_issue(COMMUNITY, 3, "a thread", author="maint")
        thread = f"https://github.com/{COMMUNITY}/issues/3"
        for url, why in (("https://example.com/x", "is no comment"), (thread, "is no comment"),
                         (f"{thread}#issuecomment-9", "cannot be read")):
            with self.subTest(url=url):
                r = run(gh, "dismiss", "--comment", url)
                self.assertEqual(r.code, 1)
                self.assertIn(why, r.err)

    def test_idea_and_credit_mark_their_comments_answered(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7)
        idea = gh.add_comment(REACH, 1, "ana", "a weekly tips post would spread it")
        r = run(gh, "idea", "--comment", idea.url, "--title", "weekly tips post")
        gh.add_issue(REACH, 40, r.text_for("issue", "create"), ("reach-idea",), author=AGENT)
        page = "https://example.org/page"
        work = gh.add_comment(REACH, 7, "ben", f"I wrote {page}")
        r = run(gh, "credit", "--attempt", "7", "--comment", work.url, "--link", page, "--date", "2026-12-15",
                web=FakeWeb({page: (200, "x")}))
        gh.items[(REACH, 7)].body = r.text_for("issue", "edit", " 7 ")
        out = run(gh, "run").out
        self.assertNotIn(idea.url, out)
        self.assertNotIn(work.url, out)

    def test_a_longer_id_is_not_a_link_to_a_shorter_one(self) -> None:
        gh = FakeGitHub()
        c = gh.add_comment(REACH, 1, "ana", "How can I help")
        gh.add_comment(REACH, 1, AGENT, f"see https://github.com/{REACH}/issues/1#issuecomment-{c.id}0")
        self.assertIn(c.url, run(gh, "run").out)

    def test_a_link_inside_a_quote_answers_nothing(self) -> None:
        # @scenario reach: A link in a quote marks no comment handled
        # The reply to ben quotes his comment, so ana's link sits only inside
        # its fence: ana stays listed, and the reply's own link handles ben.
        gh = FakeGitHub()
        add_attempt(gh, 7, ways=("try it | 5 minutes | shell",))
        ana = gh.add_comment(REACH, 1, "ana", "How can I help")
        ben = gh.add_comment(REACH, 1, "ben", f"Me too, same as {ana.url}")
        reply = run(gh, "reply", "--comment", ben.url).text_for("issue", "comment")
        gh.add_comment(REACH, 1, AGENT, reply)
        out = run(gh, "run").out
        self.assertIn(f"- {ana.url} by ana", out)
        self.assertNotIn(f"- {ben.url} by ben", out)

    def test_a_strangers_link_in_reachs_issues_answers_nothing(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7)
        posted(gh, 7)
        reply = gh.add_comment(COMMUNITY, 3, "dee", "this bot is spam, stop")
        for n, label in ((30, "reach-opt-outs"), (31, "reach-dismissed")):
            gh.add_issue(REACH, n, "# reach\n", (label,))
            gh.add_comment(REACH, n, "eve", f"look at {reply.url}")
        self.assertIn(f"- {reply.url} by dee", run(gh, "run").out)

    def test_a_reply_after_two_posts_in_one_thread_is_listed_once(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7)
        first = posted(gh, 7)
        second = gh.add_comment(COMMUNITY, 3, AGENT, "again").url
        gh.items[(REACH, 7)].body = gh.items[(REACH, 7)].body.replace(
            f"- {first} by {AGENT}", f"- {first} by {AGENT}\n- {second} by {AGENT}")
        reply = gh.add_comment(COMMUNITY, 3, "dee", "please stop")
        self.assertEqual(run(gh, "run").out.count(f"- {reply.url} by dee"), 1)

    def test_a_hand_edited_post_line_that_is_no_thread_is_skipped(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7)
        gh.items[(REACH, 7)].body += f"\n## Posts\n\n- https://github.com/foo by {AGENT}\n\n{NOT_A_QUESTION}\n"
        r = run(gh, "run")
        self.assertEqual(r.code, 0, r.err)


class Dates(unittest.TestCase):
    def test_an_impossible_date_argument_is_refused(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7)
        page = "https://example.org/page"
        c = gh.add_comment(REACH, 7, "ben", f"I wrote {page}")
        r = run(gh, "credit", "--attempt", "7", "--comment", c.url, "--link", page, "--date", "2026-02-30",
                web=FakeWeb({page: (200, "x")}))
        self.assertEqual(r.code, 1)
        self.assertIn("no date written YYYY-MM-DD", r.err)


class Windows(unittest.TestCase):
    def test_a_window_in_weeks_is_refused_not_read_as_days(self) -> None:
        gh = FakeGitHub()
        gh.files[(REACH, "reach/kinds/share-line.md")] = "# Share line\n\nWindow: 2 weeks\n"
        r = run(gh, *__import__("fake_reach").proposal())
        self.assertEqual(r.code, 1, r.out)
        self.assertIn("Window", r.err)

    def test_a_waiting_attempt_with_an_unreadable_window_keeps_waiting(self) -> None:
        from datetime import date
        gh = FakeGitHub()
        add_attempt(gh, 7, started=None, waiting=date(2026, 12, 1))
        gh.files[(REACH, "reach/kinds/share-line.md")] = "# Share line\n\nWindow: 6 months\n"
        r = run(gh, "run")
        self.assertEqual(r.code, 0, r.err)
        self.assertFalse([c for c in r.commands if c.startswith("gh issue edit 7 ")], r.commands)
        self.assertIn("#7", r.out)
        self.assertIn("Window", r.out)


class Bodies(unittest.TestCase):
    def test_edit_keeps_an_at_others_wrote(self) -> None:
        # @scenario reach: An edit keeps an `@` others wrote
        gh = FakeGitHub()
        add_attempt(gh, 7)
        line = "Thanks to @someone for the idea."
        gh.items[(REACH, 7)].body = gh.items[(REACH, 7)].body.replace("## Thing", f"{line}\n\n## Thing")
        url = f"https://github.com/{COMMUNITY}/issues/3#issuecomment-55"
        r = run(gh, "record-post", "--attempt", "7", "--url", url)
        self.assertEqual(r.code, 0, r.err)
        text = r.text_for("issue", "edit", " 7 ")
        self.assertIn(line, text.split("\n"))
        self.assertEqual(text.count("@"), 1)

    def test_edit_refuses_an_at_reach_adds(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7)
        r = run(gh, "evidence", "--attempt", "7", "--count", "5", "--what", "stars from @fans",
                "--url", "https://x.org/c", web=FakeWeb({"https://x.org/c": (200, "")}))
        self.assertEqual(r.code, 1)
        self.assertIn("`@`", r.err)

    def test_impossible_dates_do_not_stop_the_run(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7)
        gh.items[(REACH, 7)].body = gh.items[(REACH, 7)].body.replace("Status: started 2026-12-17",
                                                                       "Status: started 2026-13-45")
        gh.items[(REACH, 7)].body += ("\n## Harm\n\n- Deleted comment, seen 2026-02-30: https://x\n\n"
                                      "## Evidence\n\n- Statement of benefit, posted 2026-02-31, read 2026-12-01: https://y\n"
                                      "- Statement of benefit, posted 2026-12-02, read 2026-13-45: https://z\n")
        r = run(gh, "run")
        self.assertEqual(r.code, 0, r.err)
        a = parse_attempt(7, True, gh.items[(REACH, 7)].body)
        self.assertEqual((a.status, a.harm, a.statements), ("", [], []))

    def test_seven_digit_window_keeps_its_value(self) -> None:
        from reach_model import days
        self.assertEqual((days("1000000"), days("10000000")), (1000000, 9999999))


class Emails(unittest.TestCase):
    def test_reply_and_idea_leave_out_an_email_address(self) -> None:
        gh = FakeGitHub()
        gh.label_names[REACH].add("reach-idea")
        add_attempt(gh, 7, ways=("try it | 5 minutes | shell",))
        c = gh.add_comment(REACH, 1, "ana", "I want to help, mail me at ana.b@example.com")
        self.assertNotIn("ana.b@example.com", run(gh, "reply", "--comment", c.url).text_for("issue", "comment"))
        r = run(gh, "idea", "--comment", c.url, "--title", "mail list")
        self.assertNotIn("ana.b@example.com", r.text_for("issue", "create"))


class Titles(unittest.TestCase):
    def test_shell_characters_in_a_title_reach_the_hook_intact(self) -> None:
        for identity in (None, "reach"):
            for title in ("costs $5", "use `x`", "back\\slash", "it's good"):
                gh = FakeGitHub()
                gh.label_names[REACH].add("reach-idea")
                c = gh.add_comment(REACH, 1, "ana", "an idea")
                r = run(gh, "idea", "--comment", c.url, "--title", title, identity=identity)
                cmd = r.command("issue", "create")
                self.assertEqual(hook_problems(r, cmd), [], (identity, title))
                import shlex
                words = shlex.split(cmd)
                self.assertEqual(words[words.index("--title") + 1], f"Idea: {title}")


if __name__ == "__main__":
    unittest.main()
