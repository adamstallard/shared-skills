"""The questions-branch commands `branch-search`, `miss-check` and
`file-answer`. A test compares the JSON each command prints, field for
field, with an example of it in fixtures/json/.

label_branch, also here, labels each file of a questions branch either a
decision or input only. search.py, filter 1's search for an earlier answer
to a question, imports label_branch, so that filter 1 and `branch-search`
label a file the same way. label_branch's rules are the inquisitor spec's,
starting at *A questions-branch decision counts only unchanged and by write
access*.

Standard library only.
"""

import json
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, cast

import branches
import github
from common import VERSION, Refused, print_json
from contracts import BranchHit, BranchSearchResult, FileAnswerResult, MissCheckResult
from formats import (HandledFile, HashOnlyMiss, LogFile, MissFile, Unreadable, is_login,
                     is_repository, miss_hash, parse)
from qtext import Question, question_hash, question_text, read_tag, terms

# Words too common to say what a question is about: a hit matching only
# these matches nothing. Filter 1's matching is plain text (inquisitor spec:
# *Filter 1 matches terms as plain text and caps its hits*); which words
# count is the implementation's choice.
STOPWORDS = frozenset("""
a about after all also an and any are as at be been before being but by can could did do
does doing for from had has have how i if in into is it its may me might must my no not of
on or our over should so than that the their them then there these they this those to too
under up us was we were what when where which while who whom why will with would you your
""".split())


def question_terms(text: str) -> set[str]:
    """The terms filter 1 matches: the question's terms (qtext.terms)
    without STOPWORDS."""
    return terms(text) - STOPWORDS


def count_terms(wanted: set[str], text: str) -> int:
    """How many of the terms in `wanted` appear in `text`, each counted once."""
    return len(wanted & terms(text))


# -- git and gh helpers ----------------------------------------------------------

def _run(args: list[str], stdin: str | None = None, timeout: float = 60) -> str | None:
    """A command's stdout, or None when it fails or cannot start."""
    try:
        done = subprocess.run(args, input=stdin, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError):
        return None
    return done.stdout if done.returncode == 0 else None


def gh_json(args: list[str]) -> Any:
    """`gh <args>`'s stdout read as JSON, or None when gh fails or prints
    something else."""
    out = _run(["gh", *args])
    if out is None:
        return None
    try:
        return json.loads(out)
    except json.JSONDecodeError:
        return None


def checkout() -> Path | None:
    """The git working tree holding the current directory, or None."""
    out = _run(["git", "rev-parse", "--show-toplevel"])
    return Path(out.strip()) if out and out.strip() else None


def read_branch(repository: str) -> list[branches.BranchFile] | None:
    """repository's questions-branch files, read through GitHub's API,
    oldest first by the commit that added each, or None when they cannot be
    read."""
    return branches.list_files(repository) if is_repository(repository) else None


def is_lore_repository(repository: str, configured: set[str]) -> bool:
    """Whether repository is a lore repository: one the configuration names,
    or one whose default branch holds `entries/`."""
    if repository in configured:
        return True
    listing = gh_json(["api", f"repos/{repository}/contents/entries"])
    return isinstance(listing, list)


# -- labelling a branch's files ----------------------------------------------------

_GITHUB_REPO = re.compile(r"https://github\.com/([^/]+/[^/]+)/")
_RANK = {"private": 0, "internal": 1, "public": 2}


