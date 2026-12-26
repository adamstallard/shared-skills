"""Tests of which threads a run reads, so that a "stop" is found wherever
someone answers a post."""

import json
import unittest
from dataclasses import replace
from datetime import timedelta

from fake_reach import AGENT, COMMUNITY, REACH, TODAY, FakeGitHub, add_attempt, run
from reach_gh import Pull
from reach_model import with_post
from test_reach_gh import Canned


def listed(gh: FakeGitHub, url: str) -> bool:
    r = run(gh, "run")
    assert r.code == 0, r.err
    return f"- {url} by" in r.out


def link_post(gh: FakeGitHub, n: int, url: str) -> None:
    """Lists the post at url in attempt n's issue."""
    gh.items[(REACH, n)].body = with_post(gh.items[(REACH, n)].body, url, AGENT)


def pull(number: int) -> Pull:
    return Pull(number, f"https://github.com/{REACH}/pull/{number}", "closed", False)


class OwnThreads(unittest.TestCase):
    def setUp(self) -> None:
        self.gh = FakeGitHub()

    def test_a_stop_in_any_thread_of_reachs_own_is_listed(self) -> None:
        # @scenario reach: A stop in any issue or pull request of reach's own is listed
        gh = self.gh
        add_attempt(gh, 7).labels.remove("reach")
        gh.add_issue(REACH, 8, "# Join reach\n", ("reach-join",), is_open=False)
        gh.add_issue(REACH, 9, "# Idea\n", ("reach-idea",)).labels.clear()
        gh.add_issue(REACH, 10, "# reach opt-outs\n", ("reach-opt-outs",))
        gh.add_issue(REACH, 13, "# reach dismissals\n", ("reach-dismissed",), is_open=False)
        gh.prs[(REACH, "reach/kind-share-line-7")] = [pull(11)]
        gh.prs[(REACH, "reach/join-link-1")] = [pull(12)]
        for n in (7, 8, 9, 10, 11, 12, 13):
            with self.subTest(n=n):
                self.assertTrue(listed(gh, gh.add_comment(REACH, n, "dee", "stop").url))
        for ref in ("pullrequestreview-", "discussion_r"):
            with self.subTest(ref=ref):
                self.assertTrue(listed(gh, gh.add_review(REACH, 11, "dee", "stop", ref).url))

    def test_threads_reach_never_posted_in_are_not_listed(self) -> None:
        self.gh.add_issue(REACH, 50, "a bug report", author="dee")
        self.gh.prs[(REACH, "reach/fix-docs")] = [pull(51)]
        for n in (50, 51):
            with self.subTest(n=n):
                self.assertFalse(listed(self.gh, self.gh.add_comment(REACH, n, "dee", "stop").url))
        self.assertFalse(listed(self.gh, self.gh.add_review(REACH, 51, "dee", "stop").url))

    def test_reachs_own_issues_are_read_in_one_list(self) -> None:
        # A call for each issue would make every run cost more as attempts
        # and ideas add up.
        for n in range(7, 12):
            add_attempt(self.gh, n, thing=f"thing {n}")
        run(self.gh, "run")
        self.assertEqual(self.gh.reads, [])

    def test_an_attempt_whose_label_was_removed_still_closes(self) -> None:
        # @scenario reach: An attempt whose label was removed still closes
        add_attempt(self.gh, 7, started=TODAY - timedelta(days=40)).labels.remove("reach")
        r = run(self.gh, "run")
        self.assertIn("reach found no statement of benefit within 30 days", r.text_for("issue", "edit", " 7 "))
        r.command("issue", "close", "7")

    def test_an_issue_moved_to_another_repository_is_no_attempt(self) -> None:
        # GitHub answers for a moved issue's old number with the issue under
        # its new repository and number.
        moved = add_attempt(self.gh, 7, started=TODAY - timedelta(days=40))
        self.gh.moved[(REACH, 7)] = ("maya/other", 3)
        self.gh.items[("maya/other", 3)] = moved
        del self.gh.items[(REACH, 7)]
        r = run(self.gh, "run")
        self.assertEqual((r.code, r.commands), (0, []), r.err)

    def test_an_issue_labelled_reach_by_mistake_is_no_attempt(self) -> None:
        # Found by bug-hunter: with the label removed, a run still recorded
        # harm in the issue, and reach still offered ways to help there.
        add_attempt(self.gh, 7, ways=("try it | 5 minutes | shell",))
        self.gh.add_issue(REACH, 9, "# Bug: typo\n", ("reach",), author=AGENT).labels.clear()
        post = self.gh.add_comment(COMMUNITY, 3, AGENT, "hi")
        link_post(self.gh, 7, post.url)
        self.gh.deleted.add(post.id)
        self.assertEqual([c.split()[3] for c in run(self.gh, "run").commands if " edit " in c], ["7"])
        ana = self.gh.add_comment(REACH, 9, "ana", "I would like to help")
        self.assertIn("in no place reach watches", run(self.gh, "reply", "--comment", ana.url).err)

    def test_an_idea_answers_its_comment_after_its_label_is_removed(self) -> None:
        # Found by bug-hunter: the comment came back on every run.
        c = self.gh.add_comment(REACH, 1, "ana", "a weekly tips post")
        text = run(self.gh, "idea", "--comment", c.url, "--title", "tips").text_for("issue", "create")
        self.gh.add_issue(REACH, 9, text, ("reach-idea",), author=AGENT, title="Idea: tips").labels.clear()
        r = run(self.gh, "run")
        self.assertNotIn(c.url, r.out)
        self.assertNotIn("Open ideas", r.out)

    def test_a_strangers_issue_labelled_reach_idea_answers_nothing(self) -> None:
        # Found by bug-hunter: a link in it hid the stop from every run.
        stop = self.gh.add_comment(REACH, 1, "dee", "stop")
        self.gh.add_issue(REACH, 9, f"see {stop.url}", ("reach-idea",), author="eve")
        self.assertTrue(listed(self.gh, stop.url))

    def test_a_newcomer_in_a_closed_join_issue_gets_no_offer(self) -> None:
        # @scenario reach: A newcomer in a closed join issue gets no reply
        add_attempt(self.gh, 7, ways=("try it | 5 minutes | shell",))
        self.gh.add_issue(REACH, 8, "# Join reach\n", ("reach-join",), is_open=False)
        c = self.gh.add_comment(REACH, 8, "ana", "I would like to help")
        self.assertTrue(listed(self.gh, c.url))
        r = run(self.gh, "reply", "--comment", c.url)
        self.assertEqual((r.code, r.commands), (1, []))
        self.assertIn("in no place reach watches", r.err)


