"""Finding the open OpenSpec changes: where each is read from, which pull request it
belongs to, its hash, and its requirements and deltas as the OpenSpec CLI
reads them.

Files are read from git trees and blobs that GitHub serves, never from a
checkout, and a change holding anything but files and directories has none
of its files read (spec: *A change holding anything but files and
directories is not checked*). Standard library only.
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from typing import Any, Callable, Hashable, Protocol, TypeVar, cast

from data import Entry, PullRequest, Repo
from textrules import Ref, builds_on

CHANGES = "openspec/changes/"
FILE_MODES = ("100644", "100755")
DIR_MODE = "040000"
Node = TypeVar("Node", bound=Hashable)
OPENSPEC_SINCE = (1, 16, 1)


@dataclass
class Change:
    """An open change. pr is the number of the pull request it belongs to,
    None for one only on the default branch. hash is None, and problem says
    why, for a change holding an entry other than a file or directory; files maps
    each path under the change's directory to its text."""

    repository: str
    name: str
    pr: int | None
    hash: str | None
    problem: str | None = None
    files: dict[str, str] = field(default_factory=lambda: {})
    refused: str | None = None        # the OpenSpec CLI's reason, when it refused the change
    requirements: set[str] = field(default_factory=lambda: set())   # titles it adds that no spec holds
    touched: list[tuple[str, str]] = field(default_factory=lambda: [])  # (modifies|removes|renames, title)
    headers: set[str] = field(default_factory=lambda: set())        # its deltas' requirement titles
    targets: set[tuple[str, str]] = field(default_factory=lambda: set())    # see Deltas.targets

    @property
    def id(self) -> tuple[str, str]:
        return (self.repository, self.name)


def change_of(path: str) -> str | None:
    """The change a path under openspec/changes/ lies in, None for one in
    archive/ or outside."""
    if not path.startswith(CHANGES):
        return None
    parts = path[len(CHANGES):].split("/")
    if len(parts) < 2 or parts[0] in ("", "archive") or not parts[1]:
        return None
    return parts[0]


def _entries(tree: list[Entry], name: str) -> list[Entry]:
    prefix = f"{CHANGES}{name}/"
    return [e for e in tree if e.path.startswith(prefix) or e.path == f"{CHANGES}{name}"]


def problem_of(entries: list[Entry]) -> str | None:
    """Why a change's entries cannot be read, or None when each is a file or
    a directory."""
    for e in entries:
        if e.mode == "120000":
            return "it holds a symlink"
        if e.mode not in FILE_MODES and e.mode != "040000":
            return "it holds an entry that is not a file or a directory"
    return None


def change_hash(entries: list[Entry], name: str) -> str:
    """A hash of every file under the change's directory: SHA-256 over each
    file's path below the directory and git object id, in path order."""
    prefix = f"{CHANGES}{name}/"
    h = hashlib.sha256()
    for e in sorted((e for e in entries if e.mode in FILE_MODES), key=lambda e: e.path):
        h.update(f"{e.path[len(prefix):]}\0{e.sha}\n".encode())
    return h.hexdigest()


def opened_key(pr: PullRequest) -> tuple[str, int]:
    return (pr.created_at, pr.number)


class Trees:
    """Git trees and blobs read through the Repo, each read once."""

    def __init__(self, repo: Repo) -> None:
        self.repo = repo
        self._trees: dict[str, list[Entry]] = {}
        self._blobs: dict[str, str] = {}

    def tree(self, sha: str) -> list[Entry]:
        if sha not in self._trees:
            self._trees[sha] = self.repo.tree(sha)
        return self._trees[sha]

    def text(self, sha: str) -> str:
        if sha not in self._blobs:
            self._blobs[sha] = self.repo.blob(sha).decode("utf-8", errors="replace")
        return self._blobs[sha]

    def files(self, entries: list[Entry], prefix: str) -> dict[str, str]:
        return {e.path[len(prefix):]: self.text(e.sha) for e in entries if e.mode in FILE_MODES}


@dataclass
class Discovery:
    changes: list[Change]
    # Each pull request's `Builds on:` references from the proposal.md files
    # of the changes that belong to it, for explicit links (spec: *Explicit links
    # order the items they connect*).
    builds_on: dict[int, list[Ref]]


