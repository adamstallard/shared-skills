#!/usr/bin/env python3
"""spec-check: the mechanical half of reviewing an OpenSpec change.

    spec_check.py check [<target>...] [--repo DIR] [--ref REF] [--base REF]
                        [--no-validate] [--json]
    spec_check.py sign --read subagent|self|deferred [--amended N] [--open N]
                       [--report <change>=<file>]... [--base REF] [--no-validate]
                       [--json]
    spec_check.py verify-staged "Spec-check: <value>"   (ignores its stdin, where .agents/lib/commit-trailer pipes the commit message; the value binds to the staged tree, not the message)
    spec_check.py verify-commit <sha> <value>
    spec_check.py ci [--event FILE] [--repo DIR]
    spec_check.py setup-ci [--repo DIR] [--sha SHA] [--force]
    spec_check.py records <change> [--repo DIR] [--ref REF] [--base REF] [--json]
    spec_check.py --json-version
    spec_check.py base-specs <change> [--repo DIR]
    spec_check.py evidence [--repo DIR] [--ref REF] [--capability NAME]
                           [--entry TITLE] [--publish]

A target is a change name, a change directory (openspec/changes/<name>), or
`specs` for every spec under openspec/specs. With no target, every open change
is checked. `--ref` reads openspec/ from a git ref instead of the working tree,
so a pull request's branch is checked without checking it out.

A change whose proposal.md has `Builds on: <change> (<owner>/<repo>#<number>)`
lines is checked against a scratch copy of the tree's specs, into which
`openspec archive` has archived each dependency not already archived in the
tree. Its dependencies are the changes its lines name and, in turn, those
named by the lines in the proposal.md of each dependency that the tree has
not archived. When a
dependency's pull request has merged but its change is neither open nor
archived in the tree, an error says which branch to merge into yours to get
it. Each dependency is read from its pull request with gh and git, which
needs the network, and OpenSpec 1.16.1 or later must be on PATH. It is an
error, never skipped, when a dependency, or its pull request's state, cannot
be read, or when it cannot be archived.

When OpenSpec 1.16.1 or later is on PATH, every checked change is also
archived by `openspec archive`: into a scratch copy of the specs made for
it alone, or, for a change with `Builds on:` lines, into the copy above,
on top of its dependencies. When `openspec archive` refuses a change, that
is an error.

Specs and deltas are read only through the OpenSpec CLI, 1.16.1 or later:
`openspec show --json` for their requirements, `openspec validate --strict
--json` for what a delta drops, `openspec archive --json` for whether a
change applies. Without it, every check that needs a requirement is
reported as not run, and a change with `Builds on:` lines gets an error.

check exits 0 with no errors, 1 with errors, 2 when it cannot run. Each
finding has a level, `error` or `check`. A `check`-level finding is a
heuristic for a person or agent to judge, and does not change the exit code.

A hand-back puts a pull request in front of a reviewer: the pull request is
opened or reopened ready for review, marked ready, or has a review requested. A
review round is the commits between two hand-backs. Once per round,
before the hand-back that ends it, a fresh subagent (or the author) reads
each change against every other spec, change and open pull request: the
consistency read. It happens outside this script; sign records it.

sign runs check on the staged tree and, when no error remains, prints the
`Spec-check:` trailer value bound to that tree. `--read` says what the
value records of the consistency read: `subagent` or `self` for a read
done this round, `deferred` for a commit made during the round, before the
round's read. sign searches the branch's git history for the last read
of each change the branch adds or edits, to name the changes that are due
(changed since that read). When no change is due, the value says `no read
due`, whatever `--read` was given. `--amended N` records how many amendments
the read led to, and `--open N` how many open questions are left in
design.md.

A read of a change ends with its mechanism findings. A mechanism is a set of
requirements that serve one purpose, and a mechanism finding names one that
explains 3 or more of the read's findings. With `--read subagent` or `self`,
sign takes each due change's report as `--report <change>=<file>`. When a due
change has no report, it exits 3 and names the change. It refuses (exit 1) a
report line that strays from consistency-read.md's layout. It also refuses a
mechanism finding that lacks a part, names fewer than 3 findings, or names a
finding the report does not hold. With `--read subagent` or `self`, sign also
gives an error, the `name` kind, for a change or record due a read whose name
holds anything but unaccented letters, digits, `-`, `_`, `.` and `/`. A read's
value counts the mechanism findings in its reports as open, as in `3 amended, 1
open (1 mechanism)`. A value that says `read deferred to the round's end` or
`no read due` records no read of its own. It carries the open counts of the
last read of each change the branch adds or edits, added together, as in `no
read due; 1 open (1 mechanism)`. A read that named several of those changes is
counted once. When the total is 0, the value gives no open count.

A program reads what sign and records answer with `--json`. README.md's "JSON
for programs" describes what they print then, and when `--json-version` goes up.

ci is the GitHub workflow's check of a pull request event
($GITHUB_EVENT_PATH). It fails when a change that the pull request adds or
edits is unread: no `Spec-check:` trailer among the commits up to the pull request's head records a
consistency read of it, or the change has been edited since the newest
recorded read. When it fails on an event that hands the pull request to a reviewer,
it makes the pull request a draft, and on review_requested it also
withdraws that request. The header comment of the workflow template,
ci/spec-check.yml, lists each event.

setup-ci writes that workflow into a repository. It pins a commit of
shared-skills' main: the workflow it writes is the template at that
commit, and each run of the workflow downloads spec_check.py at that same
commit, so the workflow's steps match the script. setup-ci takes the newest
commit that changed this file and the newest that changed the template. When
one is in the other's history, the pin is the later of the two.
Otherwise, as when they came from branches merged separately, the pin is
the first commit on main's first-parent line whose history holds both.
setup-ci reads the pin and the template from GitHub, so gh must be
installed and signed in.

verify-staged and verify-commit check a `Spec-check:` value against the
staged tree or a commit. The shared commit library
(.agents/lib/commit-trailer) calls verify-staged before it commits,
passing the whole trailer line; the commit hook calls verify-commit after,
passing the value alone.

Each capability's decision record (its constraints, rejected alternatives
and rationale) is at the path that the `decision-records` key of
openspec/spec-check.yaml gives, a pattern holding `<capability>`, by
default openspec/specs/<capability>/decisions.md. A pull request edits
that record directly; check refuses a decisions.md inside a change. A
record holds Rationale, Constraint and Rejected entries, in the form
SKILL.md's "Decision records" gives. The check command gives each record
format checks, and reports a Rationale entry whose title names no
requirement in force or in an open change. A `check`-level finding named
`rationale` marks a requirement of a change whose text holds more than its
SHALL statement and one *because* sentence. The author should move reasoning
with evidence to a Rationale entry of the decision record, and cut any other
added text.

A `long-requirement` check marks an ADDED or MODIFIED requirement whose
text, scenarios and fenced blocks aside, passes 400 of the 500 characters
`openspec validate --strict` allows. A `long-title` check marks a title past 60 characters that a
change adds, or that it renames a requirement to, since the title counts
toward the 500 characters of each requirement that cites it. With no change
named, check reports both kinds only for the changes the branch edits.

The `evolution` check flags a line that records history instead of what
holds now, in a change's files and among the lines a branch changes in a
record. When a person chooses to keep such a line, the agent lists it in a
committed `.spec-check-kept` file, in the change's folder or beside the record
holding the line; check and sign both stop reporting what it lists. The
file holds one entry per kept line, `<file>: «<line text>» kept (asked):
<reason>`, with `kept (asked):` written as shown, recording that a person
was asked and chose to keep the line (SKILL.md, "Keeping a line the
evolution check flags").

A store is another OpenSpec root, usually another repository, that
openspec/config.yaml lists under `references:`. A person registers where
their copy of each store is with `openspec store register`, and
spec-check reads the store there, at the root `openspec doctor --json`
reports. spec-check lists a store's records for the consistency read, but
never checks their form or evidence.

The records command prints the files a change's consistency read is
given:
- the record of each capability the change touches;
- each record with a Constraint or Rejected entry whose Paths line
  (the files that entry governs) names a file the branch changes;
- every spec, and every record at the default path, of each referenced
  store.

The base-specs command prints the specs that sign applies a change's deltas
to: the staged tree's, with the change's dependencies archived into them. The
output is a JSON object that maps each capability to the text of its spec.
When a dependency cannot be read or archived, or a `Builds on:` line is
wrong, the command prints the `stack` error that check gives for it on
stderr and nothing on stdout, and exits 1.

The evidence command checks each piece of evidence in the decision
records, as the record format separates them: each Evidence line of a
Rationale entry, each semicolon-separated part of a Constraint's Evidence
line, and each Lost because line. It reads two link forms, bare http(s)
URLs and Markdown links [text](target), and follows each: a URL fails when
it answers 404 or 410 or has no hostname, a file link when the tree lacks
its file. Code cited at a commit, by a GitHub URL holding a commit hash or
by a file link right after `at <commit>`, needs a read by a person or a
consistency read when the cited file differs from the file as it is now:
in the checked tree for a file of this repository, or on the other
repository's default branch for its file. Code cited by a GitHub URL
also needs a read when its file is gone today.

Each piece goes in the first group that fits: failed, needs a read, not
checked, holding. A piece is not checked when its links fail in any other
way; when it holds a link in another form; when it links to the
repository's root, to a submodule, or to a file whose name holds a double
quote, a backslash or a control character, or ends in a space; or when it
has no link. The report lists the failed, needs-a-read and not-checked pieces
one by one, and gives only a count of the holding pieces. It also lists each piece that contains a date, for someone to
recheck by hand, since the command reruns nothing. It exits 0 once it has
checked, whatever it found; 1 when `--publish` cannot write the issue; and 2
when it cannot start: a `--ref` that does not resolve, an unknown capability
or entry, or `--publish` with `--capability` or `--entry`.

`--publish` writes the report to the evidence issue: the oldest open issue
in the checked repository opened by the account gh runs as, whose body
starts with `<!-- spec-check:evidence -->`. (GitHub's GraphQL API gives a
bot's login as `name` and its REST API as `name[bot]`, so both count as
one account.) When there is none, it creates the issue. When one exists,
it replaces the issue's body with the new report and comments there on
pieces newly failed or newly needing a read.

Standard library only.
"""

from __future__ import annotations

import argparse
import bisect
import contextlib
import datetime
import difflib
import http.client
import io
import json
import os
import pathlib
import posixpath
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import traceback
import urllib.error
import urllib.parse
import urllib.request
from collections.abc import Callable, Iterable
from typing import Any, Protocol, cast

KEY = "Spec-check"

NORMATIVE = re.compile(r"\b(SHALL|MUST)\b")
WHEN = re.compile(r"(\*\*WHEN\*\*|^\s*[-*]?\s*WHEN\b)", re.M)
THEN = re.compile(r"(\*\*THEN\*\*|^\s*[-*]?\s*THEN\b)", re.M)

# path:line or path:line-line. The lookbehind keeps it from starting inside a
# URL or a longer token.
CITATION = re.compile(
    r"(?<![\w/.@:-])((?:\./)?(?:[\w.-]+/)*[\w-][\w.-]*\.[A-Za-z0-9]{1,8})"
    r":(\d+)(?:[-–](\d+))?(?![\w])"
)
# Names that end like a host are addresses, not files: example.com:443, and the
# first segment of an image such as ghcr.io/acme/web.api:2.
HOST_SUFFIXES = set("""com org net io dev ai app co uk us de eu fr jp cn ru in au ca local
localhost internal lan home arpa edu gov mil int info biz me tv cloud xyz site online
tech""".split())

DUPLICATE_MIN_WORDS = 10


class Fatal(Exception):
    """Cannot run at all: exit 2."""


def git(repo: str, *args: str, check: bool = True, binary: bool = False, stdin: Any = None,
        env: dict[str, str] | None = None) -> subprocess.CompletedProcess[Any]:
    result = subprocess.run(
        # core.quotePath=false: paths are printed as they are, not escaped,
        # so a path with non-ASCII letters matches its own name.
        ["git", "-C", repo, "-c", "log.showSignature=false", "-c", "core.quotePath=false", *args],
        capture_output=True, input=stdin, text=not binary, env=env,
        # A file name that is not UTF-8 comes through raw: kept, never a crash.
        errors=None if binary else "surrogateescape",
    )
    if check and result.returncode != 0:
        err = result.stderr if not binary else result.stderr.decode("utf-8", "replace")
        raise Fatal(f"git {' '.join(args)} failed: {err.strip()}")
    return result


def git_records(repo: str, *args: str, check: bool = True) -> list[str]:
    """What a git command that is given -z prints, split at its NULs. Each
    path is exactly the file's name on disk, whatever characters it holds.
    Without check, a command that fails gives none."""
    out = git(repo, *args, check=check, binary=True)
    return [os.fsdecode(r) for r in out.stdout.split(b"\0") if r] if out.returncode == 0 else []


CONTROL = re.compile("[\x00-\x1f\x7f-\x9f]")


def shown(name: str) -> str:
    """The name of a change or file, for text a person reads: each control
    character in it is an escape, such as \\n. A line break would otherwise
    start a line of its own, which GitHub Actions runs as a command when it
    starts with `::`."""
    return CONTROL.sub(lambda m: m.group().encode("unicode_escape").decode(), name)


def name_escaper(paths: Iterable[str]) -> Callable[[str], str]:
    """A function that replaces, in a text, each file and folder name in
    paths with what `shown` gives for it, and changes nothing else, such as
    a tab in a line the text quotes."""
    names = {part for p in paths for part in p.split("/") if CONTROL.search(part)}
    # Longest first, since one name may hold another.
    ordered = sorted(names, key=len, reverse=True)

    def escape(text: str) -> str:
        for name in ordered:
            text = text.replace(name, shown(name))
        return text
    return escape


# -- reading openspec/ -----------------------------------------------------

def materialize(repo, treeish, dest, allow_empty=False):
    """Writes treeish's openspec/ under dest. With allow_empty, a tree that has
    none gets an empty one: sign must sign a commit that deletes openspec/."""
    refuse_links(openspec_links(repo, treeish))
    has = git(repo, "ls-tree", "--name-only", treeish, "--", "openspec", check=False)
    if allow_empty and has.returncode == 0 and not has.stdout.strip():
        os.makedirs(os.path.join(dest, "openspec"))
        return
    # The peeled tree, not a commit: a commit's archive starts with a pax
    # header, so one with no file in it is a tar that tarfile cannot open.
    out = git(repo, "archive", "--format=tar", f"{treeish}^{{tree}}", "--", "openspec",
              check=False, binary=True)
    if out.returncode != 0:
        raise Fatal(f"cannot read openspec/ from {treeish}: "
                    f"{out.stderr.decode('utf-8', 'replace').strip()}")
    extract(out.stdout, dest, treeish)


def extract(data, dest, treeish):
    """Extracts a tar from git archive under dest."""
    with tarfile.open(fileobj=io.BytesIO(data)) as tar:
        try:
            tar.extractall(dest, filter="data")
        except TypeError:  # Python before 3.12 has no filter argument
            tar.extractall(dest)
        except tarfile.TarError as e:  # such as a link to an absolute path
            raise Fatal(f"cannot extract openspec/ from {treeish}: {e}") from e


FENCE = re.compile(r"(`{3,}|~{3,})")


def normalize_line_endings(content):
    return re.sub(r"\r\n?", "\n", content)

LIST_MARKER = re.compile(r"([-+*]|\d{1,9}[.)])( +)(?=\S)")
QUOTE_MARKER = re.compile(r" {0,3}> ?")


def strip_quotes(line, limit=None):
    """line without its leading blockquote markers, at most limit of them,
    and how many were removed."""
    depth = 0
    while limit is None or depth < limit:
        m = QUOTE_MARKER.match(line)
        if not m:
            break
        line, depth = line[m.end():], depth + 1
    return line, depth


def opens_fence(body):
    """The (character, length) of the fence that the line `body` opens, or
    None. A backtick
    fence's info string may hold no backtick, as in CommonMark."""
    m = FENCE.match(body)
    if not m or (m.group(1)[0] == "`" and "`" in body[m.end():]):
        return None
    return m.group(1)[0], len(m.group(1))


def markdown_lines(text):
    """Each line of a markdown text as (line number, line, in a code fence).
    Fence lines themselves count as inside. Every scan of a proposal or spec
    reads through this, so text quoted in a fence is never taken for a
    header, a section or a citation.

    Lines are split as OpenSpec splits them: at "\n" once line endings are
    normalized, so a line number here is OpenSpec's. str.splitlines() would
    also split at form feeds and Unicode line separators.

    It follows CommonMark as far as fences need:
    - A fence may be indented up to three spaces past the content column of
      the list item it sits in, and may open on the item's own marker line.
    - It closes only with a bare fence of its own character, at least as long.
    - A line indented less than the content column of the fence's list item
      ends that item, and the fence with it.
    - A lazy continuation line keeps its list item open, but a fence line is
      never lazy: it interrupts the paragraph, as in CommonMark.
    - Blockquote markers (`>`) are set aside before any of this. A fence
      records how many blockquote levels it opened in, and only that many
      `>` markers are stripped from its lines, so a `>` prompt in a code
      example stays code."""
    items = []      # content columns of the open list items, outermost first
    # The open fence: (character, length, content column of its list item or
    # 0, blockquote depth).
    fence = None
    prose = False   # whether the line before was paragraph text
    # OpenSpec drops a leading byte-order mark, as a Windows editor writes.
    lines = normalize_line_endings(text).removeprefix("\ufeff").split("\n")
    if lines[-1] == "":
        lines.pop()  # the text ends with a newline, which starts no line
    for n, raw in enumerate(lines, 1):
        line = raw.expandtabs(4)
        if fence is not None:
            line, depth = strip_quotes(line, fence[3])
            body = line.lstrip(" ")
            indent = len(line) - len(body)
            if (body and indent < fence[2]) or depth < fence[3]:
                fence = None  # its list item or blockquote ended, and the fence with it
                line, depth = strip_quotes(raw.expandtabs(4))
                body = line.lstrip(" ")
                indent = len(line) - len(body)
            else:
                m = FENCE.match(body)
                if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= fence[1] \
                        and not body[m.end():].strip() and indent - fence[2] <= 3:
                    fence = None
                yield n, raw, True
                continue
        else:
            line, depth = strip_quotes(line)
            body = line.lstrip(" ")
            indent = len(line) - len(body)
        if not body:
            prose = False
            yield n, raw, False
            continue
        marker = LIST_MARKER.match(body)
        opener = opens_fence(body)
        # A lazy paragraph line stays in its list item. Any other line closes
        # the items it is indented less than.
        if not (prose and not marker and not opener):
            while items and indent < items[-1]:
                items.pop()
        column = items[-1] if items else 0
        if marker and indent - column <= 3:
            spaces = len(marker.group(2))
            content = indent + len(marker.group(1)) + (spaces if spaces <= 4 else 1)
            items.append(content)
            inner = opens_fence(body[marker.end():])
            if inner:  # a fence opened on the item's marker line
                fence = (inner[0], inner[1], content, depth)
                prose = False
                yield n, raw, True
                continue
            prose = True
            yield n, raw, False
            continue
        if opener and 0 <= indent - column <= 3:
            fence = (opener[0], opener[1], column, depth)
            prose = False
            yield n, raw, True
            continue
        prose = True
        yield n, raw, False


class Req:
    def __init__(self, path: str, line: int, name: str, section: str | None):
        self.path, self.line, self.name, self.section = path, line, name, section
        # (line number, text) of each line of its text, as `openspec show`
        # gives it, with a blank entry where the file has blank lines
        # between two of them (make_req).
        self.text: list[tuple[int, str]] = []
        self.scenarios: list[Scenario] = []
        # Set only on a requirement of the base a change is checked against
        # (the tree's specs, plus any dependencies): cap is the capability it
        # belongs to there. dep is the dependency that defined or renamed it,
        # or None for a requirement of the tree's own specs.
        self.cap: str | None = None
        self.dep: Dep | None = None
        # Its name where it was read from, when the base holds it under
        # another name, for example after a later dependency renames it.
        self.own: str | None = None
        # What it says: its text and each scenario's name and text, as
        # `openspec show` reads them, and the fenced lines of its block,
        # which `show` leaves out and the archive writes. Two versions of a
        # requirement are the same when these match.
        self.content: Any = None
        # Its lines as the file writes them, from its header to the next
        # section or requirement header, or None when its header was not
        # found. A delta rebuilt from it keeps what `openspec show` leaves
        # out, as the archive would.
        self.block: list[str] | None = None

    def restated(self, name: str | None = None, cap: str | None = None, dep: Dep | None = None) -> Req:
        """A copy for the base a change is checked against, under a new name
        if one is given. It shares its text and scenario lists with this
        requirement."""
        r = Req(self.path, self.line, name or self.name, None)
        r.text, r.scenarios = self.text, self.scenarios
        r.cap, r.dep, r.own = cap, dep, self.own or self.name
        r.content = self.content
        return r

    def where(self, line: int | None = None) -> str:
        at = f"{self.path}:{line or self.line}" if (line or self.line) else self.path
        return f"{at} in {self.dep.slug}#{self.dep.number}" if self.dep else at

    @property
    def body(self) -> str:
        return "\n".join(t for _, t in self.text)


class Scenario:
    def __init__(self, line: int, name: str):
        self.line, self.name = line, name
        self.lines: list[tuple[int, str]] = []


# -- the OpenSpec CLI ----------------------------------------------------------
#
# spec-check reads specs and deltas only through the OpenSpec CLI's public
# commands:
# `openspec show --json` for the requirements a spec or delta holds,
# `openspec validate --strict --json` for what a delta drops or misfiles,
# and `openspec archive --json` for whether a change applies.
#
# Each release up to 1.16.0 added something spec-check needs:
# - from 1.14.0, `show --json` names requirements and scenarios;
# - from 1.15.0, `validate` reports the text the archive drops;
# - from 1.16.0, a backtick fence's info string may not hold a backtick.
#   openspec_fence_mask reads fences by that rule, so an older CLI would
#   disagree with it about which lines are fenced.
#
# The minimum is 1.16.1. On 1.16.0, `openspec archive` applies a change that
# puts a requirement under an unrecognized `## ... Requirements` section,
# such as `## DEPRECATED Requirements`, and silently drops that requirement.
# spec-check's archive line then reads "passed", and `check --no-validate`
# or `sign --no-validate` lets the change through. The default check still
# catches it, since `validate --strict` fails on the warning 1.16.0 gives.
# From 1.16.1 the archive refuses it (Fission-AI/OpenSpec#2207, in
# https://github.com/Fission-AI/OpenSpec/blob/main/CHANGELOG.md).
#
# With no CLI at OPENSPEC_SINCE or later on PATH, every check that needs a
# requirement is reported as not run.

OPENSPEC_SINCE = (1, 16, 1)
NEEDS_OPENSPEC = "install OpenSpec 1.16.1 or later"
CLI_TIMEOUT = 120
# `openspec show` refuses a change whose proposal.md lacks "Why" or "What
# Changes", so a change's deltas are read beside this one instead of its own.
STUB_PROPOSAL = ("## Why\n\nRead by spec-check for its deltas.\n\n"
                 "## What Changes\n\n- Its deltas.\n")
SHOWN_CHANGE = "spec-check-read"
_versions: dict[str, re.Match[str] | None] = {}   # CLI path -> its version match, or None
_shown = {}      # show's key -> (data, None) or (None, what OpenSpec said)


def openspec_exe() -> str | None:
    """The OpenSpec CLI, or None when it is not on PATH."""
    return shutil.which("openspec")


def openspec_missing() -> str | None:
    """None when the CLI on PATH is OPENSPEC_SINCE or later; otherwise why
    spec-check cannot use it, starting with NEEDS_OPENSPEC. A CLI whose
    version cannot be read is not used."""
    exe = openspec_exe()
    if exe is None:
        return f"{NEEDS_OPENSPEC} (the openspec CLI is not on PATH)"
    if exe not in _versions:
        try:
            r = subprocess.run([exe, "--version"], stdin=subprocess.DEVNULL, capture_output=True,
                               text=True, timeout=CLI_TIMEOUT)
            out = r.stdout
        except (OSError, subprocess.TimeoutExpired):
            out = ""
        _versions[exe] = re.search(r"\b(\d+)\.(\d+)\.(\d+)\b", out)
    m = _versions[exe]
    if m is None:
        return f"{NEEDS_OPENSPEC} (`openspec --version` printed no version)"
    if tuple(map(int, m.groups())) < OPENSPEC_SINCE:
        return f"{NEEDS_OPENSPEC} (this one is {m.group(0)})"
    return None


def not_run():
    """The status of a check that needs the CLI, when it is missing."""
    return f"not run: {openspec_missing()}"


def openspec_json(root, *args):
    """(exit code or None, the JSON object the CLI printed or None, its last
    line of output) for one run of the CLI in root. That line may quote part
    of a change's name, so its control characters are escaped here:
    name_escaper finds only whole names."""
    env = dict(os.environ, OPENSPEC_TELEMETRY="0", DO_NOT_TRACK="1")
    try:
        r = subprocess.run([openspec_exe() or "openspec", *args], cwd=root, stdin=subprocess.DEVNULL,
                           capture_output=True, text=True, timeout=CLI_TIMEOUT, env=env)
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, None, f"`openspec {args[0]}` could not run: {e}"
    try:
        data = json.loads(r.stdout[r.stdout.index("{"):])
    except ValueError:
        data = None
    tail = (r.stderr or r.stdout).strip().splitlines()[-1:] or [f"exit {r.returncode}"]
    return r.returncode, data if isinstance(data, dict) else None, shown(tail[0])


def cli_said(data, tail):
    """The messages of the CLI's JSON status list, or its last line."""
    status = data.get("status") if isinstance(data, dict) else None
    said = [s["message"] for s in status or [] if isinstance(s, dict) and s.get("message")]
    return "; ".join(said) or tail


def show(kind, name, files):
    """`openspec show <name> --json --type <kind>`, over files ({path under
    the root: text}) written into an empty directory, so that nothing else
    is read; for a change, its deltas only. (data, None), or (None, what the
    CLI said). Each reading is kept for the run, by content."""
    key = (kind, name, tuple(sorted(files.items())))
    if key not in _shown:
        with tempfile.TemporaryDirectory(prefix="spec-check-show-") as tmp:
            os.makedirs(os.path.join(tmp, "openspec"))
            for rel, text in files.items():
                full = os.path.join(tmp, rel)
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w", encoding="utf-8") as fh:
                    fh.write(text)
            args = ["show", name, "--json", "--type", kind, "--no-interactive"]
            rc, data, tail = openspec_json(tmp, *(args + ["--deltas-only"] if kind == "change" else args))
        listed = data.get("deltas" if kind == "change" else "requirements") if data else None
        _shown[key] = (data, None) if rc == 0 and isinstance(listed, list) else (None, cli_said(data, tail))
    return _shown[key]


# -- finding lines -----------------------------------------------------------
#
# `openspec show --json` gives no line numbers. A finding's line is found by
# searching the file's text for the names the CLI gives: a plain, tolerant
# text search with no header grammar of its own. A wrong guess only misplaces a finding, and a
# name it cannot find gives line 0, so the finding names the file only.


def key(text):
    """text as the search compares it: case, backticks, #s and runs of
    space ignored."""
    return " ".join(re.sub(r"[`#]", " ", text).lower().split())


def after_label(raw, label):
    """What follows the first `label` in raw, ignoring case, or None."""
    at = raw.lower().find(label)
    return None if at < 0 else raw[at + len(label):]


# OpenSpec's own test for a requirement header. Only requirement_above and
# Lines.block use it: what the archive keeps of a stray heading turns on it.
REQUIREMENT_HEADER = re.compile(r"^###\s*Requirement:\s*\S", re.I)


class Lines:
    """The lines of one file, searched for what `openspec show` names. The
    searches skip lines in code fences; block() keeps them."""

    def __init__(self, text):
        every = list(markdown_lines(text))
        self.lines = [(n, raw) for n, raw, fenced in every if not fenced]
        self.every = every
        self.used = set()

    def header(self, name, side=None):
        """The line naming requirement name after "Requirement:", not
        already given to an earlier name, or 0. With side "FROM" or "TO", only a line holding that
        word; otherwise only a line holding neither. A line starting with
        "###" wins over any other, such as an indented example of one, and
        then a line naming it exactly over one naming it as key() does, so
        two names OpenSpec tells apart keep their own lines."""
        want, found = key(name), []
        for n, raw in self.lines:
            rest = after_label(raw, "requirement:")
            if rest is None or n in self.used or key(rest) != want:
                continue
            head = raw.lower()[:raw.lower().find("requirement:")]
            sides = [w for w in ("from:", "to:") if w in head]
            if sides != ([side.lower() + ":"] if side else []):
                continue
            exact = re.sub(r"[ \t]+#+[ \t]*$", "", rest).strip() == name.strip()
            found.append((not raw.startswith("###"), not exact, n))
        if not found:
            return 0
        n = min(found)[2]
        self.used.add(n)
        return n

    def block_end(self, start):
        """The first line after line start that starts with "## " or "### "
        (a section, or the next requirement), or one past the last line."""
        return next((n for n, raw in self.lines if n > start and raw.startswith(("## ", "### "))),
                    self.lines[-1][0] + 1 if self.lines else start + 1)

    def after(self, start, want, end, scenario=False):
        """The first line after line start, and before line end, whose text
        is want; for a scenario, a "####" line naming it, with or without
        "Scenario:". 0 if none."""
        for n, raw in self.lines:
            if n <= start or n >= end:
                continue
            if not scenario:
                if raw.strip() == want.strip():
                    return n
            elif raw.startswith("####"):
                title = raw.lstrip("#")
                title = after_label(title, "scenario:") if "scenario:" in title.lower() else title
                if key(title) == key(want):
                    return n
        return 0

    def requirement_above(self, line):
        """Whether a requirement header, as OpenSpec matches one, is above
        line within its section, which a "## " line starts; None when line
        is 0 and nothing can be said."""
        if not line:
            return None
        for n, raw in reversed(self.lines):
            if n >= line:
                continue
            if SECTION_START.match(raw):
                return False
            if REQUIREMENT_HEADER.match(raw):
                return True
        return False

    def block(self, start):
        """The lines from line start, a requirement header, up to the next
        "## " line or requirement header outside a fence, as the file
        writes them, each as (line, in a code fence); None when line start
        is not a requirement header."""
        if not any(n == start and REQUIREMENT_HEADER.match(raw) for n, raw in self.lines):
            return None
        out = []
        for n, raw, fenced in self.every:
            if n < start:
                continue
            if n > start and not fenced and (SECTION_START.match(raw) or REQUIREMENT_HEADER.match(raw)):
                break
            out.append((raw, fenced))
        while out and not out[-1][0].strip():
            out.pop()
        return out


def make_req(rel, lines, data, section):
    """A Req for one requirement of `openspec show`'s JSON, its lines found
    in lines. Every search stays between its header and the next "## " or
    "### " line, so a line of another requirement is not taken for one of
    this one."""
    name = str(data.get("name") or "")
    r = Req(rel, lines.header(name), name, section)
    text = str(data.get("text") or "")
    end = lines.block_end(r.line) if r.line else 0
    at = prev = r.line
    for t in text.split("\n") if text else []:
        n = lines.after(at, t, end)
        if n:
            if r.text and n > prev + 1:
                r.text.append((n - 1, ""))  # the file has a paragraph break here
            at = prev = n
        r.text.append((n or at, t))
    scenarios = [s for s in data.get("scenarios") or [] if isinstance(s, dict)]
    last = r.line  # each scenario is searched for after the one before it
    for s in scenarios:
        sname = str(s.get("name") or "")
        found = lines.after(last, sname, end, scenario=True)
        last = found or last
        sc = Scenario(found or r.line, sname)
        sc.lines = str(s.get("rawText") or "").split("\n")
        r.scenarios.append(sc)
    # `openspec show` leaves fenced code out, and `openspec archive` writes
    # it, so the fenced lines of the block it writes are part of what it says.
    block = lines.block(r.line) if r.line else None
    r.block = [raw for raw, _ in block] if block is not None else None
    fences = tuple(raw.rstrip() for raw, fenced in block or [] if fenced)
    r.content = (text, tuple((str(s.get("name") or ""), str(s.get("rawText") or "")) for s in scenarios),
                 fences)
    return r


def read_spec(rel, text, cap):
    """([Req], None) for a main spec as `openspec show` reads it, or ([],
    what the CLI said when it cannot read it)."""
    data, err = show("spec", cap, {f"openspec/specs/{cap}/spec.md": text})
    if err:
        return [], err
    lines = Lines(text)
    reqs = [make_req(rel, lines, d, None) for d in data["requirements"] if isinstance(d, dict)]
    for r in reqs:
        r.cap = cap
    return reqs, None


ARCHIVE_ORDER = {"RENAMED": 0, "REMOVED": 1, "MODIFIED": 2, "ADDED": 3}


def read_deltas(files, dep=None):
    """({capability: [Item]}, None) for one change's delta specs (files:
    {capability: (rel path, text)}) as `openspec show` reads them, each
    capability's items in the order `openspec archive` applies them:
    renames, removals, modifications, additions. (None, what the CLI said)
    when it cannot read them."""
    if not files:
        return {}, None
    data, err = show("change", SHOWN_CHANGE, {
        **{f"openspec/changes/{SHOWN_CHANGE}/specs/{cap}/spec.md": text
           for cap, (_, text) in files.items()},
        f"openspec/changes/{SHOWN_CHANGE}/proposal.md": STUB_PROPOSAL})
    if err:
        return None, err
    lines = {cap: Lines(text) for cap, (_, text) in files.items()}
    out = {cap: [] for cap in files}
    for d in data["deltas"]:
        if not isinstance(d, dict):
            continue
        cap, kind = d.get("spec"), str(d.get("operation") or "").upper()
        if cap not in files or kind not in ARCHIVE_ORDER:
            continue
        if kind == "RENAMED":
            ren = d.get("rename") if isinstance(d.get("rename"), dict) else {}
            old, new = str(ren.get("from") or ""), str(ren.get("to") or "")
            out[cap].append(Item(dep, cap, kind, old, new, line=lines[cap].header(old, "FROM")))
            continue
        data_req = d.get("requirement") if isinstance(d.get("requirement"), dict) else {}
        if kind == "REMOVED":
            name = str(data_req.get("name") or "")
            out[cap].append(Item(dep, cap, kind, name, line=lines[cap].header(name)))
            continue
        r = make_req(files[cap][0], lines[cap], data_req, kind)
        out[cap].append(Item(dep, cap, kind, r.name, req=r, line=r.line))
    for items in out.values():
        items.sort(key=lambda i: ARCHIVE_ORDER[i.kind])
    return out, None


def retired_names(cap, text):
    """Names of the requirements one delta spec for cap removes or renames
    away from, as `openspec show` reads it."""
    items, err = read_deltas({cap: ("", text)})
    return set() if err else {i.name for i in items[cap] if i.kind in ("REMOVED", "RENAMED")}


def delta_rel(rel):
    """The capability of a change's delta spec, as `openspec archive` finds
    one: openspec/changes/<change>/specs/<capability>/spec.md, where the
    capability may be nested, such as area/cap; never a sibling such as
    v2-spec.md; otherwise None."""
    parts = rel.split("/")
    if len(parts) >= 6 and parts[:2] == ["openspec", "changes"] and parts[2] != "archive" \
            and parts[3] == "specs" and parts[-1] == "spec.md":
        return "/".join(parts[4:-1])
    return None


def spec_cap(rel):
    """The capability of a main spec, openspec/specs/<capability>/spec.md,
    which may be nested, such as area/cap; otherwise None."""
    parts = rel.split("/")
    if len(parts) >= 4 and parts[:2] == ["openspec", "specs"] and parts[-1] == "spec.md":
        return "/".join(parts[2:-1])
    return None


