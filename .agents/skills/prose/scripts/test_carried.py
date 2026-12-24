#!/usr/bin/env python3
"""Tests for the text a cold read leaves out: sentences copied unchanged from
a source, in a delta spec, an archive commit and an edited body. Also the
refusal of verbatim markers in an open change's delta spec.

Standard library only:

    python3 test_carried.py
"""

import os
import pathlib
import re
import shutil
import sys
import tempfile
import unittest
from collections.abc import Sequence
from subprocess import CompletedProcess
from typing import Optional

import carried
from prose_test_support import Repo, block_trailer, pass_token, prose, run

MESSAGE = "SPEC(log): change it\n"
SPEC = "openspec/specs/log/spec.md"
DELTA = "openspec/changes/audit/specs/log/spec.md"

BASE = """# log Specification

## Purpose

The log keeps what the tool did, so that a person can read it later.

## Requirements

### Requirement: Retries stop
The tool SHALL retry twice. It SHALL log each try.

#### Scenario: A failing upload
- **WHEN** an upload fails
- **THEN** the tool retries it

### Requirement: Old lines go
The tool SHALL delete old lines.

#### Scenario: Old
- **WHEN** a line is a year old
- **THEN** it goes
"""

RETRIES = BASE[BASE.index("### Requirement: Retries"):BASE.index("### Requirement: Old")]


def words(text: str) -> list[str]:
    return [sentence.words for sentence in carried.sentences(text)]


class Case(unittest.TestCase):
    """A repository whose main holds BASE, and prose's two calls in it."""

    def setUp(self) -> None:
        self.repo = Repo()
        self.addCleanup(self.repo.cleanup)
        self.repo.git("checkout", "-q", "-b", "main")
        self.repo.write(SPEC, BASE)
        self.repo.commit("base\n")
        self.repo.git("checkout", "-q", "-b", "work")

    def first(self) -> str:
        result = self.repo.prose("check", "-F", "-", "--goals", "review it", stdin=MESSAGE)
        self.assertEqual(result.returncode, 4, result.stderr)
        return pass_token(result.stdout)

    def signing(self, token: str, *extra: str) -> "CompletedProcess[str]":
        return self.repo.prose("check", "-F", "-", "--pass", token, *extra, stdin=MESSAGE,
                               file_goals=False)

    def assert_signs_without_a_read(self) -> None:
        result = self.signing(self.first())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertRegex(block_trailer(result.stdout), r"^Prose: ✓ [0-9a-f]{12}:[0-9a-f]{12}$")

    def brief(self, result: "CompletedProcess[str]") -> str:
        """The part of the saved brief that is not cold-read.md."""
        output = result.stdout + result.stderr
        self.assertEqual(result.returncode, prose.COLD_READ_NEEDED, output)
        where = re.search(r"^Brief file: (.*)$", output, re.M)
        assert where
        text = pathlib.Path(where.group(1)).read_text(encoding="utf-8")
        return text[text.index("\nItems:\n"):]

    def read(self) -> tuple[str, str]:
        """(the token, the brief) of a commit of what is staged, the brief's
        marks written without their token."""
        token = self.first()
        return token, self.brief(self.signing(token)).replace(f" {token}]", "]")

    def judged(self, brief: str) -> str:
        """The words outside the marks, in the lines of files a brief shows."""
        shown = re.findall(r"^ *\d+  (.*)$", brief, re.M)
        text = re.sub(r"\[carried\].*?\[/carried\]", "", "\n".join(shown), flags=re.S)
        return " ".join(text.split())

    def answer(self, token: str, report: str, answers: str) -> Sequence[str]:
        """The flags for this report and these answers."""
        folder = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, folder)
        (folder / "report.txt").write_text(f"cold-read {token}\n{report}", encoding="utf-8")
        (folder / "answers.txt").write_text(f"dispositions {token}\n{answers}", encoding="utf-8")
        return ("--cold-read", str(folder / "report.txt"),
                "--dispositions", str(folder / "answers.txt"))


