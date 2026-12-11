"""Tests for branch_search: labelling a questions branch's files, and the
branch-search, miss-check and file-answer commands, whose JSON is compared
field for field with the stored copies in fixtures/json/. They also test
log_command.file_rank, which ranks a file's visibility.
A test's `@scenario` lines name the OpenSpec scenarios it checks; the
spec-trace skill's checker fails CI on a tag that names no scenario."""

import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stdout
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from unittest import mock

import branch_search
import branches
import github
import log_command
from branch_search import Checks, label_branch, question_terms, rank
from common import Refused
from contracts import BranchHit
from formats import (Answer, CitationFile, HandledFile, HashOnlyMiss, LogFile, MissFile,
                     QuestionsBranchFile, miss_hash, render)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
SHA = "a" * 40


@dataclass(frozen=True)
class BF(branches.BranchFile):
    """A branch file that can say a later commit changed it."""

    changed: bool = False


_counter = [0]


def bf(file: QuestionsBranchFile, changed: bool = False, content: str | None = None,
       path: str | None = None) -> BF:
    _counter[0] += 1
    if path is None:
        if isinstance(file, (LogFile, HandledFile)):
            path = "questions/" + file.name
        elif isinstance(file, (MissFile, HashOnlyMiss)):
            path = f"misses/{file.hash}.md"
        else:
            path = "citations/" + file.name
    return BF(path=path, content=render(file) if content is None else content,
              added_by=f"{_counter[0]:040x}", changed=changed)


def name(n: int, slug: str = "should-retries-back-off") -> str:
    return f"2026-10-{n:02d}-{slug}-{n:06x}.md"


def question_file(n: int, text: str = "Should retries back off?", repository: str | None = "o/api",
                  asked_from: str = "o/api", asked_in: str | None = None) -> LogFile:
    return LogFile(name=name(n), asked=f"2026-10-{n:02d}", question=text, repository=repository,
                   asked_from=asked_from, asked_in=asked_in)


def answer_file(n: int, by: str = "alice", authority: str = "decision", text: str = "Yes.",
                question: str = "Should retries back off?", answers: tuple[str, ...] = (),
                repository: str | None = "o/api", asked_from: str = "o/api",
                recorded_in: str | None = None) -> LogFile:
    return LogFile(name=name(n), asked=f"2026-10-{n:02d}", question=question, repository=repository,
                   asked_from=asked_from,
                   answer=Answer(answered_by=by, authority="decision" if authority == "decision" else "input",
                                 recorded_in=recorded_in or f"questions/{name(n)}", text=text,
                                 answers=answers))


class Fake:
    """github's write access and visibility, from tables, recording each
    call. A repository missing from a table reads as unknown."""

    def __init__(self, writers: dict[str, set[str]] | None = None,
                 visibility: dict[str, github.Visibility] | None = None) -> None:
        self.writers = writers if writers is not None else {"o/api": {"alice", "bob"}, "o/lore": {"alice"}}
        self.vis: dict[str, github.Visibility] = visibility or {}
        self.calls: list[tuple[str, str]] = []
        self.teams: dict[str, set[str]] = {}

    def team_member(self, team: str, login: str) -> bool | None:
        self.calls.append((team, login))
        return True if login in self.teams.get(team, set()) else None

    def write_access(self, repository: str, login: str) -> bool | None:
        self.calls.append((repository, login))
        if repository not in self.writers:
            return None
        return login in self.writers[repository]

    def visibility(self, repository: str) -> github.Visibility | None:
        self.calls.append((repository, "visibility"))
        return self.vis.get(repository)


class Base(unittest.TestCase):
    fake: Fake

    def setUp(self) -> None:
        self.fake = Fake()
        for target, attr in ((github, "write_access"), (github, "visibility"), (github, "team_member")):
            p = mock.patch.object(target, attr, getattr(self.fake, attr))
            p.start()
            self.addCleanup(p.stop)
        p = mock.patch.object(github, "more_visible", more_visible)
        p.start()
        self.addCleanup(p.stop)

    def labels(self, files: list[BF], branch: str = "o/api", lore: bool = False,
               **kw: Any) -> dict[str, BranchHit]:
        return {h.hit["path"]: h.hit for h in label_branch(list(files), branch, lore, Checks(), **kw)}


_RANK = {"private": 0, "internal": 1, "public": 2}


def more_visible(a: github.Visibility | None, b: github.Visibility | None) -> bool:
    return _RANK[a or "public"] > _RANK[b or "private"]


