#!/usr/bin/env python3
"""Tests for how spec-check reads the stores a repository references under
`references:` in openspec/config.yaml.

Standard library only:

    python3 test_stores.py

Every test works in temporary directories and touches no real
configuration and no network. The tests that run the real OpenSpec CLI
build a scratch store under a temporary HOME, so OpenSpec's store
registry is a scratch one too; they skip unless OpenSpec 2.0.0 or later,
which has stores, is on PATH. FakeOpenSpecTests runs a stand-in CLI
instead, and needs no OpenSpec.
"""

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from test_spec_check import (ENV, GOOD_DELTA, OPENSPEC_VERSION, TASKS, Repo,  # noqa: E402
                             Stack, kinds, stacked_proposal)

HAS_STORES = OPENSPEC_VERSION is not None and OPENSPEC_VERSION >= (2, 0, 0)
NEEDS = "needs OpenSpec 2.0.0 or later"

BILLING = """# billing Specification

## Purpose

Billing charges each customer for what they used in the month.

## Requirements

### Requirement: Invoices are monthly

The system SHALL send each customer an invoice at the end of every month.

#### Scenario: A month ends

- **WHEN** a month ends
- **THEN** each customer gets an invoice
"""

# A store record entry that breaks spec-check's record form twice: its title
# names no requirement of the store, and it has no Evidence line.
STRAY_RECORD = """# billing: constraints, rejected alternatives and rationale

## Rationale

- **Rationale: Nothing by this name.**
  It has reasoning and no evidence.
"""

PROPOSAL = """# x

## Why

Invoices need a reminder a week before they are due.

## What Changes

- Invoices get reminders.
"""

ADDED = """## Purpose

Billing as this repository sees it, apart from the platform's billing.

## ADDED Requirements

### Requirement: Reminders are sent

The system SHALL send a reminder a week before an invoice is due.

#### Scenario: An invoice is due in a week

- **WHEN** an invoice is due in seven days
- **THEN** the customer gets a reminder
"""

MODIFIED = """## MODIFIED Requirements

### Requirement: Invoices are monthly

The system SHALL send each customer an invoice at the end of every month, by email.

#### Scenario: A month ends

- **WHEN** a month ends
- **THEN** each customer gets an invoice by email
"""

RENAMED = """## RENAMED Requirements

- FROM: `### Requirement: Invoices are monthly`
- TO: `### Requirement: Invoices go out monthly`
"""

REMOVED = """## REMOVED Requirements

### Requirement: Invoices are monthly

**Reason**: invoices move to the platform.
"""


class StoreRepo(Repo):
    """Three scratch things for a test: a repository whose config
    references the store `platform`; the store itself, holding the
    capability billing; and a HOME whose OpenSpec registry holds the store
    once register() runs."""

    def __init__(self, test: unittest.TestCase) -> None:
        super().__init__(test)
        home = pathlib.Path(tempfile.mkdtemp(prefix="spec-check-home-")).resolve()
        test.addCleanup(shutil.rmtree, home, ignore_errors=True)
        self.env = dict(ENV, HOME=str(home), XDG_DATA_HOME=str(home / ".local" / "share"),
                        XDG_CONFIG_HOME=str(home / ".config"))
        self.store = home / "platform"
        self.store_write("openspec/config.yaml", "schema: spec-driven\n")
        self.store_write("openspec/specs/billing/spec.md", BILLING)
        subprocess.run(["git", "init", "-q"], cwd=self.store, check=True, env=self.env)
        self.write("openspec/config.yaml", "schema: spec-driven\nreferences:\n  - platform\n")
        self.git("add", "-A")
        self.git("commit", "-q", "-m", "reference platform")

    def store_write(self, rel: str, text: str) -> None:
        p = self.store / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def register(self) -> None:
        r = subprocess.run(["openspec", "store", "register", str(self.store), "--id", "platform",
                            "--yes"], cwd=self.store, capture_output=True, text=True,
                           env=self.env)
        if r.returncode != 0:
            raise AssertionError(r.stdout + r.stderr)

    def billing_change(self, delta: str) -> None:
        self.write("openspec/changes/x/proposal.md", PROPOSAL)
        self.write("openspec/changes/x/specs/billing/spec.md", delta)
        self.write("openspec/changes/x/tasks.md", TASKS)

    def check(self, *args: str, env: dict[str, str] | None = None
              ) -> subprocess.CompletedProcess[str]:
        return super().check(*args, env=env or self.env)

    def records(self) -> subprocess.CompletedProcess[str]:
        return self.run("records", "x", "--base", "main", env=self.env)