class Sentences(unittest.TestCase):
    def test_a_sentence_ends_at_a_stop_and_its_closing_markup(self) -> None:
        # @scenario prose: A sentence ends at its closing markup or with its block
        self.assertEqual(
            words('It is "so." Then (really?) **Yes!** See [it.](a.md) End v1.2 now... Ok'),
            ['It is "so."', "Then (really?)", "**Yes!**", "See [it.](a.md)",
             "End v1.2 now...", "Ok"])

    def test_a_sentence_ends_with_its_paragraph_item_heading_row_or_line_of_code(self) -> None:
        # @scenario prose: A sentence ends at its closing markup or with its block
        text = ("# A title\nA line\nthat goes on\n\n- one\n  more\n- two\n1. three\n2. four\n"
                "| a | b |\n|---|---|\n> said\n> twice\n\n```sh\nrun a\nrun b\n```\n\n    indented a\n"
                "    indented b\n<!-- note -->\nlast\n")
        self.assertEqual(words(text), [
            "# A title", "A line that goes on", "one more", "two", "three", "four", "| a | b |",
            "|---|---|", "said twice", "```sh", "run a", "run b", "```", "indented a",
            "indented b", "<!-- note -->", "last"])

    def test_a_wrapped_line_that_starts_with_a_number_goes_on(self) -> None:
        self.assertEqual(words("It was written in\n2026. Then it was read."),
                         ["It was written in 2026.", "Then it was read."])
        self.assertEqual(words("1. It was written in\n   2026. Then\n2. Next"),
                         ["It was written in 2026.", "Then", "Next"])

    def test_a_wrapped_line_that_starts_with_a_pipe_or_a_title_goes_on(self) -> None:
        self.assertEqual(words("Run `cat x\n| head` now. Then"), ["Run `cat x | head` now.", "Then"])
        self.assertEqual(words("It reads\n`### Requirement: A`\nfirst."),
                         ["It reads `### Requirement: A` first."])

    def test_a_list_item_s_paragraphs_are_no_code(self) -> None:
        self.assertEqual(words("- one\n\n  two\n\n    three\n    goes on\n"),
                         ["one", "two", "three goes on"])

    def test_a_rename_s_lines_need_no_bullets(self) -> None:
        self.assertEqual(words("FROM: `### Requirement: A`\nTO: `### Requirement: B`\n"),
                         ["FROM: `### Requirement: A`", "TO: `### Requirement: B`"])

    def test_a_table_without_outer_pipes_has_rows_too(self) -> None:
        self.assertEqual(words("a | b\n--- | ---\nc | d\n\nend"),
                         ["a | b", "--- | ---", "c | d", "end"])

    def test_a_heading_after_an_empty_item_is_a_heading(self) -> None:
        self.assertEqual([s.level for s in carried.sentences("-\n# Title\n")], [1])

    def test_the_offsets_cover_the_marker_and_the_whole_sentence(self) -> None:
        text = "- One two\n  three. Four.\r\n"
        self.assertEqual([text[s.start:s.end] for s in carried.sentences(text)],
                         ["- One two\n  three.", "Four."])