class Labels(Base):
    def test_decision_taken_at_its_word(self) -> None:
        # @scenario inquisitor: A questions-branch decision is taken at its word
        f = bf(answer_file(1))
        self.assertEqual(self.labels([f])[f.path]["label"], "decision")

    def test_changed_decision_is_unconfirmed(self) -> None:
        # @scenario inquisitor: A questions-branch decision changed after it was added is input
        f = bf(answer_file(1), changed=True)
        hit = self.labels([f])[f.path]
        self.assertEqual((hit["label"], hit.get("reason")), ("input", "unconfirmed"))

    def test_no_write_access_is_unconfirmed(self) -> None:
        # @scenario inquisitor: A decision whose author lost write access is input
        # @scenario inquisitor: A permission that cannot be read is no write access
        lost = bf(answer_file(1, by="carol"))
        unknown = bf(answer_file(2, repository="o/web", asked_from="o/web"))
        bot = bf(answer_file(3, by="relay[bot]"))
        hits = self.labels([lost, unknown, bot])
        for f in (lost, bot):
            self.assertEqual((hits[f.path]["label"], hits[f.path].get("reason")), ("input", "unconfirmed"))
        self.assertEqual((hits[unknown.path]["label"], hits[unknown.path].get("reason")),
                         ("input", "permission unreadable"))
        self.assertNotIn(("o/api", "relay[bot]"), self.fake.calls)

    def test_unreadable_permission_reason_only_when_it_decides(self) -> None:
        # @scenario inquisitor: A permission that cannot be read is no write access
        # A file that is input for another reason (here changed, or of authority input)
        # keeps that reason, though its answerer's permission on o/web cannot be read: the
        # fake reads a repository missing from its writers as unknown.
        changed = bf(answer_file(1, repository="o/web", asked_from="o/web"), changed=True)
        given = bf(answer_file(2, repository="o/web", asked_from="o/web", authority="input"))
        hits = self.labels([changed, given])
        self.assertEqual(hits[changed.path].get("reason"), "unconfirmed")
        self.assertEqual(hits[given.path].get("reason"), "input")

    def test_only_the_answer_file_names_an_unreadable_permission(self) -> None:
        # @scenario inquisitor: A permission that cannot be read is no write access
        # The fake reads o/web, missing from its writers, as unknown. The answer file whose
        # answered_by's permission on o/web cannot be read is labelled so, and the file it names
        # takes no answer from it and stays unanswered.
        target = bf(question_file(1, repository="o/web", asked_from="o/web"))
        a = bf(answer_file(2, repository="o/web", asked_from="o/web", answers=(name(1),)))
        hits = self.labels([target, a])
        self.assertEqual(hits[a.path].get("reason"), "permission unreadable")
        self.assertEqual((hits[target.path].get("reason"), hits[target.path]["answer"]), ("unanswered", None))
        # The named file also stays unanswered when its answer file is about o/api (the
        # fixture's default), where the answerer can write, so the answer file counts: the named
        # file tags no one, so lending it the answer needs write access to o/web, which cannot
        # be read.
        lender = bf(answer_file(3, answers=(name(1),)))
        hits = self.labels([target, lender])
        self.assertEqual(hits[lender.path]["label"], "decision")
        self.assertEqual((hits[target.path].get("reason"), hits[target.path]["answer"]), ("unanswered", None))

    def test_write_access_is_to_the_repository_key(self) -> None:
        # @scenario inquisitor: A file about a repository other than the one it was asked from needs write access to it
        self.fake.writers = {"o/api": set(), "o/lore": {"alice"}}
        f = bf(answer_file(1, asked_from="o/web"))
        self.assertEqual(self.labels([f], branch="o/lore", lore=True)[f.path].get("reason"), "unconfirmed")
        self.assertIn(("o/api", "alice"), self.fake.calls)

    def test_organization_file_needs_lore_write_access(self) -> None:
        # @scenario inquisitor: A questions-branch file about an organization needs write access to the lore repository
        f = bf(answer_file(1, repository=None, asked_from="o/api"))
        self.assertEqual(self.labels([f], branch="o/lore", lore=True)[f.path]["label"], "decision")
        self.assertEqual(self.fake.calls, [("o/lore", "alice")])

    def test_newest_answer_counts(self) -> None:
        # @scenario inquisitor: The newest answer to a question counts
        # @scenario inquisitor: A commit's date does not make a file newer
        # Newness comes from the files' order on the branch, the order of the
        # commits that added them, so no commit date enters the result.
        old, new = bf(answer_file(1)), bf(answer_file(2, by="bob", text="No."))
        hits = self.labels([old, new])
        self.assertEqual(hits[new.path]["label"], "decision")
        self.assertEqual(hits[old.path].get("reason"), "superseded")

    def test_later_input_supersedes_nothing(self) -> None:
        # @scenario inquisitor: A later input file supersedes no answer
        # @scenario inquisitor: An input entry is labelled, and a citation is not shown
        decision = bf(answer_file(1))
        later = bf(answer_file(2, authority="input"))
        cite = bf(CitationFile(name="2026-10-20-3f9a1c", entry="retry-backoff", date="2026-10-20"))
        hits = self.labels([decision, later, cite])
        self.assertEqual(hits[decision.path]["label"], "decision")
        self.assertEqual(hits[later.path].get("reason"), "input")
        self.assertNotIn(cite.path, hits)

    def test_unanswered_miss_handled_and_hash_only(self) -> None:
        # @scenario inquisitor: An unanswered log file and a miss file are labelled
        # @scenario inquisitor: A handled file never stops a question
        # @scenario inquisitor: A hash-only miss file holds nothing
        q = bf(question_file(1))
        miss = bf(MissFile(hash=miss_hash("file", q.path), asked="2026-10-20", filter="1",
                           said="Already decided.", question="Should retries back off?",
                           said_by="alice", repository="o/api", asked_from="o/api"))
        handled = bf(HandledFile(name=name(3, "handled"), handled="2026-10-23", closes=name(1)))
        hash_only = bf(HashOnlyMiss(hash=miss_hash("github", "X")))
        hits = self.labels([q, miss, handled, hash_only])
        self.assertEqual(hits[q.path].get("reason"), "unanswered")
        self.assertEqual((hits[miss.path].get("reason"), hits[miss.path].get("filter"),
                          hits[miss.path].get("said")), ("miss", "1", "Already decided."))
        self.assertEqual(set(hits), {q.path, miss.path})

    def test_unreadable_files(self) -> None:
        # @scenario inquisitor: A log file that does not read as the format says is unreadable
        # @scenario inquisitor: A miss file not named by a hash is only unreadable input
        # @scenario inquisitor: A questions-branch file needs asked_from but not repository
        # @scenario inquisitor: A malformed repository key is never sent to GitHub
        bad_body = bf(answer_file(1), content=render(answer_file(1)).replace("## Answer\n", ""))
        bad_name = bf(question_file(2), path="misses/see-o-api-issue-4.md")
        no_repo = bf(question_file(3, repository=None))
        bad_key = bf(answer_file(4), content=render(answer_file(4)).replace('"o/api"', '"o/../../user"'))
        hits = self.labels([bad_body, bad_name, no_repo, bad_key])
        for f in (bad_body, bad_name, no_repo, bad_key):
            self.assertEqual((hits[f.path]["label"], hits[f.path].get("reason")), ("input", "unreadable"))
        self.assertEqual(self.fake.calls, [])

    def test_unreadable_text_before_a_rule_is_matched(self) -> None:
        # @scenario inquisitor: A log file that does not read as the format says is unreadable
        # @scenario inquisitor: Hits are ranked by terms matched and capped
        # Only real frontmatter is left out of the text an unreadable file is matched by: in a
        # file with no frontmatter, words before a `---` rule still match.
        f = bf(question_file(1), content="Cache expiry policy?\n---\nmore words\n")
        labelled = label_branch([f], "o/api", False, Checks())
        self.assertEqual(labelled[0].hit.get("reason"), "unreadable")
        self.assertEqual([h.hit["path"] for h, _ in rank(labelled, {"expiry"}, Checks())], [f.path])

    def test_answer_heading_in_question(self) -> None:
        # @scenario inquisitor: An "## Answer" line in a question's text does not answer it
        f = bf(question_file(1, text="Should retries back off?\n## Answer\nYes."))
        self.assertEqual(self.labels([f])[f.path].get("reason"), "unanswered")