def store_lines(r: subprocess.CompletedProcess[str]) -> list[str]:
    return [line for line in r.stdout.splitlines() if "[store]" in line]


@unittest.skipUnless(HAS_STORES, NEEDS)
class StoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.repo = StoreRepo(self)

    # @scenario spec-check: A registered store is read where it is registered
    def test_a_registered_store_is_read_as_its_files_stand(self) -> None:
        self.repo.register()
        # The store has no commit: only its files on disk say it holds billing.
        self.repo.billing_change(REMOVED)
        r = self.repo.check("x")
        self.assertEqual(len(store_lines(r)), 1, r.stdout + r.stderr)
        self.assertIn("platform", store_lines(r)[0])

    # @scenario spec-check: An unregistered store is reported, not failed
    def test_an_unregistered_store_is_a_check(self) -> None:
        self.repo.change("good")
        r = self.repo.check("good")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        (line,) = store_lines(r)
        self.assertIn(": check [store]", line)
        self.assertIn("platform", line)
        self.assertIn("`spec_check.py records`", line)
        self.assertIn("the check of deltas for a store's capability", line)
        self.assertIn("openspec store register <path> --id platform", line)

    def test_an_unregistered_store_adds_nothing_to_records(self) -> None:
        self.repo.billing_change(ADDED)
        r = self.repo.records()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn(str(self.repo.store), r.stdout)

    # @scenario spec-check: A store's record entry with a stray title and no evidence passes
    def test_a_store_record_is_not_checked(self) -> None:
        self.repo.store_write("openspec/specs/billing/decisions.md", STRAY_RECORD)
        self.repo.register()
        self.repo.change("good")
        r = self.repo.check("good")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(kinds(r), [])
        r = self.repo.check("specs")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(kinds(r), [])

    # The `records` command lists a store's specs and decision records.
    # @scenario spec-check: records lists a store's specs and records
    def test_records_lists_a_stores_specs_and_records(self) -> None:
        self.repo.store_write("openspec/specs/billing/decisions.md", STRAY_RECORD)
        self.repo.store_write("openspec/specs/area/tax/spec.md", BILLING.replace("billing", "tax"))
        self.repo.register()
        self.repo.change("x")
        r = self.repo.records()
        self.assertEqual(r.returncode, 0, r.stderr)
        listed = [line.split("  (", 1)[0] for line in r.stdout.splitlines()]
        root = self.repo.store / "openspec" / "specs"
        for path in (root / "area" / "tax" / "spec.md", root / "billing" / "decisions.md",
                     root / "billing" / "spec.md"):
            self.assertIn(str(path), listed)
        self.assertNotIn("none", listed)

    def test_records_skips_a_store_record_kept_elsewhere(self) -> None:
        # The store's own spec-check.yaml moves its records; records still
        # looks only at the default path.
        self.repo.store_write("openspec/spec-check.yaml",
                              "decision-records: openspec/decisions/<capability>/decisions.md\n")
        self.repo.store_write("openspec/decisions/billing/decisions.md", STRAY_RECORD)
        self.repo.register()
        self.repo.change("x")
        r = self.repo.records()
        self.assertNotIn("openspec/decisions/", r.stdout)
        self.assertIn(str(self.repo.store / "openspec" / "specs" / "billing" / "spec.md"),
                      r.stdout)

    # @scenario spec-check: A MODIFIED, RENAMED or REMOVED delta for a store's capability fails
    def test_a_modified_renamed_or_removed_delta_is_an_error(self) -> None:
        self.repo.register()
        for delta in (MODIFIED, RENAMED, REMOVED):
            with self.subTest(delta=delta.split("\n", 1)[0]):
                self.repo.billing_change(delta)
                r = self.repo.check("x")
                self.assertEqual(r.returncode, 1, r.stdout + r.stderr)
                (line,) = store_lines(r)
                self.assertIn(": error [store]", line)
                self.assertIn("platform", line)
                self.assertIn("`openspec new change <name> --store platform`", line)

    def test_a_store_error_replaces_the_archive_error_at_its_line(self) -> None:
        # `openspec archive` refuses a MODIFIED delta for a spec the
        # repository lacks. The store error at that requirement says more,
        # so it is the only error there.
        self.repo.register()
        self.repo.billing_change(MODIFIED)
        r = self.repo.check("x")
        self.assertEqual(kinds(r), ["store"], r.stdout)
        self.assertIn("openspec/changes/x/specs/billing/spec.md:3: error [store]", r.stdout)

    def test_a_section_title_with_closing_hashes_is_read(self) -> None:
        # Found by bug-hunter: OpenSpec reads `## REMOVED Requirements ##`
        # as the REMOVED section, but the store check missed it.
        self.repo.register()
        self.repo.billing_change(REMOVED.replace("## REMOVED Requirements",
                                                 "## REMOVED Requirements ##"))
        r = self.repo.check("x")
        (line,) = store_lines(r)
        self.assertIn(": error [store]", line)

    def test_a_removed_bullet_is_an_error(self) -> None:
        # A REMOVED section may name its requirement as a bullet; reading
        # only `### Requirement:` lines would miss it.
        self.repo.register()
        self.repo.billing_change("## REMOVED Requirements\n\n"
                                 "- `### Requirement: Invoices are monthly`\n")
        r = self.repo.check("x")
        (line,) = store_lines(r)
        self.assertIn(": error [store]", line)

    def test_a_fenced_section_is_not_a_delta(self) -> None:
        # A delta section inside a code fence is not one OpenSpec reads, so
        # it gets no store finding.
        self.repo.register()
        fenced = ADDED.replace("#### Scenario:", "```\n## REMOVED Requirements\n\n"
                               "### Requirement: Invoices are monthly\n```\n\n#### Scenario:")
        self.repo.billing_change(fenced)
        r = self.repo.check("x")
        (line,) = store_lines(r)
        self.assertIn(": check [store]", line)

    def test_text_above_the_first_section_is_skipped(self) -> None:
        # A line before the first section belongs to no section and is
        # skipped; the REMOVED section after it still gets its error.
        self.repo.register()
        self.repo.billing_change("# billing changes\n\n" + REMOVED)
        r = self.repo.check("x")
        (line,) = store_lines(r)
        self.assertIn(": error [store]", line)

    def test_another_finding_at_a_refused_line_keeps_the_refusal(self) -> None:
        # Only a store finding replaces a refusal at its line; a
        # no-scenario error at the same requirement leaves the refusal.
        self.repo.change("y", delta="## MODIFIED Requirements\n\n### Requirement: Nowhere\n\n"
                                    "The store SHALL do a thing.\n")
        r = self.repo.check("y")
        self.assertIn("archive", kinds(r), r.stdout)
        self.assertIn("no-scenario", kinds(r), r.stdout)

    # @scenario spec-check: An ADDED delta for a store's capability is a check
    def test_an_added_delta_is_a_check(self) -> None:
        self.repo.register()
        self.repo.billing_change(ADDED)
        r = self.repo.check("x")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        (line,) = store_lines(r)
        self.assertIn(": check [store]", line)
        self.assertIn("platform", line)
        self.assertIn("`openspec new change <name> --store platform`", line)

    def test_a_capability_the_repository_holds_is_not_reported(self) -> None:
        self.repo.store_write("openspec/specs/cap/spec.md", BILLING.replace("billing", "cap"))
        self.repo.register()
        self.repo.change("good")
        r = self.repo.check("good")
        self.assertEqual(store_lines(r), [], r.stdout)

    def test_a_repository_with_no_references_runs_no_store_check(self) -> None:
        self.repo.write("openspec/config.yaml", "schema: spec-driven\n")
        self.repo.billing_change(REMOVED)
        r = self.repo.check("x")
        self.assertEqual(store_lines(r), [], r.stdout)