@dataclass
class Checks:
    """GitHub's answers to what labelling asks, cached for one command.
    offline is set for a question with a category: nothing is then asked,
    so a permission GitHub would have been asked for reads as unknown, which
    counts as no write access."""

    offline: bool = False
    _access: dict[tuple[str, str], bool | None] = field(default_factory=lambda: {})
    _member: dict[tuple[str, str], bool | None] = field(default_factory=lambda: {})
    _vis: dict[str, github.Visibility | None] = field(default_factory=lambda: {})

    def access(self, repository: str | None, login: str) -> bool | None:
        """Whether login can push to repository, as GitHub reports it.
        None when GitHub's answer cannot be read, and always offline.
        False, with no call made, when repository is None or malformed, or
        login is off GitHub's login syntax, such as an App's `<slug>[bot]`,
        which GitHub always reads as `none`. Every caller counts None as no
        write access; label_branch, issue_hits and filter1 also label the
        hit `permission unreadable` (inquisitor spec: *A permission that
        cannot be read is no write access*)."""
        if repository is None or not is_repository(repository) or not is_login(login):
            return False
        if self.offline:
            return None
        key = (repository, login)
        if key not in self._access:
            self._access[key] = github.write_access(repository, login)
        return self._access[key]

    def tagged(self, tags: list[str], login: str) -> bool:
        """Whether a question with the tag names `tags` tags login: one of
        them is login itself, or a GitHub team GitHub shows login in. A team
        whose membership can't be read never makes this True, since only a
        confirmed member's answer counts. label_branch calls this only for
        an answer file whose author has write access. Offline, write access
        reads as unknown, so this is never called offline, where the
        membership lookup could not reach GitHub."""
        if login in tags:
            return True
        for team in (t for t in tags if "/" in t):
            key = (team.lower(), login.lower())
            if key not in self._member:
                self._member[key] = github.team_member(team, login)
            if self._member[key]:
                return True
        return False

    def visibility(self, repository: str) -> github.Visibility | None:
        if self.offline or not is_repository(repository):
            return None
        if repository not in self._vis:
            self._vis[repository] = github.visibility(repository)
        return self._vis[repository]


def file_visibility(f: LogFile | MissFile | Unreadable, branch_repo: str,
                    checks: Checks, skip: str | None = None) -> github.Visibility:
    """The most private of: branch_repo, which holds the file; the file's
    `repository` and `asked_from`; and where its GitHub `asked_in` points. A
    Linear or Discord `asked_in`, an unreadable file, and an unreadable
    visibility of any of those repositories count as private (inquisitor
    spec: *A log or miss file is as private as its more private
    repository*). The caller passes as `skip` the repository it would show
    the file in. Any repository named `skip`, ignoring case, is left out
    before its visibility is read, since a repository is never more visible
    than itself. When all of them are `skip`, the file counts as public,
    unless its `asked_in` is on Linear or Discord."""
    if isinstance(f, Unreadable):
        return "private"
    repos = [branch_repo, f.repository, f.asked_from]
    if f.asked_in is not None:
        m = _GITHUB_REPO.match(f.asked_in)
        if not m:
            return "private"
        repos.append(m.group(1))
    found: list[github.Visibility] = ["public"]
    for repo in repos:
        if repo is None or (skip is not None and repo.lower() == skip.lower()):
            continue
        vis = checks.visibility(repo)
        if vis is None:
            return "private"
        found.append(vis)
    return min(found, key=lambda v: _RANK[v])


def _tags(question: str) -> list[str] | None:
    """The logins and teams (`org/team`) a logged question's tag lines
    name, or None when they name none. Discord and Linear tags are left
    out, since an answer file's `answered_by` login can't be matched to a
    role's members or to a Discord or Linear account. A question with only
    such tags gets None, so the caller decides whose answer counts as for
    an untagged question."""
    names = [tag.name for tag in map(read_tag, question.split("\n")[1:])
             if tag is not None and tag.kind == "github"]
    return names or None


def _group_hash(question: str) -> str:
    """The hash grouping a branch's log files: the text under `## Question`
    reduced as qtext.question_text reduces a post's question (inquisitor
    spec: *Among files with the
    same question, only the newest answer counts*)."""
    return question_hash(question_text(Question(kind="post", question=question)))


def _match_text(question: str) -> str:
    """A logged question's text as filter 1 matches it: without its tag,
    concerns, related-decision and person-required lines."""
    return question_text(Question(kind="post", question=question))


def _body_text(content: str) -> str:
    """An unreadable file's text to match: the lines after any frontmatter,
    without `## ` headings, so the format's own words match nothing."""
    lines = content.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n").split("\n")
    if lines and lines[0] == "---" and "---" in lines[1:]:
        lines = lines[lines.index("---", 1) + 1:]
    return "\n".join(line for line in lines if not line.startswith("## "))


@dataclass
class Labelled:
    """One file's hit, as label_branch returns it.

    - text: the file's text that rank matches against the search terms.
    - order: the file's place in the branch's commit order.
    - pinned: for an answer recorded in a document at a given commit, that
      document's repository, its path and the commit, from which rank sets
      the hit's `landed`. For any other file both stay None.
    - asked_from: the repository the file's question was asked from. None
      for a miss file or an unreadable one."""

    hit: BranchHit
    text: str
    order: int
    pinned: tuple[str, str, str] | None = None
    asked_from: str | None = None