class DeltaSpecs(Case):
    def modified(self, block: str, head: str = "## MODIFIED Requirements\n\n") -> str:
        self.repo.write(DELTA, head + block)
        return self.judged(self.read()[1])

    def test_only_carried_text_needs_no_cold_read(self) -> None:
        # @scenario prose: A commit that adds only carried text needs no cold read
        self.repo.write(DELTA, "## MODIFIED Requirements\n\n" + RETRIES)
        self.assert_signs_without_a_read()

    def test_a_sentence_of_a_file_that_is_no_source_is_judged(self) -> None:
        # @scenario prose: A sentence copied from a file that is no source is judged
        self.repo.write("docs/setup.md", "Run the tool once.\n")
        self.repo.commit("docs\n")
        self.repo.write("README.md", "Run the tool once.\n")
        self.assertEqual(self.judged(self.read()[1]), "Run the tool once.")

    def test_a_rewrapped_sentence_is_carried(self) -> None:
        # @scenario prose: A rewrapped sentence is carried
        self.repo.write(DELTA, "## MODIFIED Requirements\n\n" + RETRIES.replace(
            "The tool SHALL retry twice. It SHALL log each try.",
            "The tool\nSHALL  retry twice. It SHALL\nlog each try.").replace("- **", "1. **"))
        self.assert_signs_without_a_read()

    def test_a_sentence_with_one_changed_word_is_judged_whole(self) -> None:
        # @scenario prose: A sentence with one changed word is judged whole
        self.assertEqual(self.modified(RETRIES.replace("twice", "three times")),
                         "The tool SHALL retry three times.")

    def test_only_an_added_sentence_and_scenario_are_judged(self) -> None:
        # @scenario prose: Sentences of the requirement in force are carried
        added = "#### Scenario: Two\n- **WHEN** both fail\n- **THEN** it stops\n"
        self.assertEqual(
            self.modified(RETRIES.replace("each try.", "each try. It SHALL wait.") + added),
            "It SHALL wait. " + " ".join(added.split()))

    def test_the_default_branch_is_the_first_the_clone_has(self) -> None:
        # The scenario's last line: which branch is the default one.
        # @scenario prose: Sentences of the requirement in force are carried
        def branch(name: str, number: int) -> None:
            self.repo.write(SPEC, BASE.replace("twice", f"{number} times"))
            self.repo.git("commit", "-q", "-m", name)
            self.repo.git("update-ref", name, "HEAD")

        names = ["refs/heads/master", "refs/heads/main", "refs/remotes/origin/master",
                 "refs/remotes/origin/main", "refs/remotes/origin/trunk"]
        self.repo.git("update-ref", "-d", "refs/heads/main")
        for number, name in enumerate(names):
            branch(name, number)
            if name.endswith("trunk"):
                self.repo.git("symbolic-ref", "refs/remotes/origin/HEAD", name)
            self.repo.write(DELTA, "## MODIFIED Requirements\n\n"
                            + RETRIES.replace("twice", f"{number} times"))
            self.assert_signs_without_a_read()
            self.repo.git("rm", "-qf", DELTA)

    def test_an_added_requirement_is_judged_whole(self) -> None:
        # @scenario prose: An added requirement is judged whole
        block = RETRIES.replace("Retries stop", "Reads stop")
        self.assertEqual(self.modified(block, "## ADDED Requirements\n\n"),
                         " ".join(block.split()))

    def test_a_modified_requirement_is_not_compared_with_another(self) -> None:
        self.assertEqual(
            self.modified(RETRIES.replace("each try.", "each try. The tool SHALL delete old "
                                                       "lines.")),
            "The tool SHALL delete old lines.")

    def test_a_quoted_heading_is_no_heading_of_the_delta(self) -> None:
        quoted = "> ## Answer: a title\n> Yes.\n\nIt SHALL stop.\n"
        self.assertEqual(self.modified("### Requirement: New\n" + quoted,
                                       "## ADDED Requirements\n\n"),
                         "### Requirement: New " + " ".join(quoted.split()))
        base = BASE.replace("each try.\n", "each try.\n\n" + quoted)
        self.repo.write(SPEC, base)
        self.repo.git("commit", "-q", "-m", "quote")
        self.repo.git("branch", "-f", "main", "HEAD")
        self.repo.write(DELTA, "## MODIFIED Requirements\n\n"
                        + base[base.index("### Requirement: R"):base.index("### Requirement: O")])
        self.assert_signs_without_a_read()

    def test_an_indented_heading_is_no_heading_of_the_delta(self) -> None:
        line = "## Totals: the tool SHALL drop a line it cannot send"
        self.assertEqual(self.modified(RETRIES.rstrip("\n") + f"\n  {line}\n"), line)

    def test_a_rename_without_bullets_is_read_too(self) -> None:
        self.assertEqual(
            self.modified("FROM: `### Requirement: Retries stop`\n"
                          "TO: `### Requirement: Retries end`\n", "## RENAMED Requirements\n\n"),
            "TO: `### Requirement: Retries end`")

    def test_a_renamed_requirement_is_compared_under_its_old_title(self) -> None:
        # @scenario prose: A renamed requirement is compared under its old title
        renamed = ("## RENAMED Requirements\n\n- FROM: `### Requirement: Retries stop`\n"
                   "- TO: `### Requirement: Retries stop after an hour`\n\n"
                   "## MODIFIED Requirements\n\n")
        block = RETRIES.replace("Retries stop", "Retries stop after an hour")
        self.assertEqual(
            self.modified(block.replace("twice", "for an hour"), renamed),
            "- TO: `### Requirement: Retries stop after an hour` "
            "### Requirement: Retries stop after an hour The tool SHALL retry for an hour.")

    def test_a_removed_requirement_s_title_is_carried(self) -> None:
        # @scenario prose: A removed requirement's title is carried
        for title in ("### Requirement: Old lines go", "- `### Requirement: Old lines go`"):
            self.assertEqual(self.modified(f"{title}\n\n**Reason**: Nobody reads them.\n",
                                           "## REMOVED Requirements\n\n"),
                             "**Reason**: Nobody reads them.")
        self.assertIn("### Requirement: Gone",
                      self.modified("### Requirement: Gone\n\n**Reason**: None.\n",
                                    "## REMOVED Requirements\n\n"))


