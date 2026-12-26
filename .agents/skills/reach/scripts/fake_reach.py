"""GitHub, the web and git in memory, standing in for them in reach's
tests, and helpers that run reach's commands and read back their plans.
Nothing here reaches GitHub, the network or a real clone.
"""

import io
import os
import re
import shlex
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from dataclasses import dataclass, field, replace
from datetime import date
from pathlib import Path
from unittest import mock

import reach
from reach_gh import Access, Comment, FileEdit, Issue, Pull, ReadFailed, RepoInfo
from reach_model import Proposal, attempt_body, attempt_title, join_body, kind_path, parse_way, rules_wanted, window_of

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "inquisitor" / "scripts"))
sys.path.insert(0, str(HERE.parents[2] / "lib" / "gh-shell"))

REACH = "octo/reach"
COMMUNITY = "shellers/shfmt-lite"
TODAY = date(2026, 12, 17)
AGENT = "reach-agent[bot]"


@dataclass
class FakeIssue:
    title: str
    body: str
    open: bool = True
    author: str = "li"
    labels: list[str] = field(default_factory=lambda: [])
    locked: str | None = None


@dataclass
class FakeGitHub:
    join_issue: bool = True
    repos: dict[str, RepoInfo] = field(default_factory=lambda: {
        REACH: RepoInfo(REACH, True, "main"), COMMUNITY: RepoInfo(COMMUNITY, True, "main")})
    who: Access = field(default_factory=lambda: Access(AGENT, (), (AGENT, "1+reach-agent[bot]@users.noreply.github.com")))
    label_names: dict[str, set[str]] = field(default_factory=lambda: {REACH: {"reach", "reach-join"}})
    items: dict[tuple[str, int], FakeIssue] = field(default_factory=lambda: {})
    threads: dict[tuple[str, int], list[Comment]] = field(default_factory=lambda: {})
    hidden_as: dict[int, str] = field(default_factory=lambda: {})
    deleted: set[int] = field(default_factory=lambda: set())
    # Issues whose comments the fake reads as gone, standing in for GitHub's
    # 404 or 410 for an issue a person deleted.
    gone: set[tuple[str, int]] = field(default_factory=lambda: set())
    # The accounts that can write to reach's repository, lowercased.
    writers: set[str] = field(default_factory=lambda: set())
    # Issues moved to another repository, and where to.
    moved: dict[tuple[str, int], tuple[str, int]] = field(default_factory=lambda: {})
    # Each `labeled` event: repository, issue, label, and the account that
    # added the label.
    events: list[tuple[str, int, str, str]] = field(default_factory=lambda: [])
    # Pull requests by repository and branch.
    prs: dict[tuple[str, str], list[Pull]] = field(default_factory=lambda: {})
    # The reviews and line comments of each pull request.
    reviews: dict[tuple[str, int], list[Comment]] = field(default_factory=lambda: {})
    # Threads that GitHub refuses to show, with an answer other than 404 or 410.
    refused: set[tuple[str, int]] = field(default_factory=lambda: set())
    files: dict[tuple[str, str], str] = field(default_factory=lambda: {})
    rules: dict[str, list[tuple[str, str]]] = field(default_factory=lambda: {COMMUNITY: [
        ("Code of conduct", f"https://github.com/{COMMUNITY}/blob/main/CODE_OF_CONDUCT.md")]})
    # Each thread read by a call of its own, in order.
    reads: list[tuple[str, int]] = field(default_factory=lambda: [])
    _next_comment: int = 1000

    def __post_init__(self) -> None:
        if self.join_issue:
            self.add_issue(REACH, 1, join_body(AGENT, REACH), ("reach-join",))
            self.files[(REACH, "README.md")] = f"Join: https://github.com/{REACH}/issues/1\n"

    # -- setting up a test's issues and comments

    def add_issue(self, repo: str, n: int, body: str = "", labels: tuple[str, ...] = (), is_open: bool = True,
                  author: str = "li", title: str = "", labelled_by: str | None = None) -> FakeIssue:
        issue = FakeIssue(title or f"Issue {n}", body, is_open, author, list(labels))
        self.items[(repo, n)] = issue
        self.events += [(repo, n, lb, labelled_by or author) for lb in labels]
        return issue

    def add_comment(self, repo: str, n: int, author: str, body: str) -> Comment:
        return self._add(self.threads, repo, n, "issues", "issuecomment-", author, body)

    def add_review(self, repo: str, n: int, author: str, body: str, ref: str = "pullrequestreview-") -> Comment:
        """Adds a review of a pull request, or, with the ref `discussion_r`,
        a comment on a line of its code."""
        return self._add(self.reviews, repo, n, "pull", ref, author, body)

    def _add(self, where: dict[tuple[str, int], list[Comment]], repo: str, n: int, kind: str, ref: str, author: str,
             body: str) -> Comment:
        self._next_comment += 1
        cid = self._next_comment
        c = Comment(cid, f"https://github.com/{repo}/{kind}/{n}#{ref}{cid}", author, body,
                    f"2026-12-10T{cid // 3600:02d}:{cid // 60 % 60:02d}:{cid % 60:02d}Z", f"node{cid}")
        where.setdefault((repo, n), []).append(c)
        return c

    # -- the GitHub interface

    def access(self, repository: str) -> Access:
        return self.who

    def repo(self, repository: str) -> RepoInfo:
        return self.repos.get(repository) or RepoInfo(repository, True, "main")

    def labels(self, repository: str) -> set[str]:
        return set(self.label_names.get(repository, set()))

    def _issue(self, repo: str, n: int, i: FakeIssue) -> Issue:
        return Issue(repo, n, i.title, i.body, i.open, i.author, f"https://github.com/{repo}/issues/{n}")

    def issues(self, repository: str, label: str) -> list[Issue]:
        return [self._issue(r, n, i) for (r, n), i in sorted(self.items.items()) if r == repository and label in i.labels]

    def issue(self, repository: str, number: int) -> Issue | None:
        repository, number = self.moved.get((repository, number), (repository, number))
        i = self.items.get((repository, number))
        return None if i is None else self._issue(repository, number, i)

    def comments(self, repository: str, number: int) -> list[Comment] | None:
        self.reads.append((repository, number))
        if (repository, number) in self.refused:
            raise ReadFailed(f"{repository}#{number}'s comments (HTTP 451)")
        if (repository, number) in self.gone:
            return None
        return [c for c in self.threads.get((repository, number), []) if c.id not in self.deleted]

    def all_comments(self, repository: str) -> dict[int, list[Comment]]:
        return {n: [c for c in cs if c.id not in self.deleted] for (r, n), cs in self.threads.items()
                if r == repository and (r, n) not in self.gone}

    def review_comments(self, repository: str, number: int) -> list[Comment]:
        if (repository, number) in self.refused:
            raise ReadFailed(f"{repository}#{number}'s reviews (HTTP 451)")
        return list(self.reviews.get((repository, number), []))

    def comment(self, repository: str, number: int, ref: str) -> Comment | None:
        return next((c for cs in (*self.threads.values(), *self.reviews.values()) for c in cs
                     if c.ref == ref and c.id not in self.deleted), None)

    def hidden(self, comment: Comment) -> str | None:
        return self.hidden_as.get(comment.id)

    def lock_reason(self, repository: str, number: int) -> str | None:
        i = self.items.get((repository, number))
        return None if i is None else i.locked

    def can_write(self, repository: str, login: str) -> bool:
        return repository == REACH and login.lower() in self.writers

    def labelled_ever(self, repository: str, label: str) -> list[int]:
        return sorted({n for r, n, lb, _ in self.events if r == repository and lb == label})

    def labelled_by_opener(self, repository: str, label: str) -> list[int]:
        return sorted({n for r, n, lb, by in self.events if r == repository and lb == label
                       and ((r, n) not in self.items or self.items[(r, n)].author == by)})

    def pulls(self, repository: str) -> list[Pull]:
        found = [replace(p, branch=branch) for (r, branch), ps in self.prs.items() if r == repository for p in ps]
        return sorted(found, key=lambda p: -p.number)

    def default_file(self, repository: str, path: str) -> str | None:
        return self.files.get((repository, path))

    def community_rules(self, repository: str) -> list[tuple[str, str]]:
        return list(self.rules.get(repository, []))