Landed = Literal[True, False] | None


def _pinned(recorded_in: str) -> tuple[str, str] | None:
    m = re.fullmatch(r"(.+)@([0-9a-f]{40})", recorded_in)
    return (m.group(1), m.group(2)) if m and not recorded_in.startswith("https://") else None


def landed_check(repository: str, path: str, commit: str, checks: Checks) -> bool:
    """Whether a pinned commit has landed (inquisitor spec: *An answer
    recorded on a work branch counts for other work once it lands*): an
    ancestor of the default branch, or in a merged pull request, with the
    repository's default branch holding the document. False when the script
    cannot tell."""
    if checks.offline:
        return False
    meta = gh_json(["api", f"repos/{repository}"])
    default = cast(dict[str, Any], meta).get("default_branch") if isinstance(meta, dict) else None
    if isinstance(default, str):
        cmp = gh_json(["api", f"repos/{repository}/compare/{commit}...{default}"])
        if isinstance(cmp, dict) and cast(dict[str, Any], cmp).get("status") in ("ahead", "identical"):
            return True
    # A squash or rebase merge leaves the commit off the default branch, so
    # a merged pull request counts too.
    pulls = gh_json(["api", f"repos/{repository}/commits/{commit}/pulls"])
    merged = isinstance(pulls, list) and any(
        isinstance(p, dict) and cast(dict[str, Any], p).get("merged_at") for p in cast(list[Any], pulls))
    return merged and gh_json(["api", f"repos/{repository}/contents/{path}"]) is not None