class Stacked(Case):
    """A change that builds on another, in a copy of this skill beside a
    stand-in for spec-check."""

    AUDIT = """### Requirement: Reads stop
The tool SHALL read twice. It SHALL log each read.
"""

    def setUp(self) -> None:
        super().setUp()
        self.clone = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.clone)
        agents = carried.HERE.parent.parent.parent
        shutil.copytree(agents / "lib", self.clone / "lib")
        shutil.copytree(carried.HERE.parent, self.clone / "skills" / "prose",
                        ignore=shutil.ignore_patterns("test_*", "__pycache__"))
        self.repo.write("openspec/changes/audit/proposal.md",
                        "## Why\n\nBuilds on: trail (o/r#5)\n")
        self.repo.write(DELTA, "## MODIFIED Requirements\n\n"
                        + self.AUDIT.replace("read twice.", "read twice. It SHALL wait."))

    def signing(self, token: str, *extra: str) -> "CompletedProcess[str]":
        return run([sys.executable, str(self.clone / "skills/prose/scripts/prose.py"), "check",
                    "-F", "-", "--pass", token, *extra], cwd=self.repo.path, stdin=MESSAGE)

    def spec_check(self, code: str) -> None:
        where = self.clone / "skills/spec-check/scripts/spec_check.py"
        where.parent.mkdir(parents=True, exist_ok=True)
        where.write_text("import json, os, pathlib, sys\n" + code, encoding="utf-8")

    def fails(self, why: str) -> None:
        """The call compares with the default branch only, and its warning
        says why."""
        result = self.signing(self.first())
        brief = self.brief(result)
        self.assertIn("The tool SHALL read twice.", brief)
        self.assertNotIn("[carried ", brief[brief.index("### Requirement"):])
        self.assertIn("audit builds on another change", result.stderr)
        self.assertIn("compared with the default branch only", result.stderr)
        self.assertIn(why, result.stderr)

    def test_sentences_of_a_change_it_builds_on_are_carried(self) -> None:
        # @scenario prose: Sentences of a change it builds on are carried
        self.spec_check("assert sys.argv[1:] == ['base-specs', 'audit'], sys.argv\n"
                        "assert pathlib.Path('openspec').is_dir()\n"
                        f"print(json.dumps({{'log': {BASE + self.AUDIT!r}}}))\n")
        token = self.first()
        result = self.signing(token)
        self.assertEqual(self.judged(self.brief(result).replace(f" {token}]", "]")),
                         "## Why Builds on: trail (o/r#5) It SHALL wait.")
        self.assertNotIn("compared with", result.stderr)

    def test_a_proposal_with_crlf_line_endings_builds_on_another_too(self) -> None:
        self.spec_check("sys.exit('ran')\n")
        self.repo.write("openspec/changes/audit/proposal.md",
                        "## Why\r\n\r\n```\r\nx\r\n```\r\n\r\nBuilds on: trail (o/r#5)\r\n")
        self.fails("ran")

    def test_text_of_a_change_that_cannot_be_read_is_judged(self) -> None:
        # @scenario prose: Text of a change that cannot be read is judged
        self.spec_check("sys.exit('error [stack] trail (o/r#5): GitHub does not return it')\n")
        self.fails("trail (o/r#5): GitHub does not return it")

    def test_a_spec_check_without_the_command_is_no_source(self) -> None:
        self.fails("No such file")
        self.spec_check("sys.exit(\"invalid choice: 'base-specs'\")\n")
        self.fails("invalid choice: 'base-specs'")
        self.spec_check("print('not json')\n")
        self.fails("it printed no JSON object")

    def test_a_change_that_builds_on_none_runs_no_spec_check(self) -> None:
        self.spec_check("sys.exit('ran')\n")
        self.repo.write("openspec/changes/audit/proposal.md",
                        "## Why\n\n```\nBuilds on: trail (o/r#5)\n```\n")
        self.assertNotIn("ran", self.signing(self.first()).stderr)

    def test_the_call_that_checks_the_report_runs_no_spec_check(self) -> None:
        self.spec_check(f"print(json.dumps({{'log': {self.AUDIT!r}}}))\n")
        token = self.first()
        self.brief(self.signing(token))
        self.spec_check("sys.exit('ran')\n")
        report = ("Item 1: read straight through.\nItem 2: read straight through.\n"
                  "Item 1, understood: It builds on trail.\nItem 2, understood: It waits.\n")
        signed = self.signing(token, *self.answer(token, report,
                                                  "Item 1: matches\nItem 2: matches\n"))
        self.assertEqual(signed.returncode, 0, signed.stdout + signed.stderr)
        self.assertNotIn("ran", signed.stderr)


class StackedForReal(unittest.TestCase):
    """prose with spec-check's own base-specs command, in the repository and
    with the stand-in for gh that spec-check's tests build."""

    def test_prose_reads_what_base_specs_prints(self) -> None:
        # @scenario prose: Sentences of a change it builds on are carried
        sys.path.insert(0, str(carried.SPEC_CHECK.parent))
        self.addCleanup(sys.path.remove, str(carried.SPEC_CHECK.parent))
        import test_spec_check as spec
        stack = spec.Stack(self)
        text = spec.modified("Changes are logged", spec.AUDIT)
        stack.dependency(172, "audit", text.replace("MODIFIED", "ADDED"), cap="log")
        stack.repo.change("search", spec.stacked_proposal("audit (acme/widgets#172)"),
                          spec.modified("Changes are logged", spec.AUDIT, spec.SEARCH), cap="log")
        stack.repo.git("add", "-A")

        def check(*args: str) -> "CompletedProcess[str]":
            return run([sys.executable, str(carried.HERE / "prose.py"), "check", "-F", "-", *args],
                       cwd=stack.repo.path, stdin=MESSAGE, env=stack.env())

        token = pass_token(check("--goals", "review it", "--goals-for", "**", "read it").stdout)
        result = check("--pass", token)
        self.assertEqual(result.returncode, prose.COLD_READ_NEEDED, result.stdout + result.stderr)
        self.assertEqual(result.stderr, "")
        where = re.search(r"^Brief file: (.*)$", result.stdout, re.M)
        assert where
        brief = pathlib.Path(where.group(1)).read_text(encoding="utf-8")
        delta = brief.split("--- openspec/changes/search/specs/log/spec.md ---")[1]
        shown = re.sub(r"^ *\d+ +", "", delta, flags=re.M)
        runs = re.findall(rf"\[carried {token}\](.*?)\[/carried {token}\]", shown, re.S)
        self.assertIn(spec.AUDIT, "".join(runs))
        self.assertIn(spec.SEARCH, shown)
        self.assertNotIn(spec.SEARCH, "".join(runs))