def discover(repo: Repo, trees: Trees, default_sha: str, pulls: list[PullRequest],
             is_writer: Callable[[PullRequest], bool]) -> Discovery:
    """Find every open change and the pull request it belongs to, and read
    the files of each that belongs to one from its head; a change only on
    the default branch has no files read (spec Terms: *A change*; *Each change is
    read from the head of the pull request it belongs to*)."""
    repository = repo.repository()
    default_tree = trees.tree(default_sha)
    on_default = sorted({n for e in default_tree if (n := change_of(e.path))})
    candidates: dict[str, list[PullRequest]] = {}
    proposals: dict[int, list[Ref]] = {}   # every proposal.md in a pull request's diff
    for pr in pulls:
        names = sorted({n for p in pr.files if p not in pr.removed_files and (n := change_of(p))})
        if not names:
            continue
        head = trees.tree(pr.head_sha)
        # Every entry but a directory, so a pull request that touches a change
        # only through a symlink still holds it, and problem_of names it.
        paths = {e.path for e in head if e.mode != DIR_MODE}
        refs: list[Ref] = []
        for name in names:
            mine = _entries(head, name)
            if any(p in paths for p in pr.files if change_of(p) == name and p not in pr.removed_files):
                candidates.setdefault(name, []).append(pr)
            prop = f"{CHANGES}{name}/proposal.md"
            if prop in pr.files and problem_of(mine) is None:
                e = next((e for e in mine if e.path == prop and e.mode in FILE_MODES), None)
                if e:
                    refs += builds_on(trees.text(e.sha), repository)
        proposals[pr.number] = refs
    links = _build_links(pulls, proposals, repository)
    owner: dict[str, PullRequest] = {}
    for name, cands in candidates.items():
        writers = [c for c in cands if is_writer(c)]
        # The pool: open PRs whose diff adds or edits a file this change's directory
        # still holds, keeping only writers' PRs unless writers opened none; oldest first.
        pool = sorted(writers or cands, key=opened_key)
        # PRs in `free` don't build on any other PRs in the pool (directly or through a chain).
        free = [c for c in pool if not any(o.number in reach(links, c.number) for o in pool if o is not c)]
        # The "owner" of this change is the oldest free PR or the pool's oldest PR if none are free.
        owner[name] = (free or pool)[0]
    out: list[Change] = []
    builds: dict[int, list[Ref]] = {}
    for name in sorted(set(on_default) | set(owner)):
        pr = owner.get(name)
        tree = trees.tree(pr.head_sha) if pr else default_tree
        entries = _entries(tree, name)
        problem = problem_of(entries)
        change = Change(repository, name, pr.number if pr else None,
                        None if problem else change_hash(entries, name), problem)
        if pr and not problem:
            change.files = trees.files(entries, f"{CHANGES}{name}/")
            if "proposal.md" in change.files:
                builds.setdefault(pr.number, []).extend(builds_on(change.files["proposal.md"], repository))
        out.append(change)
    return Discovery(out, builds)


def _build_links(pulls: list[PullRequest], proposals: dict[int, list[Ref]],
                 repository: str) -> dict[int, set[int]]:
    """Each pull request's direct builds-on links: the open pull request whose
    head branch, in this repository, is its base branch, and each open pull
    request a `Builds on:` line in a proposal.md in its diff names."""
    open_numbers = {p.number for p in pulls}
    links: dict[int, set[int]] = {p.number: set() for p in pulls}
    for p in pulls:
        for q in pulls:
            if q is not p and same_repo_head(q, repository) and q.head_ref == p.base_ref:
                links[p.number].add(q.number)
        for r in proposals.get(p.number, []):
            if r.local and r.number in open_numbers and r.number != p.number:
                links[p.number].add(r.number)
    return links


def same_repo_head(head: PullRequest, repository: str) -> bool:
    """Whether head's branch lives in repository, where every pull request's
    base branch lives: a fork's branch of the same name is another branch."""
    return head.head_repository.lower() == repository.lower()


def reach(links: dict[Node, set[Node]], start: Node) -> set[Node]:
    """Every node reachable from start in links, which maps a node to those it
    links to directly."""
    seen: set[Node] = set()
    todo = list(links.get(start, ()))
    while todo:
        n = todo.pop()
        if n not in seen:
            seen.add(n)
            todo += links.get(n, ())
    return seen


