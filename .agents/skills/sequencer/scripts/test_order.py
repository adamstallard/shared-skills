"""Tests for the order: which items it holds, the edges every rule sets,
ties, cycles and overrides, as `order` computes them on a repository in
memory."""

import json
import os
import random
import re
import subprocess
import sys
import tempfile
import unittest
from itertools import combinations, permutations
from typing import Any
from unittest import mock

import changes
import record
import render
import sequencer
from data import Blocker, Comment
from fake_github import FakeRepo, FileValue, REPO, FakeCli, Symlink, at, bot, change_files, person
from order import Order, compute, fewest_broken, join_and
from seq_test_support import (holds, index, line, make_repo, order_issue, order_of, publish, text_of,
                              with_workflow)

T = "An open condition never ends a running service"


class Holds(unittest.TestCase):
    def test_issue_linked_to_nothing(self) -> None:
        # @scenario sequencer: An issue linked to nothing is not ordered
        r = make_repo()
        r.add_issue(5, "just a note")
        r.add_pull(6)
        o, _ = order_of(r)
        self.assertFalse(holds(o, 5))
        order_issue(r, 40)
        self.assertEqual(publish(r)[0], 0)
        self.assertEqual(r.edited(5), [])

    def test_blocked_issue(self) -> None:
        # @scenario sequencer: A blocked issue is ordered
        r = make_repo()
        r.add_issue(9)
        r.add_issue(12, "Depends on #9")
        o, _ = order_of(r)
        self.assertTrue(holds(o, 12) and holds(o, 9))

    def test_order_issue_never_ordered(self) -> None:
        # @scenario sequencer: The order's issue is never ordered
        r = make_repo()
        order_issue(r, 40)
        r.add_issue(12, "Depends on #40")
        o, _ = order_of(r)
        self.assertFalse(holds(o, 40))
        publish(r)
        self.assertNotIn("# Sequencer", r.issues[40].body)


class Ties(unittest.TestCase):
    def test_closing_reference_shares_place(self) -> None:
        # @scenario sequencer: A pull request and the issue it closes share a place
        r = make_repo()
        r.add_pull(1)
        r.add_pull(2)
        r.add_issue(43)
        r.add_pull(50, closing=(43,))
        o, _ = order_of(r)
        self.assertEqual(line(o, 50).place, 3)
        self.assertEqual(line(o, 43).place, 3)
        self.assertEqual(line(o, 43).block, ["closed by #50"])

    def test_part_of_takes_place(self) -> None:
        # @scenario sequencer: A pull request doing part of an issue's work takes its place
        r = make_repo()
        r.add_pull(1)
        r.add_pull(2)
        r.add_issue(107)
        r.add_issue(112)
        r.add_pull(108, "Part of #107 and #112")
        o, _ = order_of(r)
        for n in (107, 112):
            self.assertEqual(line(o, n).place, 3)
            self.assertEqual(line(o, n).block, ["#108 does part of it"])

    def test_stacked_closes_line(self) -> None:
        # @scenario sequencer: A stacked pull request's Closes line ties it
        # @scenario sequencer: A closing keyword in capitals ties
        for body in ("Closes #43", "CLOSES #43"):
            r = make_repo()
            r.add_pull(25, head_ref="spec/inquisitor")
            r.add_issue(43)
            r.add_pull(64, body, base="spec/inquisitor")
            o, _ = order_of(r)
            self.assertEqual(line(o, 43).place, line(o, 64).place)
            self.assertEqual(line(o, 43).block, ["closed by #64"])

    def test_lower_case_part_of_and_prose_tie_nothing(self) -> None:
        # @scenario sequencer: A lower-case `part of` ties nothing
        # @scenario sequencer: Naming an issue in prose ties no pull request to it
        for body in ("part of #107", "Implements the docs part of #107"):
            r = make_repo()
            r.add_issue(107)
            r.add_pull(108, body)
            o, _ = order_of(r)
            self.assertFalse(holds(o, 107))
            self.assertIn("tied to no issue", text_of(o, 108))

    def test_two_closers(self) -> None:
        # @scenario sequencer: An issue two pull requests close follows the one opened earlier
        r = make_repo()
        r.add_issue(43)
        r.add_pull(50, closing=(43,))
        r.add_pull(57, closing=(43,))
        o, _ = order_of(r)
        self.assertEqual(line(o, 43).place, line(o, 50).place)
        self.assertEqual(line(o, 43).block, ["closed by #50"])

    def test_issue_link_moves_onto_its_pull_requests(self) -> None:
        # @scenario sequencer: An issue's own link moves onto every pull request tied to it
        r = make_repo()
        r.add_issue(61)
        r.add_issue(43, "Depends on #61")
        r.add_pull(50, closing=(43,))
        r.add_pull(51, "Part of #43")
        o, _ = order_of(r)
        self.assertIn("after #61: #43 depends on it", text_of(o, 50))
        self.assertIn("after #61: #43 depends on it", text_of(o, 51))
        self.assertEqual(line(o, 43).place, line(o, 50).place)

    def test_issue_depending_on_its_parts(self) -> None:
        # @scenario sequencer: An issue that depends on its own parts sets no cycle
        r = make_repo()
        r.add_issue(107, "Depends on #108, #109")
        r.add_pull(108, "Part of #107")
        r.add_pull(109, "Part of #107")
        o, _ = order_of(r)
        self.assertNotIn("after", text_of(o, 108) + text_of(o, 109))
        self.assertNotEqual(line(o, 108).place, line(o, 109).place)
        self.assertEqual(line(o, 107).place, line(o, 108).place)

    def test_item_after_issue_waits_on_every_tied_pull_request(self) -> None:
        # @scenario sequencer: An item after an issue comes after every pull request tied to it
        r = make_repo()
        r.add_issue(107)
        r.add_pull(70, "Depends on #107")
        r.add_pull(108, "Part of #107")
        r.add_pull(109, "Part of #107")
        r.add_pull(110, "Closes #107")
        o, _ = order_of(r)
        for n in (108, 109, 110):
            self.assertIn(f"after #{n}: depends on #107", text_of(o, 70))
            self.assertLess(index(o, n), index(o, 70))

    def test_outside_authors_tie_moves_nothing(self) -> None:
        # @scenario sequencer: An outside author's closing reference moves nothing
        r = make_repo()
        r.add_issue(43)
        r.add_pull(48, "Fixes #43", author=person("zed"))
        r.add_pull(50, closing=(43,))
        o, _ = order_of(r)
        self.assertEqual(line(o, 43).place, line(o, 50).place)
        self.assertIn("not counted: tied to #43, opened by `zed`", text_of(o, 48))
        self.assertNotIn("tied to no issue", text_of(o, 48))
        r2 = make_repo()
        r2.add_issue(43)
        r2.add_pull(48, "Fixes #43", author=person("zed"))
        self.assertFalse(holds(order_of(r2)[0], 43))

    def test_trusted_app_pull_request(self) -> None:
        # @scenario sequencer: A trusted App's pull request counts as a writer's
        r = with_workflow(make_repo(), apps="octo-agent")
        r.add_issue(43)
        r.add_pull(90, "Part of #43", author=bot("octo-agent"))
        o, _ = order_of(r)
        self.assertEqual(line(o, 43).place, line(o, 90).place)


class Untied(unittest.TestCase):
    def test_pull_request_tied_to_no_issue(self) -> None:
        # @scenario sequencer: A pull request tied to no issue is listed
        r = make_repo()
        r.add_issue(43)
        r.add_pull(64, "the inquisitor's work", draft=True)
        o, _ = order_of(r)
        self.assertIn("tied to no issue", text_of(o, 64))

    def test_tie_to_another_repository(self) -> None:
        # @scenario sequencer: A tie to another repository's issue moves nothing
        r = make_repo()
        r.add_pull(64, "Part of octo/lib#7")
        o, text = order_of(r)
        self.assertNotIn("tied to no issue", text_of(o, 64))
        self.assertNotIn("octo/lib#7", text)

    def test_closing_note(self) -> None:
        # @scenario sequencer: A second issue after one keyword is named
        r = make_repo()
        r.add_issue(10)
        r.add_issue(123)
        r.add_pull(108, "Closes #10, #123", closing=(10,))
        o, _ = order_of(r)
        self.assertEqual(line(o, 10).place, line(o, 108).place)
        self.assertEqual(line(o, 123).place, line(o, 108).place)
        self.assertIn("#123 is not among GitHub's closing references: write `Closes` before it", line(o, 108).block)
        self.assertNotIn("#10 is not", " ".join(line(o, 108).block))

    def test_closing_note_names_another_repositorys_issue_plainly(self) -> None:
        r = make_repo()
        r.add_pull(90, "Closes octo/lib#7")
        o, _ = order_of(r)
        self.assertEqual(line(o, 90).block,
                         ["octo/lib#7 is not among GitHub's closing references: write `Closes` before it"])

    def test_tie_to_another_repository_ties_no_local_issue(self) -> None:
        r = make_repo()
        r.add_issue(7)
        r.add_pull(90, "Part of octo/lib#7")
        o, _ = order_of(r)
        self.assertEqual([ln.number for ln in o.lines], [90])

    def test_stacked_gets_no_note(self) -> None:
        # @scenario sequencer: A stacked pull request gets no closing note
        r = make_repo()
        r.add_issue(10)
        r.add_issue(123)
        r.add_pull(25, head_ref="spec/inquisitor")
        r.add_pull(64, "Closes #10, #123", base="spec/inquisitor")
        o, _ = order_of(r)
        self.assertNotIn("is not among GitHub's closing references", text_of(o, 64))