@unittest.skipUnless(HAS_STORES, NEEDS)
class FoundByBugHunterStoreTests(unittest.TestCase):
    def stacked_on_own_billing(self, *deps: str, delta: str | None = None,
                               dep_delta: str = ADDED, dep_cap: str = "billing"
                               ) -> subprocess.CompletedProcess[str]:
        """Checks `later`, a stacked change on billing, while the store
        platform also holds billing. deps are later's Builds on lines. With
        the other arguments left at their defaults, the dependency
        own-billing (#171) creates billing here and `later` modifies it."""
        stack = Stack(self)
        repo = StoreRepo(self)
        repo.register()
        stack.repo.write("openspec/config.yaml", "schema: spec-driven\nreferences:\n  - platform\n")
        stack.repo.git("add", "-A")
        stack.repo.git("commit", "-q", "-m", "reference platform")
        stack.repo.git("push", "-q", "origin", "main")
        stack.repo.git("fetch", "-q", "origin")
        stack.dependency(171, "own-billing", dep_delta, cap=dep_cap)
        modified = ADDED.split("## ADDED Requirements", 1)[1].replace("is due.", "is due, by email.")
        stack.repo.change("later", proposal=stacked_proposal(*deps),
                          delta=delta or "## MODIFIED Requirements" + modified, cap="billing")
        return stack.repo.check("later", env=dict(stack.env(), HOME=repo.env["HOME"],
                                                  XDG_DATA_HOME=repo.env["XDG_DATA_HOME"],
                                                  XDG_CONFIG_HOME=repo.env["XDG_CONFIG_HOME"]))

    def test_a_stacked_change_on_a_capability_its_dependency_creates_passes(self) -> None:
        # Found by bug-hunter: the store check looked only at main's specs,
        # never at the specs with the dependency applied, so a change that
        # modifies the billing spec its dependency creates was told to move
        # to the store.
        r = self.stacked_on_own_billing("own-billing (acme/widgets#171)")
        self.assertIn("openspec archive (later): passed", r.stdout)
        self.assertEqual(store_lines(r), [], r.stdout + r.stderr)

    def test_a_stacked_change_on_a_capability_only_the_store_holds_is_checked(self) -> None:
        # Mutation testing showed no test of a stacked change that the
        # store check should flag.
        r = self.stacked_on_own_billing("own-billing (acme/widgets#171)", delta=ADDED,
                                        dep_delta=GOOD_DELTA, dep_cap="cap")
        (line,) = store_lines(r)
        self.assertIn(": check [store]", line)
        self.assertIn("platform", line)

    def test_a_stack_that_does_not_build_gets_no_store_check(self) -> None:
        # Found by bug-hunter: with one dependency unreadable, the store
        # check fell back to main's specs and sent the change to the store,
        # though what the dependencies create is unknown.
        r = self.stacked_on_own_billing("own-billing (acme/widgets#171)", "ghost (acme/widgets#999)")
        self.assertIn("error [stack]", r.stdout)
        self.assertEqual(store_lines(r), [], r.stdout + r.stderr)

    # spec-trace matches the tag below to the spec scenario of that exact
    # name; this test covers it with a store whose folder moved.
    # @scenario spec-check: A registered store that OpenSpec cannot use is reported
    def test_a_registered_store_whose_folder_moved_is_not_called_unregistered(self) -> None:
        # Found by bug-hunter: a store registered at a folder that has since
        # moved was reported as not registered, with a register command that
        # OpenSpec refuses because the id is taken.
        repo = StoreRepo(self)
        repo.register()
        repo.store.rename(repo.store.with_name("moved"))
        repo.change("good")
        r = repo.check("good")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        (line,) = store_lines(r)
        self.assertNotIn("not registered", line)
        self.assertNotIn("openspec store register", line)
        self.assertIn("platform", line)
        self.assertIn("registered but not usable", line)
        self.assertIn("skipped it", line)