# --- the OpenSpec CLI -------------------------------------------------------


@dataclass
class Deltas:
    added: list[str]
    renamed: list[tuple[str, str]]
    modified: list[str]
    removed: list[str]
    # (capability, title) of each requirement the change modifies, removes or
    # renames. A renamed one is under its old title.
    targets: set[tuple[str, str]] = field(default_factory=lambda: set())


class OpenSpec(Protocol):
    def problem(self) -> str | None:
        """None when the CLI on PATH is 1.16.1 or later; otherwise the
        reason, as `OpenSpec 1.16.1 or later is not installed (this one is
        1.14.3)`."""
        ...

    def spec_requirements(self, files: dict[str, str]) -> set[str]:
        """The requirement titles of every spec in files, a map of paths
        under openspec/specs/ to their text."""
        ...

    def deltas(self, name: str, files: dict[str, str], settings: dict[str, str]) -> Deltas | str:
        """The change's deltas, or the CLI's reason for refusing it. files
        maps paths under the change's directory to text; settings maps paths
        under openspec/ (config.yaml, schemas/...) to the default branch's
        text."""
        ...


class Cli:
    """The OpenSpec CLI on PATH, each change read in a temporary directory
    holding only that change and the default branch's settings."""

    def __init__(self, exe: str | None = None) -> None:
        self.exe = exe or shutil.which("openspec")
        self._problem: str | None = None
        self._checked = False

    def problem(self) -> str | None:
        if self._checked:
            return self._problem
        self._checked = True
        if self.exe is None:
            self._problem = "OpenSpec 1.16.1 or later is not installed."
            return self._problem
        code, out, _ = self._run(["--version"], None)
        m = re.search(r"\b(\d+)\.(\d+)\.(\d+)\b", out) if code == 0 else None
        if m is None:
            self._problem = "OpenSpec 1.16.1 or later is not installed (`openspec --version` printed no version)."
        elif tuple(int(g) for g in m.groups()) < OPENSPEC_SINCE:
            self._problem = f"OpenSpec 1.16.1 or later is not installed (this one is {m.group(0)})."
        return self._problem

    def _run(self, args: list[str], cwd: str | None) -> tuple[int, str, str]:
        env = dict(os.environ, OPENSPEC_TELEMETRY="0", DO_NOT_TRACK="1")
        try:
            r = subprocess.run([self.exe or "openspec", *args], cwd=cwd, stdin=subprocess.DEVNULL,
                               capture_output=True, text=True, timeout=120, env=env)
        except (OSError, subprocess.SubprocessError) as e:
            return 127, "", str(e)
        return r.returncode, r.stdout, r.stderr

    def _show(self, files: dict[str, str], name: str, kind: str) -> tuple[dict[str, Any] | None, str]:
        with tempfile.TemporaryDirectory(prefix="sequencer-") as tmp:
            for rel, text in files.items():
                path = os.path.join(tmp, rel)
                if not os.path.realpath(path).startswith(os.path.realpath(tmp) + os.sep):
                    return None, f"the path {rel!r} leaves the change"
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)
            code, out, err = self._run(["show", name, "--json", "--type", kind, "--no-interactive"], tmp)
        try:
            data = json.loads(out[out.index("{"):])
        except ValueError:
            data = None
        said = _said(data, err or out, code)
        if code != 0 or not isinstance(data, dict):
            return None, said
        return cast(dict[str, Any], data), said

    def spec_requirements(self, files: dict[str, str]) -> set[str]:
        caps = sorted({p[len("openspec/specs/"):-len("/spec.md")] for p in files
                       if p.startswith("openspec/specs/") and p.endswith("/spec.md")})
        names: set[str] = set()
        for cap in caps:
            data, _ = self._show({p: t for p, t in files.items()}, cap, "spec")
            for r in cast(list[Any], (data or {}).get("requirements") or []):
                if isinstance(r, dict) and isinstance(cast(dict[str, Any], r).get("name"), str):
                    names.add(cast(str, cast(dict[str, Any], r)["name"]))
        return names

    def deltas(self, name: str, files: dict[str, str], settings: dict[str, str]) -> Deltas | str:
        tree = {f"openspec/{p}": t for p, t in settings.items()}
        tree.update({f"{CHANGES}{name}/{p}": t for p, t in files.items()})
        data, said = self._show(tree, name, "change")
        if data is None or not isinstance(data.get("deltas"), list):
            return said
        out = Deltas([], [], [], [])
        for d in cast(list[Any], data["deltas"]):
            if not isinstance(d, dict):
                continue
            dd = cast(dict[str, Any], d)
            op = str(dd.get("operation") or "").upper()
            req = cast(dict[str, Any], dd["requirement"]) if isinstance(dd.get("requirement"), dict) else {}
            title = str(req.get("name") or "")
            if op == "RENAMED":
                ren = cast(dict[str, Any], dd["rename"]) if isinstance(dd.get("rename"), dict) else {}
                title = str(ren.get("from") or "")
                out.renamed.append((title, str(ren.get("to") or "")))
            elif op == "ADDED" and title:
                out.added.append(title)
            elif op == "MODIFIED" and title:
                out.modified.append(title)
            elif op == "REMOVED" and title:
                out.removed.append(title)
            if op in ("MODIFIED", "REMOVED", "RENAMED") and title:
                out.targets.add((str(dd.get("spec") or ""), title))
        return out


