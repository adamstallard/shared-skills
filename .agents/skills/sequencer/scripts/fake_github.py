"""A repository in memory, standing in for GitHub in the sequencer's tests,
and an OpenSpec reader that parses deltas itself. Nothing here reaches
GitHub or runs the OpenSpec CLI.
"""

import hashlib
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from changes import Deltas
from data import (Author, Blocker, Comment, EditRefused, Entry, Issue, PullRequest, ReadRefused,
                  RequestEvent, Review, Run)

REPO = "adamstallard/shared-skills"
EPOCH = datetime(2026, 11, 1, tzinfo=timezone.utc)


def at(minutes: int) -> str:
    return (EPOCH + timedelta(minutes=minutes)).strftime("%Y-%m-%dT%H:%M:%SZ")


@dataclass(frozen=True)
class Symlink:
    target: str


FileValue = str | Symlink


def blob_sha(data: bytes) -> str:
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def person(login: str, association: str = "NONE") -> Author:
    return Author(login, "User", association)


def bot(slug: str) -> Author:
    return Author(f"{slug}[bot]", "Bot", "NONE")


@dataclass
class FakeRepo:
    repo: str = REPO
    default: str = "main"
    default_files: dict[str, FileValue] = field(default_factory=lambda: {})
    issues: dict[int, Issue] = field(default_factory=lambda: {})
    pulls: dict[int, PullRequest] = field(default_factory=lambda: {})
    heads: dict[str, dict[str, FileValue]] = field(default_factory=lambda: {})
    permissions: dict[str, str] = field(default_factory=lambda: {})
    permissions_refused: bool = False
    relations: dict[int, tuple[list[Blocker], int]] = field(default_factory=lambda: {})
    relations_refused: bool = False
    comments_of: dict[int, list[Comment]] = field(default_factory=lambda: {})
    closed: dict[int, Issue | PullRequest] = field(default_factory=lambda: {})
    refuse_reads: set[str] = field(default_factory=lambda: set())
    refuse_edits: set[int] = field(default_factory=lambda: set())
    me: Author | None = None
    edits: list[tuple[int, str]] = field(default_factory=lambda: [])
    labels_added: list[tuple[int, str]] = field(default_factory=lambda: [])
    labels_removed: list[tuple[int, str]] = field(default_factory=lambda: [])
    created: list[int] = field(default_factory=lambda: [])
    dispatches: list[dict[str, str]] = field(default_factory=lambda: [])
    run_outcomes: list[str] = field(default_factory=lambda: [])   # each dispatch's run conclusion, in turn
    refuse_dispatch: bool = False
    blob_reads: list[str] = field(default_factory=lambda: [])
    calls: list[str] = field(default_factory=lambda: [])
    # number -> the text body() finds in place of the stored body, as if a
    # person edited it during the run
    on_body_read: dict[int, str] = field(default_factory=lambda: {})
    _runs: list[Run] = field(default_factory=lambda: [])
    _blobs: dict[str, bytes] = field(default_factory=lambda: {})

    # -- building

    def add_issue(self, n: int, body: str = "", author: Author | None = None, created: int | None = None,
                  labels: tuple[str, ...] = ()) -> Issue:
        i = Issue(n, f"Issue {n}", body, author or person("li"), at(n if created is None else created),
                  list(labels))
        self.issues[n] = i
        return i

    def add_pull(self, n: int, body: str = "", author: Author | None = None, created: int | None = None,
                 files: dict[str, FileValue] | None = None, base: str = "main", head_ref: str | None = None,
                 draft: bool = False, closing: tuple[int, ...] = (), removed: tuple[str, ...] = (),
                 head_repository: str | None = None) -> PullRequest:
        files = dict(files or {})
        sha = f"head{n}"
        tree = dict(self.default_files)
        tree.update(files)
        for r in removed:
            tree.pop(r, None)
        self.heads[sha] = tree
        p = PullRequest(n, f"PR {n}", body, author or person("li"), at(n if created is None else created),
                        draft, base, head_ref or f"branch-{n}", head_repository or self.repo, sha,
                        [(self.repo, c) for c in closing], [*files, *removed], set(removed))
        self.pulls[n] = p
        return p

    def entries(self, files: dict[str, FileValue]) -> list[Entry]:
        out: list[Entry] = []
        dirs: set[str] = set()
        for path, value in sorted(files.items()):
            parts = path.split("/")
            for i in range(1, len(parts)):
                dirs.add("/".join(parts[:i]))
            if isinstance(value, Symlink):
                data, mode = value.target.encode(), "120000"
            else:
                data, mode = value.encode(), "100644"
            sha = blob_sha(data)
            self._blobs[sha] = data
            out.append(Entry(path, mode, sha))
        out += [Entry(d, "040000", "t" + d) for d in sorted(dirs)]
        return out

    # -- the Repo interface

    def repository(self) -> str:
        return self.repo

    def default_branch(self) -> str:
        return self.default

    def default_sha(self) -> str:
        return "main-sha"

    def viewer(self) -> Author | None:
        return self.me

    def open_issues(self) -> list[Issue]:
        return [self.issues[n] for n in sorted(self.issues)]

    def blocked_by(self, numbers: list[int]) -> dict[int, tuple[list[Blocker], int]] | None:
        if self.relations_refused:
            return None
        return {n: self.relations.get(n, ([], 0)) for n in numbers}

    def open_pulls(self) -> list[PullRequest]:
        for n in self.pulls:
            if f"files:{n}" in self.refuse_reads:
                raise ReadRefused(f"#{n}'s changed files")
        return [self.pulls[n] for n in sorted(self.pulls)]

    def permission(self, login: str) -> str | None:
        self.calls.append(f"permission {login}")
        if self.permissions_refused:
            return None
        return self.permissions.get(login, "none")

    def issue(self, number: int) -> Issue | None:
        found = self.issues.get(number) or self.closed.get(number)
        return found if isinstance(found, Issue) else None

    def comments(self, number: int) -> list[Comment]:
        self.calls.append(f"comments {number}")
        return list(self.comments_of.get(number, []))

    def tree(self, sha: str) -> list[Entry]:
        if sha == "main-sha":
            return self.entries(self.default_files)
        if sha not in self.heads:
            raise ReadRefused(f"the tree of {sha}")
        return self.entries(self.heads[sha])

    def blob(self, sha: str) -> bytes:
        self.blob_reads.append(sha)
        return self._blobs[sha]

    def default_file(self, path: str) -> str | None:
        v = self.default_files.get(path)
        return v if isinstance(v, str) else None

    def body(self, number: int) -> str:
        if number in self.on_body_read:
            text = self.on_body_read.pop(number)
            self._set_body(number, text)
        item = self.issues.get(number) or self.pulls.get(number) or self.closed.get(number)
        if item is None:
            raise ReadRefused(f"#{number}'s body")
        return item.body

    def _set_body(self, number: int, body: str) -> None:
        item = self.issues.get(number) or self.pulls.get(number) or self.closed.get(number)
        assert item is not None
        item.body = body

    def edit_body(self, number: int, body: str) -> None:
        if number in self.refuse_edits:
            raise EditRefused("HTTP 403: Resource not accessible by integration")
        self.edits.append((number, body))
        self._set_body(number, body)

    def create_issue(self, title: str, body: str, labels: list[str]) -> int:
        n = max([*self.issues, *self.pulls, *self.closed, 0]) + 1
        self.issues[n] = Issue(n, title, body, self.me or person("li"), at(10000), list(labels))
        self.created.append(n)
        return n

    def add_label(self, number: int, label: str) -> None:
        self.labels_added.append((number, label))
        self.issues[number].labels.append(label)

    def remove_label(self, number: int, label: str) -> None:
        self.labels_removed.append((number, label))
        self.issues[number].labels.remove(label)

    def dispatch(self, workflow: str, inputs: dict[str, str]) -> None:
        if self.refuse_dispatch:
            raise EditRefused("HTTP 403: Must have admin rights to Repository")
        self.dispatches.append(dict(inputs))
        outcome = self.run_outcomes.pop(0) if self.run_outcomes else "success"
        self._runs.insert(0, Run(len(self.dispatches), f"sequencer {inputs['request']}", "completed", outcome))

    def runs(self, workflow: str) -> list[Run]:
        return list(self._runs)

    # -- reading edits back

    def edited(self, number: int) -> list[str]:
        return [b for n, b in self.edits if n == number]


