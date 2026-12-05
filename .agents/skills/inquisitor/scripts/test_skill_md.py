"""Tests that SKILL.md states the rules an agent follows. A scenario about
what the agent does, rather than what a script does, is named by an
`@scenario` tag on a test that checks SKILL.md states the scenario's
rule, as task 4.2 in openspec/changes/inquisitor/tasks.md says. Where a script backs the rule,
the test runs it too. The rules on an unpublished weakness are checked in
bug-hunter's SKILL.md, where task 5.8 put them."""

import io
import json
import re
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import branch_search
import branches
import config
import log_command
from formats import HashOnlyMiss, MissFile, miss_hash, render
from test_branch_search import BF, bf, run_command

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
                    "for one) gets filters 1 and 3 only.", "the VerdictsInput names that skill in the "
                    "question's `requires` field.")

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
                    "A round ends at a hand-back or at the end of your turn;")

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
                    "**No person in the session**: no picker. An Igor's worker (see **Terms** above) "
                    "reports its question to its Igor and posts nothing.",
                    "Any other session posts in the repository the question concerns",
                    "when it can post there. Where it cannot, or cannot read who would see the post, "
                    "it asks nowhere, stops only the work that needs the answer, and says so in the "
                    "report it ends with.",
                    "Its worker, a second agent, does one issue or pull request and reports its "
                    "questions to the Igor, which posts them in its handback comment.")

    def test_a_held_back_question(self) -> None:
        # @scenario inquisitor: A headless session doesn't ask a way-of-working question
        # @scenario inquisitor: A held-back question is not stated where its context is hidden
        self.states("a way-of-working question with no person in the session) is held back: stop "
                    "only the work that needs it, and state it in your report unless the report is "
                    "more visible than its context.")


class SkillText(unittest.TestCase):
    def setUp(self) -> None:
        self.skill = text()

    def states(self, *phrases: str) -> None:
        for phrase in phrases:
            self.assertIn(phrase, self.skill)


class WayOfWorking(SkillText):
    def test_a_way_of_working_answer_goes_to_memory(self) -> None:
        # @scenario inquisitor: A question about the person's way of working goes to their memory
        # The answer goes there "instead" of a log file; "user-level" rules out a committed CLAUDE.md.
        self.states("A way-of-working answer goes to the person's agent memory or user-level "
                    "`CLAUDE.md` instead.")


class Categories(SkillText):
    def test_a_question_needing_a_credential_is_secret(self) -> None:
        # @scenario inquisitor: A question needing a password gets the secret category
        self.states("`secret` (one that needs a credential)",
                    "goes to the calls only on standard input, with its `category` field set. "
                    "The calls keep only its hash")

    def test_a_deferred_vulnerability_stays_out_of_posts_and_issues(self) -> None:
        # @scenario inquisitor: A deferred vulnerability goes to the advisory
        self.states("it goes in no post, issue or log file",
                    "a `vulnerability` one in the repository's private security advisory")

    def test_without_the_advisory_the_answer_is_used_only_in_the_fix(self) -> None:
        # @scenario inquisitor: With no access to the advisory, a vulnerability stays in the fix
        self.states("Without access to the advisory, ask the person through the picker, keep "
                    "neither the question nor the answer anywhere, and use the answer only in "
                    "the fix.",
                    "Describe no weakness in text readable outside the advisory until the "
                    "advisory is published, the fix's code excepted.")

    def test_a_headless_session_asks_a_vulnerability_only_in_the_advisory(self) -> None:
        # @scenario inquisitor: A headless session files a vulnerability's advisory
        # @scenario inquisitor: A headless session goes on past a deferrable personal question
        self.states("With no person in the session, ask none, except a `vulnerability` one in "
                    "the advisory, and report only its category as blocking or waiting.",
                    "stop only the work that needs it")

    def test_an_igor_worker_reports_categories_only_through_the_flag(self) -> None:
        # @scenario inquisitor: A categorized question raises the flag whatever its verdict
        # @scenario inquisitor: The flag lists each category once and marks the stopped questions' categories
        # The flag names every category the run met, a decided question's category too; and each
        # one time, so it gives no count and does not say which question had which category.
        self.states("Its report instead holds igor's flag, which its Igor puts in the handback comment. "
                    "The flag names every category the run met, each one time, and marks each "
                    "category whose question stopped the work.")


