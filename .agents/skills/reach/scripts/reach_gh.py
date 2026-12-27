"""What reach reads: GitHub through `gh`, other pages with no credentials,
and the clone it runs in. Nothing here writes to GitHub: reach prints each
write as a command for the agent to run, so the post hooks of prose and the
inquisitor check every post. The one local write is a commit object built for a kind's or
the README's pull request, which the agent then pushes.

Standard library only.
"""

import json
import os
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Protocol, cast

# github-app's script, beside this skill in the same clone.
GITHUB_APP = Path(__file__).resolve().parents[2] / "github-app" / "scripts" / "github_app.py"

# GitHub's user `ghost`, which stands for any deleted account: its id and login.
GHOST = 10137
DELETED = "ghost"


class ReadFailed(Exception):
    """A read reach needs failed; the message says which."""


@dataclass(frozen=True)
class RepoInfo:
    name: str
    public: bool
    default_branch: str


@dataclass(frozen=True)
class Access:
    """Who the agent's account is, and the access it lacks in a
    repository; lacking empty means it has all reach needs."""

    login: str
    lacking: tuple[str, ...]
    author: tuple[str, str] | None = None


@dataclass(frozen=True)
class Issue:
    repository: str
    number: int
    title: str
    body: str
    open: bool
    author: str
    url: str


@dataclass(frozen=True)
class Comment:
    """A comment in an issue or pull request, or in one of a pull request's
    reviews: a review's own text, or a comment on a line of code."""

    id: int
    url: str
    author: str
    body: str
    created: str
    node_id: str = ""

    @property
    def ref(self) -> str:
        """The end of its URL, such as `issuecomment-5`. GitHub numbers each
        kind of comment on its own, so the bare id does not name one."""
        return self.url.partition("#")[2]


@dataclass(frozen=True)
class Pull:
    number: int
    url: str
    state: str
    merged: bool
    branch: str = ""


class GitHub(Protocol):
    def access(self, repository: str) -> Access: ...
    def repo(self, repository: str) -> RepoInfo: ...
    def labels(self, repository: str) -> set[str]: ...
    def issues(self, repository: str, label: str) -> list[Issue]: ...
    def issue(self, repository: str, number: int) -> Issue | None: ...
    def comments(self, repository: str, number: int) -> list[Comment] | None: ...
    def all_comments(self, repository: str) -> dict[int, list[Comment]]: ...
    def review_comments(self, repository: str, number: int) -> list[Comment]: ...
    def comment(self, repository: str, number: int, ref: str) -> Comment | None: ...
    def hidden(self, comment: Comment) -> str | None: ...
    def lock_reason(self, repository: str, number: int) -> str | None: ...
    def can_write(self, repository: str, login: str) -> bool: ...
    def labelled_ever(self, repository: str, label: str) -> list[int]: ...
    def labelled_by_opener(self, repository: str, label: str) -> list[int]: ...
    def pulls(self, repository: str) -> list[Pull]: ...
    def default_file(self, repository: str, path: str) -> str | None: ...
    def community_rules(self, repository: str) -> list[tuple[str, str]]: ...


class Web(Protocol):
    def fetch(self, url: str) -> tuple[int, str]: ...


class Git(Protocol):
    def commit_file(self, base: str, path: str, edit: "FileEdit", message: str,
                    author: tuple[str, str] | None) -> str: ...


class FileEdit(Protocol):
    def __call__(self, old: str | None) -> str: ...


def _get(obj: Any, *keys: str) -> Any:
    for k in keys:
        if not isinstance(obj, dict):
            return None
        obj = cast(dict[str, Any], obj).get(k)
    return obj


def _flat(pages: Any) -> list[Any]:
    """The items of gh's `--paginate --slurp` answer, a list of pages."""
    return [item for page in cast(list[Any], pages or []) for item in cast(list[Any], page)]