def label_branch(files: list[branches.BranchFile], branch_repo: str, lore_branch: bool,
                 checks: Checks, item: str | None = None) -> list[Labelled]:
    """Return the hits that filter 1 (search.py's search for an earlier
    answer) may show from a questions branch's files, in branch order, each
    labelled by the inquisitor spec's authority rules. Citation files,
    handled files (which close another file) and hash-only miss files are
    left out.

    item, when given, is the repository of the issue or pull request the
    search is for, or the one a Linear issue's work runs in. Two rules
    then apply:
    - A log file whose `repository` names a repository other than item,
      ignoring letter case, is labelled input, with reason unconfirmed,
      never decision.
    - A log, miss or unreadable file that file_visibility finds more
      private than item's repository is left out, and no hit shows its
      answer. If it holds an answer that would count, that answer still
      supersedes older answers to its question, so an older visible one
      is labelled superseded and nobody takes a replaced answer as
      current."""
    parsed = [parse(f.path, f.content, lore_branch) for f in files]
    hidden: set[int] = set()
    if item is not None:
        item_vis = checks.visibility(item)
        hidden = {i for i, f in enumerate(parsed)
                  if isinstance(f, (LogFile, MissFile, Unreadable))
                  and github.more_visible(item_vis, file_visibility(f, branch_repo, checks, skip=item))}

    def concerned(f: LogFile) -> str | None:
        return f.repository or (branch_repo if lore_branch else None)

    def would_count(i: int) -> bool | None:
        """Whether file i's answer counts on its own, before the hash
        groups below drop all but the newest: True or False, or None when
        only its answerer's unreadable write access stands in the way."""
        f = parsed[i]
        if not isinstance(f, LogFile) or f.answer is None or f.answer.authority != "decision":
            return False
        if files[i].changed:
            return False
        if item is not None and f.repository is not None and f.repository.lower() != item.lower():
            return False
        return checks.access(concerned(f), f.answer.answered_by)

    read = [would_count(i) for i in range(len(parsed))]
    counts = [r is True for r in read]
    by_name = {f.name: i for i, f in enumerate(parsed) if isinstance(f, LogFile)}

    # A named file's answer is the newest counting answer file that names
    # it, when that answer file's answered_by is tagged by the named file's
    # question or, if that question tags no one, can write to what the named
    # file concerns.
    named_answer: dict[int, int] = {}
    for i, f in enumerate(parsed):
        if not counts[i] or not isinstance(f, LogFile) or f.answer is None:
            continue
        for name in f.answer.answers:
            t = by_name.get(name)
            if t is None or t == i:
                continue
            target = parsed[t]
            assert isinstance(target, LogFile)
            tags = _tags(target.question)
            ok = (checks.tagged(tags, f.answer.answered_by) if tags is not None
                  else checks.access(concerned(target), f.answer.answered_by) is True)
            if ok:
                named_answer[t] = i  # later files overwrite: the newest wins
    replaced = {i for i, f in enumerate(parsed)
                if counts[i] and isinstance(f, LogFile) and f.answer is not None
                and any(by_name.get(n) in named_answer and named_answer[by_name[n]] != i
                        and named_answer[by_name[n]] > i for n in f.answer.answers)}

    # Hash groups: among the answer files that would count, and the
    # unanswered files that took a named answer (placed where that answer
    # file is), only the newest counts.
    newness: dict[int, int] = {}
    for i, f in enumerate(parsed):
        if not isinstance(f, LogFile):
            continue
        if counts[i]:
            newness[i] = i
        elif f.answer is None and i in named_answer:
            newness[i] = named_answer[i]
    groups: dict[str, list[int]] = {}
    for i in newness:
        f = parsed[i]
        assert isinstance(f, LogFile)
        groups.setdefault(_group_hash(f.question), []).append(i)
    superseded: set[int] = set()
    for members in groups.values():
        newest = max(newness[i] for i in members)
        superseded |= {i for i in members if newness[i] != newest}

    out: list[Labelled] = []
    for i, f in enumerate(parsed):
        path = files[i].path
        if i in hidden or isinstance(f, (HandledFile, HashOnlyMiss)) \
                or not isinstance(f, (LogFile, MissFile, Unreadable)):
            continue
        if isinstance(f, Unreadable):
            out.append(Labelled({"path": path, "question": "", "answer": None, "label": "input",
                                 "reason": "unreadable", "landed": None}, _body_text(files[i].content), i))
            continue
        if isinstance(f, MissFile):
            out.append(Labelled({"path": path, "question": f.question, "answer": None,
                                 "label": "input", "reason": "miss", "landed": None,
                                 "filter": f.filter, "said": f.said}, _match_text(f.question), i))
            continue
        source = f.answer
        if source is None and i in named_answer and named_answer[i] not in hidden:
            answer_file = parsed[named_answer[i]]
            assert isinstance(answer_file, LogFile)
            source = answer_file.answer
        hit: BranchHit = {"path": path, "question": f.question,
                          "answer": source.text if source is not None else None,
                          "label": "input", "landed": None}
        at = _pinned(source.recorded_in) if source is not None else None
        pinned = (concerned(f) or branch_repo, *at) if at is not None else None
        if source is None:
            hit["reason"] = "unanswered"
        elif source.authority == "input":
            hit["reason"] = "input"
        elif f.answer is not None and not counts[i]:
            hit["reason"] = "permission unreadable" if read[i] is None else "unconfirmed"
        elif i in superseded or i in replaced:
            hit["reason"] = "superseded"
        elif item is not None and f.repository is not None and f.repository.lower() != item.lower():
            hit["reason"] = "unconfirmed"
        else:
            hit["label"] = "decision"
        out.append(Labelled(hit, _match_text(f.question), i, pinned, f.asked_from))
    return out


def rank(hits: list[Labelled], wanted: set[str], checks: Checks) -> list[tuple[Labelled, int]]:
    """The hits matching at least one wanted term: those labelled decision
    first, then by terms matched, branch order among ties. Each returned hit
    with a pinned commit gets its `landed` value here, not in label_branch,
    because landed_check makes several GitHub calls and a hit matching no
    term is never shown."""
    scored = [(h, count_terms(wanted, h.text)) for h in hits]
    kept = [(h, n) for h, n in scored if n > 0]
    kept.sort(key=lambda p: (p[0].hit["label"] != "decision", -p[1], p[0].order))
    for h, _ in kept:
        if h.pinned is not None:
            h.hit["landed"] = landed_check(*h.pinned, checks)
    return kept


# -- the commands ------------------------------------------------------------------

@dataclass(frozen=True)
class BranchSearchArgs:
    """repository: the questions branch's repository. item: the repository
    of the item the search is for, which label_branch judges files by. The
    question comes on standard input."""

    repository: str
    item: str | None = None


