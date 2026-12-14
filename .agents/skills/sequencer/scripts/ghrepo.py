"""The Repo interface through `gh`: REST and GraphQL reads, and the few
edits the sequencer makes (bodies, labels, one issue, a workflow dispatch).

No function here merges, approves, closes or reopens anything (spec: *The
sequencer recommends a merge order and never merges*). Queries, bodies and
other payloads go to gh on stdin, never on its command line. Standard library only.
"""

import base64
import json
import os
import re
import subprocess
import urllib.parse
from typing import Any, cast

from data import (Author, Blocker, Comment, EditRefused, Entry, Issue, PullRequest, ReadRefused,
                  RequestEvent, Review, Run)


def run_gh(args: list[str], stdin: str | None = None) -> tuple[int, str, str]:
    """Run gh; its exit code, stdout and stderr. Tests replace this."""
    try:
        done = subprocess.run(["gh", *args], input=stdin, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.SubprocessError) as e:
        return 127, "", str(e)
    return done.returncode, done.stdout, done.stderr


def status_of(err: str) -> int | None:
    m = re.search(r"HTTP ([0-9]{3})", err)
    return int(m.group(1)) if m else None


def _get(obj: Any, *keys: str) -> Any:
    for k in keys:
        if not isinstance(obj, dict):
            return None
        obj = cast(dict[str, Any], obj).get(k)
    return obj


def _author(node: Any, association: str = "NONE") -> Author:
    """A GraphQL author: `<login>[bot]` for a Bot, whose GraphQL login has no
    `[bot]` (spec: *Only the Apps the workflow trusts count as writers*)."""
    login = str(_get(node, "login") or "ghost")
    typename = str(_get(node, "__typename") or "User")
    if typename == "Bot" and not login.endswith("[bot]"):
        login += "[bot]"
    return Author(login, typename, association)


# GitHub lists at most this many of a pull request's changed files.
FILES_LISTED = 3000