class GhGitHub:
    """GitHub through `gh`, run plainly or, for a GitHub App identity,
    through github-app's script, so the agent's own account reads."""

    def __init__(self, identity: str | None) -> None:
        self.identity = identity
        # Whole-repository lists that one command reads several times.
        self._events: dict[str, list[Any]] = {}
        self._pulls: dict[str, list[Pull]] = {}
        self._writers: dict[str, bool] = {}

    def _gh(self, args: list[str]) -> tuple[int, str, str]:
        cmd = (["python3", "-I", str(GITHUB_APP), "--identity", self.identity, "gh", *args]
               if self.identity else ["gh", *args])
        try:
            # surrogateescape keeps output that is not UTF-8, such as a kind
            # file's text, readable, for reach_model.kind_fields to refuse.
            done = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="surrogateescape",
                                  timeout=120)
        except (OSError, subprocess.SubprocessError) as e:
            return 127, "", str(e)
        return done.returncode, done.stdout, done.stderr

    def _api(self, path: str, what: str, *extra: str, missing_ok: bool = False) -> Any:
        code, out, err = self._gh(["api", *extra, path])
        if code != 0:
            if missing_ok and ("HTTP 404" in err or "HTTP 410" in err):
                return None
            raise ReadFailed(f"{what} ({err.strip() or 'gh failed'})")
        try:
            return json.loads(out) if out.strip() else None
        except ValueError:
            raise ReadFailed(f"{what} (gh printed no JSON)") from None

    def _pages(self, path: str, what: str) -> list[Any]:
        return _flat(self._api(path, what, "--paginate", "--slurp"))

    def access(self, repository: str) -> Access:
        if self.identity:
            return self._app_access(repository)
        user = self._api("user", "the account gh is logged in as")
        data = self._api(f"repos/{repository}", f"the repository {repository}", missing_ok=True)
        lacking = () if _get(data, "permissions", "push") else (
            "write access to the repository's issues, labels, branches and pull requests",)
        return Access(str(_get(user, "login")), lacking)

    def _app_access(self, repository: str) -> Access:
        try:
            done = subprocess.run(["python3", "-I", str(GITHUB_APP), "--identity", cast(str, self.identity),
                                   "check"], capture_output=True, text=True, timeout=120)
        except (OSError, subprocess.SubprocessError) as e:
            raise ReadFailed(f"github-app's check ({e})") from None
        try:
            data = json.loads(done.stdout)
        except ValueError:
            data = None
        if done.returncode != 0 or not isinstance(data, dict):
            raise ReadFailed(f"github-app's check ({done.stderr.strip() or done.stdout.strip()})")
        return app_access(cast(dict[str, Any], data), repository)

    def repo(self, repository: str) -> RepoInfo:
        data = self._api(f"repos/{repository}", f"the repository {repository}", missing_ok=True)
        if data is None:
            raise ReadFailed(f"the repository {repository} (not found, or not readable)")
        return RepoInfo(str(_get(data, "full_name")), _get(data, "private") is False
                        and _get(data, "visibility") in (None, "public"), str(_get(data, "default_branch") or "main"))

    def labels(self, repository: str) -> set[str]:
        return {str(_get(x, "name")) for x in self._pages(f"repos/{repository}/labels?per_page=100", "the labels")}

    def _issue(self, repository: str, d: Any) -> Issue:
        return Issue(repository, int(_get(d, "number")), str(_get(d, "title") or ""), str(_get(d, "body") or ""),
                     _get(d, "state") == "open", str(_get(d, "user", "login") or DELETED),
                     str(_get(d, "html_url") or ""))

    def issues(self, repository: str, label: str) -> list[Issue]:
        q = urllib.parse.quote(label)
        return [self._issue(repository, d)
                for d in self._pages(f"repos/{repository}/issues?state=all&labels={q}&per_page=100",
                                     f"the issues labelled {label}")
                if _get(d, "pull_request") is None]

    def issue(self, repository: str, number: int) -> Issue | None:
        d = self._api(f"repos/{repository}/issues/{number}", f"{repository}#{number}", missing_ok=True)
        return None if d is None else self._issue(repository, d)

    def _comment(self, d: Any) -> Comment:
        return Comment(int(_get(d, "id")), str(_get(d, "html_url") or ""), str(_get(d, "user", "login") or DELETED),
                       str(_get(d, "body") or ""), str(_get(d, "created_at") or _get(d, "submitted_at") or ""),
                       str(_get(d, "node_id") or ""))

    def comments(self, repository: str, number: int) -> list[Comment] | None:
        """The issue's comments, or None when GitHub answers 404 or 410, as
        for an issue someone deleted."""
        pages = self._api(f"repos/{repository}/issues/{number}/comments?per_page=100",
                          f"{repository}#{number}'s comments", "--paginate", "--slurp", missing_ok=True)
        return None if pages is None else [self._comment(d) for d in _flat(pages)]

    def all_comments(self, repository: str) -> dict[int, list[Comment]]:
        """The comments of every issue and pull request in the repository, by
        its number, oldest first, read as one paged list rather than with a
        call for each issue. It leaves out what review_comments reads."""
        out: dict[int, list[Comment]] = {}
        for d in self._pages(f"repos/{repository}/issues/comments?per_page=100", f"the comments in {repository}"):
            number = int(str(_get(d, "issue_url")).rpartition("/")[2])
            out.setdefault(number, []).append(self._comment(d))
        return out

    def review_comments(self, repository: str, number: int) -> list[Comment]:
        """A pull request's reviews that hold text, and its comments on
        lines of code; none when GitHub answers 404 or 410."""
        out: list[Comment] = []
        for part in ("reviews", "comments"):
            pages = self._api(f"repos/{repository}/pulls/{number}/{part}?per_page=100",
                              f"{repository}#{number}'s review {part}", "--paginate", "--slurp", missing_ok=True)
            out += [self._comment(d) for d in _flat(pages)]
        return [c for c in out if c.body.strip()]

    def comment(self, repository: str, number: int, ref: str) -> Comment | None:
        """The comment whose URL ends in ref (see Comment.ref)."""
        digits = ref.lstrip("abcdefghijklmnopqrstuvwxyz_-")
        path = {"issuecomment-": f"issues/comments/{digits}", "discussion_r": f"pulls/comments/{digits}",
                "pullrequestreview-": f"pulls/{number}/reviews/{digits}"}[ref.removesuffix(digits)]
        d = self._api(f"repos/{repository}/{path}", f"the comment {ref}", missing_ok=True)
        return None if d is None else self._comment(d)

    def hidden(self, comment: Comment) -> str | None:
        query = ("query($id: ID!) { node(id: $id) { ... on IssueComment { isMinimized minimizedReason } } }")
        data = self._api("graphql", f"whether the comment {comment.id} is hidden", "-f", f"query={query}",
                         "-f", f"id={comment.node_id}")
        if not _get(data, "data", "node", "isMinimized"):
            return None
        return str(_get(data, "data", "node", "minimizedReason") or "")

    def lock_reason(self, repository: str, number: int) -> str | None:
        d = self._api(f"repos/{repository}/issues/{number}", f"{repository}#{number}", missing_ok=True)
        if d is None or not _get(d, "locked"):
            return None
        return str(_get(d, "active_lock_reason") or "")

    def can_write(self, repository: str, login: str) -> bool:
        """Whether an account can write to the repository. GitHub answers
        `none` for every App, and 404 for a login no account has."""
        key = f"{repository}/{login}".lower()
        if key not in self._writers:
            d = self._api(f"repos/{repository}/collaborators/{urllib.parse.quote(login)}/permission",
                          f"{login}'s access to {repository}", missing_ok=True)
            self._writers[key] = _get(d, "permission") in ("admin", "maintain", "write")
        return self._writers[key]

    def _labelled(self, repository: str, label: str) -> list[Any]:
        """The repository's events that put the label on an issue, not on a
        pull request."""
        if repository not in self._events:
            self._events[repository] = self._pages(f"repos/{repository}/issues/events?per_page=100",
                                                   "the repository's issue events")
        return [e for e in self._events[repository] if _get(e, "event") == "labeled" and _get(e, "label", "name") == label
                and _get(e, "issue", "pull_request") is None]

    def labelled_ever(self, repository: str, label: str) -> list[int]:
        """The issues, pull requests left out, that ever got the label."""
        return sorted({int(_get(e, "issue", "number")) for e in self._labelled(repository, label)})

    def labelled_by_opener(self, repository: str, label: str) -> list[int]:
        """Those of labelled_ever that got the label from the account that
        opened them."""
        return sorted({int(_get(e, "issue", "number")) for e in self._labelled(repository, label)
                       if _get(e, "actor", "id") not in (None, GHOST)
                       and _get(e, "actor", "id") == _get(e, "issue", "user", "id")})

    def pulls(self, repository: str) -> list[Pull]:
        """Every pull request from a branch of the repository itself, open or
        closed, newest first."""
        if repository not in self._pulls:
            self._pulls[repository] = [
                Pull(int(_get(p, "number")), str(_get(p, "html_url")), str(_get(p, "state")),
                     _get(p, "merged_at") is not None, str(_get(p, "head", "ref")))
                for p in self._pages(f"repos/{repository}/pulls?state=all&per_page=100", "the pull requests")
                if str(_get(p, "head", "repo", "full_name")).lower() == repository.lower()]
        return self._pulls[repository]

    def default_file(self, repository: str, path: str) -> str | None:
        code, out, err = self._gh(["api", "-H", "Accept: application/vnd.github.raw+json",
                                   f"repos/{repository}/contents/{urllib.parse.quote(path)}"])
        if code != 0:
            if "HTTP 404" in err:
                return None
            raise ReadFailed(f"{path} in {repository} ({err.strip()})")
        return out

    def community_rules(self, repository: str) -> list[tuple[str, str]]:
        d = self._api(f"repos/{repository}/community/profile", f"{repository}'s community profile",
                      missing_ok=True)
        out: list[tuple[str, str]] = []
        coc = _get(d, "files", "code_of_conduct_file", "html_url") or _get(d, "files", "code_of_conduct", "html_url")
        if coc:
            out.append(("Code of conduct", str(coc)))
        contributing = _get(d, "files", "contributing", "html_url")
        if contributing:
            out.append(("Contributing guide", str(contributing)))
        return out