class ChangeHeads(unittest.TestCase):
    def test_stacked_copy_ignored(self) -> None:
        # @scenario sequencer: A stacked pull request's older copy is ignored
        # The stacked pull request's head still holds its base's change, unchanged.
        r = make_repo()
        r.add_pull(25, files=change_files("inquisitor", added=("R1",)), head_ref="spec/inquisitor")
        r.add_pull(64, base="spec/inquisitor",
                   files={"openspec/changes/inquisitor/tasks.md": "older copy", **change_files("seq", modified=("R1",))})
        o, _ = order_of(r)
        inq = [c for c in o.changes if c.name == "inquisitor"]
        self.assertEqual(len(inq), 1)
        self.assertEqual(inq[0].pr, 25)
        self.assertNotIn("older copy", inq[0].files.values())

    def test_older_pull_request_building_on_newer(self) -> None:
        # @scenario sequencer: A pull request that builds on a newer one does not take its change
        # The newer pull request keeps its own change.
        r = make_repo()
        prop = ("# seq\nBuilds on: github-app-relay-token (adamstallard/shared-skills#122)\n\n"
                "## Why\n\nx\n\n## What Changes\n\n- y\n")
        relay = change_files("github-app-relay-token", added=("Relay",))
        r.add_pull(64, files={**change_files("seq", proposal=prop),
                              **{k: f"{v}stale" for k, v in relay.items()}})
        r.add_pull(122, files=relay)
        o, _ = order_of(r)
        c = next(c for c in o.changes if c.name == "github-app-relay-token")
        self.assertEqual(c.pr, 122)
        self.assertNotIn("stale", "".join(c.files.values()))

    def test_candidates_all_building_on_another(self) -> None:
        # @scenario sequencer: A change whose candidates all build on another goes to the earliest opened
        # Every pull request holding the change builds on one of the others.
        r = make_repo()
        p110 = "# a\nBuilds on: b (#111)\n\n## Why\n\nx\n\n## What Changes\n\n- y\n"
        p111 = "# b\nBuilds on: a (#110)\n\n## Why\n\nx\n\n## What Changes\n\n- y\n"
        x = change_files("x", added=("X",))
        r.add_pull(110, files={**change_files("a", proposal=p110), **x})
        r.add_pull(111, files={**change_files("b", proposal=p111), **{k: f"{v}!" for k, v in x.items()}})
        o, _ = order_of(r)
        self.assertEqual(next(c for c in o.changes if c.name == "x").pr, 110)

    def test_change_archived_on_head(self) -> None:
        # @scenario sequencer: A change archived on its pull request's head is not open
        r = make_repo()
        arch = {k.replace("openspec/changes/claims/", "openspec/changes/archive/claims/"): v
                for k, v in change_files("claims", added=(T,)).items()}
        r.add_pull(82, files=arch)
        r.add_pull(90, files=change_files("retries", modified=(T,)))
        o, _ = order_of(r)
        self.assertFalse(any(c.name == "claims" for c in o.changes))
        self.assertNotIn("after #82", text_of(o, 90))

    def test_change_on_default_branch_not_placed(self) -> None:
        # @scenario sequencer: An edge to a merged change is dropped
        r = make_repo()
        r.default_files.update(change_files("claims", added=(T,)))
        r.add_pull(90, files=change_files("retries", modified=(T,)))
        o, _ = order_of(r)
        claims = next(c for c in o.changes if c.name == "claims")
        self.assertIsNone(claims.pr)
        self.assertEqual(line(o, 90).block, [])


class Cli(unittest.TestCase):
    def two_changes(self) -> FakeRepo:
        r = make_repo()
        r.add_pull(82, files=change_files("claims", added=(T,)))
        r.add_pull(90, files=change_files("retries", modified=(T,)))
        return r

    def test_missing_cli(self) -> None:
        # @scenario sequencer: A missing CLI checks no requirement
        with mock.patch.object(changes.shutil, "which", return_value=None):
            cli = changes.Cli()
        r = self.two_changes()
        o, text = order_of(r, cli)
        self.assertNotIn("after #82", text_of(o, 90))
        self.assertIn("Dependencies between requirements were not checked: OpenSpec 1.16.1 or later is not "
                      "installed.", text)

    def test_old_cli(self) -> None:
        # @scenario sequencer: An old CLI checks no requirement
        with tempfile.TemporaryDirectory() as tmp:
            exe = os.path.join(tmp, "openspec")
            with open(exe, "w") as f:
                f.write("#!/bin/sh\necho 1.14.3\n")
            os.chmod(exe, 0o755)
            cli = changes.Cli(exe)
            r = self.two_changes()
            o, text = order_of(r, cli)
        self.assertNotIn("after #82", text_of(o, 90))
        self.assertIn("Dependencies between requirements were not checked: OpenSpec 1.16.1 or later is not "
                      "installed (this one is 1.14.3).", text)

    def test_read_without_checkout(self) -> None:
        # @scenario sequencer: A change is read without checking out its head
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            with open(os.path.join(tmp, "a.txt"), "w") as f:
                f.write("x")
            subprocess.run(["git", "-C", tmp, "add", "a.txt"], check=True)
            subprocess.run(["git", "-C", tmp, "-c", "user.name=t", "-c", "user.email=t@e", "commit", "-qm", "x"],
                           check=True)
            head = subprocess.run(["git", "-C", tmp, "rev-parse", "HEAD"], capture_output=True, text=True).stdout
            cwd = os.getcwd()
            os.chdir(tmp)
            try:
                r = self.two_changes()
                order_of(r)
            finally:
                os.chdir(cwd)
            after = subprocess.run(["git", "-C", tmp, "rev-parse", "HEAD"], capture_output=True, text=True).stdout
            status = subprocess.run(["git", "-C", tmp, "status", "--porcelain"], capture_output=True, text=True).stdout
        self.assertEqual(head, after)
        self.assertEqual(status, "")
        self.assertTrue(r.blob_reads)

    def fake_cli(self, tmp: str) -> changes.Cli:
        """A stand-in openspec that logs every file it is shown."""
        exe = os.path.join(tmp, "openspec")
        log = os.path.join(tmp, "seen.log")
        with open(exe, "w") as f:
            f.write(f"""#!{sys.executable}
import os, sys, json
if sys.argv[1] == "--version":
    print("2.0.0"); sys.exit(0)
with open({log!r}, "a") as out:
    for root, _, files in os.walk("."):
        for name in files:
            p = os.path.join(root, name)
            out.write(p + "=" + open(p).read().replace("\\n", " ") + "\\n")
print(json.dumps({{"deltas": [], "requirements": []}}))
""")
        os.chmod(exe, 0o755)
        return changes.Cli(exe)

    def test_fork_settings_not_used(self) -> None:
        # @scenario sequencer: A fork's settings are not used
        # @scenario sequencer: A fork's schemas are not used
        with tempfile.TemporaryDirectory() as tmp:
            cli = self.fake_cli(tmp)
            r = make_repo()
            r.default_files["openspec/config.yaml"] = "schema: main-config\n"
            r.default_files["openspec/schemas/s/schema.yaml"] = "main-schema\n"
            r.add_pull(90, files=change_files("own", added=("A",)))
            r.add_pull(95, author=person("zed"), head_repository="zed/shared-skills", files={
                "openspec/config.yaml": "schema: fork-config\n", "openspec/schemas/evil/schema.yaml": "fork\n",
                **change_files("fork", added=("B",))})
            order_of(r, cli)
            with open(os.path.join(tmp, "seen.log")) as f:
                seen = f.read()
        self.assertIn("config.yaml=schema: main-config", seen)
        self.assertIn("main-schema", seen)
        self.assertNotIn("fork-config", seen)
        self.assertNotIn("evil", seen)


class Symlinks(unittest.TestCase):
    def test_fork_symlink_never_followed(self) -> None:
        # @scenario sequencer: A fork's symlink is never followed
        r = make_repo()
        files = change_files("leak")
        files["openspec/changes/leak/proposal.md"] = Symlink("/proc/self/environ")
        r.add_pull(95, author=person("zed"), files=files)
        cli = FakeCli()
        o, text = order_of(r, cli)
        self.assertIn("- #95 `leak`: it holds a symlink", text)
        shas = {e.sha for e in r.tree("head95") if e.path.startswith("openspec/changes/leak/")}
        self.assertFalse(shas & set(r.blob_reads))
        self.assertNotIn("leak", cli.read)
        self.assertIsNone(next(c for c in o.changes if c.name == "leak").hash)

    def test_symlinked_pull_request_still_placed(self) -> None:
        # @scenario sequencer: A pull request whose change holds a symlink is still placed
        r = make_repo()
        r.add_pull(90, files={"src/claims.py": "a"})
        files = change_files("c96")
        files["openspec/changes/c96/tasks.md"] = Symlink("../../x")
        r.add_pull(96, "Depends on #90", files={**files, "src/claims.py": "b"})
        o, text = order_of(r)
        self.assertIn("- #96 `c96`: it holds a symlink", text)
        self.assertIn("after #90: depends on it", text_of(o, 96))
        self.assertTrue(any(s.startswith("merges after #90") for s in line(o, 96).block))