def review(login: str, commit: str, state: str = "APPROVED", body: str = "", thread: bool = False,
           typename: str = "User") -> Review:
    return Review(Author(login, typename), state, body, commit, thread)


def requested(login: str, minute: int, removed: bool = False) -> RequestEvent:
    return RequestEvent(login, removed, at(minute))


# --- an OpenSpec reader for tests ------------------------------------------------

_REQ = re.compile(r"^###\s+Requirement:\s*(.+?)\s*$")
_SECTION = re.compile(r"^##\s+(ADDED|MODIFIED|REMOVED|RENAMED)\s+Requirements\s*$")
_FROM = re.compile(r"^\s*-\s*FROM:\s*`?###\s*Requirement:\s*(.+?)`?\s*$")
_TO = re.compile(r"^\s*-\s*TO:\s*`?###\s*Requirement:\s*(.+?)`?\s*$")


class FakeCli:
    """Reads `### Requirement:` headers under `## ADDED|MODIFIED|REMOVED|RENAMED
    Requirements` sections. A change whose files hold `REFUSE: <reason>`
    is refused with that reason."""

    def __init__(self, problem: str | None = None) -> None:
        self._problem = problem
        self.read: list[str] = []
        self.settings_seen: list[dict[str, str]] = []

    def problem(self) -> str | None:
        return self._problem

    def spec_requirements(self, files: dict[str, str]) -> set[str]:
        out: set[str] = set()
        for text in files.values():
            for line in text.splitlines():
                m = _REQ.match(line)
                if m:
                    out.add(m.group(1))
        return out

    def deltas(self, name: str, files: dict[str, str], settings: dict[str, str]) -> Deltas | str:
        self.read.append(name)
        self.settings_seen.append(dict(settings))
        for text in files.values():
            m = re.search(r"REFUSE: (.+)", text)
            if m:
                return m.group(1)
        d = Deltas([], [], [], [])
        for path, text in sorted(files.items()):
            if not path.startswith("specs/"):
                continue
            cap = path[len("specs/"):].rpartition("/")[0]
            section = ""
            pending: str | None = None
            for line in text.splitlines():
                s = _SECTION.match(line)
                if s:
                    section = s.group(1)
                    continue
                if section == "RENAMED":
                    f, t = _FROM.match(line), _TO.match(line)
                    if f:
                        pending = f.group(1)
                    elif t and pending:
                        d.renamed.append((pending, t.group(1)))
                        d.targets.add((cap, pending))
                        pending = None
                    continue
                m = _REQ.match(line)
                if m:
                    {"ADDED": d.added, "MODIFIED": d.modified, "REMOVED": d.removed}[section].append(m.group(1))
                    if section != "ADDED":
                        d.targets.add((cap, m.group(1)))
        return d