class Offline(Base):
    def test_offline_asks_github_nothing(self) -> None:
        # @scenario inquisitor: A question holding a secret is not searched for on GitHub
        # For a question with a category, labelling must reach nothing off
        # the machine.
        f = bf(answer_file(1, recorded_in=f"openspec/changes/retry/design.md@{SHA}"))
        with mock.patch.object(branch_search, "gh_json", return_value=[{"merged_at": "x"}]):
            checks = Checks(offline=True)
            hits = {h.hit["path"]: h.hit for h, _ in rank(label_branch([f], "o/api", False, checks),
                                                          question_terms("Should retries back off?"), checks)}
        self.assertEqual((hits[f.path].get("reason"), hits[f.path]["landed"]),
                         ("permission unreadable", False))
        self.assertEqual(self.fake.calls, [])


class Matching(Base):
    def test_scaffolding_matches_nothing(self) -> None:
        # @scenario inquisitor: The repository's questions branch is searched
        # The search shows a file whose question's text matches; the format's
        # own words, and the lines a question's text leaves out, are no match.
        logo = bf(question_file(1, text="Which colour is the logo?"), path="questions/logo.md")
        tagged = bf(question_file(2, text="Which colour is the logo?\nConcerns: o/api\n@alice"))
        for question in ("Which repository should the api question go to?", "Does alice own the api?"):
            ranked = rank(label_branch([logo, tagged], "o/api", False, Checks()), question_terms(question),
                          Checks())
            self.assertEqual(ranked, [])

    def test_crlf_scaffolding_matches_nothing(self) -> None:
        # @scenario inquisitor: A log file that does not read as the format says is unreadable
        # A file with CRLF line ends or a BOM is unreadable; its frontmatter
        # must still match nothing.
        f = answer_file(1, question="What cache TTL do we use?", text="An hour.")
        crlf = bf(f, content="\ufeff" + render(f).replace("\n", "\r\n"))
        ranked = rank(label_branch([crlf], "o/api", False, Checks()),
                      question_terms("Which repository records the decision authority?"), Checks())
        self.assertEqual(ranked, [])