class Archives(Case):
    """What `openspec archive` of OpenSpec 2.0.0 made of these deltas, run on
    2026-12-24."""

    RENAME = """## RENAMED Requirements

- FROM: `### Requirement: Retries stop`
- TO: `### Requirement: Retries stop after an hour`
"""
    TRAIL = """## Purpose

The trail shows who changed what, for a person who audits the tool.

## ADDED Requirements

### Requirement: Each change leaves a line
The trail SHALL hold a line for each change.

#### Scenario: A change
- **WHEN** a person changes a setting
- **THEN** the trail holds a line for it
"""
    NEW = """# trail Specification

## Purpose
The trail shows who changed what, for a person who audits the tool.

## Requirements

"""

    def archive(self, change: str = "audit", folder: str = "2026-12-24-audit") -> None:
        for name, text in (("log", self.RENAME), ("trail", self.TRAIL)):
            self.repo.write(f"openspec/changes/{change}/specs/{name}/spec.md", text)
        self.repo.write(f"openspec/changes/{change}/proposal.md", "## Why\n\nPeople ask.\n")
        self.repo.commit("propose\n")
        (self.repo.path / "openspec/changes/archive").mkdir()
        self.repo.git("mv", f"openspec/changes/{change}",
                      f"openspec/changes/archive/{folder}")
        self.repo.write(SPEC, BASE.replace("Retries stop", "Retries stop after an hour"))
        self.trail = self.NEW + self.TRAIL[self.TRAIL.index("### "):]
        self.repo.write("openspec/specs/trail/spec.md", self.trail)

    def test_an_archive_commit_needs_no_cold_read(self) -> None:
        # @scenario prose: An archive commit needs no cold read
        self.archive()
        self.assert_signs_without_a_read()

    def test_a_change_named_with_a_date_keeps_its_name_when_archived(self) -> None:
        # `openspec archive` adds no second date to such a name.
        self.archive("2026-12-20-audit", "2026-12-20-audit")
        self.assert_signs_without_a_read()

    def test_a_sentence_the_archived_delta_lacks_is_judged(self) -> None:
        # @scenario prose: A sentence the archived delta lacks is judged
        self.archive()
        self.repo.write("openspec/specs/trail/spec.md",
                        self.trail.replace("SHALL hold", "SHALL keep"))
        brief = self.read()[1]
        self.assertEqual(self.judged(brief), "The trail SHALL keep a line for each change.")
        self.assertNotIn("2. A doc passage", brief)

    def test_a_placeholder_purpose_is_judged(self) -> None:
        # @scenario prose: A placeholder Purpose is judged
        placeholder = "TBD - created by archiving change audit. Update Purpose after archive."
        purpose = "The trail shows who changed what, for a person who audits the tool."
        self.TRAIL = self.TRAIL[self.TRAIL.index("## ADDED"):]
        self.NEW = self.NEW.replace(purpose, placeholder)
        self.archive()
        self.assertEqual(self.judged(self.read()[1]), placeholder)

    def test_a_sentence_reworded_in_both_places_is_judged_once(self) -> None:
        # @scenario prose: A sentence reworded in both places is judged once
        self.archive()
        delta = "openspec/changes/archive/2026-12-24-audit/specs/trail/spec.md"
        self.repo.write(delta, self.TRAIL.replace("SHALL hold", "SHALL keep"))
        self.repo.write("openspec/specs/trail/spec.md",
                        self.trail.replace("SHALL hold", "SHALL keep"))
        brief = self.read()[1]
        self.assertEqual(re.findall(r"^\d+\. .*", brief, re.M),
                         [f"1. A doc passage: {delta}, line 8, read in its section."])

    def test_an_edit_of_a_spec_in_force_without_an_archive_is_judged(self) -> None:
        self.archive()
        self.repo.commit("archive\n")
        self.repo.write("openspec/specs/trail/spec.md", self.trail + "\n" + self.TRAIL)
        self.assertIn("### Requirement: Each change leaves a line", self.judged(self.read()[1]))


