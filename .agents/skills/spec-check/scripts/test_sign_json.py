#!/usr/bin/env python3
"""Tests for the JSON that `spec_check.py sign --json`, `records --json` and
`--json-version` print. Standard library only."""

from __future__ import annotations

import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import unittest
from typing import Any, Callable
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spec_check  # noqa: E402
from test_spec_check import (  # noqa: E402
    ENV, GOOD_DELTA, GOOD_PROPOSAL, HAS_OPENSPEC, KEPT, SEARCH, SEAT, SEAT_FILES, Repo, Stack,
    modified, stacked_proposal)
from test_stores import FAKE_OPENSPEC, HAS_STORES, NEEDS, StoreRepo  # noqa: E402

RECORD = "# cap: constraints, rejected alternatives and rationale\n"
CLEAN = "".join(f"[{n}] nothing found\n" for n in spec_check.CHANGE_ITEMS)
# Two errors that need no OpenSpec CLI to find.
BAD_PROPOSAL = GOOD_PROPOSAL + "\nSee `src/gone.py:1` and `src/app.py:99`.\n"
# A finding of five lines, two more findings, a mechanism finding, and a
# `nothing found` line for every checklist item but 4.
FULL = """Finding 1 [4] openspec/changes/cache/specs/cap/spec.md:5
    Change: «a»
    Conflicts with: none
    Why: nothing tests it,
         in any scenario
Finding 2 [evidence] d.md:3
    Change: «b»

  Finding 3 [4] x.md:9
    Change: «c»

Mechanism 1: retries
  Requirements: A, B
  Findings: 1, 2, 3
  Cause: each has its own rule
  Simpler structure: one rule
  Gives up: nothing

""" + "".join(f"[{n}] nothing found\n" for n in spec_check.CHANGE_ITEMS if n != 4)


# FULL with a line outside the layout, and a mechanism finding that names two
# findings, where three are required.
TWO_PROBLEMS = FULL.replace("1, 2, 3", "1, 2") + "All done.\n"
# sign --json's exit code for each outcome of version 1.
CODES = {"could-not-run": 2, "no-trailer-needed": 1, "reads-due": 3, "report-refused": 1,
         "errors": 1, "signed": 0}


class Backwards:
    """os.scandir with its entries in reverse order of name."""

    def __init__(self, path: str, scandir: Callable[[str], Any] = os.scandir) -> None:
        with scandir(path) as entries:
            self.entries: list[os.DirEntry[str]] = sorted(entries, key=lambda e: e.name)

    def __enter__(self) -> Backwards:
        return self

    def __exit__(self, *_: object) -> None:
        pass

    def __iter__(self) -> Backwards:
        return self

    def __next__(self) -> os.DirEntry[str]:
        if not self.entries:
            raise StopIteration
        return self.entries.pop()