class Corpus:
    """Everything under openspec/ at one root: main specs and open changes,
    their requirements read with `openspec show` when the CLI is usable."""

    def __init__(self, root, requirements=True):
        # requirements: whether to read requirements with `openspec show`;
        # without, every spec and change has none and only texts are read.
        self.root = root
        base = os.path.join(root, "openspec")
        refuse_links(openspec_links(root))
        if not os.path.isdir(base):
            raise Fatal(f"no openspec/ directory in {root}")
        self.missing = openspec_missing() if requirements else NEEDS_OPENSPEC
        # Where each capability's main decision record is, as
        # openspec/spec-check.yaml says, and what is wrong with that file.
        self.template, self.config_findings = read_config(root)
        self.records: dict[str, str] = {}  # main record rel path -> text
        for dirpath, dirnames, filenames in os.walk(base):
            rel_dir = os.path.relpath(dirpath, root).replace(os.sep, "/")
            if rel_dir == "openspec":
                dirnames[:] = [d for d in dirnames if d != "changes"]
            dirnames.sort()
            for f in sorted(filenames):
                rel = f"{rel_dir}/{f}"
                if record_cap(self.template, rel) is None or not os.path.isfile(os.path.join(dirpath, f)):
                    continue  # not a record, or not a regular file, such as a FIFO
                with open(os.path.join(dirpath, f), encoding="utf-8", errors="replace") as fh:
                    self.records[rel] = fh.read()
        self.specs: dict[str, list[Req]] = {}  # rel path -> [Req]
        self.changes: dict[str, dict[str, list[Req]]] = {}  # change name -> {rel path -> [Req]}
        self.items: dict[str, dict[str, list[Item]]] = {}  # change name -> {capability -> [Item]}
        self.texts: dict[str, str] = {}  # rel path -> text, every markdown file read
        self.unread: dict[str, str] = {}  # rel path, or a change's name -> the error `openspec show` gave, for each it could not read
        specs_dir = os.path.join(base, "specs")
        for name in sorted(os.listdir(specs_dir)) if os.path.isdir(specs_dir) else []:
            for rel in self._markdown(os.path.join("openspec", "specs", name)):
                cap = spec_cap(rel)
                if cap is None:
                    continue
                reqs, err = read_spec(rel, self.texts[rel], cap) if not self.missing else ([], None)
                self.specs[rel] = reqs
                if err:
                    self.unread[rel] = err
        changes_dir = os.path.join(base, "changes")
        for name in sorted(os.listdir(changes_dir)) if os.path.isdir(changes_dir) else []:
            if name == "archive" or not os.path.isdir(os.path.join(changes_dir, name)):
                continue
            rels = {}
            for rel in self._markdown(os.path.join("openspec", "changes", name)):
                cap = delta_rel(rel)
                if cap is not None:
                    rels[cap] = rel
            items, err = read_deltas({cap: (rel, self.texts[rel]) for cap, rel in rels.items()}) \
                if not self.missing else ({cap: [] for cap in rels}, None)
            if err:
                self.unread[name] = err
                items = {cap: [] for cap in rels}
            self.items[name] = items
            self.changes[name] = {rel: [i.req for i in items[cap] if i.req is not None]
                                  for cap, rel in rels.items()}
        # Every path whose names a finding may hold: the files read and the
        # changes' folders. load_dep and add_hints add the files they read
        # from other pull requests. The report escapes these names.
        self.paths = [*self.texts, *self.records, *self.changes]

    def _markdown(self, rel_dir):
        found = []
        for dirpath, dirnames, filenames in os.walk(os.path.join(self.root, rel_dir)):
            dirnames.sort()
            for f in sorted(filenames):
                if f.endswith(".md"):
                    full = os.path.join(dirpath, f)
                    rel = os.path.relpath(full, self.root).replace(os.sep, "/")
                    if not os.path.isfile(full):
                        continue  # such as a FIFO, which open would wait on
                    with open(full, encoding="utf-8", errors="replace") as fh:
                        self.texts[rel] = fh.read()
                    found.append(rel)
        return found

    def files_of(self, change: str) -> list[str]:
        prefix = f"openspec/changes/{change}/"
        return [p for p in self.texts if p.startswith(prefix)]

    def retired(self, change, cap):
        """Names change's delta for cap removes or renames away from."""
        return {i.name for i in self.items.get(change, {}).get(cap, [])
                if i.kind in ("REMOVED", "RENAMED")}

    def all_reqs(self, base=None, skip=()):
        """Every requirement: those in the list base (by default, the specs
        under openspec/specs), then those of every open change not named in
        skip."""
        if base is None:
            base = [r for reqs in self.specs.values() for r in reqs]
        yield from base
        for name, files in self.changes.items():
            if name not in skip:
                for reqs in files.values():
                    yield from reqs


# -- findings ----------------------------------------------------------------

class Finding:
    def __init__(self, path: str, line: int, severity: str, kind: str, message: str):
        self.path, self.line, self.severity = path, line, severity
        self.kind, self.message = kind, message
        # Set on a duplicate finding in a change: (the change's name,
        # [(capability, name)] of each requirement under openspec/specs that
        # the duplicate matched). add_hints looks for an open pull request
        # that retires one of them.
        self.retirable = None
        # Set on an evolution finding: the flagged line, stripped, which a
        # kept entry quotes.
        self.quote: str | None = None
        # Set on a kept entry that matches an evolution error but lacks
        # `(asked)`: the text sign prints in its refusal, for the agent to
        # pass to whoever started it, who asks a person.
        self.handback: str | None = None

    def text(self) -> str:
        where = f"{self.path}:{self.line}" if self.line else self.path
        return f"{where}: {self.severity} [{self.kind}] {self.message}"

    def as_dict(self) -> dict[str, str | int]:
        return {"path": self.path, "line": self.line, "severity": self.severity,
                "kind": self.kind, "message": self.message}


def stray_advice(cap, title, known, section=None, above=True):
    """What to write instead of a stray `### <title>` heading in a delta
    for cap, which OpenSpec's validator reports and ignores. known: the
    (capability, name) pairs of the specs the change is checked against, or
    None when they could not be read; with them the advice says which delta
    section the rule goes in. section: the delta section it is in. above:
    whether a requirement is above it in that section (Lines.
    requirement_above), or None when that is not known."""
    # OpenSpec's note quotes the heading with any closing #s, which are not
    # part of its name.
    title = re.sub(r"[ \t]+#+[ \t]*$", "", title).strip()
    head = f'"### Requirement: {title}"'
    added = (f"write it as {head}" if section == "ADDED" and above is False
             else f'move it to "## ADDED Requirements" as {head}')
    modified = (f"restate it as {head}" if section == "MODIFIED" and above is False
                else f'restate it as {head} under "## MODIFIED Requirements"')
    if known is None:
        where = (f"{modified} if the specs already have \"{title}\", "
                 f"or {added} if they do not")
    else:
        # A MODIFIED block names a requirement the specs have, and an ADDED
        # one a requirement they lack; the archive refuses either otherwise.
        where = modified if (cap, title) in known else added
    if above:
        why = ("`openspec archive` keeps it inside the requirement above it, so a later change to "
               "that requirement replaces or removes it. ")
    elif above is False:
        why = "No requirement is above it in its section, so `openspec archive` drops it. "
    else:
        why = ""
    return f"{why}To keep it as a rule, {where}; otherwise make it plain text"


def check_scenarios(reqs, out):
    for r in reqs:
        if NORMATIVE.search(r.body) and not r.scenarios:
            out.append(Finding(r.path, r.line, "error", "no-scenario",
                               f'requirement "{r.name}" states a SHALL or MUST and has no scenario'))
        for s in r.scenarios:
            body = "\n".join(s.lines)
            missing = [w for w, rx in (("WHEN", WHEN), ("THEN", THEN)) if not rx.search(body)]
            if missing:
                out.append(Finding(r.path, s.line, "error", "scenario-incomplete",
                                   f'scenario "{s.name}" has no {" or ".join(missing)}'))


SECTION_START = re.compile(r"^##\s")
RENAMED_SECTION = re.compile(r"^##\s+RENAMED\s+Requirements\s*$", re.I)
LEVEL3 = re.compile(r"^###(?!#)\s*(.*?)\s*$")
RENAMED_FROM = re.compile(r"^\s*[-*+]?\s*FROM:\s*`?###\s*Requirement:\s*(.+?)`?\s*$")
RENAMED_TO = re.compile(r"^\s*[-*+]?\s*TO:\s*`?###\s*Requirement:\s*(.+?)`?\s*$")


def check_renamed_blocks(rel, text, out):
    """A line scan, not a reading of the delta. Under "## RENAMED
    Requirements" OpenSpec reads only FROM and TO lines, so `openspec
    archive` drops a requirement written out there, and neither `openspec
    show` nor `openspec validate` says so.
    Each `### ` heading in that section with anything under it but FROM and
    TO lines is an error."""
    inside, head, under = False, None, False

    def flush():
        if head and under:
            n, title = head
            out.append(Finding(rel, n, "error", "renamed-block",
                               f'"### {title}" is written out under "## RENAMED Requirements", where '
                               "OpenSpec reads only FROM and TO lines, so `openspec archive` drops "
                               "what is under it. To change a requirement's text, restate it under "
                               '"## MODIFIED Requirements" with its new name'))

    for n, raw, fenced in markdown_lines(text):
        if not fenced and SECTION_START.match(raw):
            flush()
            inside, head = bool(RENAMED_SECTION.match(raw)), None
            continue
        if not inside:
            continue
        m = None if fenced else LEVEL3.match(raw)
        if m:
            flush()
            head, under = (n, m.group(1)), False
        elif head and raw.strip() and (fenced or not (RENAMED_FROM.match(raw) or RENAMED_TO.match(raw))):
            under = True
    flush()


def units(req):
    """The requirement's sentences and list items, with their lines."""
    paras, cur, start = [], [], 0
    for n, t in req.text:
        stripped = t.strip()
        item = re.match(r"^([-*]|\d+[.)])\s+", stripped)
        if not stripped or item:  # a blank line or a list item ends a paragraph
            if cur:
                paras.append((start, " ".join(cur)))
            cur = []
            if not stripped:
                continue
            stripped = stripped[item.end():]
        if not cur:
            start = n
        cur.append(stripped)
    if cur:
        paras.append((start, " ".join(cur)))
    for line, para in paras:
        for sentence in re.split(r"(?<=[.;!?])\s+(?=[A-Z`*(\"])", para):
            yield line, sentence


def normalize(sentence):
    s = re.sub(r"[*_]", "", sentence.lower())
    return re.sub(r"\s+", " ", s).strip(" .;")


def retires(corpus, a, b):
    """Whether one of a and b is a requirement of the base (the specs, plus
    any dependencies) that the change holding the other removes or renames.
    The removal must be in that change's delta file for the base
    requirement's capability; the restated rule may sit in any capability.
    Such a pair is not reported as a duplicate, because the change replaces
    the base requirement. A removal by a change that is not a declared
    dependency does not count. A declared dependency's removal needs no
    test here: the requirement is already gone from the base (class
    Stack)."""
    for spec, delta in ((a, b), (b, a)):
        parts = delta.path.split("/")
        if spec.cap is None or delta.cap is not None or parts[1:2] != ["changes"]:
            continue
        if spec.name in corpus.retired(parts[2], spec.cap):
            return True
    return False


def capability(r):
    """The capability r belongs to: the one it was read under in the base,
    or for a requirement of a change, the directory of its delta spec."""
    if r.cap is not None:
        return r.cap
    return delta_rel(r.path)


def restates(a, b):
    """Whether one of a and b is a MODIFIED requirement restating the other:
    the same name, as OpenSpec matches names, in the same capability. Only
    such a pair may share sentences. An ADDED requirement, or one in another
    capability, that repeats a rule under the same name is a duplicate."""
    cap = capability(a)
    return (a.name == b.name and "MODIFIED" in (a.section, b.section)
            and cap is not None and cap == capability(b))


def check_duplicates(targets, corpus, out, base=None, skip=()):
    """base and skip are as Corpus.all_reqs takes them. A stacked change is
    checked against the specs plus its dependencies, so its dependencies'
    own changes are left out of the open changes: they are part of base
    already."""
    index = {}
    for r in corpus.all_reqs(base, skip):
        for line, sentence in units(r):
            key = normalize(sentence)
            if len(key.split()) >= DUPLICATE_MIN_WORDS:
                index.setdefault(key, []).append((r, line))
    target_ids = {id(r) for r in targets}
    for key, places in index.items():
        if len(places) < 2:
            continue
        for r, line in places:
            if id(r) not in target_ids:
                continue
            others = [(o, ol) for o, ol in places
                      if o is not r and not restates(r, o)
                      and not retires(corpus, r, o)]
            if others:
                o, ol = others[0]
                more = f" and {len(others) - 1} more" if len(others) > 1 else ""
                f = Finding(r.path, line, "error", "duplicate",
                            f'this rule is also stated in "{o.name}" at {o.where(ol)}{more}; '
                            "state it once and refer to it")
                parts = r.path.split("/")
                if r.cap is None and parts[1:2] == ["changes"]:
                    f.retirable = (parts[2], [(o.cap, o.name) for o, _ in others
                                              if o.cap is not None and o.dep is None])
                out.append(f)


SUBMODULE = "submodule"  # a path inside a submodule: unreadable, not missing


def count_lines(data):
    return data.count(b"\n") + (1 if data and not data.endswith(b"\n") else 0)


def tree_line_count(repo, treeish, path, hops=0):
    """Lines in path in a git tree, following symlinks as the file system
    would. None when there is no such file, and SUBMODULE when the path runs
    into a submodule, whose files the parent repository does not hold. `git show <tree>:<path>` alone
    reads a symlink as its target's name and cannot pass through a linked
    directory."""
    parts = path.split("/")
    for i in range(1, len(parts) + 1):
        prefix = "/".join(parts[:i])
        # -z: names unquoted, so one with spaces or non-ASCII still matches
        out = git(repo, "ls-tree", "-z", treeish, "--", prefix, check=False)
        entry = out.stdout.split("\0", 1)[0]
        if out.returncode != 0 or not entry.endswith("\t" + prefix):
            return None
        mode = entry.split(" ", 1)[0]
        if mode == "160000" and i < len(parts):
            return SUBMODULE  # git keeps no copy of a submodule's files
        if mode == "120000":  # a symlink
            target = git(repo, "show", f"{treeish}:{prefix}", check=False).stdout
            joined = posixpath.normpath(posixpath.join(
                posixpath.dirname(prefix), target, *parts[i:]))
            if hops >= 8 or target.startswith("/") or joined.startswith(".."):
                return None
            return tree_line_count(repo, treeish, joined, hops + 1)
    out = git(repo, "show", f"{treeish}:{path}", check=False, binary=True)
    return count_lines(out.stdout) if out.returncode == 0 else None


class Base:
    """Files on the change's base branch, read through git."""

    def __init__(self, repo, ref, change=None):
        # change: the tree the change is read from, as a git tree-ish, or
        # None for the working tree.
        self.repo, self.ref, self.change = repo, ref, change
        self._names = None
        self._lines = {}
        self.ok = git(repo, "rev-parse", "-q", "--verify", f"{ref}^{{commit}}",
                      check=False).returncode == 0

    def names(self):
        if self._names is None:
            self._names = git_records(self.repo, "ls-tree", "-r", "-z", "--name-only", self.ref)
        return self._names

    def change_line_count(self, path):
        """Lines in the change's own copy of path, or None if it has none."""
        if self.change is None:
            full = os.path.join(self.repo, path)
            if not os.path.isfile(full):
                return None
            with open(full, "rb") as fh:
                data = fh.read()
        else:
            return tree_line_count(self.repo, self.change, path)
        return count_lines(data)

    def change_names(self):
        if self.change is None:
            return git_records(self.repo, "ls-files", "-z", "--cached", "--others",
                               "--exclude-standard")
        return git_records(self.repo, "ls-tree", "-r", "-z", "--name-only", self.change)

    def line_count(self, path):
        if path not in self._lines:
            self._lines[path] = tree_line_count(self.repo, self.ref, path)
        return self._lines[path]

    def merge_base_text(self, path):
        """path's text at the merge base of the base ref and the head commit
        (merge_head; the function merge_base finds the merge base). None
        when path is not there, or when there is no head commit yet (HEAD
        on a branch with no commit), since then every line is new.
        NO_MERGE_BASE when the head commit exists but git finds no merge
        base with the base ref. A base ref that does not resolve never gets
        here: check_main_records skips the diff when base.ok is false."""
        head = merge_head(self.repo, self.change)
        if head is None:
            return None
        mb = merge_base(self.repo, self.ref, self.change)
        if mb is None:
            return NO_MERGE_BASE
        return show_text(self.repo, mb, path)


# What Base.merge_base_text returns when the base ref and the head commit
# share no commit, as in a shallow clone. Which lines the branch changed is
# then unknown, so check_record_diff skips the record with a note. None means
# the merge base lacks the file, so every line is new and each is read;
# folding the two together would flag lines the branch never changed.
NO_MERGE_BASE = object()


def merge_head(repo: str, ref: str | None = None) -> str | None:
    """The head commit, the one the change is read from: ref when it names a
    commit, else HEAD. HEAD covers the working tree (ref None), and the tree
    id sign passes as ref, which names no commit. None when HEAD has no
    commit yet."""
    for head in ([ref] if ref is not None else []) + ["HEAD"]:
        if git(repo, "rev-parse", "-q", "--verify", f"{head}^{{commit}}",
               check=False).returncode == 0:
            return head
    return None


def merge_base(repo: str, base_ref: str, ref: str | None = None) -> str | None:
    """The merge base of base_ref and merge_head. None when there is none,
    or when there is no head commit."""
    head = merge_head(repo, ref)
    if head is None:
        return None
    out = git(repo, "merge-base", base_ref, head, check=False)
    if out.returncode != 0 or not out.stdout.strip():
        return None
    return out.stdout.split()[0]


def check_citations(paths, corpus, base, out):
    """Each `path:line` in the files, checked against the base and the change.

    The one rule: a citation is an error only when it has a `/` and its line is
    in neither the base nor the change's own copy. That is the only case the
    script can be sure of. Every other finding, such as a bare name that
    matches no file or several, is a check.
    """
    for path in paths:
        for n, raw, fenced in markdown_lines(corpus.texts[path]):
            if fenced:  # quoted output, such as a stack trace, cites nothing
                continue
            for m in CITATION.finditer(raw):
                finding = judge_citation(m, base)
                if finding:
                    out.append(Finding(path, n, finding[0], "citation", f"{m.group(0)}: {finding[1]}"))


def judge_citation(m, base):
    """(severity, message) for one citation, or None when it holds."""
    cited, first, last = m.group(1), int(m.group(2)), m.group(3)
    cited = cited[2:] if cited.startswith("./") else cited
    line = int(last) if last else first
    ext = cited.rsplit(".", 1)[-1].lower()
    head = cited.split("/", 1)[0]
    if not ext[:1].isalpha() or ext in HOST_SUFFIXES and "/" not in cited:
        return None  # an address or a version, such as 0.0.0.0:8080
    if "/" in cited and re.match(r"^[a-z0-9-]+(\.[a-z0-9-]+)+$", head) and \
            head.rsplit(".", 1)[-1] in HOST_SUFFIXES:
        return None  # an image, such as ghcr.io/acme/web.api:2
    if not base.ok:
        # No base to read, as in a repository with no commits yet.
        return "check", f"not checked; {base.ref} does not resolve"

    def holds(count):
        return isinstance(count, int) and 1 <= first and line <= count

    if "/" in cited:
        on_base, own = base.line_count(cited), base.change_line_count(cited)
        if holds(on_base) or (on_base == SUBMODULE and holds(own)):
            return None
        if SUBMODULE in (on_base, own):
            return "check", f"{cited} is inside a submodule, which this check cannot read"
        if holds(own):
            what = "adds" if on_base is None else "extends"
            return "check", f"{cited} is not like this on {base.ref}; this change {what} it"
        if on_base is None and own is None:
            return "error", f"{cited} does not exist on {base.ref} or in this change"
        if on_base is None:
            return "error", f"{cited} does not exist on {base.ref}, and has {own} lines in this change"
        extra = f", and {own} in this change" if own is not None and own != on_base else ""
        return "error", f"{cited} has {on_base} lines on {base.ref}{extra}"

    # A bare name: every file whose name, without its directory, is the cited
    # name, on the base or in the change.
    named = sorted({p for p in base.names() + base.change_names()
                    if p.rsplit("/", 1)[-1] == cited})
    if not named:
        return "check", f"no file named {cited} on {base.ref} or in this change"
    if len(named) > 1:
        return "check", f"{len(named)} files are named {cited}; cite it by its path"
    found = named[0]
    if holds(base.line_count(found)) or holds(base.change_line_count(found)):
        return None
    return "check", f"{found}, the one file named {cited}, has no line {line}"


# -- document-evolution text -----------------------------------------------------

# A change states what is true now; git and pull request comments hold how
# it got there. Each entry is
# (name, pattern, what the phrase does, veto). A veto is matched against the
# text left of the hit and suppresses it, as the vetoes in the prose skill's
# scripts/comment_scan.py do for code comments. EVOLUTION_DETERMINER is the
# one veto: a determiner
# directly before the hit, as in `a previously rejected rule` (behaviour);
# in `the rule previously said` (history) nothing vetoes it. Behaviour text
# uses `supersedes`, `reversible` and `no longer` freely, so a verb in
# EVOLUTION_PATTERNS fires only beside a decision ("amends decision 4"), a person, a date, or a
# word naming the document's own drafts or rounds ("an earlier draft", "this
# push"). Three kinds of hit need no such word: `amendment`, `amended
# by/on/in`, and the bare adverbs `previously` and `originally`. Behaviour
# text in the real changes these patterns were tuned on did not use the
# first two; the adverbs are
# held back by the veto and by EVOLUTION_PARTICIPLE.

EVOLUTION_DETERMINER = re.compile(
    r"(?:\b(?:a|an|the|any|all|some|its|their|every|each|no|one)|'s|’s)[\s-]+$", re.I)
# A veto reads only this many characters left of the hit. Reading the whole
# text left of each hit took quadratic time on a long line with many hits.
EVOLUTION_LOOKBACK = 80
# Headings often capitalise every word ("#### Scenario: Claim confirmed"),
# so a capitalised word before a decision verb there is rarely a name. The
# person-decided pattern does not fire up to the end of this match.
EVOLUTION_HEADING = re.compile(r"[ \t]*#+[^:]*:?\s*")
# A past participle right after `previously` is almost always adjectival in a
# spec ("a candidate previously rejected is not proposed again").
EVOLUTION_PARTICIPLE = re.compile(r"\s+\w+(?:ed|en|wn)\b", re.I)
# The person-decided pattern takes any capitalised word before a decision
# verb as a name ("Adam decided"), unless the word is listed here. Names
# cannot be listed, since the check runs in any repository. The common words
# that can stand before such a verb without naming anyone can be: pronouns,
# determiners, conjunctions, prepositions and adverbs ("Also ruled out by
# scenarios"). A word left off still draws an error.
# Don't treat every capitalised word ending in -ly as an adverb instead of
# listing adverbs: that would skip names such as "Anatoly". A missed credit
# passes silently, while a person can keep a false error in the change's
# kept file (apply_kept).
# Each entry goes into the pattern unescaped, as a regex fragment.
EVOLUTION_NOT_NAMES = (
    # pronouns
    "I", "It", "He", "She", "They", "We", "You", "Me", "Him", "Us", "Them",
    "Who", "Whom", "Whoever", "Which", "What", "Whatever", "Nobody", "Somebody",
    "Someone", "Everyone", "Everybody", "Anyone", "Anybody", "Everything",
    "Something", "Nothing", "Anything", "Itself", "Themselves", "Others",
    # determiners and quantifiers ("An?" matches "A" and "An")
    "The", "An?", "This", "That", "These", "Those", "Its", "Their", "His", "Her",
    "Our", "My", "Your", "Each", "Every", "Both", "All", "None", "One", "Any",
    "Some", "No", "Neither", "Either", "Few", "Many", "Most", "Several", "Such",
    "Other", "Another", "Whose",
    # conjunctions, prepositions and question words
    "And", "But", "Or", "Nor", "Yet", "So", "If", "Unless", "Because", "Although",
    "Though", "As", "Since", "When", "Whenever", "Where", "While", "After",
    "Before", "Until", "Once", "Than", "Whether", "Why", "How",
    # adverbs
    "Also", "Then", "Later", "Earlier", "Still", "Never", "Only", "Just", "Even",
    "Again", "Instead", "Therefore", "Now", "Here", "There", "Already", "Soon",
    "First", "Next", "Last", "Often", "Always", "Sometimes", "Rarely", "Seldom",
    "Early", "Ever", "Together", "Otherwise", "Likewise", "Meanwhile", "Moreover",
    "Furthermore", "However", "Nevertheless", "Nonetheless", "Indeed", "Perhaps",
    "Maybe", "Rather", "Quite", "Almost", "Not", "Today", "Thereby", "Thus", "Hence",
    # common adverbs in -ly
    "Finally", "Eventually", "Initially", "Recently", "Currently", "Usually",
    "Normally", "Typically", "Generally", "Additionally", "Similarly",
    "Alternatively", "Consequently", "Accordingly", "Subsequently", "Ultimately",
    "Newly", "Fully", "Mostly", "Simply", "Merely", "Properly", "Partly",
    "Clearly", "Explicitly", "Implicitly", "Automatically",
)
_DATE = r"\d{4}-\d{2}-\d{2}"
_RULING = r"(?:decisions?|rulings?)"
_EARLIER = r"(?:(?:the|an?|its|this|that|their|#\d+['’]s|\w+['’]s)\s+)?" \
           r"(?:(?:earlier|previous|prior|original|first|old|later|last)\s+)?"
_RULED = (r"(?i:decided|approved|ruled|agreed|amended|reversed|narrowed|widened|"
          r"loosened|tightened|overruled|settled|chose|chosen|recorded)")

EVOLUTION_PATTERNS = [
    ("amended",
     re.compile(r"\b(?:amend(?:s|ed|ing)?|revers(?:es|ed|ing)|supersed(?:es|ed|ing)|"
                r"replac(?:es|ed|ing)|narrow(?:s|ed|ing)|widen(?:s|ed|ing)|"
                r"overrul(?:es|ed|ing)|revis(?:es|ed|ing)|withdr(?:aws|ew|awn)|"
                r"retract(?:s|ed|ing)?)\s+(?:by\s+|on\s+|in\s+)?" + _EARLIER + _RULING + r"\b"
                r"|\bamended\s+(?:by|on|in)\b|\bamendments?\b", re.I),
     "records how a decision was amended", None),
    ("attribution",
     re.compile(r"\(\s*@?[A-Z][\w.-]*,\s*(?:" + _DATE + r"|$)" +
                r"|\b" + _RULED + r"\s+by\s+@?[A-Z][a-z]\w*\b"
                r"|\b" + _RULED + r"\b[^.;]{0,40}?\bon\s+" + _DATE +
                r"|\b(?i:" + _RULING + r")\s+[\d, ]+(?:(?:and|to)\s+\d+\s+)?on\s+" + _DATE +
                r"|\b(?i:recorded)\s+(?:on\s+)?" + _DATE),
     "credits a decision to a person or a date", None),
    ("person-decided",
     re.compile(r"(?<![\w@])@?(?!(?:" + "|".join(EVOLUTION_NOT_NAMES) + r")\b)"
                r"[A-Z][a-z]+\s+(?:decided|ruled|approved|agreed|chose|confirmed|accepted|adopted|"
                r"narrowed|widened|amended|reversed|overruled|settled)\b"),
     "credits a decision to a person", EVOLUTION_DETERMINER),
    ("previously",
     re.compile(r"\b(?:previously|originally|formerly|hitherto)\b", re.I),
     "narrates an earlier state of the document", EVOLUTION_DETERMINER),
    ("earlier-draft",
     re.compile(r"\b(?:earlier|previous|prior|older|original|first|former)\s+"
                r"(?:drafts?|wording|phrasing)\b"
                r"|\b(?:earlier|previous|prior|older|original|first|former|last|next)\s+"
                r"(?:versions?|revisions?)\s+of\s+(?:this|the)\s+(?:change|spec|proposal|design|"
                r"document|requirement|rule|decision|section)\b"
                r"|\b(?:this|the\s+next|the\s+previous|the\s+last|a\s+later|an\s+earlier)\s+"
                r"revision\b"
                r"|\b(?:change|proposal|spec|design)['’]s\s+(?:next|previous|last|first)\s+"
                r"revision\b", re.I),
     "refers to another draft of the document", None),
    ("was-changed",
     re.compile(r"\b(?:the|this|that)\s+(?:decision|requirement|rule|scenario|section|wording|"
                r"text|entry|proposal|design|spec)\s+(?:was|were|has\s+been|had\s+been)\s+"
                r"(?:changed|amended|reversed|narrowed|widened|reworded|rewritten|revised|"
                r"dropped|tightened|loosened|relaxed)\b"
                r"|\b(?:it|this)\s+(?:was|has\s+been|had\s+been)\s+(?:amended|reworded|"
                r"rewritten|revised)\b", re.I),
     "narrates a change to the document", None),
    ("review-round",
     re.compile(r"\bthis\s+(?:push|round|review\s+round)\b"
                r"|\bsince\s+(?:the\s+(?:last|previous|first)\s+)?review\b"
                r"|\b(?:after|in|during|since)\s+(?:the\s+)?(?:first|second|third|last|"
                r"previous|latest|earlier)\s+(?:review|round)\b"
                r"|\b(?:first|second|third|fourth|fifth|last|latest|later|next|previous|earlier)"
                r"\s+(?:(?:to|and)\s+\w+\s+)?(?:consistency\s+reads?|review\s+rounds?)\b", re.I),
     "dates the text against a review round a later reader cannot see", None),
]

# Text quoted in backticks or double quotes is an example, not the document
# speaking: a spec about a checker quotes the phrases it checks for.
# Code spans are paired by a scan in evolution_mask, not by one regex. A
# regex such as (`+).*?\1 can start at the second backtick of a ``` run and
# pair it with a lone backtick later, and it backtracks in cubic time on a
# long run with no closer.
EVOLUTION_BACKTICKS = re.compile(r"`+")
EVOLUTION_QUOTED = re.compile(r"\"[^\"\n]*\"|“[^”\n]*”")
# Masked text keeps its width, so positions hold, but is neither a space nor
# a word: a veto or a pattern never reads across it as if the quoted words
# were gone ("The `claim` previously held" keeps "The" away from the hit).
EVOLUTION_MASK = "\u2063"
EVOLUTION_QUOTE_MAX = 160


def evolution_mask(line: str) -> str:
    r"""line with its code spans and double-quoted text masked. As in
    CommonMark, a run of backticks opens a code span only when a later run
    of exactly its length closes it, and a run with no closer is literal
    text. Outside a span, a backslash makes the one backtick after it
    literal. For example, in \```x`` the first backtick is escaped, so the
    run of two after it opens a span, and the final run of two closes it.
    Inside a span a backslash is plain text, so a closer is never escaped.

    Each line is masked on its own. A code span wrapped across two lines is
    therefore read as prose, and can give a false error on the second
    line."""
    runs = [(m.start(), m.end()) for m in EVOLUTION_BACKTICKS.finditer(line)]
    by_length: dict[int, list[int]] = {}
    for i, (start, end) in enumerate(runs):
        by_length.setdefault(end - start, []).append(i)
    chars = list(line)
    i = 0
    while i < len(runs):
        start, end = runs[i]
        slashes = 0
        while start - slashes > 0 and line[start - slashes - 1] == "\\":
            slashes += 1
        if slashes % 2:
            start += 1  # the escaped backtick is literal
        later = by_length.get(end - start, [])
        k = bisect.bisect_right(later, i)
        if start == end or k == len(later):
            i += 1
            continue
        j = later[k]
        chars[start:runs[j][1]] = EVOLUTION_MASK * (runs[j][1] - start)
        i = j + 1
    masked = "".join(chars)
    return EVOLUTION_QUOTED.sub(lambda m: EVOLUTION_MASK * len(m.group(0)), masked)


# The patterns that credit a decision to a person or a date. The evolution check
# skips them on a decision record a branch edits:
# its Evidence names products, standards and dated runs, and attribution in a
# record is the consistency read's item 17.
EVOLUTION_CREDITS = frozenset({"attribution", "person-decided"})


def evolution_match(line: str, skip: frozenset[str] = frozenset()) -> tuple[int, int, str] | None:
    """(start, end, what it does) of the first pattern not in skip that
    fires on one line of prose, quotes already masked, or None."""
    heading = EVOLUTION_HEADING.match(line) if line.lstrip().startswith("#") else None
    for name, pattern, why, veto in EVOLUTION_PATTERNS:
        if name in skip:
            continue
        for m in pattern.finditer(line):
            before = line[max(0, m.start() - EVOLUTION_LOOKBACK):m.start()]
            if veto is not None and veto.search(before):
                continue
            if name == "person-decided" and heading and m.start() <= heading.end():
                continue
            if m.group(0).lower() == "previously" and EVOLUTION_PARTICIPLE.match(line, m.end()):
                continue
            return m.start(), m.end(), why
    return None


def evolution_hits(text: str, skip: frozenset[str] = frozenset()) -> list[tuple[int, str, str, str]]:
    """(line number, phrase, what it does, line) for each line of the
    markdown text that records how the document changed, outside code fences
    and quotes. One hit per line: the first pattern that fires."""
    hits: list[tuple[int, str, str, str]] = []
    for n, raw, fenced in markdown_lines(text):
        if fenced:
            continue
        # The mask keeps positions, so the phrase is read from the line as
        # written, quotes included.
        hit = evolution_match(evolution_mask(raw), skip)
        if hit:
            hits.append((n, raw[hit[0]:hit[1]].strip(), hit[2], raw.strip()))
    return hits


def check_evolution(paths: list[str], corpus: Corpus, out: list[Finding]) -> None:
    """An error on each line of the change's files that records how the
    document got to its shape rather than what is true now. A person can
    keep a false one through the change's kept file (apply_kept). A change's
    own decision record is read for history wording only, not for credits."""
    for path in paths:
        text: str = corpus.texts[path]
        for n, phrase, why, line in evolution_hits(text):
            quote = line if len(line) <= EVOLUTION_QUOTE_MAX \
                else line[:EVOLUTION_QUOTE_MAX - 1] + "…"
            f = Finding(path, n, "error", "evolution",
                        f'"{phrase}" {why}; state what holds now and leave the history '
                        f'to git: {quote}')
            f.quote = line
            out.append(f)


# -- kept evolution errors ---------------------------------------------------------

# A kept file, committed in a change's folder or beside a decision record,
# holds the evolution errors a person chose to keep. Each entry quotes the flagged line's text rather than its
# number, so it survives edits elsewhere in the file and lapses only when the
# line itself changes. The quote ends at the first `» kept`, so a line whose
# text holds `» kept:` or `» kept (asked):` cannot be quoted.
KEPT_FILE = ".spec-check-kept"
KEPT_ENTRY = re.compile(r"^(?P<file>[^«]+?): «(?P<text>.+?)» kept(?P<asked> \(asked\))?:"
                        r"(?P<reason>.*)$")
KEPT_FORM = "`<file>: «<line text>» kept (asked): <reason>`"


def kept_text(text: str) -> str:
    """text with each run of whitespace made one space and the ends stripped:
    an entry matches a line whatever its spacing."""
    return " ".join(text.split())


def apply_kept(change: str, corpus: Corpus, own: list[Finding]) -> list[str]:
    """The change's kept file, read against own, the change's findings
    (apply_kept_in)."""
    return apply_kept_in(f"openspec/changes/{change}/", corpus, own)


def present_lines(corpus: Corpus, rel: str) -> set[str]:
    """The lines of the decision record at rel, each through kept_text;
    none when corpus holds no record there."""
    text = corpus.records.get(rel)
    if text is None:
        return set()
    return {kept_text(line) for line in
            normalize_line_endings(text.removeprefix("\ufeff")).split("\n")}


def record_kept(rel: str) -> str:
    """The kept file of the decision record at rel: beside it."""
    return rel.rpartition("/")[0] + "/" + KEPT_FILE


