"""What the sequencer reads from GitHub, as plain data, and the interface
every reader of it implements: the `gh`-backed one in ghrepo.py, and the
tests' fake.

Standard library only.
"""

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class Author:
    """An account. login ends `[bot]` for an App's bot, whose typename is
    `Bot`; association is GitHub's `author_association` for the item or
    comment the author is read from."""

    login: str
    typename: str = "User"
    association: str = "NONE"

    @property
    def is_bot(self) -> bool:
        return self.typename == "Bot"


@dataclass(frozen=True)
class Blocker:
    """One blocker of a "blocked by" relation."""

    repository: str
    number: int
    open: bool
    visibility: str   # PUBLIC, PRIVATE or INTERNAL, as GitHub gives it


@dataclass
class Issue:
    number: int
    title: str
    body: str
    author: Author
    created_at: str               # ISO 8601 UTC, as GitHub gives it
    labels: list[str] = field(default_factory=lambda: [])
    open: bool = True
    blocked_by: list[Blocker] = field(default_factory=lambda: [])
    total_blocked_by: int = 0     # GitHub's totalBlockedBy, which counts blockers the token cannot see


@dataclass(frozen=True)
class Review:
    author: Author
    state: str        # APPROVED, CHANGES_REQUESTED, COMMENTED, DISMISSED or PENDING
    body: str
    commit: str       # the reviewed commit's id
    starts_thread: bool


@dataclass(frozen=True)
class RequestEvent:
    """A review request's timeline event: removed is True for
    `review_request_removed`. reviewer is a login, or `@org/team`."""

    reviewer: str
    removed: bool
    at: str


@dataclass
class PullRequest:
    number: int
    title: str
    body: str
    author: Author
    created_at: str
    draft: bool
    base_ref: str
    head_ref: str
    head_repository: str          # owner/repo of the head branch
    head_sha: str
    closing_refs: list[tuple[str, int]] = field(default_factory=lambda: [])
    files: list[str] = field(default_factory=lambda: [])      # paths the diff changes
    removed_files: set[str] = field(default_factory=lambda: set())  # of those, the ones it deletes
    requested: list[str] = field(default_factory=lambda: [])  # pending review requests
    request_events: list[RequestEvent] = field(default_factory=lambda: [])
    reviews: list[Review] = field(default_factory=lambda: [])
    files_cut: bool = False   # GitHub listed 3,000 changed files, its cap, so some may be missing


@dataclass(frozen=True)
class Comment:
    author: Author
    created_at: str
    body: str
    url: str


@dataclass(frozen=True)
class Entry:
    """A git tree entry: path from the repository root, mode as git gives
    it (100644 or 100755 for a file, 040000 for a directory, 120000 for a
    symlink, 160000 for a submodule) and object id."""

    path: str
    mode: str
    sha: str


@dataclass(frozen=True)
class Run:
    id: int
    title: str
    status: str       # queued, in_progress, completed, ...
    conclusion: str   # success, cancelled, ... ("" until completed)


class ReadRefused(Exception):
    """A read GitHub refused; the message names it, as `#96's changed files`."""


class EditRefused(Exception):
    """An edit GitHub refused; the message says why."""


class Repo(Protocol):
    """GitHub, as the sequencer reads and edits it. Every read that GitHub
    refuses raises ReadRefused, unless its docstring says otherwise."""

    def repository(self) -> str: ...
    def default_branch(self) -> str: ...
    def default_sha(self) -> str: ...
    def viewer(self) -> Author | None: ...

    def open_issues(self) -> list[Issue]:
        """Open issues, pull requests left out; blocked_by fills their
        "blocked by" relations."""
        ...

    def blocked_by(self, numbers: list[int]) -> dict[int, tuple[list[Blocker], int]] | None:
        """Each issue's blockers and totalBlockedBy, or None when the token
        cannot read "blocked by" relations."""
        ...

    def open_pulls(self) -> list[PullRequest]: ...

    def permission(self, login: str) -> str | None:
        """login's permission (admin, maintain, write, triage, read or
        none), or None when the token cannot read permissions."""
        ...

    def issue(self, number: int) -> Issue | None:
        """The issue, open or closed, or None when there is none."""
        ...

    def comments(self, number: int) -> list[Comment]: ...
    def tree(self, sha: str) -> list[Entry]: ...
    def blob(self, sha: str) -> bytes: ...

    def default_file(self, path: str) -> str | None:
        """The file at path on the default branch, or None when absent."""
        ...

    def body(self, number: int) -> str:
        """An issue's or pull request's body, read afresh, so an edit made
        since open_issues or open_pulls is in it."""
        ...

    def edit_body(self, number: int, body: str) -> None: ...
    def create_issue(self, title: str, body: str, labels: list[str]) -> int: ...
    def add_label(self, number: int, label: str) -> None: ...
    def remove_label(self, number: int, label: str) -> None: ...
    def dispatch(self, workflow: str, inputs: dict[str, str]) -> None: ...

    def runs(self, workflow: str) -> list[Run]:
        """The workflow's newest workflow_dispatch runs."""
        ...