class Weakness(unittest.TestCase):
    """The rules on a weakness whose advisory is unpublished, in bug-hunter's
    SKILL.md (tasks.md task 5.8), and the inquisitor SKILL.md's rule that
    public text does not describe the weakness."""

    def setUp(self) -> None:
        self.bug_hunter = text("bug-hunter")
        self.inquisitor = text()

    def test_public_text_describes_no_unpublished_weakness(self) -> None:
        # @scenario inquisitor: A fix on a public branch before publication doesn't describe the weakness
        # @scenario inquisitor: A weakness found without a question is covered
        # @scenario inquisitor: With no advisory, the weakness counts as unpublished
        # The rules hold until the agent can see the advisory published; with no advisory there
        # is nothing to see published, so they hold.
        self.assertIn("Until you can see that the advisory is published", self.bug_hunter)
        self.assertIn("**Text on a public branch never describes the weakness** or how to "
                      "exploit it, however the weakness came to light, this skill's hunt "
                      "included: commit messages, code comments, and pull request text and "
                      "comments.", self.bug_hunter)
        self.assertIn("The fix's code lands as usual.", self.bug_hunter)
        self.assertIn("Describe no weakness in text readable outside the advisory until the "
                      "advisory is published", self.inquisitor)

    def test_a_private_repository_branch_counts_as_public(self) -> None:
        # @scenario inquisitor: A private repository's branch counts as public
        self.assertIn("A branch is public when anyone without access to the advisory can read "
                      "it, a private repository's branches included.", self.bug_hunter)

    def test_after_publication_the_rules_lapse(self) -> None:
        # @scenario inquisitor: A fix after publication is described normally
        # @scenario inquisitor: The regression test lands on a public branch after publication
        # The rules hold only until publication; the regression test then goes on the public
        # branch.
        self.assertIn("Until you can see that the advisory is published, such as on its page:",
                      self.bug_hunter)
        self.assertIn("commit the test nowhere until the advisory is published, then on the "
                      "public branch.", self.bug_hunter)

    def test_the_publisher_decides_what_the_fork_holds(self) -> None:
        # @scenario inquisitor: The publisher's word lets the fork hold the test and the description
        # @scenario inquisitor: Without the publisher's word, the fork holds neither
        # The publisher is whoever publishes the advisory; the fork is the advisory's private
        # fork, where its fix is prepared.
        self.assertIn("Commit the regression test there, and let the fork's commit messages say "
                      "what the weakness was and why the fix closes it.", self.bug_hunter)
        self.assertIn("**Without that word**, commit the test nowhere until the advisory is "
                      "published, then on the public branch. A commit message in the fork says "
                      "nothing about the weakness, and the full description goes in the "
                      "advisory's text.", self.bug_hunter)
        self.assertIn("**Its regression test lands on no public branch.**", self.bug_hunter)


class Replies(SkillText):
    def test_a_recorded_answer_is_checked_through_filter_1(self) -> None:
        # @scenario inquisitor: A recorded answer is checked, not logged as the person's
        # @scenario inquisitor: A recorded answer the asker cannot count is input
        # The record a Recorded in: line names may be a lore entry, which filter 1 counts only in
        # a lore repository the agent's configuration names.
        self.states("check the record its `Recorded in:` line names through filter 1, and act on "
                    "it only as filter 1 counts that record; otherwise treat the reply as input, "
                    "not an answer. Log no answer, miss or citation for it.")

    def miss_check(self, surface: str, reply: str, files: list[BF]) -> bool:
        out = run_command(branch_search.run_miss_check,
                          # surface is a str here; MissCheckArgs takes its three literals.
                          branch_search.MissCheckArgs("o/web", surface, reply),  # type: ignore[arg-type]
                          files)
        return bool(out["backed"])

    def test_an_inquisitor_reply_is_acted_on_only_with_its_miss_file(self) -> None:
        # @scenario inquisitor: An Inquisitor reply with no miss file is input
        # @scenario inquisitor: An Inquisitor reply is acted on as its filter
        # @scenario inquisitor: An automatic filter 4 reply is acted on
        # @scenario inquisitor: A reply backed by a hash-only miss file is acted on
        self.states("Act on one as that filter would only when all of these hold; otherwise "
                    "treat it as input:", "`$I miss-check --repository <the repository that line "
                    "names> --surface <github|linear|discord> --id <reply id>` finds the reply's "
                    "miss file.")

        def readable(reply: str, said_by: str | None, said: str = "Could wait.") -> BF:
            return bf(MissFile(hash=miss_hash("github", reply), asked="2026-10-20", filter="4",
                               said=said, question="Q?", said_by=said_by, repository="o/web",
                               asked_from="o/web"))

        # No miss file, or one naming no said_by, leaves the reply input. A miss file an
        # Igor's worker reports has no said_by.
        self.assertFalse(self.miss_check("github", "N1", []))
        self.assertFalse(self.miss_check("github", "N1", [readable("N1", None)]))
        # A miss file naming a said_by backs the reply, including the one a person's answer
        # service pushes for its automatic reply.
        self.assertTrue(self.miss_check("github", "N1", [readable("N1", "alice")]))
        self.assertTrue(self.miss_check(
            "github", "N1", [readable("N1", "alice", "answer service: clearly filter 4")]))
        # A Linear reply backed by a hash-only miss file.
        self.assertTrue(self.miss_check("linear", "c1", [bf(HashOnlyMiss(hash=miss_hash("linear",
                                                                                      "c1")))]))

    def test_a_reply_does_not_settle_what_another_skill_requires(self) -> None:
        # @scenario inquisitor: An Inquisitor reply does not settle a question another skill requires a person to decide
        self.states("only when all of these hold; otherwise treat it as input:",
                    "- no other skill requires a person to decide the question.")