class CommunityThreads(unittest.TestCase):
    def setUp(self) -> None:
        self.gh = FakeGitHub()
        add_attempt(self.gh, 7)

    def post(self, n: int, kind: str = "pull") -> str:
        c = self.gh.add_comment(COMMUNITY, n, AGENT, "hi")
        self.gh.threads[(COMMUNITY, n)][-1] = c = type(c)(
            c.id, c.url.replace("/issues/", f"/{kind}/"), c.author, c.body, c.created, c.node_id)
        return c.url

    def test_a_stop_in_a_review_is_listed(self) -> None:
        # @scenario reach: A stop in a pull request's review is listed
        early = self.gh.add_review(COMMUNITY, 4, "maint", "rename this")
        url = self.post(4)
        # Listed under /issues/, the thread is still read as a pull request.
        link_post(self.gh, 7, url.replace("/pull/", "/issues/"))
        for ref in ("pullrequestreview-", "discussion_r"):
            with self.subTest(ref=ref):
                self.assertTrue(listed(self.gh, self.gh.add_review(COMMUNITY, 4, "dee", "stop", ref).url))
        self.assertFalse(listed(self.gh, early.url))

    def test_a_deleted_post_lists_nothing_from_before_it(self) -> None:
        # Found by bug-hunter: with the post gone, the thread's whole past was
        # listed as replies to it.
        old = [self.gh.add_comment(COMMUNITY, 4, "maint", "first"), self.gh.add_review(COMMUNITY, 4, "maint", "nit")]
        self.gh.add_comment(COMMUNITY, 4, "maint", "second")
        link_post(self.gh, 7, self.post(4))
        new = [self.gh.add_comment(COMMUNITY, 4, "dee", "stop"), self.gh.add_review(COMMUNITY, 4, "dee", "stop")]
        self.gh.deleted.add(self.gh.threads[(COMMUNITY, 4)][2].id)
        self.assertEqual([listed(self.gh, c.url) for c in [*old, *new]], [False, False, True, True])

    def test_an_old_review_in_a_deleted_posts_thread_is_called_no_reply(self) -> None:
        # Found by bug-hunter: with no comment before the post, nothing tells
        # the old review from a reply, so the hint must say only "maybe".
        old = self.gh.add_review(COMMUNITY, 4, "maint", "nit")
        link_post(self.gh, 7, url := self.post(4))
        self.gh.deleted.add(self.gh.threads[(COMMUNITY, 4)][0].id)
        self.assertIn(f"- {old.url} by maint (in the thread of {url}, since deleted: maybe a reply to it)", run(self.gh, "run").out)

    def test_a_review_in_the_second_of_the_post_is_listed(self) -> None:
        link_post(self.gh, 7, self.post(4))
        c = self.gh.add_review(COMMUNITY, 4, "dee", "stop")
        self.gh.reviews[(COMMUNITY, 4)] = [replace(c, created=self.gh.threads[(COMMUNITY, 4)][0].created)]
        self.assertTrue(listed(self.gh, c.url))

    def test_a_pull_request_with_no_comments_has_its_reviews_read(self) -> None:
        self.gh.add_issue(COMMUNITY, 4, "a change", author=AGENT)
        link_post(self.gh, 7, f"https://github.com/{COMMUNITY}/pull/4")
        c = self.gh.add_review(COMMUNITY, 4, "dee", "stop")
        r = run(self.gh, "run")
        self.assertIn(f"- {c.url} by dee", r.out)
        self.assertEqual(r.commands, [])

    def test_a_deleted_issue_reach_opened_is_harm(self) -> None:
        link_post(self.gh, 7, f"https://github.com/{COMMUNITY}/issues/4")
        self.assertIn("- Deleted issue, seen ", run(self.gh, "run").text_for("issue", "edit", " 7 "))

    def test_every_command_takes_a_review(self) -> None:
        link_post(self.gh, 7, url := self.post(4))
        self.gh.add_issue(REACH, 30, "# reach opt-outs\n", ("reach-opt-outs",))
        self.gh.add_issue(REACH, 40, "# reach dismissals\n", ("reach-dismissed",))
        for ref in ("pullrequestreview-", "discussion_r"):
            for argv in (["dismiss", "--comment"], ["opt-out", "--who", f"dee-{ref}", "--link"], ["harm", "--post", url, "--reply"]):
                with self.subTest(ref=ref, argv=argv[0]):
                    c = self.gh.add_review(COMMUNITY, 4, "dee", "stop", ref)
                    r = run(self.gh, *argv, c.url)
                    self.assertEqual(r.code, 0, r.err)
                    if argv[0] == "harm":
                        self.gh.items[(REACH, 7)].body = r.text_for("issue", "edit", " 7 ")
                        self.assertEqual(len(run(self.gh, *argv, c.url).commands), 0)
                    else:
                        self.gh.add_comment(REACH, 40 if argv[0] == "dismiss" else 30, AGENT, r.text_for("issue", "comment"))
                    self.assertEqual(listed(self.gh, c.url), argv[0] == "harm")

    def test_a_comments_id_marks_no_review_handled(self) -> None:
        # GitHub numbers comments and reviews separately, so two may share an id.
        link_post(self.gh, 7, self.post(4))
        c = self.gh.add_review(COMMUNITY, 4, "dee", "stop")
        self.gh.add_comment(REACH, 1, AGENT, f"`https://github.com/x/y/issues/1#issuecomment-{c.id}`")
        self.assertTrue(listed(self.gh, c.url))

    def test_a_review_is_no_post(self) -> None:
        c = self.gh.add_review(COMMUNITY, 4, "dee", "stop", "discussion_r")
        # A review that someone adds by hand to an attempt's posts stops no run.
        link_post(self.gh, 7, c.url)
        self.assertEqual(run(self.gh, "run").code, 0)
        r = run(self.gh, "record-post", "--attempt", "7", "--url", c.url)
        self.assertEqual((r.code, r.commands), (1, []))

    def test_a_thread_that_cannot_be_read_stops_no_run(self) -> None:
        # @scenario reach: A thread that cannot be read stops no run
        for n in (4, 5):
            link_post(self.gh, 7, self.post(n))
        reply = self.gh.add_comment(COMMUNITY, 5, "dee", "stop")
        self.gh.refused.add((COMMUNITY, 4))
        r = run(self.gh, "run")
        self.assertEqual(r.code, 0, r.err)
        self.assertEqual(r.out.count(f"Note: https://github.com/{COMMUNITY}/pull/4 could not be read"), 1, r.out)
        self.assertIn(f"- {reply.url} by dee", r.out)

    def test_a_thread_holding_two_posts_is_read_once(self) -> None:
        for _ in range(2):
            link_post(self.gh, 7, self.post(4))
        run(self.gh, "run")
        self.assertEqual(self.gh.reads, [(COMMUNITY, 4)])