class Findings(Case):
    """A delta that modifies a requirement whose second sentence is new."""

    def setUp(self) -> None:
        super().setUp()
        self.repo.write(DELTA, "## MODIFIED Requirements\n\n" + RETRIES.replace(
            "twice. It", "twice. It SHALL wait. It"))
        self.token = self.first()
        self.needed = self.signing(self.token)
        self.text = self.brief(self.needed)

    UNDERSTOOD = "Item 1, understood: The tool always waits.\n"

    def sign(self, report: str, answers: str) -> "CompletedProcess[str]":
        self.repo.write(DELTA, "## MODIFIED Requirements\n\n" + RETRIES.replace(
            "twice. It", "twice. It SHALL wait a minute. It"))
        return self.signing(self.token, *self.answer(self.token, report + self.UNDERSTOOD,
                                                     answers + "Item 1: matches\n"))

    def test_a_changed_sentence_is_shown_among_carried_ones(self) -> None:
        # @scenario prose: A changed sentence is shown among carried ones
        opening, closing = f"[carried {self.token}]", f"[/carried {self.token}]"
        self.assertIn(f"The tool SHALL retry twice.{closing} It SHALL wait. "
                      f"{opening}It SHALL log each try.", self.text)
        self.assertEqual(self.text.count(opening), self.text.count(closing))
        asked = " ".join(prose.COLD_READ.read_text(encoding="utf-8").split())
        self.assertIn("`[carried <token>]` and `[/carried <token>]`", asked)
        self.assertIn("Report nothing about it", asked)

    def test_the_author_is_told_to_leave_carried_text(self) -> None:
        # @scenario prose: The call that prints the brief says to leave carried text
        self.assertIn(f"between [carried {self.token}] and [/carried {self.token}]",
                      self.needed.stdout)
        self.assertIn("Do not reword what is between the marks", self.needed.stdout)

    def test_a_finding_about_carried_text_needs_no_answer(self) -> None:
        # @scenario prose: A finding about carried text does not block signing
        report = (f"Finding 1, item 1, guessed: «It SHALL log each try.[/carried {self.token}]» "
                  "Log where?\nFinding 2, item 1, guessed: «It SHALL wait.» How long?\n")
        for answers in ("2. fixed\n", "1. kept: no\n2. fixed\n"):
            with self.subTest(answers=answers):
                signed = self.sign(report, answers)
                self.assertEqual(signed.returncode, 0, signed.stdout + signed.stderr)
                self.assertIn("cold read: 1 finding, 1 fixed, 0 kept", signed.stdout)
                self.assertNotIn("Log where?", signed.stdout + signed.stderr)
            self.setUp()
            report = report.replace(report[report.index("/carried ") + 9:][:16], self.token)

    def test_a_finding_that_also_quotes_new_words_needs_an_answer(self) -> None:
        # @scenario prose: A finding that also quotes new words needs an answer
        refused = self.sign(
            f"Finding 1, item 1, guessed: «retry twice.[/carried {self.token}] It SHALL wait» "
            "Wait when?\n", "")
        self.assertEqual(refused.returncode, 2, refused.stdout)
        self.assertIn("does not answer finding 1", refused.stderr)

    def test_words_in_both_carried_and_new_text_need_an_answer(self) -> None:
        refused = self.sign("Finding 1, item 1, guessed: «It SHALL» What is it?\n", "")
        self.assertEqual(refused.returncode, 2, refused.stdout)

    def test_a_finding_about_text_neither_carried_nor_new_needs_an_answer(self) -> None:
        head = "## ADDED Requirements\n\n### Requirement: New\nIt SHALL stop at once.\n\n"
        self.repo.write(DELTA, head)
        self.repo.commit("propose\n")
        self.repo.write(DELTA, head + "## MODIFIED Requirements\n\n"
                        + RETRIES.replace("each try.", "each try. It SHALL wait."))
        token = self.first()
        self.assertIn("It SHALL stop at once.", self.brief(self.signing(token)))
        refused = self.signing(token, *self.answer(
            token, "Finding 1, item 1, guessed: «It SHALL stop at once.» What?\n"
            + self.UNDERSTOOD, "Item 1: matches\n"))
        self.assertEqual(refused.returncode, 2, refused.stdout)
        self.assertIn("does not answer finding 1", refused.stderr)

    def test_a_quote_of_nothing_but_a_mark_is_refused(self) -> None:
        refused = self.sign(f"Finding 1, item 1, guessed: «[carried {self.token}]» What?\n",
                            "1. fixed\n")
        self.assertEqual(refused.returncode, 2, refused.stdout)
        self.assertIn("quotes no words in finding 1", refused.stderr)

    def test_what_the_brief_carried_decides_when_the_source_has_changed(self) -> None:
        self.repo.git("branch", "-D", "main")
        signed = self.sign("Finding 1, item 1, guessed: «It SHALL log each try.» Where?\n", "")
        self.assertEqual(signed.returncode, 0, signed.stdout + signed.stderr)
        self.assertIn("cold read: no findings", signed.stdout)

    def test_a_brief_recorded_without_carried_text_still_signs(self) -> None:
        # As the version of prose before this one recorded it.
        where = prose.pass_dir(self.repo.path) / self.token
        record = prose.json.loads(where.read_text(encoding="utf-8"))
        del record["cold"]["carried"], record["cold"]["bases"]
        where.write_text(prose.json.dumps(record), encoding="utf-8")
        refused = self.sign("Finding 1, item 1, guessed: «It SHALL log each try.» Where?\n", "")
        self.assertIn("does not answer finding 1", refused.stderr)

    def test_a_re_sign_after_the_source_changed_reads_again(self) -> None:
        signed = self.sign("Item 1: read straight through.\n", "")
        self.assertEqual(signed.returncode, 0, signed.stdout + signed.stderr)
        self.assertEqual(self.signing(self.first()).returncode, 0)
        self.repo.git("branch", "-D", "main")
        self.assertEqual(self.signing(self.first()).returncode, prose.COLD_READ_NEEDED)


