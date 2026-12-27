"""Tests of the join issue's list of reach agents."""

import unittest

from fake_reach import AGENT, COMMUNITY, REACH, FakeGitHub, add_attempt, hook_problems, proposal, run
from reach_gh import Access
from reach_model import join_body, opt_out_comment
from reach_text import NOT_A_QUESTION, section_lines

SECOND = "second-agent[bot]"


def agents(text: str) -> list[str]:
    return [line for line in section_lines(text, "Agents") or [] if line.startswith("- ")]


def apply_listing(gh: FakeGitHub, *argv: str) -> None:
    """Runs the command, and makes the edit it plans to the join issue."""
    r = run(gh, *argv)
    assert r.code == 0, r.err
    gh.items[(REACH, 1)].body = r.text_for("issue", "edit", " 1 ")


class Listed(unittest.TestCase):
    def setUp(self) -> None:
        self.gh = FakeGitHub()
        add_attempt(self.gh, 7, ways=("try it | 5 minutes | shell",))

    def test_another_agents_reply_is_recognized(self) -> None:
        # @scenario reach: Another agent's reply is recognized
        # The second account opened no attempt and posted for none.
        ana = self.gh.add_comment(REACH, 1, "ana", "I would like to help")
        self.gh.who = Access(SECOND, ())
        text = run(self.gh, "reply", "--comment", ana.url).text_for("issue", "comment")
        apply_listing(self.gh, "reply", "--comment", ana.url)
        reply = self.gh.add_comment(REACH, 1, SECOND, text)
        self.gh.who = Access(AGENT, ())
        out = run(self.gh, "run").out
        self.assertNotIn(f"- {reply.url} by", out)
        self.assertNotIn(f"- {ana.url} by", out)

    def test_an_account_is_listed_before_its_first_post(self) -> None:
        # @scenario reach: An account is listed before its first post
        ana = self.gh.add_comment(REACH, 1, "ana", "I would like to help")
        self.gh.add_issue(REACH, 30, "# reach opt-outs\n", ("reach-opt-outs",))
        self.gh.add_issue(REACH, 40, "# reach dismissals\n", ("reach-dismissed",))
        self.gh.who = Access(SECOND, ())
        for argv in (["run"], ["reply", "--comment", ana.url], ["dismiss", "--comment", ana.url], proposal(thing="other"),
                     ["opt-out", "--who", "dee", "--link", ana.url]):
            with self.subTest(argv=argv[0]):
                r = run(self.gh, *argv)
                self.assertEqual(r.code, 0, r.err)
                self.assertTrue(r.commands[0].startswith("gh issue edit 1 "), r.commands)
                self.assertEqual(agents(r.text_for("issue", "edit", " 1 ")), [f"- {AGENT}", f"- {SECOND}"])
                self.assertEqual(hook_problems(r, r.commands[0]), [])
        apply_listing(self.gh, "run")
        self.assertEqual(run(self.gh, "run").commands, [])

    def test_a_plan_with_no_steps_lists_no_one(self) -> None:
        self.gh.who = Access(SECOND, ())
        self.assertEqual(run(self.gh, "check").commands, [])

    def test_a_closed_join_issues_list_still_counts(self) -> None:
        # @scenario reach: A closed join issue's list still counts
        self.gh.items[(REACH, 1)].body = join_body(SECOND, REACH)
        self.gh.items[(REACH, 1)].open = False
        theirs = self.gh.add_comment(REACH, 7, SECOND, "Here is a way to help.")
        r = run(self.gh, "run")
        self.assertEqual(agents(r.text_for("issue", "create")), [f"- {AGENT}"])
        self.assertNotIn(theirs.url, r.out)

    def test_a_listed_account_opens_no_join_issue_outside_a_run(self) -> None:
        self.gh.items[(REACH, 1)].open = False
        c = self.gh.add_comment(REACH, 7, "ana", "I would like to help")
        self.assertEqual(len(run(self.gh, "reply", "--comment", c.url).commands), 1)

    def test_a_strangers_issue_labelled_reach_join_is_no_join_issue(self) -> None:
        # @scenario reach: A stranger's issue labelled `reach-join` lists no agent
        # A person labelled eve's issue. If reach trusted the list in it, dee's
        # complaint would pass for a reach agent's comment, and go unlisted.
        self.gh.add_issue(REACH, 9, join_body("dee", REACH), ("reach-join",), author="eve", labelled_by="maint")
        dee = self.gh.add_comment(REACH, 7, "dee", "this is spam")
        self.assertIn(f"- {dee.url} by dee", run(self.gh, "run").out)

    def test_a_hand_edited_list_stops_no_run(self) -> None:
        for lines in ("- \n- li and ana\n* ben\nno list at all", "", f"- {AGENT.upper()}  "):
            with self.subTest(lines=lines):
                self.gh.items[(REACH, 1)].body = f"# Join reach\n\n## Agents\n\n{lines}\n\n{NOT_A_QUESTION}\n"
                r = run(self.gh, "run")
                self.assertEqual(r.code, 0, r.err)
                if AGENT.upper() in lines:
                    self.assertEqual(r.commands, [])
                else:
                    self.assertIn(f"- {AGENT}", agents(r.text_for("issue", "edit", " 1 ")))

    def test_an_open_fence_above_the_list_is_reported_not_added_to(self) -> None:
        # Below an open code fence, no section is read, so a line added there
        # would list no one, and each plan would add another.
        self.gh.items[(REACH, 1)].body = "# Join reach\n\n```\nreach run\n"
        r = run(self.gh, "run")
        self.assertEqual((r.code, r.commands), (0, []), r.err)
        self.assertIn("#1's body holds a code fence that never closes", r.out)
        ana = self.gh.add_comment(REACH, 7, "ana", "I would like to help")
        r = run(self.gh, "reply", "--comment", ana.url)
        self.assertEqual((r.code, r.commands), (1, []))
        self.assertIn("#1's body holds a code fence that never closes", r.err)

    def test_an_account_whose_listing_was_lost_is_listed_again(self) -> None:
        # Two accounts read the body, then each saves it with its own name
        # added, so the second save drops the first account's name.
        before = self.gh.items[(REACH, 1)].body
        for login in ("third[bot]", SECOND):
            self.gh.items[(REACH, 1)].body = before
            self.gh.who = Access(login, ())
            apply_listing(self.gh, "run")
        self.gh.who = Access("third[bot]", ())
        apply_listing(self.gh, "run")
        self.assertEqual(agents(self.gh.items[(REACH, 1)].body), [f"- {AGENT}", f"- {SECOND}", "- third[bot]"])

    def test_a_login_with_capitals_is_one_account(self) -> None:
        self.gh.who = Access("Reach-Bot", ())
        apply_listing(self.gh, "run")
        self.assertEqual(run(self.gh, "run").commands, [])
        add_attempt(self.gh, 8, thing="other", agent="Reach-Bot")
        self.gh.add_issue(COMMUNITY, 3, "a thread", author="maint")
        post = self.gh.add_comment(COMMUNITY, 3, "Reach-Bot", "hi").url
        self.gh.items[(REACH, 7)].body += f"\n## Posts\n\n- {post} by Reach-Bot\n\n{NOT_A_QUESTION}\n"
        reply = self.gh.add_comment(COMMUNITY, 3, "dee", "this is spam")
        r = run(self.gh, "harm", "--post", post, "--reply", reply.url)
        self.assertEqual([c.split()[3] for c in r.commands], ["7", "8"])
        self.gh.items[(COMMUNITY, 3)].locked = "spam"
        r = run(self.gh, "run")
        self.assertEqual([c.split()[3] for c in r.commands if "edit" in c], ["7", "8"])

    def test_an_unlisted_login_with_capitals_knows_its_own_comment(self) -> None:
        mine = self.gh.add_comment(REACH, 7, "Reach-Bot", "Here is a way to help.")
        self.gh.who = Access("Reach-Bot", ())
        self.assertNotIn(mine.url, run(self.gh, "run").out)

    def test_the_first_account_opens_the_list_before_an_opt_out(self) -> None:
        gh = FakeGitHub(join_issue=False)
        gh.add_issue(REACH, 30, "# reach opt-outs\n", ("reach-opt-outs",))
        link = f"https://github.com/{COMMUNITY}/issues/3#issuecomment-5"
        r = run(gh, "opt-out", "--who", "dee", "--link", link)
        self.assertEqual(agents(r.text_for("issue", "create")), [f"- {AGENT}"])
        self.assertEqual(r.text_for("issue", "comment"), opt_out_comment("dee", link, REACH))


if __name__ == "__main__":
    unittest.main()