def apply_kept_in(prefix: str, corpus: Corpus, own: list[Finding],
                  read_all: bool = True) -> list[str]:
    """Read the kept file in the folder prefix (a change's folder, or the
    folder holding a decision record), if it has one, against own, the
    findings for files under that folder; an entry names its file relative
    to the folder. Each entry clears every evolution error in its file whose line
    text equals its quote, after whitespace is normalised (kept_text); the
    cleared findings leave own. These add a `kept` finding and clear
    nothing:
    - an unreadable file, or an entry that is malformed, gives no reason or
      repeats an earlier entry: an error;
    - an entry that matches no evolution error, with or without `(asked)`:
      a check asking for its removal;
    - an entry that matches but lacks `(asked)`: an error carrying the
      text sign prints in its refusal (Finding.handback).
    Returns one report line per cleared finding,
    `<path>:<line>: kept (asked) [evolution] <reason>`, which check and
    sign print and count. `(asked)` is the agent's statement that a person
    approved the entry; nothing here can check it.

    read_all is False for a decision record, whose lines the evolution
    check reads only where the branch changes them: an entry whose line
    is still in its file, unchanged, matches no error and is not stale."""
    rel = prefix + KEPT_FILE
    full = os.path.join(corpus.root, *rel.split("/"))
    if not os.path.lexists(full):
        return []
    try:
        with open(full, encoding="utf-8") as f:
            # Split as markdown_lines splits a spec: at "\n" only, after a
            # leading byte-order mark is dropped. str.splitlines() would also
            # split at a form feed or a Unicode line separator, cutting an
            # entry that quotes a line holding one; a kept byte-order mark
            # would become part of the first entry's file name.
            lines = normalize_line_endings(f.read()).removeprefix("\ufeff").split("\n")
    except (OSError, UnicodeDecodeError) as e:
        own.append(Finding(rel, 0, "error", "kept", f"cannot read the kept file: {e}"))
        return []
    errors: dict[tuple[str, str], list[Finding]] = {}
    for f in own:
        if f.severity == "error" and f.kind == "evolution" and f.quote is not None:
            errors.setdefault((f.path[len(prefix):], kept_text(f.quote)), []).append(f)
    seen: dict[tuple[str, str], int] = {}
    cleared: list[tuple[Finding, str]] = []
    for n, raw in enumerate(lines, 1):
        if not raw.strip():
            continue
        m = KEPT_ENTRY.match(raw.strip())
        if not m:
            own.append(Finding(rel, n, "error", "kept", f"the entry is not {KEPT_FORM}"))
            continue
        name, text = m.group("file").strip(), kept_text(m.group("text"))
        key = (name, text)
        reason = m.group("reason").strip()
        matched = errors.get(key, [])
        if key in seen:
            own.append(Finding(rel, n, "error", "kept",
                               f"the entry quotes the same line of {name} as line {seen[key]}"))
            continue
        seen[key] = n
        if not reason:
            own.append(Finding(rel, n, "error", "kept", "the entry gives no reason"))
        elif not matched and not read_all and text in present_lines(corpus, prefix + name):
            continue
        elif not matched:
            # Checked before `(asked)`: an entry that keeps nothing is not
            # handed to a person to approve.
            own.append(Finding(rel, n, "check", "kept",
                               f"«{text}» matches no evolution error in {name}: the line "
                               f"changed or is gone, so remove the entry"))
        elif not m.group("asked"):
            f = Finding(rel, n, "error", "kept",
                        "the entry has no `(asked)`, so no person approved keeping the line")
            f.handback = "\n".join([f"{rel}:{n}: {name}: «{text}»"] +
                                   [f"    {e.path}:{e.line}: {e.message}" for e in matched] +
                                   [f"    reason: {reason}"])
            own.append(f)
        else:
            cleared += [(e, reason) for e in matched]
    gone = {id(e) for e, _ in cleared}
    own[:] = [f for f in own if id(f) not in gone]
    return [f"{e.path}:{e.line}: kept (asked) [evolution] {reason}"
            for e, reason in sorted(cleared, key=lambda c: (c[0].path, c[0].line))]


# -- decision records -------------------------------------------------------------

# A decision record, one per capability, holds only what a test can't
# express: the evidence for why a rule exists, or why an alternative lost.
# OpenSpec reads none of
# it: `validate`, `list`, `show` and `archive` all ignore a decision record
# wherever the configured location puts it, and they ignore a decisions.md
# in a change too (OpenSpecIgnoresDecisionRecordsTests pins that). So spec-check checks a record's form, gives the consistency read
# the records a change must agree with, and reads a branch's edits to a
# record as it reads a change. A change holds no record of its own: a pull
# request edits the main record directly.

CONFIG_FILE = "openspec/spec-check.yaml"
RECORDS_KEY = "decision-records"
CAPABILITY_SLOT = "<capability>"
DEFAULT_RECORD = f"openspec/specs/{CAPABILITY_SLOT}/decisions.md"
# The file name of a decision record inside a change's specs/<capability>/
# folder, which check refuses: a pull request edits the main record instead.
CHANGE_RECORD = "decisions.md"
CONFIG_LINE = re.compile(r"^(?P<key>[A-Za-z][\w-]*)[ \t]*:(?:[ \t]+(?P<value>.*?))?[ \t]*$")


def parse_config(text):
    """(record template, [(line, severity, message)]) from the text of
    openspec/spec-check.yaml. The file is a small subset of YAML: one
    `key: value` per line, `#` comments and blank lines. A template that is
    missing or unusable falls back to DEFAULT_RECORD, with an error for an
    unusable one."""
    template, problems, seen = DEFAULT_RECORD, [], set()
    for n, raw in enumerate(normalize_line_endings(text).removeprefix("\ufeff").split("\n"), 1):
        line = raw.rstrip()
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        m = CONFIG_LINE.match(line)
        if not m:
            problems.append((n, "error", f"not a `key: value` line spec-check reads: {line.strip()}"))
            continue
        key, value = m.group("key"), (m.group("value") or "")
        # A comment after the value, outside quotes.
        if value[:1] in ("'", '"'):
            close = value.find(value[0], 1)
            rest = value[close + 1:].strip() if close > 0 else "x"
            if close < 0 or (rest and not rest.startswith("#")):
                problems.append((n, "error", f"the value of {key} is not one quoted string"))
                continue
            value = value[1:close]
        else:
            value = re.sub(r"[ \t]+#.*$", "", value).strip()
        if key != RECORDS_KEY:
            problems.append((n, "error", f"spec-check reads no key {key!r}; delete this line "
                                         f"(the only key is {RECORDS_KEY})"))
            continue
        if key in seen:
            problems.append((n, "error", f"{key} is set twice"))
            continue
        seen.add(key)
        why = template_problem(value)
        if why:
            problems.append((n, "error", f"{key}: {why}; using {DEFAULT_RECORD}"))
        else:
            template = value
    return template, problems


def template_problem(value):
    """Why a decision-record template cannot be used, or None."""
    if not value:
        return "no path given"
    if value.count(CAPABILITY_SLOT) != 1:
        return f"the path must hold {CAPABILITY_SLOT} once: {value}"
    parts = value.split("/")
    if "\\" in value or value.startswith("/") or any(p in ("", ".", "..") for p in parts):
        return f"not a plain path relative to the repository: {value}"
    # Compared ignoring case, since a filesystem that ignores case (macOS's
    # default) treats Spec.md as spec.md and Changes/ as changes/.
    if parts[0] != "openspec" or len(parts) < 2 or parts[1].casefold() == "changes":
        return f"the path must be under openspec/, and not under openspec/changes/: {value}"
    if not value.endswith(".md") or parts[-1].casefold() == "spec.md":
        return f"the path must name a .md file other than spec.md: {value}"
    head, tail = value.split(CAPABILITY_SLOT)
    if not head.endswith("/") or not tail.startswith("/"):
        return (f"{CAPABILITY_SLOT} must be a folder of its own, with a fixed file name after it, "
                f"such as openspec/decisions/{CAPABILITY_SLOT}/decisions.md: {value}")
    return None


def read_config(root):
    """(record template, [Finding]) from the root's openspec/spec-check.yaml.
    No file means the default."""
    full = os.path.join(root, *CONFIG_FILE.split("/"))
    if not os.path.lexists(full):
        return DEFAULT_RECORD, []
    try:
        if os.path.islink(full) or not os.path.isfile(full):
            raise OSError("not a plain file")
        with open(full, encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError) as e:
        return DEFAULT_RECORD, [Finding(CONFIG_FILE, 0, "error", "config",
                                        f"cannot read it ({e}); using {DEFAULT_RECORD}")]
    template, problems = parse_config(text)
    return template, [Finding(CONFIG_FILE, n, sev, "config", msg) for n, sev, msg in problems]


def record_path(template, cap):
    return template.replace(CAPABILITY_SLOT, cap)


def record_cap(template, rel):
    """The capability whose main record rel is under template, or None."""
    head, tail = template.split(CAPABILITY_SLOT)
    # A change's files are never main records, though a template such as
    # openspec/<capability>/decisions.md would otherwise match one.
    if rel.casefold().startswith("openspec/changes/"):
        return None
    if rel.startswith(head) and rel.endswith(tail) and len(rel) > len(head) + len(tail):
        cap = rel[len(head):len(rel) - len(tail)]
        if all(p not in ("", ".", "..") for p in cap.split("/")):
            return cap
    return None


RECORD_TITLE = re.compile(r"^#[ \t]+(?P<cap>.+?):[ \t]+constraints, rejected alternatives and rationale[ \t]*$",
                          re.I)
RECORD_SECTIONS = {"constraints": "Constraint", "rejected": "Rejected", "rationale": "Rationale"}
SECTION_OF = {"Constraint": "Constraints", "Rejected": "Rejected", "Rationale": "Rationale"}
RECORD_SECTION = re.compile(r"^##[ \t]+(?P<name>.*?)[ \t]*$")
RECORD_ENTRY = re.compile(r"^[-*][ \t]+\*\*(?P<kind>Constraint|Rejected|Rationale):[ \t]*(?P<title>.+?)\*\*[ \t]*$")
RECORD_PART = re.compile(r"^[ \t]+(?P<label>[A-Z][a-z]*(?: [a-z]+)?):(?:[ \t]+(?P<value>.*?))?[ \t]*$")
RECORD_PARTS = {
    "Constraint": ("Because", "Evidence", "Holds while", "Paths"),
    "Rejected": ("Facing", "Lost because", "Instead", "Paths"),
    # A Rationale entry's reasoning is the lines after its bold line, with
    # no label; one or more Evidence lines follow it.
    "Rationale": ("Evidence",),
}
# Parts that end with a link: a URL, a markdown link, an issue or pull
# request (#12, owner/repo#12) or a commit.
LINKED_PARTS = ("Evidence", "Lost because")
LINK = re.compile(r"https?://\S+|\[[^\]\n]*\]\([^)\n]*\)|(?<![\w&])(?:[\w.-]+/[\w.-]+)?#\d+\b"
                  r"|\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7,40}\b")
ONE_SENTENCE_PARTS = ("Because", "Lost because")
PATH_GLOB = re.compile(r"[*?\[]")


class RecordEntry:
    def __init__(self, line, kind, title, section):
        self.line, self.kind, self.title, self.section = line, kind, title, section
        self.parts = {}     # label -> [line, value]
        self.lines = []     # the entry's lines as the file writes them
        self.reasoning = ""  # a Rationale entry's reasoning
        self.evidence = []  # a Rationale entry's Evidence lines, as [line, value]

    @property
    def key(self):
        return (self.kind, entry_title(self.title))

    def paths(self):
        return [p for p in (split_paths(self.parts["Paths"][1]) if "Paths" in self.parts else [])]


def entry_title(title):
    """The requirement title an entry's bold title names, as entries and
    requirements are matched:
    the title as written, less the entry's closing period, with surrounding
    space trimmed as `openspec archive` trims a requirement's name. A
    requirement whose title ends in a period is written with two."""
    title = title.strip(JS_SPACE)
    return (title[:-1] if title.endswith(".") else title).strip(JS_SPACE)


def loose_key(title):
    """A title with case, spacing, backticks and a closing period ignored,
    used only to suggest the exact title on a miss; nothing matches by it."""
    return " ".join(title.replace("`", "").split()).rstrip(".").casefold()


def as_written(name):
    """The bold title an entry for a requirement named name is written with:
    the name, with a second period when it ends in one (entry_title)."""
    return name + "." if name.endswith(".") else name


def did_you_mean(title, names):
    """ '; did you mean "<name>"?' when exactly one of names matches title
    loosely, else '', with the name as an entry writes it. Called only for
    a title not among names."""
    near = sorted({n for n in names if loose_key(n) == loose_key(title)})
    return f'; did you mean "{as_written(near[0])}"?' if len(near) == 1 else ""


def split_paths(value):
    return [p.strip().strip("`").strip() for p in value.split(",") if p.strip().strip("`").strip()]


class Record:
    """A decision record as spec-check reads it: its title's capability, its
    entries in order, and every way it departs from the form."""

    def __init__(self):
        self.cap = None
        self.title_line = 0
        self.title_raw = None
        self.entries = []   # RecordEntry, in file order
        self.problems = []  # (line, message): each an error


def parse_record(text):
    """A Record from a record's text."""
    rec = Record()
    section, entry, part, seen_sections, after_blank = None, None, None, set(), False
    for n, raw, fenced in markdown_lines(text):
        if not raw.strip():
            part, after_blank = None, True
            continue
        blank_before, after_blank = after_blank, False
        if fenced:
            rec.problems.append((n, "a code fence is not part of a decision record"))
            continue
        if rec.title_line == 0:
            m = RECORD_TITLE.match(raw)
            rec.title_line = n
            if m:
                rec.cap = m.group("cap").strip().strip("`")
                rec.title_raw = raw.rstrip()
            else:
                rec.problems.append((n, "the first line must be "
                                        "`# <capability>: constraints, rejected alternatives and rationale`"))
            if m or raw.startswith("# "):
                continue
        m = RECORD_SECTION.match(raw)
        if m:
            name = m.group("name").casefold()
            entry = part = None
            if name not in RECORD_SECTIONS:
                rec.problems.append((n, f"a decision record has no section {raw.strip()!r}; "
                                        "its sections are `## Constraints`, `## Rejected`, "
                                        "`## Rationale`"))
                section = "?"
                continue
            if name in seen_sections:
                rec.problems.append((n, f"`{raw.strip()}` appears twice"))
            seen_sections.add(name)
            section = name
            continue
        m = RECORD_ENTRY.match(raw)
        if m:
            part = None
            kind, title = m.group("kind"), m.group("title").strip(JS_SPACE)
            entry = RecordEntry(n, kind, title, section)
            entry.lines.append(raw.rstrip())
            if section is None:
                rec.problems.append((n, "an entry above `## Constraints`, `## Rejected` or "
                                        "`## Rationale`"))
            elif section != "?" and RECORD_SECTIONS[section] != kind:
                rec.problems.append((n, f"a {kind} entry under `## {section.title()}`; "
                                        f"it goes under `## {SECTION_OF[kind]}`"))
            if not entry_title(title):
                rec.problems.append((n, "the entry names nothing after its label"))
            rec.entries.append(entry)
            if kind == "Rationale":
                part = "reasoning"
            continue
        m = RECORD_PART.match(raw)
        if m and entry is not None and entry.kind == "Rationale" and part == "reasoning" \
                and m.group("label") != "Evidence":
            m = None  # a reasoning line that starts with a word and a colon
        if entry is not None and m and m.group("label") in RECORD_PARTS["Constraint"] + \
                RECORD_PARTS["Rejected"]:
            label = m.group("label")
            entry.lines.append(raw.rstrip())
            if label not in RECORD_PARTS[entry.kind]:
                rec.problems.append((n, f"a {entry.kind} entry has no part {label!r}; its parts "
                                        f"are " + ", ".join(RECORD_PARTS[entry.kind])))
            elif entry.kind == "Rationale":
                entry.evidence.append([n, m.group("value") or ""])
            elif label in entry.parts:
                rec.problems.append((n, f"{label} appears twice in this entry"))
            else:
                entry.parts[label] = [n, m.group("value") or ""]
            part = label
            continue
        if entry is not None and part == "reasoning" and raw[:1] in (" ", "\t"):
            entry.lines.append(raw.rstrip())
            entry.reasoning = (entry.reasoning + " " + raw.strip()).strip()
            continue
        if entry is not None and part is not None and raw[:1] in (" ", "\t"):
            entry.lines.append(raw.rstrip())  # a part's value, wrapped
            if entry.kind == "Rationale" and part == "Evidence" and entry.evidence:
                entry.evidence[-1][1] = (entry.evidence[-1][1] + " " + raw.strip()).strip()
            elif part in entry.parts:
                entry.parts[part][1] = (entry.parts[part][1] + " " + raw.strip()).strip()
            continue
        indented = entry is not None and raw[:1] in (" ", "\t")
        rec.problems.append((n, "not part of an entry: a decision record holds only its title, "
                                "its sections and their entries" +
                                ("; a blank line ends the text before it, so this line belongs "
                                 "to nothing" if indented and blank_before else "")))
    if rec.title_line == 0:
        rec.problems.append((0, "the record is empty"))
    for e in rec.entries:
        if e.kind == "Rationale":
            if not e.reasoning:
                rec.problems.append((e.line, "the Rationale entry has no reasoning: write it on "
                                             "the lines after its bold line"))
            if not e.evidence:
                rec.problems.append((e.line, "the Rationale entry has no Evidence: add an Evidence "
                                             "line linking a failure, a measurement or an outside "
                                             "fact"))
            for n, value in e.evidence:
                if not value.strip():
                    rec.problems.append((n, "Evidence: is empty"))
            continue
        for label in RECORD_PARTS[e.kind]:
            if label not in e.parts:
                rec.problems.append((e.line, f"the {e.kind} entry has no {label}: line"))
            elif not e.parts[label][1].strip():
                rec.problems.append((e.parts[label][0], f"{label}: is empty"))
    seen = {}
    for e in rec.entries:
        if e.key in seen:
            rec.problems.append((e.line, f"the same {e.kind} entry as line {seen[e.key]}"))
        else:
            seen[e.key] = e.line
    return rec


def path_matches(pattern, path):
    """Whether a Paths item names path: the file itself, a directory above
    it, or a glob that matches it (`*` within a name, `**` across names)."""
    pattern = pattern.strip("/") if not PATH_GLOB.search(pattern) else pattern.rstrip("/")
    if not PATH_GLOB.search(pattern):
        return path == pattern or path.startswith(pattern + "/")
    rx = ""
    i = 0
    while i < len(pattern):
        if pattern.startswith("**/", i):
            rx, i = rx + "(?:.*/)?", i + 3
        elif pattern.startswith("**", i):
            rx, i = rx + ".*", i + 2
        elif pattern[i] == "*":
            rx, i = rx + "[^/]*", i + 1
        elif pattern[i] == "?":
            rx, i = rx + "[^/]", i + 1
        else:
            rx, i = rx + re.escape(pattern[i]), i + 1
    rx += "(?:/.*)?"  # a glob naming directories names what is under them
    # DOTALL: a file's name may hold a line break.
    return re.fullmatch(rx, path, re.DOTALL) is not None


def sentence_count(text):
    return len(sentences(text))


SENTENCE_END = re.compile(r"(?<=[.!?])[\"'’”)\]*_]*\s+(?=[A-Z0-9`*\"“(\[_])")
ABBREVIATION = re.compile(r"(?:\b(?:e\.g|i\.e|etc|vs|cf|approx|incl|resp|Fig|No))\.$", re.I)


def sentences(text):
    """The sentences of a run of text, split after `.`, `!` or `?` before a
    capital, a digit or opening markup; never after an abbreviation such as
    `e.g.`."""
    out = []
    for piece in SENTENCE_END.split(" ".join(text.split())):
        if out and ABBREVIATION.search(out[-1]):
            out[-1] += " " + piece
        elif piece:
            out.append(piece)
    return out


def unlinked(rec):
    """[(line, message)] for each Evidence or Lost because in rec that links
    nothing. These are checks, not errors: the script can tell only whether
    the text holds something shaped like a link, not whether the link backs
    the claim."""
    out = []
    for e in rec.entries:
        linked = [(label, e.parts[label]) for label in LINKED_PARTS if label in e.parts] + \
            [("Evidence", ev) for ev in e.evidence]
        for label, (n, value) in linked:
            if value.strip() and not LINK.search(value):
                out.append((n, f"{label}: links nothing; end it with a link to the "
                               "failure, measurement or outside fact (a URL, #<issue>, a "
                               "commit or a markdown link to a file)"))
    return out


def check_record(rel, text, base, out, cap=None, requirements=None, gone=None, pending=False):
    """Format checks on one main record. requirements: the titles a
    Rationale entry may name, or None when they cannot be told. gone: {title:
    why} of the requirements an open change removes or renames away, which
    no entry may name. pending: an open change touches the capability, so a
    path in Paths that the tree lacks is a check, since the change's
    implementation may add it, rather than an error. Returns the Record."""
    rec = parse_record(text)
    for n, msg in rec.problems:
        out.append(Finding(rel, n, "error", "record", msg))
    for n, msg in unlinked(rec):
        out.append(Finding(rel, n, "check", "record", msg))
    if cap is not None and rec.cap is not None and rec.cap != cap:
        out.append(Finding(rel, rec.title_line, "error", "record",
                           f"the title names {rec.cap!r}, and the record is {cap!r}'s"))
    names = None
    allowed = None if requirements is None else set(requirements)
    for e in rec.entries:
        if e.kind == "Rationale" and gone and e.key[1] in gone:
            out.append(Finding(rel, e.line, "error", "record",
                               f'Rationale: "{e.key[1]}" names a requirement that {gone[e.key[1]]}; '
                               "delete the entry, or retitle it to the requirement it explains"))
        elif e.kind == "Rationale" and allowed is not None and e.key[1] and e.key[1] not in allowed:
            out.append(Finding(rel, e.line, "error", "record",
                               f'Rationale: "{e.key[1]}" names no requirement of '
                               f"{cap or rec.cap}; name a requirement in force, or one an open "
                               "change adds, modifies or renames to, by its exact title" +
                               did_you_mean(e.key[1], allowed)))
        for label in ONE_SENTENCE_PARTS:
            if label in e.parts and sentence_count(e.parts[label][1]) > 1:
                out.append(Finding(rel, e.parts[label][0], "check", "record",
                                   f"{label}: holds {sentence_count(e.parts[label][1])} sentences; "
                                   "the form gives it one"))
        for p in e.paths():
            if names is None:
                names = tree_paths(base)
            if not any(path_matches(p, f) for f in names):
                sev = "check" if pending else "error"
                why = ("an open change's implementation may add it" if pending
                       else "fix the path, or delete the entry")
                out.append(Finding(rel, e.parts["Paths"][0], sev, "record",
                                   f"Paths: {p} matches nothing in the tree; {why}"))
    return rec


def tree_paths(base):
    """Every file in the tree being checked: the working tree, a ref or the
    staged tree, as Base reads it. Directories are found from these."""
    if getattr(base, "_tree_paths", None) is None:
        base._tree_paths = [p for p in base.change_names() if p]
    return base._tree_paths


CLOSING_HASHES = re.compile(r"[ \t]+#+[ \t]*$")


def requirement_name(title):
    """A requirement's name in a delta line, as OpenSpec's
    normalizeRequirementName reads it: a closing run of `#` is not part of
    it."""
    return CLOSING_HASHES.sub("", title).strip(JS_SPACE)


def delta_requirements(text):
    """({title} of every requirement a delta's text names in a
    requirements section, [(line, title)] of each it removes, [(line, old
    title, new title)] of each it renames, [(line, title)] of each it
    adds), read from the text as OpenSpec reads it: a fenced line is never a
    title. The title-reuse check, the record title checks and `records`
    call this, so they need no `openspec show`. As
    OpenSpec does, it drops a leading byte-order mark and reads `\r` and
    `\r\n` as line ends."""
    named, removed, renames, added, section, pending = set(), [], [], [], None, None
    lines = normalize_line_endings(text.removeprefix("\ufeff")).split("\n")
    for n, (raw, fenced) in enumerate(zip(lines, openspec_fence_mask(lines)), 1):
        if fenced:
            continue
        m = H2.match(raw)
        if m:
            section, pending = m.group(1).strip(JS_SPACE).lower(), None
            continue
        if section in ("added requirements", "modified requirements"):
            m = DELTA_TITLE.match(raw)
            if m:
                named.add(requirement_name(m.group(1)))
                if section == "added requirements":
                    added.append((n, requirement_name(m.group(1))))
        elif section == "removed requirements":
            m = DELTA_TITLE.match(raw) or REMOVED_BULLET.match(raw)
            if m:
                removed.append((n, requirement_name(m.group(1))))
        elif section == "renamed requirements":
            m = DELTA_FROM.match(raw)
            if m:
                pending = (n, requirement_name(m.group(1)))
                continue
            m = DELTA_TO.match(raw)
            if m and pending is not None:
                renames.append((pending[0], pending[1], requirement_name(m.group(1))))
                pending = None
    named |= {t for _, t in removed}
    named |= {t for _, old, new in renames for t in (old, new)}
    return named, removed, renames, added


def delta_changes(text):
    """([(line, title)] of each requirement a delta's text removes,
    [(line, old title, new title)] of each it renames)."""
    return delta_requirements(text)[1:3]


def check_title_reuse(rel, text, out):
    """An error for each title a delta both takes away (removes or renames
    from) and brings in (adds or renames to). Titles compare exactly, as `openspec archive`
    compares names; near-duplicates differing in case or spacing are the
    archive's to refuse."""
    _, removed, renames, added = delta_requirements(text)
    away = {}
    for n, title in sorted([(n, t) for n, t in removed] + [(n, old) for n, old, _ in renames]):
        away.setdefault(title, n)
    come = sorted(added + [(n, new) for n, _, new in renames])
    reported = set()
    for n, title in come:
        if title in away and title not in reported:
            reported.add(title)
            out.append(Finding(rel, max(n, away[title]), "error", "title-reuse",
                               f'this change renames or removes "{title}" and also adds or renames '
                               f'to "{title}"; spec-check doesn\'t support reusing a title within one '
                               "change. Split it into two changes, the second with a `Builds on:` "
                               "line for the first (both can sit in one pull request), or choose "
                               "another title"))


def open_titles(corpus, cap):
    """({title} an open change adds, modifies or renames to in cap, {title:
    why} of each one an open change removes or renames away), over every
    open change in the tree: on a repository that merges before it
    archives, a merged change stays open until it is archived. Read from
    the delta text as OpenSpec reads it (delta_requirements), so it needs no
    CLI and holds when `openspec show` cannot read a change."""
    come, away = set(), {}
    for change in sorted(corpus.changes):
        rel = change_deltas(corpus, change).get(cap)
        if rel is None:
            continue
        named, removed, renames, _ = delta_requirements(corpus.texts[rel])
        come |= named - {t for _, t in removed} - {old for _, old, new in renames if old != new}
        come |= {new for _, _, new in renames}
        for _, title in removed:
            away.setdefault(title, f"the open change {change} removes")
        for _, old, new in renames:
            if old != new:
                away.setdefault(old, f'the open change {change} renames to "{new}"')
    return come, away


def changed_lines(old, new):
    """The line numbers, from 1, of the lines of new that differ from old:
    every line when old is None."""
    def split(text):
        # As markdown_lines numbers them, which evolution_hits reports.
        return normalize_line_endings(text.removeprefix("\ufeff")).split("\n")
    lines = split(new)
    if old is None:
        return set(range(1, len(lines) + 1))
    matcher = difflib.SequenceMatcher(None, split(old), lines, autojunk=False)
    return {j + 1 for tag, _, _, j1, j2 in matcher.get_opcodes() if tag != "equal"
            for j in range(j1, j2)}


def check_record_diff(rel, text, base, out):
    """An evolution error on each line the branch changes in a main record
    that records history; the credit rules are skipped, as in any record
    (EVOLUTION_CREDITS). Lines the branch leaves alone are not read. The
    record's kept file (record_kept) clears the ones a person kept."""
    old = base.merge_base_text(rel)
    if old is NO_MERGE_BASE:
        out.append(Finding(rel, 0, "check", "evolution",
                           f"no merge base with {base.ref}, so the lines the branch changes in "
                           "this record are unknown and were not read for history"))
        return
    changed = changed_lines(old, text)
    for n, phrase, why, line in evolution_hits(text, EVOLUTION_CREDITS):
        if n in changed:
            quote = line if len(line) <= EVOLUTION_QUOTE_MAX \
                else line[:EVOLUTION_QUOTE_MAX - 1] + "…"
            f = Finding(rel, n, "error", "evolution",
                        f'"{phrase}" {why}; state what holds now and leave the history '
                        f"to git: {quote}")
            f.quote = line
            out.append(f)


def check_main_records(corpus, base, out, only=None):
    """Checks every main record, or only the records in the set `only`,
    appending findings to out. Returns the report lines of the evolution
    errors that a record's kept file waives (apply_kept_in)."""
    kept = []
    caps = {spec_cap(p) for p in corpus.specs}
    pending_caps = {cap for c in corpus.changes for cap in change_deltas(corpus, c)}
    for rel in sorted(corpus.records if only is None else only):
        cap = record_cap(corpus.template, rel)
        spec = f"openspec/specs/{cap}/spec.md"
        # A Rationale entry's title is checked against its capability's
        # main spec and the open changes' deltas, unless OpenSpec is
        # unavailable or cannot read that spec, or there is no spec and no
        # open change creates one, which the finding below reports instead. An entry naming a requirement
        # an open change takes away is read from the delta text, so it is an
        # error whatever OpenSpec can read.
        come, gone = open_titles(corpus, cap)
        names = None
        if not corpus.missing and spec not in corpus.unread and cap in caps:
            names = {r.name for r in corpus.specs.get(spec, [])} | come
        elif cap not in caps and cap in pending_caps:
            # An open change creates the capability: its titles are all.
            names = come
        check_record(rel, corpus.records[rel], base, out, cap=cap, requirements=names,
                     gone=gone, pending=cap in pending_caps)
        own = []
        if base.ok:
            check_record_diff(rel, corpus.records[rel], base, own)
        kept += apply_kept_in(record_kept(rel).removesuffix(KEPT_FILE), corpus, own,
                              read_all=False)
        out += own
        if cap not in caps and cap not in pending_caps:
            out.append(Finding(rel, 0, "check", "record",
                               f"no spec in openspec/specs/ is {cap!r}, the capability this "
                               "record belongs to"))
    return kept


def check_records_of_change(change, corpus, out):
    """An error at the delta line of each requirement the change removes or
    renames away that its capability's main record still gives a Rationale
    entry, so the change's own check reports what check_main_records reports
    at the record."""
    for cap, rel in sorted(change_deltas(corpus, change).items()):
        main_rel = record_path(corpus.template, cap)
        if main_rel not in corpus.records:
            continue
        held = {e.key[1] for e in parse_record(corpus.records[main_rel]).entries
                if e.kind == "Rationale"}
        removed, renames = delta_changes(corpus.texts[rel])
        for n, title in removed:
            if title in held:
                out.append(Finding(rel, n, "error", "record",
                                   f'removes "{title}", which {main_rel} gives a Rationale entry; '
                                   "delete that entry from the record"))
        for n, old, new in renames:
            if old != new and old in held:
                out.append(Finding(rel, n, "error", "record",
                                   f'renames "{old}" to "{new}", which {main_rel} gives a Rationale '
                                   f'entry; retitle that entry "{as_written(new)}", or delete it'))


# -- rationale in a requirement ---------------------------------------------------

# A requirement holds its rule: its SHALL statement plus at most one
# *because* sentence. A
# sentence with no RFC 2119 keyword is not the statement, and only one may
# stand beside it. A list item continues the statement it hangs from, so
# only the sentences after an item's first count. A sentence that is only
# a link, or begins `Evidence:` or `See`, links evidence and is not counted.
RULE_WORD = re.compile(r"\b(SHALL|MUST|MAY|SHOULD|REQUIRED|RECOMMENDED|OPTIONAL)\b")
LIST_ITEM = re.compile(r"^\s*(?:[-*+]|\d{1,9}[.)])\s+")
EVIDENCE = re.compile(r"^(?:Evidence:|See\b)", re.I)


def rationale_sentences(body):
    """The sentences of a requirement's text that are neither its statement
    nor linked evidence."""
    units = []  # (is a list item, text)
    for para in re.split(r"\n[ \t]*\n", body):
        cur, item = "", False
        for line in para.split("\n"):
            if LIST_ITEM.match(line):
                if cur:
                    units.append((item, cur))
                cur, item = LIST_ITEM.sub("", line, count=1), True
                continue
            cur = (cur + " " + line.strip()).strip()
        if cur:
            units.append((item, cur))
    out = []
    for item, text in units:
        ss = sentences(text)
        for s in ss[1:] if item else ss:
            if RULE_WORD.search(s):
                continue
            if EVIDENCE.match(s) or not LINK.sub("", s).strip(" .,;:()"):
                continue
            out.append(s)
    return out


def check_rationale(reqs, corpus, out):
    """A check on each requirement whose text holds more than one sentence
    beside its statement."""
    for r in reqs:
        extra = rationale_sentences(r.body)
        if len(extra) > 1:
            cap = delta_rel(r.path) or spec_cap(r.path) or "<capability>"
            where = record_path(corpus.template, cap)
            out.append(Finding(r.path, r.line, "check", "rationale",
                               f'requirement "{r.name}" holds {len(extra)} sentences beside its '
                               f'SHALL statement; keep the rule and at most one *because* '
                               f'sentence; move reasoning with evidence to a Rationale entry in {where}, '
                               f'and cut the rest'))


# -- room under OpenSpec's length limit -------------------------------------------

# `openspec validate --strict` fails a requirement whose text passes 500
# characters (MAX_REQUIREMENT_TEXT_LENGTH in its validation/constants.js).
# The text is the requirement's body without its scenarios or fenced blocks
# (requirement_body), and its length is JavaScript's: UTF-16 code units, so
# a character outside the Basic Multilingual Plane counts 2.
# LONG_REQUIREMENT leaves 100 characters, about two sentences, for the fixes
# a review asks for; a requirement already past it gets a fix only by cutting
# words. A title past LONG_TITLE spends part of the budget of every
# requirement citing it.
LONG_REQUIREMENT = 400
LONG_TITLE = 60