class Requirements(unittest.TestCase):
    def test_cli_refusal(self) -> None:
        # @scenario sequencer: A change the CLI refuses is not counted as checked
        r = make_repo()
        r.add_pull(82, files=change_files("a", added=("A",)))
        r.add_pull(90, files=change_files("b", modified=("A",)))
        r.add_pull(93, files=change_files("c", tasks="REFUSE: no deltas found"))
        _, text = order_of(r)
        self.assertIn("- #93 `c`: the OpenSpec CLI refused it: `no deltas found`", text)

    def test_modifies(self) -> None:
        # @scenario sequencer: A modifying change waits for the one that adds the requirement
        r = make_repo()
        r.add_pull(82, files=change_files("a", added=(T,)))
        r.add_pull(90, files=change_files("b", modified=(T,)))
        o, _ = order_of(r)
        self.assertIn(f"after #82: modifies its `{T}`", text_of(o, 90))

    def test_removes_and_renames(self) -> None:
        # @scenario sequencer: Removing or renaming another change's requirement orders it too
        r = make_repo()
        r.add_pull(82, files=change_files("a", added=("A one", "A two")))
        r.add_pull(91, files=change_files("b", removed=("A one",)))
        r.add_pull(93, files=change_files("c", renamed=(("A two", "A three"),)))
        o, _ = order_of(r)
        self.assertIn("after #82: removes its `A one`", text_of(o, 91))
        self.assertIn("after #82: renames its `A two`", text_of(o, 93))

    def test_cites(self) -> None:
        # @scenario sequencer: A citing change waits for the cited one
        r = make_repo()
        r.add_pull(82, files=change_files("a", added=(T,)))
        r.add_pull(91, files=change_files("b", tasks=f"- [ ] keep *{T}*\n"))
        o, _ = order_of(r)
        self.assertIn(f"after #82: cites its `{T}`", text_of(o, 91))

    def cites_t(self, **files: Any) -> bool:
        """Whether #91 comes after #82 by citing T, which #82's change adds.
        files are the arguments change_files makes #91's change from."""
        r = make_repo()
        r.add_pull(82, files=change_files("a", added=(T,)))
        r.add_pull(91, files=change_files("b", **files))
        o, _ = order_of(r)
        return f"after #82: cites its `{T}`" in text_of(o, 91)

    def test_cites_wrapped_title(self) -> None:
        # @scenario sequencer: A title wrapped over two lines is a citation
        # Two spaces or a tab, with no line break, count as one space too.
        for gap in ("\n  ", "\r\n", "\n", "  ", "\t"):
            with self.subTest(gap=gap):
                wrapped = T.replace("running service", f"running{gap}service")
                self.assertTrue(self.cites_t(tasks=f"- [ ] 1.1 keep *{wrapped}*\n"))

    def test_title_holding_two_spaces_is_cited(self) -> None:
        r = make_repo()
        r.add_pull(82, files=change_files("a", added=("Retries  back off",)))
        r.add_pull(91, files=change_files("b", tasks="names Retries\nback off\n"))
        o, _ = order_of(r)
        self.assertIn("after #82: cites its `Retries  back off`", text_of(o, 91))

    def test_only_whitespace_may_differ(self) -> None:
        # @scenario sequencer: A title that differs in more than whitespace is no citation
        for named in (T.replace("running", "*running*"), T.replace("running", "`running`"),
                      T.replace("running", "run-\nning"), T.replace(" service", "service"), T.lower()):
            with self.subTest(named=named):
                self.assertFalse(self.cites_t(tasks=f"names {named}\n"))

    def test_own_delta_header_is_no_citation(self) -> None:
        # @scenario sequencer: A change's own delta header is no citation
        r = make_repo()
        r.add_pull(82, files=change_files("a", added=("Retries back off",)))
        files = change_files("b", added=("Retries back off",))
        spec = "openspec/changes/b/specs/cap/spec.md"
        files[spec] = str(files[spec]).replace("Retries back off SHALL hold.", "It SHALL hold.")
        r.add_pull(91, files=files)
        o, _ = order_of(r)
        self.assertNotIn("#82", text_of(o, 91))

    def test_own_delta_header_in_another_case_is_no_citation(self) -> None:
        r = make_repo()
        r.add_pull(82, files=change_files("a", added=("Retries back off",)))
        files = change_files("b")
        files["openspec/changes/b/specs/cap/spec.md"] = (
            "## ADDED Requirements\n\n### requirement: Retries back off\n\nIt SHALL hold.\n")
        r.add_pull(91, files=files)
        o, _ = order_of(r)
        self.assertNotIn("#82", text_of(o, 91))

    def renaming(self, from_line: str, to_line: str, below: str = "") -> str:
        """The order's text for #91, where #82's change adds *Retries back off*.
        The only delta in #91's change is a rename made of from_line and
        to_line, and the text of `below` follows it."""
        r = make_repo()
        r.add_pull(82, files=change_files("a", added=("Retries back off",)))
        files = change_files("b")
        files["openspec/changes/b/specs/cap/spec.md"] = (
            f"## RENAMED Requirements\n\n{from_line}\n{to_line}\n{below}")
        r.add_pull(91, files=files)
        o, _ = order_of(r)
        return text_of(o, 91)

    def test_rename_to_another_changes_title_is_no_citation(self) -> None:
        # @scenario sequencer: A rename's own lines are no citation
        # The OpenSpec CLI reads each of these as a rename's TO line.
        for line in ("- TO: `### Requirement: Retries back off`", "TO: ### Requirement: Retries back off",
                     "  * TO:###Requirement: Retries back off", "+ TO: `### Requirement: Retries back off`"):
            with self.subTest(line=line):
                self.assertNotIn("#82", self.renaming("- FROM: `### Requirement: Retries wait`", line))

    def test_from_line_holding_another_changes_title_is_no_citation(self) -> None:
        # @scenario sequencer: A rename's own lines are no citation
        self.assertNotIn("#82", self.renaming("- FROM: `### Requirement: Retries back off twice`",
                                              "- TO: `### Requirement: Retries wait`"))

    def test_title_below_a_rename_is_cited(self) -> None:
        self.assertIn("after #82: cites its `Retries back off`",
                      self.renaming("- FROM: `### Requirement: Retries wait`",
                                    "- TO: `### Requirement: Retries pause`", "\nSee Retries\nback off.\n"))

    def test_title_on_a_lower_case_to_line_is_cited(self) -> None:
        # The OpenSpec CLI reads no rename from these two lines.
        self.assertIn("after #82: cites its `Retries back off`",
                      self.renaming("- from: `### Requirement: Retries wait`",
                                    "- to: `### Requirement: Retries back off`"))

    def test_title_beside_the_changes_own_header_is_cited(self) -> None:
        header = "### Requirement: B\n\n"
        wrapped = T.replace("running service", "running\nservice")
        for name, spec in (("below", f"{header}It SHALL follow {T}.\n"),
                           ("above", f"It follows {wrapped}.\n\n{header}It SHALL hold.\n")):
            with self.subTest(place=name):
                r = make_repo()
                r.add_pull(82, files=change_files("a", added=(T,)))
                files = change_files("b")
                files["openspec/changes/b/specs/cap/spec.md"] = f"## ADDED Requirements\n\n{spec}"
                r.add_pull(91, files=files)
                o, _ = order_of(r)
                self.assertIn(f"after #82: cites its `{T}`", text_of(o, 91))

    def test_header_line_outside_the_deltas_is_cited(self) -> None:
        self.assertTrue(self.cites_t(tasks=f"### Requirement: {T}\n"))

    def test_refused_change_cites_nothing(self) -> None:
        self.assertFalse(self.cites_t(tasks=f"REFUSE: no deltas found\nnames {T}\n"))

    def test_outside_authors_change_never_cites_itself(self) -> None:
        r = make_repo()
        r.add_pull(91, author=person("zed"), files=change_files("b", added=(T,)))
        _, text = order_of(r)
        self.assertNotIn("cites its", text)

    def test_words_a_header_or_file_end_separates_are_no_citation(self) -> None:
        start, end = "An open condition never ends", "a running service"
        r = make_repo()
        r.add_pull(82, files=change_files("a", added=(T,)))
        spec = change_files("b", added=("B",))
        spec["openspec/changes/b/specs/cap/spec.md"] = (
            f"## ADDED Requirements\n\n{start}\n### Requirement: B\n{end}\n")
        r.add_pull(91, files=spec)
        # Files are read in path order, so a file's end meets the next one's start.
        two = change_files("c", proposal=f"x {start}")
        two["openspec/changes/c/q.md"] = f"{end} x"
        r.add_pull(92, files=two)
        o, _ = order_of(r)
        for n in (91, 92):
            with self.subTest(pull=n):
                self.assertNotIn("#82", text_of(o, n))

    def test_in_force_requirement(self) -> None:
        # @scenario sequencer: A requirement already in force orders nothing
        r = make_repo()
        r.default_files["openspec/specs/cap/spec.md"] = f"## Requirements\n\n### Requirement: {T}\n"
        r.add_pull(82, files=change_files("a", added=(T,)))
        r.add_pull(91, files=change_files("b", tasks=f"names {T}\n"))
        o, _ = order_of(r)
        self.assertNotIn("after #82", text_of(o, 91))