# An openspec that prints the version in $FAKE_VERSION and, for `doctor`,
# the text in $FAKE_DOCTOR, logging each doctor call to $FAKE_LOG.
FAKE_OPENSPEC = """import os, sys
if "--version" in sys.argv:
    print(os.environ["FAKE_VERSION"])
elif sys.argv[1:2] == ["doctor"]:
    with open(os.environ["FAKE_LOG"], "a") as log:
        log.write("doctor\\n")
    print(os.environ["FAKE_DOCTOR"])
    sys.exit(int(os.environ.get("FAKE_DOCTOR_EXIT", "0")))
else:
    sys.exit(1)
"""


class FakeOpenSpecTests(unittest.TestCase):
    """read_stores with a stand-in openspec on PATH, for outputs the real
    CLI cannot be made to give: a doctor reply with no references, and an
    old version."""

    def setUp(self) -> None:
        self.repo = Repo(self)
        self.repo.write("openspec/config.yaml", "schema: spec-driven\nreferences:\n  - platform\n")
        self.repo.change("good")
        bin_dir = pathlib.Path(tempfile.mkdtemp(prefix="spec-check-bin-")).resolve()
        self.addCleanup(shutil.rmtree, bin_dir, ignore_errors=True)
        exe = bin_dir / "openspec"
        exe.write_text(f"#!{sys.executable}\n" + FAKE_OPENSPEC)
        exe.chmod(0o755)
        self.log = bin_dir / "calls.log"
        self.env = dict(ENV, PATH=f"{bin_dir}{os.pathsep}{ENV['PATH']}", FAKE_LOG=str(self.log))

    def test_doctor_with_no_references_is_a_check(self) -> None:
        # The stand-in reads no requirements, so other checks may fail here.
        r = self.repo.check("good", env=dict(self.env, FAKE_VERSION="2.0.0", FAKE_DOCTOR="{}"))
        (line,) = store_lines(r)
        self.assertIn(": check [store]", line)
        self.assertIn("skipped every store", line)

    # @scenario spec-check: A failed doctor gets one check
    def test_a_failed_doctor_is_a_check(self) -> None:
        # OpenSpec 2.0.0's doctor prints this payload when it fails.
        failed = ('{\n  "root": null,\n  "store": null,\n  "references": [],\n'
                  '  "status": [{"code": "no_root_with_registered_stores",\n'
                  '              "message": "No OpenSpec root found"}]\n}')
        r = self.repo.check("good", env=dict(self.env, FAKE_VERSION="2.0.0", FAKE_DOCTOR=failed,
                                             FAKE_DOCTOR_EXIT="1"))
        (line,) = store_lines(r)
        self.assertIn(": check [store]", line)
        self.assertIn("skipped every store", line)
        self.assertIn("No OpenSpec root found", line)

    def test_an_empty_references_list_runs_no_store_check(self) -> None:
        # config.yaml has a `references:` key that lists nothing, and doctor
        # succeeds with no references: no store, so no finding.
        self.repo.write("openspec/config.yaml", "schema: spec-driven\nreferences: []\n")
        r = self.repo.check("good", env=dict(self.env, FAKE_VERSION="2.0.0",
                                             FAKE_DOCTOR='{"references": []}'))
        self.assertEqual(store_lines(r), [], r.stdout + r.stderr)

    # @scenario spec-check: Without OpenSpec 1.16.1 or later, stores add no finding
    def test_an_old_openspec_runs_no_doctor(self) -> None:
        r = self.repo.check("good", env=dict(self.env, FAKE_VERSION="1.0.0", FAKE_DOCTOR="{}"))
        self.assertEqual(store_lines(r), [], r.stdout + r.stderr)
        self.assertFalse(self.log.exists())


if __name__ == "__main__":
    unittest.main()