@dataclass
class FakeWeb:
    pages: dict[str, tuple[int, str]] = field(default_factory=lambda: {})
    fetched: list[str] = field(default_factory=lambda: [])

    def fetch(self, url: str) -> tuple[int, str]:
        self.fetched.append(url)
        return self.pages.get(url, (404, ""))


@dataclass
class FakeGit:
    commits: list[tuple[str, str, str]] = field(default_factory=lambda: [])
    old: dict[str, str] = field(default_factory=lambda: {})

    def commit_file(self, base: str, path: str, edit: FileEdit, message: str,
                    author: tuple[str, str] | None) -> str:
        self.commits.append((base, path, edit(self.old.get(path))))
        return f"c0ffee{len(self.commits)}"


@dataclass
class Result:
    code: int
    out: str
    err: str
    dir: Path
    commands: list[str]
    texts: list[str]

    def command(self, *words: str) -> str:
        """The one planned command that holds every given word; the test
        fails unless exactly one does."""
        found = [c for c in self.commands if all(w in c for w in words)]
        assert len(found) == 1, (words, self.commands)
        return found[0]

    def text_for(self, *words: str) -> str:
        """The draft, before signing, of the text that the one planned
        command holding every given word posts."""
        cmd = self.command(*words)
        signed = next(w for w in shlex.split(cmd) if w.endswith(".signed.md"))
        return Path(signed.replace(".signed.md", ".md")).read_text(encoding="utf-8")


