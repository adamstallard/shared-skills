"""Tests of reading a kind file and of kind-pr writing one.

kind_fields reads a field only from a line that is exactly
`Window: <days>` or `Reward: <text>`, and refuses a file without exactly
one `Window:` line. kind-pr builds the kind file from its arguments.

An `@scenario` comment names the scenario of the reach spec that its test
checks; spec-trace fails when no scenario has that name."""

import unittest
from pathlib import Path

from fake_reach import COMMUNITY, REACH, TODAY, FakeGit, FakeGitHub, add_attempt, proposal, run
from reach_gh import Pull
from reach_model import MAX_DAYS, Refused, kind_fields
from test_reach import join_ready, ready_to_post

MALFORMED = {
    "no Window line": "# k\n\nOffer a badge.\n",
    "a space before the colon": "Window : 45\n",
    "a window in weeks": "Window: 2 weeks\n",
    "a second Window line": "Window: 45\nWindow: 60\n",
    "a second Reward line": "Window: 45\nReward: a badge\nReward: a mug\n",
    "a reward of zero-width spaces": "Window: 45\nReward: \u200b\u200b\n",
    "a reward of a Hangul filler": "Window: 45\nReward: \u3164\n",
    "bytes that are not UTF-8": "Window: 45\n\udcff\n",
    "the lowest byte that is not UTF-8": "Window: 45\n\udc80\n",
    "a NEL line break before Window": "# k\x85Window: 45\n",
    "a U+2028 line break before Window": "# k\u2028Window: 45\n",
    "a U+2029 line break before Reward": "Window: 45\n# k\u2029Reward: a badge\n",
}


