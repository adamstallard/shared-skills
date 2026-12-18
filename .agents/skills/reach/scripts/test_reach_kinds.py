"""Tests of kind_fields, the only gate for a kind file: it refuses a
malformed one, reads a well-formed one, and kind-pr and run act on its
refusal."""

import unittest
from pathlib import Path

from fake_reach import REACH, TODAY, FakeGitHub, add_attempt, run
from reach_model import Refused, kind_fields
from test_reach import join_ready

MALFORMED = {
    "a byte order mark before Window": "\ufeffWindow: 45\n",
    "a space before the colon": "Window : 45\n",
    "a zero-width space in the name": "Win\u200bdow: 45\n",
    "a reward of zero-width spaces": "Reward: \u200b\u200b\n",
    "a reward of a Hangul filler": "Reward: \u3164\n",
    "a byte order mark before Reward": "\ufeffReward: a badge\n",
    "bytes that are not UTF-8": "Window: 45\n\udcff\n",
    "the lowest byte that is not UTF-8": "Window: 45\n\udc80\n",
    "an empty Window line": "Window:\n45 days\n",
    "an empty bold Window line": "**Window:**\n",
    "a second Window line": "Window: 45\nWindow: 60\n",
    "a unit in brackets after Window": "Window (days): 45\n",
    "a unit in fullwidth brackets after Window": "Window\uff08days\uff09: 45\n",
    "a NEL line break before Window": "# k\x85Window: 45\n",
    "a U+2028 line break in the Window line": "Window:\u2028 45\n",
    "a U+2029 line break before Reward": "# k\u2029Reward: a badge\n",
}


class KindGate(unittest.TestCase):
    def test_each_malformed_form_is_refused(self) -> None:
        for what, text in MALFORMED.items():
            with self.subTest(what), self.assertRaises(Refused):
                kind_fields(text)

    def test_blank_characters_outside_category_cf_are_refused(self) -> None:
        # Found by bug-hunter: a Hangul filler, a combining grapheme joiner,
        # a variation selector or a braille blank, before or inside a
        # field's name, made the line read as no field, so a window fell
        # back to 30 and a reward was lost.
        for text in ("\u3164Window: 45\n", "Win\u034fdow: 45\n", "Window\ufe0f: 45\n", "\u2800Window: 45\n",
                     "Re\u3164ward: a badge\n"):
            with self.subTest(text=text), self.assertRaises(Refused):
                kind_fields(text)

    def test_fullwidth_forms_of_a_field_are_refused(self) -> None:
        # Found by bug-hunter: a fullwidth colon, as a CJK input method types it, or
        # a fullwidth letter left the line unread, so the window fell back
        # to 30.
        for text in ("Window\uff1a 45\n", "\uff37indow: 45\n"):
            with self.subTest(text=text), self.assertRaises(Refused):
                kind_fields(text)

    def test_a_numbered_field_is_refused_with_the_form_to_write(self) -> None:
        # Found by bug-hunter: the refusal blamed a hidden character or a space that
        # the line did not hold.
        with self.assertRaises(Refused) as e:
            kind_fields("1. Window: 45\n")
        self.assertNotIn("hidden", str(e.exception))
        self.assertIn("on a line of its own", str(e.exception))

    def test_a_field_line_in_brackets_is_refused(self) -> None:
        # Found by bug-hunter: dropping bracketed text before the loose check
        # dropped a whole `(Window: 45)` line, so the window fell back to 30
        # and a bracketed reward was lost.
        for text in ("(Window: 45)\n", "[Window: 45]\n", "(Reward: a badge)\n", "Window [days]: 45\n"):
            with self.subTest(text=text), self.assertRaises(Refused):
                kind_fields(text)

    def test_a_reward_of_an_emoji_shows_and_is_kept(self) -> None:
        # Found by bug-hunter: a reward of one emoji was refused as showing nothing.
        self.assertEqual(kind_fields("Reward: \U0001F3C5\n"), (30, "\U0001F3C5"))

    def test_well_formed_fields_still_read(self) -> None:
        self.assertEqual(kind_fields("# k\n\nWindow: 45 days\n**Reward:** a badge\n"), (45, "a badge"))
        self.assertEqual(kind_fields("# k\n\nThe window: wide.\nReward:\n"), (30, None))
        # A line that starts with a field's name but has no colon after it is
        # prose, not a field.
        self.assertEqual(kind_fields("# k\n\nWindows close after the deadline.\nRewards come later\n"), (30, None))

    def test_kind_pr_refuses_a_file_that_is_not_utf8(self) -> None:
        gh = FakeGitHub()
        add_attempt(gh, 7, waiting=TODAY, kind="referral-badge")
        f = Path(run(gh, "check").dir / "kind.md")
        f.write_bytes(b"# referral-badge\n\nWindow: 45\n\xff\n")
        r = run(gh, "kind-pr", "--attempt", "7", "--kind-file", str(f))
        self.assertEqual(r.code, 1)
        self.assertIn("not UTF-8", r.err)

    def test_a_malformed_window_keeps_an_attempt_waiting(self) -> None:
        # @scenario reach: A malformed window keeps an attempt waiting
        # The kind file's `Window:` line has a space before its colon: the run
        # starts nothing and quotes the line.
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7, waiting=TODAY, kind="referral-badge")
        gh.files[(REACH, "reach/kinds/referral-badge.md")] = "# referral-badge\n\nWindow : 45\n"
        r = run(gh, "run")
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("#7 keeps waiting", r.out)
        self.assertIn("'Window : 45'", r.out)
        self.assertNotIn("Status: started", "".join(r.texts))

    def test_run_keeps_waiting_on_a_malformed_kind_file(self) -> None:
        gh = FakeGitHub()
        join_ready(gh)
        add_attempt(gh, 7, waiting=TODAY, kind="referral-badge")
        gh.files[(REACH, "reach/kinds/referral-badge.md")] = "\ufeffWindow: 45\n"
        r = run(gh, "run")
        self.assertEqual(r.code, 0, r.err)
        self.assertIn("#7 keeps waiting", r.out)
        self.assertNotIn("Status: started", "".join(r.texts))


if __name__ == "__main__":
    unittest.main()