class EditedBodies(unittest.TestCase):
    """`sign --edits`, with a stand-in for gh that serves BODY."""

    URL = "https://github.com/o/r/issues/5"
    BODY = ("Intro line.\n\n## Problem\n\nIt fails.\n\n## Decision\n\nWe retry. We log.\n\n"
            "### Why\n\nIt is cheap.\n\n## Open\n\nNothing.")

    def setUp(self) -> None:
        self.folder = pathlib.Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        self.serve(self.BODY.replace("\n", "\r\n") + "\r\n\r\nprose ✓ 123456")

    def serve(self, body: Optional[str], status: int = 0) -> None:
        gh = self.folder / "gh"
        gh.write_text(f"#!{sys.executable}\nimport json, sys\n"
                      "assert sys.argv[1:] == ['api', '--hostname', 'github.com', "
                      "'repos/o/r/issues/5'], sys.argv\n"
                      f"print(json.dumps({{'body': {body!r}}}))\n"
                      f"if {status}: sys.exit('gh: Not Found (HTTP 404)')\n", encoding="utf-8")
        gh.chmod(0o755)

    def sign(self, *args: str, body: str = "") -> "CompletedProcess[str]":
        env = {**os.environ, "PATH": f"{self.folder}{os.pathsep}{os.environ['PATH']}"}
        return run([sys.executable, str(carried.HERE / "prose.py"), "sign", *args],
                   cwd=self.folder, stdin=body, env=env)

    def token(self) -> str:
        return pass_token(self.sign("--goals", "learn what is decided").stderr)

    def post(self, body: str, url: str = URL) -> tuple[str, "CompletedProcess[str]"]:
        token = self.token()
        return token, self.sign("--pass", token, "--edits", url, body=body)

    def shown(self, body: str) -> str:
        """The post as the brief shows it, the marks without their token."""
        token, result = self.post(body)
        self.assertEqual(result.returncode, prose.COLD_READ_NEEDED, result.stderr)
        text = result.stderr.split("\n   ----\n")[1]
        return re.sub(r"^   ", "", text, flags=re.M).replace(f" {token}]", "]")

    def test_an_added_section_is_judged_alone(self) -> None:
        # @scenario prose: A section added to an issue is judged alone
        self.assertEqual(self.shown(self.BODY + "\n\n## Order\n\nThis goes first.\n"),
                         "## Order\n\nThis goes first.")

    def test_only_the_changed_section_is_shown(self) -> None:
        # @scenario prose: Other sections are left out of the brief
        self.assertEqual(self.shown(self.BODY.replace("We log.", "We wait. We log.")),
                         "[carried]## Decision\n\nWe retry.[/carried] We wait. [carried]We log."
                         "\n\n### Why\n\nIt is cheap.[/carried]")

    def test_a_quoted_heading_ends_no_section(self) -> None:
        body = "## Decision\n\nWe retry.\n\n> ## Answer\n> Yes.\n\nAgreed.\n\n## Open\n\nNothing."
        self.serve(body)
        self.assertEqual(self.shown(body.replace("retry.", "retry. We wait.")),
                         "[carried]## Decision\n\nWe retry.[/carried] We wait.\n\n"
                         "[carried]> ## Answer\n> Yes.\n\nAgreed.[/carried]")

    def test_a_change_in_a_nested_section_shows_only_that_one(self) -> None:
        # @scenario prose: The smallest section around a change is shown
        self.assertEqual(self.shown(self.BODY.replace("cheap", "easy")),
                         "[carried]### Why[/carried]\n\nIt is easy.")

    def test_text_before_the_first_heading_is_a_section(self) -> None:
        # @scenario prose: The smallest section around a change is shown
        self.assertEqual(self.shown(self.BODY.replace("Intro line.", "New intro.")), "New intro.")
        shown = self.shown(self.BODY.replace("Intro line.", "New intro.")
                           .replace("Nothing.", "One thing."))
        self.assertEqual(shown, "New intro.\n\n(sections that did not change are left out here)"
                                "\n\n[carried]## Open[/carried]\n\nOne thing.")

    def test_adjacent_changed_sections_have_nothing_left_out_between_them(self) -> None:
        self.assertEqual(
            self.shown(self.BODY.replace("cheap", "easy").replace("Nothing.", "One thing.")),
            "[carried]### Why[/carried]\n\nIt is easy.\n\n[carried]## Open[/carried]\n\n"
            "One thing.")

    def test_an_edit_that_only_cuts_needs_no_cold_read(self) -> None:
        # @scenario prose: An edit that only cuts needs no cold read
        cut = self.BODY.replace("It fails.\n\n", "")
        token, signed = self.post(cut)
        self.assertEqual(signed.returncode, 0, signed.stderr)
        self.assertEqual(signed.stdout, prose.sign(cut))
        self.assertEqual(self.sign("--pass", token, body=cut).returncode, 2)

    def test_without_edits_the_whole_body_is_judged(self) -> None:
        # @scenario prose: A body written afresh is judged whole
        body = "## New\n\nIt fails. We retry. All else is new.\n"
        result = self.sign("--pass", self.token(), body=body)
        self.assertEqual(result.returncode, prose.COLD_READ_NEEDED)
        self.assertIn("It fails. We retry. All else is new.", result.stderr)
        self.assertNotIn("[carried ", result.stderr.split("Items:")[1])

    def test_an_edit_of_a_deferred_body_is_judged_whole(self) -> None:
        # @scenario prose: An edit of a deferred body is judged whole
        self.serve(prose.sign(self.BODY, deferred=True))
        self.assertEqual(self.shown(self.BODY + " More."), self.BODY + " More.")

    def test_an_empty_body_is_an_empty_source(self) -> None:
        self.serve(None)
        self.assertEqual(self.shown(self.BODY), self.BODY)

    def test_a_body_that_cannot_be_read_stops_the_signature(self) -> None:
        # @scenario prose: GitHub does not return the body
        self.serve("", status=1)
        token, refused = self.post(self.BODY)
        self.assertEqual((refused.returncode, refused.stdout), (2, ""))
        self.assertIn("Not Found (HTTP 404)", refused.stderr)
        self.assertIn("Signing without --edits has the whole body judged", refused.stderr)
        again = self.sign("--pass", token, body=self.BODY)
        self.assertEqual(again.returncode, prose.COLD_READ_NEEDED, again.stderr)

    def test_a_url_of_anything_else_is_refused(self) -> None:
        for url in (self.URL + "#issuecomment-7", "https://github.com/o/r", "5"):
            token, refused = self.post(self.BODY, url)
            self.assertEqual(refused.returncode, 2)
            self.assertIn("--edits takes the URL of an issue or a pull request", refused.stderr)
            again = self.sign("--pass", token, body=self.BODY)
            self.assertEqual(again.returncode, prose.COLD_READ_NEEDED, again.stderr)

    def test_the_call_with_the_report_reads_no_body(self) -> None:
        self.report(self.BODY.replace("We log.", "We wait. We log."), "It is cheap.")

    def test_a_quote_of_a_wrapped_block_quote_may_leave_out_its_markers(self) -> None:
        self.serve(self.BODY + "\n\n> It fails\n> often.")
        self.report(self.BODY + " So it stays.\n\n> It fails\n> often.", "It fails often.")

    def report(self, body: str, quote: str) -> None:
        """Signs body with a report whose one finding quotes these words of
        carried text, unanswered, while gh fails."""
        token, _ = self.post(body)
        self.serve("", status=1)
        folder = self.folder
        (folder / "report.txt").write_text(
            f"cold-read {token}\nFinding 1, item 1, guessed: «{quote}» What is?\n"
            "Item 1, understood: They wait.\n", encoding="utf-8")
        (folder / "answers.txt").write_text(f"dispositions {token}\nItem 1: matches\n",
                                            encoding="utf-8")
        signed = self.sign("--pass", token, "--edits", self.URL, "--cold-read", "report.txt",
                           "--dispositions", "answers.txt", body=body)
        self.assertEqual(signed.returncode, 0, signed.stderr)
        self.assertEqual(signed.stdout, prose.sign(body))