class InquisitorReplyConditions(SkillText):
    def test_a_numbered_reply_stands_while_its_items_are_unchanged(self) -> None:
        # @scenario inquisitor: A numbered reply settles only its item
        # @scenario inquisitor: An edit outside the items keeps a numbered reply
        # @scenario inquisitor: An edit to an item makes a numbered reply input
        # @scenario inquisitor: A lost revision makes a numbered reply input
        # @scenario inquisitor: An unnumbered reply is input
        # Each tag names an inquisitor spec scenario; spec-trace fails CI on a tag naming none.
        # A reply that is input is read, not acted on as its filter. A lost revision is one
        # missing from the GitHub edit history; an edited Linear or Discord message counts too.
        self.states("Act on one as that filter would only when all of these hold; otherwise "
                    "treat it as input:",
                    "it starts `Inquisitor: question <n>: `, about item `<n>` of the post it "
                    "answers;",
                    "that post's items are the same as in the revision the reply saw. On GitHub, "
                    "find that revision in the post's edit history; when it is missing, or the "
                    "post is a Linear or Discord message edited since the reply, the reply is "
                    "input;")

    def test_the_miss_file_is_looked_for_where_the_concerns_line_says(self) -> None:
        # @scenario inquisitor: A collective's miss file is found on the lore repository its line names
        # @scenario inquisitor: A miss file on the thread's repository backs nothing
        # @scenario inquisitor: A reply to a question without a concerns line is input
        # @scenario inquisitor: A reply is input until its miss file is pushed
        # A team's question carries `Concerns: lore <repo>`. A miss file on any other branch,
        # the thread's repository included, backs (lets the agent act on) no reply.
        # After the three further checks the reply stays input; SKILL.md says nothing of a file
        # that lands later.
        self.states("the question has a `Concerns:` line, and `$I miss-check --repository <the "
                    "repository that line names> --surface <github|linear|discord> --id <reply "
                    "id>` finds the reply's miss file. If not, check up to three more times, a "
                    "minute apart;")


class Misses(SkillText):
    def test_a_miss_names_the_filter_that_should_have_stopped_it(self) -> None:
        # @scenario inquisitor: "That was obvious" is logged against a filter
        self.states("when a person says a question did not need asking, log a miss file with "
                    "`$I log --input <file>`, kind `miss`, naming the filter that should have "
                    "stopped it.")


class Lessons(SkillText):
    def test_lessons_go_by_scope(self) -> None:
        # @scenario inquisitor: A lesson for everyone changes the skill
        # @scenario inquisitor: A lesson for shared-skills quotes no logged question
        # @scenario inquisitor: A lesson for one person goes to their memory
        self.states("draft one lesson per pattern and send it by scope: for every user of the "
                    "skill, a pull request to shared-skills quoting no logged question; for a "
                    "team, a pull request to its lore repository; for one person, their agent "
                    "memory or `CLAUDE.md`.")

    def test_misses_alone_change_nothing(self) -> None:
        # @scenario inquisitor: Misses alone change nothing
        self.states("**Reviewing misses**, only when a person asks: run `$I misses`")
        # The misses command lists the miss files and writes nothing: no lesson, no push.
        digest = "b" * 64
        miss = render(MissFile(hash=digest, asked="2026-10-20", filter="3", said="x",
                               question="Q?", repository="o/api", asked_from="o/api"))
        files = [branches.BranchFile(path=f"misses/{digest}.md", content=miss, added_by="c" * 40)]
        out = io.StringIO()
        with mock.patch.object(config, "load", return_value=config.Config(login="alice")), \
                mock.patch.object(branches, "list_files", return_value=files), \
                mock.patch.object(branches, "push_file", side_effect=AssertionError("pushed")), \
                redirect_stdout(out):
            log_command.run_misses(log_command.MissesArgs(repository="o/api"))
        listed = json.loads(out.getvalue())
        self.assertEqual(set(listed), {"version", "misses", "hash_only", "unreadable", "not_read"})
        self.assertEqual([m["path"] for m in listed["misses"]], [f"misses/{digest}.md"])