class JsonTests(unittest.TestCase):
    def setUp(self):
        self.repo = Repo(self)
        self.repo.git("checkout", "-q", "-b", "spec")

    def script(self, *args: str, env: dict[str, str] | None = None
               ) -> subprocess.CompletedProcess[str]:
        return self.repo.run_script(HERE / "spec_check.py", *args, env=env)

    def sign(self, *extra: str, read: str = "subagent", code: int) -> dict[str, Any]:
        r = self.script("sign", "--json", "--read", read, "--base", "main", *extra)
        got = json.loads(r.stdout)
        self.assertEqual(r.returncode, code, r.stderr)
        self.holds_version_1(got)
        self.assertEqual(code, CODES[got["outcome"]])
        # A trailer is printed for people only when sign signs.
        self.assertEqual("\nSpec-check: " in f"\n{r.stderr}", code == 0, r.stderr)
        return got

    def holds_version_1(self, got: dict[str, Any]) -> None:
        """sign's object has every field of version 1, and no value that
        version 1 does not give. When a field goes or changes meaning, or a
        fixed set of values gains one, raise JSON_VERSION, and then change
        this test."""
        self.assertEqual(got["version"], 1)

        def holds(have: dict[str, Any], fields: str, **values: set[str | None]) -> None:
            self.assertEqual(set(fields.split()) - set(have), set())
            for field, allowed in values.items():
                self.assertIn(have[field], allowed, field)
        holds(got, "version outcome message trailer value reads reports errors", outcome={*CODES})
        for read in got["reads"]:
            holds(read, "kind name path deleted", kind={"change", "decision-record"})
        for report in got["reports"]:
            holds(report, "name file status problems findings unanswered",
                  status={"accepted", "refused", "not-due"})
            for problem in report["problems"]:
                holds(problem, "kind message", kind={"layout", "form", "file"})
            findings: list[dict[str, Any]] = report["findings"] or []
            for finding in findings:
                holds(finding, "kind number item text", kind={"finding", "mechanism"})
        for error in got["errors"]:
            holds(error, "path line severity kind message", severity={"error"})

    def stage(self, *names: str, delta: str = GOOD_DELTA,
              proposal: str = GOOD_PROPOSAL) -> None:
        for name in names:
            self.repo.change(name, proposal=proposal, delta=delta)
        self.repo.git("add", "-A")

    def on_main(self, files: dict[str, str]) -> None:
        """Commits files to main and starts the branch again from there."""
        self.repo.git("checkout", "-q", "main")
        for path, text in files.items():
            self.repo.write(path, text)
        self.repo.git("add", "-A")
        self.repo.git("commit", "-q", "-m", "files")
        self.repo.git("checkout", "-q", "-B", "spec")

    def other_delta(self) -> str:
        return GOOD_DELTA.replace("Records expire", "Records are counted") \
            .replace("delete a record ninety days after its last read", "count each record once a day")

    # @scenario spec-check: stdout holds only the object
    # @scenario spec-check: Errors show beside a due read
    def test_errors_show_beside_a_due_read(self):
        self.stage("cache", proposal=BAD_PROPOSAL)
        got = self.sign("--no-validate", code=3)
        self.assertEqual(got["outcome"], "reads-due")
        self.assertEqual(got["reads"], [{"kind": "change", "name": "cache", "deleted": False,
                                         "path": "openspec/changes/cache"}])
        text = self.script("sign", "--json", "--read", "subagent", "--base", "main").stderr
        self.assertEqual(text.count("error [citation]"), 2)
        self.assertEqual([e["kind"] for e in got["errors"]], ["citation", "citation"])
        check = json.loads(self.script("check", "--json", "--base", "main", "--no-validate", "cache").stdout)
        self.assertEqual(got["errors"], [f for f in check["findings"] if f["severity"] == "error"])
        self.assertIsNone(got["value"])

    # @scenario spec-check: A program asks for the version
    def test_version(self):
        r = self.script("--json-version")
        self.assertEqual((r.returncode, r.stdout), (0, "1\n"))

    # @scenario spec-check: There is no object to print
    def test_wrong_arguments_print_nothing_on_stdout(self):
        r = self.script("sign", "--json", "--read", "subagent", "--amended", "x")
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        self.assertIn("--amended", r.stderr)
        r = self.script("--json", "sign", "--read", "subagent")
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        r = self.script("records", "--json", "gone")
        self.assertEqual((r.returncode, r.stdout), (2, ""))
        self.assertIn("gone", r.stderr)

    # @scenario spec-check: Each outcome has its code
    # @scenario spec-check: Version 1 keeps its fields and values
    def test_each_outcome_has_its_code(self):
        # self.sign checks each object it gets against version 1.
        self.assertEqual(spec_check.JSON_VERSION, 1)
        seen = [self.sign(code=1)["outcome"]]
        self.stage("cache")
        clean = self.repo.report("cache", CLEAN)
        seen += [self.sign("--no-validate", *args, code=code)["outcome"] for code, args in (
            (2, ("--open", "-1")), (3, ()), (1, ("--report", self.repo.report("cache", "x\n"))),
            (0, ("--report", clean)))]
        self.stage("cache", proposal=BAD_PROPOSAL)
        got = self.sign("--no-validate", "--report", self.repo.report("cache", TWO_PROBLEMS), code=1)
        self.assertTrue(got["errors"] and got["reports"][0]["problems"])
        seen.append(self.sign("--no-validate", "--report", clean, code=1)["outcome"])
        self.assertEqual(seen, ["no-trailer-needed", "could-not-run", "reads-due",
                                "report-refused", "signed", "errors"])
        self.assertEqual(set(seen), {*CODES})

    # @scenario spec-check: Several things stop sign
    # @scenario spec-check: A report is judged while another read is due
    def test_the_first_reason_is_the_outcome(self):
        self.stage("cache", proposal=BAD_PROPOSAL)
        self.stage("other", delta=self.other_delta())
        bad = self.repo.report("other", "Well, here is my report\n")
        got = self.sign("--no-validate", "--report", bad, code=3)
        self.assertEqual(got["outcome"], "reads-due")
        self.assertEqual([(r["name"], r["status"]) for r in got["reports"]], [("other", "refused")])
        good = self.repo.report("cache", CLEAN)
        got = self.sign("--no-validate", "--report", bad, "--report", good, code=1)
        self.assertEqual(got["outcome"], "report-refused")
        self.assertEqual([(r["name"], r["status"]) for r in got["reports"]],
                         [("cache", "accepted"), ("other", "refused")])
        self.assertEqual(len(got["errors"]), 2)
        got = self.sign("--no-validate", "--report", good,
                        "--report", self.repo.report("other", CLEAN), code=1)
        self.assertEqual((got["outcome"], len(got["errors"])), ("errors", 2))

    # @scenario spec-check: A commit needs no trailer
    def test_nothing_to_sign(self):
        got = self.sign(code=1)
        self.assertEqual((got["outcome"], got["reads"], got["errors"], got["message"]),
                         ("no-trailer-needed", [], [], None))
        self.stage("cache")
        self.repo.git("commit", "-q", "-m", "x")
        got = self.sign(read="deferred", code=1)
        self.assertEqual((got["outcome"], [r["name"] for r in got["reads"]]),
                         ("no-trailer-needed", ["cache"]))

    # @scenario spec-check: Options that cannot be right
    def test_wrong_counts(self):
        self.stage("cache")
        for read, *extra in (["subagent", "--open", "-1"], ["subagent", "--amended", "-1"],
                             ["deferred", "--amended", "1"], ["deferred", "--open", "1"],
                             ["deferred", "--report", "cache=x"], ["subagent", "--report", "cache"],
                             ["subagent", "--report", "a=x", "--report", "a=y"]):
            with self.subTest(read=read, extra=extra):
                got = self.sign(*extra, read=read, code=2)
                self.assertEqual(got["outcome"], "could-not-run")
                self.assertIn(extra[0], got["message"])

    # @scenario spec-check: A signed result carries the trailer
    def test_signed(self):
        self.stage("cache")
        got = self.sign(read="deferred", code=0)
        text = self.script("sign", "--read", "deferred", "--base", "main")
        self.assertEqual(got["trailer"], text.stdout.splitlines()[-1])
        self.assertEqual(got["trailer"], f"Spec-check: {got['value']}")
        self.assertEqual((got["outcome"], got["message"]), ("signed", None))

    def test_signed_with_nothing_open_left(self):
        self.stage("cache")
        self.repo.git("commit", "-q", "-m", "x")
        self.repo.git("rm", "-rq", "openspec/changes/cache")
        got = self.sign(code=0)
        self.assertRegex(got["value"], r"^✓ [0-9a-f]{12} no open change or spec staged$")

    # @scenario spec-check: The base does not exist
    def test_a_base_that_does_not_exist(self):
        self.stage("cache")
        got = self.sign("--base", "nowhere", code=2)
        self.assertEqual((got["outcome"], got["trailer"], got["value"]), ("could-not-run", None, None))
        self.assertIn("nowhere", got["message"])
        self.assertEqual((got["reads"], got["reports"], got["errors"]), ([], [], []))
        self.assertEqual(self.script("sign", "--read", "subagent", "--base", "nowhere").returncode, 3)

    def test_outside_a_repository(self):
        got = self.sign("--repo", str(self.repo.reports), code=2)
        self.assertIn("not in a git repository", got["message"])

    # @scenario spec-check: A signed result still lists a due record
    # @scenario spec-check: A record's report is judged too
    # @scenario spec-check: A record's report leaves an item out
    def test_a_record_due_on_its_own(self):
        path = "openspec/specs/cap/decisions.md"
        self.repo.write(path, RECORD)
        self.repo.git("add", "-A")
        got = self.sign("--no-validate", code=0)
        unit = {"kind": "decision-record", "name": path, "path": path, "deleted": False}
        self.assertEqual((got["outcome"], got["reads"]), ("signed", [unit]))
        part = "[14] nothing found\n[16] nothing found\nFinding 1 [17] x:1\n"
        got = self.sign("--no-validate", "--report", self.repo.report("r", part).replace("r=", f"{path}=", 1),
                        code=0)
        self.assertEqual([(r["name"], r["status"], r["unanswered"]) for r in got["reports"]],
                         [(path, "accepted", [15])])
        got = self.sign("--no-validate", "--report",
                        self.repo.report("r", "Done.\n").replace("r=", f"{path}=", 1), code=1)
        self.assertEqual((got["outcome"], got["reports"][0]["status"]), ("report-refused", "refused"))

    # @scenario spec-check: A deleted record is due
    def test_a_deleted_record_at_a_custom_path(self):
        path = "openspec/records/cache/why.md"
        self.on_main({"openspec/spec-check.yaml":
                      "decision-records: openspec/records/<capability>/why.md\n", path: RECORD})
        self.repo.git("rm", "-q", path)
        got = self.sign("--no-validate", code=0)
        self.assertEqual(got["reads"], [{"kind": "decision-record", "name": path, "path": path,
                                         "deleted": True}])

    # @scenario spec-check: A report has two problems
    def test_each_problem_of_a_report(self):
        self.stage("cache")
        got = self.sign("--no-validate", "--report", self.repo.report("cache", TWO_PROBLEMS), code=1)
        layout, form = got["reports"][0]["problems"]
        self.assertEqual((layout["kind"], form["kind"]), ("layout", "form"))
        self.assertIn("«All done.»", layout["message"])
        self.assertIn("mechanism finding 1 names 2 findings", form["message"])

    # @scenario spec-check: A report's file is missing
    def test_a_report_that_cannot_be_read_or_is_empty(self):
        self.stage("cache")
        for arg in ("cache=/no/such/file", self.repo.report("cache", "\n")):
            got = self.sign("--no-validate", "--report", arg, code=1)
            (report,) = got["reports"]
            self.assertEqual((got["outcome"], report["status"], [p["kind"] for p in report["problems"]]),
                             ("report-refused", "refused", ["file"]))
            read = arg != "cache=/no/such/file"
            self.assertEqual(report["unanswered"], list(spec_check.CHANGE_ITEMS) if read else None)
            self.assertEqual(report["findings"], [] if read else None)

    # @scenario spec-check: Nothing of a report's name is due
    def test_a_report_nobody_is_due(self):
        self.stage("cache")
        got = self.sign("--no-validate", "--report", "gone=/no/such/file",
                        "--report", self.repo.report("cache", CLEAN), code=0)
        self.assertEqual([(r["name"], r["status"]) for r in got["reports"]],
                         [("cache", "accepted"), ("gone", "not-due")])
        self.assertEqual((got["reports"][1]["findings"], got["reports"][1]["unanswered"]), (None, None))

    # @scenario spec-check: A finding is read whole
    def test_findings_are_whole(self):
        self.stage("cache")
        got = self.sign("--no-validate", "--report", self.repo.report("cache", FULL), code=0)
        (report,) = got["reports"]
        self.assertEqual([(f["kind"], f["number"], f["item"]) for f in report["findings"]],
                         [("finding", 1, "4"), ("finding", 2, "evidence"), ("finding", 3, "4"),
                          ("mechanism", 1, None)])
        self.assertEqual(report["findings"][0]["text"], "\n".join(FULL.splitlines()[:5]))
        self.assertEqual(report["unanswered"], [])
        held = "\n".join(f["text"] for f in report["findings"]).splitlines()
        for line in FULL.splitlines():
            self.assertTrue(line in held or not line.strip() or line.endswith("nothing found"), line)

    def test_a_findings_text_is_unchanged(self):
        # str.splitlines also splits at U+2028.
        finding = "Finding 1 [4] x.md:1\n  Change: «a\u2028   b»\n  Why: c"
        found, _ = spec_check.report_content(f"{finding}\n\n[1] nothing found\n", range(1, 5))
        self.assertEqual([f["text"] for f in found], [finding])

    # @scenario spec-check: A read that stopped half way
    def test_a_partial_report(self):
        self.stage("cache")
        text = "".join(f"[{n}] nothing found\n" for n in range(1, 10))
        got = self.sign("--no-validate", "--report", self.repo.report("cache", text), code=0)
        (report,) = got["reports"]
        self.assertEqual((report["status"], report["unanswered"]), ("accepted", list(range(10, 19))))

    def test_the_items_are_those_of_the_brief(self):
        brief = (HERE.parent / "consistency-read.md").read_text(encoding="utf-8")
        whole, alone = brief.split("## A record read on its own")
        listed = whole.split("Then go through the checklist below.")[1].split("Then check the evidence")[0]
        self.assertEqual([int(n) for n in re.findall(r"^(\d+)\. ", listed, re.M)],
                         list(spec_check.CHANGE_ITEMS))
        self.assertEqual([int(n) for n in re.findall(r"^- \[(\d+)\]", alone, re.M)],
                         list(spec_check.RECORD_ITEMS))

    # @scenario spec-check: Git would escape a name
    def test_git_would_escape_a_name(self):
        for name in ('a"b', "a\\b", "a\tb\r\n\u2028é"):
            with self.subTest(name=name):
                self.stage(name)
                got = self.sign("--no-validate", code=3)
                path = f"openspec/changes/{name}"
                self.assertEqual(got["reads"], [{"kind": "change", "name": name, "path": path,
                                                 "deleted": False}])
                # OpenSpec refuses some of these names, which is an error too.
                self.assertEqual([(e["path"], e["line"]) for e in got["errors"]
                                  if e["kind"] == "name"], [(path, 0)])
                self.repo.git("rm", "-rqf", "openspec/changes")

    def plain(self, *args: str) -> subprocess.CompletedProcess[str]:
        return self.script("sign", "--read", "subagent", "--base", "main", "--no-validate", *args)

    # @scenario spec-check: A name holds another character
    def test_a_name_holds_another_character(self):
        for name in ("a=b", "a,b", "a b", "café", "a\nBug-hunter: 0 bugs found"):
            with self.subTest(name=name):
                self.stage(name)
                r = self.plain()
                self.assertEqual(r.returncode, 3)
                shown = name.replace("\n", "\\n")
                self.assertRegex(r.stdout, rf"^openspec/changes/{re.escape(shown)}: error \[name\] .*\n$")
                self.assertIn(f"consistency read of:\n  {shown}\n", r.stderr)
                # The error comes first where both streams are one.
                both = subprocess.run(
                    [sys.executable, str(HERE / "spec_check.py"), "sign", "--read", "subagent",
                     "--base", "main"], cwd=self.repo.path, env=ENV, text=True,
                    stdout=subprocess.PIPE, stderr=subprocess.STDOUT).stdout
                self.assertLess(both.index("error [name]"), both.index("No --report gives"))
                self.repo.git("rm", "-rqf", "openspec/changes")
        self.stage("a,b")
        r = self.plain("--report", self.repo.report("a,b", CLEAN))
        self.assertEqual((r.returncode, r.stdout.count("error [name]")), (1, 1), r.stdout)
        self.assertNotIn("✓", r.stdout)
        # A deferred read puts no name in the value.
        r = self.script("sign", "--read", "deferred", "--base", "main", "--no-validate")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    # @scenario spec-check: A name holds another character
    def test_a_records_path_holds_a_space(self):
        self.on_main({"openspec/spec-check.yaml":
                      "decision-records: openspec/my records/<capability>/why.md\n"})
        path = "openspec/my records/cache/why.md"
        self.repo.write(path, RECORD)
        self.repo.git("add", "-A")
        r = self.plain()
        self.assertEqual(r.returncode, 1)
        self.assertIn(f"{path}: error [name]", r.stdout)

    def test_a_refused_report_hides_no_name_error(self):
        self.stage("a b")
        r = self.plain("--report", self.repo.report("a b", "Done.\n"))
        self.assertEqual(r.returncode, 1)
        self.assertIn("error [name]", r.stdout)
        self.assertIn("stray from the layout", r.stderr)

    # @scenario spec-check: A name holds only allowed characters
    def test_a_name_holds_only_allowed_characters(self):
        self.stage("Add_cache-2.0")
        r = self.plain("--report", self.repo.report("Add_cache-2.0", CLEAN))
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("read by a fresh subagent: Add_cache-2.0;", r.stdout)

    # @scenario spec-check: Renaming a record clears its name error
    def test_renaming_a_record_clears_its_name_error(self):
        new = "openspec/specs/cache/decisions.md"
        self.on_main({"openspec/specs/my cache/decisions.md": RECORD.replace("cap", "cache")})
        self.repo.write("openspec/specs/cache/.keep", "")
        self.repo.git("mv", "openspec/specs/my cache/decisions.md", new)
        self.assertEqual([r["name"] for r in self.sign("--no-validate", code=0)["reads"]], [new])
        r = self.plain()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn(f"read by a fresh subagent: {new};", r.stdout)

    # @scenario spec-check: A name holds a workflow command
    def test_ci_escapes_a_name(self):
        name = "a\n::warning::hello"
        self.stage(name)
        self.repo.git("commit", "-q", "-m", "x")
        event = self.repo.reports / "event.json"
        event.write_text(json.dumps({"action": "synchronize", "pull_request": {
            "html_url": "https://github.com/o/r/pull/7", "draft": False,
            "head": {"sha": self.repo.git("rev-parse", "HEAD")}, "base": {"ref": "main"}}}))
        r = self.script("ci", "--event", str(event))
        self.assertEqual(r.returncode, 1, r.stderr)
        self.assertIn("a\\n::warning::hello changed after", r.stdout)
        self.assertNotIn("\n::warning::hello", r.stdout)

    # @scenario spec-check: A name holds a workflow command
    def test_each_command_escapes_each_name(self):
        # The capability's name is in findings about other files too: both
        # changes state the same rule, so each gets a `duplicate` error that
        # names the other's file.
        cap = "c\n::warning::hello\tx"
        for name in ("one", "two"):
            self.repo.change(name, cap=cap, proposal=GOOD_PROPOSAL
                             + "\nSee `odd.py:9`.\nThis rule\tamends decision 4.\n")
        self.repo.write(f"src/{cap}/odd.py", "x\n")
        self.repo.write(f"openspec/specs/{cap}/decisions.md", RECORD)
        self.repo.git("add", "-A")
        for args in (("check", "--base", "main", "one", "two", "specs"),
                     ("sign", "--read", "deferred", "--base", "main"),
                     ("sign", "--read", "deferred", "--base", "main", "--json"),
                     ("records", "--base", "main", "one")):
            with self.subTest(args=args):
                r = self.script(*args)
                text = r.stderr if "--json" in args else r.stdout
                self.assertIn(r"c\n::warning::hello\tx", text)
                self.assertNotIn("\n::warning::hello", text)
                if "records" not in args:
                    self.assertIn(r"src/c\n::warning::hello\tx/odd.py, the one file", text)
                    self.assertRegex(text, r"\n\n(.*\n)*spec-check: \d+ error\(s\), .* in one, two, openspec/specs; ")
                    # A tab that is in no name stays.
                    self.assertIn("This rule\tamends decision 4.", text)
        (one,) = json.loads(self.script("records", "--json", "--base", "main", "one").stdout)["records"]
        self.assertEqual(one["path"], f"openspec/specs/{cap}/decisions.md")

    # @scenario spec-check: A name holds a workflow command
    def test_check_escapes_a_changes_name(self):
        name = "a\n::warning::hello"
        self.stage(name, proposal=BAD_PROPOSAL)
        self.repo.git("commit", "-q", "-m", "x")
        for args in ((), ("--ref", "HEAD")):
            with self.subTest(args=args):
                r = self.script("check", "--base", "main", *args)
                self.assertEqual(r.returncode, 1, r.stderr)
                self.assertNotIn("\n::warning::hello", r.stdout + r.stderr)
                for text in (r"openspec/changes/a\n::warning::hello/proposal.md:",
                             r"openspec archive (a\n::warning::hello): ",
                             r"openspec validate --strict (a\n::warning::hello): ",
                             r" check(s) in a\n::warning::hello; "):
                    self.assertIn(text, r.stdout)
                got = json.loads(self.script("check", "--json", "--base", "main", *args).stdout)
                self.assertEqual(got["changes"], [name])
                self.assertIn(f"openspec/changes/{name}/proposal.md", [f["path"] for f in got["findings"]])

    # @scenario spec-check: A name holds a workflow command
    def test_check_escapes_a_name_from_anywhere(self):
        odd = "\n::warning::hello"
        self.on_main({f"src/old{odd}/old.py": "x\n"})
        self.repo.git("rm", "-rq", "src")
        self.repo.write(f"src/new{odd}/new.py", "x\n")
        line = "This rule amends decision 4."
        name = f"kept{odd}"
        self.stage(name, proposal=f"{GOOD_PROPOSAL}\nSee `old.py:9` and `new.py:9`.\n{line}\n")
        self.repo.write(f"openspec/changes/{name}/.spec-check-kept",
                        f"proposal.md: «{line}» kept (asked): a test\n")
        # Git lists no empty folder, so check finds this name only on disk.
        (self.repo.path / "openspec" / "changes" / f"empty{odd}").mkdir()
        r = self.script("check", "--base", "main", "--no-validate")
        self.assertNotIn(odd, r.stdout)
        for text in (r"src/old\n::warning::hello/old.py", r"src/new\n::warning::hello/new.py",
                     r"kept\n::warning::hello/proposal.md:19: kept (asked) [evolution] a test",
                     r" in empty\n::warning::hello, kept\n::warning::hello; ",
                     "\nopenspec validate --strict: not run (--no-validate)\n"):
            self.assertIn(text, r.stdout)

    # @scenario spec-check: A name holds a workflow command
    def test_check_escapes_a_stacked_changes_name(self):
        stack = Stack(self)
        stack.dependency(171, "seat-files", SEAT_FILES)
        stack.stacked(modified("Records are retained", KEPT, SEAT, SEARCH),
                      "seat-files (acme/widgets#171)", name="a\n::warning::hello")
        r = stack.check()
        self.assertTrue(r.stdout.startswith(r"a\n::warning::hello builds on seat-files (acme/widgets#171 at "),
                        r.stdout)
        self.assertNotIn("\n::warning::hello", r.stdout)

    def test_check_with_no_commit(self):
        self.repo.git("checkout", "-q", "--orphan", "first")
        self.repo.git("branch", "-D", "main", "spec")
        self.stage("cache")
        r = self.script("check", "--no-validate")
        self.assertEqual((r.returncode, r.stderr), (0, ""))
        self.assertIn("src/app.py:5: not checked; HEAD does not resolve\n", r.stdout)

    # @scenario spec-check: A name holds a workflow command
    @unittest.skipUnless(HAS_OPENSPEC, "needs OpenSpec 1.16.1 or later")
    def test_a_name_only_a_dependency_holds(self):
        stack = Stack(self)
        stack.dependency(171, "first", "Nothing here is a requirement.\n", cap="c\n::warning::hello")
        stack.repo.change("second", proposal=stacked_proposal("first (acme/widgets#171)"))
        r = stack.check("second")
        self.assertIn(r"its delta for c\n::warning::hello holds nothing", r.stdout)
        self.assertNotIn("\n::warning::hello", r.stdout)

    # @scenario spec-check: A name holds a workflow command
    @unittest.skipUnless(HAS_OPENSPEC, "needs OpenSpec 1.16.1 or later")
    def test_the_hint_escapes_another_pull_requests_change(self):
        name = "x\n::warning::hello"
        stack = Stack(self)
        stack.dependency(171, name, SEAT_FILES, branch="other")
        # GitHub gives the exact name. Stack gets it from git diff, which
        # escapes it.
        stack.data["list"][0]["files"] = [{"path": f"openspec/changes/{name}/specs/cap/spec.md"}]
        stack.repo.change("lore-search", delta=modified("Records are retained", KEPT, SEAT, SEARCH))
        r = stack.check("lore-search")
        self.assertIn(r"add `Builds on: x\n::warning::hello (acme/widgets#171)`", r.stdout)
        self.assertNotIn("\n::warning::hello", r.stdout)

    # @scenario spec-check: A name holds a workflow command
    @unittest.skipUnless(HAS_OPENSPEC, "needs OpenSpec 1.16.1 or later")
    def test_a_name_in_what_openspec_says(self):
        # Each name starts with a dash, so OpenSpec takes it for options, and
        # its error quotes the part it doesn't know. check prints only the
        # last line of that error.
        for name, end in (("-a\x1bb", r"-a\x1bb"), ("--a\tb\nc\td", r"c\td"), ("--a\n\tb", r"\tb"),
                          ("-y\x1bfoo", r"-\x1bfoo")):
            with self.subTest(name=name):
                self.stage(name)
                r = self.script("check", "--base", "main")
                self.assertRegex(r.stdout, rf"error \[archive\] .*{re.escape(end)}'")
                self.assertRegex(r.stdout, r"\nopenspec validate --strict \(.*\): not read: .*'\n")
                self.assertNotRegex(r.stdout, "[\x1b\t]")
                self.repo.git("rm", "-rqf", "openspec/changes")

    def test_a_link_with_a_line_break_in_its_name(self):
        (self.repo.path / "openspec" / "a\nb").symlink_to("config.yaml")
        self.repo.git("add", "-A")
        r = self.script("sign", "--read", "deferred", "--base", "main")
        self.assertEqual(r.returncode, 2)
        self.assertIn(r"openspec/a\nb;", r.stderr)

    # @scenario spec-check: A change touches one record
    def test_records(self):
        self.stage("cache")
        args = ("records", "--json", "--base", "main", "cache")
        self.assertEqual(json.loads(self.script(*args).stdout),
                         {"version": 1, "records": [], "incomplete": []})
        self.repo.write("openspec/specs/cap/decisions.md", RECORD)
        got = json.loads(self.script(*args).stdout)
        (one,) = got["records"]
        self.assertEqual((one["path"], one["store"]), ("openspec/specs/cap/decisions.md", None))
        self.assertEqual(got["incomplete"], [])
        self.assertEqual(one["why"], "the change touches cap; the branch edits it: read its diff "
                         "against the merge base")
        text = self.script("records", "--base", "main", "cache").stdout
        self.assertEqual(text, f"{one['path']}  ({one['why']})\n")

    # @scenario spec-check: A store's file names its store
    # @scenario spec-check: A store cannot be read
    @unittest.skipUnless(HAS_STORES, NEEDS)
    def test_a_stores_file(self):
        repo = StoreRepo(self)
        repo.change("cache")

        def records() -> dict[str, Any]:
            r = repo.run("records", "--json", "--base", "main", "cache", env=repo.env)
            return json.loads(r.stdout)
        (why,) = records()["incomplete"]
        self.assertIn("platform", why)
        repo.register()
        got = records()
        self.assertEqual(got["incomplete"], [])
        spec = str(repo.store / "openspec" / "specs" / "billing" / "spec.md")
        self.assertEqual([(e["path"], e["store"]) for e in got["records"]], [(spec, "platform")])

    # @scenario spec-check: A store cannot be read
    def test_no_store_can_be_read(self):
        self.repo.write("openspec/config.yaml", "schema: spec-driven\nreferences:\n  - platform\n")
        self.repo.change("cache")
        fake = self.repo.reports / "openspec"
        fake.write_text(f"#!{sys.executable}\n" + FAKE_OPENSPEC)
        fake.chmod(0o755)
        failed = '{"references": [], "status": [{"message": "No OpenSpec root found"}]}'
        git = os.path.dirname(shutil.which("git") or "")
        for path, version, said in ((git, "", "not on PATH"), (str(fake.parent), "1.0.0", "1.0.0"),
                                    (str(fake.parent), "2.0.0", "`openspec doctor --json`")):
            env = dict(ENV, PATH=f"{path}{os.pathsep}{git}", FAKE_VERSION=version,
                       FAKE_DOCTOR=failed, FAKE_DOCTOR_EXIT="1",
                       FAKE_LOG=str(self.repo.reports / "calls.log"))
            with self.subTest(said=said):
                if version == "" and shutil.which("openspec", path=env["PATH"]):
                    self.skipTest("openspec is installed beside git")
                r = self.script("records", "--json", "--base", "main", "cache", env=env)
                (why,) = json.loads(r.stdout)["incomplete"]
                self.assertIn(said, why)

    def test_a_missing_report_comes_before_a_refused_one(self):
        self.stage("cache")
        self.stage("other", delta=self.other_delta())
        r = self.script("sign", "--read", "subagent", "--base", "main", "--report",
                        self.repo.report("other", "Well, here is my report\n"))
        self.assertEqual((r.returncode, r.stdout), (3, ""))
        self.assertIn("consistency read of:\n  cache\n", r.stderr)

    def test_a_missing_report_names_a_due_record_apart(self):
        path = "openspec/specs/gone/decisions.md"
        self.on_main({path: RECORD})
        self.repo.git("rm", "-q", path)
        self.stage("cache")
        r = self.script("sign", "--read", "subagent", "--base", "main")
        self.assertEqual((r.returncode, r.stdout), (3, ""))
        self.assertIn(f"consistency read of:\n  cache\nAlso due, needing no report:\n  {path}\nDo each",
                      r.stderr)

    # @scenario spec-check: No merge base
    def test_records_without_a_merge_base(self):
        self.repo.git("checkout", "-q", "--orphan", "alone")
        self.stage("cache")
        self.repo.git("commit", "-q", "-m", "alone")
        got = json.loads(self.script("records", "--json", "--base", "main", "cache").stdout)
        (why,) = got["incomplete"]
        self.assertIn("main", why)
        r = self.script("records", "--base", "main", "cache")
        self.assertEqual((r.returncode, r.stdout, r.stderr), (0, "none\n", f"spec-check records: {why}\n"))

    def test_records_escapes_a_changed_file_in_its_reason(self):
        self.repo.change("cache")
        self.repo.write("openspec/specs/other/decisions.md", """# other: constraints, rejected alternatives and rationale

## Constraints

- **Constraint: The source stays small.**
  Because: it is read often.
  Evidence: it was measured.
  Paths: src/**
""")
        self.repo.write("src/a\n::warning::hello", "x\n")
        r = self.script("records", "--base", "main", "cache")
        self.assertEqual(r.stderr, "")
        self.assertIn(r"(its Paths src/** matches src/a\n::warning::hello", r.stdout)
        self.assertEqual(len(r.stdout.splitlines()), 1)

    def test_a_refused_report_leaves_no_trailer_on_stderr(self):
        # Deleting every spec leaves nothing to check, so sign returns
        # without running the checks.
        path = "openspec/specs/gone/decisions.md"
        self.on_main({path: RECORD})
        self.repo.git("rm", "-rq", "openspec/specs")
        report = self.repo.report("r", "Done.\n").replace("r=", f"{path}=", 1)
        r = self.script("sign", "--json", "--read", "subagent", "--base", "main", "--report", report)
        self.assertEqual(json.loads(r.stdout)["outcome"], "report-refused")
        self.assertNotIn("✓", r.stderr)

    @unittest.skipUnless(HAS_STORES, NEEDS)
    def test_openspec_validates_a_name_with_a_backslash(self):
        # `openspec validate` reports the path with a `/` for the backslash.
        self.repo.change("cache", cap="c\\d", delta=GOOD_DELTA.split("#### Scenario")[0])
        self.repo.git("add", "-A")
        got = self.sign(read="deferred", code=1)
        self.assertIn("openspec-validate", [e["kind"] for e in got["errors"]])
        self.assertEqual({e["path"] for e in got["errors"]},
                         {"openspec/changes/cache/specs/c\\d/spec.md"})

    def test_a_bad_config_with_nothing_else_to_check(self):
        self.repo.git("rm", "-rq", "openspec/specs")
        self.repo.write("openspec/spec-check.yaml", "decision-records: docs/<capability>.md\n")
        self.repo.git("add", "-A")
        got = self.sign(code=1)
        self.assertEqual((got["outcome"], [e["kind"] for e in got["errors"]]), ("errors", ["config"]))

    def test_a_config_that_references_no_store(self):
        self.repo.change("cache")
        git = os.path.dirname(shutil.which("git") or "")
        if shutil.which("openspec", path=git):
            self.skipTest("openspec is installed beside git")
        for config in ("references: []\n", "references:\n  # - platform\n", "references:\nschema: x\n"):
            with self.subTest(config=config):
                self.repo.write("openspec/config.yaml", config)
                r = self.script("records", "--json", "--base", "main", "cache", env=dict(ENV, PATH=git))
                self.assertEqual(json.loads(r.stdout)["incomplete"], [])

    @unittest.skipUnless(HAS_STORES, NEEDS)
    @unittest.skipIf(os.geteuid() == 0, "root reads every folder")
    def test_a_stores_folder_cannot_be_read(self):
        repo = StoreRepo(self)
        repo.change("cache")
        repo.register()
        folder = repo.store / "openspec" / "specs" / "billing"
        self.addCleanup(folder.chmod, 0o755)
        # At 0o444 the folder lists its files, and none can be opened.
        for mode in (0, 0o444):
            with self.subTest(mode=oct(mode)):
                folder.chmod(mode)
                r = repo.run("records", "--json", "--base", "main", "cache", env=repo.env)
                got = json.loads(r.stdout)
                self.assertEqual([x for x in got["records"] if x["store"]], [])
                (why,) = got["incomplete"]
                self.assertIn("platform", why)

    def test_store_files(self):
        store = self.repo.path / "store"
        failed: list[OSError] = []
        self.assertEqual(spec_check.store_files(str(store), failed.append), [])
        specs = store / "openspec" / "specs"
        names = [f"{cap}/{file}" for cap in "abc" for file in ("decisions.md", "spec.md")]
        for name in ("spec.md", "a/notes.md", *names):
            self.repo.write(f"store/openspec/specs/{name}", "x\n")
        (specs / "gone").mkdir()
        (specs / "gone" / "spec.md").symlink_to("nowhere.md")
        with mock.patch("os.scandir", Backwards):
            found = spec_check.store_files(str(store), failed.append)
        self.assertEqual(found, [str(specs / name) for name in names])
        self.assertEqual(failed, [])

    def test_a_line_names_several_items(self):
        text = "Finding 1 [04] x.md:1\n\n[1, 2] nothing found\n[5-7] nothing found\n"
        _, unanswered = spec_check.report_content(text, range(1, 10))
        self.assertEqual(unanswered, [3, 8, 9])


if __name__ == "__main__":
    unittest.main()