def openspec_length(text: str) -> int:
    """The length of text as OpenSpec measures it: UTF-16 code units."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


# OpenSpec's `**ID**: ...` metadata line. A requirement's measured text
# leaves such lines out, unless the text has no other lines.
METADATA_LINE = re.compile(r"^\*\*[^*]+\*\*:")


def delta_headers(text: str) -> dict[tuple[str, str], int]:
    """{(ADDED or MODIFIED, requirement name): the line of its header} in a
    delta, found as OpenSpec's parseDeltaSpec finds them: by DELTA_TITLE on
    a line outside OpenSpec's fences, under a `## ADDED Requirements` or
    `## MODIFIED Requirements` heading. The first header of a name wins, as
    in delta_requirements."""
    found: dict[tuple[str, str], int] = {}
    section = None
    lines = normalize_line_endings(text.removeprefix("\ufeff")).split("\n")
    for n, (raw, fenced) in enumerate(zip(lines, openspec_fence_mask(lines)), 1):
        if fenced:
            continue
        m = H2.match(raw)
        if m:
            section = m.group(1).strip(JS_SPACE).lower()
            continue
        m = DELTA_TITLE.match(raw)
        if m and section in ("added requirements", "modified requirements"):
            found.setdefault((section.split()[0].upper(), requirement_name(m.group(1))), n)
    return found


def requirement_body(text: str, line: int) -> str:
    """The text of the requirement whose header is on line `line` of
    `text`, a delta file, as `openspec validate` measures it against its
    500-character limit, by a port of OpenSpec's extractRequirementBody.
    It reads the lines after the header up to the next heading of any
    level, testing each line as a heading before trimming it, so an
    indented heading is text. It leaves out blank and fenced lines, with
    fences found by OpenSpec's rule, never CommonMark's, which can close a
    fence that OpenSpec keeps open."""
    lines = normalize_line_endings(text.removeprefix("\ufeff")).split("\n")[line:]
    captured: list[str] = []
    metadata: list[str] = []
    for raw, fenced in zip(lines, openspec_fence_mask(lines)):
        if fenced:
            continue
        # _S, JavaScript's \s, is defined below. OpenSpec ends a block at a
        # `###Requirement:` header too, which needs no space.
        if re.match(rf"^#{{1,6}}{_S}", raw) or DELTA_TITLE.match(raw):
            break
        trimmed = raw.strip(JS_SPACE)  # JavaScript's trim
        if not trimmed:
            continue
        (metadata if METADATA_LINE.match(trimmed) else captured).append(trimmed)
    return "\n".join(captured or metadata)


def check_lengths(change, corpus, out):
    """A check on each requirement the change adds or modifies whose text
    passes LONG_REQUIREMENT, and on each title the change adds, or renames
    a requirement to, that passes LONG_TITLE. A MODIFIED requirement's
    title gets no check."""
    for cap, rel in change_deltas(corpus, change).items():
        headers = delta_headers(corpus.texts[rel])
        for item in corpus.items[change].get(cap, []):
            # line is the header OpenSpec reads, when delta_headers finds it.
            # item.line, the fallback, is found with CommonMark's fences, so it
            # can point at a different line, or be 0. When neither gives a
            # line, only the trimmed text from `openspec show` is left to
            # measure.
            line = headers.get((item.kind, item.name), item.line)
            if item.req is not None:
                body = requirement_body(corpus.texts[rel], line) if line else item.req.content[0]
                n = openspec_length(body)
                if n > LONG_REQUIREMENT:
                    out.append(Finding(rel, line, "check", "long-requirement",
                                       f'requirement "{item.name}" has {n} characters of text, past '
                                       f'{LONG_REQUIREMENT} of OpenSpec\'s 500; split it into '
                                       f'requirements that each state one behaviour, or move an '
                                       f'edge case into a scenario; never cut words to fit'))
            title = {"ADDED": item.name, "RENAMED": item.new}.get(item.kind)
            if title is not None and openspec_length(title) > LONG_TITLE:
                out.append(Finding(rel, line, "check", "long-title",
                                   f'requirement title "{title}" has {openspec_length(title)} '
                                   f'characters, past {LONG_TITLE}; shorten it, since each '
                                   f'requirement citing it spends its own 500 characters on the title'))


def changed_files(repo: str, base_ref: str, ref: str | None = None) -> list[str] | None:
    """The files the branch changes against its merge base with base_ref
    (merge_base). When ref is given, a commit or the staged tree, they are
    ref's; when ref is None, the working tree's, staged, unstaged and
    untracked. With no head commit (merge_head is None), every file in the
    tree is listed, matching Base.merge_base_text, which then counts every
    line as new. None when there is no merge base."""
    if merge_head(repo, ref) is None:
        return sorted(set(git_records(
            repo, *(("ls-tree", "-r", "-z", "--name-only", ref) if ref else
                    ("ls-files", "-z", "--cached", "--others", "--exclude-standard")))))
    mb = merge_base(repo, base_ref, ref)
    if mb is None:
        return None
    if ref:
        names = git_records(repo, "diff", "-z", "--name-only", "--no-renames", mb, ref)
    else:
        names = git_records(repo, "diff", "-z", "--name-only", "--no-renames", mb)
        names += git_records(repo, "ls-files", "-z", "--others", "--exclude-standard")
    return sorted(set(names))


REQUIREMENT_TITLE = re.compile(r"^###\s*Requirement:\s*(.+?)\s*$", re.I)


def delta_titles(corpus, change, cap):
    """The record keys of the requirement titles change's delta for cap
    names, read from its text: `records` reads no requirements with
    `openspec show`."""
    rel = change_deltas(corpus, change).get(cap)
    return delta_requirements(corpus.texts[rel])[0] if rel else set()


def records_for(change: str, corpus: Corpus, changed: list[str] | None,
                no_head: bool = False) -> list[tuple[str, str]]:
    """[(record, why)]: the main record of each capability the change
    touches, then each main record one of whose Paths matches a changed
    file. A listed record the branch edits is marked, so the consistency
    reader reads its diff with the change. no_head: the branch has no commit
    yet, so every file is the branch's own, there is no merge base to diff
    against, and the mark says to read the record whole."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    edited = set(changed or [])
    note = ("; the branch adds it: read it whole" if no_head
            else "; the branch edits it: read its diff against the merge base")

    def why(rel: str, text: str) -> str:
        return text + (note if rel in edited else "")

    for cap in sorted(change_deltas(corpus, change)):
        rel = record_path(corpus.template, cap)
        if rel in corpus.records:
            # A Rationale entry for a requirement the change rewrites is
            # named, so the reader checks the reasoning still holds.
            touched = delta_titles(corpus, change, cap)
            covered = [e.key[1] for e in parse_record(corpus.records[rel]).entries
                       if e.kind == "Rationale" and e.key[1] in touched]
            out.append((rel, why(rel, f"the change touches {cap}" + "".join(
                f'; its Rationale for "{t}" covers a requirement the change changes'
                for t in covered))))
            seen.add(rel)
    for rel in sorted(corpus.records):
        if rel in seen:
            continue
        rec = parse_record(corpus.records[rel])
        hit = next(((p, f) for e in rec.entries for p in e.paths() for f in changed or []
                    if path_matches(p, f)), None)
        if hit:
            out.append((rel, why(rel, f"its Paths {hit[0]} matches {hit[1]}")))
    return out


def records_checked_with(change, corpus, changed):
    """The main records a change's check (`check <change>`, and `sign` for a
    staged change) covers: those records_for lists for
    the consistency read (the records of the capabilities the change
    touches, and each record whose Paths match a changed file), plus each
    record the branch edits or whose kept file it edits. changed: the files
    the branch changes, or None when there is no merge base to diff
    against; then only records_for's capability records are found."""
    edited = set(changed or [])
    return {rel for rel, _ in records_for(change, corpus, changed)} | \
        {rel for rel in corpus.records if rel in edited or record_kept(rel) in edited}


# -- referenced stores -------------------------------------------------------------

# A store is a standalone OpenSpec root, usually another repository, that
# openspec/config.yaml lists under `references:`. OpenSpec keeps each
# machine's store roots in a registry and fetches none, so spec-check reads
# a store's files where `openspec doctor --json` says its root is, as they
# stand. It checks no store record: only a change in the store can fix one.
REFERENCES = re.compile(r"^references[ \t]*:", re.M)
# A `references:` that lists no store: nothing but `[]`, blank lines and
# comments before the next key or the end of the file.
NO_REFERENCES = re.compile(r"^references[ \t]*:[ \t]*(?:\[[ \t]*\][ \t]*)?(?:#.*)?"
                           r"(?:\n[ \t]*(?:#.*)?)*(?:\n(?=[^\s#-])|\Z)", re.M)
STORE_SKIPS = ("so `spec_check.py records` and the check of deltas for a store's capability "
               "skipped it")
DELTA_SECTIONS = ("added requirements", "modified requirements", "renamed requirements",
                  "removed requirements")


def config_text(root: str) -> str:
    """The text of openspec/config.yaml, or "" when it cannot be read."""
    try:
        with open(os.path.join(root, "openspec", "config.yaml"), encoding="utf-8",
                  errors="replace") as fh:
            return fh.read()
    except OSError:
        return ""


def read_stores(root: str) -> tuple[list[tuple[str, str]], list[Finding]]:
    """Two lists: the (store id, absolute root) of each referenced store
    spec-check can read, and a `store` check for each store it cannot read,
    or a single one when doctor lists no references at all.

    Both are empty when config.yaml lists no references, or when the
    OpenSpec CLI is missing or too old, which every check that needs the
    CLI already reports."""
    if not REFERENCES.search(config_text(root)) or openspec_missing():
        return [], []
    code, doctor, tail = cast(tuple[int | None, dict[str, object] | None, str],
                              openspec_json(root, "doctor", "--json"))
    rel = "openspec/config.yaml"
    refs = doctor.get("references") if doctor else None
    # A failed doctor still prints an empty `references` list.
    if not isinstance(refs, list) or (not refs and code != 0):
        return [], [Finding(rel, 0, "check", "store",
                            "`openspec doctor --json` gave no references, so "
                            "`spec_check.py records` and the check of deltas for a store's "
                            f"capability skipped every store: {cli_said(doctor, tail)}")]
    stores: list[tuple[str, str]] = []
    findings: list[Finding] = []
    for item in cast(list[object], refs):
        if not isinstance(item, dict):
            continue
        ref = cast(dict[str, object], item)
        sid, where = ref.get("store_id"), ref.get("root")
        if not isinstance(sid, str):
            continue
        if isinstance(where, str) and os.path.isdir(where):
            stores.append((sid, where))
            continue
        # OpenSpec's own words say why, such as "not registered on this
        # machine" or "registered but not usable", and what to run.
        status = ref.get("status")
        said = [f"{d.get('message')} {d.get('fix') or ''}".strip()
                for d in (cast(dict[str, object], x)
                          for x in (cast(list[object], status) if isinstance(status, list) else [])
                          if isinstance(x, dict))
                if d.get("message")]
        findings.append(Finding(rel, 0, "check", "store",
                                f"the referenced store {sid} cannot be read, {STORE_SKIPS}: "
                                + ("; ".join(said) or "`openspec doctor` gave no root for it")))
    return stores, findings


def store_files(where: str, failed: Callable[[OSError], None]) -> list[str]:
    """The absolute path of each spec in a store, and of each decision record
    at spec-check's default path, openspec/specs/<capability>/decisions.md,
    whatever the store's own openspec/spec-check.yaml says. failed is called
    with the error of each folder or file that cannot be read."""
    specs = os.path.join(where, "openspec", "specs")
    found: list[str] = []
    if not os.path.lexists(specs):
        return found  # a store with no spec yet
    for dirpath, dirnames, filenames in os.walk(specs, onerror=failed):
        dirnames.sort()
        if dirpath == specs:
            continue
        for path in (os.path.join(dirpath, f) for f in sorted(filenames)
                     if f in ("spec.md", CHANGE_RECORD)):
            try:
                if stat.S_ISREG(os.stat(path).st_mode):
                    found.append(path)
            except FileNotFoundError:
                pass  # a link to a file that is gone
            except OSError as e:
                failed(e)
    return found


def check_store_deltas(change: str, corpus: Corpus, stores: list[tuple[str, str]],
                       held: set[str], out: list[Finding]) -> None:
    """`store` findings for change's delta for a capability not in held
    but in a referenced store: for each requirement, one per store holding
    the capability. Each sits at the requirement's line, or a rename's FROM
    line, which is where `openspec archive` puts any refusal of that
    requirement, so run_checks can drop the refusal. held is the
    capabilities of the specs the change is checked against: main's, plus
    what its dependencies add. The finding is an error for a MODIFIED,
    RENAMED or REMOVED requirement, which never reaches the store's spec,
    and a check for an ADDED one, which creates this repository's own spec of
    that name and may be meant."""
    deltas = cast(dict[str, str], change_deltas(corpus, change))
    for cap, rel in deltas.items():
        if cap in held:
            continue
        holders = [sid for sid, where in stores
                   if os.path.isfile(os.path.join(where, "openspec", "specs", cap, "spec.md"))]
        if not holders:
            continue
        text = cast(str, corpus.texts[rel])
        lines = normalize_line_endings(text.removeprefix("\ufeff")).split("\n")
        mask = cast(list[bool], openspec_fence_mask(lines))
        section = None
        for n, (raw, fenced) in enumerate(zip(lines, mask), 1):
            if fenced:
                continue
            m = H2.match(raw)
            if m:
                # OpenSpec drops a closing run of `#` from a section title.
                section = CLOSING_HASHES.sub("", m.group(1)).strip(JS_SPACE).lower()
                continue
            if section not in DELTA_SECTIONS:
                continue
            kind = section.split()[0].upper()
            title = (DELTA_FROM.match(raw) if kind == "RENAMED" else
                     DELTA_TITLE.match(raw) or (REMOVED_BULLET.match(raw) if kind == "REMOVED"
                                                else None))
            if title is None:
                continue
            for sid in holders:
                command = f"`openspec new change <name> --store {sid}`"
                if kind == "ADDED":
                    out.append(Finding(rel, n, "check", "store",
                                       f"{cap} has no spec in this repository, but the referenced "
                                       f"store {sid} has one: this ADDED delta creates this "
                                       f"repository's own {cap} spec, apart from {sid}'s; to "
                                       f"change {sid}'s spec, make the change in the store with "
                                       f"{command}"))
                else:
                    out.append(Finding(rel, n, "error", "store",
                                       f"{cap} has no spec in this repository, but the referenced "
                                       f"store {sid} has one: a {kind} delta here never changes "
                                       f"{sid}'s spec; make the change in the store with "
                                       f"{command}"))


# -- stacked changes -------------------------------------------------------------

# A change that applies on top of another open change says so in its
# proposal.md, one line per change it builds on directly:
#
#     Builds on: seat-files (adamstallard/igor#171)
#
# Its dependencies are those changes and, through the same lines in their own
# proposals, the changes those build on (resolve_deps). The change is checked
# against a copy of the tree's specs, into which spec-check first archives each
# dependency not already archived in the tree.
BUILDS_ON = re.compile(
    r"^Builds on:[ \t]+([A-Za-z0-9][A-Za-z0-9._-]*)[ \t]+"
    r"\(([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)#([0-9]+)\)[ \t]*$")
# Anything that looks like an attempt at the line, so a near miss is an error
# rather than a line silently ignored.
BUILDS_ON_LIKE = re.compile(r"^[\s>*_+-]*builds\s+on\b[\s*_]*:", re.I)
BUILDS_ON_SYNTAX = "Builds on: <change> (<owner>/<repo>#<number>)"
ARCHIVED = r"\d{4}-\d{2}-\d{2}-"   # OpenSpec archives a change as <date>-<name>

# The GitHub CLI. Tests point this at a fake, so that no test reaches GitHub.
GH = os.environ.get("SPEC_CHECK_GH") or "gh"
GH_TIMEOUT = 60
# The hint (add_hints) suggests a `Builds on:` line for a duplicate. It lists
# at most HINT_PRS open pull requests and reads at most HINT_READS of their
# delta files.
HINT_READS = 20
HINT_PRS = 100
# How many of the latest commits touching a dependency's delta the drift
# check reads for its earlier texts.
HISTORY_DEPTH = 50


class StackError(Exception):
    """A dependency that cannot be read or applied."""


# pr_info's result for each pull request read, by its repository and number.
Infos = dict[tuple[str, int], dict[str, Any]]


class Stop(Protocol):
    """Reports a finding about the last dependency in route, a path as in
    Dep.route."""

    def __call__(self, route: list[Dep], why: str, severity: str = "error", kind: str = "stack") -> None: ...


class Dep:
    """One `Builds on:` line, and once loaded, the dependency's change."""

    def __init__(self, change: str, slug: str, number: str, line: int):
        self.change, self.slug, self.number, self.line = change, slug, int(number), line
        self.label = f"{change} ({slug}#{number})"
        self.declaration = f"Builds on: {self.label}"
        # The path of dependencies that leads here: first the one that the
        # checked change names, last this one. Only this one when the checked
        # change names it.
        self.route: list[Dep] = [self]
        self.tree: str | None = None  # the commit its change was read from
        self.deltas: dict[str, str] = {}  # capability -> delta spec text
        self.own_deps: list[Dep] = []  # what its own proposal's lines name, as Dep
        self.unread_lines: list[tuple[int, str]] = []  # (line, text) of each `Builds on:` line in its proposal that cannot be read
        self.proposal: str | None = None  # its proposal.md text, at the commit in tree
        self.archive: str | None = None  # the pull request's own archive directory, when it archives the change
        self.dir = f"openspec/changes/{change}"  # where its change was read from at that commit
        self.state: str | None = None  # its pull request's state, as gh reports it: OPEN, MERGED or CLOSED
        self.into = ""  # the branch its pull request merges into, or merged into
        # Whether the tree being checked holds a change of this name open,
        # under openspec/changes/, and whether that copy's deltas differ from
        # the pull request's. When the pull request has merged but the tree
        # still holds the change open, the pull request's copy is applied
        # like an open one's.
        self.open_here = self.differs_here = False
        # True when the tree being checked has archived its change
        # (archived_here). A branch cut from its pull request's branch, or
        # from that of a change built on it, may have done so before it merges.
        self.archived = False
        self.items: dict[str, list[Item]] | None = None  # {capability: [Item]} of its deltas, as read_dep reads them
        self._history: dict[str, list[str]] = {}
        self._history_items: dict[str, list[list[Item]]] = {}

    @property
    def inherited(self) -> bool:
        """Whether no line of the checked change names it."""
        return len(self.route) > 1

    def delta_path(self, cap: str) -> str:
        """Where its delta for cap is as an open change. The commits before
        an archive held it there, so history reads this path."""
        return f"openspec/changes/{self.change}/specs/{cap}/spec.md"

    def spec_path(self, cap: str) -> str:
        """Where its delta for cap is at the commit it was read from, which
        is what a citation of it names."""
        return f"{self.dir}/specs/{cap}/spec.md"

    def history(self, repo: str, cap: str) -> list[str]:
        """The earlier texts of its delta for cap, newest first, from the
        HISTORY_DEPTH latest commits touching it in the history of the
        commit it was read from."""
        if cap not in self._history:
            path = self.delta_path(cap)
            shas = git(repo, "log", "--format=%H", f"--max-count={HISTORY_DEPTH}", self.tree,
                       "--", path, check=False).stdout.split()
            texts: list[str] = []
            for sha in shas:
                text = show_text(repo, sha, path)
                if text is not None and text != self.deltas.get(cap):
                    texts.append(text)
            self._history[cap] = texts
        return self._history[cap]

    def history_items(self, repo: str, cap: str) -> list[list[Item]]:
        """[[Item]] of each earlier text of its delta for cap (history), as
        `openspec show` reads it; a text it cannot read has none."""
        if cap not in self._history_items:
            found: list[list[Item]] = []
            for text in self.history(repo, cap):
                items, _ = read_deltas({cap: (self.delta_path(cap), text)})
                found.append((items or {}).get(cap, []))
            self._history_items[cap] = found
        return self._history_items[cap]


def builds_on(text: str) -> tuple[list[Dep], list[tuple[int, str]]]:
    """The `Builds on:` lines of one proposal, as ([Dep], [(line, text)]):
    those that can be read, and those that cannot."""
    deps: list[Dep] = []
    unread: list[tuple[int, str]] = []
    for n, raw, fenced in markdown_lines(text):
        if fenced or not BUILDS_ON_LIKE.match(raw):
            continue
        m = BUILDS_ON.match(raw)
        if m:
            deps.append(Dep(m.group(1), m.group(2), m.group(3), n))
        else:
            unread.append((n, raw.strip()))
    return deps, unread


def gh(repo, *args):
    """gh's output, or raises StackError with what went wrong. Bytes that are
    not UTF-8, as in a file read through `gh api`, are replaced."""
    try:
        r = subprocess.run([GH, *args], cwd=repo, capture_output=True,
                           timeout=GH_TIMEOUT, env=dict(os.environ, GH_PROMPT_DISABLED="1"))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise StackError(f"gh could not run: {e}") from e
    out, err = (b.decode("utf-8", "replace") for b in (r.stdout, r.stderr))
    if r.returncode != 0:
        why = (err or out).strip().splitlines()
        raise StackError(f"`gh {' '.join(args[:2])}` failed: {why[-1] if why else f'exit {r.returncode}'}")
    return out


def remote_slug(url):
    """owner/repo from a remote URL, lowercased: https, ssh and scp-like
    forms, and a plain path ending in owner/repo(.git)."""
    u = url.strip().rstrip("/")
    u = u[:-4] if u.endswith(".git") else u
    parts = [p for p in re.split(r"[/:]", u) if p]
    return "/".join(parts[-2:]).lower() if len(parts) >= 2 else ""


def remote_for(repo, slug):
    """The git remote here that fetches from slug, preferring origin."""
    out = git(repo, "remote", "-v", check=False).stdout
    names = []
    for line in out.splitlines():
        fields = line.split()
        if len(fields) == 3 and fields[2] == "(fetch)" and remote_slug(fields[1]) == slug.lower():
            names.append(fields[0])
    return "origin" if "origin" in names else (names[0] if names else None)


def show_text(repo: str, treeish: str | None, path: str) -> str | None:
    """A file's text in a git tree, or None if it cannot be read. Bytes that
    are not UTF-8 are replaced, as Corpus reads files on disk."""
    out = git(repo, "show", f"{treeish}:{path}", check=False, binary=True)
    return out.stdout.decode("utf-8", "replace") if out.returncode == 0 else None


def has_commit(repo, sha):
    return git(repo, "cat-file", "-e", f"{sha}^{{commit}}", check=False).returncode == 0


def archives_of(names, change):
    """The archive directories among names that hold a change of this name,
    newest first."""
    return sorted((n for n in names if re.fullmatch(ARCHIVED + re.escape(change), n)), reverse=True)


def pr_info(repo: str, dep: Dep) -> dict[str, Any]:
    """gh's view of the dependency's pull request. Raises StackError."""
    try:
        info = json.loads(gh(repo, "pr", "view", str(dep.number), "--repo", dep.slug, "--json",
                             "state,baseRefName,headRefName,headRefOid,isCrossRepository,files"))
    except ValueError as e:
        raise StackError(f"gh gave unreadable output for #{dep.number}: {e}") from e
    if not isinstance(info, dict):
        raise StackError(f"gh gave unreadable output for #{dep.number}")
    return cast("dict[str, Any]", info)


# gh pr view lists at most this many of a pull request's files, and
# GitHub's files API at most PR_FILES_MAX. With a full list, a change the
# list does not show is not in the pull request.
GH_FILES = 100
PR_FILES_MAX = 3000


def change_in(paths, change):
    """(found, where) for a change in a pull request's file list: where is
    the archive directory the list adds, or None for its open directory.
    An archive comes first: a pull request that archives a change also
    lists the files it deleted from the open directory."""
    own = archives_of({p.split("/")[3] for p in paths
                       if p.startswith("openspec/changes/archive/") and p.count("/") >= 4}, change)
    if own:
        return True, own[0]
    return any(p.startswith(f"openspec/changes/{change}/") for p in paths), None


def own_change(repo: str, dep: Dep, info: dict[str, Any]) -> str | None:
    """Where the pull request holds dep's change: None for its open
    directory, or the name of the archive directory the pull request itself
    adds. Read from the pull request's own file list, so an archive of the
    same name that its branch inherited from main never counts. gh pr view
    lists only the first GH_FILES files, so when its list has that many and
    shows neither directory, the full list is read from GitHub's files API.
    Raises StackError when the pull request holds no change of that name,
    or its full list cannot be read."""
    paths = [f.get("path", "") for f in info.get("files") or [] if isinstance(f, dict)]
    found, where = change_in(paths, dep.change)
    if not found and len(paths) >= GH_FILES:
        short = f"gh lists only the first {GH_FILES} of #{dep.number}'s files"
        try:
            paths = gh(repo, "api", "--paginate",
                       f"repos/{dep.slug}/pulls/{dep.number}/files?per_page=100",
                       "--jq", ".[].filename").splitlines()
        except StackError as e:
            raise StackError(f"{short}, and its full list cannot be read: {e}") from e
        found, where = change_in(paths, dep.change)
        if not found and len(paths) >= PR_FILES_MAX:
            raise StackError(f"{short}, and GitHub lists only the first {PR_FILES_MAX}, none of "
                             f"them under openspec/changes/{dep.change}/ or an archive of it")
    if not found:
        raise StackError(f"#{dep.number} holds no change {dep.change}: none of its files is under "
                         f"openspec/changes/{dep.change}/ or an archive of it")
    return where


def read_change(dep: Dep, read: Callable[[str], str | None], prefix: str, paths: list[str],
                where: str) -> None:
    """Fills dep's deltas and proposal from the files of its change under
    prefix (paths), each read with read(path). Raises StackError."""
    depth = prefix.count("/")
    if not paths:
        raise StackError(f"#{dep.number}'s change {dep.change} is not at {prefix} {where}")
    for p in paths:
        parts = p.split("/")
        if len(parts) >= depth + 3 and parts[depth] == "specs" and parts[-1] == "spec.md":
            text = read(p)
            if text is None:
                raise StackError(f"cannot read {p} {where}")
            dep.deltas["/".join(parts[depth + 1:-1])] = text
        elif p == prefix + "proposal.md":
            dep.proposal = read(p)
            dep.own_deps, dep.unread_lines = builds_on(dep.proposal or "")


def fetch_head(repo: str, dep: Dep, info: dict[str, Any]) -> str:
    """Its pull request's head commit, fetched first if it is not here.
    info is pr_info's result. Raises StackError."""
    remote = remote_for(repo, dep.slug)
    if remote is None:
        raise StackError(f"no git remote here fetches from {dep.slug}; a change can build only "
                         "on a change in its own repository")
    oid = info.get("headRefOid") or ""
    if not re.fullmatch(r"[0-9a-f]{40}", oid):
        raise StackError(f"gh gave no head commit for #{dep.number}")
    if not has_commit(repo, oid):
        # The branch by name, then GitHub's ref for the pull request, which
        # outlives a deleted branch and also serves one from a fork.
        refs = [] if info.get("isCrossRepository") else [f"refs/heads/{info.get('headRefName')}"]
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0")
        for ref in refs + [f"refs/pull/{dep.number}/head"]:
            git(repo, "fetch", "--quiet", "--no-tags", "--no-write-fetch-head", remote, ref,
                check=False, env=env)
            if has_commit(repo, oid):
                break
        else:
            raise StackError(f"cannot fetch #{dep.number}'s head commit {oid[:12]} from {remote}")
    return oid


def load_dep(repo: str, dep: Dep, info: dict[str, Any], seen: list[str]) -> None:
    """Reads the dependency's change from its pull request's head commit
    (fetch_head): from its open directory, or from the archive directory
    the pull request adds (dep.archive), and adds the path of each of the
    change's files to seen. Raises StackError."""
    oid = dep.tree = fetch_head(repo, dep, info)
    dep.state = info.get("state")
    dep.into = info.get("baseRefName") or ""
    if dep.archive:
        dep.dir = f"openspec/changes/archive/{dep.archive}"
    prefix = dep.dir + "/"
    paths = git_records(repo, "ls-tree", "-r", "-z", "--name-only", oid, "--", prefix)
    seen += paths
    read_change(dep, lambda p: show_text(repo, oid, p), prefix, paths,
                f"in #{dep.number}'s head commit")


def plain(r: Req) -> str:
    """A requirement's text, on one line, for quoting in a message."""
    return " ".join(t.strip() for _, t in r.text if t.strip())


# The tasks.md written into an open dependency's scratch copy, with every
# task done, so that `openspec archive` accepts it. A stacked change's base
# is built by archiving its open dependencies this way in a scratch copy of
# the specs, so a stacked change needs the OpenSpec CLI.
TASKS_DONE = "## 1. Tasks\n\n- [x] 1.1 Done\n"


class Item:
    """One entry of a delta for one capability, as `openspec show` reads it
    (read_deltas): a rename, or a requirement it removes, modifies or adds.
    dep is the dependency it belongs to, or None for the stacked change's
    own."""

    def __init__(self, dep: Dep | None, cap: str, kind: str, name: str, new: str | None = None,
                 req: Req | None = None, line: int | None = None):
        self.dep, self.cap, self.kind, self.name, self.new = dep, cap, kind, name, new
        self.req, self.line = req, line

    @property
    def what(self) -> str:
        return {"RENAMED": f'renames "{self.name}" to "{self.new}" in {self.cap}',
                "REMOVED": f'removes "{self.name}" from {self.cap}',
                "MODIFIED": f'modifies "{self.name}" in {self.cap}',
                "ADDED": f'adds "{self.name}" to {self.cap}'}[self.kind]

    def text(self):
        """What its requirement says (Req.content), for comparing; None for
        a rename or removal."""
        return self.req.content if self.req is not None else None

    def written(self):
        """The item as a delta writes it: its lines as its file writes them
        (Req.block), or else rebuilt from what `openspec show` read."""
        if self.kind == "RENAMED":
            return f"- FROM: `### Requirement: {self.name}`\n- TO: `### Requirement: {self.new}`\n"
        if self.kind == "REMOVED":
            return f"### Requirement: {self.name}\n"
        if self.req.block:
            return "\n".join(self.req.block) + "\n"
        text, scenarios, _ = self.req.content
        parts = [f"### Requirement: {self.name}", "", text]
        for name, raw in scenarios:
            parts += ["", f"#### Scenario: {name}", "", raw]
        return "\n".join(parts) + "\n"


def items_of(dep: Dep) -> dict[str, list[Item]]:
    """dep's delta items, per capability, as read_dep read them."""
    return dep.items or {}


def delta_files(items: list[Item]) -> dict[str, str]:
    """{capability: delta spec text} holding items. When none of a
    capability's items was dropped, it gets its dependency's delta verbatim;
    otherwise its delta is rebuilt from the items kept (Item.written)."""
    by_cap = {}
    for i in items:
        by_cap.setdefault(i.cap, []).append(i)
    files = {}
    for cap, its in by_cap.items():
        dep = its[0].dep
        if len(its) == len(items_of(dep).get(cap, [])):
            files[cap] = dep.deltas[cap]
            continue
        parts = []
        for kind in ("RENAMED", "REMOVED", "MODIFIED", "ADDED"):
            written = [i.written() for i in its if i.kind == kind]
            if written:
                parts.append(f"## {kind} Requirements\n\n" + "\n".join(written))
        files[cap] = "\n".join(parts)
    return files


class Scratch:
    """openspec/specs and OpenSpec's config files, copied into a temporary
    directory under parent, where dependencies are archived with the real
    `openspec archive`. Never the tree being checked."""

    def __init__(self, src: str, parent: str, specs: bool = True):
        self.parent = parent
        self.root = tempfile.mkdtemp(prefix="scratch-", dir=parent)
        self.warnings: list[str] = []  # the warnings of the last archive that succeeded
        home, there = os.path.join(src, "openspec"), os.path.join(self.root, "openspec")
        os.makedirs(there)
        if not specs:
            os.makedirs(os.path.join(there, "specs"))
        for name in sorted(os.listdir(home)) if os.path.isdir(home) else []:
            p = os.path.join(home, name)
            if name == "specs" and os.path.isdir(p):
                if specs:
                    shutil.copytree(p, os.path.join(there, "specs"), ignore_dangling_symlinks=True)
            elif os.path.isfile(p):
                shutil.copyfile(p, os.path.join(there, name))

    def texts(self) -> dict[str, str]:
        """{capability: text} of its specs."""
        found: dict[str, str] = {}
        specs = os.path.join(self.root, "openspec", "specs")
        for dirpath, dirnames, filenames in os.walk(specs):
            dirnames.sort()
            if "spec.md" in filenames and dirpath != specs:
                with open(os.path.join(dirpath, "spec.md"), encoding="utf-8", errors="replace") as fh:
                    found[os.path.relpath(dirpath, specs).replace(os.sep, "/")] = fh.read()
        return found

    def caps(self) -> dict[str, list[Req]]:
        """{capability: [Req]} of its specs, as `openspec show` reads them
        (read_spec). A spec it cannot read has none."""
        return {cap: read_spec(f"openspec/specs/{cap}/spec.md", text, cap)[0]
                for cap, text in self.texts().items()}

    def archive(self, name: str, items: list[Item], proposal: str | None = None) -> str | None:
        """Archives items as change name with `openspec archive`. None when
        it succeeds; otherwise what the CLI said. A refused archive leaves the
        specs as they were, because `openspec archive` writes nothing until
        every capability's delta has applied."""
        said = self.archive_files(name, delta_files(items), proposal) if items else []
        return "; ".join(said) or None

    def archive_files(self, name: str, files: dict[str, str], proposal: str | None = None) -> list[str]:
        """Archives files ({capability: delta spec text}, written verbatim)
        as change name with `openspec archive`. [] when it succeeds;
        otherwise each message the CLI gave. A refused archive leaves the
        specs as they were, because `openspec archive` writes nothing until
        every capability's delta has applied."""
        if not files:
            return []
        home = os.path.join(self.root, "openspec", "changes", name)
        shutil.rmtree(home, ignore_errors=True)
        for cap, text in files.items():
            os.makedirs(os.path.join(home, "specs", cap))
            with open(os.path.join(home, "specs", cap, "spec.md"), "w", encoding="utf-8") as fh:
                fh.write(text)
        with open(os.path.join(home, "proposal.md"), "w", encoding="utf-8") as fh:
            fh.write(proposal or "## Why\n\nA dependency of a stacked change.\n")
        with open(os.path.join(home, "tasks.md"), "w", encoding="utf-8") as fh:
            fh.write(TASKS_DONE)
        rc, data, tail = openspec_json(self.root, "archive", name, "--yes", "--no-validate", "--json")
        shutil.rmtree(home, ignore_errors=True)
        shutil.rmtree(os.path.join(self.root, "openspec", "changes", "archive"), ignore_errors=True)
        if rc == 0 and data is not None and isinstance(data.get("archive"), dict):
            said = data["archive"].get("warnings")
            self.warnings = [w for w in said if isinstance(w, str)] if isinstance(said, list) else []
            return []
        status = data.get("status") if data is not None else None
        said = [s["message"] for s in status or [] if isinstance(s, dict) and s.get("message")]
        return said or [tail]


def in_tree(dep: Dep) -> bool:
    """Whether dep is left out: never applied, and its lines not followed.
    It is when the tree being checked has archived it, whatever its pull
    request's state. It also is when its pull request has merged and the tree
    has it neither archived nor open: the tree then lacks it, and stack_onto
    reports an error."""
    return dep.archived or dep.state == "MERGED" and not dep.open_here


def rename_ends(renames: list[Item]) -> tuple[set[str | None], set[str]]:
    """(the names one delta's renames end on, the names they move away
    from), reading the renames in order, as OpenSpec applies them. X to Y
    then Y to Z ends on Z and moves away from X and Y. A swap through a
    temporary name (X to T, Y to X, T to Y) ends on X and Y and moves away
    from T."""
    end, left = {}, set()
    for i in renames:
        end[i.new] = end.pop(i.name, i.name)
        left.add(i.name)
    return set(end), left - set(end)


def renames_done(renames, names):
    """Whether names (one capability's requirement names) already show one
    delta's renames, every pair of them, read in order. They are not done
    when they would still apply cleanly in order, each from a name that is
    there to one that is not. A swap through a temporary name applies
    cleanly to the names as they stand before the swap, although the names
    it ends on are already all there. Otherwise they are done when the names they end on
    are all there and the names they move away from are all absent
    (rename_ends)."""
    if not renames:
        return True
    now = set(names)
    for i in renames:
        if i.name not in now or i.new in now:
            break
        now.remove(i.name)
        now.add(i.new)
    else:
        return False
    end, left = rename_ends(renames)
    return end <= set(names) and not left & set(names)


class Decision:
    """How a dependency's items stand against the specs so far: present
    (already in effect there), kept (to archive), and third: additions whose
    name the specs already hold with another text, as (item, the specs'
    requirement)."""

    def __init__(self):
        self.present: list[Item] = []
        self.kept: list[Item] = []
        self.third: list[tuple[Item, Req]] = []


def decide(dep: Dep, caps: dict[str, list[Req]]) -> Decision:
    """Sorts a dependency's items into a Decision, by comparing them with
    caps ({capability: [Req]}, the specs so far). The dependency's pull
    request may be open, closed or merged.

    An addition is already in effect when the requirement is there with the
    same text, and goes in d.third when the specs hold that name with another
    text. A removal is in effect when the requirement is absent. A
    modification is in effect when the specs hold the requirement with the
    modification's text. One delta's renames are in effect when renames_done
    says so. Names match exactly, as OpenSpec matches them.

    The archive applies renames first, so the other items are compared with
    the names as they are after any renames still to be applied (in d.kept).
    caps itself is not changed."""
    d = Decision()
    for cap, items in items_of(dep).items():
        names = {r.name: r for r in caps.get(cap, [])}
        renames = [i for i in items if i.kind == "RENAMED"]
        if renames_done(renames, names):
            d.present += renames
        else:
            d.kept += renames
            for i in renames:
                if i.name in names and i.new not in names:
                    names[i.new] = names.pop(i.name)
        for i in items:
            r = names.get(i.name)
            if i.kind == "REMOVED":
                (d.kept if r is not None else d.present).append(i)
                names.pop(i.name, None)
            elif r is not None and r.content == i.text():
                d.present.append(i)
            elif i.kind == "ADDED" and r is not None:
                d.third.append((i, r))
            elif i.kind in ("ADDED", "MODIFIED"):
                d.kept.append(i)
                # The dependency's version now stands under this name, so a later item
                # naming it is compared (r.content == i.text()) with this text, not the old one.
                names[i.name] = i.req
    return d


def default_branch(repo: str, slug: str) -> str | None:
    """The name of slug's default branch, as GitHub gives it, or None when gh
    fails. A clone's origin/HEAD, which default_base reads, can name an
    earlier default: git sets it at the clone, and a plain fetch keeps it."""
    try:
        return json.loads(gh(repo, "repo", "view", slug, "--json", "defaultBranchRef"))["defaultBranchRef"]["name"]
    except (StackError, ValueError, KeyError, TypeError):
        return None