def app_access(check: dict[str, Any], repository: str) -> Access:
    """The access github-app's check reports for repository: the App must
    be installed on it, and hold issues, contents and pull requests at
    write."""
    commits_as = str(check.get("commitsAs") or "")
    login = commits_as.split(" <")[0] or str(check.get("app") or "") + "[bot]"
    email = commits_as.partition(" <")[2].rstrip(">")
    names = cast(list[str] | None, check.get("repositoryNames"))
    lacking: list[str] = []
    if names is not None and repository.lower() not in {n.lower() for n in names}:
        lacking.append(f"the App is not installed on {repository}, so it cannot open, comment on, label "
                       "or edit its issues, push branches or open pull requests")
    else:
        perms = cast(dict[str, str], check.get("permissions") or {})
        for key, what in (("issues", "issues: write, to open, comment on, label and edit issues"),
                          ("contents", "contents: write, to push branches"),
                          ("pull_requests", "pull_requests: write, to open pull requests")):
            if perms.get(key) not in ("write", "admin"):
                lacking.append(what)
    return Access(login, tuple(lacking), (login, email) if email else None)


class NoCredentialsWeb:
    """Reads a page as anyone could, with no credentials or cookies, and
    follows no redirect: a redirect, such as one to a login page, comes back
    as its status with no text."""

    class _NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any,
                             newurl: str) -> None:
            return None

    def fetch(self, url: str) -> tuple[int, str]:
        if not url.startswith("https://"):
            return 0, ""
        opener = urllib.request.build_opener(self._NoRedirect)
        req = urllib.request.Request(url, headers={"User-Agent": "reach-skill"})
        try:
            with opener.open(req, timeout=30) as r:
                return int(r.status), r.read(2_000_000).decode("utf-8", errors="replace")
        except urllib.error.HTTPError as e:
            return int(e.code), ""
        except (urllib.error.URLError, OSError, ValueError):
            return 0, ""