class Named(Base):
    def test_untagged_named_file_answered_by_writer(self) -> None:
        # @scenario inquisitor: An untagged file's answer from an account with write access counts
        q = bf(question_file(1, repository=None))
        a = bf(answer_file(2, repository=None, answers=(name(1),)))
        hits = self.labels([q, a], branch="o/lore", lore=True)
        self.assertEqual((hits[q.path]["answer"], hits[q.path]["label"]), ("Yes.", "decision"))
        self.fake.writers = {"o/api": set(), "o/lore": {"alice"}}
        q2, a2 = bf(question_file(3)), bf(answer_file(4, answers=(name(3),)))
        hits = self.labels([q2, a2], branch="o/lore", lore=True)
        self.assertIsNone(hits[q2.path]["answer"])

    def test_relayed_answer_counts_through_its_answer_file(self) -> None:
        # @scenario inquisitor: A relayed answer counts through its answer file
        # The answer file names alice as answered_by, and the fake gives her
        # write access to o/api. Its answer_link is the relay's post, which
        # label_branch never reads: the answer's authority comes from the file.
        relay_post = "https://github.com/o/api/issues/7#issuecomment-9"
        q = bf(question_file(1))
        a = bf(LogFile(name=name(2), asked="2026-10-02", question="Should retries back off?",
                       repository="o/api", asked_from="o/api",
                       answer=Answer(answered_by="alice", authority="decision",
                                     recorded_in=relay_post, text="Back off.",
                                     answer_link=relay_post, answers=(name(1),))))
        hits = self.labels([q, a])
        self.assertEqual((hits[q.path]["answer"], hits[q.path]["label"]), ("Back off.", "decision"))

    def test_input_answer_leaves_file_unanswered(self) -> None:
        # @scenario inquisitor: A log file named only by an input answer file is unanswered
        q, a = bf(question_file(1)), bf(answer_file(2, authority="input", answers=(name(1),)))
        self.assertEqual(self.labels([q, a])[q.path].get("reason"), "unanswered")

    def test_answer_names_only_its_file(self) -> None:
        # @scenario inquisitor: An answer naming one file does not answer another with the same question
        q1, q2 = bf(question_file(1)), bf(question_file(2))
        a = bf(answer_file(3, answers=(name(1),)))
        hits = self.labels([q1, q2, a])
        self.assertEqual(hits[q1.path]["answer"], "Yes.")
        self.assertIsNone(hits[q2.path]["answer"])

    def test_newest_answer_naming_a_file(self) -> None:
        # @scenario inquisitor: The newest answer naming a file counts
        older = bf(answer_file(1, question="Back off?", text="Old."))
        q = bf(question_file(2))
        first = bf(answer_file(3, question="Back off?", text="First.", answers=(name(2),)))
        second = bf(answer_file(4, by="bob", question="Should we back off?", text="Second.",
                                answers=(name(2),)))
        hits = self.labels([older, q, first, second])
        self.assertEqual(hits[q.path]["answer"], "Second.")
        self.assertEqual(hits[first.path].get("reason"), "superseded")
        self.assertEqual(hits[second.path]["label"], "decision")
        self.assertEqual(hits[older.path].get("reason"), "superseded")

    def test_a_team_tag_tags_its_members(self) -> None:
        # @scenario inquisitor: A team or role tag line tags its members
        self.fake.teams = {"o/devs": {"bob"}}
        q = bf(question_file(1, text="Should retries back off?\n@o/devs"))
        a1 = bf(answer_file(2, by="alice", text="Alice says yes.", answers=(name(1),)))
        a2 = bf(answer_file(3, by="bob", text="Bob says no.", answers=(name(1),)))
        hits = self.labels([q, a2, a1])
        self.assertEqual(hits[q.path]["answer"], "Bob says no.")
        # The answer doesn't count from someone GitHub doesn't show in the team.
        self.fake.teams = {}
        q = bf(question_file(1, text="Should retries back off?\n@o/devs"))
        hits = self.labels([q, a2])
        self.assertIsNone(hits[q.path]["answer"])
        # A role tag is ignored: write access decides, as for a question that tags no one.
        self.fake.writers = {"o/api": {"bob"}}
        q = bf(question_file(1, text="Should retries back off?\n<@&789>"))
        hits = self.labels([q, a1, a2])
        self.assertEqual(hits[q.path]["answer"], "Bob says no.")
        # Bob's answer counts too when the only tag is a Discord user's or a
        # Linear profile's: such a tag names no GitHub login, not even alice,
        # who wrote a1, though the profile's name is alice.
        for tag in ("<@1>", "https://linear.app/o/profiles/alice"):
            with self.subTest(tag=tag):
                q = bf(question_file(1, text=f"Should retries back off?\n{tag}"))
                hits = self.labels([q, a1, a2])
                self.assertEqual(hits[q.path]["answer"], "Bob says no.")

    def test_a_tag_line_is_never_the_questions_first_line(self) -> None:
        # No scenario: the question's own first line is never a tag line, even a lone @login.
        q = bf(question_file(1, text="@bob\nShould retries back off?\n@alice"))
        a1 = bf(answer_file(2, text="Alice says yes.", answers=(name(1),)))
        a2 = bf(answer_file(3, by="bob", text="Bob says no.", answers=(name(1),)))
        self.assertEqual(self.labels([q, a1, a2])[q.path]["answer"], "Alice says yes.")

    def test_file_answer_takes_the_tagged_person(self) -> None:
        # @scenario inquisitor: The file answer prints the named file's answer and nothing else
        q = bf(question_file(1, text="Should retries back off?\n@alice"))
        a1 = bf(answer_file(2, text="Alice says yes.", answers=(name(1),)))
        a2 = bf(answer_file(3, by="bob", text="Bob says no.", answers=(name(1),)))
        out = run_command(branch_search.run_file_answer,
                          branch_search.FileAnswerArgs("o/api", "2026-10-01", "000001"), [q, a1, a2])
        self.assertEqual(out, {"version": 1, "answer": "Alice says yes."})
        # The question's own first line is never a tag line, even a lone @login.
        q = bf(question_file(1, text="@bob\nShould retries back off?\n@alice"))
        out = run_command(branch_search.run_file_answer,
                          branch_search.FileAnswerArgs("o/api", "2026-10-01", "000001"), [q, a1, a2])
        self.assertEqual(out, {"version": 1, "answer": "Alice says yes."})
        none = run_command(branch_search.run_file_answer,
                           branch_search.FileAnswerArgs("o/api", "2026-10-01", "000001"), [q])
        self.assertEqual(none, json.loads((FIXTURES / "json/file-answer-none.json").read_text()))
        with self.assertRaises(Refused):
            run_command(branch_search.run_file_answer,
                        branch_search.FileAnswerArgs("o/api", "2026-10-09", "000009"), [q])