def lacks_result(dep: Dep, default: str | None) -> str:
    """The error for a merged dependency whose change the tree being checked
    holds neither open nor archived. default is the default branch's name, or
    None when GitHub did not give it.

    It names the branch to merge to get the change. A pull request stacked on
    another may have merged into that one's branch, and then the default
    branch lacks the change too until that branch merges into it.

    Merging brings nothing when the change was folded into another or deleted
    unarchived, so the error also says which `Builds on:` line to delete in
    that case. spec-check reads a dependency's lines from its pull request's
    head commit, which stays as it is once that pull request is merged or
    closed. A line there can only be deleted in another pull request, which
    the checked change must then name."""
    where, advice = "", f"Merge {dep.into} into your branch"
    if default and dep.into != default:
        where = f" into the branch {dep.into}"
        advice += f", or merge {default} once {dep.into} has merged into it"
    line = f"the `{dep.declaration}` line"
    delete = f"delete {line} from this change's proposal.md instead"
    if dep.inherited:
        above = dep.route[-2]
        delete = f"delete {line} from {above.change}'s proposal.md instead"
        if above.state != "OPEN":
            delete = (f"{line} must go from {above.change}'s proposal.md. #{above.number} is no longer open, so in "
                      f"this change's proposal.md name the pull request that deletes it, as `Builds on: "
                      f"{above.change} ({above.slug}#<number>)`, opening one if there is none")
    return (f"#{dep.number} has merged{where}, but this branch does not hold its result: {dep.change} is neither "
            f"open under openspec/changes/ nor archived there since #{dep.number}'s deltas were written. {advice}. "
            f"If {dep.change} was folded into another change or removed without being archived, {delete}")


def copies_differ(dep: Dep) -> str:
    """The check for a merged dependency that the tree being checked holds
    open with other deltas than its pull request's."""
    return (f"#{dep.number} has merged, but the deltas in openspec/changes/{dep.change}/ here differ from "
            f"#{dep.number}'s, and this check used #{dep.number}'s. If your branch is behind the default branch, "
            f"merge that. If a later pull request edited {dep.change}, name that one in this change's proposal.md, "
            f"as `Builds on: {dep.change} ({dep.slug}#<number>)`")


class Stack:
    """The base a stacked change is checked against: the requirements of the
    tree's specs, as they read once stack_onto has archived the change's
    dependencies into a scratch copy of those specs. stack_onto skips the
    deltas already in effect there."""

    def __init__(self, corpus: Corpus):
        self.caps: dict[str, list[Req]] = {}  # capability -> [Req]
        for path, reqs in corpus.specs.items():
            self.caps.setdefault(spec_cap(path), []).extend(reqs)
        # capability -> its spec's text
        self.texts: dict[str, str] = {cast(str, spec_cap(path)): corpus.texts[path] for path in corpus.specs}
        self.gone: dict[tuple[str, str], tuple[Dep, str]] = {}  # (capability, name) -> (Dep, what it did)
        self.deps: list[Dep] = []  # the dependencies with at least one item archived
        # The dependencies archived or already in the tree. An inherited one
        # already in the tree is left out, since nothing is reported about it.
        self.loaded: list[Dep] = []
        self.tags: list[tuple[str, Any, Dep, Req | None]] = []  # (capability, normalized text, Dep, the Req of its delta that holds the text) for each text archived
        self.refusals: list[Finding] = []  # [Finding] for the stacked change's own archive (archive_own)

    def find(self, cap: str, name: str) -> Req | None:
        return next((r for r in self.caps.get(cap, []) if r.name == name), None)

    def base(self) -> list[Req]:
        return [r for reqs in self.caps.values() for r in reqs]

    def settle(self, scratch: Scratch, corpus: Corpus) -> None:
        """Reads the scratch specs as the base. A requirement holding a
        text a dependency archived is that dependency's, so messages cite
        its delta; one holding a text of the tree's specs is the tree's."""
        tree = {}
        for path, reqs in corpus.specs.items():
            for r in reqs:
                tree.setdefault((spec_cap(path), r.content), r)
        tags = {(cap, text): (dep, r) for cap, text, dep, r in self.tags}
        self.caps = {}
        self.texts = scratch.texts()
        for cap, reqs in scratch.caps().items():
            out = self.caps.setdefault(cap, [])
            for r in reqs:
                text = r.content
                if (cap, text) in tags:
                    dep, theirs = tags[(cap, text)]
                    out.append(theirs.restated(name=r.name, cap=cap, dep=dep))
                elif (cap, text) in tree:
                    out.append(tree[(cap, text)].restated(name=r.name, cap=cap))
                else:
                    out.append(r.restated(cap=cap))


def same_text(a: str, b: str) -> bool:
    """Whether two texts match, ignoring line endings and surrounding blank
    space."""
    return "\n".join(a.splitlines()).strip() == "\n".join(b.splitlines()).strip()


def change_deltas(corpus: Corpus, change: str) -> dict[str, str]:
    """{capability: rel path} of change's delta specs in corpus, as `openspec
    archive` finds them: openspec/changes/<change>/specs/<capability>/spec.md
    only, never a sibling such as v2-spec.md. Every reader of a stacked
    change's deltas goes through this."""
    return {delta_rel(rel): rel for rel in sorted(corpus.changes.get(change, {}))}


def same_deltas(dep: Dep, mine: dict[str, str]) -> bool:
    """Whether mine, {capability: delta spec text}, are dep's deltas."""
    return bool(dep.deltas) and set(mine) == set(dep.deltas) and all(
        same_text(mine[c], dep.deltas[c]) for c in mine)


def archived_here(repo: str, dep: Dep, corpus: Corpus) -> bool:
    """Whether the tree being checked has archived dep's change: whether its
    archive has a <date>-<name> directory, with the same deltas unless dep's
    pull request has merged, since a merged change may be edited before it is
    archived. Any branch may have archived it: its pull request's, that of a
    change built on it, or the base branch.

    A directory dated before the change's deltas were written is an older
    change's, which may even have the same deltas: a change that was undone
    can be proposed again. The author date says when they were written, since
    a rebase keeps it. OpenSpec's date may be a day off the author's, by time
    zone.

    Don't take an archive for an older change's because the pull request's own
    branch has it too: that branch may have merged main after this same change
    was archived there."""
    home = pathlib.Path(corpus.root, "openspec", "changes", "archive")
    if not home.is_dir() or dep.tree is None:
        return False
    written = ""
    for where in (f"openspec/changes/{dep.change}", dep.dir):  # dep.dir may be the archive it moved to
        written = written or git(repo, "log", "-1", "--format=%at", "--no-renames", "--diff-filter=A", dep.tree,
                                 "--", f"{where}/specs").stdout.strip()
    since = datetime.datetime.fromtimestamp(int(written or 0), datetime.timezone.utc) - datetime.timedelta(days=1)
    dated = [home / name for name in archives_of([p.name for p in home.iterdir()], dep.change)
             if name[:10] >= since.strftime("%Y-%m-%d")]
    if dep.state == "MERGED":
        return any(any(d.rglob("*.md")) for d in dated)
    return any(same_deltas(dep, {p.parent.relative_to(d / "specs").as_posix():
                                 p.read_text(encoding="utf-8", errors="replace")
                                 for p in (d / "specs").rglob("spec.md")})
               for d in dated)


def unreadable_delta(dep: Dep) -> str | None:
    """A capability whose delta has text but nothing `openspec show` reads,
    or None. Without this check, such a delta would be left out of the
    stack silently."""
    found = items_of(dep)
    return next((cap for cap, text in sorted(dep.deltas.items())
                 if text.strip() and not found.get(cap)), None)


def rests_on(dep: Dep, deps: list[Dep]) -> set[str]:
    """The names of the changes dep builds on, directly or through another
    of deps."""
    by_name, todo = {d.change: d for d in deps}, [dep]
    seen: set[str] = set()
    while todo:
        for own in todo.pop().own_deps:
            if own.change not in seen:
                seen.add(own.change)
                if own.change in by_name:
                    todo.append(by_name[own.change])
    return seen


def resolve_deps(change: str, deps: list[Dep], repo: str, corpus: Corpus, stop: Stop) -> list[Dep]:
    """The dependencies of change that can be read (read_dep), each after the
    changes it builds on. deps is what change's own lines name. Each
    dependency's own lines are followed in turn, in the order written, unless
    in_tree says that stack_onto does not archive it. A dependency is known by
    its name and read once. When change's own lines name it, its pull request
    is the one they give; otherwise it is the one on the line that first led
    to it. stop reports a dependency that cannot be read, an unreadable
    `Builds on:` line in a dependency's proposal, and lines that lead from a
    change back to it."""
    direct = {d.change: d for d in deps}
    infos: Infos = {}
    seen: set[str] = set()
    order: list[Dep] = []

    def follow(lines: list[Dep], route: list[Dep]) -> None:
        """Follows lines, which are those of the last dependency in route
        (a path as in Dep.route), or of the checked change when route is
        empty."""
        names = [change] + [d.change for d in route]
        for line in lines:
            if line.change in names:
                start = names.index(line.change)
                loop = " -> ".join(names[start:] + [line.change])
                stop(route[:max(start, 1)] or [line],
                     f"following `Builds on:` lines from here leads back to {line.change}: {loop}. "
                     "One of these changes must not build on the next")
                continue
            if line.change in seen:
                continue
            seen.add(line.change)
            dep = direct.get(line.change, line)
            here = route + [dep]
            if line.change not in direct:
                dep.route = here
            try:
                read_dep(repo, dep, corpus, infos)
            except StackError as e:
                stop(dep.route, str(e))
                continue
            if not in_tree(dep):
                for n, text in dep.unread_lines:
                    stop(dep.route, f"cannot read line {n} of its proposal.md, `{text}`; it must be "
                                    f"written as `{BUILDS_ON_SYNTAX}`, at the start of a line")
                follow(dep.own_deps, here)
            order.append(dep)

    follow(deps, [])
    return order


def build_stack(change: str, corpus: Corpus,
                repo: str) -> tuple[Stack | None, list[Finding], bool]:
    """(Stack or None, [Finding], complete) for one change. The stack is None
    only when the proposal has no `Builds on:` line at all, readable or not.

    resolve_deps reads every dependency from its pull request's branch and
    orders them; stack_onto archives or judges each in that order. Once the
    stack is complete, the change itself is archived into a copy of the
    scratch specs (archive_own); its refusals wait in stack.refusals.

    A finding about a dependency is at the change's own line that names it,
    or that led to it, and names each change on the way (Dep.route).

    complete is False, with an error saying why, when the stack could not be
    built in full: a line could not be read or names a change a
    second time, lines loop, the CLI is missing, or a dependency could not
    be read, judged or archived."""
    path = f"openspec/changes/{change}/proposal.md"
    lines, unread = builds_on(corpus.texts.get(path, ""))
    if not lines and not unread:
        return None, [], True
    findings = [Finding(path, n, "error", "stack",
                        f"cannot read this line; write it as `{BUILDS_ON_SYNTAX}`, "
                        "at the start of a line, one dependency per line") for n, _ in unread]
    deps: list[Dep] = []
    for dep in lines:
        if any(d.change == dep.change for d in deps):
            findings.append(Finding(path, dep.line, "error", "stack",
                                    f"{dep.label}: {dep.change} is listed twice"))
        else:
            deps.append(dep)

    def stop(route: list[Dep], why: str, severity: str = "error", kind: str = "stack") -> None:
        labels = ", which builds on ".join(d.label for d in route)
        findings.append(Finding(path, route[0].line, severity, kind, f"{labels}: {why}"))

    def failed() -> Finding | None:
        return next((f for f in findings if f.severity == "error"), None)

    stack = Stack(corpus)
    if deps and corpus.missing:
        findings.append(Finding(path, deps[0].line, "error", "stack",
                                f"not run: {corpus.missing}. A change with `Builds on:` lines is "
                                "checked against its dependencies archived by `openspec archive` "
                                "(npm install -g @fission-ai/openspec)"))
    else:
        order = resolve_deps(change, deps, repo, corpus, stop)
        if not failed():
            with tempfile.TemporaryDirectory(prefix="spec-check-stack-") as tmp:
                scratch = Scratch(corpus.root, tmp)
                stack_onto(corpus, stack, order, scratch, stop, repo)
                if not failed():
                    stack.settle(scratch, corpus)
                    stack.refusals = archive_own(change, corpus, Scratch(scratch.root, tmp), stacked=True)
    error = failed()
    if error:
        error.message += ("; duplicate and drift checks did not run for this change, which "
                          "is checked against main plus every dependency or not at all")
    return stack, findings, error is None


# The refusals `openspec archive` gives for one delta spec (OpenSpec 1.16.1,
# dist/core/specs-apply.js, buildUpdatedSpec). Each names the capability;
# only REFUSAL also names one requirement of the delta. A requirement under
# an unrecognized `## ... Requirements` section, refused from 1.16.1, gives
# the CAP_REFUSAL form "<capability> validation failed - ...".
REFUSAL = re.compile(r'^(\S+) (RENAMED|REMOVED|MODIFIED|ADDED) failed for header '
                     r'"### Requirement: (.*?)"(?: -|$)')
CAP_REFUSAL = re.compile(r"^(\S+?)(?::| validation failed -) ")
NO_SPEC = "target spec does not exist"
NO_OPERATIONS = re.compile(r"^Delta parsing found no operations for (\S+?)\. ")


def refusal_place(said, items):
    """(capability or None, line, requirement name or None) of one refusal
    of a change's own archive (archive_own). The line is that of the requirement
    the refusal is about, or 0 when it is about the capability's delta as a
    whole. A refusal that a capability has no spec names no requirement.
    It is placed at the delta's first rename or modification, since
    OpenSpec allows those only on a spec that exists. For a stacked change,
    check_drift reports an error at that line too, so run_checks drops the
    refusal there."""
    m = REFUSAL.match(said)
    if m:
        # The CLI quotes the name unescaped, and a name may itself hold
        # `" -`, so the regex's name can be cut short. The name is the
        # longest of the delta's own names that the message quotes in full.
        cap, kind, name = m.groups()
        hits = [(len(n), i.line, n) for i in items.get(cap, []) if i.kind == kind for n in (i.name, i.new)
                if n is not None and said.startswith(f'{cap} {kind} failed for header '
                                                     f'"### Requirement: {n}" - ')]
        if hits:
            _, line, name = max(hits, key=lambda h: h[0])
            return cap, line, name
        return cap, 0, name
    m = CAP_REFUSAL.match(said) or NO_OPERATIONS.match(said)
    cap = m.group(1) if m and m.group(1) in items else None
    if cap and NO_SPEC in said:
        first = next((i for i in items[cap] if i.kind in ("RENAMED", "MODIFIED")), None)
        if first:
            return cap, first.line, first.name
    return cap, 0, None


def archive_own(change, corpus, copy, stacked):
    """[Finding] for the change itself, archived verbatim with `openspec
    archive` into copy. For a stacked change, copy holds the tree's specs
    with its open dependencies archived into them; otherwise it holds the
    tree's specs alone. The caller must never pass the specs the stack's
    duplicate and drift checks read (Stack.caps) as copy: those checks read
    the specs as they were before the change.

    The list returned holds, in this order:
    - a no-spec error at each removal from a capability with no spec in
      copy. For a stacked change, run_checks drops it when check_drift
      reports the same line;
    - an archive error for each refusal, in the delta file of the
      capability it names, at the requirement it is about or at line 0
      (refusal_place), quoting the CLI;
    - check_purposes's findings.

    The no-spec scan and check_purposes both run before the archive,
    because the archive gives every capability the change creates a spec in
    copy."""
    rels = change_deltas(corpus, change)
    files = {cap: corpus.texts[rel] for cap, rel in rels.items()}
    proposal = corpus.texts.get(f"openspec/changes/{change}/proposal.md")
    purposes = check_purposes(change, corpus, rels, copy)
    # `openspec archive` refuses a modification or rename in a capability
    # with no spec, but skips a removal there with only a warning.
    out = [Finding(rels[cap], i.line, "error", "no-spec",
                   f'"{i.name}" in {cap}: no spec named {cap} exists, so there is nothing to remove; '
                   "`openspec archive` would skip this removal with only a warning")
           for cap, items in sorted(corpus.items.get(change, {}).items())
           if not os.path.lexists(os.path.join(copy.root, "openspec", "specs", cap, "spec.md"))
           for i in items if i.kind == "REMOVED"]
    for said in copy.archive_files(change, files, proposal):
        cap, line, name = refusal_place(said, corpus.items.get(change, {}))
        rel = rels.get(cap) or next(iter(rels.values()))
        what = f'"{name}" in {cap}' if name else (cap or "this change")
        if stacked:
            why = (f"`openspec archive` refuses this change on top of what it builds on: "
                   f"{said.rstrip('.')}; write this change against what it builds on now")
        else:
            why = (f"`openspec archive` would refuse this change on the specs it is checked "
                   f"against: {said.rstrip('.')}")
        out.append(Finding(rel, line, "error", "archive", f"{what}: {why}"))
    return out + purposes


# `openspec archive` (OpenSpec 1.16.0, dist/core/specs-apply.js,
# buildUpdatedSpec) uses a delta's `## Purpose` only when the delta creates
# the spec, and ignores it for a spec that exists. When a new spec's delta
# has no Purpose, an empty one, or one that would leave the spec unreadable,
# archive writes "TBD - created by archiving change <change>. Update Purpose
# after archive.", and nobody goes back to replace it. OpenSpec builds that
# sentence from PURPOSE_PLACEHOLDER_PREFIX and PURPOSE_PLACEHOLDER_SUFFIX in
# dist/core/validation/constants.js.
#
# The three strings after MIN_PURPOSE_LENGTH are the fixed parts of the
# archive warning and validate messages that check_purposes matches, as OpenSpec
# 1.16.0 prints them. If OpenSpec rewords one, check_purposes stops
# reporting that case, with no error of its own.
#
# OpenSpec's MIN_PURPOSE_LENGTH, from the same file. It appears only in
# messages: validate decides whether a Purpose is too brief.
MIN_PURPOSE_LENGTH = 50
UNREADABLE_PURPOSE = " - delta Purpose ignored (it would leave the new spec unreadable)"
PLACEHOLDER_PURPOSE = "Purpose section is still a placeholder"
BRIEF_PURPOSE = "Purpose section is too brief"


def mask_html_comments(text):
    """text with each `<!-- ... -->` blanked out, line breaks kept, as
    OpenSpec's maskHtmlComments does: `--!>` also closes a comment, and one
    never closed runs to the end of the text."""
    out, at = [], 0
    while True:
        start = text.find("<!--", at)
        if start < 0:
            return "".join(out) + text[at:]
        out.append(text[at:start])
        ends = [e + n for e, n in ((text.find("-->", start + 4), 3), (text.find("--!>", start + 4), 4))
                if e >= 0]
        end = min(ends) if ends else len(text)
        out.append(re.sub(r"[^\n]", " ", text[start:end]))
        at = end


# OpenSpec's fence rule for the Purpose (dist/core/parsers/code-fence.js):
# any indentation opens or closes a fence, with no list-item or blockquote
# handling. markdown_lines follows CommonMark instead, and must not be used
# to read a Purpose: the two disagree on a fence in a list item closed at
# column 0.
#
# Every pattern here uses JavaScript's character classes, not Python's:
# - JS_SPACE is JavaScript's \s, which is also what its trim() strips.
#   Python's \s and strip() differ: they leave out a byte-order mark, and
#   take in \x1c-\x1f and \x85.
# - JavaScript's `.` stops at U+2028 and U+2029, so `.*` is written
#   `[^\n\r\u2028\u2029]*`.
# - OpenSpec's case-insensitive /i folds ASCII letters only, so
#   OPENSPEC_PURPOSE spells out both cases. Python's re.I would also take
#   `ſ` for `s`.
JS_SPACE = ("\t\n\v\f\r \u00a0\u1680\u2000\u2001\u2002\u2003\u2004\u2005\u2006"
            "\u2007\u2008\u2009\u200a\u2028\u2029\u202f\u205f\u3000\ufeff")
_S = f"[{JS_SPACE}]"
# A delta read as OpenSpec's parseDeltaSpec reads it (delta_requirements): a
# section runs from its `## ` heading, whose trimmed title it compares
# ignoring case, to the next one; a removed requirement is a heading or a
# bullet holding one.
_DOT = "[^\n\r\u2028\u2029]"  # JavaScript's `.`
H2 = re.compile(rf"^##{_S}+({_DOT}+)$")
_REQUIREMENT = "[Rr][Ee][Qq][Uu][Ii][Rr][Ee][Mm][Ee][Nn][Tt]"
DELTA_TITLE = re.compile(rf"^###{_S}*{_REQUIREMENT}:{_S}*({_DOT}+){_S}*$")
REMOVED_BULLET = re.compile(rf"^{_S}*[-*+]{_S}*`?###{_S}*Requirement:{_S}*({_DOT}+?)`?{_S}*$")
DELTA_FROM = re.compile(rf"^{_S}*[-*+]?{_S}*FROM:{_S}*`?###{_S}*Requirement:{_S}*({_DOT}+?)`?{_S}*$")
DELTA_TO = re.compile(rf"^{_S}*[-*+]?{_S}*TO:{_S}*`?###{_S}*Requirement:{_S}*({_DOT}+?)`?{_S}*$")
OPENSPEC_FENCE = re.compile(rf"^{_S}*(`{{3,}}|~{{3,}})([^\n\r\u2028\u2029]*)")
OPENSPEC_FENCE_CLOSE = re.compile(rf"^{_S}*(`{{3,}}|~{{3,}}){_S}*$")
OPENSPEC_PURPOSE = re.compile(rf"^##{_S}+[Pp][Uu][Rr][Pp][Oo][Ss][Ee]{_S}*$")
OPENSPEC_SECTION = re.compile(rf"^##{_S}+")


def openspec_fence_mask(lines):
    """For each line, whether OpenSpec's buildCodeFenceMask counts it inside
    a fenced block, fence lines included."""
    mask, active = [], None
    for line in lines:
        if active is None:
            m = OPENSPEC_FENCE.match(line)
            if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
                active = (m.group(1)[0], len(m.group(1)))
            mask.append(active is not None)
            continue
        mask.append(True)
        m = OPENSPEC_FENCE_CLOSE.match(line)
        if m and m.group(1)[0] == active[0] and len(m.group(1)) >= active[1]:
            active = None
    return mask


def delta_purpose(text):
    """(line of the `## Purpose` header or 0, its body or None) for one spec
    or delta, as OpenSpec's extractPurposeSection reads it.

    The header and the section's end are found with code fences and HTML
    comments blanked out, and so is whether the section holds any prose:
    with none, the body is None. The body returned is the section's lines
    as written, comments and fences included, so that two Purposes compare
    as archive compares them. A byte-order mark before `## Purpose` on the
    first line hides the header, as it does from OpenSpec."""
    original = normalize_line_endings(text).split("\n")
    masked = mask_html_comments("\n".join(original)).split("\n")
    fenced = openspec_fence_mask(masked)
    start = next((i for i, line in enumerate(masked)
                  if not fenced[i] and OPENSPEC_PURPOSE.match(line)), None)
    if start is None:
        return 0, None
    end = next((i for i in range(start + 1, len(masked))
                if not fenced[i] and OPENSPEC_SECTION.match(masked[i])), len(masked))
    if not "\n".join(masked[i] for i in range(start + 1, end) if not fenced[i]).strip(JS_SPACE):
        return start + 1, None
    return start + 1, "\n".join(original[start + 1:end]).strip(JS_SPACE)


def existing_purpose(path):
    """The Purpose body of the spec at path (delta_purpose), or None when it
    has none or cannot be read."""
    try:
        with open(path, encoding="utf-8", errors="replace") as fh:
            return delta_purpose(fh.read())[1]
    except OSError:
        return None


def check_purposes(change, corpus, rels, copy):
    """[Finding] of kind `purpose` for change's delta specs ({capability:
    rel path}), judged against copy before the change is archived into it.

    A capability is created by the change when copy has no spec for it. Its
    delta is an error unless `openspec archive` would carry its `## Purpose`
    into the new spec and `openspec validate --strict` would accept it
    there. Both are asked of the real CLI: the change's deltas for the new
    capabilities are archived into an empty specs directory, and the specs
    it writes are validated.

    When copy already has a spec for the capability, from main or a
    dependency, archive ignores the delta's Purpose. A check says so, unless
    the two bodies are the same after JavaScript's trim(): archive does not
    warn about that case."""
    out, created = [], {}
    for cap, rel in rels.items():
        line, body = delta_purpose(corpus.texts[rel])
        prose = body is not None
        target = os.path.join(copy.root, "openspec", "specs", cap, "spec.md")
        if not os.path.lexists(target):
            created[cap] = (rel, line, prose)
        elif prose and os.path.isfile(target) and body != existing_purpose(target):
            # A spec.md that is not a file makes archive refuse the change,
            # which archive_own reports; there is no Purpose to point to.
            where = (f"edit openspec/specs/{cap}/spec.md directly"
                     if f"openspec/specs/{cap}/spec.md" in corpus.specs
                     else "edit it in the change this one builds on that creates it")
            out.append(Finding(rel, line, "check", "purpose",
                               f"{cap} already exists, so `openspec archive` will ignore this "
                               f"`## Purpose`: it reads a delta's Purpose only when it creates "
                               f"the capability. To change {cap}'s Purpose, {where}"))
    if not created:
        return out
    judged = {}  # capability -> ([archive's warnings], [validate's messages on its Purpose])
    unread = {}  # capability -> what validate said when its output could not be read
    groups = [sorted(created)]
    while groups:
        caps = groups.pop()
        probe = Scratch(corpus.root, copy.parent, specs=False)
        if probe.archive_files(change, {cap: corpus.texts[created[cap][0]] for cap in caps}):
            # archive_own reports the refusal. It may be about one delta
            # only, so each capability is tried alone.
            if len(caps) > 1:
                groups += [[cap] for cap in caps]
            continue
        _, data, tail = openspec_json(probe.root, "validate", "--specs", "--strict", "--json",
                                      "--no-interactive")
        items = {i.get("id"): i for i in (data or {}).get("items", []) if isinstance(i, dict)}
        for cap in caps:
            if data is None:
                unread[cap] = tail
                continue
            issues = items.get(cap, {}).get("issues", [])
            judged[cap] = (probe.warnings, [str(i.get("message", "")) for i in issues
                                            if isinstance(i, dict) and i.get("path") == "overview"])
    for cap, tail in sorted(unread.items()):
        rel, line, _ = created[cap]
        out.append(Finding(rel, line, "check", "purpose",
                           f"{change} creates {cap}, and whether `openspec archive` would give it a "
                           f"real Purpose was not checked: `openspec validate` said {tail}"))
    placeholder = f'"TBD - created by archiving change {change}. Update Purpose after archive."'
    for cap, (warnings, issues) in sorted(judged.items()):
        rel, line, prose = created[cap]
        if any(w.startswith(cap + UNREADABLE_PURPOSE) for w in warnings):
            why = (f"`openspec archive` would not use its `## Purpose`, because carried into the "
                   f"new spec it would leave that spec unreadable (an HTML comment, a heading or "
                   f"an unclosed code fence in it), and would write the placeholder {placeholder} "
                   f"instead")
        elif any(m.startswith(PLACEHOLDER_PURPOSE) for m in issues):
            if not line:
                why = (f"its delta has no `## Purpose` that `openspec archive` reads, so archive would write the "
                       f"placeholder {placeholder} as its Purpose")
            elif not prose:
                why = (f"its `## Purpose` is empty, so `openspec archive` would write the placeholder "
                       f"{placeholder} as its Purpose")
            else:
                why = ("its `## Purpose` is a placeholder (a `TBD` or `TODO` marker, or the sentence "
                       "`openspec archive` writes), which archive would copy into the new spec")
        elif any(m.startswith(BRIEF_PURPOSE) for m in issues):
            why = (f"its `## Purpose` is under {MIN_PURPOSE_LENGTH} characters: `openspec archive` "
                   f"would carry it into the new spec, and `openspec validate --strict` would report "
                   f"it there as too brief")
        else:
            continue
        out.append(Finding(rel, line, "error", "purpose",
                           f"{change} creates {cap}, and {why}. Write what {cap} is for under "
                           f"`## Purpose` in this delta, in {MIN_PURPOSE_LENGTH} characters or "
                           f"more: archive takes a new capability's Purpose only from its delta"))
    return out


def archive_alone(change, corpus):
    """([Finding], status) for a change with no `Builds on:` line: the change
    alone, archived into a scratch copy of the tree's specs (archive_own).
    Without an OpenSpec CLI of OPENSPEC_SINCE or later, the status says the
    archive was not run."""
    if corpus.missing:
        return [], f"not run: {corpus.missing}"
    with tempfile.TemporaryDirectory(prefix="spec-check-archive-") as tmp:
        refusals = archive_own(change, corpus, Scratch(corpus.root, tmp), stacked=False)
    return refusals, "refused" if any(f.kind == "archive" for f in refusals) else "passed"


def read_dep(repo: str, dep: Dep, corpus: Corpus, infos: Infos) -> None:
    """Reads dep from its pull request (load_dep) and notes whether the tree
    being checked has its change open, archived or neither. infos holds
    pr_info's result for each pull request read so far. Raises StackError."""
    pr = (dep.slug.lower(), dep.number)
    if pr not in infos:
        infos[pr] = pr_info(repo, dep)
    dep.archive = own_change(repo, dep, infos[pr])
    load_dep(repo, dep, infos[pr], corpus.paths)
    items, err = read_deltas({cap: (dep.spec_path(cap), text) for cap, text in dep.deltas.items()}, dep)
    if err:
        raise StackError(f"`openspec show` cannot read its deltas: {err}")
    dep.items = items
    dep.open_here = bool(corpus.files_of(dep.change))
    mine = {cap: corpus.texts[rel] for cap, rel in change_deltas(corpus, dep.change).items()}
    dep.differs_here = dep.open_here and mine != dep.deltas and not same_deltas(dep, mine)
    dep.archived = archived_here(repo, dep, corpus)
    cap = unreadable_delta(dep)
    if cap:
        raise StackError(f"its delta for {cap} holds nothing `openspec show` reads")


APPLIED_TO = "the specs it is applied to (your branch's, plus the dependencies before it)"


def stack_onto(corpus: Corpus, stack: Stack, order: list[Dep], scratch: Scratch, stop: Stop,
               repo: str) -> None:
    """Applies order (resolve_deps's dependencies) to stack, archiving into
    scratch, and stops at the first error.

    A dependency the tree has archived (Dep.archived) is not applied,
    whatever its pull request's state: a `check`-level finding says its
    `Builds on:` line is stale. A merged one that the tree holds neither
    archived nor open is an error saying which branch to merge
    (lacks_result). For that error, the specs are not searched for what the
    dependency did: a later change may have reworded, renamed or removed any
    of it.

    For any other dependency, decide finds the deltas already in effect in
    the scratch specs, such as an added requirement that is there with the
    same text. Those are skipped, since archiving them again would do nothing
    or be refused. One `openspec archive` run archives the rest, except a
    requirement it adds that the specs hold with another text: that gets a
    drift check showing both. When all of its deltas are skipped, a `check`
    says the `Builds on:` line is stale. When only some are, a `check` names
    each. An inherited dependency, one the change's own proposal does not
    name, gets neither check when all of its deltas are skipped, since the
    change has no line to remove.

    When a merged dependency's change is still open in the tree, and its
    deltas there differ from the pull request's, a `check` says so
    (copies_differ). It comes first, because the difference may be why
    `openspec archive` then refuses the pull request's deltas."""
    # (its dependency, its capability, its content, what the item did) of each text archived
    put: list[tuple[Dep, str, Any, str]] = []
    for dep in order:
        d = None
        if in_tree(dep):
            if not dep.archived:
                stop(dep.route, lacks_result(dep, default_branch(repo, dep.slug)))
                return
        else:
            if dep.state == "MERGED" and dep.differs_here:
                stop(dep.route, copies_differ(dep), "check")
            d = decide(dep, scratch.caps())
            refused = scratch.archive(dep.change, d.kept, dep.proposal)
            if refused:
                stop(dep.route, f"its deltas do not fit {APPLIED_TO}: `openspec archive` refused them: {refused}")
                return
        for cap, items in items_of(dep).items():
            for i in items:
                if i.kind == "RENAMED" and i.name != i.new:
                    stack.gone[(cap, i.name)] = (dep, f'renames to "{i.new}"')
                elif i.kind == "REMOVED":
                    stack.gone[(cap, i.name)] = (dep, "removes")
        if dep.inherited and (d is None or not d.kept and not d.third):
            continue
        stack.loaded.append(dep)
        closed = f"#{dep.number} was closed without merging, so its change may never land"
        if d is None:
            stop(dep.route, (f"#{dep.number} has merged, and its result is already in the tree checked here"
                             if dep.state == "MERGED" else "the tree checked here has already archived it") +
                 f": remove the `{dep.declaration}` line", "check")
            if dep.state == "CLOSED":
                stop(dep.route, closed, "check")
            continue
        if d.kept:
            stack.deps.append(dep)
        # When a dependency overwrites a text an earlier one archived,
        # without building on that earlier one, the earlier version drops
        # out of the base with no error, so a check says so. After each
        # archive run, every text archived so far is looked for in the
        # scratch specs by text, not by name.
        now = scratch.caps()
        hits: dict[str, tuple[Dep, list[str]]] = {}  # earlier label -> (earlier Dep, [what it did])
        for entry in list(put):
            earlier, cap, text, what = entry
            if any(r.content == text for r in now.get(cap, [])):
                continue
            put.remove(entry)
            if earlier.change not in rests_on(dep, order):
                hits.setdefault(earlier.label, (earlier, []))[1].append(what)
        for earlier, whats in hits.values():
            stop(dep.route, f"archived after {earlier.label} without building on it, it replaces or removes "
                            f"what {earlier.change} did ({'; '.join(whats)}), so {earlier.change}'s version "
                            f"is left out: check that {dep.change}'s text includes what this change needs "
                            f"from {earlier.change}", "check")
        for i in d.kept:
            if i.kind in ("ADDED", "MODIFIED"):
                put.append((dep, i.cap, i.text(), i.what))
                stack.tags.append((i.cap, i.text(), dep, i.req))
        if dep.state == "CLOSED":
            stop(dep.route, closed, "check")
        for item, r in d.third:
            stop(dep.route, f'it adds "{item.name}" to {item.cap}, but {APPLIED_TO} already hold it with '
                            f'another text, which is kept. Kept: "{plain(r)}" '
                            f'{dep.change}: "{plain(item.req)}"', "check", "drift")
        present = [i.what for i in d.present]
        applied = [i.what for i in d.kept]
        if present and not applied and not d.third:
            # The change's line for dep may be its only route to one of dep.own_deps that it also needs.
            needless = {other.change for other in order if other.archived or not other.inherited}
            instead = ", ".join(f"`{own.declaration}`" for own in dep.own_deps if own.change not in needless)
            stop(dep.route, f"every delta it holds is already in {APPLIED_TO}: remove the `{dep.declaration}` line" +
                 (f", and put in its place any of these that this change needs: {instead}" if instead else ""), "check")
        elif present:
            stop(dep.route, f"some of its deltas are already in {APPLIED_TO} and were skipped (" +
                 "; ".join(present) + ")" +
                 ("; the rest were applied (" + "; ".join(applied) + ")" if applied else "") +
                 ("; those specs have a different version of " +
                  "; ".join(f'"{i.name}" in {i.cap}' for i, _ in d.third) + ", which was kept"
                  if d.third else ""),
                 "check")


def stale_sentences(r, dep, cap, current, repo):
    """(line, sentence, [the dependency's new sentences]) for each sentence
    of r, the stacked change's version of a requirement, whose wording dep
    has changed. current is dep's requirement as its delta for cap states
    it now. Each earlier text of that requirement in dep's history is
    compared with current. A sentence of r counts when an earlier text has
    it, current does not, and current has a sentence that both the earlier
    text and r lack: r kept the old wording and may have missed the new
    one. A sentence the dependency only dropped is not counted, because a
    stack is often made by moving a rule out of the dependency into the
    stacked change. This is a heuristic, so check_drift reports it as a
    check for the author to judge."""
    now = {normalize(t): t for _, t in units(current)}
    have = {normalize(t) for _, t in units(r)}
    name = current.own or current.name  # its name in dep's delta
    stale = {}  # normalized sentence r kept -> sentences dep's current text added
    for items in dep.history_items(repo, cap):
        for item in items:
            old = item.req
            if old is None or old.name != name:
                continue
            then = {normalize(t) for _, t in units(old)}
            gained = [now[k] for k in now if k not in then and k not in have]
            if gained:
                for k in (then - set(now)) & have:
                    stale.setdefault(k, [])
                    stale[k] += [t for t in gained if t not in stale[k]]
    return [(line, t, stale[normalize(t)]) for line, t in units(r)
            if normalize(t) in stale and len(normalize(t).split()) >= DUPLICATE_MIN_WORDS]