ISSUES_QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    issues(states: OPEN, first: 50, after: $cursor) {
      pageInfo { hasNextPage endCursor }
      nodes { number title body createdAt authorAssociation
              author { login __typename }
              labels(first: 50) { nodes { name } } }
    }
  }
}"""

BLOCKED_QUERY = """
query($owner: String!, $name: String!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    issues(states: OPEN, first: 50, after: $cursor) {
      pageInfo { hasNextPage endCursor }
      nodes { number
              issueDependenciesSummary { totalBlockedBy }
              blockedBy(first: 100) { nodes { number state
                                              repository { nameWithOwner visibility } } } }
    }
  }
}"""

_REVIEWER = "__typename ... on User { login } ... on Bot { login } ... on Team { combinedSlug }"
_EVENT_NODES = ("nodes { __typename ... on ReviewRequestedEvent { createdAt requestedReviewer { " + _REVIEWER
                + " } } ... on ReviewRequestRemovedEvent { createdAt requestedReviewer { " + _REVIEWER + " } } }")
_EVENTS = "timelineItems(first: 100, after: $after, itemTypes: [REVIEW_REQUESTED_EVENT, REVIEW_REQUEST_REMOVED_EVENT])"
_REVIEW_NODES = ("nodes { state body authorAssociation commit { oid } author { login __typename } "
                 "comments(first: 100) { nodes { replyTo { id } } } }")
_REVIEWS = "reviews(first: 100, after: $after)"

PULLS_QUERY = """
query($owner: String!, $name: String!, $cursor: String, $after: String) {
  repository(owner: $owner, name: $name) {
    pullRequests(states: OPEN, first: 20, after: $cursor) {
      pageInfo { hasNextPage endCursor }
      nodes {
        number title body createdAt isDraft authorAssociation
        author { login __typename }
        baseRefName headRefName headRefOid
        headRepository { nameWithOwner }
        closingIssuesReferences(first: 50) { nodes { number repository { nameWithOwner } } }
        reviewRequests(first: 50) { nodes { requestedReviewer { """ + _REVIEWER + """ } } }
        """ + _EVENTS + """ { pageInfo { hasNextPage endCursor } """ + _EVENT_NODES + """ }
        """ + _REVIEWS + """ { pageInfo { hasNextPage endCursor } """ + _REVIEW_NODES + """ }
      }
    }
  }
}"""

# The later pages of one pull request's request events or reviews, after the
# first 100 PULLS_QUERY reads; `$cursor` continues from that page's end.
_PULL_PAGE = """
query($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $number) {
      CONNECTION { pageInfo { hasNextPage endCursor } NODES }
    }
  }
}"""
EVENTS_QUERY = _PULL_PAGE.replace("CONNECTION", _EVENTS.replace("$after", "$cursor")).replace("NODES", _EVENT_NODES)
REVIEWS_QUERY = _PULL_PAGE.replace("CONNECTION", _REVIEWS.replace("$after", "$cursor")).replace("NODES", _REVIEW_NODES)

COMMENTS_QUERY = """
query($owner: String!, $name: String!, $number: Int!, $cursor: String) {
  repository(owner: $owner, name: $name) {
    issue(number: $number) {
      comments(first: 100, after: $cursor) {
        pageInfo { hasNextPage endCursor }
        nodes { body createdAt url authorAssociation author { login __typename } }
      }
    }
  }
}"""


def _reviewer(node: Any) -> str | None:
    if _get(node, "__typename") == "Team":
        slug = _get(node, "combinedSlug")
        return f"@{slug}" if isinstance(slug, str) else None
    login = _get(node, "login")
    if not isinstance(login, str):
        return None
    return login + "[bot]" if _get(node, "__typename") == "Bot" else login


class GhRepo:
    """The repository gh is in, or the one given, which main reads from
    GH_REPO."""

    def __init__(self, repository: str | None = None) -> None:
        if repository is None:
            code, out, err = run_gh(["repo", "view", "--json", "nameWithOwner,defaultBranchRef"])
            if code != 0:
                raise ReadRefused(f"the repository (gh repo view: {err.strip() or out.strip()})")
            data = json.loads(out)
            repository = str(data["nameWithOwner"])
            self._default = str(_get(data, "defaultBranchRef", "name") or "main")
        else:
            data = self._api(f"repos/{repository}", "the repository")
            self._default = str(_get(data, "default_branch") or "main")
            # GitHub's spelling, which the record of checked pairs holds
            repository = str(_get(data, "full_name") or repository)
        self._repository = repository
        self.owner, self.name = repository.split("/")
        self._default_sha: str | None = None

    # -- low level

    def _api(self, path: str, what: str, *extra: str) -> Any:
        code, out, err = run_gh(["api", *extra, path])
        if code != 0:
            raise ReadRefused(f"{what} ({err.strip() or 'gh failed'})")
        try:
            return json.loads(out) if out.strip() else None
        except ValueError:
            raise ReadRefused(f"{what} (gh printed no JSON)") from None

    def _graphql(self, query: str, what: str, **variables: Any) -> Any:
        payload = json.dumps({"query": query, "variables": {"owner": self.owner, "name": self.name, **variables}})
        code, out, err = run_gh(["api", "graphql", "--input", "-"], payload)
        try:
            data = json.loads(out)
        except ValueError:
            data = None
        if code != 0 or not isinstance(data, dict) or _get(data, "errors"):
            msg = json.dumps(_get(data, "errors"))[:300] if isinstance(data, dict) else err.strip()
            raise ReadRefused(f"{what} ({msg})")
        return _get(data, "data")

    def _pages(self, query: str, path: tuple[str, ...], what: str, cursor: str | None = None,
               **variables: Any) -> list[Any]:
        """The nodes of the connection at path, page by page from cursor."""
        nodes: list[Any] = []
        while True:
            data = self._graphql(query, what, cursor=cursor, **variables)
            conn = _get(data, *path)
            nodes += cast(list[Any], _get(conn, "nodes") or [])
            if not _get(conn, "pageInfo", "hasNextPage"):
                return nodes
            cursor = cast(str, _get(conn, "pageInfo", "endCursor"))

    def _write(self, method: str, path: str, payload: dict[str, Any] | None, what: str) -> Any:
        args = ["api", "-X", method, path]
        if payload is not None:
            args += ["--input", "-"]
        code, out, err = run_gh(args, json.dumps(payload) if payload is not None else None)
        if code != 0:
            raise EditRefused(f"{what}: {err.strip() or 'gh failed'}")
        try:
            return json.loads(out) if out.strip() else None
        except ValueError:
            return None

    # -- reads

    def repository(self) -> str:
        return self._repository

    def default_branch(self) -> str:
        return self._default

    def default_sha(self) -> str:
        if self._default_sha is None:
            data = self._api(f"repos/{self._repository}/commits/{urllib.parse.quote(self._default)}",
                             "the default branch's head")
            self._default_sha = str(_get(data, "sha"))
        return self._default_sha

    def viewer(self) -> Author | None:
        act_as = os.environ.get("GITHUB_APP_ACT_AS")
        if act_as:
            base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
            try:
                with open(os.path.join(base, "github-app", f"{act_as}.bot.json"), encoding="utf-8") as f:
                    name = json.load(f).get("name")
                if isinstance(name, str) and name.endswith("[bot]"):
                    return Author(name, "Bot")
            except (OSError, ValueError):
                pass
        code, out, _ = run_gh(["api", "graphql", "-f", "query={ viewer { login __typename } }"])
        if code != 0:
            return None
        try:
            return _author(_get(json.loads(out), "data", "viewer"))
        except ValueError:
            return None

    def open_issues(self) -> list[Issue]:
        out: list[Issue] = []
        for n in self._pages(ISSUES_QUERY, ("repository", "issues"), "the open issues"):
            out.append(Issue(int(_get(n, "number")), str(_get(n, "title") or ""), str(_get(n, "body") or ""),
                             _author(_get(n, "author"), str(_get(n, "authorAssociation") or "NONE")),
                             str(_get(n, "createdAt")),
                             [str(_get(lb, "name")) for lb in cast(list[Any], _get(n, "labels", "nodes") or [])]))
        return out

    def blocked_by(self, numbers: list[int]) -> dict[int, tuple[list[Blocker], int]] | None:
        try:
            nodes = self._pages(BLOCKED_QUERY, ("repository", "issues"), '"blocked by" relations')
        except ReadRefused:
            return None
        out: dict[int, tuple[list[Blocker], int]] = {}
        for n in nodes:
            blockers = [Blocker(str(_get(b, "repository", "nameWithOwner")), int(_get(b, "number")),
                                _get(b, "state") == "OPEN", str(_get(b, "repository", "visibility") or "PRIVATE"))
                        for b in cast(list[Any], _get(n, "blockedBy", "nodes") or [])]
            out[int(_get(n, "number"))] = (blockers, int(_get(n, "issueDependenciesSummary", "totalBlockedBy") or 0))
        return out

    def open_pulls(self) -> list[PullRequest]:
        out: list[PullRequest] = []
        for n in self._pages(PULLS_QUERY, ("repository", "pullRequests"), "the open pull requests"):
            number = int(_get(n, "number"))
            events: list[RequestEvent] = []
            for ev in self._rest(n, "timelineItems", EVENTS_QUERY, f"#{number}'s review requests"):
                who = _reviewer(_get(ev, "requestedReviewer"))
                if who:
                    events.append(RequestEvent(who, _get(ev, "__typename") == "ReviewRequestRemovedEvent",
                                               str(_get(ev, "createdAt"))))
            reviews = [Review(_author(_get(r, "author"), str(_get(r, "authorAssociation") or "NONE")),
                              str(_get(r, "state")), str(_get(r, "body") or ""), str(_get(r, "commit", "oid") or ""),
                              any(_get(c, "replyTo") is None for c in cast(list[Any], _get(r, "comments", "nodes") or [])))
                       for r in self._rest(n, "reviews", REVIEWS_QUERY, f"#{number}'s reviews")]
            files, removed = self._files(number)
            out.append(PullRequest(
                number, str(_get(n, "title") or ""), str(_get(n, "body") or ""),
                _author(_get(n, "author"), str(_get(n, "authorAssociation") or "NONE")), str(_get(n, "createdAt")),
                bool(_get(n, "isDraft")), str(_get(n, "baseRefName")), str(_get(n, "headRefName")),
                str(_get(n, "headRepository", "nameWithOwner") or ""), str(_get(n, "headRefOid")),
                [(str(_get(c, "repository", "nameWithOwner")), int(_get(c, "number")))
                 for c in cast(list[Any], _get(n, "closingIssuesReferences", "nodes") or [])],
                files, removed,
                [w for rr in cast(list[Any], _get(n, "reviewRequests", "nodes") or [])
                 if (w := _reviewer(_get(rr, "requestedReviewer")))],
                events, reviews, len(files) >= FILES_LISTED))
        return out

    def _rest(self, pull: Any, field: str, query: str, what: str) -> list[Any]:
        """A pull request's connection field: the first page PULLS_QUERY read,
        then every later page."""
        conn = _get(pull, field)
        nodes = cast(list[Any], _get(conn, "nodes") or [])
        if not _get(conn, "pageInfo", "hasNextPage"):
            return nodes
        return nodes + self._pages(query, ("repository", "pullRequest", field), what,
                                   cursor=cast(str, _get(conn, "pageInfo", "endCursor")),
                                   number=int(_get(pull, "number")))

    def _files(self, number: int) -> tuple[list[str], set[str]]:
        pages = self._api(f"repos/{self._repository}/pulls/{number}/files?per_page=100",
                          f"#{number}'s changed files", "--paginate", "--slurp")
        files: list[str] = []
        removed: set[str] = set()
        for page in cast(list[Any], pages or []):
            for f in cast(list[Any], page):
                path = str(_get(f, "filename"))
                files.append(path)
                if _get(f, "status") == "removed":
                    removed.add(path)
        return files, removed

    def permission(self, login: str) -> str | None:
        code, out, err = run_gh(["api", f"repos/{self._repository}/collaborators/{urllib.parse.quote(login)}/permission"])
        if code == 0:
            try:
                return str(json.loads(out).get("permission") or "none")
            except (ValueError, AttributeError):
                return None
        return "none" if status_of(err) == 404 else None

    def issue(self, number: int) -> Issue | None:
        code, out, err = run_gh(["api", f"repos/{self._repository}/issues/{number}"])
        if code != 0:
            if status_of(err) in (404, 410):
                return None
            raise ReadRefused(f"issue #{number} ({err.strip()})")
        d = json.loads(out)
        if _get(d, "pull_request") is not None:
            return None
        user = _get(d, "user")
        login = str(_get(user, "login") or "ghost")
        typename = "Bot" if _get(user, "type") == "Bot" else "User"
        return Issue(number, str(_get(d, "title") or ""), str(_get(d, "body") or ""),
                     Author(login, typename, str(_get(d, "author_association") or "NONE")),
                     str(_get(d, "created_at")),
                     [str(_get(lb, "name")) for lb in cast(list[Any], _get(d, "labels") or [])],
                     _get(d, "state") == "open")

    def comments(self, number: int) -> list[Comment]:
        nodes = self._pages(COMMENTS_QUERY, ("repository", "issue", "comments"), f"#{number}'s comments",
                            number=number)
        return [Comment(_author(_get(c, "author"), str(_get(c, "authorAssociation") or "NONE")),
                        str(_get(c, "createdAt")), str(_get(c, "body") or ""), str(_get(c, "url")))
                for c in nodes]

    def tree(self, sha: str) -> list[Entry]:
        data = self._api(f"repos/{self._repository}/git/trees/{sha}?recursive=1", f"the tree of {sha[:12]}")
        if _get(data, "truncated"):
            raise ReadRefused(f"the tree of {sha[:12]} (GitHub truncated it)")
        return [Entry(str(_get(e, "path")), str(_get(e, "mode")), str(_get(e, "sha")))
                for e in cast(list[Any], _get(data, "tree") or [])]

    def blob(self, sha: str) -> bytes:
        data = self._api(f"repos/{self._repository}/git/blobs/{sha}", f"the blob {sha[:12]}")
        return base64.b64decode(str(_get(data, "content") or ""))

    def default_file(self, path: str) -> str | None:
        code, out, err = run_gh(["api", f"repos/{self._repository}/contents/{urllib.parse.quote(path)}"
                                 f"?ref={urllib.parse.quote(self._default)}"])
        if code != 0:
            if status_of(err) == 404:
                return None
            raise ReadRefused(f"{path} on the default branch ({err.strip()})")
        d = json.loads(out)
        if not isinstance(d, dict) or _get(d, "type") != "file":
            return None
        return base64.b64decode(str(_get(d, "content") or "")).decode("utf-8", errors="replace")

    def body(self, number: int) -> str:
        d = self._api(f"repos/{self._repository}/issues/{number}", f"#{number}'s body")
        return str(_get(d, "body") or "")

    # -- edits

    def edit_body(self, number: int, body: str) -> None:
        self._write("PATCH", f"repos/{self._repository}/issues/{number}", {"body": body}, f"editing #{number}")

    def create_issue(self, title: str, body: str, labels: list[str]) -> int:
        d = self._write("POST", f"repos/{self._repository}/issues",
                        {"title": title, "body": body, "labels": labels}, "opening the order's issue")
        return int(_get(d, "number"))

    def add_label(self, number: int, label: str) -> None:
        self._write("POST", f"repos/{self._repository}/issues/{number}/labels", {"labels": [label]},
                    f"labelling #{number}")

    def remove_label(self, number: int, label: str) -> None:
        self._write("DELETE", f"repos/{self._repository}/issues/{number}/labels/{urllib.parse.quote(label)}",
                    None, f"unlabelling #{number}")

    def dispatch(self, workflow: str, inputs: dict[str, str]) -> None:
        self._write("POST", f"repos/{self._repository}/actions/workflows/{workflow}/dispatches",
                    {"ref": self._default, "inputs": inputs}, "dispatching the workflow")

    def runs(self, workflow: str) -> list[Run]:
        d = self._api(f"repos/{self._repository}/actions/workflows/{workflow}/runs"
                      "?event=workflow_dispatch&per_page=30", "the workflow's runs")
        return [Run(int(_get(r, "id")), str(_get(r, "display_title") or ""), str(_get(r, "status") or ""),
                    str(_get(r, "conclusion") or ""))
                for r in cast(list[Any], _get(d, "workflow_runs") or [])]