class Rules(unittest.TestCase):
    """Rules an agent follows that SKILL.md states for every task, or that
    reference.md states for the case it names."""

    def states(self, *phrases: str, doc: str = "SKILL.md") -> None:
        body = re.sub(r"\s+", " ", (SKILLS / "inquisitor" / doc).read_text(encoding="utf-8"))
        for phrase in phrases:
            self.assertIn(phrase, body)

    def test_a_deferrable_question_is_listed(self) -> None:
        # @scenario inquisitor: A deferrable question is listed, not asked
        self.states("List it under a deferral label, such as `Not in this change:` above; if the "
                    "work ends with it unanswered, file an issue and list it there under "
                    "such a label: on Linear, in a comment on the new issue. Verdict `deferred`.")

    def test_a_rhetorical_question_records_nothing(self) -> None:
        # @scenario inquisitor: A rhetorical question is rewritten
        # @scenario inquisitor: A rhetorical question meant for the picker is rewritten with nothing recorded
        self.states("A rhetorical question is no question: rewrite it as a statement, or cover it "
                    "with a `(not a question)` line, and record nothing for it: no verdict, no log "
                    "file, no picker.")
        self.assertNotIn("or it is rhetorical", text())

    def test_an_agents_own_choice_is_recorded(self) -> None:
        # @scenario inquisitor: An agent's choice on a way-of-working question goes to the person's memory
        # @scenario inquisitor: An agent's choice with no document goes only in its report
        # @scenario inquisitor: An agent's choice leaves out more private context
        self.states("Record a choice you make under filters 3 and 4 with its reason, naming no "
                    "context more private than the question. A choice about a repository goes in "
                    "the decision document about its subject there, if one exists; a way-of-working "
                    "choice, in the person's agent memory or user-level `CLAUDE.md`; any other "
                    "choice, only in your report. Push nothing to a questions branch for it.")

    def test_filter_3_leaves_a_reserved_option_to_the_person(self) -> None:
        # @scenario inquisitor: Filter 3 takes no option the requiring skill reserves for a person
        self.states("Filter 3 may settle it only on an option that skill does not leave to a person; "
                    "prose, for one, leaves keeping a finding to a person.")

    def test_an_unreadable_visibility_is_reported(self) -> None:
        # @scenario inquisitor: The agent reports a visibility it could not read
        self.states("**A visibility you cannot read** counts as public where a post would go, and "
                    "as private for what the question concerns. When that changes what you post, "
                    "tell the person in your session which repository's visibility you could not "
                    "read and how you treated it.")

    def test_a_related_line_only_links_what_readers_can_see(self) -> None:
        # @scenario inquisitor: A decision the question's readers can't see is not linked
        self.states("a related earlier decision from its filter 1 hits, only if the thread's "
                    "readers can see it;")

    def test_a_held_question_is_vetted_again_at_the_rounds_end(self) -> None:
        # @scenario inquisitor: A question is vetted again at the round's end
        self.states("and before asking a question you vetted earlier at a round's end (see **Batch** "
                    "below): if filter 1 now finds an answer, follow it instead.")

    def test_what_ends_a_round(self) -> None:
        # @scenario inquisitor: Opening a pull request for review ends the round
        # @scenario inquisitor: A push ends no round
        # (the scenario's push is one to a draft pull request that requests no review)
        # @scenario inquisitor: A subagent's result ends no round
        # @scenario inquisitor: A subagent's question that blocks no step waits for its starter's round
        self.states("[reference.md](reference.md) says which events end one.")
        self.states("A hand-back to a person ends a round, as spec-check's SKILL.md defines one: a "
                    "pull request opened or marked ready, a review requested.",
                    "A push to a draft pull request that requests no review ends no round.",
                    "A subagent's result ends no round, since no person receives it. A question in "
                    "it that blocked none of the subagent's steps, and blocks none of yours, waits "
                    "for the end of your own round, with your questions.", doc="reference.md")

    def test_a_held_back_question_is_stated_without_its_category(self) -> None:
        # @scenario inquisitor: A question the privacy requirement bars is stated in the report
        # @scenario inquisitor: With the person present, a way-of-working question is deferred only into the report
        # @scenario inquisitor: A question that needs private context is not asked
        self.states("one about none of a repository, a team or a way of working,",
                    "Never state one in a category below. With the person present, a way-of-working "
                    "question filter 2 defers is listed only in your report.",
                    "Don't ask a question that needs that context, and don't log such a question in "
                    "the private repository instead.")

    def test_a_question_goes_to_no_wider_an_audience(self) -> None:
        # @scenario inquisitor: A headless organization's question is posted where it was asked from
        # @scenario inquisitor: A message to an audience of unknown width is not sent headless
        # (headless: with no person in the session)
        # @scenario inquisitor: A Linear or Discord message goes to no wider an audience
        # @scenario inquisitor: A headless session posts in the repository the question concerns
        # @scenario inquisitor: An organization's question outside any repository goes only to the picker
        self.states("Ask a question only where everyone who can read it may read what it concerns.",
                    "Where every audience but the picker is wider than who may read what the question "
                    "concerns, ask through the picker.",
                    "Any other session posts in the repository the question concerns (a team's "
                    "question: the one it was asked from) when it can post there.")
        self.states("a Linear team or Discord channel is too wide when someone who can read it cannot "
                    "read the question's repository: ask through the picker instead.",
                    "**Outside any git repository**, ask a question about an organization only "
                    "through the picker, and post it nowhere.",
                    "a question about a private repository, met while working in a public one, is "
                    "posted in the private repository;",
                    "where you cannot read the visibility of the place a post would go, post "
                    "nothing, and say in your report that you did not.", doc="reference.md")

    def test_what_is_never_logged(self) -> None:
        # @scenario inquisitor: An unanswered picker question is not logged
        # @scenario inquisitor: A question shown as not recorded is never logged later
        # @scenario inquisitor: An answer in the person's own message is not logged without a login
        # @scenario inquisitor: The skill's instructions forbid the service option
        self.states("never pass `--service`, the answer service's option.",
                    "A question whose record line read `Not recorded: ` is never logged, then or later.")
        self.states("**The person closes the picker without answering**: log nothing for that "
                    "question, and say in your report that it was not logged.",
                    "**The person answers in their own message** while `gh` is logged in as a login "
                    "other than `inquisitor.json`'s, or none is configured: log nothing, and tell "
                    "the person their answer was not logged, and why.", doc="reference.md")

    def test_citations(self) -> None:
        # @scenario inquisitor: A categorized question is not cited
        # @scenario inquisitor: A recorded answer naming a lore entry sends no second citation
        # (the answer service sent the first citation when it recorded that answer)
        self.states("when an active lore entry stops a question, run `$I cite --lore <owner/repo> "
                    "--entry <id>`.", "None gets a log file, a miss file or a citation.",
                    "Log no answer, miss or citation for it.")

    def test_misses_that_get_no_file_and_a_miss_at_its_privacy(self) -> None:
        # @scenario inquisitor: A question with a category gets no miss file
        # @scenario inquisitor: A miss's record of what was said is written at the question's privacy
        # @scenario inquisitor: A way-of-working question gets no miss file
        # @scenario inquisitor: A miss stated in the session with no login configured gets no miss file
        self.states("None gets a log file, a miss file or a citation.",
                    "Write its `said` at the question's privacy, naming nothing more private. Write "
                    "none for a way-of-working question, or when `inquisitor.json` has no GitHub "
                    "login: then tell the person that no miss file was written, and why.")

    def test_a_vulnerability_question_and_its_answer(self) -> None:
        # @scenario inquisitor: A vulnerability's answer goes to its advisory
        # @scenario inquisitor: An Igor worker's vulnerability or personal question is asked nowhere
        self.states("or a `vulnerability` one in the repository's private security advisory, which "
                    "records its answer; use that answer in the fix.",
                    "An Igor's worker asks none, not even in the advisory.")

    def test_a_declined_lore_entry_is_not_proposed(self) -> None:
        # @scenario inquisitor: A declined entry is not proposed
        self.states("Pass `--confirm-visible` to `$I lore` only on their yes. If they decline, open "
                    "no pull request, and tell them so.", doc="reference.md")

    def test_the_reserved_prefixes(self) -> None:
        # @scenario answer-service: The instructions reserve the prefixes
        self.states("**Start no post with `User says: `, `User asks: `, `Recorded answer: ` or "
                    "`Inquisitor: `**: only an answer service's posts use these prefixes. Its relay "
                    "identity may also post for other work, without them.")


class Relay(SkillText):
    def test_the_person_answers_for_their_relay(self) -> None:
        # @scenario answer-service: The instructions make the person answer for their relay
        self.states("**The person answers for what their relay posts, and where**: no hook "
                    "checks where a relay post goes.")


if __name__ == "__main__":
    unittest.main()