def archived_req(stack, cap, name):
    """(Dep, its requirement) for the last dependency read whose delta for
    cap adds or modifies the requirement named name, or (None, None).
    check_drift calls it when the tree already holds a requirement as the
    dependency states it: no archive run put that text in, so stack.tags
    does not name the dependency for it.
    A requirement that no dependency touches is main's own and gets no
    drift check."""
    for dep in reversed(stack.loaded):
        r = next((i.req for i in items_of(dep).get(cap, [])
                  if i.req is not None and i.name == name), None)
        if r is not None:
            return dep, r
    return None, None


def check_drift(change, corpus, stack, repo, out):
    """Each requirement the stacked change modifies, removes or renames must
    be in main plus its dependencies; one that is not is an error. A
    modified one that keeps a sentence its dependency has since replaced
    gets a check, which shows both texts and never fails the run. The
    sentence check also covers a dependency whose result the tree already
    holds, found through archived_req."""
    for cap, rel in change_deltas(corpus, change).items():
        # Read as `openspec show` reads it (read_deltas). OpenSpec applies a
        # change's renames before its modifications, so a MODIFIED name may
        # be the new side of the change's own rename.
        mine = corpus.items.get(change, {}).get(cap, [])
        own_renames = {i.new: i.name for i in mine if i.kind == "RENAMED"}
        touched = [(i.line, i.name, "modifies" if i.kind == "MODIFIED" else "removes", i.req)
                   for i in mine if i.kind in ("MODIFIED", "REMOVED")]
        touched += [(i.line, i.name, "renames", None) for i in mine if i.kind == "RENAMED"]
        for line, name, verb, r in touched:
            renamed_from = own_renames.get(name) if verb == "modifies" else None
            current = stack.find(cap, renamed_from or name)
            if current is None and renamed_from:
                continue  # the change's "renames" entry in touched reports the old name
            if current is None:
                gone = stack.gone.get((cap, name))
                if gone:
                    why = f"which {gone[0].label} {gone[1]}"
                else:
                    defined = next((d for d in stack.deps if any(
                        o.name == name and o.kind != "RENAMED"
                        for its in d.history_items(repo, cap) for o in its)), None)
                    why = (f"which an earlier version of {defined.label} defined and its current one "
                           "does not" if defined else "which neither main nor its dependencies define")
                out.append(Finding(rel, line, "error", "drift", f'{verb} "{name}" in {cap}, {why}; '
                                   "write this change against what it builds on now"))
                continue
            if verb != "modifies":
                continue
            dep, theirs = (current.dep, current) if current.dep else archived_req(stack, cap, current.name)
            if dep is None:
                continue
            for line, kept, new in stale_sentences(r, dep, cap, theirs, repo):
                out.append(Finding(rel, line, "check", "drift",
                                   f'"{name}" keeps "{kept}", which an earlier text of '
                                   f"{dep.label} had and its current text does not. "
                                   f"Its current text has instead: " +
                                   " / ".join(f'"{t}"' for t in new) +
                                   f". If this change was written against the earlier text, "
                                   f"restate it from {dep.change}'s current text"))


def add_hints(repo: str, findings: list[Finding], declared: dict[str, set[str]], seen: list[str]) -> None:
    """Appends a suggested `Builds on:` line to each duplicate of a
    requirement under openspec/specs, when an open pull request in this
    repository has a change that removes or renames that requirement. With
    the line added, the requirement is gone from the base, so the duplicate
    is no longer reported. One `gh pr list` and at
    most HINT_READS file reads per run. Any failure leaves the plain error.
    Adds the path of each delta read to seen, the paths whose names the
    report escapes, since a suggested line names the other pull request's
    change."""
    wanted = {}
    for f in findings:
        if f.retirable:
            for cap, name in f.retirable[1]:
                wanted.setdefault(cap, set()).add(name)
    if not wanted:
        return
    try:
        slug = json.loads(gh(repo, "repo", "view", "--json", "nameWithOwner"))["nameWithOwner"]
        prs = json.loads(gh(repo, "pr", "list", "--repo", slug, "--state", "open",
                            "--limit", str(HINT_PRS), "--json", "number,headRefOid,files"))
    except (StackError, ValueError, KeyError, TypeError):
        return
    reads = []
    for pr in prs if isinstance(prs, list) else []:
        for f in pr.get("files") or []:
            m = re.fullmatch(r"openspec/changes/([^/]+)/specs/(.+)/spec\.md", f.get("path", ""))
            if m and m.group(1) != "archive" and m.group(2) in wanted:
                reads.append((pr["number"], pr.get("headRefOid", ""), m.group(1), m.group(2), m.group(0)))
    retiring = {}  # (cap, name) -> [(change, number)]
    for number, oid, change, cap, path in reads[:HINT_READS]:
        seen.append(path)
        try:
            text = gh(repo, "api", "-H", "Accept: application/vnd.github.raw",
                      f"repos/{slug}/contents/{urllib.parse.quote(path)}?ref={oid}")
        except StackError:
            continue
        for name in retired_names(cap, text) & wanted[cap]:
            retiring.setdefault((cap, name), []).append((change, number))
    for f in findings:
        if not f.retirable:
            continue
        change, matched = f.retirable
        lines = []
        for cap, name in matched:
            for dep_change, number in retiring.get((cap, name), []):
                line = f"Builds on: {dep_change} ({slug}#{number})"
                if dep_change != change and dep_change not in declared.get(change, ()) \
                        and line not in lines:
                    lines.append(line)
                    retired = name
        if lines:
            f.message += (f'. An open pull request removes or renames "{retired}": if this change '
                          "applies on top of it, add " + " or ".join(f"`{l}`" for l in lines) +
                          " to its proposal.md (spec-check's SKILL.md, \"Stacked changes\")")


# OpenSpec's note on a `### ` heading in a delta that is not a requirement
# header. spec-check adds what to write instead (stray_advice).
STRAY = re.compile(r'^Header "### (.*)" in (ADDED|MODIFIED) Requirements is not a '
                   r'"### Requirement:" header', re.I)


def run_validate(root, change, known=None):
    """`openspec validate --strict`, as findings plus a status line. Each
    issue is relayed with OpenSpec's own line and message. known is as
    stray_advice takes it."""
    missing = openspec_missing()
    if missing:
        return [], f"not run: {missing}"
    args = ["validate", "--strict", "--json", "--no-interactive"]
    args += [change, "--type", "change"] if change else ["--specs"]
    rc, data, tail = openspec_json(root, *args)
    if rc is None:
        return [], f"not run: {tail}"
    if data is None:
        return [], f"not read: exit {rc}, {tail}"
    found = []
    texts = {}  # rel path -> Lines of a delta with a stray heading, or None
    for item in data.get("items", []):
        for issue in item.get("issues", []):
            where, message = issue.get("path", ""), issue.get("message", "")
            if change:
                home = f"openspec/changes/{change}"
                p = f"{home}/specs/{where}" if where.endswith(".md") else home
            else:
                # In --specs mode the path is a place inside the spec, and the
                # item's id is the capability.
                p = f"openspec/specs/{item.get('id', '')}/spec.md"
            if where and not where.endswith(".md"):
                message = f"{message} (at {where})"
            stray = STRAY.match(message) if change and where.endswith(".md") else None
            if stray:
                if p not in texts:
                    try:
                        with open(os.path.join(root, p), encoding="utf-8", errors="replace") as fh:
                            texts[p] = Lines(fh.read())
                    except OSError:
                        texts[p] = None
                at = issue.get("line") if isinstance(issue.get("line"), int) else 0
                above = texts[p].requirement_above(at) if texts[p] else None
                message = (f"{message} " + stray_advice(where.rsplit("/", 1)[0], stray.group(1), known,
                                                        stray.group(2).upper(), above))
            # Under --strict a warning fails validation too; an INFO note never does.
            level = issue.get("level")
            sev = "error" if level == "ERROR" or (level == "WARNING" and rc != 0) else "check"
            line = issue.get("line") if where.endswith(".md") and isinstance(issue.get("line"), int) else 0
            found.append(Finding(p, line, sev, "openspec-validate", message))
    status = "passed" if rc == 0 else f"failed with {len(found)} issue(s)"
    return found, status


def default_base(repo: str) -> str:
    # origin/HEAD can name a branch a prune deleted, so every candidate must resolve.
    head = git(repo, "symbolic-ref", "-q", "--short", "refs/remotes/origin/HEAD", check=False)
    first = [head.stdout.strip()] if head.returncode == 0 and head.stdout.strip() else []
    for ref in first + ["origin/main", "origin/master", "main", "master"]:
        if git(repo, "rev-parse", "-q", "--verify", f"{ref}^{{commit}}", check=False).returncode == 0:
            return ref
    return "HEAD"


def resolve_targets(corpus: Corpus, targets: list[str]) -> tuple[list[str], bool]:
    changes: list[str] = []
    specs = False
    for t in targets or sorted(corpus.changes):
        t = t.rstrip("/")
        if t in ("specs", "openspec/specs"):
            specs = True
            continue
        name = t.split("/")[-1] if t.startswith(("openspec/changes/", "./openspec/changes/")) else t
        if name not in corpus.changes:
            raise Fatal(f"no open change named {name!r} under openspec/changes/")
        changes.append(name)
    return changes, specs


def run_checks(root, repo, base_ref, targets, validate, base_required=False, change=None):
    corpus = Corpus(root)
    changes, specs = resolve_targets(corpus, targets)
    base = Base(repo, base_ref, change)
    if not base.ok and base_required:
        raise Fatal(f"the base {base_ref!r} does not resolve to a commit")
    # change is the tree-ish read from (None for the working tree). Compute
    # the branch's changed files now: the loop below rebinds the name change
    # to each change's name. With "specs" a target, every record is checked,
    # so no list is needed.
    changed = changed_files(repo, base_ref, change) if not specs else None
    stores, store_findings = read_stores(root)
    findings, statuses, archives = list(corpus.config_findings) + store_findings, [], []
    stacks, declared, kept = [], {}, []
    main_names = {(spec_cap(p), r.name) for p, rs in corpus.specs.items() for r in rs}
    for change in changes:
        reqs = [r for rs in corpus.changes[change].values() for r in rs]
        own = []
        for cap, rel in change_deltas(corpus, change).items():
            check_renamed_blocks(rel, corpus.texts[rel], own)
            check_title_reuse(rel, corpus.texts[rel], own)
        if change in corpus.unread:
            rel = next(iter(change_deltas(corpus, change).values()), f"openspec/changes/{change}")
            own.append(Finding(rel, 0, "error", "openspec-show",
                               f"`openspec show` cannot read this change's deltas: "
                               f"{corpus.unread[change]}"))
        check_scenarios(reqs, own)
        check_rationale(reqs, corpus, own)
        # With no change named, only the changes the branch edits get length
        # checks, since one nobody is writing gains nothing from them; with no
        # merge base to compare against, every change does.
        if targets or changed is None or any(f.startswith(f"openspec/changes/{change}/") for f in changed):
            check_lengths(change, corpus, own)
        for rel in corpus.files_of(change):
            if rel.startswith(f"openspec/changes/{change}/specs/") and rel.endswith("/" + CHANGE_RECORD):
                main_rel = record_path(corpus.template, rel[len(f"openspec/changes/{change}/specs/"):
                                                            -len("/" + CHANGE_RECORD)])
                # A valid template such as openspec/<capability>/decisions.md
                # puts the record of a capability named `changes` under
                # openspec/changes/, where no main record can be; then none
                # is named.
                at = f", at {main_rel}" if record_cap(corpus.template, main_rel) else ""
                own.append(Finding(rel, 0, "error", "record",
                                   "a change holds no decision record of its own: edit the main "
                                   "record directly" + at))
        check_evolution(corpus.files_of(change), corpus, own)
        kept += apply_kept(change, corpus, own)
        stack, problems, complete = build_stack(change, corpus, repo)
        findings += own + problems
        # The specs the change is checked against, which run_validate uses
        # to advise on a heading it does not recognize, and which give the
        # requirements a Rationale entry may name: main's, or
        # main plus the dependencies once the stack is built; unknown when it
        # could not be.
        if stack is None:
            known = main_names
        elif complete:
            known = {(cap, r.name) for cap, rs in stack.caps.items() for r in rs}
        else:
            known = None
        check_records_of_change(change, corpus, findings)
        # A capability a dependency creates is this repository's own. When
        # a change has dependencies and its stack failed to build, what they
        # create is unknown, so it gets no store check, as it gets no
        # duplicate check.
        if stack is None or complete:
            held = set(stack.caps) if stack else {spec_cap(p) for p in corpus.specs}
            check_store_deltas(change, corpus, stores, held, findings)
        # A store finding says more than a refusal `openspec archive` gives
        # at the same line, so it replaces that refusal.
        store_at = {(f.path, f.line) for f in findings if f.kind == "store" and f.line}
        if stack is None:
            check_duplicates(reqs, corpus, findings)
            refusals, archived = archive_alone(change, corpus)
            findings += [f for f in refusals if (f.path, f.line) not in store_at]
        elif not complete:
            archived = f"not run: {corpus.missing}" if corpus.missing else "not run: see the stack error"
        else:
            deps = {d.change for d in stack.deps}
            declared[change] = deps
            if stack.deps:
                stacks.append((change, stack.deps))
            check_duplicates(reqs, corpus, findings, stack.base(), deps)
            check_drift(change, corpus, stack, repo, findings)
            # A requirement check_drift already reports is not reported twice.
            # A refusal at line 0 is about a whole delta file, never one
            # requirement, so nothing check_drift says covers it.
            said = {(f.path, f.line) for f in findings
                    if f.severity == "error" and f.kind == "drift"}
            findings += [f for f in stack.refusals
                         if not f.line or (f.path, f.line) not in said | store_at]
            archived = "refused" if any(f.kind == "archive" for f in stack.refusals) else "passed"
        archives.append((change, archived))
        check_citations(corpus.files_of(change), corpus, base, findings)
        if validate:
            v, status = run_validate(root, change, known)
            # OpenSpec writes a backslash in a folder's name as a `/`.
            files = corpus.files_of(change)
            named = {p.replace("\\", "/"): p for p in files}
            for f in v:
                if f.path not in files:
                    f.path = named.get(f.path, f.path)
            findings += v
            statuses.append((change, status))
    if changes and not specs:
        kept += check_main_records(corpus, base, findings, only=set().union(
            *(records_checked_with(c, corpus, changed) for c in changes)))
    if specs:
        reqs = [r for rs in corpus.specs.values() for r in rs]
        check_scenarios(reqs, findings)
        check_duplicates(reqs, corpus, findings)
        check_citations(sorted(p for p in corpus.texts if p.startswith("openspec/specs/")),
                        corpus, base, findings)
        kept += check_main_records(corpus, base, findings)
        if validate:
            v, status = run_validate(root, None)
            findings += v
            statuses.append(("openspec/specs", status))
    # A main spec `openspec show` cannot read has no requirements to check,
    # and none for a change to be checked against.
    for rel, why in sorted(corpus.unread.items()):
        if rel.startswith("openspec/specs/"):
            findings.append(Finding(rel, 0, "error" if specs else "check", "openspec-show",
                                    f"`openspec show` cannot read this spec, so no requirement "
                                    f"check read it: {why}"))
    add_hints(repo, findings, declared, corpus.paths)
    shown = f"not run: {corpus.missing}" if corpus.missing else "read"
    # The names the report escapes. corpus.paths has only files under
    # openspec/, and a finding about a citation may name any file, on the base
    # or in the branch.
    paths = [*corpus.paths, *(base.names() if base.ok else []), *base.change_names()]
    return changes, specs, findings, statuses, archives, stacks, shown, kept, paths


def print_report(changes, specs, findings, statuses, archives, stacks, shown, kept, paths, base_ref,
                 source, as_json):
    """Prints what run_checks found, as JSON or as text, and returns the
    number of errors. The text form, and not the JSON, escapes each name
    in paths (name_escaper)."""
    errors = sum(1 for f in findings if f.severity == "error")
    checks = len(findings) - errors
    if as_json:
        print(json.dumps({
            "source": source, "base": base_ref, "changes": changes, "specs": specs,
            "errors": errors, "checks": checks, "evolution_kept": len(kept),
            "findings": [f.as_dict() for f in findings],
            "kept": kept,
            "openspec_show": shown,
            "openspec_validate": {k: v for k, v in statuses},
            "openspec_archive": {k: v for k, v in archives},
            "builds_on": {c: [{"change": d.change, "repo": d.slug, "number": d.number,
                               "commit": d.tree} for d in deps] for c, deps in stacks},
        }, indent=2))
        return errors
    escape = name_escaper(paths)
    for f in findings:
        print(escape(f.text()))
    for line in kept:
        print(escape(line))
    if findings or kept:
        print()
    for change, deps in stacks:
        print(f"{escape(change)} builds on " + ", then ".join(
            f"{d.change} ({d.slug}#{d.number} at {d.tree[:12]})" for d in deps) +
            "; checked against main plus " + ("it" if len(deps) == 1 else "them"))
    if shown != "read":
        print(f"requirement checks (openspec show): {shown}")
    for what, status in archives:
        print(f"openspec archive ({escape(what)}): {status}")
    for what, status in statuses:
        print(f"openspec validate --strict ({escape(what)}): {status}")
    if not statuses:
        print("openspec validate --strict: not run (--no-validate)")
    scope = ", ".join([*map(escape, changes), *(["openspec/specs"] if specs else [])]) or "nothing"
    count = f", {len(kept)} evolution kept" if kept else ""
    print(f"spec-check: {errors} error(s), {checks} check(s){count} in {scope}; "
          f"read from {source}; citations checked against {base_ref}")
    return errors


def cmd_check(args):
    repo = repo_root(args.repo)
    base_ref = args.base or default_base(repo)
    if args.ref:
        with tempfile.TemporaryDirectory(prefix="spec-check-") as tmp:
            materialize(repo, args.ref, tmp)
            res = run_checks(tmp, repo, base_ref, args.targets, not args.no_validate,
                             bool(args.base), args.ref)
    else:
        res = run_checks(repo, repo, base_ref, args.targets, not args.no_validate,
                         bool(args.base))
    source = args.ref or "the working tree"
    errors = print_report(*res, base_ref, source, args.json)
    return 1 if errors else 0


def repo_root(path: str | None) -> str:
    out = git(path or ".", "rev-parse", "--show-toplevel", check=False)
    if out.returncode != 0:
        raise Fatal(f"not in a git repository: {os.path.abspath(path or '.')}")
    return out.stdout.strip()


# -- the trailer -----------------------------------------------------------

VALUE = re.compile(r"^✓ ([0-9a-f]{12})(?: |$)")


def is_skip(value):
    return value.strip()[:7].lower() == "skipped"


def staged_targets(repo: str) -> tuple[list[str], list[str], bool]:
    paths = git_records(repo, "diff", "-z", "--cached", "--name-only", "--no-renames", "--",
                        ":(top)openspec")
    changes: set[str] = set()
    specs = False
    for p in paths:
        parts = p.split("/")
        if parts[1:2] == ["specs"]:
            specs = True
        elif parts[1:2] == ["changes"] and len(parts) > 3 and parts[2] != "archive":
            changes.add(parts[2])
    return paths, sorted(changes), specs


# -- rounds: where the last consistency read was ---------------------------
#
# A consistency read runs once per review round, before the hand-back to a
# person that ends it; a push
# ends nothing. handback.py, the hand-back hook, judges a hand-back with
# unread_at: it blocks one that names its pull request, and takes back an
# allowlisted one after the call, while a change is unread. The read's
# record is the
# Spec-check: trailer of the round's last commit:
# `read by a fresh subagent: <change>, <change>; ...` names the changes it
# read, at that commit's tree. A commit inside a round says `read deferred to
# the round's end`. A value written before reads named their changes, `read by a
# fresh subagent; ...` with no names, read every change its commit touched.

READ_FIELD = re.compile(r"; read by (?:a fresh subagent|its author, no subagent)(?:: ([^;]*))?;")
DEFERRED = "read deferred to the round's end"
NO_READ_DUE = "no read due"
# A character that sign refuses in the name of a change or record due a read.
# A later sign looks for the name in the `Spec-check:` value, and read_record,
# which splits that value at commas and strips spaces, could change it. The
# pattern names the allowed characters, because a list of refused ones could
# miss one.
REFUSED_CHARACTER = re.compile(r"[^A-Za-z0-9_./-]")
# How many commits of history are searched for a change's last read. A read
# older than this is not found, so the change counts as never read and is
# due again.
READ_HISTORY = 1000


def touched_changes(repo: str, sha: str) -> set[str]:
    """The open changes one commit changes a file of: against its first parent,
    so a merge counts what it brought in; a root commit, against nothing."""
    parent = git(repo, "rev-parse", "-q", "--verify", f"{sha}^1", check=False)
    against = [parent.stdout.strip(), sha] if parent.returncode == 0 else ["--root", sha]
    out = git_records(repo, "diff-tree", "-z", "--no-commit-id", "--name-only", "-r", *against,
                      "--", ":(top)openspec/changes/", check=False)
    return {p.split("/")[2] for p in out if p.count("/") >= 3 and p.split("/")[2] != "archive"}


def read_record(repo: str, sha: str, tree: str, value: str) -> set[str] | None:
    """The changes covered by the consistency read that a trailer value
    records, or None when it records no read. A value not bound to its commit's tree
    records nothing."""
    m = VALUE.match(value.strip())
    if not m or not tree.startswith(m.group(1)):
        return None
    r = READ_FIELD.search(value)
    if not r:
        return None
    if r.group(1) is None:
        return touched_changes(repo, sha)
    return {c.strip() for c in r.group(1).split(",") if c.strip()}


def last_reads(repo: str, head: str, names: Iterable[str]) -> dict[str, tuple[str, str, str]]:
    """{name: (commit, tree, value)}: for each read unit in names (a change,
    or a record read on its own), the newest
    commit in head's history, within READ_HISTORY commits, whose Spec-check:
    trailer records a read of it, with that trailer's value. A change with no
    such commit is left out."""
    want = set(names)
    found: dict[str, tuple[str, str, str]] = {}
    if not want:
        return found
    out = git(repo, "log", "--topo-order", f"--max-count={READ_HISTORY}",
              "--format=%H%x00%T%x00%(trailers:key=Spec-check,valueonly,separator=%x1f)%x1e",
              head, "--", check=False)
    if out.returncode != 0:
        return found
    for rec in out.stdout.split("\x1e"):
        rec = rec.strip("\n")
        if not rec:
            continue
        sha, tree, values = (rec.split("\x00", 2) + ["", ""])[:3]
        for value in values.split("\x1f"):
            covered = read_record(repo, sha, tree, value) if value.strip() else None
            for c in sorted((covered or set()) & want - set(found)):
                found[c] = (sha, tree, value)
        if len(found) == len(want):
            break
    return found


def blob_ids(repo: str, treeish: str, prefix: str) -> dict[str, str]:
    """{path: blob id} of every file under prefix in a git tree."""
    ids: dict[str, str] = {}
    for entry in git_records(repo, "ls-tree", "-r", "-z", treeish, "--", prefix, check=False):
        meta, _, path = entry.partition("\t")
        ids[path] = meta.split()[2]
    return ids


def merge_base_tree(repo: str, head: str, base_ref: str) -> str | None:
    """The tree of head's merge base with base_ref, or None."""
    out = git(repo, "merge-base", head, base_ref, check=False)
    if out.returncode != 0 or not out.stdout.strip():
        return None
    return git(repo, "rev-parse", f"{out.stdout.split()[0]}^{{tree}}").stdout.strip()


def openspec_links(where: str, treeish: str | None = None) -> list[str]:
    """Every symlink in the tree being judged that is openspec or under it,
    sorted. With treeish, from
    git's modes in that tree of the repository at where; without, from the
    files at where, as a checkout or a tree written out from git."""
    if treeish is not None:
        entries = git_records(where, "ls-tree", "-r", "-z", treeish, "--", "openspec", check=False)
        return sorted(e.split("\t", 1)[1] for e in entries if e.startswith("120000 "))
    base = os.path.join(where, "openspec")
    if os.path.islink(base):
        return ["openspec"]
    found: list[str] = []
    for dirpath, dirnames, filenames in os.walk(base):  # never follows a link
        for name in dirnames + filenames:
            if os.path.islink(os.path.join(dirpath, name)):
                found.append(os.path.relpath(os.path.join(dirpath, name), where).replace(os.sep, "/"))
    return sorted(found)


def links_problem(links: list[str]) -> str:
    return (f"spec-check doesn't support symlinks under openspec/: {', '.join(map(shown, links))}; "
            "replace each with a real folder or file")


def refuse_links(links: list[str]) -> None:
    """Raises Fatal naming each symlink under openspec/ in links."""
    if links:
        raise Fatal(links_problem(links))


def read_units(repo: str, tree: str, start: str | None) -> dict[str, list[str]]:
    """{name: [path or folder prefix]} of what a consistency read covers at a
    git tree: each open change, with the main decision record of each
    capability it touches, so an edit to that record makes the change due;
    and, keyed by its path, each main record the branch edits (it differs
    from start, the merge base's tree) whose capability no open change
    touches. With no start, on the base branch, no record stands alone.

    A deleted record whose name sign refuses (REFUSED_CHARACTER) is left
    out: renaming a record deletes its old path, which no later rename
    could clear of the error."""
    config = show_text(repo, tree, CONFIG_FILE)
    template = parse_config(config)[0] if config is not None else DEFAULT_RECORD
    files = blob_ids(repo, tree, "openspec/")
    caps_of: dict[str, set[str]] = {}
    for p in files:
        cap = delta_rel(p)
        if cap is not None:
            caps_of.setdefault(p.split("/")[2], set()).add(cap)
    def with_kept(rel: str) -> list[str]:
        return [rel, record_kept(rel)]
    units = {c: [f"openspec/changes/{c}/"] + [p for cap in sorted(caps_of.get(c, ()))
                                             for p in with_kept(record_path(template, cap))]
             for c in open_changes(repo, tree)}
    if start is None:
        return units
    touched = {cap for c in units for cap in caps_of.get(c, ())}
    before = blob_ids(repo, start, "openspec/")
    for rel in sorted(set(files) | set(before)):
        if rel not in files and REFUSED_CHARACTER.search(rel):
            continue
        cap = record_cap(template, rel)
        if cap is not None and cap not in touched and any(
                files.get(p) != before.get(p) for p in with_kept(rel)):
            units[rel] = with_kept(rel)
    return units


def due_reads(repo: str, head: str, base_ref: str, units: dict[str, list[str]],
              files_now: Callable[[str], dict[str, str]]
              ) -> list[tuple[str, tuple[str, str, str] | None]]:
    """[(name, last read or None)] for each read unit (read_units) that the
    branch adds or edits and that differs from its last read. A unit the
    branch leaves as it was at the merge base of head and base_ref is not
    due; with no merge base (or base_ref HEAD), every unit counts as the
    branch's. files_now(prefix) gives {path: blob id} of the state being
    judged."""
    reads = last_reads(repo, head, units)
    start = None if base_ref == "HEAD" else merge_base_tree(repo, head, base_ref)
    due: list[tuple[str, tuple[str, str, str] | None]] = []
    for c in branch_units(repo, start, units, files_now):
        since = reads.get(c)
        if since is None or unit_ids(repo, since[1], units[c], files_now) != \
                unit_ids(repo, None, units[c], files_now):
            due.append((c, since))
    return due


def unit_ids(repo: str, treeish: str | None, paths: list[str],
             files_now: Callable[[str], dict[str, str]]) -> dict[str, str]:
    """{path: blob id} of a read unit's files (a unit is a change, or a
    record read on its own: see read_units): in a git tree, or with treeish
    None, in the state files_now gives."""
    out: dict[str, str] = {}
    for p in paths:
        out.update(files_now(p) if treeish is None else blob_ids(repo, treeish, p))
    return out


def branch_units(repo: str, start: str | None, units: dict[str, list[str]],
                 files_now: Callable[[str], dict[str, str]]) -> list[str]:
    """The read units (read_units), sorted, that the branch adds or edits:
    those that differ from start, the merge base's tree. With no start, every
    unit counts as the branch's."""
    return [c for c in sorted(units) if start is None or unit_ids(repo, start, units[c], files_now)
            != unit_ids(repo, None, units[c], files_now)]


# A read's counts at the end of a value: `3 amended, 1 open`, or with
# mechanism findings among the open, `3 amended, 2 open (1 mechanism)`.
OPEN_FIELD = re.compile(r"; \d+ amended, (\d+) open(?: \((\d+) mechanisms?\))?$")


def open_count(total: int, mechanisms: int) -> str:
    """`2 open`, or `2 open (1 mechanism)` when mechanism findings are among them."""
    if not mechanisms:
        return f"{total} open"
    return f"{total} open ({mechanisms} mechanism{'' if mechanisms == 1 else 's'})"


def carried_open(repo: str, head: str | None, start: str | None, units: dict[str, list[str]],
                 files_now: Callable[[str], dict[str, str]]) -> tuple[int, int]:
    """(open, mechanisms) that a value with no read of its own carries: the
    counts of the last read of each unit the branch adds or edits, added
    together. A read that names several units is counted once."""
    if head is None:
        return 0, 0
    reads = {(sha, value) for sha, _, value in
             last_reads(repo, head, branch_units(repo, start, units, files_now)).values()}
    total = mechanisms = 0
    for _, value in reads:
        m = OPEN_FIELD.search(value.strip())
        if m:
            total += int(m.group(1))
            mechanisms += int(m.group(2) or 0)
    return total, mechanisms


# -- the read's report: mechanism findings ---------------------------------
#
# consistency-read.md has the reader end a change's read with a mechanism
# finding for each set of requirements, serving one purpose, behind 3 or
# more of its findings. sign reads the report that the author's agent
# saved, checks the form of each mechanism finding, and counts each as open
# in the trailer. It never judges
# the grouping, which only a reader can.
#
# sign reads one layout, the one consistency-read.md gives (MECHANISM_LAYOUT),
# and refuses any line about a mechanism finding that strays from it, such
# as a bold label, a markdown heading or a range of finding numbers, rather
# than guess what it means: a guess that drops a mechanism finding would
# leave it out of the trailer's open count. Each refusal names the line,
# says how to fix it and shows the layout, so the author's agent can fix the
# report without changing what any finding says.
MECHANISM_PARTS = ("Requirements", "Findings", "Cause", "Simpler structure", "Gives up")
# The part a read adds when it reports again a mechanism that a Constraint
# entry keeps, naming the kind of finding the entry does not name.
MECHANISM_EXTRA = "New"
MECHANISM_MIN = 3
MECHANISM_LAYOUT = """\
Mechanism <n>: <the mechanism's name>
  Requirements: <the title of each of its requirements>
  Findings: <the numbers of the findings it explains, e.g. 2, 5, 9>
  Cause: <what those findings share>
  Simpler structure: <a structure without that cause>
  Gives up: <what that structure gives up>"""
# Every pattern below is matched against a line with its indent stripped.
REPORT_FINDING = re.compile(r"Finding (\d+) \[(\d+|evidence)\]")
REPORT_MECHANISM = re.compile(r"Mechanism (\d+): \S")
REPORT_PART = re.compile(rf"({'|'.join(MECHANISM_PARTS + (MECHANISM_EXTRA,))}):(?: (.*))?")
REPORT_NOTHING_FOUND = re.compile(r"\[([^\]]+)\] nothing found")
# The numbered items of consistency-read.md's checklist that the read of a
# change, and of a record on its own, answers.
CHANGE_ITEMS = range(1, 19)
RECORD_ITEMS = range(14, 18)
# Tried after the layout's own patterns, NEAR_HEADING and NEAR_PART match a
# line meant as a heading or a part but not in the layout: one that starts,
# after any markup or punctuation, with the word
# `mechanism` and a number, such as `**Mechanism 1: retries**` or `mechanism
# #1`, or with a part's label and a colon, such as `- **Cause:**`.
# NEAR_MECHANISM also matches a line that starts with `mechanism` and holds
# a number later, such as `Mechanism findings: 1`: no heading, and a line
# the report should not hold.
NEAR_HEADING = re.compile(r"[\W_]*mechanism\s*(?:finding\s*)?#?\s*(\d+)", re.I)
NEAR_MECHANISM = re.compile(r"[\W_]*mechanism\b.*\d", re.I)
NEAR_PART = re.compile(rf"[\W_]*({'|'.join(MECHANISM_PARTS + (MECHANISM_EXTRA,))})[\W_]*:",
                       re.I)
# Inside a finding's or a mechanism finding's text, a line that is a
# heading: one in the layout, or a near one that starts with a capital
# `Mechanism` after any markdown markup and has a colon after its number.
# Prose that wraps onto a line starting
# `mechanism 2's`, or a quote starting `«Mechanism 1:`, is not matched;
# read_report also calls heading_with_parts, which catches such a line
# when the line under it starts like a part.
NESTED_HEADING = re.compile(r"[-#*_> ]*Mechanism\s*(?:finding\s*)?#?\s*(\d+)[*_]*:")
FINDINGS_LIST = re.compile(r"\d+(?:, \d+)*")


def part_label(line):
    """The label, spelled as in MECHANISM_PARTS or MECHANISM_EXTRA, that a
    line starting like a part (NEAR_PART) gives, whatever its case or
    markup; None for any other line."""
    m = NEAR_PART.match(line)
    return next(x for x in MECHANISM_PARTS + (MECHANISM_EXTRA,)
                if x.lower() == m.group(1).lower()) if m else None


def indent_of(line: str) -> int:
    return len(line) - len(line.lstrip())


def heading_with_parts(lines: list[str], i: int, indent: int) -> re.Match[str] | None:
    """NEAR_HEADING's match of line i (counted from 1) when the next line is
    indented at least as deep as line i (indent) and starts like a part: a mechanism finding's heading in
    any form, which inside another finding's text would otherwise be read as
    that text. None for any other line."""
    m = NEAR_HEADING.match(lines[i - 1].strip())
    below = lines[i] if i < len(lines) else ""
    return m if m and below.strip() and indent_of(below) >= indent \
        and NEAR_PART.match(below.strip()) else None