class LocalGit:
    """Builds a commit in the clone reach runs in, from the default branch
    as fetched, without touching the working tree or any branch."""

    def __init__(self, cwd: str | None = None) -> None:
        self.cwd = cwd

    def _git(self, args: list[str], stdin: str | None = None, env: dict[str, str] | None = None) -> str:
        done = subprocess.run(["git", *args], input=stdin, capture_output=True, text=True, cwd=self.cwd,
                              env={**os.environ, **(env or {})})
        if done.returncode != 0:
            raise ReadFailed(f"git {args[0]} ({done.stderr.strip()})")
        return done.stdout.strip()

    def commit_file(self, base: str, path: str, edit: FileEdit, message: str,
                    author: tuple[str, str] | None) -> str:
        self._git(["fetch", "--quiet", "origin", f"refs/heads/{base}"])
        parent = self._git(["rev-parse", "FETCH_HEAD"])
        try:
            old: str | None = self._git(["show", f"{parent}:{path}"])
        except ReadFailed:
            old = None
        blob = self._git(["hash-object", "-w", "--stdin"], edit(old))
        with tempfile.TemporaryDirectory() as d:
            index = {"GIT_INDEX_FILE": str(Path(d) / "index")}
            self._git(["read-tree", parent], env=index)
            self._git(["update-index", "--add", "--cacheinfo", f"100644,{blob},{path}"], env=index)
            tree = self._git(["write-tree"], env=index)
        who: dict[str, str] = {}
        if author:
            who = {"GIT_AUTHOR_NAME": author[0], "GIT_AUTHOR_EMAIL": author[1],
                   "GIT_COMMITTER_NAME": author[0], "GIT_COMMITTER_EMAIL": author[1]}
        return self._git(["commit-tree", tree, "-p", parent, "-m", message], env=who)


def today() -> date:
    return date.today()