class Markers(Case):
    def test_a_marker_in_a_delta_spec_stops_the_check(self) -> None:
        # @scenario prose: A marker in a delta spec stops the check
        self.repo.write(DELTA, "## MODIFIED Requirements\n\n<!-- prose:verbatim begin -->\n"
                        + RETRIES)
        result = self.repo.prose("check", "-F", "-", "--goals", "review it", stdin=MESSAGE)
        self.assertEqual(result.returncode, 2, result.stdout)
        self.assertIn(f"{DELTA}:3: a prose:verbatim marker", result.stderr)

    def test_a_fenced_marker_in_a_delta_spec_is_text(self) -> None:
        self.repo.write(DELTA, "## MODIFIED Requirements\n\n" + RETRIES
                        + "\n```\n<!-- prose:verbatim begin -->\n```\n")
        self.first()

    def test_a_commit_that_deletes_a_delta_spec_is_not_refused(self) -> None:
        self.repo.write(DELTA, "## MODIFIED Requirements\n\n" + RETRIES)
        self.repo.commit("propose\n")
        self.repo.git("rm", "-q", DELTA)
        self.first()

    def test_a_marked_block_in_a_guide_is_still_skipped(self) -> None:
        # @scenario prose: A marked block in a guide is still skipped
        self.repo.write("docs/chat.md", "<!-- prose:verbatim begin -->\nHi there\n"
                        "<!-- prose:verbatim end -->\n")
        result = self.signing(self.first())
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("; verbatim: 1 block", block_trailer(result.stdout))


if __name__ == "__main__":
    unittest.main()