class Visibility(Base):
    def rank(self, f: LogFile, branch: str = "o/web") -> int:
        return log_command.file_rank(branch, f, log_command.Visibility())

    def test_asked_from_private_file_is_private(self) -> None:
        # @scenario inquisitor: A file asked from a private repository is private
        # @scenario inquisitor: A well-formed asked_from whose visibility can't be read is private
        self.fake.vis = {"o/web": "public", "o/api": "private"}
        asked = question_file(1, repository="o/web", asked_from="o/api")
        unknown = question_file(2, repository="o/web", asked_from="o/zzz")
        linked = question_file(3, repository="o/web", asked_from="o/web",
                               asked_in="https://github.com/o/api/pull/1#issuecomment-2")
        public = question_file(4, repository="o/web", asked_from="o/web")
        self.assertEqual([self.rank(f) for f in (asked, unknown, linked, public)], [0, 0, 0, 2])

    def test_most_private_repository_decides(self) -> None:
        # @scenario inquisitor: A file asked from a private repository is private
        self.fake.vis = {"o/lore": "public", "o/web": "public", "o/api": "private"}
        private = question_file(1, repository="o/api", asked_from="o/web")
        public = question_file(2, repository="o/web", asked_from="o/web")
        self.assertEqual([self.rank(f, "o/lore") for f in (private, public)], [0, 2])

    def test_one_unreadable_visibility_makes_it_private(self) -> None:
        # @scenario inquisitor: A well-formed asked_from whose visibility can't be read is private
        self.fake.vis = {"o/web": "public"}
        self.assertEqual(self.rank(question_file(1, repository="o/web", asked_from="o/zzz")), 0)

    def test_asked_in_into_an_unreadable_repository_is_private(self) -> None:
        # @scenario inquisitor: An asked_in into a repository of unreadable visibility is private
        self.fake.vis = {"o/web": "public"}
        f = question_file(1, repository="o/web", asked_from="o/web",
                          asked_in="https://github.com/o/api/pull/1#issuecomment-2")
        self.assertEqual(self.rank(f), 0)
        self.fake.vis["o/api"] = "public"
        self.assertEqual(self.rank(f), 2)