@dataclass(frozen=True)
class MissCheckArgs:
    repository: str
    surface: Literal["github", "linear", "discord"]
    id: str


@dataclass(frozen=True)
class FileAnswerArgs:
    """date and suffix: a questions-branch file name's `yyyy-mm-dd` and 6
    lowercase hex digits."""

    repository: str
    date: str
    suffix: str


def _configured_lore() -> set[str]:
    import config
    try:
        return {r.repository for r in config.load().lore if r.repository}
    except Refused:
        return set()


def _branch(repository: str) -> list[branches.BranchFile]:
    """repository's questions-branch files. Raises Refused, which the
    command turns into exit 1 with nothing printed, when repository is not
    owner/repo or its branch cannot be read."""
    if not is_repository(repository):
        raise Refused(f"{repository!r} is not an owner/repo")
    files = read_branch(repository)
    if files is None:
        raise Refused(f"cannot read the questions branch of {repository}")
    return files


def run_branch_search(args: BranchSearchArgs) -> int:
    """Print a contracts.BranchSearchResult. Raises Refused, which the
    command turns into exit 1 with nothing printed, when --item or the
    repository is not owner/repo or the branch cannot be read."""
    if args.item is not None and not is_repository(args.item):
        raise Refused(f"{args.item!r} is not an owner/repo")
    question = sys.stdin.read()
    files = _branch(args.repository)
    lore_branch = is_lore_repository(args.repository, _configured_lore())
    checks = Checks()
    labelled = label_branch(files, args.repository, lore_branch, checks, item=args.item)
    wanted = question_terms(question_text(Question(kind="text", question=question)))
    result: BranchSearchResult = {"version": VERSION, "repository": args.repository,
                                  "hits": [h.hit for h, _ in rank(labelled, wanted, checks)]}
    print_json(result)
    return 0


def run_miss_check(args: MissCheckArgs) -> int:
    """Print a contracts.MissCheckResult without asking GitHub anyone's
    permission (github.write_access), since only someone with write access
    could have pushed a file to the branch."""
    files = _branch(args.repository)
    path = f"misses/{miss_hash(args.surface, args.id)}.md"
    backed = False
    for f in files:
        if f.path == path:
            read = parse(f.path, f.content, False)
            backed = isinstance(read, HashOnlyMiss) or (isinstance(read, MissFile)
                                                         and read.said_by is not None)
    result: MissCheckResult = {"version": VERSION, "backed": backed}
    print_json(result)
    return 0


def run_file_answer(args: FileAnswerArgs) -> int:
    """Print a contracts.FileAnswerResult: the named file's answer, as the
    newest counting answer file naming it decides it, or null."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", args.date) or not re.fullmatch(r"[0-9a-f]{6}", args.suffix):
        raise Refused("the date must be yyyy-mm-dd and the suffix 6 lowercase hex digits")
    files = _branch(args.repository)
    pattern = re.compile(rf"questions/{re.escape(args.date)}-[a-z0-9-]+-{args.suffix}\.md")
    matching = [i for i, f in enumerate(files) if pattern.fullmatch(f.path)]
    if len(matching) != 1:
        raise Refused(f"{len(matching)} files on the questions branch of {args.repository} "
                      f"have that date and suffix; exactly one must")
    target = files[matching[0]]
    lore_branch = is_lore_repository(args.repository, _configured_lore())
    answer = named_answer_of(files, target.path, args.repository, lore_branch, Checks())
    result: FileAnswerResult = {"version": VERSION, "answer": answer}
    print_json(result)
    return 0


def named_answer_of(files: list[branches.BranchFile], path: str, branch_repo: str,
                    lore_branch: bool, checks: Checks) -> str | None:
    """The answer that the newest counting answer file naming the file at
    path gives it (inquisitor spec: *A named file's answer is the newest
    answer file naming it*). None when there is none, or when the file holds
    its own answer."""
    labelled = label_branch(files, branch_repo, lore_branch, checks)
    target = parse(path, next(f.content for f in files if f.path == path), lore_branch)
    if not isinstance(target, LogFile) or target.answer is not None:
        return None
    for h in labelled:
        if h.hit["path"] == path:
            return h.hit["answer"]
    return None
