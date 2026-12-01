"""Tests that SKILL.md states the rules an agent follows. A scenario about
what the agent does, rather than what a script does, is tagged on a test
that checks SKILL.md states its rule, as task 4.2 in
openspec/changes/inquisitor/tasks.md says."""

import re
import unittest
from pathlib import Path

SKILLS = Path(__file__).resolve().parents[2]


def text(skill: str = "inquisitor") -> str:
    """The skill's SKILL.md with every run of whitespace made one space, so
    a phrase matches across the file's line breaks."""
    return re.sub(r"\s+", " ", (SKILLS / skill / "SKILL.md").read_text(encoding="utf-8"))


class SkillMd(unittest.TestCase):
    def states(self, *phrases: str, skill: str = "inquisitor") -> None:
        body = text(skill)
        for phrase in phrases:
            self.assertIn(phrase, body)

    def test_filter_1_cites_and_follows_a_decision_document(self) -> None:
        # @scenario inquisitor: An answered question is not asked
        self.states("**Already answered**: an earlier answer with authority settles it: a "
                    "decision document", "Cite it and act on it.")

    def test_filters_3_and_4_decide_the_question(self) -> None:
        # @scenario inquisitor: A question with one option of merit is decided by filter 3
        # @scenario inquisitor: A cheap-to-reverse question is decided by filter 4
        self.states("**Not a real question**: fewer than two options have merit",
                    "Take your recommendation", "**Cheap to reverse**: choose one.",
                    "ask it only if none stops it")

    def test_a_required_question_gets_filters_1_and_3_only(self) -> None:
        # @scenario inquisitor: A question another skill requires is not decided by the agent
        # @scenario inquisitor: A question another skill requires is not deferred
        # @scenario inquisitor: A prose finding with only a fix of merit is fixed, not asked
        # Filter 3 still applies to such a question, so it stops one with one option of merit.
        self.states("A question that another skill requires a person to decide (spec-trace's, "
                    "for one) gets filters 1 and 3 only: its `ask` names that skill in `requires`.")

    def test_bug_hunter_runs_each_recommendation_through_the_filters(self) -> None:
        # @scenario inquisitor: A bug-hunter recommendation passes the filters
        self.states("run each recommendation through them before asking about it",
                    "a root cause", "a finding too large for the change",
                    "anything an abort left unresolved",
                    "a Step 3 property worth keeping as a permanent guard",
                    "that no filter above stops, **stop and ask the user what to do with it.",
                    skill="bug-hunter")

    def test_a_question_is_written_and_posted_at_its_privacy(self) -> None:
        # @scenario inquisitor: An organization's question in private work stays private
        # @scenario inquisitor: Private context is generalised
        self.states("**Write it at the privacy of what it concerns**: a repository, a team (its "
                    "lore repository) or one person's way of working.",
                    "Generalise or drop more private context",
                    "Post it nowhere more public than that.")

    def test_the_tag_line_on_linear_or_discord(self) -> None:
        # @scenario inquisitor: A Discord question tags the decider the agent knows there
        self.states("On Linear or Discord, tag that person when you know their account there",
                    "with no one, add no tag line.")

    def test_the_concerns_line(self) -> None:
        # @scenario inquisitor: A collective's question names its lore repository
        # @scenario inquisitor: A line naming a more private repository is left out
        self.states("`Concerns: owner/repo`, or `Concerns: lore owner/repo` for a team's question, "
                    "left out where it would name a repository more private than the thread")

    def test_a_round_is_batched_and_ends_at_the_turn(self) -> None:
        # @scenario inquisitor: Questions in a post share one section
        # @scenario inquisitor: A blocking question is asked at once, and the others wait
        # @scenario inquisitor: The agent goes on with its recommended answer
        # @scenario inquisitor: Ending its turn ends the round on work with a pull request
        # @scenario inquisitor: A headless run's end ends its round
        # The round ends at the end of the turn whether or not the work has a pull request.
        self.states("ask a round's questions together at its end, in one picker call or one post "
                    "section. Ask at once only a question that blocks your current step.",
                    "go on with your recommended answer to each question that blocks nothing, and "
                    "say in the question that you assumed it.",
                    "say the answer you recommend (a picker's first option)",
                    "A round ends at a hand-back or at the end of your turn.")

    def test_who_asks_and_where(self) -> None:
        # @scenario inquisitor: A question goes through the picker
        # @scenario inquisitor: A subagent hands its question back
        # @scenario inquisitor: A headless session that can post posts its question
        # @scenario inquisitor: An Igor worker asks in its handback comment
        # (an Igor is an agent teammate that igor runs)
        # @scenario inquisitor: A headless session that cannot post asks nowhere
        self.states("**A person in the session**: ask through the picker, a post, or a message on "
                    "another service, never in your reply.",
                    "A subagent hands its surviving questions back instead of asking.",
                    "**No person in the session**: no picker. An Igor's worker asks only through "
                    "its Igor.",
                    "posts on the issue or pull request of its work if its `gh` can comment there; "
                    "otherwise it asks nowhere, stops only the work that needs the answer, and "
                    "says so in the report it ends with.",
                    "Its worker does one work item and asks only through its Igor's handback "
                    "comment.")

    def test_a_held_back_question(self) -> None:
        # @scenario inquisitor: A headless session doesn't ask a way-of-working question
        # @scenario inquisitor: A held-back question is not stated where its context is hidden
        self.states("a way-of-working question with no person in the session) is held back: stop "
                    "only the work that needs it, and state it in your report unless the report is "
                    "more visible than its context.")


if __name__ == "__main__":
    unittest.main()