def run(gh: FakeGitHub, *argv: str, web: FakeWeb | None = None, git: FakeGit | None = None,
        today: date = TODAY, identity: str | None = None) -> Result:
    out, err = io.StringIO(), io.StringIO()
    d = Path(tempfile.mkdtemp(prefix="reach-test-"))
    lead = ["--repo", REACH, *(["--identity", identity] if identity else [])]
    with redirect_stdout(out), redirect_stderr(err):
        code = reach.main([*lead, *argv], gh=gh, web=web or FakeWeb(), git=git or FakeGit(), today=today, out=d)
    commands = [line.strip() for prev, line in zip([""] + out.getvalue().split("\n"), out.getvalue().split("\n"))
                if prev.strip().endswith("run:") or prev.strip() == "Run:"]
    texts = [p.read_text(encoding="utf-8") for p in sorted(d.glob("*.md")) if not p.name.endswith(".signed.md")]
    return Result(code, out.getvalue(), err.getvalue(), d, commands, texts)


def sign_all(r: Result) -> None:
    """Write each signed file as prose's sign would: the draft and a footer."""
    for draft in r.dir.glob("*.md"):
        if not draft.name.endswith(".signed.md"):
            draft.with_name(draft.name.replace(".md", ".signed.md")).write_text(
                draft.read_text(encoding="utf-8").rstrip("\n") + "\n\nprose ✓ abc123\n", encoding="utf-8")


def hook_problems(r: Result, command: str) -> list[str]:
    """What the inquisitor's post hook says about a command of the plan,
    after every draft in the plan's folder is signed: empty when it lets
    the command through."""
    import hooks
    import post_reader
    sign_all(r)
    result = post_reader.read_command(command, str(r.dir))
    assert isinstance(result, list), (command, result)
    # Any state the hook would read lies in the test's own folder.
    home = str(r.dir / "home")
    with mock.patch.dict(os.environ, {"HOME": home, "XDG_STATE_HOME": home, "XDG_CONFIG_HOME": home}):
        return hooks.posts_problems(result)


SECTION = re.compile(r"^#{1,6} ")


def proposal(thing: str = "shfmt-lite", kind: str = "share-line", community: str = COMMUNITY,
             **extra: str) -> list[str]:
    args = ["propose", "--thing", thing, "--why", "it formats shell scripts in one step", "--kind", kind,
            "--community", community, "--assumption",
            "people there will use the tool if its output offers a way to share it"]
    extra.setdefault("way", "try the tool on one script | 10 minutes | shell")
    for k, v in extra.items():
        args += [f"--{k.replace('_', '-')}", v]
    return args


def add_attempt(gh: FakeGitHub, n: int, started: date | None = TODAY, waiting: date | None = None,
                thing: str = "shfmt-lite", kind: str = "share-line", agent: str = AGENT,
                ways: tuple[str, ...] = (), is_open: bool = True, extra: str = "") -> FakeIssue:
    """Adds to gh an attempt's issue as reach opens it: started on the
    date `started`, or waiting since the date `waiting`. A started attempt's
    kind file is also put on the default branch."""
    p = Proposal(thing, "it formats shell scripts in one step", kind, COMMUNITY,
                 "people there will use the tool if its output offers a way to share it",
                 tuple(parse_way(w) for w in ways))
    if waiting is None:
        gh.files.setdefault((REACH, kind_path(kind)), f"# {kind}\n\nWindow: 30\n")
    rules = rules_wanted(gh.community_rules(COMMUNITY))
    window = window_of(gh.files[(REACH, kind_path(kind))]) if waiting is None else 30
    body = attempt_body(p, REACH, "main", waiting is None, waiting or started or TODAY, rules, window) + extra
    return gh.add_issue(REACH, n, body, ("reach",), is_open, agent, attempt_title(p))