class Links(unittest.TestCase):
    def test_depends_on_line(self) -> None:
        # @scenario sequencer: A Depends on line orders two issues
        r = make_repo()
        for n in (9, 10, 11):
            r.add_issue(n)
        r.add_issue(12, "Depends on #9, #10 and #11")
        o, _ = order_of(r)
        for n in (9, 10, 11):
            self.assertIn(f"after #{n}: depends on it", text_of(o, 12))

    def test_builds_on_line(self) -> None:
        # @scenario sequencer: A Builds on line orders a stacked change
        r = make_repo()
        r.add_pull(25, files=change_files("inquisitor"))
        prop = "# s\nBuilds on: inquisitor (adamstallard/shared-skills#25)\n\n## Why\n\nx\n\n## What Changes\n\n- y\n"
        r.add_pull(64, files=change_files("seq", proposal=prop))
        o, _ = order_of(r)
        self.assertIn("after #25: builds on it", text_of(o, 64))

    def test_stacked_base(self) -> None:
        # @scenario sequencer: A stacked pull request comes after its base
        r = make_repo()
        r.add_pull(100, head_ref="feature")
        r.add_pull(101, base="feature")
        o, _ = order_of(r)
        self.assertIn("after #100: builds on its branch", text_of(o, 101))

    def test_fork_branch_of_same_name_is_no_base(self) -> None:
        r = make_repo()
        r.add_pull(100, head_ref="main", head_repository="zed/shared-skills", author=person("zed"))
        r.add_pull(101)
        o, _ = order_of(r)
        self.assertNotIn("branch", text_of(o, 101))

    def test_builds_on_issue(self) -> None:
        # @scenario sequencer: A Builds on line naming an issue is listed
        r = make_repo()
        r.add_issue(43)
        prop = "# s\nBuilds on: claims (adamstallard/shared-skills#43)\n\n## Why\n\nx\n\n## What Changes\n\n- y\n"
        r.add_pull(64, files=change_files("seq", proposal=prop))
        o, _ = order_of(r)
        self.assertIn("not counted: builds on #43, an issue", text_of(o, 64))
        self.assertNotIn("after", text_of(o, 64))

    def test_blocked_by(self) -> None:
        # @scenario sequencer: A blocked-by relation orders two issues
        r = make_repo()
        r.add_issue(11)
        r.add_issue(14)
        r.relations[14] = ([Blocker(REPO, 11, True, "PUBLIC")], 1)
        o, _ = order_of(r)
        self.assertIn("after #11: blocked by it", text_of(o, 14))

    def test_blocked_by_the_orders_issue_orders_nothing(self) -> None:
        r = make_repo()
        order_issue(r, 40)
        r.add_issue(11)
        r.add_issue(14)
        r.relations[14] = ([Blocker(REPO, 11, True, "PUBLIC"), Blocker(REPO, 40, True, "PUBLIC")], 2)
        code, _, _ = publish(r)
        self.assertEqual(code, 0)
        o, _ = order_of(r)
        self.assertEqual(line(o, 14).block, ["after #11: blocked by it"])

    def test_closed_item(self) -> None:
        # @scenario sequencer: A link to a closed item orders nothing
        r = make_repo()
        r.add_issue(12, "Depends on #9")
        r.add_pull(13, "Depends on #9")
        o, _ = order_of(r)
        self.assertFalse(holds(o, 9))
        self.assertNotIn("after", text_of(o, 13))


class DependsOnLines(unittest.TestCase):
    def deps(self, body: str) -> str:
        r = make_repo()
        r.add_issue(9)
        r.add_pull(12, body)
        o, text = order_of(r)
        return text_of(o, 12) + "\n" + text

    def test_full_names(self) -> None:
        # @scenario sequencer: A reference naming this repository in full orders like a short one
        # @scenario sequencer: A repository name in other letter case orders like a short one
        # @scenario sequencer: Text after the references is ignored
        for body in ("Depends on adamstallard/shared-skills#9", "Depends on AdamStallard/Shared-Skills#9",
                     "Depends on #9 (the schema)"):
            self.assertIn("after #9: depends on it", self.deps(body))

    def test_no_link(self) -> None:
        # @scenario sequencer: A lowercase depends on line is no link
        # @scenario sequencer: A Depends on line in a code fence is ignored
        for body in ("depends on #9", "```\nDepends on #9\n```"):
            self.assertNotIn("after #9", self.deps(body))

    def test_mention(self) -> None:
        # @scenario sequencer: A reference with a mention in it is no reference
        out = self.deps("Depends on @org/team#1")
        self.assertNotIn("@org/team", out)
        self.assertNotIn("not counted", out)


class Outside(unittest.TestCase):
    def test_depends_on_another_repository(self) -> None:
        # @scenario sequencer: A Depends on line naming another repository is listed and orders nothing
        r = make_repo()
        r.add_issue(9)
        r.add_pull(12, "Depends on #9 and octo/lib#7")
        o, _ = order_of(r)
        self.assertIn("after #9: depends on it", text_of(o, 12))
        self.assertIn("not counted: depends on octo/lib#7, in another repository", text_of(o, 12))
        self.assertFalse([c for c in r.calls if "octo" in c])

    def test_blocked_by_another_repository(self) -> None:
        # @scenario sequencer: A blocked-by relation to another repository's issue is listed
        r = make_repo()
        r.add_issue(9)
        r.add_issue(14, "Depends on #9")
        r.relations[14] = ([Blocker("octo/lib", 7, True, "PUBLIC")], 1)
        o, _ = order_of(r)
        self.assertIn("not counted: blocked by octo/lib#7, in another repository", text_of(o, 14))

    def test_outside_authors_link_is_inert(self) -> None:
        # @scenario sequencer: An outside link from an outside author is inert
        r = make_repo()
        r.add_issue(15, "Depends on octo/lib#7", author=person("zed"))
        o, _ = order_of(r)
        self.assertIn("#15: depends on `octo/lib#7`, in another repository, opened by `zed`", o.not_counted)

    def test_builds_on_another_repository(self) -> None:
        # @scenario sequencer: A Builds on line naming another repository is listed
        r = make_repo()
        prop = "# s\nBuilds on: claims (octo/lib#31)\n\n## Why\n\nx\n\n## What Changes\n\n- y\n"
        r.add_pull(64, files=change_files("seq", proposal=prop))
        o, _ = order_of(r)
        self.assertIn("not counted: builds on octo/lib#31, in another repository", text_of(o, 64))

    def test_issue_whose_only_link_is_outside(self) -> None:
        # @scenario sequencer: An issue whose only link names another repository is not ordered
        r = make_repo()
        r.add_issue(12, "Depends on octo/lib#7")
        o, _ = order_of(r)
        self.assertFalse(holds(o, 12))
        self.assertIn("#12: depends on octo/lib#7, in another repository", o.not_counted)


class Writers(unittest.TestCase):
    def test_association_fallback(self) -> None:
        # @scenario sequencer: A token that cannot read permissions counts collaborators
        r = make_repo(permissions_refused=True)
        r.add_issue(9)
        r.add_pull(82, "Depends on #9", author=person("li", "COLLABORATOR"))
        o, text = order_of(r)
        self.assertIn("after #9: depends on it", text_of(o, 82))
        self.assertIn("Permissions were not read: writers are counted by author association.", text)

    def test_untrusted_apps(self) -> None:
        # @scenario sequencer: An App the workflow does not list is no writer
        # @scenario sequencer: A person whose login is a trusted App's slug is no App
        # @scenario sequencer: Without the workflow no App is trusted
        cases = [(with_workflow(make_repo(), apps="octo-agent"), bot("zed-app")),
                 (with_workflow(make_repo(), apps="octo-agent"), person("octo-agent")),
                 (make_repo(), bot("octo-agent"))]
        for r, author in cases:
            r.add_issue(9)
            r.add_pull(131, "Depends on #9", author=author)
            o, _ = order_of(r)
            self.assertNotIn("after #9", " ".join(line(o, 131).block))
            self.assertIn("opened by", text_of(o, 131))

    def test_pull_request_cannot_trust_its_own_app(self) -> None:
        # @scenario sequencer: A pull request cannot trust its own App
        r = with_workflow(make_repo(), apps="octo-agent")
        r.add_issue(9)
        r.add_pull(132, "Depends on #9", author=bot("zed-app"), files={
            sequencer.WORKFLOW: "env:\n  SEQUENCER_ORDER_ISSUE: 200\n  SEQUENCER_TRUSTED_APPS: \"octo-agent zed-app\"\n"})
        o, _ = order_of(r)
        self.assertIn("not counted: after #9: depends on it, opened by `zed-app[bot]`", text_of(o, 132))

    def test_outside_author_edges(self) -> None:
        # @scenario sequencer: A Depends on line from an outside author is not counted
        r = make_repo()
        r.add_issue(9)
        r.add_issue(120, "Depends on #9", author=person("zed"))
        o, _ = order_of(r)
        self.assertFalse(holds(o, 120) or holds(o, 9))
        self.assertIn("#120 after #9: depends on it, opened by `zed`", o.not_counted)

    def test_blocked_by_counts_by_blocked_items_author(self) -> None:
        # @scenario sequencer: A blocked-by relation counts by who opened the blocked item
        r = make_repo()
        r.add_issue(11)
        r.add_issue(14)
        r.add_issue(16, author=person("zed"))
        r.relations[14] = ([Blocker(REPO, 11, True, "PUBLIC")], 1)
        r.relations[16] = ([Blocker(REPO, 11, True, "PUBLIC")], 1)
        o, _ = order_of(r)
        self.assertIn("after #11: blocked by it", text_of(o, 14))
        self.assertIn("#16 after #11: blocked by it, opened by `zed`", o.not_counted)

    def test_trusted_apps_issue(self) -> None:
        # @scenario sequencer: A trusted App's issue sets an edge
        r = with_workflow(make_repo(), apps="octo-agent")
        r.add_issue(9)
        r.add_issue(130, "Depends on #9", author=bot("octo-agent"))
        o, _ = order_of(r)
        self.assertIn("after #9: depends on it", text_of(o, 130))

    def test_outside_authors_title(self) -> None:
        # @scenario sequencer: A citation set by an outside author's title is not counted
        r = make_repo()
        r.add_pull(82, files=change_files("a", tasks="- [ ] Each claim expires after an hour.\n"))
        r.add_pull(121, author=person("zed"), files=change_files("b", added=("Each claim expires after an hour.",)))
        o, _ = order_of(r)
        self.assertNotIn("after #121", text_of(o, 82))
        self.assertIn("not counted: #82 after #121: cites its `Each claim expires after an hour.`, opened by `zed`",
                      text_of(o, 121))


