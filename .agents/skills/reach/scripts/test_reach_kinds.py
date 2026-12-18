"""Tests of reading a kind file and of kind-pr writing one.

kind_fields reads a field only from a line that is exactly
`Window: <days>` or `Reward: <text>`, and refuses a file without exactly
one `Window:` line. kind-pr adds the `Window:` line to the file it is
given, and refuses one that holds it already."""

import unittest
from pathlib import Path

from fake_reach import REACH, TODAY, FakeGit, FakeGitHub, add_attempt, run
from reach_model import Refused, kind_fields
from test_reach import join_ready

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

    def test_kind_pr_writes_the_window(self) -> None:
        for extra, line in (((), "Window: 30"), (("--window", "45"), "Window: 45")):
            gh = FakeGitHub()
            add_attempt(gh, 7, waiting=TODAY, kind="referral-badge")
            f = Path(run(gh, "check").dir / "kind.md")
            f.write_text("# referral-badge\n\nOffer a badge.\n")
            git = FakeGit()
            r = run(gh, "kind-pr", "--attempt", "7", "--kind-file", str(f), *extra, git=git)
            self.assertEqual(r.code, 0, r.err)
            self.assertEqual(git.commits[0][2], f"# referral-badge\n\nOffer a badge.\n\n{line}\n")

    def test_a_reward_is_read_without_its_surrounding_spaces(self) -> None:
        self.assertEqual(kind_fields("Window: 30\nReward:   a badge  \n"), (30, "a badge"))

    def test_kind_pr_refuses_a_window_line_in_the_file(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7, waiting=TODAY, kind="referral-badge")
        f = Path(run(gh, "check").dir / "kind.md")
        f.write_text("# referral-badge\n\nWindow: 45\n")
        r = run(gh, "kind-pr", "--attempt", "7", "--kind-file", str(f))
        self.assertEqual(r.code, 1, r.out)
        self.assertIn("--window", r.err)

    def test_kind_pr_refuses_a_file_that_is_not_utf8(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7, waiting=TODAY, kind="referral-badge")
        f = Path(run(gh, "check").dir / "kind.md")
        f.write_bytes(b"# referral-badge\n\xff\n")
        r = run(gh, "kind-pr", "--attempt", "7", "--kind-file", str(f))
        self.assertEqual(r.code, 1)
        self.assertIn("not UTF-8", r.err)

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


if __name__ == "__main__":
    unittest.main()