def read_report(text):
    """(findings, mechanisms, problems) of a consistency read's report:
    - findings: the set of finding numbers;
    - mechanisms: one (number, parts, where, deep) per mechanism finding
      under a heading in the layout, where parts maps each label to its
      text, where maps it to its line number, and deep maps a label to the
      (line number, line) of the first line that starts like that part
      but is indented deeper than the first part;
    - problems: (line number, line, problem) for each line that strays
      from the layout.

    A finding starts at a line `Finding <n> [<item>]`, where the item is a
    checklist number or `evidence`, and a mechanism finding at a
    line `Mechanism <n>: <name>`. Each holds the lines indented deeper than
    its first line, up to a blank line or a line no deeper. In a mechanism
    finding, each part's line, `<Label>: <text>`, sits at the indent of its
    first part, and the lines indented further continue the part above
    them, unless they start like a part. Any line outside these that is
    not a `[<n>] nothing found` line is a problem."""
    findings, mechanisms, problems = set(), [], []
    block, parts, where, deep, last, head, part_indent, number = \
        None, {}, {}, {}, None, 0, None, 0
    after_mechanism = False
    lines = text.splitlines()
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if not stripped:
            block, after_mechanism = None, False
            continue
        indent = indent_of(line)
        nested = NESTED_HEADING.match(stripped) or heading_with_parts(lines, i, indent) \
            if block and indent > head else None
        if nested:
            problems.append((i, stripped, f"a mechanism heading inside "
                             f"{'' if block == 'finding' else 'mechanism '}finding {number}'s "
                             "text; start it no deeper than the other headings, after a blank "
                             "line"))
            # The lines under it are read as its parts, so none of them is
            # reported as a part under no heading. It is neither counted nor
            # checked for its form.
            number, parts, where, deep = int(nested.group(1)), {}, {}, {}
            block, head, part_indent, last, after_mechanism = \
                "mechanism", indent, None, None, True
            continue
        if block == "finding" and indent > head:
            continue
        if block == "mechanism" and indent > head:
            if part_indent is None:
                if not (REPORT_PART.fullmatch(stripped) or NEAR_PART.match(stripped)):
                    problems.append((i, stripped, f"mechanism finding {number}'s heading wraps "
                                     "onto this line; write the heading on one line"))
                    continue
                part_indent = indent
            if indent > part_indent:
                label = part_label(stripped)
                if label:
                    # Not folded into the part above: a part of its own.
                    deep.setdefault(label, (i, stripped))
                    last = None
                elif last is not None:
                    parts[last] = f"{parts[last]} {stripped}".strip()
                continue
            last = None
            m = REPORT_PART.fullmatch(stripped)
            if indent < part_indent or not m:
                problems.append((i, stripped, f"not a part of mechanism finding {number}: write "
                                 "each part as `<Label>: <text>`, with a label as the layout "
                                 "shows it and nothing before it, at the indent of the first "
                                 "part"))
            elif m.group(1) in parts:
                problems.append((i, stripped, f"mechanism finding {number} gives {m.group(1)} "
                                 "twice"))
            else:
                last = m.group(1)
                parts[last], where[last] = (m.group(2) or "").strip(), i
            continue
        wrapped = after_mechanism and not (
            REPORT_MECHANISM.match(stripped) or REPORT_FINDING.match(stripped)
            or REPORT_NOTHING_FOUND.fullmatch(stripped) or NEAR_MECHANISM.match(stripped)
            or NEAR_PART.match(stripped))
        if wrapped:
            problems.append((i, stripped, f"a line after mechanism finding {number} that is "
                             "not indented under its heading: wrap a part onto lines indented "
                             "further than its label, and put a blank line before other text"))
        block, after_mechanism, last = None, False, None
        m = REPORT_FINDING.match(stripped)
        if m:
            number = int(m.group(1))
            findings.add(number)
            block, head = "finding", indent
            continue
        m = REPORT_MECHANISM.match(stripped)
        if m:
            number, parts, where, deep = int(m.group(1)), {}, {}, {}
            mechanisms.append((number, parts, where, deep))
            block, head, part_indent, after_mechanism = "mechanism", indent, None, True
            continue
        m = NEAR_HEADING.match(stripped)
        if m:
            problems.append((i, stripped, "a heading not in the form `Mechanism <n>: <name>`, "
                             "with nothing before `Mechanism`"))
            # The lines under it are read as its parts, so none of them is
            # reported as a part under no heading. It is neither counted nor
            # checked for its form.
            number, parts, where, deep = int(m.group(1)), {}, {}, {}
            block, head, part_indent, after_mechanism = "mechanism", indent, None, True
        elif NEAR_MECHANISM.match(stripped):
            problems.append((i, stripped, "a line outside any finding that starts with "
                             "`Mechanism`: if it is a mechanism finding's heading, write it as "
                             "`Mechanism <n>: <name>`; otherwise delete it, since the report "
                             "holds no other line"))
        elif NEAR_PART.match(stripped):
            problems.append((i, stripped, "a mechanism finding's part under no `Mechanism <n>:` "
                             "heading: indent each part under its heading, with no blank line "
                             "between them; if it belongs to no mechanism finding, delete it, "
                             "since the report holds no other line"))
        elif not (wrapped or REPORT_NOTHING_FOUND.fullmatch(stripped)):
            # A mechanism finding in a form sign cannot read, such as a
            # table, would otherwise go uncounted.
            problems.append((i, stripped, "a line outside any finding that is no finding, "
                             "mechanism finding or `[<n>] nothing found` line: if it gives a "
                             "mechanism finding, write it in the layout below; otherwise delete "
                             "it, since the report holds no other line"))
    return findings, mechanisms, problems


def report_content(text: str, items: range) -> tuple[list[dict[str, Any]], list[int]]:
    """(findings, unanswered) of a consistency read's report: each finding and
    mechanism finding with its whole text, in the report's order, and the
    numbers in the items argument that no finding and no `nothing found`
    line names. In a report that read_report finds no problem in, every
    other line is blank or a `nothing found` line."""
    findings: list[dict[str, Any]] = []
    answered: list[tuple[int, int]] = []  # the first and last item of each range named
    head = None

    def answer(named: str) -> None:
        """Notes the items in a line's brackets: `4`, `04`, `1, 2` or `5-7`."""
        for m in re.finditer(r"(\d+)(?:\s*[-\u2013]\s*(\d+))?", named):
            answered.append((int(m.group(1)), int(m.group(2) or m.group(1))))
    # keepends: splitlines also splits at characters such as U+2028, which
    # a finding's text keeps.
    for line in text.splitlines(keepends=True):
        stripped = line.strip()
        if head is not None and stripped and indent_of(line) > head:
            findings[-1]["text"] += line
            continue
        head = None
        if m := REPORT_FINDING.match(stripped):
            findings.append({"kind": "finding", "number": int(m.group(1)), "item": m.group(2),
                             "text": line})
            answer(m.group(2))
            head = indent_of(line)
        elif m := REPORT_MECHANISM.match(stripped):
            findings.append({"kind": "mechanism", "number": int(m.group(1)), "item": None,
                             "text": line})
            head = indent_of(line)
        elif m := REPORT_NOTHING_FOUND.fullmatch(stripped):
            answer(m.group(1))
    for f in findings:
        f["text"] = f["text"].removesuffix("\n")
    return findings, [n for n in items
                      if not any(first <= n <= last for first, last in answered)]


def report_problems(name: str, path: str, text: str) -> tuple[list[tuple[str, str]], int]:
    """([(kind, problem)], number of mechanism findings) of one read's report.
    A problem of kind "layout" is a line that strays from MECHANISM_LAYOUT,
    which the author's agent, running sign, fixes as the problem says: a line
    read_report refuses, or a Findings part that lists anything but finding
    numbers. One of kind "form" is a mechanism finding that lacks a part,
    names fewer than MECHANISM_MIN findings, or names a finding the report
    does not hold, which only the subagent that did the read can fix."""
    name, path = shown(name), shown(path)
    if not text.strip():
        # A read always writes a line, at least `[<n>] nothing found`, so an
        # empty file is a reply that was never saved.
        return [("file", f"{name}: the report {path} is empty; save the reader's whole "
                 "report to it")], 0
    findings, mechanisms, found = read_report(text)
    problems = [("layout", f"{name} ({path}) line {i}: «{line}»: {what}")
                for i, line, what in found]
    for n, parts, where, deep in mechanisms:
        about = f"{name} ({path}): mechanism finding {n}"
        missing = [label for label in MECHANISM_PARTS if not parts.get(label)]
        # A part line indented too deep is refused (the first per label),
        # even when the mechanism finding also gives that part at the right
        # indent: a second Findings list there would otherwise go unchecked.
        for label, (i, line) in deep.items():
            problems.append(("layout", f"{name} ({path}) line {i}: «{line}»: a part indented "
                             f"deeper than mechanism finding {n}'s first part; write each part "
                             "once, as `<Label>: <text>` at the first part's indent"))
            if label in missing:
                missing.remove(label)
        if missing:
            problems.append(("form", f"{about} has no {', no '.join(missing)}"))
        if not parts.get("Findings"):
            continue
        if not FINDINGS_LIST.fullmatch(parts["Findings"]):
            problems.append(("layout", f"{name} ({path}) line {where['Findings']}: mechanism "
                             f"finding {n} lists more than finding numbers in Findings: "
                             f"«{parts['Findings']}»; list only the numbers, each after a "
                             "comma and a space, as in `Findings: 2, 5, 9`"))
            continue
        named = sorted({int(x) for x in parts["Findings"].split(", ")})
        if len(named) < MECHANISM_MIN:
            problems.append(("form", f"{about} names {len(named)} finding"
                             f"{'' if len(named) == 1 else 's'}; a mechanism finding names "
                             f"{MECHANISM_MIN} or more"))
        absent = [x for x in named if x not in findings]
        if absent:
            problems.append(("form", f"{about} names finding{'' if len(absent) == 1 else 's'} "
                             f"{', '.join(map(str, absent))}, which the report does not hold "
                             "(a finding counts only on a line starting `Finding <n> [<checklist number>]`)"))
    return problems, len(mechanisms)


def parse_reports(values: list[str] | None) -> dict[str, str]:
    """{name: file} from --report <change>=<file> values; raises Fatal on a
    value without both parts or a name given twice."""
    reports: dict[str, str] = {}
    for v in values or []:
        name, eq, path = v.partition("=")
        if not eq or not name or not path:
            raise Fatal(f"--report takes <change>=<file>, got {v!r}")
        if name in reports:
            raise Fatal(f"--report names {shown(name)} twice")
        reports[name] = path
    return reports


def open_changes(repo: str, treeish: str) -> set[str]:
    """The open changes in a git tree: openspec/changes/<name>/, not archive."""
    return {p.split("/")[2] for p in blob_ids(repo, treeish, "openspec/changes/")
            if p.count("/") >= 3 and p.split("/")[2] != "archive"}


def unread_at(repo: str, commit: str, base_ref: str) -> list[str]:
    """The due read units at a commit (read_units): what handing it back
    would leave unread. Each is an open change there, or a main record read
    on its own, that the branch adds or edits, against its merge base with
    base_ref, and that differs from its last read in the commit's own
    history."""
    tree = git(repo, "rev-parse", f"{commit}^{{tree}}").stdout.strip()
    refuse_links(openspec_links(repo, tree))
    start = None if base_ref == "HEAD" else merge_base_tree(repo, commit, base_ref)
    return [c for c, _ in due_reads(repo, commit, base_ref, read_units(repo, tree, start),
                                    lambda prefix: blob_ids(repo, tree, prefix))]


def current_branch(repo: str) -> str | None:
    """HEAD's branch name, or None when HEAD is detached."""
    # Not --short, which says heads/<name> when a tag has the same name.
    ref = git(repo, "symbolic-ref", "-q", "HEAD", check=False).stdout.strip()
    return ref[len("refs/heads/"):] if ref.startswith("refs/heads/") else None


def branch_of(repo: str, ref: str) -> str | None:
    """The branch a ref names: <b> for refs/heads/<b>, or for a remote's copy
    of it, refs/remotes/<remote>/<b>; None for anything else."""
    full = ref if ref.startswith("refs/") else git(
        repo, "rev-parse", "--symbolic-full-name", ref, check=False).stdout.strip()
    if full.startswith("refs/heads/"):
        return full[len("refs/heads/"):]
    for r in git(repo, "remote", check=False).stdout.split():
        if full.startswith(f"refs/remotes/{r}/"):
            return full[len(f"refs/remotes/{r}/"):]
    return None


def on_base_branch(repo: str, base_ref: str) -> bool:
    """Whether HEAD's branch is base_ref's branch: base_ref names it, or names
    a remote's copy of it."""
    branch = current_branch(repo)
    return branch is not None and base_ref != "HEAD" and branch_of(repo, base_ref) == branch


# The version of what `sign --json` and `records --json` print, which
# README.md's "JSON for programs" describes. It goes up when a field is
# removed or changes meaning, or when a field with a fixed set of values,
# such as `outcome`, gains one.
JSON_VERSION = 1

# sign's exit code for each outcome.
OUTCOMES = {"signed": 0, "no-trailer-needed": 1, "reads-due": 3, "report-refused": 1,
            "errors": 1, "could-not-run": 2}


class Signing:
    """What one run of sign found out. Without go_on, sign returns at the
    first thing that stops it from signing; with it, as for --json, sign
    looks for the rest too."""

    def __init__(self, go_on: bool):
        self.go_on = go_on
        self.outcome: str | None = None
        self.value: str | None = None
        self.reads: list[dict[str, Any]] = []
        self.reports: list[dict[str, Any]] = []
        self.errors: list[Finding] = []

    def stop(self, outcome: str) -> bool:
        """Records why sign does not sign, unless an earlier reason is
        recorded, and returns whether sign returns now."""
        self.outcome = self.outcome or outcome
        return not self.go_on

    def signed(self, value: str) -> None:
        if self.outcome is None:
            self.outcome, self.value = "signed", value

    def as_dict(self, outcome: str, message: str | None) -> dict[str, Any]:
        return {"version": JSON_VERSION, "outcome": outcome, "message": message,
                "trailer": self.value and f"{KEY}: {self.value}", "value": self.value,
                "reads": self.reads, "reports": self.reports,
                "errors": [f.as_dict() for f in self.errors]}


def cmd_sign(args: argparse.Namespace) -> int:
    if not args.json:
        return sign(args, Signing(False))
    got, message, outcome = Signing(True), None, "could-not-run"
    try:
        # The text for people goes to stderr: stdout holds one JSON object.
        with contextlib.redirect_stdout(sys.stderr):
            if args.amended < 0 or args.open < 0:
                raise Fatal("--amended and --open take a count, 0 or more")
            sign(args, got)
        outcome = got.outcome or outcome
    except Exception as e:  # whatever it is, sign did not finish
        if not isinstance(e, (Fatal, OSError)):
            traceback.print_exc()
        got, message = Signing(True), str(e) if isinstance(e, Fatal) else f"{type(e).__name__}: {e}"
    print(json.dumps(got.as_dict(outcome, message), indent=2))
    return OUTCOMES[outcome]


def sign(args: argparse.Namespace, got: Signing) -> int:
    repo = repo_root(args.repo)
    if args.read == "deferred" and (args.amended or args.open or args.report):
        why = "--amended, --open and --report give what a read led to; a deferred read has none"
        if args.json:
            raise Fatal(why)
        print(f"spec-check sign: {why}", file=sys.stderr)
        return 1
    reports = parse_reports(args.report)
    paths, changes, specs = staged_targets(repo)
    tree = git(repo, "write-tree").stdout.strip()
    refuse_links(openspec_links(repo, tree))
    base_ref = args.base or default_base(repo)
    # On the base branch itself the merge base would be HEAD, leaving nothing
    # due. Base "HEAD" turns that filter off, so every open change counts as
    # the branch's own.
    due_base = "HEAD" if on_base_branch(repo, base_ref) else base_ref
    head = "HEAD" if git(repo, "rev-parse", "-q", "--verify", "HEAD", check=False).returncode == 0 \
        else None
    start = None if due_base == "HEAD" or not head else merge_base_tree(repo, head, due_base)
    units = read_units(repo, tree, start)
    due = due_reads(repo, head, due_base, units, lambda prefix: blob_ids(repo, tree, prefix)) \
        if head else [(c, None) for c in sorted(units)]
    files = blob_ids(repo, tree, "openspec/")
    got.reads = [{"kind": "decision-record", "name": c, "path": c, "deleted": c not in files}
                 if "/" in c else
                 {"kind": "change", "name": c, "path": f"openspec/changes/{c}", "deleted": False}
                 for c, _ in due]
    got.reports = [{"name": n, "file": reports[n], "status": "not-due", "problems": [],
                    "findings": None, "unanswered": None} for n in sorted(reports)]
    reading = args.read in ("subagent", "self")
    # A finding may name any file of the staged tree or the base.
    escape = name_escaper([*paths, *(p for t in (tree, base_ref) for p in git_records(
        repo, "ls-tree", "-r", "-z", "--name-only", t, check=False))])
    refused = [Finding(r["path"], 0, "error", "name",
                       f"{shown(r['name'])}: a name due a read holds only the letters a to z and A "
                       "to Z, digits, `-`, `_`, `.` and `/`, so that a later sign finds it in the "
                       "Spec-check: value; rename it")
               for r in got.reads if reading and REFUSED_CHARACTER.search(r["name"])]

    def stop(outcome: str) -> bool:
        """got.stop. When sign returns now, run_checks and print_report never
        run, so this prints the name errors first."""
        now = got.stop(outcome)
        for f in refused if now else []:
            print(escape(f.text()), flush=True)
        return now

    if not paths and not (reading and due):
        print("spec-check sign: nothing staged under openspec/, and nothing waits for its "
              "consistency read, so this commit needs no Spec-check trailer", file=sys.stderr)
        got.stop("no-trailer-needed")
        return 1
    mechanisms = 0
    if reading and due:
        due_names = [c for c, _ in due]
        # A record read on its own, named by its path, ends with no mechanism
        # findings, so it needs no report.
        unreported = [c for c in due_names if "/" not in c and c not in reports]
        if unreported:
            now = stop("reads-due")
            others = [c for c in due_names if c not in unreported]
            print("spec-check sign: not signed. No --report gives the consistency read of:\n"
                  + "".join(f"  {shown(c)}\n" for c in unreported)
                  + ("Also due, needing no report:\n" + "".join(f"  {shown(c)}\n" for c in others)
                     if others else "")
                  + "Do each read (spec-check's SKILL.md, section 2), save its report outside "
                  "the repository, and pass it with --report <change>=<file>.", file=sys.stderr)
            if now:
                return 3
        problems = []
        for about in got.reports:
            name = about["name"]
            if name not in due_names:
                print(f"spec-check sign: --report {shown(name)}: {shown(name)} is not due a read; "
                      "its report is not read", file=sys.stderr)
                continue
            try:
                with open(reports[name], encoding="utf-8", errors="replace") as fh:
                    text = fh.read()
                found, count = report_problems(name, reports[name], text)
                about["findings"], about["unanswered"] = report_content(
                    text, RECORD_ITEMS if "/" in name else CHANGE_ITEMS)
            except OSError as e:
                count = 0
                found = [("file", f"{shown(name)}: cannot read the report {shown(reports[name])}: "
                          f"{e.strerror}")]
            about["status"] = "refused" if found else "accepted"
            about["problems"] = [{"kind": kind, "message": what} for kind, what in found]
            problems += found
            mechanisms += count
        if problems:
            now = stop("report-refused")
            layout = [p for kind, p in problems if kind == "layout"]
            other = [p for kind, p in problems if kind != "layout"]
            print("spec-check sign: not signed.", file=sys.stderr)
            if layout:
                print("These report lines stray from the layout consistency-read.md gives. "
                      "Correct each line in the report as its message says, without changing "
                      "what any finding or mechanism finding says, and sign again:\n" + "".join(f"  {line}\n" for line in layout)
                      + "The layout, each part indented under its heading, with no blank line "
                      "inside a mechanism finding, and a wrapped line indented further than "
                      "its label:\n" + "".join(f"  {line}\n" for line in
                                               MECHANISM_LAYOUT.splitlines()),
                      end="", file=sys.stderr)
            if other:
                print(("Once the layout is right, sign again before acting on these, since a "
                       "line out of the layout can make a part look missing. "
                       if layout else "")
                      + "Give these lines to the subagent that did the read, to correct its "
                      "report:\n" + "".join(f"  {line}\n" for line in other),
                      end="", file=sys.stderr)
            if now:
                return 1
    elif reports:
        print("spec-check sign: no read is due, so no --report is read", file=sys.stderr)
    with tempfile.TemporaryDirectory(prefix="spec-check-") as tmp:
        materialize(repo, tree, tmp, allow_empty=True)
        staged = Corpus(tmp)
        targets = [c for c in changes if c in staged.changes]
        if reading:
            targets += [c for c, _ in due if c in staged.changes and c not in targets]
            # A main record read on its own is checked with the specs.
            specs = specs or any(c not in staged.changes for c, _ in due)
        # A main decision record, the file that says where they are, or a
        # record's kept file (part of the record's edit) is checked with the
        # specs. A staged deletion is not in the staged tree, so it is
        # judged by its path alone.
        record_name = staged.template.split(CAPABILITY_SLOT)[1]
        specs = specs or any(
            p == CONFIG_FILE or p in staged.records
            or (record_cap(staged.template, p) is not None
                and not os.path.lexists(os.path.join(tmp, *p.split("/"))))
            or (p.endswith("/" + KEPT_FILE) and record_cap(
                staged.template, p.removesuffix("/" + KEPT_FILE) + record_name) is not None)
            for p in paths)
        targets += ["specs"] if specs and (staged.specs or staged.records) else []
        if not targets:
            bad = [f for f in staged.config_findings if f.severity == "error"]
            if bad and CONFIG_FILE in paths:
                for f in bad:
                    print(escape(f.text()))
                print("\nspec-check sign: not signed. Fix the errors and sign again.",
                      file=sys.stderr)
                got.errors = bad
                got.stop("errors")
                return 1
            if got.outcome:
                return 1
            # Only deletions or archive moves: nothing open is left to check.
            value = f"\u2713 {tree[:12]} no open change or spec staged"
            got.signed(value)
            print(f"{KEY}: {value}")
            return 0
        res = run_checks(tmp, repo, base_ref, targets, not args.no_validate,
                         bool(args.base), tree)
    res[2].extend(refused)
    errors = print_report(*res, base_ref, "the staged tree", False)
    got.errors = [f for f in res[2] if f.severity == "error"]
    unasked = [f.handback for f in res[2] if f.handback]
    if unasked:
        print("\nThese kept entries keep an evolution error that no person approved:")
        for text in unasked:
            print(f"  {escape(text)}")
        print("Do not commit. Leave the change staged and put this message, whole, in your "
              "result. Whoever receives it asks a person about each entry, adds `(asked)` to "
              "each one the person keeps, fixes the text of the others and deletes their "
              "entries, and signs again.")
    if errors:
        print("\nspec-check sign: not signed. Fix the errors and sign again, or commit "
              "work in progress with `Spec-check: skipped (<reason>)`.", file=sys.stderr)
        got.stop("errors")
        return 1
    if got.outcome:
        return 1
    statuses = [st for _, st in res[3]]
    if not statuses:
        validate = "not run"
    elif all(st == "passed" for st in statuses):
        validate = "passed"
    elif any(st.startswith("not") for st in statuses):
        validate = "not run"
    else:
        validate = "failed"
    if res[6] != "read":
        # Without the CLI, nothing that reads a requirement ran: say all of it.
        validate = f"show, validate and archive not run ({NEEDS_OPENSPEC})"
    else:
        validate = f"validate {validate}"
    if not due or args.read == "deferred":
        read = NO_READ_DUE if not due else DEFERRED
        carried = carried_open(repo, head, start, units, lambda prefix: blob_ids(repo, tree, prefix))
        if carried[0]:
            read += f"; {open_count(*carried)}"
    else:
        reader = "a fresh subagent" if args.read == "subagent" else "its author, no subagent"
        read = (f"read by {reader}: {', '.join(c for c, _ in due)}; "
                f"{args.amended} amended, {open_count(args.open + mechanisms, mechanisms)}")
    kept = res[7]
    counts = f"0 errors, {len(res[2])} checks" + (f", {len(kept)} evolution kept" if kept else "")
    got.signed(f"\u2713 {tree[:12]} {counts}; {validate}; {read}")
    print(f"\n{KEY}: {got.value}")
    return 0


def tree_matches(value, tree):
    m = VALUE.match(value.strip())
    if not m:
        return False, (f"the value is neither a skip note nor `✓ <tree> ...` as "
                       f"spec_check.py sign prints it: {value.strip()!r}")
    if not tree.startswith(m.group(1)):
        return False, (f"it was signed over tree {m.group(1)}, and the tree is {tree[:12]}: "
                       "something was staged after signing")
    return True, ""


def cmd_verify_staged(args):
    line = args.line
    prefix = f"{KEY}:"
    if not line.startswith(prefix):
        print(f"expected a `{KEY}: <value>` line, got {line!r}")
        return 2
    sys.stdin.read()  # the message; this trailer binds the tree only
    value = line[len(prefix):].strip()
    if is_skip(value):
        return 0
    try:
        tree = git(".", "write-tree").stdout.strip()
    except Fatal as e:
        print(e)
        return 3
    ok, why = tree_matches(value, tree)
    if not ok:
        print(why)
    return 0 if ok else 1


def cmd_verify_commit(args):
    if is_skip(args.value):
        return 0
    out = git(".", "rev-parse", f"{args.sha}^{{tree}}", check=False)
    if out.returncode != 0:
        print(f"cannot read the tree of {args.sha}")
        return 3
    ok, why = tree_matches(args.value, out.stdout.strip())
    if not ok:
        print(why)
    return 0 if ok else 1


# -- current-state passes ------------------------------------------------

# The start of every line that asks for a current-state pass, which brings
# docs that may describe an earlier state up to date. spec-check's commit
# hook and CI workflow print it, and prose's hand-back hook prints lines
# that start with the same text. The agent does the pass without asking
# first; current-state.md names the one case to ask.
PASS_DUE = "current-state pass due for:"
# A path under a src/ directory, at the top or deeper, as in packages/x/src/.
SRC_PATH = re.compile(r"(?:^|/)src/")
# The date `openspec archive` puts before a change's name.
ARCHIVE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}-")
SHOWN_SRC = 3
# The pass a hand-back starts: the final pass of prose's single-pass rule.
# The workflow prints this; prose's hook prints its own wording of the same
# pass after an agent's hand-back.
HANDBACK_PASS = (f"{PASS_DUE} each doc the pull request changes, and its title. "
                 "It was handed back for review: flag and fix any that still describes "
                 "work as unfinished or to come.")


def added_paths(repo: str, sha: str) -> list[str]:
    """The paths a commit adds, against its first parent, renames read as an
    addition and a deletion."""
    return changed_paths(repo, sha, "A")


def changed_paths(repo: str, sha: str, status: str) -> list[str]:
    """The paths a commit changes with a git status letter (A, D, ...) against
    its first parent, renames read as an addition and a deletion."""
    return git_records(repo, "diff-tree", "--no-commit-id", "--name-only", "--no-renames",
                       f"--diff-filter={status}", "-r", "-z", "--root", sha, check=False)


def amended_from(repo, sha):
    """The commit an amend replaced, from HEAD's reflog: the entry before the
    `commit (amend):` entry that made sha; None for any other commit."""
    out = git(repo, "reflog", "show", "--format=%H%x09%gs", "HEAD", check=False)
    entries = [line.split("\t", 1) for line in out.stdout.splitlines()] \
        if out.returncode == 0 else []
    for i, entry in enumerate(entries):
        if len(entry) == 2 and entry[0] == sha and entry[1].startswith("commit (amend):") \
                and i + 1 < len(entries):
            return entries[i + 1][0]
    return None


def made_on(repo, sha, branch):
    """Whether branch's reflog records sha as committed on it."""
    out = git(repo, "reflog", "show", "--format=%H%x09%gs", f"refs/heads/{branch}",
              check=False)
    return out.returncode == 0 and any(
        line.split("\t", 1)[0] == sha and line.split("\t", 1)[-1].startswith("commit")
        for line in out.stdout.splitlines())


def passes_due(repo, sha, base_ref, branch_ref=None, branch=None):
    """The `current-state pass due for:` lines a commit starts: one for each
    change it archives, and one for each open change of the branch when it
    adds a file under a src/ directory. base_ref is "HEAD" for a commit on
    the base branch. branch_ref is the base ref as given, before cmd_pass_due
    replaced it with "HEAD", and branch is the base branch's name; both are
    used only to judge an amend's replaced commit."""
    passes = commit_passes(repo, sha, base_ref)
    amended = amended_from(repo, sha) if passes else None
    if amended:
        # An amend asks only for passes the commit it replaced did not ask
        # for: the same pass, with no src/ file it lacked, is not asked for
        # again. The replaced commit is judged as its own hook judged it: by
        # the base-branch rule when that branch's reflog records it committed
        # there, else by the narrower branch rule, so that when unsure, a
        # pass it may not have printed is printed now rather than lost.
        on_base = branch_ref is None or branch_ref == "HEAD" or (
            branch is not None and made_on(repo, amended, branch))
        earlier = {key: srcs for key, srcs, _ in
                   commit_passes(repo, amended, "HEAD" if on_base else branch_ref)}
        passes = [(key, srcs, line) for key, srcs, line in passes
                  if key not in earlier or not srcs <= earlier[key]]
    return [line for _, _, line in passes]


def commit_passes(repo, sha, base_ref):
    """[(key, set of added src/ paths, line)] for one commit, judged alone:
    the key names the pass, ("archive", folder) or ("change", name)."""
    added = added_paths(repo, sha)
    passes = []
    # An archive is the pair `openspec archive` makes in one commit: the
    # change's folder deleted, and archive/<date>-<name>/ added, or
    # archive/<name>/ when the name already starts with a date. Moving
    # archive folders that already exist deletes no change, and is not
    # archiving.
    removed = {p.split("/")[2] for p in changed_paths(repo, sha, "D")
               if p.startswith("openspec/changes/") and p.count("/") >= 3} - {"archive"}
    folders = sorted({p.split("/")[3] for p in added
                      if p.startswith("openspec/changes/archive/") and p.count("/") >= 4})
    for folder in folders:
        name = folder if folder in removed else ARCHIVE_DATE.sub("", folder)
        if name not in removed:
            continue
        prefix = f"openspec/changes/archive/{folder}/specs/"
        caps = sorted({p[len(prefix):].rpartition("/")[0] for p in added
                       if p.startswith(prefix) and p.rpartition("/")[2] in ("spec.md", "decisions.md")
                       and p.count("/") > prefix.count("/")})
        passes.append((("archive", folder), set(), (
            f"{PASS_DUE} the decision record of each capability the change {name} changes"
            + (f" ({', '.join(caps)})" if caps else "") + ". "
            f"It is archived as openspec/changes/archive/{folder}: move anything "
            "still in its design.md that should have been in a decision record out of "
            "design.md into those records, "
            "editing each main record directly at the location decision records are "
            "configured to, under the same rules as any record edit: a Rationale entry for "
            "reasoning about one requirement, with its Evidence, a Constraint entry for a "
            "rule the code must "
            "keep that no test can check, with its Evidence (a principle with none goes "
            "into the Rationale, beside that entry's Evidence, of each requirement that "
            "guards against what it rules out, or is left out), a "
            "Rejected entry for an alternative turned down that no requirement guards "
            "against, with its evidence (including the fix not taken behind an accepted "
            "limit or trade-off); leave the rest, and anything without Evidence or too "
            "slight to decide anything with, in the archived "
            "design.md (spec-check's SKILL.md, Decision records). Then run prose check "
            "on each file changed and compact any it reports as due.")))
    src = [p for p in added if SRC_PATH.search(p)]
    if not src:
        return passes
    tree = git(repo, "rev-parse", f"{sha}^{{tree}}").stdout.strip()
    start = None if base_ref == "HEAD" else merge_base_tree(repo, sha, base_ref)
    shown = ", ".join(src[:SHOWN_SRC]) + (f" and {len(src) - SHOWN_SRC} more"
                                          if len(src) > SHOWN_SRC else "")
    for c in sorted(open_changes(repo, tree)):
        prefix = f"openspec/changes/{c}/"
        now = blob_ids(repo, tree, prefix)
        if start is not None and blob_ids(repo, start, prefix) == now:
            continue  # not this branch's change
        passes.append((("change", c), set(src), f"{PASS_DUE} the pull request's title. The implementation is on the branch of the open change {c} "
                     f"({shown} added): rewrite wording such as \"specification only\", or "
                     "\"will\" for what is now built."))
    return passes


def cmd_pass_due(args):
    repo = repo_root(args.repo)
    # The full id: HEAD's reflog, read for an amend, names commits in full.
    out = git(repo, "rev-parse", "-q", "--verify", f"{args.sha}^{{commit}}", check=False)
    if out.returncode != 0:
        raise Fatal(f"no commit {args.sha}")
    sha = out.stdout.strip()
    base_ref = args.base or default_base(repo)
    # On the base branch every open change counts as the branch's, as
    # spec_check.py's sign command counts them, so the hook and sign agree.
    # base_ref "HEAD" marks that case below; holders stays empty when it is
    # given as HEAD already.
    # Judged by the commit, not HEAD: the hook runs after the whole command,
    # and `git commit && git checkout main` leaves HEAD on another branch.
    # The commit is on the base branch when the local base branch or base_ref
    # holds it: after `git push origin HEAD:main`, only the remote's copy
    # does.
    branch_ref = base_ref
    branch = branch_of(repo, base_ref) if base_ref != "HEAD" else None
    holders = [base_ref] + ([f"refs/heads/{branch}"] if branch else []) \
        if base_ref != "HEAD" else []
    if any(git(repo, "merge-base", "--is-ancestor", sha, ref, check=False).returncode == 0
           for ref in holders):
        base_ref = "HEAD"
    for line in passes_due(repo, sha, base_ref, branch_ref, branch):
        print(line)
    return 0


# -- the GitHub workflow ---------------------------------------------------

# The pull_request actions that hand a pull request back for review. On any
# other action (a push) the workflow fails the check with a change unread,
# but leaves the pull request as it is.
CI_HANDBACKS = ("opened", "reopened", "ready_for_review", "review_requested")
# The workflow template's path in shared-skills.
CI_TEMPLATE = ".agents/skills/spec-check/ci/spec-check.yml"
CI_PIN = "<SPEC_CHECK_SHA>"


def cmd_ci(args):
    path = args.event or os.environ.get("GITHUB_EVENT_PATH")
    if not path:
        raise Fatal("ci reads a pull_request event: pass --event or set GITHUB_EVENT_PATH")
    try:
        with open(path, encoding="utf-8") as fh:
            event = json.load(fh)
        pr, action = event["pull_request"], event.get("action")
        head, base, url = pr["head"]["sha"], pr["base"]["ref"], pr["html_url"]
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise Fatal(f"{path} is not a pull_request event: {e}") from e
    repo = repo_root(args.repo)
    draft = pr.get("draft") is True
    if draft and action != "review_requested":
        print("spec-check: a draft pull request is not handed back for review.")
        return 0
    if git(repo, "cat-file", "-e", f"{head}^{{commit}}", check=False).returncode != 0:
        raise Fatal(f"the pull request's head {head} is not in this clone: check it out with "
                    "fetch-depth: 0")
    base_ref = next((ref for ref in (f"refs/remotes/origin/{base}", f"refs/heads/{base}")
                     if git(repo, "rev-parse", "-q", "--verify", ref, check=False).returncode == 0),
                    None)
    if base_ref is None:
        raise Fatal(f"the base branch {base} is not in this clone: check it out with "
                    "fetch-depth: 0")
    links = openspec_links(repo, head)
    if links:
        # spec-check refuses to judge a tree with a symlink under openspec/,
        # so no change there can be judged read, and the hand-back
        # (marking the pull request ready, or requesting a reviewer) is undone
        # in the block below, as for an unread change; without that, the pull
        # request would reach review while the link stays.
        print(f"::error::{links_problem(links)} (head {head[:12]}); push, and hand back again.")
    else:
        unread = unread_at(repo, head, base_ref)
        if not unread:
            print(f"spec-check: no OpenSpec change is unread at {head[:12]}.")
            if action in CI_HANDBACKS:
                print(f"::notice::{HANDBACK_PASS}")
            return 0
        print(f"::error::spec-check: {', '.join(map(shown, unread))} changed after its last consistency read "
              f"(head {head[:12]}). Do the read (spec-check's SKILL.md, section 2), commit with "
              "`spec_check.py sign --read subagent --report <change>=<file>`, push, and hand "
              "back again.")
    if action in CI_HANDBACKS:
        undo = []
        if not draft:
            undo.append(["pr", "ready", url, "--undo"])
        who = event.get("requested_reviewer") or {}
        team = event.get("requested_team") or {}
        owner = (event.get("repository") or {}).get("owner") or {}
        if action == "review_requested" and isinstance(who.get("login"), str):
            undo.append(["pr", "edit", url, "--remove-reviewer", who["login"]])
        elif action == "review_requested" and isinstance(team.get("slug"), str) \
                and isinstance(owner.get("login"), str):
            undo.append(["pr", "edit", url, "--remove-reviewer",
                         f"{owner['login']}/{team['slug']}"])
        for command in undo:
            try:
                gh(repo, *command)
                print(f"spec-check: ran gh {' '.join(command)}")
            except StackError as e:
                print(f"::warning::spec-check: could not take the hand-back back ({e}); the "
                      "workflow needs pull-requests: write, which a fork's pull request "
                      "does not get.")
    return 1


# setup-ci reads the pin and the template from shared-skills on GitHub,
# never from local files, so any copy of this script writes the same
# workflow.
SHARED_SKILLS = "adamstallard/shared-skills"
CI_SCRIPT = ".agents/skills/spec-check/scripts/spec_check.py"


class NotOnGitHub(StackError):
    """GitHub answered that the object asked for does not exist: HTTP 404, or
    422 for a SHA naming an object of another kind, such as a blob's asked
    for as a tree. It is a StackError, the script's error for a failed read
    of GitHub, so setup-ci reports one that reaches it like any other."""


def github(path, raw=False, paginate=False):
    """What GitHub's REST API returns for path, under repos/<SHARED_SKILLS>/,
    read with `gh api`: parsed JSON, a list of each page's JSON with
    paginate, or the file's text with raw. Raises NotOnGitHub when GitHub
    answers 404 or 422, and StackError for any other failure, such as gh
    missing or signed out, or GitHub unreachable."""
    # github.com always, whatever host GH_HOST names: shared-skills is there.
    args = [GH, "api", f"repos/{SHARED_SKILLS}/{path}", "--hostname", "github.com"]
    if raw:
        args += ["-H", "Accept: application/vnd.github.raw"]
    if paginate:
        args.append("--paginate")
    try:
        r = subprocess.run(args, capture_output=True, timeout=GH_TIMEOUT,
                           env=dict(os.environ, GH_PROMPT_DISABLED="1"))
    except (OSError, subprocess.TimeoutExpired) as e:
        raise StackError(f"gh could not run: {e}") from e
    out, err = (b.decode("utf-8", "replace") for b in (r.stdout, r.stderr))
    if r.returncode != 0:
        if re.search(r"\(HTTP 4(04|22)\)", err):
            raise NotOnGitHub(path)
        why = "; ".join(l.strip() for l in (err or out).splitlines() if l.strip())
        raise StackError(f"`gh api` failed: {why or f'exit {r.returncode}'}")
    if raw:
        return out
    try:
        if not paginate:
            return json.loads(out)
        # gh prints the pages' JSON documents one after another.
        pages, at, decoder = [], 0, json.JSONDecoder()
        while out[at:].strip():
            at += len(out[at:]) - len(out[at:].lstrip())
            page, at = decoder.raw_decode(out, at)
            pages.append(page)
        return pages
    except ValueError as e:
        raise StackError(f"`gh api {path}` printed something that is not JSON: {e}") from e