class Caps(unittest.TestCase):
    def test_outside_pull_request_lists_ten(self) -> None:
        # @scenario sequencer: An outside author's pull request lists 10 of its links
        r = make_repo()
        for n in range(1, 13):
            r.add_issue(n)
        r.add_pull(140, "Depends on " + ", ".join(f"#{n}" for n in range(1, 13)), author=person("zed"))
        o, _ = order_of(r)
        segs = line(o, 140).segments
        self.assertIn("not counted: after #10: depends on it, opened by `zed`", segs)
        self.assertNotIn("not counted: after #11: depends on it, opened by `zed`", segs)
        self.assertEqual(segs[-1], "and 2 more")

    def test_outside_issue_lists_ten(self) -> None:
        # @scenario sequencer: An outside author's issue lists 10 of its links
        r = make_repo()
        for n in range(1, 16):
            r.add_issue(n)
        r.add_issue(141, "Depends on " + ", ".join(f"#{n}" for n in range(1, 16)), author=person("zed"))
        o, _ = order_of(r)
        mine = [t for t in o.not_counted if t.startswith("#141")]
        self.assertEqual(len(mine), 11)
        self.assertEqual(mine[9], "#141 after #10: depends on it, opened by `zed`")
        self.assertEqual(mine[-1], "#141: and 5 more")

    def test_exactly_ten_links_all_listed(self) -> None:
        r = make_repo()
        for n in range(1, 11):
            r.add_issue(n)
        r.add_issue(141, "Depends on " + ", ".join(f"#{n}" for n in range(1, 11)), author=person("zed"))
        o, _ = order_of(r)
        mine = [t for t in o.not_counted if t.startswith("#141")]
        self.assertEqual(len(mine), 10)
        self.assertFalse(any("more" in t for t in mine))

    def test_two_links_both_listed(self) -> None:
        # @scenario sequencer: An outside author's item with two links lists both
        r = make_repo()
        r.add_issue(9)
        r.add_issue(142, "Depends on #9 and octo/lib#7", author=person("zed"))
        o, _ = order_of(r)
        self.assertEqual(o.not_counted, ["#142 after #9: depends on it, opened by `zed`",
                                         "#142: depends on `octo/lib#7`, in another repository, opened by `zed`"])

    def test_outside_pull_request_names_ten_changes(self) -> None:
        # @scenario sequencer: An outside author's pull request names 10 of its changes
        r = make_repo()
        files: dict[str, FileValue] = {f"openspec/changes/import-{n:04d}/proposal.md": "x" for n in range(1, 3001)}
        r.add_pull(143, author=person("zed"), files=files)
        _, text = order_of(r)
        start = text.index("Build dependencies of these changes' code were not checked: no writer opened their "
                           "pull requests.")
        lines = text[start:].split("\n")[1:12]
        self.assertEqual(lines[0], "- #143 `import-0001`")
        self.assertEqual(lines[9], "- #143 `import-0010`")
        self.assertEqual(lines[10], "- #143: and 2990 more")


class MergeWaits(unittest.TestCase):
    def test_overlap(self) -> None:
        # @scenario sequencer: Overlapping pull requests get a merge wait
        r = make_repo()
        r.add_pull(30, files={"src/claims.py": "a"})
        r.add_pull(33, files={"src/claims.py": "b"})
        o, _ = order_of(r)
        self.assertLess(index(o, 30), index(o, 33))
        self.assertIn("merges after #30: both change `src/claims.py`; once #30 merges, merge `main` into this one",
                      line(o, 33).block)

    def test_outside_author_sets_no_wait(self) -> None:
        # @scenario sequencer: An outside author's pull request sets no merge wait
        r = make_repo()
        r.add_pull(31, files={"README.md": "a"}, author=person("zed"))
        r.add_pull(33, files={"README.md": "b"})
        o, _ = order_of(r)
        self.assertEqual(line(o, 33).block, [])

    def test_only_an_outside_authors_wait_lists_ten_files(self) -> None:
        files: dict[str, FileValue] = {f"src/f{n:02d}.py": "a" for n in range(12)}
        for login, shown in (("li", 12), ("zed", 10)):
            with self.subTest(login=login):
                r = make_repo()
                r.add_pull(30, files=files)
                r.add_pull(33, files=files, author=person(login))
                wait = text_of(order_of(r)[0], 33)
                self.assertEqual(re.findall(r"src/f(\d+)\.py", wait), [f"{n:02d}" for n in range(shown)])
                self.assertEqual("and 2 more" in wait, shown == 10)


R = "Retries back off"


def builds_on(name: str, number: int) -> str:
    """A proposal.md whose `Builds on:` line gives this change name and pull request number."""
    return f"# p\nBuilds on: {name} ({REPO}#{number})\n\n## Why\n\nx\n\n## What Changes\n\n- y\n"


def shared_entry(other: int, *titles: str) -> str:
    """The entry that names pull request #other and the requirements with these titles."""
    what = f"requirement {titles[0]}" if len(titles) == 1 else "requirements " + join_and(list(titles))
    return (f"this and #{other} both change the {what}; whichever is archived second needs a "
            "`Builds on:` line naming the other")