class Run(Base):
    def test_other_repository_is_input_in_a_run(self) -> None:
        # @scenario inquisitor: A file about a repository other than the item's is input
        # @scenario inquisitor: Given an item, the branch search hides files more private than it and shows other repositories' files as input
        self.fake.vis = {"o/lore": "public", "o/web": "public", "o/doc": "public", "o/api": "private"}
        self.fake.writers = {"o/doc": {"alice"}, "o/api": {"alice"}, "o/lore": {"alice"}}
        doc = bf(answer_file(1, repository="o/doc", asked_from="o/doc"))
        private = bf(answer_file(2, question="Other?"))
        org = bf(answer_file(3, question="Org?", repository=None, asked_from="o/web"))
        hits = self.labels([doc, private, org], branch="o/lore", lore=True, item="o/web")
        self.assertEqual(hits[doc.path].get("reason"), "unconfirmed")
        self.assertNotIn(private.path, hits)
        self.assertEqual(hits[org.path]["label"], "decision")

    def test_a_run_sees_its_own_repositorys_branch(self) -> None:
        # @scenario inquisitor: A search for an item sees its own repository's questions branch
        self.fake.vis = {}
        own = bf(answer_file(1, repository="o/api", asked_from="O/api"))
        self.assertIn(own.path, self.labels([own], branch="o/api", item="o/api"))

    def test_a_file_about_the_item_in_other_case_counts_in_a_run(self) -> None:
        # No scenario: a file whose `repository` names the item's repository in
        # other letter case, such as O/api for o/api, is about the item, not
        # about another repository. A decision needs a
        # writer of the file's repository; the fake, unlike GitHub, keys write
        # access by the exact name, so O/api gets o/api's writers.
        self.fake.vis = {}
        self.fake.writers["O/api"] = self.fake.writers["o/api"]
        own = bf(answer_file(1, repository="O/api", asked_from="o/api"))
        self.assertEqual(self.labels([own], branch="o/api", item="o/api")[own.path]["label"], "decision")

    def test_only_files_about_the_item_count_in_a_run(self) -> None:
        # @scenario inquisitor: A file about a repository other than the item's is input
        self.fake.vis = {"o/lore": "public", "o/web": "public", "o/doc": "public"}
        self.fake.writers = {"o/web": {"alice"}, "o/doc": {"alice"}, "o/lore": {"alice"}}
        own = bf(answer_file(1, repository="o/web", asked_from="o/web", text="Web answer."))
        other = bf(answer_file(2, repository="o/doc", asked_from="o/doc", text="Doc answer.",
                               answers=(name(3),)))
        named = bf(question_file(3, text="Unrelated?", repository=None, asked_from="o/web"))
        hits = self.labels([own, other, named], branch="o/lore", lore=True, item="o/web")
        # The newer o/doc file neither supersedes the o/web answer nor answers file 3, which it names.
        self.assertEqual(hits[own.path]["label"], "decision")
        self.assertEqual(hits[other.path].get("reason"), "unconfirmed")
        self.assertEqual((hits[named.path]["answer"], hits[named.path].get("reason")),
                         (None, "unanswered"))
        # A file about o/doc is input even when an answer file that counts names it in `answers`.
        borrower = bf(question_file(4, text="Doc retries?", repository="o/doc", asked_from="o/doc"))
        lender = bf(answer_file(5, question="Org retries?", repository=None, asked_from="o/web",
                                answers=(name(4),)))
        hits = self.labels([borrower, lender], branch="o/lore", lore=True, item="o/web")
        self.assertEqual((hits[borrower.path]["label"], hits[borrower.path].get("reason")),
                         ("input", "unconfirmed"))
        self.assertEqual(hits[lender.path]["label"], "decision")

    def test_hidden_answer_file_leaks_through_no_named_file(self) -> None:
        # No scenario: a hidden answer file's text reaches no hit through the file it names.
        self.fake.vis = {"o/lore": "public", "o/web": "public", "o/priv": "private"}
        self.fake.writers = {"o/lore": {"alice"}}
        q = bf(question_file(1, repository=None, asked_from="o/web"))
        a = bf(answer_file(2, repository=None, asked_from="o/priv", text="SECRET private detail",
                           answers=(name(1),)))
        hits = self.labels([q, a], branch="o/lore", lore=True, item="o/web")
        self.assertNotIn(a.path, hits)
        self.assertNotIn("SECRET", json.dumps(hits))

    def test_hidden_newer_answer_supersedes_a_visible_one(self) -> None:
        # @scenario inquisitor: Given an item, the branch search hides files more private than it and shows other repositories' files as input
        # @scenario inquisitor: A hidden newer answer supersedes a visible older one
        self.fake.vis = {"o/lore": "public", "o/web": "public", "o/priv": "private"}
        self.fake.writers = {"o/lore": {"alice"}}
        named = bf(question_file(6, text="Back off how?", repository=None, asked_from="o/web"))
        old = bf(answer_file(1, repository=None, asked_from="o/web", text="Old public answer."))
        new = bf(answer_file(2, repository=None, asked_from="o/priv", text="SECRET newer answer",
                             answers=(name(6),)))
        hits = self.labels([named, old, new], branch="o/lore", lore=True, item="o/web")
        self.assertEqual(set(hits), {named.path, old.path})
        self.assertEqual((hits[old.path]["label"], hits[old.path].get("reason")), ("input", "superseded"))
        self.assertEqual((hits[named.path]["answer"], hits[named.path].get("reason")), (None, "unanswered"))
        self.assertNotIn("SECRET", json.dumps(hits))
        # A hidden newer answer naming a file replaces an older visible answer to it, and the
        # named file shows unanswered rather than taking either answer.
        q = bf(question_file(3, text="Cap retries?", repository=None, asked_from="o/web"))
        first = bf(answer_file(4, question="How long a cap?", repository=None, asked_from="o/web",
                               text="A minute.", answers=(name(3),)))
        second = bf(answer_file(5, question="Cap them?", repository=None, asked_from="o/priv",
                                text="SECRET cap", answers=(name(3),)))
        hits = self.labels([q, first, second], branch="o/lore", lore=True, item="o/web")
        self.assertEqual(set(hits), {q.path, first.path})
        self.assertEqual(hits[first.path].get("reason"), "superseded")
        self.assertEqual((hits[q.path]["answer"], hits[q.path].get("reason")), (None, "unanswered"))
        self.assertNotIn("SECRET", json.dumps(hits))
        # Seen from a private item, nothing is hidden and the newer answer counts.
        self.fake.vis["o/web"] = "private"
        hits = self.labels([named, old, new], branch="o/lore", lore=True, item="o/web")
        self.assertEqual(hits[new.path]["label"], "decision")
        self.assertEqual(hits[named.path]["answer"], "SECRET newer answer")
        self.assertEqual(hits[old.path].get("reason"), "superseded")

    def test_asked_from_private_file_is_private(self) -> None:
        # @scenario inquisitor: A file asked from a private repository is private
        # @scenario inquisitor: A well-formed asked_from whose visibility can't be read is private
        self.fake.vis = {"o/web": "public", "o/api": "private"}
        asked = bf(question_file(1, repository="o/web", asked_from="o/api"))
        unknown = bf(question_file(2, repository="o/web", asked_from="o/zzz"))
        linked = bf(question_file(3, repository="o/web", asked_from="o/web",
                                  asked_in="https://github.com/o/api/pull/1#issuecomment-2"))
        public = bf(question_file(4, repository="o/web", asked_from="o/web"))
        hits = self.labels([asked, unknown, linked, public], branch="o/web", item="o/web")
        self.assertEqual(set(hits), {public.path})


class ItemVisibility(Base):
    """The visibility rules that the Visibility class above tests, here run through a
    search given an item."""

    def test_most_private_repository_decides(self) -> None:
        # No scenario: the reverse of *A file asked from a private repository is
        # private*. A file whose `repository` is private is private, though its
        # `asked_from` is public.
        self.fake.vis = {"o/lore": "public", "o/web": "public", "o/api": "private"}
        private = bf(question_file(1, repository="o/api", asked_from="o/web"))
        public = bf(question_file(2, repository="o/web", asked_from="o/web"))
        hits = self.labels([private, public], branch="o/lore", lore=True, item="o/web")
        self.assertEqual(set(hits), {public.path})

    def test_one_unreadable_visibility_makes_it_private(self) -> None:
        # @scenario inquisitor: A well-formed asked_from whose visibility can't be read is private
        self.fake.vis = {"o/web": "public"}
        unknown = bf(question_file(1, repository="o/web", asked_from="o/zzz"))
        hits = self.labels([unknown], branch="o/web", item="o/web")
        self.assertEqual(hits, {})


    def test_asked_in_into_an_unreadable_repository_is_private(self) -> None:
        # @scenario inquisitor: An asked_in into a repository of unreadable visibility is private
        self.fake.vis = {"o/web": "public"}
        f = question_file(1, repository="o/web", asked_from="o/web",
                          asked_in="https://github.com/o/api/pull/1#issuecomment-2")
        self.assertEqual(branch_search.file_visibility(f, "o/web", Checks()), "private")
        self.fake.vis["o/api"] = "public"
        self.assertEqual(branch_search.file_visibility(f, "o/web", Checks()), "public")