def change_files(name: str, added: tuple[str, ...] = (), modified: tuple[str, ...] = (),
                 removed: tuple[str, ...] = (), renamed: tuple[tuple[str, str], ...] = (),
                 tasks: str = "", proposal: str = "", cap: str = "cap") -> dict[str, FileValue]:
    """A change's files under openspec/changes/<name>/."""
    base = f"openspec/changes/{name}/"
    spec = ["## ADDED Requirements", ""]
    for t in added:
        spec += [f"### Requirement: {t}", "", f"{t} SHALL hold.", "", "#### Scenario: s", "- **WHEN** a",
                 "- **THEN** b", ""]
    if modified:
        spec += ["## MODIFIED Requirements", ""] + [f"### Requirement: {t}\n\nIt SHALL hold.\n" for t in modified]
    if removed:
        spec += ["## REMOVED Requirements", ""] + [f"### Requirement: {t}\n" for t in removed]
    if renamed:
        spec += ["## RENAMED Requirements", ""]
        for a, b in renamed:
            spec += [f"- FROM: `### Requirement: {a}`", f"- TO: `### Requirement: {b}`", ""]
    return {base + "proposal.md": proposal or f"# {name}\n\n## Why\n\nx\n\n## What Changes\n\n- y\n",
            base + "tasks.md": tasks or "- [ ] 1.1 do it\n",
            base + f"specs/{cap}/spec.md": "\n".join(spec) + "\n"}