class SharedRequirements(unittest.TestCase):
    def entries(self, o: Order, n: int) -> list[str]:
        """The entries that report a pair on #n's line as `order` prints it.
        Asserts that #n's block holds those entries too."""
        ln = line(o, n)
        found = [s for s in ln.segments if s.startswith("this and #")]
        self.assertEqual(found, [s for s in ln.block if s.startswith("this and #")])
        return found

    def test_both_modify(self) -> None:
        # @scenario sequencer: Two changes that modify one requirement are reported
        r = make_repo()
        r.default_files["openspec/specs/cap/spec.md"] = f"## Requirements\n\n### Requirement: {R}\n"
        r.add_pull(82, files=change_files("a", modified=(R,)))
        r.add_pull(90, files=change_files("b", modified=(R,)))
        o, _ = order_of(r)
        self.assertLess(index(o, 82), index(o, 90))
        entry = ("this and #82 both change the requirement `Retries back off`; whichever is archived "
                 "second needs a `Builds on:` line naming the other")
        self.assertEqual(self.entries(o, 90), [entry])
        self.assertEqual(self.entries(o, 82), [])
        self.assertIn(f"- {entry}", render.block_text(o, 90, "u").split("\n"))
        self.assertNotIn("both change the requirement", render.block_text(o, 82, "u"))
        printed = subprocess_order(r).split("\n")
        self.assertIn(f"- 2\\. #90 — {entry} · tied to no issue", printed)
        self.assertIn("- 1\\. #82 — tied to no issue", printed)
        data = json.loads(subprocess_order(r, "--json"))
        lines = {i["number"]: i["line"] for i in data["items"]}
        self.assertIn(entry, lines[90])
        self.assertIn(f"- 2\\. #90 — {entry} · tied to no issue", data["text"].split("\n"))
        self.assertNotIn("both change the requirement", " ".join(lines[82]))

    def test_builds_on_line_replaces_report(self) -> None:
        # @scenario sequencer: A Builds on line replaces the report
        r = make_repo()
        r.add_pull(82, files=change_files("a", modified=(R,), proposal=builds_on("b", 90)))
        r.add_pull(90, files=change_files("b", modified=(R,)))
        o, text = order_of(r)
        self.assertLess(index(o, 90), index(o, 82))
        self.assertIn("after #90: builds on it", line(o, 82).block)
        self.assertNotIn("both change the requirement", text)

    def test_another_edge_does_not_stop_the_report(self) -> None:
        # @scenario sequencer: Another edge does not stop the report
        def two(body: str = "", base: str = "main", tasks: str = "") -> FakeRepo:
            r = make_repo()
            r.add_pull(82, head_ref="a", files=change_files("a", added=("Claims expire",), modified=(R,)))
            r.add_pull(90, body, base=base, files=change_files("b", modified=(R,), tasks=tasks))
            return r

        coded = two()
        order_issue(coded, 40)
        ctx = sequencer.gather(coded, FakeCli(), strict=False, now=None)
        hashes = {c.id: c.hash or "" for c in ctx.inputs.changes}
        a, b = (REPO, "a"), (REPO, "b")
        publish(coded, edges=record.edges_file_text(hashes, [frozenset((a, b))], [(b, a, "calls claim()")]))
        moved = two("Closes #43")
        moved.add_issue(43, "Depends on #82")
        for reason, r in (("depends on it", two("Depends on #82")),
                          ("cites its `Claims expire`", two(tasks="- [ ] 1.1 keep *Claims expire*\n")),
                          ("builds on its branch", two(base="a")),
                          ("the model step found: `calls claim()`", coded),
                          ("#43 depends on it", moved)):
            with self.subTest(reason=reason):
                o, _ = order_of(r)
                self.assertIn(f"after #82: {reason}", line(o, 90).block)
                self.assertEqual(self.entries(o, 90), [shared_entry(82, f"`{R}`")])

    def test_chain_of_builds_on_lines(self) -> None:
        # @scenario sequencer: A chain of Builds on lines stops the report
        r = make_repo()
        r.add_pull(82, files=change_files("a", modified=(R,)))
        r.add_pull(90, files=change_files("b", modified=(R,), proposal=builds_on("a", 82)))
        r.add_pull(95, files=change_files("c", modified=(R,), proposal=builds_on("b", 90)))
        o, _ = order_of(r)
        self.assertEqual([self.entries(o, n) for n in (82, 90, 95)], [[], [], []])

    def test_chain_through_a_change_that_does_not_count(self) -> None:
        # @scenario sequencer: A chain counts only through writers' open pull requests
        middle = change_files("b", modified=("Claims expire",), proposal=builds_on("a", 82))
        for how in ("closed", "merged", "outside"):
            with self.subTest(how=how):
                r = make_repo()
                r.add_pull(82, files=change_files("a", modified=(R,)))
                if how == "outside":
                    r.add_pull(90, files=middle, author=person("zed"))
                elif how == "merged":
                    r.default_files.update(middle)
                r.add_pull(95, files=change_files("c", modified=(R,), proposal=builds_on("b", 90)))
                o, _ = order_of(r)
                self.assertEqual(self.entries(o, 95), [shared_entry(82, f"`{R}`")])

    def test_chain_follows_only_the_change_each_line_names(self) -> None:
        # #90 holds b1, which #95 builds on, and b2, which builds on #82.
        r = make_repo()
        r.add_pull(82, files=change_files("a", modified=(R,)))
        r.add_pull(90, files={**change_files("b1"), **change_files("b2", proposal=builds_on("a", 82))})
        r.add_pull(95, files=change_files("c", modified=(R,), proposal=builds_on("b1", 90)))
        o, _ = order_of(r)
        self.assertEqual(self.entries(o, 95), [shared_entry(82, f"`{R}`")])

    def test_chain_through_a_change_named_with_a_stacked_pull_request(self) -> None:
        # #90 and #91, stacked on it, both hold b. #95's line names b with #91.
        r = make_repo()
        r.add_pull(82, files=change_files("a", modified=(R,)))
        b = change_files("b", proposal=builds_on("a", 82))
        r.add_pull(90, files=b, head_ref="b")
        r.add_pull(91, files={**b, **change_files("b", proposal=builds_on("a", 82), tasks="- [x] 1.1 do it\n")},
                   base="b")
        r.add_pull(95, files=change_files("c", modified=(R,), proposal=builds_on("b", 91)))
        o, _ = order_of(r)
        self.assertEqual(self.entries(o, 95), [])

    def test_line_naming_the_other_change_with_a_stacked_pull_request(self) -> None:
        r = make_repo()
        r.add_pull(82, files=change_files("a", modified=(R,)), head_ref="a")
        r.add_pull(83, files=change_files("a", modified=(R,), tasks="- [x] 1.1 do it\n"), base="a")
        r.add_pull(90, files=change_files("b", modified=(R,), proposal=builds_on("a", 83)))
        self.assertNotIn("both change the requirement", order_of(r)[1])

    def test_line_naming_another_change_of_the_same_pull_request(self) -> None:
        r = make_repo()
        r.add_pull(82, files={**change_files("a", modified=(R,)), **change_files("a2")})
        r.add_pull(90, files=change_files("b", modified=(R,), proposal=builds_on("a2", 82)))
        o, _ = order_of(r)
        self.assertEqual(self.entries(o, 90), [shared_entry(82, f"`{R}`")])

    def test_only_a_builds_on_line_stops_the_report(self) -> None:
        r = make_repo()
        r.add_pull(82, files=change_files("a", modified=(R,)))
        prose = "# b\n\n## Why\n\nSee the lease rule (#82).\n\n## What Changes\n\n- y\n"
        r.add_pull(90, files=change_files("b", modified=(R,), proposal=prose))
        o, _ = order_of(r)
        self.assertEqual(line(o, 90).block, [shared_entry(82, f"`{R}`")])

    def test_loop_of_builds_on_lines(self) -> None:
        r = make_repo()
        for n, name, to, m in ((82, "a", "b", 90), (90, "b", "c", 95), (95, "c", "a", 82), (97, "d", "a", 82)):
            r.add_pull(n, files=change_files(name, modified=(R,), proposal=builds_on(to, m)))
        r.add_pull(99, files=change_files("e", modified=(R,)))
        o, _ = order_of(r)
        self.assertEqual([self.entries(o, n) for n in (82, 90, 95, 97)], [[]] * 4)
        self.assertEqual(len(self.entries(o, 99)), 4)

    def test_builds_on_line_in_another_repository(self) -> None:
        r = make_repo()
        r.add_pull(82, files=change_files("a", modified=(R,)))
        r.add_pull(90, files=change_files("b", modified=(R,), proposal=builds_on("a", 82).replace(REPO, "octo/lib")))
        o, _ = order_of(r)
        self.assertEqual(self.entries(o, 90), [shared_entry(82, f"`{R}`")])

    def test_builds_on_line_speaks_for_its_own_change_only(self) -> None:
        r = make_repo()
        r.add_pull(82, files={**change_files("a", modified=(R,)),
                              **change_files("a2", modified=("Claims expire",), proposal=builds_on("b", 90))})
        r.add_pull(90, files=change_files("b", modified=(R, "Claims expire")))
        o, _ = order_of(r)
        self.assertLess(index(o, 90), index(o, 82))
        self.assertEqual(self.entries(o, 82), [shared_entry(90, f"`{R}`")])

    def test_one_title_in_two_capabilities(self) -> None:
        # @scenario sequencer: One title in two capabilities is not one requirement
        r = make_repo()
        r.add_pull(82, files=change_files("a", modified=(R,), cap="claims"))
        r.add_pull(90, files=change_files("b", modified=(R,), cap="uploads"))
        self.assertNotIn("both change the requirement", order_of(r)[1])

    def test_outside_authors_change(self) -> None:
        # @scenario sequencer: An outside author's change is in no reported pair
        for outsider in (82, 121):    # the outsider's pull request is the earlier, then the later
            with self.subTest(outsider=outsider):
                r = make_repo()
                for n, name in ((82, "a"), (121, "b")):
                    r.add_pull(n, files=change_files(name, modified=(R,)),
                               author=person("zed" if n == outsider else "li"))
                self.assertNotIn("both change the requirement", order_of(r)[1])

    def test_one_entry_names_every_requirement(self) -> None:
        # @scenario sequencer: One entry names every requirement both changes touch
        r = make_repo()
        r.add_pull(82, files=change_files("a", modified=(R,), removed=("Claims expire",)))
        r.add_pull(90, files=change_files("b", modified=(R,), renamed=(("Claims expire", "Claims lapse"),)))
        o, _ = order_of(r)
        self.assertEqual(self.entries(o, 90), [shared_entry(82, "`Claims expire`", f"`{R}`")])

    def test_requirements_are_named_alphabetically_in_any_letter_case(self) -> None:
        r = make_repo()
        titles = ("publish says why", "The order is kept", "A claim expires")
        r.add_pull(82, files=change_files("a", modified=titles))
        r.add_pull(90, files=change_files("b", modified=titles))
        o, _ = order_of(r)
        self.assertEqual(self.entries(o, 90),
                         [shared_entry(82, "`A claim expires`", "`publish says why`", "`The order is kept`")])

    def test_every_change_of_a_pull_request_counts(self) -> None:
        r = make_repo()
        r.add_pull(82, files={**change_files("a", modified=(R,)), **change_files("a2", modified=("Claims expire",))})
        r.add_pull(90, files=change_files("b", modified=(R, "Claims expire")))
        o, _ = order_of(r)
        self.assertEqual(self.entries(o, 82), [])
        reported = " ".join(self.entries(o, 90))
        for title in (R, "Claims expire"):
            self.assertIn(f"`{title}`", reported)

    def test_later_in_a_cycle_gets_the_entry(self) -> None:
        # The override puts #90, opened last, before #82.
        r = make_repo()
        r.add_pull(82, "Depends on #85", files=change_files("a", modified=(R,)))
        r.add_pull(85, "Depends on #90")
        r.add_pull(86, "Depends on #82")
        r.add_pull(90, "Depends on #86", files=change_files("b", modified=(R,)))
        order_issue(r, 40)
        publish(r)
        r.comments_of[40] = [Comment(person("li"), "2099-01-01T00:00:00Z", "#90 first", "u")]
        o, _ = order_of(r)
        self.assertLess(index(o, 90), index(o, 82))
        self.assertEqual(self.entries(o, 90), [])
        self.assertEqual(self.entries(o, 82), [shared_entry(90, f"`{R}`")])

    def test_cli_gives_each_deltas_capability(self) -> None:
        # The deltas as `openspec show --json` of OpenSpec 2.0.0 prints them.
        # The last two name no requirement. The CLI prints such deltas, from the
        # bullets in proposal.md, only for a change with no delta spec, so no
        # one change gives this whole list.
        deltas = [{"spec": "claims", "operation": "ADDED", "requirement": {"name": "Added"}},
                  {"spec": "claims", "operation": "MODIFIED", "requirement": {"name": R}},
                  {"spec": "up/loads", "operation": "REMOVED", "requirement": {"name": R}},
                  {"spec": "uploads", "operation": "RENAMED", "rename": {"from": "Old", "to": "New"}},
                  {"spec": "claims", "operation": "RENAMED", "description": "Rename the lease rule"},
                  {"spec": "claims", "operation": "MODIFIED", "description": "Modify the retry rule"}]
        with tempfile.TemporaryDirectory() as tmp:
            exe = os.path.join(tmp, "openspec")
            with open(exe, "w") as f:
                f.write(f"#!{sys.executable}\nprint({json.dumps(json.dumps({'deltas': deltas}))})\n")
            os.chmod(exe, 0o755)
            got = changes.Cli(exe).deltas("a", {"proposal.md": "x"}, {})
        assert isinstance(got, changes.Deltas)
        self.assertEqual(got.targets, {("claims", R), ("up/loads", R), ("uploads", "Old")})
        self.assertEqual((got.added, got.modified, got.removed, got.renamed),
                         (["Added"], [R], [R], [("Old", "New"), ("", "")]))


    def test_pair_entries_of_one_kind_are_listed_by_number(self) -> None:
        r = make_repo()
        r.add_pull(81, "Depends on #82", files={"src/a.py": "1", **change_files("a", modified=(R,))})
        r.add_pull(82, files={"src/a.py": "2", **change_files("b", modified=(R,))})
        r.add_pull(90, files={"src/a.py": "3", **change_files("c", modified=(R,))})
        o, _ = order_of(r)
        self.assertLess(index(o, 82), index(o, 81))
        block = line(o, 90).block
        self.assertEqual([e.split(":")[0] for e in block if e.startswith("merges after")],
                         ["merges after #81", "merges after #82"])
        self.assertEqual([e.split(" both")[0] for e in block if e.startswith("this and")],
                         ["this and #81", "this and #82"])

    def test_outside_authors_change_is_in_no_pair(self) -> None:
        r = make_repo()
        r.add_pull(82, files=change_files("a", added=("A holds",)))
        r.add_pull(90, author=person("zed"), files=change_files("b", added=("B holds",)))
        o, _ = order_of(r)
        self.assertEqual(o.pairs, set())