class Landed(Base):
    def ranked(self, files: list[BF]) -> dict[str, BranchHit]:
        checks = Checks()
        wanted = question_terms("Should retries back off?")
        return {h.hit["path"]: h.hit for h, _ in rank(label_branch(list(files), "o/api", False, checks),
                                                      wanted, checks)}

    def test_landed_is_checked_in_the_repository_the_question_concerns(self) -> None:
        pinned = bf(answer_file(1, repository="o/api", recorded_in=f"docs/retry.md@{SHA}"))
        checks = Checks()
        with mock.patch.object(branch_search, "landed_check", return_value=True) as check:
            rank(label_branch([pinned], "o/lore", True, checks), question_terms("Should retries back off?"), checks)
        check.assert_called_once_with("o/api", "docs/retry.md", SHA, checks)

    def test_landed_values(self) -> None:
        # @scenario inquisitor: An answer whose commit reached the default branch counts for everyone
        # @scenario inquisitor: An answer recorded only in its log file counts for everyone
        # @scenario inquisitor: An answer whose pull request was squash-merged counts for everyone
        # @scenario inquisitor: The JSON's reasons and landed values are a closed list
        pinned = bf(answer_file(1, recorded_in=f"openspec/changes/retry/design.md@{SHA}"))
        own = bf(answer_file(2, question="Do retries back off?"))

        def gh(args: list[str]) -> Any:
            joined = " ".join(args)
            if joined.endswith("/pulls"):
                return [{"merged_at": "2026-10-01T00:00:00Z"}]
            if "/contents/" in joined:
                return {"path": "openspec/changes/retry/design.md"}
            return None

        with mock.patch.object(branch_search, "gh_json", side_effect=gh):
            hits = self.ranked([pinned, own])
        self.assertIs(hits[pinned.path]["landed"], True)
        self.assertIsNone(hits[own.path]["landed"])
        with mock.patch.object(branch_search, "gh_json", return_value=None):
            self.assertIs(self.ranked([pinned])[pinned.path]["landed"], False)
        compare = {"repos/o/api": {"default_branch": "main"},
                   f"repos/o/api/compare/{SHA}...main": {"status": "identical"}}

        def compared(args: list[str]) -> Any:
            return compare.get(args[1])

        with mock.patch.object(branch_search, "gh_json", side_effect=compared):
            self.assertIs(self.ranked([pinned])[pinned.path]["landed"], True)
        for pulls, contents in (([{"merged_at": "x"}], None), ([{"merged_at": None}], {"path": "p"})):
            def partial(args: list[str], pulls: Any = pulls, contents: Any = contents) -> Any:
                joined = " ".join(args)
                return pulls if joined.endswith("/pulls") else contents if "/contents/" in joined else None
            with mock.patch.object(branch_search, "gh_json", side_effect=partial):
                self.assertIs(self.ranked([pinned])[pinned.path]["landed"], False)
        for hit in hits.values():
            self.assertIn(hit.get("reason", "input"),
                          ("unconfirmed", "permission unreadable", "unanswered", "miss", "superseded",
                           "unreadable", "input"))


def run_command(fn: Any, args: Any, files: list[BF] | None, stdin: str = "") -> Any:
    """Run a command with the branch's files, returning its parsed JSON."""
    home = tempfile.mkdtemp()
    out = io.StringIO()
    with mock.patch.dict(os.environ, {"HOME": home, "XDG_STATE_HOME": home, "XDG_CONFIG_HOME": ""}), \
            mock.patch.object(branches, "list_files", return_value=files), \
            mock.patch.object(branch_search, "is_lore_repository", return_value=False), \
            mock.patch("sys.stdin", io.StringIO(stdin)), redirect_stdout(out):
        code = fn(args)
    assert code == 0
    return json.loads(out.getvalue())