def _said(data: Any, tail: str, code: int) -> str:
    status = cast(dict[str, Any], data).get("status") if isinstance(data, dict) else None
    msgs = [str(cast(dict[str, Any], s)["message"]) for s in cast(list[Any], status or [])
            if isinstance(s, dict) and cast(dict[str, Any], s).get("message")]
    lines = tail.strip().splitlines()
    return "; ".join(msgs) or (lines[-1] if lines else f"exit {code}")


# IGNORECASE, because the OpenSpec CLI reads `### requirement:` as a header too.
_HEADER = re.compile(r"^\s*#{3,}\s*Requirement:", re.IGNORECASE)
# A rename's FROM or TO line, in every form the CLI reads as one. In such a
# line, the CLI reads `FROM`, `TO` and `Requirement` in this letter case only.
_RENAME = re.compile(r"^\s*[-*+]?\s*(?:FROM|TO):\s*`?###\s*Requirement:")


def read_requirements(cli: OpenSpec, changes: list[Change], spec_files: dict[str, str],
                      settings: dict[str, str]) -> None:
    """Fill the requirements and deltas of each change that belongs to a pull
    request and has no problem, through the CLI, or its refusal (spec: *The
    script reads OpenSpec changes only through the OpenSpec CLI*; *A change
    the OpenSpec CLI refuses is listed as not checked*). A change's
    requirements are the titles it adds, or renames onto, that no spec on
    the default branch holds; both kinds are filtered."""
    in_force = cli.spec_requirements(spec_files)
    for c in changes:
        if c.pr is None or c.problem:
            continue
        d = cli.deltas(c.name, c.files, settings)
        if isinstance(d, str):
            c.refused = d
            continue
        c.requirements = {t for t in [*d.added, *(new for _, new in d.renamed)] if t and t not in in_force}
        c.touched = ([("modifies", t) for t in d.modified] + [("removes", t) for t in d.removed]
                     + [("renames", old) for old, _ in d.renamed if old])
        c.targets = d.targets
        c.headers = set(d.added) | set(d.modified) | set(d.removed) | {x for r in d.renamed for x in r}


def one_spaced(text: str) -> str:
    """text with each run of whitespace, line breaks included, made one
    space, and none at its ends."""
    return " ".join(text.split())


def cite_text(change: Change) -> str:
    """The change's files as one text, each run of whitespace made one space.
    The caller looks in it for other changes' requirement titles, and must
    pass each title through one_spaced first. The change's own deltas'
    requirement header lines, and their renames' FROM and TO lines, are left
    out, because giving a requirement the same title as another change's is
    no citation (spec: *A change that names another change's requirement
    comes after it*).

    The text's only line breaks are at each file's end and in place of each
    header, FROM or TO line left out. A title passed through one_spaced holds
    no line break, so it never matches words on both sides of one."""
    parts: list[str] = []
    for path in sorted(change.files):
        block: list[str] = []
        for line in change.files[path].splitlines():
            if path.startswith("specs/") and (_HEADER.match(line) or _RENAME.match(line)):
                parts.append(one_spaced("\n".join(block)))
                block = []
            else:
                block.append(line)
        parts.append(one_spaced("\n".join(block)))
    return "\n".join(parts)