class OpenedOrder(unittest.TestCase):
    def test_earlier_first(self) -> None:
        # @scenario sequencer: Two unrelated items are placed by when they were opened
        r = make_repo()
        r.add_pull(17, created=50)
        r.add_pull(20, created=10)
        o, _ = order_of(r)
        self.assertLess(index(o, 20), index(o, 17))
        self.assertEqual(line(o, 20).block, [])
        self.assertEqual(line(o, 17).block, [])

    def test_same_time(self) -> None:
        # @scenario sequencer: Two items opened at the same time are placed by number
        r = make_repo()
        r.add_pull(20, created=10)
        r.add_pull(17, created=10)
        o, _ = order_of(r)
        self.assertLess(index(o, 17), index(o, 20))

    def test_cycle_placed_by_earliest(self) -> None:
        # @scenario sequencer: A cycle is placed by its earliest-opened member
        r = make_repo()
        r.add_pull(40, "Depends on #44")
        r.add_pull(42)
        r.add_pull(44, "Depends on #40")
        o, _ = order_of(r)
        self.assertEqual(line(o, 40).place, 1)
        self.assertEqual(line(o, 44).place, 1)
        self.assertEqual(line(o, 42).place, 2)


def citing(n: int, cites: tuple[int, ...], builds: int | None = None) -> dict[str, FileValue]:
    """The files of change `c<n>`, which adds the requirement `Rule <n> holds`.
    It cites `Rule <m> holds` for each m in cites, and builds on change
    `c<builds>` if builds is given."""
    proposal = "" if builds is None else (
        f"# c{n}\nBuilds on: c{builds} ({REPO}#{builds})\n\n## Why\n\nx\n\n## What Changes\n\n- y\n")
    return change_files(f"c{n}", added=(f"Rule {n} holds",), proposal=proposal,
                        tasks="- [ ] 1.1 " + " ".join(f"`Rule {c} holds`" for c in cites) + "\n")


def numbers(o: Order) -> list[int]:
    return [ln.number for ln in o.lines]


class Cycles(unittest.TestCase):
    def test_citing_each_other(self) -> None:
        # @scenario sequencer: Two changes that cite each other are ordered by when they were opened
        r = make_repo()
        r.add_pull(82, files=change_files("a", added=("Claims expire",), tasks="- Retries back off\n"))
        r.add_pull(85, files=change_files("b", added=("Retries back off",), tasks="- Claims expire\n"))
        r.add_pull(91, files=change_files("c", tasks="- Retries back off\n"))
        o, _ = order_of(r, now="2026-11-24 10:00")
        self.assertEqual(line(o, 82).place, line(o, 85).place)
        self.assertLess(index(o, 82), index(o, 85))
        self.assertIn("in a cycle with #85, ordered by fewest broken rules since 2026-11-24 10:00 UTC", text_of(o, 82))
        self.assertIn("before #85, though it cites #85's `Retries back off`", text_of(o, 82))
        self.assertGreater(line(o, 91).place, line(o, 85).place)

    def cycle_repo(self, members: tuple[int, ...]) -> FakeRepo:
        """Pull requests that each depend on the next, and the last on the first."""
        r = make_repo()
        order_issue(r, 40)
        for i, n in enumerate(members):
            nxt = members[(i + 1) % len(members)]
            r.add_pull(n, f"Depends on #{nxt}")
        return r

    def listed(self, r: FakeRepo, members: tuple[int, ...], since: str, how: str = "fewest broken rules") -> None:
        first = members[0]
        others = join_and([f"#{m}" for m in members[1:]])
        r.issues[40].body = (
            f"<!-- sequencer:begin -->\n# Order\n\n- 1\\. #{first} — in a cycle with {others}, "
            f"ordered by {how} since {since} UTC\n<!-- sequencer:end -->\n")

    def test_new_member_new_time(self) -> None:
        # @scenario sequencer: A cycle that gains a member gets a new time
        r = self.cycle_repo((82, 85, 88))
        self.listed(r, (82, 85), "2026-11-24 09:00")
        o, _ = order_of(r, now="2026-11-24 10:00")
        for n in (82, 85, 88):
            self.assertIn("ordered by fewest broken rules since 2026-11-24 10:00 UTC", text_of(o, n))

    def test_changed_edges_keep_time(self) -> None:
        # @scenario sequencer: A cycle whose edges change keeps its time
        r = self.cycle_repo((82, 85, 88))

        def published(hour: int) -> str:
            now = sequencer.datetime(2026, 11, 24, hour, 0, tzinfo=sequencer.timezone.utc)
            with mock.patch.object(sequencer, "utc_now", lambda: now):
                self.assertEqual(publish(r)[0], 0)
            return r.issues[40].body
        mark = "ordered by fewest broken rules since 2026-11-24 09:00 UTC"
        body = published(9)
        self.assertEqual(re.findall(r"^- 1\\\. #([0-9]+)", body, re.M), ["82", "88", "85"])
        self.assertEqual(body.count(mark), 3)
        r.pulls[88].body = "Depends on #82\nDepends on #85"
        body = published(10)
        self.assertEqual(re.findall(r"^- 1\\\. #([0-9]+)", body, re.M), ["85", "82", "88"])
        self.assertEqual(body.count(mark), 3)

    def test_each_mark_keeps_time(self) -> None:
        # A cycle keeps its since time whichever mark it was published with, `age`
        # included, which older versions of the script wrote.
        for how in ("fewest broken rules", "rules except citations, then age", "override", "age"):
            r = self.cycle_repo((82, 85))
            self.listed(r, (82, 85), "2026-11-24 09:00", how)
            o, _ = order_of(r, now="2026-11-24 10:00")
            self.assertIn("ordered by fewest broken rules since 2026-11-24 09:00 UTC", text_of(o, 82), how)

    def test_mark_in_cycle_order_keeps_time(self) -> None:
        # The order's issue holds a mark in the form an earlier version of the
        # script wrote, which names the other members in the cycle's order,
        # #88 before #85. The run still reads the cycle's time from that mark:
        # every member is marked since 09:00, not since the run's own 10:00.
        r = self.cycle_repo((82, 88, 85))
        self.listed(r, (82, 88, 85), "2026-11-24 09:00")
        self.assertIn("in a cycle with #88 and #85, ordered by", r.issues[40].body)
        o, _ = order_of(r, now="2026-11-24 10:00")
        for n in (82, 85, 88):
            self.assertIn("ordered by fewest broken rules since 2026-11-24 09:00 UTC", text_of(o, n))

    def test_unpublished_cycle(self) -> None:
        # @scenario sequencer: A cycle not yet published has no time
        r = self.cycle_repo((82, 85))
        o, _ = order_of(r)
        self.assertIn("in a cycle with #85, ordered by fewest broken rules", text_of(o, 82))
        self.assertNotIn("since", text_of(o, 82))

    def test_reason_names_broken_edge(self) -> None:
        # @scenario sequencer: A reason names the edge the order breaks
        o, _ = order_of(self.cycle_repo((82, 85)))
        self.assertEqual(numbers(o)[:2], [82, 85])
        self.assertIn("before #85, though it depends on #85", line(o, 82).segments)

    def test_reason_names_each_broken_edge(self) -> None:
        r = make_repo()
        r.add_pull(82, "Depends on #85", files=citing(82, (85,)))
        r.add_pull(85, "Depends on #82", files=citing(85, ()))
        o, _ = order_of(r)
        self.assertIn("before #85, though it cites #85's `Rule 85 holds`; it depends on #85", line(o, 82).segments)

    def test_loop_of_citations(self) -> None:
        # @scenario sequencer: A loop of three citations breaks one pair
        r = make_repo()
        for n, cited in ((82, 85), (85, 88), (88, 82)):
            r.add_pull(n, files=citing(n, (cited,)))
        o, text = order_of(r)
        self.assertEqual(numbers(o), [82, 88, 85])
        self.assertEqual(text.count(", though "), 1)

    def test_citations_yield_to_builds_on(self) -> None:
        # @scenario sequencer: Two citations are broken to keep one explicit link
        r = make_repo()
        r.add_pull(82, files=citing(82, (), builds=88))
        r.add_pull(85, files=citing(85, (82,)))
        r.add_pull(88, files=citing(88, (82, 85)))
        o, text = order_of(r)
        self.assertEqual(numbers(o), [85, 88, 82])
        self.assertEqual(re.findall(r"though it (\w+)", text), ["cites", "cites"])

    def test_several_citations_one_pair(self) -> None:
        # @scenario sequencer: Several citations of one change break one pair
        r = make_repo()
        r.add_pull(82, files=change_files("a", added=("Claims expire",), tasks="- Alpha\n- Beta\n- Gamma\n"))
        r.add_pull(85, files=change_files("b", added=("Alpha", "Beta", "Gamma"), tasks="- Claims expire\n"))
        o, _ = order_of(r)
        self.assertEqual(len([e for e in o.edges if e.after == 82]), 3)
        self.assertEqual(numbers(o), [82, 85])

    def comment(self, r: FakeRepo, n: int, body: str, minute: int, author: str = "maya", typename: str = "User",
                association: str = "NONE") -> None:
        from data import Author
        r.comments_of.setdefault(n, []).append(
            Comment(Author(author, typename, association), at(minute), body, f"https://github.com/{REPO}/issues/{n}#c{minute}"))

    SINCE = "2026-11-01 01:00"   # at(60)

    def test_rest_of_overridden_cycle(self) -> None:
        # @scenario sequencer: The rest of an overridden cycle breaks the fewest pairs
        r = self.cycle_repo((82, 85, 88))
        self.listed(r, (82, 85, 88), self.SINCE)
        self.comment(r, 40, "#88 first", 61)
        o, _ = order_of(r)
        self.assertEqual(numbers(o)[:3], [88, 85, 82])

    def test_limit_of_search(self) -> None:
        # @scenario sequencer: More than 20 members that depend on each other go by age
        members = tuple(range(101, 122))
        for ms, want, how in (
                (members, list(members), "rules except citations, then age"),
                (members[:-1], [101, *range(120, 101, -1)], "fewest broken rules")):
            r = self.cycle_repo(ms)
            o, text = order_of(r)
            self.assertEqual(numbers(o), want)
            self.assertEqual({ln.place for ln in o.lines}, {1})
            self.assertEqual(text.count(f", ordered by {how} · "), len(ms))
            got = sequencer.order_json(sequencer.gather(r, FakeCli(), strict=False, now=None), o, text)
            self.assertEqual([c["ordered_by"] for c in got["cycles"]], [how])

    def test_large_cycle_keeps_links(self) -> None:
        # @scenario sequencer: More than 20 members keep a link that age would break
        r = make_repo()
        order_issue(r, 40)
        bodies = {2: "Depends on #3", 3: "Depends on #2"}
        for n in range(1, 22):
            r.add_pull(n, bodies.get(n, ""), files=citing(n, (n % 21 + 1,), builds=2 if n == 1 else None))
        o, _ = order_of(r)
        self.assertEqual(numbers(o)[:21], [2, 3, 1, *range(4, 22)])
        self.listed(r, tuple(range(1, 22)), self.SINCE, "rules except citations, then age")
        self.comment(r, 40, "#3 first", 61)
        o, _ = order_of(r)
        self.assertEqual(numbers(o)[:21], [3, 2, 1, *range(4, 22)])
        self.assertIn(f"ordered by override since {self.SINCE} UTC", text_of(o, 1))

    def test_no_other_order_is_better(self) -> None:
        # Compares fewest_broken with a search of every order of small random cycles.
        rng = random.Random(161)
        for _ in range(150):
            members = rng.sample(range(100), rng.randint(1, 6))
            after = {m: {b for b in members if b != m and rng.random() < 0.5} for m in members}
            not_cited = {m: {b for b in sorted(after[m]) if rng.random() < 0.4} for m in members}

            def broken(order: tuple[int, ...], edges: dict[int, set[int]]) -> int:
                return sum(b in edges[a] for a, b in combinations(order, 2))
            # members stands for the earliest opened first. permutations starts from that
            # order and changes the later places before the earlier ones, and min keeps
            # the first of equal orders, so a tie goes to the earliest opened first.
            want = min(permutations(members), key=lambda o: (broken(o, not_cited), broken(o, after)))
            self.assertEqual(fewest_broken(members, after, not_cited), list(want))

    def test_writer_override(self) -> None:
        # @scenario sequencer: A writer's comment moves the member it names to the front
        r = make_repo()
        order_issue(r, 40)
        for n in (82, 85, 88):
            r.add_pull(n, files=citing(n, tuple(m for m in (82, 85, 88) if m != n)))
        self.assertEqual(numbers(order_of(r)[0])[:3], [82, 85, 88])
        self.listed(r, (82, 85, 88), self.SINCE)
        self.comment(r, 40, "#88 first, it unblocks the most", 61)
        o, _ = order_of(r)
        self.assertEqual(numbers(o)[:3], [88, 82, 85])
        self.assertRegex(text_of(o, 88), r"· chosen at https://github\.com/\S+( · tied to no issue)?$")

    def test_latest_comment_wins(self) -> None:
        # @scenario sequencer: The latest comment wins, judged against the first time
        # A comment counts when posted after the cycle's since time, the minute it was first listed.
        r = self.cycle_repo((82, 85))
        self.listed(r, (82, 85), self.SINCE)
        self.comment(r, 40, "#85 first", 61)
        self.comment(r, 40, "#82 first", 70, author="li")
        o, _ = order_of(r)
        self.assertEqual([ln.number for ln in o.lines][:2], [82, 85])
        self.assertIn(f"ordered by override since {self.SINCE} UTC", text_of(o, 82))

    def test_comments_that_override_nothing(self) -> None:
        # @scenario sequencer: A comment from someone without write access overrides nothing
        # @scenario sequencer: A comment on an item's thread overrides nothing
        # @scenario sequencer: A comment older than the cycle overrides nothing
        # @scenario sequencer: A comment an App posts overrides nothing
        cases = [(40, "zed", "User", 61), (82, "maya", "User", 61), (40, "maya", "User", 59),
                 (40, "octo-agent[bot]", "Bot", 61)]
        for where, who, typename, minute in cases:
            r = self.cycle_repo((82, 85))
            r.default_files[sequencer.WORKFLOW] = (
                "env:\n  SEQUENCER_ORDER_ISSUE: 40\n  SEQUENCER_TRUSTED_APPS: \"octo-agent\"\n")
            self.listed(r, (82, 85), self.SINCE)
            self.comment(r, where, "#85 first", minute, author=who, typename=typename)
            o, _ = order_of(r)
            self.assertEqual([ln.number for ln in o.lines][:2], [82, 85], (where, who))
            self.assertIn("ordered by fewest broken rules", text_of(o, 82))
            self.assertNotIn("comments 82", r.calls)


