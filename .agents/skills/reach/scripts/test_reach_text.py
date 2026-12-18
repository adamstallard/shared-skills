"""Tests for reach's text rules."""

import unittest

from reach_model import opt_out_comment, parse_way, easiest_way, joins
from reach_text import (NOT_A_QUESTION, TextRefused, add_to_section, check_no_at, clean_title, close_sections,
                        fence, section_lines)


class Fence(unittest.TestCase):
    def test_longer_than_any_backtick_run(self) -> None:
        self.assertEqual(fence("a ```` b"), "`````text\na ```` b\n`````")
        self.assertEqual(fence("plain"), "```text\nplain\n```")

    def test_at_inside_fence_allowed(self) -> None:
        check_no_at(fence("ask @someone"), "q")
        with self.assertRaises(TextRefused):
            check_no_at("ask @someone", "q")


class Sections(unittest.TestCase):
    def test_line_after_list_is_outside_it(self) -> None:
        text = close_sections("# T\n\n- a\n- b")
        self.assertEqual(text, f"# T\n\n- a\n- b\n\n{NOT_A_QUESTION}\n")

    def test_closed_section_unchanged(self) -> None:
        text = f"# T\n\nx\n\n{NOT_A_QUESTION}\n"
        self.assertEqual(close_sections(text), text)

    def test_heading_in_fence_starts_no_section(self) -> None:
        text = close_sections("# T\n\n```\n# not a heading\n```")
        self.assertEqual(text.count(NOT_A_QUESTION), 1)

    def test_add_keeps_others_text(self) -> None:
        body = f"# T\n\n## Evidence\n\n- one\n\nSomeone's note.\n\n{NOT_A_QUESTION}\n"
        out = add_to_section(body, "Evidence", ["- two"])
        self.assertEqual(section_lines(out, "Evidence"), ["- one", "", "Someone's note.", "- two"])

    def test_title_loses_question_mark(self) -> None:
        self.assertEqual(clean_title("Proposed: could it share?"), "Proposed: could it share")


class Model(unittest.TestCase):
    def test_least_time_among_fitting(self) -> None:
        ways = [parse_way("write docs | 2 hours | writing"), parse_way("fix typo | 10 minutes | writing"),
                parse_way("plugin | 5 minutes | Python")]
        way = easiest_way(ways, ["writing"])
        assert way is not None
        self.assertEqual(way.task, "fix typo")
        all_way = easiest_way(ways, ["cooking"])
        assert all_way is not None
        self.assertEqual(all_way.task, "plugin")

    def test_joining(self) -> None:
        self.assertTrue(joins("How can I help?"))
        self.assertTrue(joins("I'd like to contribute"))
        self.assertFalse(joins("This helped me a lot"))

    def test_opt_out_drops_at(self) -> None:
        self.assertTrue(opt_out_comment("@dana", "https://x").startswith("Opted out: dana\n"))


if __name__ == "__main__":
    unittest.main()