def newest_commit(head, path):
    """The newest commit in head's history that changed path."""
    return github(f"commits?sha={head}&path={urllib.parse.quote(path)}&per_page=1")[0]["sha"]


def first_with_both(a, b, head):
    """The oldest commit on head's first-parent line whose history holds both
    a and b, for two commits on separate branches that were merged."""
    parents = {c["sha"]: [p["sha"] for p in c["parents"]]
               for page in github(f"compare/{a}...{head}?per_page=100", paginate=True)
               for c in page["commits"]}
    # parents holds every commit in head's history but not in a's. The
    # caller found neither of a and b in the other's history, so b is in
    # parents. A commit outside parents is in a's history, where neither b
    # nor any commit after a can be. So a commit holds b only through
    # commits in parents, and holds a when a is one of its parents or
    # through commits in parents.
    holds = {}

    def holds_both(sha):
        stack = [sha]
        while stack:
            c = stack[-1]
            if c in holds:
                stack.pop()
                continue
            todo = [p for p in parents[c] if p in parents and p not in holds]
            if todo:
                stack.extend(todo)
                continue
            stack.pop()
            got_a = any(p == a or (p in parents and holds[p][0]) for p in parents[c])
            got_b = c == b or any(p in parents and holds[p][1] for p in parents[c])
            holds[c] = (got_a, got_b)
        return holds[sha] == (True, True)

    pin, c = None, head
    while c in parents and holds_both(c):
        pin, c = c, (parents[c] or [None])[0]
    return pin


def default_pin(head):
    """The commit to pin, given main's head. Of the newest commit in head's
    history that changed the script and the newest that changed the
    template, the later, when one is in the other's history. When neither
    is (GitHub's compare says they diverged), the first commit on head's
    first-parent line whose history holds both. Raises StackError when no
    commit holds both."""
    a, b = newest_commit(head, CI_SCRIPT), newest_commit(head, CI_TEMPLATE)
    if a == b:
        return a
    status = github(f"compare/{a}...{b}")["status"]
    if status in ("behind", "ahead"):
        return a if status == "behind" else b
    pin = first_with_both(a, b, head)
    if pin is None:
        raise StackError(f"no commit on main holds both {a} and {b}")
    return pin


def on_main(sha):
    """Whether sha is a commit on main; None when GitHub cannot compare it
    with main: sha is no commit, or a commit with no history in common."""
    try:
        return github(f"compare/main...{sha}")["status"] in ("behind", "identical")
    except NotOnGitHub:
        return None


def check_sha(sha):
    """None if sha is a commit on main, or else why not. Call it only after
    reading main from GitHub. That read shows gh reaches shared-skills, so
    a 404 here means the object asked for is missing, never that gh could
    not see the repository at all."""
    found = on_main(sha)
    if found:
        return None
    if found is False:
        return f"commit {sha} is not on main"
    try:
        github(f"git/commits/{sha}")
        return f"commit {sha} is not on main"
    except NotOnGitHub:
        pass
    # GitHub serves files at a commit's SHA, not at a tag's or a tree's, so
    # no workflow run could download the script at such a pin.
    try:
        target = github(f"git/tags/{sha}")["object"]
    except NotOnGitHub:
        target = None
    if target is not None:
        hint = f"; pass --sha {target['sha']}, the commit it points to" \
            if target.get("type") == "commit" and on_main(target["sha"]) else ""
        return f"{sha} is a tag, not a commit{hint}"
    try:
        github(f"git/trees/{sha}")
        return f"{sha} is a tree, not a commit"
    except NotOnGitHub:
        return f"{sha} is not a commit of {SHARED_SKILLS}"


def cmd_setup_ci(args):
    repo = repo_root(args.repo)
    dest = os.path.join(repo, ".github", "workflows", "spec-check.yml")
    if os.path.exists(dest) and not args.force:
        print(f"spec-check setup-ci: {dest} exists; pass --force to replace it",
              file=sys.stderr)
        return 1
    sha = args.sha
    if sha is not None and not re.fullmatch(r"[0-9a-f]{40}", sha):
        print("spec-check setup-ci: --sha takes a full 40-character commit SHA, never a "
              "branch", file=sys.stderr)
        return 1
    try:
        # Read first, so a GitHub that cannot serve shared-skills at all is
        # refused as such, never taken for a --sha that is not a commit.
        head = github("git/ref/heads/main")["object"]["sha"]
        if sha is None:
            sha = default_pin(head)
        else:
            why = check_sha(sha)
            if why:
                print(f"spec-check setup-ci: {why}; pass --sha with a commit on main of "
                      f"{SHARED_SKILLS}", file=sys.stderr)
                return 1
        # The template is read at the pin, so the workflow's steps and the
        # spec_check.py each run downloads come from one commit.
        try:
            template = github(f"contents/{CI_TEMPLATE}?ref={sha}", raw=True)
        except NotOnGitHub:
            print(f"spec-check setup-ci: commit {sha} has no workflow template ({CI_TEMPLATE})",
                  file=sys.stderr)
            return 1
    except (StackError, KeyError, TypeError, IndexError) as e:
        print(f"spec-check setup-ci: could not read {SHARED_SKILLS} from GitHub ({e}); "
              "setup-ci needs gh installed and signed in (`gh auth login`), and wrote nothing",
              file=sys.stderr)
        return 1
    text = template.replace(CI_PIN, sha)
    os.makedirs(os.path.dirname(dest), exist_ok=True)
    with open(dest, "w", encoding="utf-8") as fh:
        fh.write(text)
    print(f"spec-check: wrote {os.path.relpath(dest, repo)}, pinned to {sha}. Commit it, and "
          "make the `spec-check` check required in the base branch's protection rules.")
    return 0


# -- decision records: the reader's list ------------------------------------------

def cmd_records(args: argparse.Namespace) -> int:
    """list_records. With --json, any failure exits 2, the code README.md
    gives for no answer, where a crash would exit 1."""
    try:
        return list_records(args)
    except Fatal:
        raise
    except Exception as e:
        if not args.json:
            raise
        raise Fatal(f"{type(e).__name__}: {e}") from e


def list_records(args: argparse.Namespace) -> int:
    """Print the files the consistency read of a change is given, which are
    main decision records and the specs and records of referenced stores:
    one path per line with why, or `none`; or, with --json, as one JSON
    object."""
    repo = repo_root(args.repo)
    base_ref = args.base or default_base(repo)

    def run(root: str) -> int:
        corpus = Corpus(root, requirements=False)
        changes, _ = resolve_targets(corpus, [args.change])
        if not changes:
            raise Fatal("records takes a change's name")
        (change,) = changes
        changed = changed_files(repo, base_ref, args.ref)
        no_base = f"no merge base with {base_ref}, so no record was matched by its Paths"
        found = [(rel, why, None) for rel, why in
                 records_for(change, corpus, changed, merge_head(repo, args.ref) is None)]
        stores, unread = read_stores(root)
        config = config_text(root)
        referenced = REFERENCES.search(config) and not NO_REFERENCES.search(config)
        incomplete = [f.message for f in unread] if referenced else []
        if referenced and (missing := openspec_missing()):
            incomplete.append(f"no referenced store was read: {missing}")
        for sid, where in stores:
            failed: list[OSError] = []
            found += [(path, f"in the referenced store {sid}: read it whole", sid)
                      for path in store_files(where, failed.append)]
            if failed:
                incomplete.append(f"the referenced store {sid} cannot be read whole: "
                                  + "; ".join(map(str, failed)))
        if changed is None:
            incomplete.append(no_base)
        if args.json:
            print(json.dumps({"version": JSON_VERSION, "records": [
                {"path": path, "why": why, "store": sid} for path, why, sid in found],
                "incomplete": incomplete}, indent=2))
        else:
            escape = name_escaper([*(path for path, _, _ in found), *(changed or [])])
            for path, why, _ in found:
                print(escape(f"{path}  ({why})"))
            if not found:
                print("none")
        if changed is None:
            print(f"spec-check records: {no_base}", file=sys.stderr)
        return 0

    if args.ref:
        with tempfile.TemporaryDirectory(prefix="spec-check-") as tmp:
            materialize(repo, args.ref, tmp)
            return run(tmp)
    return run(repo)


def cmd_base_specs(args: argparse.Namespace) -> int:
    """Print the specs `sign` applies a change's deltas to, as JSON."""
    repo = repo_root(args.repo)
    with tempfile.TemporaryDirectory(prefix="spec-check-") as tmp:
        materialize(repo, git(repo, "write-tree").stdout.strip(), tmp)
        corpus = Corpus(tmp)
        if args.change not in corpus.changes:
            raise Fatal(f"no open change named {args.change!r} under openspec/changes/")
        stack, findings, complete = build_stack(args.change, corpus, repo)
    if not complete:
        for f in findings:
            if f.severity == "error":
                print(f.text(), file=sys.stderr)
        return 1
    print(json.dumps((stack or Stack(corpus)).texts, indent=2))
    return 0


# -- evidence: whether decision records' evidence still holds -----------------------

# The evidence command checks each piece of evidence in the decision
# records, as record_pieces separates them. It follows the links in a
# piece and runs nothing a record or a fetched page names; only a consistency read judges whether a source still
# says what its entry claims.
EVIDENCE_TIMEOUT = 30
EVIDENCE_MAX_BYTES = 5_000_000
EVIDENCE_MARKER = "<!-- spec-check:evidence -->"
EVIDENCE_TITLE = "spec-check: the evidence behind the decision records"
ISSUES_PAGE = 100
ISSUE_BODY_MAX = 65536
FAILED, NEEDS_READ, UNCHECKED, HOLDING = "Failed", "Needs a read", "Not checked", "Holding"
RECHECK = "Due a recheck"
# `--publish` posts an issue comment naming each piece newly listed under one of these.
ANNOUNCED = (FAILED, NEEDS_READ)
CODE_SPAN = re.compile(r"(`+)(.+?)(?<!`)\1(?!`)")
QUOTED = re.compile(r"\"[^\"]*\"|“[^”]*”")
DATED = re.compile(r"(?<![0-9])([0-9]{4}-[0-9]{2}-[0-9]{2})(?![0-9])")
GITHUB_BLOB = re.compile(r"https?://(?:www\.)?github\.com/([\w.-]+)/([\w.-]+)/blob/([0-9a-f]{7,40})/([^#?]+)")
MD_OPEN = re.compile(r"(?<!\\)\[[^\]\n]*\]\(")
MD_LINK = re.compile(r"\[[^\]\n]*\]\(([^()\s<>]+)\)")
MD_ODD = re.compile(r"\[[^\]\n]*\]\(\S*")
BARE_URL = re.compile(r"https?://\S+")
URL_TRAILER = ".,;:!?'\"*_`>]"


def real_day(text: str) -> bool:
    try:
        datetime.date.fromisoformat(text)
    except ValueError:
        return False
    return True


class Piece:
    """One piece of evidence, where it sits, and what checking it found."""

    def __init__(self, record: str, entry: str, text: str) -> None:
        self.record = record    # the record's path
        self.entry = entry      # the entry's bold title, such as "Rationale: X."
        self.text = text
        self.group = HOLDING
        self.why: list[str] = []
        dates = [d for d in DATED.findall(text) if real_day(d)]
        self.date: str | None = min(dates) if dates else None

    def line(self) -> str:
        """The piece's bullet in a report. `--publish` compares bullets across
        runs to find newly listed pieces, so a change to this format
        announces every piece again."""
        return f"- `{self.record}` · **{self.entry}** · {self.text}"


def code_spans(text: str) -> list[tuple[int, int]]:
    return [m.span() for m in CODE_SPAN.finditer(text)]


def in_spans(at: int, spans: list[tuple[int, int]]) -> bool:
    return any(start <= at < end for start, end in spans)


def split_pieces(value: str) -> list[str]:
    """The pieces of a Constraint's Evidence value: its parts between
    semicolons outside code spans and double-quoted text, without the
    empty ones."""
    spans = code_spans(value) + [m.span() for m in QUOTED.finditer(value)]
    out: list[str] = []
    start = 0
    for i, ch in enumerate(value):
        if ch == ";" and not in_spans(i, spans):
            out.append(value[start:i])
            start = i + 1
    out.append(value[start:])
    return [p.strip() for p in out if p.strip()]


def record_pieces(rel: str, text: str) -> list[Piece]:
    pieces: list[Piece] = []
    rec: Any = parse_record(text)
    for e in rec.entries:
        parts: dict[str, list[Any]] = e.parts
        evidence: list[list[Any]] = e.evidence
        entry = f"{e.kind}: {e.title}"
        # The record format separates pieces in one place only: a
        # Constraint's single Evidence line, at semicolons. parse_record
        # puts each Evidence line of a Rationale in e.evidence, one piece
        # each, and a Constraint's Evidence or a Rejected entry's Lost
        # because in e.parts; a Lost because line is one piece too.
        values = [str(v).strip() for _, v in evidence]
        if "Evidence" in parts:
            values += split_pieces(str(parts["Evidence"][1]))
        if "Lost because" in parts:
            values.append(str(parts["Lost because"][1]).strip())
        pieces += [Piece(rel, entry, v) for v in values if v]
    return pieces


def trim_url(url: str) -> str:
    """A bare URL without the punctuation that ends the sentence around it."""
    while url:
        if url[-1] in URL_TRAILER:
            url = url[:-1]
        elif url[-1] == ")" and url.count(")") > url.count("("):
            url = url[:-1]
        else:
            break
    return url


def piece_links(text: str) -> list[tuple[str, str]]:
    """(kind, value) for each link in a piece, outside code spans. The
    command reads two forms only: a Markdown link `[text](target)`, whose
    target holds no space, parenthesis or angle bracket, and a bare http(s)
    URL. kind is `url`; `file` for a target with no scheme, which names a
    repository file; or `other` for a link it does not read: a Markdown
    link in another form, another scheme, or a URL holding a character
    outside ASCII. Nothing else in a piece, such as #211 or a commit hash,
    is a link."""
    spans = code_spans(text)
    out: list[tuple[str, str]] = []
    taken: list[tuple[int, int]] = []
    for m in MD_OPEN.finditer(text):
        if in_spans(m.start(), spans):
            continue
        link = MD_LINK.match(text, m.start())
        if link is None:
            # Where a link in another form ends is unclear, so the rest of
            # the word is taken: a URL inside it is not read either.
            odd = MD_ODD.match(text, m.start())
            assert odd is not None  # MD_ODD matches wherever MD_OPEN does
            taken.append(odd.span())
            out.append(("other", odd[0]))
            continue
        taken.append(link.span())
        target = link[1]
        if re.match(r"https?://", target):
            out.append(("url", target))
        elif re.match(r"[a-z][a-z0-9+.-]*:", target, re.I):
            out.append(("other", link[0]))
        else:
            out.append(("file", target))
    for m in BARE_URL.finditer(text):
        if in_spans(m.start(), spans) or in_spans(m.start(), taken):
            continue
        out.append(("url", trim_url(m.group(0))))
    return [("other", v) if k == "url" and not v.isascii() else (k, v) for k, v in out]


def http_get(url: str) -> tuple[int | None, bytes | None, str]:
    """(status, body, why it failed) for a GET of url, following redirects.
    The status is None when no answer came."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": "spec-check"})
        with urllib.request.urlopen(req, timeout=EVIDENCE_TIMEOUT) as r:
            return int(r.status), bytes(r.read(EVIDENCE_MAX_BYTES)), ""
    except urllib.error.HTTPError as e:
        return int(e.code), None, f"answers {e.code}"
    except urllib.error.URLError as e:
        return None, None, f"no answer ({e.reason})"
    except (OSError, ValueError, http.client.HTTPException) as e:
        return None, None, f"no answer ({e})"


class EvidenceChecker:
    """Checks pieces against one tree: the working tree, or a ref's."""

    def __init__(self, repo: str, ref: str | None) -> None:
        self.repo, self.ref = repo, ref
        self.fetched: dict[str, tuple[int | None, bytes | None, str]] = {}
        origin = git(repo, "remote", "get-url", "origin", check=False)
        self.slug = remote_slug(origin.stdout) if origin.returncode == 0 else ""

    def get(self, url: str) -> tuple[int | None, bytes | None, str]:
        if url not in self.fetched:
            self.fetched[url] = http_get(url)
        return self.fetched[url]

    def exists(self, path: str) -> bool:
        """Whether a path, relative to the root, is in the checked tree."""
        if path in ("", ".", "..") or path.startswith("../") or path.startswith("/"):
            return False
        if self.ref is None:
            # Each name exactly as written: a file system that ignores case
            # would open F.MD for f.md, but GitHub would not resolve that link.
            folder = self.repo
            for name in path.split("/"):
                try:
                    if name not in os.listdir(folder):
                        return False
                except OSError:
                    return False
                folder = os.path.join(folder, name)
            return True
        return git(self.repo, "cat-file", "-e", f"{self.ref}:{path}", check=False).returncode == 0

    def unread(self, path: str) -> str | None:
        """Why a repository path is not checked, or None if it is."""
        if path == ".":
            return "a link to the repository's root is not checked"
        if any(c in '"\\' or ord(c) < 32 or ord(c) == 127 for c in path) or path.endswith(" "):
            return f"{path!r} has a name git quotes, which this command does not check"
        # The path itself, or a folder above it, may be a submodule.
        parts = path.split("/")
        for i in range(1, len(parts) + 1):
            prefix = "/".join(parts[:i])
            # The index lists the working tree's submodules; a ref's tree lists its own.
            listing = ["ls-files", "--stage"] if self.ref is None else ["ls-tree", self.ref]
            out = git(self.repo, *listing, "-z", "--", f":(literal){prefix}", check=False).stdout
            # Each entry is "<mode> <hash> ...\t<path>". Listing a folder also
            # lists what it holds, so only an entry for the prefix itself counts.
            if any(e.startswith("160000 ") and e.split("\t", 1)[-1] == prefix
                   for e in out.split("\0")):
                return f"{prefix} is a submodule, which this command does not check"
        return None

    def url(self, url: str) -> tuple[str, str]:
        try:
            host = urllib.parse.urlsplit(url).hostname
        except ValueError:  # such as a placeholder in brackets: https://[host]/
            host = None
        if not host:
            return FAILED, f"{url} has no host"
        status, _, why = self.get(url)
        if status in (404, 410):
            return FAILED, f"{url} answers {status}"
        if status is not None and status < 400:
            return HOLDING, ""
        return UNCHECKED, f"{url}: {why}"

    def blob(self, url: str, m: re.Match[str]) -> tuple[str, str]:
        """Code cited at a commit by a GitHub URL, compared with the file now:
        in the checked tree for this repository, else on the other
        repository's default branch."""
        owner, name, sha, path = m.groups()
        if f"{owner}/{name}".lower() == self.slug:
            # The path as GitHub resolves it, without `..`, `.` or extra slashes.
            local = posixpath.normpath(urllib.parse.unquote(path))
            return self.local_code(sha, local, by_url=True)
        status, old, why = self.get(f"https://raw.githubusercontent.com/{owner}/{name}/{sha}/{path}")
        if status in (404, 410):
            return FAILED, f"{url} answers {status}"
        if old is None:
            return UNCHECKED, f"cannot read {path} at {sha[:12]}: {why}"
        status, now, why = self.get(f"https://raw.githubusercontent.com/{owner}/{name}/HEAD/{path}")
        if status in (404, 410):
            return NEEDS_READ, f"{path} is gone from {owner}/{name}'s default branch since {sha[:12]}"
        if now is None:
            return UNCHECKED, f"cannot read {path} on {owner}/{name}'s default branch: {why}"
        if now != old:
            return NEEDS_READ, f"{path} has changed on {owner}/{name}'s default branch since {sha[:12]}"
        return HOLDING, ""

    def local_code(self, sha: str, path: str, by_url: bool = False) -> tuple[str, str]:
        """A repository file cited at a commit, compared with the checked
        tree's. When the file is gone from the tree but the cited commit holds
        it, a GitHub URL still shows that version, so only a file link fails."""
        here = self.exists(path)
        if not here and not by_url:
            return FAILED, f"{path} is missing from the checked tree"
        if git(self.repo, "cat-file", "-e", f"{sha}:{path}", check=False).returncode != 0:
            # A URL to a path its commit lacks answers 404 on GitHub; a file
            # link's file is in the tree, so it is just not checked. ls-tree
            # distinguishes a path the commit lacks from one whose objects
            # this clone lacks, as in a partial clone.
            listed = git(self.repo, "ls-tree", "-z", "--name-only", sha, "--",
                         f":(literal){path}", check=False)
            if by_url and listed.returncode == 0 and not listed.stdout:
                return FAILED, f"{path} is not in {sha}, so its URL answers 404"
            return UNCHECKED, f"cannot read {path} at {sha}"
        if not here:
            return NEEDS_READ, f"{path} is gone from the checked tree since {sha}"
        # git diff, not a byte comparison, so that a folder, and a file under
        # a filter such as eol=crlf, compare as git stores them.
        diff = git(self.repo, "diff", "--quiet", sha, *([self.ref] if self.ref else []),
                   "--", f":(literal){path}", check=False)
        if diff.returncode == 1:
            return NEEDS_READ, f"{path} has changed since {sha}"
        if diff.returncode != 0:
            return UNCHECKED, f"cannot compare {path} with {sha}: {diff.stderr.strip()}"
        return HOLDING, ""

    def judge(self, piece: Piece) -> None:
        found: list[tuple[str, str]] = []
        for kind, value in piece_links(piece.text):
            if kind == "other":
                found.append((UNCHECKED, f"{value} is a link in a form this command does not read"))
            elif kind == "url":
                m = GITHUB_BLOB.match(value)
                found.append(self.blob(value, m) if m else self.url(value))
            else:
                target = urllib.parse.unquote(value.split("#")[0].split("?")[0])
                # A target starting with `/` is read from the repository's root.
                path = posixpath.normpath(target.lstrip("/") if target.startswith("/") else
                                          posixpath.join(posixpath.dirname(piece.record), target))
                # `at <commit>`, with an optional comma, right before the link
                # cites the file at that commit.
                at = re.search(rf"\bat\s+([0-9a-f]{{7,40}})\s*,?\s*\[[^\]\n]*\]\({re.escape(value)}\)",
                               piece.text)
                why = self.unread(path)
                found.append((UNCHECKED, why) if why
                             else self.local_code(at[1], path) if at
                             else (HOLDING, "") if self.exists(path)
                             else (FAILED, f"{path} is missing from the checked tree"))
        if not found:
            piece.group, piece.why = UNCHECKED, ["it holds no link to check"]
            return
        for group in (FAILED, NEEDS_READ, UNCHECKED):
            whys = [why for g, why in found if g == group]
            if whys:
                piece.group, piece.why = group, whys
                return
        piece.group = HOLDING


def evidence_report(pieces: list[Piece], records: int, where: str) -> str:
    """The report: each piece in its group, the holding ones counted, and
    the dated ones listed for a recheck, oldest first."""
    out = [f"Checked {len(pieces)} pieces of evidence in {records} decision records, {where}."]
    for group in (FAILED, NEEDS_READ, UNCHECKED):
        listed = [p for p in pieces if p.group == group]
        out += ["", f"## {group} ({len(listed)})"]
        if listed:
            out.append("")
        for p in listed:
            out.append(p.line())
            out += [f"  - {why}" for why in p.why]
    holding = sum(1 for p in pieces if p.group == HOLDING)
    out += ["", f"## {HOLDING} ({holding})", "",
            f"{holding} pieces whose links hold. Their claims were not read: only a consistency "
            "read checks whether a source still says what its entry claims."]
    dated = sorted((p for p in pieces if p.date), key=lambda p: str(p.date))
    out += ["", f"## {RECHECK} ({len(dated)})", "",
            "Pieces holding a date, such as when a measurement ran, oldest first. This command "
            "reruns none of them."]
    if dated:
        out.append("")
    out += [f"- {p.date} · {p.line()[2:]}" for p in dated]
    return "\n".join(out) + "\n"


def listed_lines(report: str) -> set[tuple[str, str]]:
    """(group, bullet) for each piece a report lists under a group in
    ANNOUNCED."""
    out: set[tuple[str, str]] = set()
    group = None
    for line in report.splitlines():
        if line.startswith("## "):
            group = line[3:].rsplit(" (", 1)[0]
        elif line.startswith("- ") and group in ANNOUNCED:
            out.add((group, line))
    return out


def evidence_issue_api(repo: str, method: str, path: str,
                       payload: dict[str, str] | None = None) -> Any:
    """GitHub's answer to one REST call on this repository's issues, through
    gh, which fills {owner} and {repo} from the repository."""
    args = ["api", path, "-X", method]
    if payload is None:
        return json.loads(gh(repo, *args))
    with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False, encoding="utf-8") as fh:
        json.dump(payload, fh)
    try:
        return json.loads(gh(repo, *args, "--input", fh.name))
    finally:
        os.unlink(fh.name)


# An issue number or an @mention standing alone, which GitHub would link
# or notify, with its `owner/repo` if it has one. It may not follow a word
# character or `-` (inside a word), `/` or `#` (a URL's path or fragment, or
# a reference joined to another), `?`, `=`, `&` or `~` (a URL's query), `.`
# or `@` (an email address), or `\` (an escape).
GITHUB_REFERENCE = re.compile(
    r"(?<![\w/#&.@=?~\\-])(?:(?:[\w.-]+/[\w.-]+)?#\d+|@[A-Za-z0-9][\w-]*)\b")


def issue_safe(report: str) -> str:
    """The report with each `#N` and `@name` outside code spans written as
    inline code, so that GitHub neither links nor notifies."""
    out: list[str] = []
    for line in report.split("\n"):
        spans = code_spans(line)
        out.append(GITHUB_REFERENCE.sub(
            lambda m: m.group(0) if in_spans(m.start(), spans) else f"`{m.group(0)}`", line))
    return "\n".join(out)


def same_account(a: str, b: str) -> bool:
    """Whether two logins name one account. GitHub's GraphQL API reports a
    GitHub App bot's login as `name`, and its REST API as `name[bot]`, so
    the two forms are one account here. publish_evidence passes the GraphQL
    viewer's login, and find_evidence_issue the REST opener's. A person
    `foo` and an App's bot `foo[bot]` would match too, which needs an App
    named after the person who runs the check."""
    return a.removesuffix("[bot]") == b.removesuffix("[bot]")


def find_evidence_issue(repo: str, login: str) -> dict[str, Any] | None:
    """The oldest open issue, not a pull request, that the account `login`
    opened and whose body starts with the marker."""
    page = 1
    while True:
        issues = evidence_issue_api(
            repo, "GET", "repos/{owner}/{repo}/issues?state=open&sort=created&direction=asc"
            f"&per_page={ISSUES_PAGE}&page={page}")
        for issue in issues:
            if "pull_request" not in issue and same_account(issue["user"]["login"], login) \
                    and str(issue.get("body") or "").startswith(EVIDENCE_MARKER):
                return issue
        if len(issues) < ISSUES_PAGE:
            return None
        page += 1


def publish_evidence(repo: str, report: str, today: str) -> None:
    """Writes the report to the evidence issue, and comments there on each
    piece under an announced group that the old body did not list under
    that group. Raises StackError, ValueError,
    KeyError or TypeError when it cannot."""
    # The account the token acts as, which must be the account that opened
    # the issue (by same_account), or each run opens a new one. Actions'
    # GITHUB_TOKEN is an installation token. GitHub's docs run this query
    # with one, but do not say what it returns, so same_account accepts
    # both forms of a bot's login:
    # https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/authenticating-as-a-github-app-installation
    viewer = json.loads(gh(repo, "api", "graphql", "-f", "query={viewer{login}}"))
    login = viewer["data"]["viewer"]["login"]
    report = issue_safe(report)
    body = f"{EVIDENCE_MARKER}\n{today}\n\n{report}"
    # Checked before any write. Otherwise the comment would post, GitHub
    # would refuse the body, and every later run would post it again.
    if len(body) > ISSUE_BODY_MAX:
        raise StackError(f"the report is {len(body)} characters, over GitHub's {ISSUE_BODY_MAX}-"
                         "character limit for an issue body")
    issue = find_evidence_issue(repo, login)
    if issue is None:
        evidence_issue_api(repo, "POST", "repos/{owner}/{repo}/issues",
                           {"title": EVIDENCE_TITLE, "body": body})
        return
    number = issue["number"]
    # Bullets compare without backticks, so how issue_safe quoted the old
    # body, or whether it did, never makes a bullet look new.
    old = {(g, line.replace("`", "")) for g, line in
           listed_lines(str(issue.get("body") or ""))}
    new = sorted((gl for gl in listed_lines(report) if (gl[0], gl[1].replace("`", "")) not in old),
                 key=lambda gl: (ANNOUNCED.index(gl[0]), gl[1]))
    # The comment goes first: if it fails, the old body stays, and the
    # next run announces the same pieces again rather than none.
    if new:
        lines = [f"Newly listed in the evidence report of {today}:"]
        for group in ANNOUNCED:
            bullets = [line for g, line in new if g == group]
            if bullets:
                lines += ["", f"## {group}", "", *bullets]
        evidence_issue_api(repo, "POST", f"repos/{{owner}}/{{repo}}/issues/{number}/comments",
                           {"body": "\n".join(lines) + "\n"})
    evidence_issue_api(repo, "PATCH", f"repos/{{owner}}/{{repo}}/issues/{number}", {"body": body})


def cmd_evidence(args: argparse.Namespace) -> int:
    if args.publish and (args.capability or args.entry):
        print("spec-check evidence: --publish covers every record, so it takes no --capability "
              "or --entry; nothing was written", file=sys.stderr)
        return 2
    repo = repo_root(args.repo)

    def read(root: str) -> tuple[dict[str, str], str]:
        corpus: Any = Corpus(root, requirements=False)
        return {str(k): str(v) for k, v in corpus.records.items()}, str(corpus.template)

    if args.ref:
        if git(repo, "rev-parse", "-q", "--verify", f"{args.ref}^{{commit}}",
               check=False).returncode != 0:
            raise Fatal(f"no commit {args.ref}")
        with tempfile.TemporaryDirectory(prefix="spec-check-") as tmp:
            materialize(repo, args.ref, tmp)
            records, template = read(tmp)
    else:
        records, template = read(repo)
    if args.capability:
        rel = record_path(template, args.capability)
        if rel not in records:
            raise Fatal(f"no decision record for {args.capability} (looked for {rel})")
        records = {rel: records[rel]}
    pieces = [p for rel in sorted(records) for p in record_pieces(rel, records[rel])]
    if args.entry:
        title = args.entry.strip().strip("*").strip()
        pieces = [p for p in pieces if p.entry == title]
        if not pieces:
            raise Fatal(f"no entry titled {title!r} holds evidence")
    checker = EvidenceChecker(repo, args.ref)
    for p in pieces:
        checker.judge(p)
    where = f"at {args.ref}" if args.ref else "in the working tree"
    report = evidence_report(pieces, len({p.record for p in pieces}) if args.entry
                             else len(records), where)
    print(report, end="")
    if args.publish:
        today = datetime.datetime.now(datetime.timezone.utc).date().isoformat()
        try:
            publish_evidence(repo, report, today)
        except (StackError, ValueError, KeyError, TypeError) as e:
            print(f"spec-check evidence: could not write the evidence issue: {e}",
                  file=sys.stderr)
            return 1
    return 0


def main(argv=None):
    # A file name that is not UTF-8 reaches messages as git() reads it, with
    # its bytes escaped. A stream whose error handler already writes them
    # back as bytes, such as surrogateescape, keeps doing so; a strict one
    # shows them escaped, never a crash.
    for stream in (sys.stdout, sys.stderr):
        if getattr(stream, "errors", None) == "strict" and hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    # allow_abbrev: `--json sign` must be refused, not read as --json-version.
    p = argparse.ArgumentParser(prog="spec_check.py", description=__doc__.split("\n\n")[0],
                                allow_abbrev=False)
    p.add_argument("--json-version", action="version", version=str(JSON_VERSION),
                   help="print the version of what sign --json and records --json print")
    sub = p.add_subparsers(dest="cmd", required=True)

    c = sub.add_parser("check", help="mechanical checks over changes or specs")
    c.add_argument("targets", nargs="*")
    c.add_argument("--repo")
    c.add_argument("--ref", help="read openspec/ from this git ref, not the working tree")
    c.add_argument("--base", help="the ref citations are checked against (default: origin/HEAD, origin/main, main)")
    c.add_argument("--no-validate", action="store_true")
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=cmd_check)

    g = sub.add_parser("sign", help="check the staged openspec change and print the trailer")
    g.add_argument("--read", required=True, choices=["subagent", "self", "deferred"],
                   help="who did the round's consistency read, or deferred inside a round")
    g.add_argument("--amended", type=int, default=0, help="amendments the read led to")
    g.add_argument("--open", type=int, default=0, help="open questions left in design.md")
    g.add_argument("--report", action="append", metavar="CHANGE=FILE",
                   help="the consistency read's report of a due change (repeat for each)")
    g.add_argument("--repo")
    g.add_argument("--base")
    g.add_argument("--no-validate", action="store_true")
    g.add_argument("--json", action="store_true",
                   help="print the result as JSON (README.md, \"JSON for programs\")")
    g.set_defaults(fn=cmd_sign)

    v = sub.add_parser("verify-staged")
    v.add_argument("line")
    v.set_defaults(fn=cmd_verify_staged)

    vc = sub.add_parser("verify-commit")
    vc.add_argument("sha")
    vc.add_argument("value")
    vc.set_defaults(fn=cmd_verify_commit)

    pd = sub.add_parser("pass-due", help="the current-state passes a commit starts (the "
                                          "commit hook)")
    pd.add_argument("sha")
    pd.add_argument("--repo")
    pd.add_argument("--base")
    pd.set_defaults(fn=cmd_pass_due)

    ci = sub.add_parser("ci", help="the GitHub workflow's check of a pull request event")
    ci.add_argument("--event", help="the event JSON (default: $GITHUB_EVENT_PATH)")
    ci.add_argument("--repo")
    ci.set_defaults(fn=cmd_ci)

    su = sub.add_parser("setup-ci", help="write the GitHub workflow into a repository")
    su.add_argument("--repo")
    su.add_argument("--sha", help="the commit on shared-skills' main to pin (default: the "
                                   "newest commit on main that changed spec_check.py or "
                                   "the workflow template, or, when the two were merged "
                                   "separately, the first commit on main's first-parent "
                                   "line holding both)")
    su.add_argument("--force", action="store_true")
    su.set_defaults(fn=cmd_setup_ci)

    r = sub.add_parser("records", help="the decision records a change's consistency read is given")
    r.add_argument("change")
    r.add_argument("--repo")
    r.add_argument("--ref", help="read openspec/ from this git ref, not the working tree")
    r.add_argument("--base", help="the branch the change targets (default: origin/HEAD, origin/main, main)")
    r.add_argument("--json", action="store_true",
                   help="print the files as JSON (README.md, \"JSON for programs\")")
    r.set_defaults(fn=cmd_records)

    bs = sub.add_parser("base-specs", help="the specs sign applies a change's deltas to, as JSON")
    bs.add_argument("change")
    bs.add_argument("--repo")
    bs.set_defaults(fn=cmd_base_specs)

    ev = sub.add_parser("evidence", help="check that the evidence in decision records still holds")
    ev.add_argument("--repo")
    ev.add_argument("--ref", help="read the records and files from this git ref, not the working "
                                  "tree")
    ev.add_argument("--capability", help="check only this capability's record")
    ev.add_argument("--entry", help="check only the entry with this bold title, such as "
                                    "\"Rationale: X.\"")
    ev.add_argument("--publish", action="store_true",
                    help="write the report to the evidence issue (every record only)")
    ev.set_defaults(fn=cmd_evidence)

    args = p.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        return args.fn(args)
    except Fatal as e:
        print(f"spec-check: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