class KindGate(unittest.TestCase):
    def test_each_malformed_form_is_refused(self) -> None:
        for what, text in MALFORMED.items():
            with self.subTest(what), self.assertRaises(Refused):
                kind_fields(text)

    def test_only_exact_field_lines_are_read(self) -> None:
        self.assertEqual(kind_fields("# k\n\nWindow: 45\nReward: a badge\n"), (45, "a badge"))
        # Lines that look like fields in other markup are description text.
        self.assertEqual(kind_fields("# k\n\n**Window**: 90\n- Reward: a mug\n<b>Window</b>: 60\nWindow: 45\n"),
                         (45, None))

    def test_a_reward_of_an_emoji_shows_and_is_kept(self) -> None:
        # Found by bug-hunter: a reward of one emoji was refused as showing nothing.
        self.assertEqual(kind_fields("Window: 30\nReward: \U0001F3C5\n"), (30, "\U0001F3C5"))

    def test_a_reward_is_read_without_its_surrounding_spaces(self) -> None:
        self.assertEqual(kind_fields("Window: 30\nReward:   a badge  \n"), (30, "a badge"))

    def kind_pr(self, description: bytes, *extra: str) -> tuple[int, str, str]:
        """kind-pr's exit code, its error and the kind file it committed."""
        gh = FakeGitHub()
        add_attempt(gh, 7, waiting=TODAY, kind="referral-badge")
        f = Path(run(gh, "check").dir / "description.md")
        f.write_bytes(description)
        git = FakeGit()
        r = run(gh, "kind-pr", "--attempt", "7", "--description-file", str(f), *extra, git=git)
        return r.code, r.err, git.commits[0][2] if git.commits else ""

    def test_kind_pr_builds_the_kind_file_from_its_arguments(self) -> None:
        code, err, text = self.kind_pr(b"Offer a badge.\n")
        self.assertEqual(code, 0, err)
        self.assertEqual(text, "# referral-badge\n\nWindow: 30\n\nOffer a badge.\n")
        code, err, text = self.kind_pr(b"Offer a badge.\n", "--window", "45", "--reward", "the referrer earns a badge")
        self.assertEqual(code, 0, err)
        self.assertEqual(text, "# referral-badge\n\nReward: the referrer earns a badge\nWindow: 45\n\nOffer a badge.\n")
        self.assertEqual(kind_fields(text), (45, "the referrer earns a badge"))

    def test_kind_pr_refuses_a_field_in_the_description(self) -> None:
        # @scenario reach: A field in a kind's description is refused
        for line in (b"Window: 45", b"Reward: a mug"):
            with self.subTest(line):
                code, err, text = self.kind_pr(b"Offer a badge.\n" + line + b"\n")
                self.assertEqual(code, 1, text)
                self.assertIn("--window", err)
                self.assertEqual(text, "")

    def test_kind_pr_refuses_bad_arguments(self) -> None:
        for description, extra, says in (
                (b"\n \n", (), "empty"),
                (b"Offer a badge.\n\xff\n", (), "not UTF-8"),
                (b"Offer a badge.\n", ("--window", "0"), "from 1 to"),
                (b"Offer a badge.\n", ("--window", "-5"), "from 1 to"),
                (b"Offer a badge.\n", ("--reward", "a badge\nWindow: 90"), "line break"),
                (b"Offer a badge.\n", ("--reward", "a badge\u2028Window: 90"), "line break"),
                (b"Offer a badge.\n", ("--reward", "\u200b"), "shows nothing")):
            with self.subTest(says=says, extra=extra):
                code, err, text = self.kind_pr(description, *extra)
                self.assertEqual(code, 1, text)
                self.assertIn(says, err)
                self.assertEqual(text, "")

    def test_kind_pr_reads_back_the_window_it_writes(self) -> None:
        # Found by bug-hunter: a window of 8 or more digits was written as
        # given and read back as 9999999.
        code, err, text = self.kind_pr(b"Offer a badge.\n", "--window", "123456789")
        self.assertEqual(code, 1, text)
        self.assertIn("from 1 to 9999999", err)
        self.assertEqual(text, "")

    def test_description_markup_cannot_hide_the_fields(self) -> None:
        # Found by bug-hunter: an open HTML comment or code fence at the end
        # of the description hid the fields after it in GitHub's rendered view.
        for opener in ("<!--", "```"):
            with self.subTest(opener):
                code, err, text = self.kind_pr(f"Offer a badge.\n{opener}\n".encode(), "--reward", "a badge")
                self.assertEqual(code, 0, err)
                self.assertLess(text.index("Window: 30"), text.index(opener))
                self.assertLess(text.index("Reward: a badge"), text.index(opener))

    def test_a_description_that_shows_nothing_is_refused(self) -> None:
        # Found by bug-hunter: a description of only a BOM or a zero-width
        # space passed the empty check.
        for description in ("\ufeff".encode(), "\u200b\n".encode()):
            with self.subTest(description):
                code, err, text = self.kind_pr(description)
                self.assertEqual(code, 1, text)
                self.assertIn("empty", err)

    def test_a_near_field_line_is_description_wherever_it_is(self) -> None:
        # Found by bug-hunter: kind-pr wrongly refused `Window: 5 `, with a
        # trailing space, as a field when it was the description's last line.
        # It is description wherever it sits.
        for description in (b"Offer a badge.\nWindow: 5 \n", b"Window: 5 \nOffer a badge.\n"):
            with self.subTest(description):
                code, err, text = self.kind_pr(description)
                self.assertEqual(code, 0, err)
                self.assertIn("Window: 5 \n", text)

    def test_kind_pr_accepts_the_window_bounds(self) -> None:
        for window in (1, MAX_DAYS):
            with self.subTest(window):
                code, err, text = self.kind_pr(b"Offer a badge.\n", "--window", str(window))
                self.assertEqual(code, 0, err)
                self.assertEqual(kind_fields(text)[0], window)

    def test_kind_pr_refuses_an_attempt_that_is_not_open_and_waiting(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7, waiting=TODAY, kind="referral-badge", is_open=False)
        f = Path(run(gh, "check").dir / "description.md")
        f.write_text("Offer a badge.\n")
        r = run(gh, "kind-pr", "--attempt", "7", "--description-file", str(f), git=FakeGit())
        self.assertEqual(r.code, 1, r.out)
        self.assertIn("not an open attempt waiting", r.err)

    def test_kind_pr_refuses_a_second_pull_request(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7, waiting=TODAY, kind="referral-badge")
        gh.pulls[(REACH, "reach/kind-referral-badge-7")] = [Pull(12, f"https://github.com/{REACH}/pull/12", "open", False)]
        f = Path(run(gh, "check").dir / "description.md")
        f.write_text("Offer a badge.\n")
        git = FakeGit()
        r = run(gh, "kind-pr", "--attempt", "7", "--description-file", str(f), git=git)
        self.assertEqual(r.code, 1, r.out)
        self.assertIn("exists already", r.err)
        self.assertEqual(git.commits, [])

    def test_a_reward_with_html_is_refused(self) -> None:
        # Found by bug-hunter: a tag such as `<details>` in the reward hid the
        # `Window:` field below it in GitHub's rendered view.
        code, err, text = self.kind_pr(b"Offer a badge.\n", "--reward", "<details a badge")
        self.assertEqual(code, 1, text)
        self.assertEqual(text, "")
        code, err, text = self.kind_pr(b"Offer a badge.\n", "--reward", "5 -> 10 points")
        self.assertEqual(code, 0, err)

    def test_a_reward_with_an_at_is_refused(self) -> None:
        # Found by bug-hunter: kind-pr accepted a reward holding `@`, also
        # one where a fence marker such as ``` comes before the `@`, and then
        # every post for the kind was refused.
        for reward in ("a badge from @octocat", "``` @octocat", "~~~ cc @octocat"):
            with self.subTest(reward):
                code, err, text = self.kind_pr(b"Offer a badge.\n", "--reward", reward)
                self.assertEqual(code, 1, text)
                self.assertIn("`@`", err)

    def test_a_malformed_window_keeps_an_attempt_waiting(self) -> None:
        # @scenario reach: A malformed window keeps an attempt waiting
        # The kind file's `Window:` line has a space before its colon: the run
        # starts nothing and says to add or fix the line.
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7, waiting=TODAY, kind="referral-badge")
        gh.files[(REACH, "reach/kinds/referral-badge.md")] = "# referral-badge\n\nWindow : 45\n"
        r = run(gh, "run")
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("#7 keeps waiting", r.out)
        self.assertIn("`Window: <days>`", r.out)
        self.assertNotIn("Status: started", "".join(r.texts))

    def test_a_malformed_kind_file_lets_no_attempt_open_or_post(self) -> None:
        # @scenario reach: A malformed kind file lets no attempt open or post
        for text, says in (
                ("Window: 45\n\udcff\n", "save it as UTF-8"),
                ("# k\x85Window: 45\n", "use only plain line breaks"),
                ("Window: 45\nWindow: 60\n", "keep one"),
                ("Window: 45\nReward: a badge\nReward: a mug\n", "keep one"),
                ("Window: 45\nReward: \u200b\n", "name the reward")):
            gh = FakeGitHub()
            ready_to_post(gh)
            f = Path(run(gh, "check").dir / "post.md")
            f.write_text("Hello.\n")
            for argv in (proposal(thing="another tool"),
                         ["post", "--attempt", "7", "--to", f"https://github.com/{COMMUNITY}/issues/3", "--file", str(f)]):
                with self.subTest(text=text, command=argv[0]):
                    gh.files[(REACH, "reach/kinds/share-line.md")] = "Window: 45\n"
                    self.assertEqual(run(gh, *argv).code, 0)
                    gh.files[(REACH, "reach/kinds/share-line.md")] = text
                    r = run(gh, *argv)
                    self.assertEqual((r.code, r.commands), (1, []))
                    self.assertIn(says, r.err)


if __name__ == "__main__":
    unittest.main()
