"""Tests of which writers' comments on the opt-out list count."""

import json
import unittest
from dataclasses import replace

from fake_reach import AGENT, COMMUNITY, REACH, FakeGitHub, add_attempt, run
from reach_gh import Access
from reach_model import join_body, opt_out_comment
from test_reach_gh import Canned

ENTRY = "Opted out: {}\n\nLink: https://github.com/x/y/issues/1#issuecomment-2\n"


class Entries(unittest.TestCase):
    def setUp(self) -> None:
        self.gh = FakeGitHub()
        add_attempt(self.gh, 7)
        self.gh.add_issue(COMMUNITY, 3, "a thread", author="maint")
        self.gh.add_issue(REACH, 30, "# reach opt-outs\n", ("reach-opt-outs",))

    def refused(self, who: str = "dana") -> bool:
        draft = run(self.gh, "check").dir / "d.md"
        draft.write_text("Hello.")
        r = run(self.gh, "post", "--attempt", "7", "--to", f"https://github.com/{COMMUNITY}/issues/3", "--file", str(draft),
                "--to-account", who)
        assert r.code == 0 or "opted out" in r.err or "on the opt-out list" in r.err, r.err
        return r.code == 1

    def enter(self, writer: str, who: str = "dana") -> str:
        return self.gh.add_comment(REACH, 30, writer, ENTRY.format(who)).url

    def act(self, command: str, url: str, *argv: str) -> None:
        """Runs `dismiss` or `opt-out` on the comment, and posts what it plans."""
        r = run(self.gh, command, *argv, "--comment" if command == "dismiss" else "--link", url)
        assert r.code == 0, r.err
        self.gh.add_comment(REACH, 1 if command == "dismiss" else 30, AGENT, r.text_for("issue", "comment"))

    def test_a_strangers_entry_for_someone_else_does_not_count(self) -> None:
        # @scenario reach: A stranger's entry for someone else does not count
        for who in (COMMUNITY, "dana"):
            url = self.enter("eve", who)
            self.assertFalse(self.refused())
            self.assertIn(f"- {url} by eve", run(self.gh, "run").out)

    def test_a_persons_entry_for_themselves_counts(self) -> None:
        # @scenario reach: A person's entry for themselves counts
        self.enter("Dana")
        self.enter("eve", "ben")
        self.assertTrue(self.refused())
        self.assertFalse(self.refused("ben"))

    def test_a_maintainers_entry_outlasts_their_access(self) -> None:
        # @scenario reach: A maintainer's entry outlasts their access
        self.gh.writers = {"maya"}
        url = self.enter("Maya")
        self.assertTrue(self.refused())
        self.assertIn(f"- {url} by Maya", run(self.gh, "run").out)
        self.act("opt-out", url, "--who", "dana")
        self.gh.writers = set()
        self.assertTrue(self.refused())
        self.assertNotIn(url, run(self.gh, "run").out)

    def test_a_maintainers_entry_counts_though_dismissed(self) -> None:
        self.gh.writers = {"maya"}
        self.act("dismiss", self.enter("maya"))
        self.assertTrue(self.refused())

    def test_a_deleted_accounts_entry_counts_until_judged(self) -> None:
        # @scenario reach: A deleted account's entry counts until it is judged
        url = self.enter("ghost")
        self.assertTrue(self.refused())
        self.assertIn(url, run(self.gh, "run").out)
        # A stranger's comment linking the entry judges nothing.
        self.gh.add_comment(REACH, 1, "eve", url)
        self.assertTrue(self.refused())
        self.act("dismiss", url)
        self.assertFalse(self.refused())
        self.act("opt-out", self.enter("ghost"), "--who", "dana")
        self.assertTrue(self.refused())

    def test_opt_outs_count_after_a_join_issue_is_deleted(self) -> None:
        # @scenario reach: Opt-outs still count after a join issue is deleted
        self.gh.add_issue(REACH, 8, join_body("old-agent[bot]", REACH), ("reach-join",), is_open=False)
        url = self.enter("old-agent[bot]")
        self.assertTrue(self.refused())
        # GitHub drops a deleted issue's events along with it.
        del self.gh.items[(REACH, 8)]
        self.gh.gone.add((REACH, 8))
        self.gh.events = [e for e in self.gh.events if e[1] != 8]
        self.assertTrue(self.refused())
        self.assertIn(url, run(self.gh, "run").out)

    def test_a_dismissal_counts_after_the_join_issues_opener_is_deleted(self) -> None:
        # Found by bug-hunter: once that account was deleted, a dismissed
        # entry counted again, and since it was dismissed, no run listed it.
        for writer in ("ghost", "old-agent[bot]"):
            url = self.enter(writer, "ben")
            self.act("dismiss", url)
        self.gh.items[(REACH, 1)] = replace(self.gh.items[(REACH, 1)], author="ghost")
        self.gh.add_issue(REACH, 8, join_body(AGENT, REACH), ("reach-join",), author=AGENT)
        self.assertFalse(self.refused("ben"))

    def test_a_deleted_accounts_entry_for_ghost_can_be_dismissed(self) -> None:
        # Found by bug-hunter: the entry counted as one by the account it
        # names, even once dismissed. It blocked every thread that any
        # deleted account opened.
        url = self.enter("ghost", "ghost")
        self.act("dismiss", url)
        self.assertFalse(self.refused("ghost"))

    def test_a_link_in_any_issue_of_reachs_judges_an_entry(self) -> None:
        # Found by bug-hunter: a link in an attempt's issue took the entry
        # off the list to judge, yet it went on counting.
        self.gh.add_comment(REACH, 7, AGENT, self.enter("ghost"))
        self.assertFalse(self.refused())

    def test_no_one_opts_out_ghost(self) -> None:
        # Found by bug-hunter: it stopped posts in every thread a deleted
        # account opened, and could not be undone.
        c = self.gh.add_comment(REACH, 1, "ghost", "stop")
        r = run(self.gh, "opt-out", "--who", "Ghost", "--link", c.url)
        self.assertEqual(r.code, 1)
        self.assertIn(f"`dismiss` {c.url}", r.err)

    def test_an_agents_entry_counts_though_linked(self) -> None:
        self.gh.add_issue(REACH, 8, join_body("old-agent[bot]", REACH), ("reach-join",))
        self.gh.add_comment(REACH, 1, AGENT, self.enter("old-agent[bot]"))
        self.assertTrue(self.refused())

    def test_an_entry_recorded_for_another_name_is_judged(self) -> None:
        self.act("opt-out", self.enter("ghost"), "--who", "ben")
        self.assertFalse(self.refused())
        self.assertTrue(self.refused("ben"))

    def test_logins_match_in_any_case(self) -> None:
        self.enter("dana", "Dana")
        self.assertTrue(self.refused("dana"))
        url = self.enter("ghost", "ben")
        self.gh.add_comment(REACH, 1, AGENT.upper(), url)
        self.assertFalse(self.refused("ben"))

    def test_another_agents_entry_counts(self) -> None:
        self.gh.add_issue(REACH, 8, join_body("old-agent[bot]", REACH), ("reach-join",), is_open=False)
        self.enter("Old-Agent[bot]")
        self.gh.who = Access("new-agent[bot]", ())
        self.assertTrue(self.refused())
        r = run(self.gh, "opt-out", "--who", "dana", "--link", "https://github.com/x/y/issues/1#issuecomment-9")
        self.assertEqual(r.commands, [])
        self.assertIn("`dismiss` https://github.com/x/y/issues/1#issuecomment-9", r.out)

    def test_an_entry_is_read_from_a_run_of_opt_out(self) -> None:
        self.gh.add_comment(REACH, 30, AGENT, opt_out_comment("dana", "https://github.com/x/y/issues/1#issuecomment-2", REACH))
        self.assertTrue(self.refused())


class Access_(unittest.TestCase):
    def test_who_can_write(self) -> None:
        for permission, can in (("admin", True), ("maintain", True), ("write", True), ("triage", False), ("read", False),
                                ("none", False)):
            with self.subTest(permission=permission):
                gh = Canned({"collaborators/a%5Bbot%5D/permission": (0, json.dumps({"permission": permission}), "")})
                self.assertEqual([gh.can_write("o/r", "a[bot]") for _ in "ab"], [can, can])
        self.assertFalse(Canned({}).can_write("o/r", "gone"))


if __name__ == "__main__":
    unittest.main()