class Commands(Base):
    def test_branch_search_matches_the_contract(self) -> None:
        # @scenario inquisitor: The branch search prints each hit with the script's labels
        decision = (FIXTURES / "formats/questions/2026-10-21-should-retries-back-off-a1b2c3.md.golden").read_text()
        miss_path = "misses/def2e704bb5350dd1b2c258cbc70d8b9857ecac5481f35c03c4a5bd8497fb1d6.md"
        miss = (FIXTURES / "formats" / (miss_path + ".golden")).read_text()
        unconfirmed = render(LogFile(
            name="2026-10-24-should-retries-back-off-cc11dd.md", asked="2026-10-24",
            question="Should retries back off?", repository="o/api", asked_from="o/api",
            answer=Answer(answered_by="carol", authority="decision",
                          recorded_in="questions/2026-10-24-should-retries-back-off-cc11dd.md", text="No.")))
        files = [BF("questions/2026-10-21-should-retries-back-off-a1b2c3.md", decision, "1" * 40),
                 BF("questions/2026-10-24-should-retries-back-off-cc11dd.md", unconfirmed, "2" * 40),
                 BF(miss_path, miss, "3" * 40),
                 BF("questions/2026-10-25-unrelated-cafe01.md",
                    render(question_file(25, text="Which colour is the logo?")), "4" * 40)]
        out = run_command(branch_search.run_branch_search, branch_search.BranchSearchArgs("o/api"),
                          files, stdin="Should retries back off?")
        self.assertEqual(out, json.loads((FIXTURES / "json/branch-search.json").read_text()))

    def test_landed_is_checked_only_for_a_matching_file(self) -> None:
        files = [bf(answer_file(1, recorded_in=f"docs/retry.md@{SHA}")),
                 bf(answer_file(2, question="Which colour is the logo?", recorded_in=f"docs/logo.md@{SHA}"))]
        with mock.patch.object(branch_search, "landed_check", return_value=True) as check:
            out = run_command(branch_search.run_branch_search, branch_search.BranchSearchArgs("o/api"),
                              files, stdin="Should retries back off?")
        self.assertEqual([c.args[:3] for c in check.call_args_list], [("o/api", "docs/retry.md", SHA)])
        self.assertEqual([(h["path"], h["landed"]) for h in out["hits"]], [(files[0].path, True)])

    def test_branch_search_names_an_unreadable_permission(self) -> None:
        # @scenario inquisitor: A permission that cannot be read is no write access
        self.fake.writers = {}
        files = [bf(answer_file(1))]
        out = run_command(branch_search.run_branch_search, branch_search.BranchSearchArgs("o/api"),
                          files, stdin="Should retries back off?")
        self.assertEqual([(h["label"], h.get("reason")) for h in out["hits"]],
                         [("input", "permission unreadable")])

    def test_branch_search_judges_hits_by_its_item(self) -> None:
        # @scenario inquisitor: Given an item, the branch search hides files more private than it and shows other repositories' files as input
        self.fake.vis = {"o/api": "private", "o/web": "public"}
        files = [bf(answer_file(1))]
        args = branch_search.BranchSearchArgs("o/api", item="o/web")
        out = run_command(branch_search.run_branch_search, args, files, stdin="Should retries back off?")
        self.assertEqual(out["hits"], [])
        self.fake.vis["o/api"] = "public"
        out = run_command(branch_search.run_branch_search, args, files, stdin="Should retries back off?")
        self.assertEqual([(h["label"], h.get("reason")) for h in out["hits"]], [("input", "unconfirmed")])

    def test_branch_search_refuses_an_item_that_is_no_repository(self) -> None:
        # No scenario: run_branch_search refuses an --item that is not owner/repo.
        with self.assertRaises(Refused):
            run_command(branch_search.run_branch_search, branch_search.BranchSearchArgs("o/api", item="web"),
                        [bf(answer_file(1))], stdin="Should retries back off?")

    def test_unfetchable_branch_prints_nothing(self) -> None:
        # @scenario inquisitor: A branch the command cannot read is reported, not empty
        for fn, args in ((branch_search.run_branch_search, branch_search.BranchSearchArgs("o/api")),
                         (branch_search.run_miss_check, branch_search.MissCheckArgs("o/api", "github", "X")),
                         (branch_search.run_file_answer,
                          branch_search.FileAnswerArgs("o/api", "2026-10-01", "000001"))):
            out = io.StringIO()
            with redirect_stdout(out), self.assertRaises(Refused):
                run_command(fn, args, None)
            self.assertEqual(out.getvalue(), "")
        with mock.patch.object(branches, "list_files", return_value=[]) as listed:
            self.assertIsNone(branch_search.read_branch("o/../x"))
            self.assertEqual(branch_search.read_branch("o/api"), [])
        listed.assert_called_once_with("o/api")

    def test_miss_check(self) -> None:
        # @scenario inquisitor: The miss check says only whether the reply is backed
        hash_only = bf(HashOnlyMiss(hash=miss_hash("linear", "c1")))
        said = bf(MissFile(hash=miss_hash("github", "N1"), asked="2026-10-20", filter="4", said="Decide.",
                           question="Q?", said_by="alice", repository="o/api", asked_from="o/api"))
        unsaid = bf(MissFile(hash=miss_hash("github", "N2"), asked="2026-10-20", filter="4",
                             said="Decide.", question="Q?", repository="o/api", asked_from="o/api"))
        files = [hash_only, said, unsaid]
        backed = json.loads((FIXTURES / "json/miss-check-backed.json").read_text())
        unbacked = json.loads((FIXTURES / "json/miss-check-unbacked.json").read_text())
        for surface, id_, want in (("linear", "c1", backed), ("github", "N1", backed),
                                   ("github", "N2", unbacked), ("discord", "c1", unbacked)):
            out = run_command(branch_search.run_miss_check,
                              branch_search.MissCheckArgs("o/api", surface, id_), list(files))  # type: ignore[arg-type]
            self.assertEqual(out, want)
        self.assertEqual(self.fake.calls, [])

    def test_ranking(self) -> None:
        # @scenario inquisitor: An answer matching fewer terms is still shown
        inputs = [bf(answer_file(n, authority="input", question="Retries back off quickly?"))
                  for n in range(1, 4)]
        decision = bf(answer_file(9, question="Retries?"))
        ranked = rank(label_branch([*inputs, decision], "o/api", False, Checks()),
                      question_terms("Should retries back off quickly?"), Checks())
        self.assertEqual(ranked[0][0].hit["path"], decision.path)
        self.assertEqual([n for _, n in ranked], [1, 4, 4, 4])
        few = bf(answer_file(10, authority="input", question="Retries?"))
        ranked = rank(label_branch([few, *inputs], "o/api", False, Checks()),
                      question_terms("Should retries back off quickly?"), Checks())
        self.assertEqual([n for _, n in ranked], [4, 4, 4, 1])


if __name__ == "__main__":
    unittest.main()