class Reads(unittest.TestCase):
    def test_all_comments_are_sorted_by_thread(self) -> None:
        def c(n: int, i: int) -> dict[str, object]:
            return {"id": i, "issue_url": f"https://api.github.com/repos/o/r/issues/{n}", "body": "x",
                    "html_url": f"https://github.com/o/r/issues/{n}#issuecomment-{i}", "user": {"login": "a"}}
        gh = Canned({"o/r/issues/comments": (0, json.dumps([[c(4, 1), c(12, 2)], [c(4, 3)]]), "")})
        self.assertEqual({n: [x.ref for x in cs] for n, cs in gh.all_comments("o/r").items()},
                         {4: ["issuecomment-1", "issuecomment-3"], 12: ["issuecomment-2"]})

    def test_review_comments_leave_out_a_review_with_no_text(self) -> None:
        def c(ref: str, body: str, when: str) -> dict[str, object]:
            return {"id": 1, "html_url": f"https://github.com/o/r/pull/4#{ref}", "body": body, when: "2026-12-01T00:00:00Z"}
        gh = Canned({"pulls/4/reviews": (0, json.dumps([[c("pullrequestreview-1", "", "submitted_at"),
                                                         c("pullrequestreview-2", "stop", "submitted_at")]]), ""),
                     "pulls/4/comments": (0, json.dumps([[c("discussion_r1", "no", "created_at")]]), "")})
        self.assertEqual([(x.ref, x.created) for x in gh.review_comments("o/r", 4)],
                         [("pullrequestreview-2", "2026-12-01T00:00:00Z"), ("discussion_r1", "2026-12-01T00:00:00Z")])
        self.assertEqual(Canned({}).review_comments("o/r", 4), [])

    def test_each_kind_of_comment_is_read_at_its_own_address(self) -> None:
        for ref, path in (("issuecomment-9", "repos/o/r/issues/comments/9"), ("discussion_r9", "repos/o/r/pulls/comments/9"),
                          ("pullrequestreview-9", "repos/o/r/pulls/4/reviews/9")):
            with self.subTest(ref=ref):
                gh = Canned({})
                gh.comment("o/r", 4, ref)
                self.assertEqual(gh.calls, [["api", path]])

    def test_a_labelled_pull_request_is_no_issue_of_reachs(self) -> None:
        # Found by bug-hunter: a run listed every comment in it.
        e = {"event": "labeled", "label": {"name": "reach"}, "issue": {"number": 4, "pull_request": {"url": "u"}}}
        self.assertEqual(Canned({"issues/events": (0, json.dumps([[e]]), "")}).labelled_ever("o/r", "reach"), [])

    def test_events_and_pull_requests_are_read_once(self) -> None:
        p = {"number": 5, "html_url": "u", "state": "closed", "merged_at": "2026-12-01T00:00:00Z"}
        pulls = [[{**p, "head": {"ref": "reach/kind-x-1", "repo": {"full_name": "O/R"}}},
                  {**p, "number": 6, "merged_at": None, "head": {"ref": "b", "repo": {"full_name": "o/r"}}},
                  {**p, "number": 4, "head": {"ref": "reach/kind-x-1", "repo": {"full_name": "eve/r"}}},
                  {**p, "number": 3, "head": {"ref": "reach/kind-x-1", "repo": None}}]]
        gh = Canned({"issues/events": (0, "[[]]", ""), "pulls?state=all": (0, json.dumps(pulls), "")})
        for _ in range(2):
            gh.labelled_ever("o/r", "reach")
            gh.labelled_by_opener("o/r", "reach-join")
            self.assertEqual([(x.number, x.branch, x.merged) for x in gh.pulls("o/r")],
                             [(5, "reach/kind-x-1", True), (6, "b", False)])
        self.assertEqual(len(gh.calls), 2)


if __name__ == "__main__":
    unittest.main()