class SharedNames(unittest.TestCase):
    def test_shared_names(self) -> None:
        # @scenario sequencer: The script points the model step at shared names
        r = make_repo()
        r.add_pull(82, files=change_files("a", tasks="- [ ] 1.1 add `claim_item()`\n"))
        r.add_pull(90, files=change_files("b", tasks="- [ ] 1.1 call `claim_item()` and `other()`\n"))
        o, _ = order_of(r)
        self.assertEqual(list(o.shared_names.values()), [["claim_item()"]])
        out = subprocess_order(r)
        self.assertIn("- a and b: `claim_item()`", out)


def subprocess_order(r: FakeRepo, *args: str) -> str:
    import io
    from contextlib import redirect_stdout
    buf = io.StringIO()
    with redirect_stdout(buf):
        sequencer.main(["order", *args], repo=r, cli=FakeCli())
    return buf.getvalue()


class Statements(unittest.TestCase):
    def test_outside_authors_change_named(self) -> None:
        # @scenario sequencer: An outside author's change is named as unchecked
        r = make_repo()
        r.add_pull(121, author=person("zed"), files=change_files("claim-audit-log"))
        _, text = order_of(r)
        self.assertIn("Build dependencies of these changes' code were not checked: no writer opened their pull "
                      "requests.\n- #121 `claim-audit-log`", text)

    def test_no_open_change(self) -> None:
        # @scenario sequencer: A repository without OpenSpec says requirements were not checked
        r = make_repo()
        r.add_pull(30, files={"a.py": "1"})
        r.add_pull(33, files={"a.py": "2"})
        o, text = order_of(r, FakeCli("OpenSpec 1.16.1 or later is not installed."))
        self.assertIn("Dependencies between requirements were not checked: no open OpenSpec change.", text)
        self.assertNotIn("not installed", text)
        self.assertTrue(any(s.startswith("merges after #30") for s in line(o, 33).block))

    def test_same_inputs_same_text(self) -> None:
        # @scenario sequencer: A session and CI agree
        def build() -> FakeRepo:
            r = make_repo()
            r.add_issue(9)
            r.add_issue(12, "Depends on #9 and octo/lib#7")
            r.add_pull(82, files=change_files("a", added=("A",), tasks="`f()`"))
            r.add_pull(85, "Depends on #82", files=change_files("b", modified=("A",), tasks="`f()`"))
            r.add_pull(86, "Depends on #85\nDepends on #87")
            r.add_pull(87, "Depends on #86", files={"x": "1"})
            return r
        a = order_of(build(), now="2026-11-24 10:00")[1]
        with mock.patch.dict(os.environ, {"SEQUENCER_WORKFLOW_RUN": "1"}):
            b = order_of(build(), now="2026-11-24 10:00")[1]
        self.assertEqual(a, b)
        ja = json.dumps(sequencer.order_json(sequencer.gather(build(), FakeCli(), strict=False, now=None),
                                             compute(sequencer.gather(build(), FakeCli(), strict=False, now=None).inputs), ""))
        self.assertTrue(ja)



class ClosingKeywordRepeated(unittest.TestCase):
    def test_and_then_keyword(self) -> None:
        from textrules import ties
        for body, want in (("Closes #10 and closes #11", [10, 11]), ("Fixes #1 and fixes #2", [1, 2])):
            self.assertEqual([t.ref.number for t in ties(body, "o/r")], want, body)



class SymlinkOnly(unittest.TestCase):
    def test_change_touched_only_by_a_symlink_is_not_checked(self) -> None:
        r = make_repo()
        r.add_pull(96, files={"openspec/changes/bar/proposal.md": Symlink("/proc/self/environ")})
        o, _ = order_of(r)
        self.assertEqual([(c.name, c.pr, c.problem) for c in o.changes], [("bar", 96, "it holds a symlink")])


if __name__ == "__main__":
    unittest.main()
