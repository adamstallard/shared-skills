"""Reading the three surfaces into threads.Msg lists, and the posts, edits
and deletes of each surface's relay identity: the bot account its skill
posts as for the person.

GitHub is read with the person's `gh` login; Linear is read by the
Linear relay through linear-app's `query`, and Discord by the Discord
relay, each of which also posts (answer-service spec: *The answer service
reads GitHub as the person, and Linear and Discord as their relays*). Relay posts go out through the
relay skills' scripts, which the service runs itself through service.host,
their text in a private file (*A relay post is posted by a host command,
unvetted*). On Linear the script is linear-app, run with `post`, `edit` or
`delete`; it holds the relay's token, so no request this module makes
carries that token.

Standard library only, besides this skill's own modules.
"""

import datetime
import json
import re
from dataclasses import dataclass, field
from typing import Any, Literal, cast

import github
from service import host, state
from service.protocol import Surface
from service.threads import Msg, mentions

# -- GitHub ---------------------------------------------------------------------------------


@dataclass(frozen=True)
class GhAnswer:
    """One GitHub API answer: status, ETag, body, and the rate limit's reset
    (ISO 8601) when GitHub refused for it."""

    status: int
    etag: str | None
    body: Any
    reset: str | None = None


_STATUS = re.compile(r"HTTP/[0-9.]+ ([0-9]{3})")


def gh_get(path: str, etag: str | None = None) -> GhAnswer:
    """GET path with the person's gh login, sending etag as If-None-Match."""
    args = ["api", "-i", path]
    if etag:
        args += ["-H", f"If-None-Match: {etag}"]
    code, out, err = github.run_gh(args)
    head, _, body = out.replace("\r\n", "\n").partition("\n\n")
    m = _STATUS.match(head)
    if m is None:
        return GhAnswer(0 if code else 200, None, None)
    status = int(m.group(1))
    headers = {k.strip().lower(): v.strip() for k, _, v in
               (line.partition(":") for line in head.split("\n")[1:]) if k}
    reset = None
    if status in (403, 429) and (headers.get("x-ratelimit-remaining") == "0" or "rate limit" in (body + err).lower()):
        epoch = headers.get("x-ratelimit-reset")
        if epoch and epoch.isdigit():
            reset = state.iso(datetime.datetime.fromtimestamp(int(epoch), datetime.timezone.utc))
        else:
            reset = state.iso(state.now() + datetime.timedelta(minutes=1))
    try:
        parsed: Any = json.loads(body) if body.strip() else None
    except ValueError:
        parsed = None
    return GhAnswer(status, headers.get("etag"), parsed, reset)


def _gh_msg(obj: dict[str, Any], kind: Literal["description", "comment", "review", "review-comment"],
            reply_to: str | None = None) -> Msg:
    user = cast(dict[str, Any], obj.get("user") or {})
    login = str(user.get("login", ""))
    bot = user.get("type") == "Bot" and login.endswith("[bot]")
    text = str(obj.get("body") or "")
    return {"surface": "github", "id": "desc" if kind == "description" else str(obj.get("id")),
            "url": str(obj.get("html_url", "")), "author": login, "name": login, "bot": bot,
            "crosspost": False, "text": text,
            "at": str(obj.get("submitted_at") or obj.get("created_at") or ""),
            "reply_to": reply_to, "mentions": mentions(text, "github"), "kind": kind}


@dataclass
class Item:
    """A GitHub issue or pull request, or a Linear issue, read whole: its
    messages, its URL, and the people it is assigned to or requests a
    review from, with when each request or assignment was last made."""

    key: str
    url: str
    msgs: list[Msg]
    assignees: list[str] = field(default_factory=lambda: [])
    requested: list[str] = field(default_factory=lambda: [])
    request_at: dict[str, str] = field(default_factory=lambda: {})
    repository: str | None = None
    number: int | None = None
    issue_id: str | None = None  # a Linear issue's id, kept when it moves to another team


def _list(answer: GhAnswer) -> list[dict[str, Any]]:
    body = answer.body
    return [cast(dict[str, Any], x) for x in cast(list[Any], body) if isinstance(x, dict)] if isinstance(body, list) else []


def gh_pages(path: str) -> list[dict[str, Any]] | GhAnswer:
    """Every item of a GitHub list, read 100 items to a page, or the failed
    answer."""
    out: list[dict[str, Any]] = []
    page = 1
    while True:
        answer = gh_get(path if page == 1 else f"{path}&page={page}")
        body: Any = answer.body
        if answer.status != 200 or not isinstance(body, list):
            return answer
        out += _list(answer)
        if len(cast(list[Any], body)) < 100:
            return out
        page += 1


def github_item(repository: str, number: int) -> Item | GhAnswer:
    """An issue or pull request read whole, or the failed answer."""
    issue = gh_get(f"repos/{repository}/issues/{number}")
    raw: Any = issue.body
    if issue.status != 200 or not isinstance(raw, dict):
        return issue
    body = cast(dict[str, Any], raw)
    msgs: list[Msg] = [_gh_msg(body, "description")]
    comments = gh_pages(f"repos/{repository}/issues/{number}/comments?per_page=100")
    if isinstance(comments, GhAnswer):
        return comments
    msgs += [_gh_msg(c, "comment") for c in comments]
    requested: list[str] = []
    if body.get("pull_request"):
        reviews = gh_pages(f"repos/{repository}/pulls/{number}/reviews?per_page=100")
        if isinstance(reviews, GhAnswer):
            return reviews
        review_comments = gh_pages(f"repos/{repository}/pulls/{number}/comments?per_page=100")
        if isinstance(review_comments, GhAnswer):
            return review_comments
        pull = gh_get(f"repos/{repository}/pulls/{number}")
        if pull.status != 200:
            return pull
        msgs += [_gh_msg(r, "review") for r in reviews if r.get("body")]
        for c in review_comments:
            root = c.get("in_reply_to_id")
            msgs.append(_gh_msg(c, "review-comment", str(root) if root else None))
        requested = [str(cast(dict[str, Any], u).get("login")) for u in
                     cast(list[Any], cast(dict[str, Any], pull.body or {}).get("requested_reviewers") or [])]
    assignees = [str(cast(dict[str, Any], u).get("login")) for u in cast(list[Any], body.get("assignees") or [])]
    request_at: dict[str, str] = {}
    events = gh_pages(f"repos/{repository}/issues/{number}/events?per_page=100")
    if isinstance(events, GhAnswer):
        return events
    for e in events:
        if e.get("event") in ("review_requested", "assigned"):
            who = cast(dict[str, Any], e.get("requested_reviewer") or e.get("assignee") or {}).get("login")
            if isinstance(who, str):
                request_at[who.lower()] = str(e.get("created_at", ""))
    return Item(f"github:{repository}#{number}", str(body.get("html_url", "")), msgs, assignees, requested,
                request_at, repository, number)


# -- Linear ---------------------------------------------------------------------------------

_LINEAR_COMMENT = "id body bodyData createdAt url user { id name app } botActor { id name } parent { id }"
# Linear refuses a query of over 10,000 points, counting a connection's
# fields once for each item its page may hold, whatever it returns, and allows
# 2,000,000 points an hour. By its published formula, a page of 50 issues, each
# with 10 comments, is under 5,000 points, a page of 100 comments under 800,
# and a page of either list below under 350.
_LINEAR_PAGE = "pageInfo { hasNextPage endCursor }"
_LINEAR_LIST = 50  # the lists' page size, and how many issues one query reads
_LINEAR_CHANGED = """query($team: String!, $since: DateTimeOrDuration!, $after: String) {
  issues(first: 50, after: $after, orderBy: updatedAt,
         filter: {team: {key: {eq: $team}}, updatedAt: {gte: $since}}) { """ + _LINEAR_PAGE + """
    nodes { id identifier updatedAt } } }"""
# A comment on the issue's description has no issue of its own.
_LINEAR_WRITTEN = """query($team: String!, $since: DateTimeOrDuration!, $after: String) {
  comments(first: 50, after: $after, orderBy: updatedAt,
           filter: {updatedAt: {gte: $since}, or: [{issue: {team: {key: {eq: $team}}}},
                    {documentContent: {issue: {team: {key: {eq: $team}}}}}]}) { """ + _LINEAR_PAGE + """
    nodes { id updatedAt issue { id identifier } documentContent { issue { id identifier } } } } }"""
_LINEAR_ISSUES = """query($ids: [ID!], $team: String!, $size: Int!) {
  issues(first: $size, filter: {id: {in: $ids}, team: {key: {eq: $team}}}) {
    nodes { id identifier url description createdAt
      creator { id name app } assignee { id }
      comments(first: 10) { """ + _LINEAR_PAGE + " nodes { " + _LINEAR_COMMENT + """ } } } } }"""
_LINEAR_COMMENTS = ("query($id: String!, $after: String) { issue(id: $id) { comments(first: 100, after: $after) { "
                    + _LINEAR_PAGE + " nodes { " + _LINEAR_COMMENT + " } } } }")
_LINEAR_THREAD = _LINEAR_COMMENTS.replace("issue(id: $id) { ", "issue(id: $id) { team { key } ", 1)

_LINEAR_SLUG = re.compile(r"(https://linear\.app/[^/]+/issue/[A-Z][A-Z0-9]*-[0-9]+)(?:/[^#?]*)?((?:#comment-[0-9a-f]{8})?)")


def linear_url(url: str) -> str:
    """A Linear URL with no title slug and a comment's id cut to its first
    8 characters (answer-service spec: *Where an asked_in may be written*)."""
    m = _LINEAR_SLUG.match(url)
    return m.group(1) + m.group(2) if m else url


def linear_mentions(body_data: Any) -> list[str]:
    """The user ids that a Linear comment's `bodyData` (an object or its JSON
    string) mentions, in order of first mention and each once (answer-service
    spec: *A Linear mention is a user mention node outside a blockquote*).
    A user mention node is a node with a string `attrs.id` whose type holds
    both "mention" and "user", ignoring case, such as
    `suggestion_userMentions`, the type measured in real comments (tasks
    0.16 and 0.47 in the inquisitor change's tasks.md). Nothing inside a
    node of type `blockquote` counts. Linear puts a run of `>` lines in a
    blockquote node, and the inquisitor's post hook skips `>` lines when it
    reads a post's mentions. Linear and the hook differ in two places: on
    an unquoted line right after a `>` line, which Linear carries into the
    blockquote, and in a code span, where Linear makes no mention node. In
    both, this function finds no mention, while the hook counts one. The
    spec accepts both differences (answer-service spec: *A mention is read
    one way by the post hook and the answer service*): an extra mention
    costs only a post the hook blocks, while a missed one lets a tag
    through. This function follows Linear, which decides whom a comment
    notifies."""
    out: list[str] = []
    for uid, _ in _linear_mention_nodes(body_data):
        if uid not in out:
            out.append(uid)
    return out


def linear_labels(body_data: Any) -> dict[str, str]:
    """The user id each display name stands for in the mentions
    linear_mentions counts, keyed by the display name in lower case. A
    mention node's
    `attrs.label` is the display name, whether the mention was sent as
    `@<name>` or as the user's profile link (task 0.47 in the inquisitor
    change's tasks.md); a node with no string label is left out."""
    return {label.lower(): uid for uid, label in _linear_mention_nodes(body_data) if label is not None}


def _linear_mention_nodes(body_data: Any) -> list[tuple[str, str | None]]:
    """Each user mention node outside a blockquote in a Linear `bodyData`,
    an object or its JSON string, in order: its `attrs.id` and its
    `attrs.label` when that is a string."""
    out: list[tuple[str, str | None]] = []

    def walk(node: Any) -> None:
        if isinstance(node, dict):
            n = cast(dict[str, Any], node)
            kind = str(n.get("type", ""))
            if kind.lower() == "blockquote":
                return
            attrs = cast(dict[str, Any], n.get("attrs") or {})
            if "mention" in kind.lower() and "user" in kind.lower() and isinstance(attrs.get("id"), str):
                label = attrs.get("label")
                out.append((attrs["id"], label if isinstance(label, str) else None))
            for v in n.values():
                walk(v)
        elif isinstance(node, list):
            for v in cast(list[Any], node):
                walk(v)
    data: Any = body_data
    if isinstance(data, str):
        try:
            data = json.loads(data)
        except ValueError:
            data = None
    walk(data)
    return out


def _linear_comment(com: dict[str, Any]) -> Msg:
    """A Linear comment, read with the fields _LINEAR_COMMENT names, as a
    Msg. The poll and read_thread, which reads a thread again, both build
    it here, so they route a comment alike."""
    user = cast(dict[str, Any], com.get("user") or com.get("botActor") or {})
    parent = cast(dict[str, Any], com.get("parent") or {}).get("id")
    return {"surface": "linear", "id": str(com.get("id")), "url": linear_url(str(com.get("url", ""))),
            "author": str(user.get("id", "")), "name": str(user.get("name", "")),
            "bot": user.get("app") is True or com.get("botActor") is not None, "crosspost": False,
            "text": str(com.get("body") or ""), "at": str(com.get("createdAt", "")),
            "reply_to": str(parent) if parent else None, "mentions": linear_mentions(com.get("bodyData")),
            "kind": "comment", "labels": linear_labels(com.get("bodyData"))}


_LINEAR_MEMBER = ("query($team: String!, $user: ID!) { teams(first: 1, filter: {key: {eq: $team}}) "
                  "{ nodes { members(first: 1, filter: {id: {eq: $user}}) { nodes { id } } } } }")


def linear_member(relay: str | None, team: str, user: str) -> bool | str:
    """Whether the Linear user is a member of the team, as the relay reads
    it, or why that could not be read (answer-service spec: *A Linear team
    is read and posted in only while the person is its member*)."""
    data, why = host.linear(_LINEAR_MEMBER, {"team": team, "user": user}, relay)
    if data is None:
        return why
    nodes = cast(list[Any], cast(dict[str, Any], data.get("teams") or {}).get("nodes") or [])
    if not nodes:
        return f"the Linear relay sees no team {team}"
    members = cast(list[Any], cast(dict[str, Any], cast(dict[str, Any], nodes[0]).get("members") or {}).get("nodes") or [])
    return any(cast(dict[str, Any], m).get("id") == user for m in members)


def linear_pages(query: str, variables: dict[str, Any], path: tuple[str, ...], relay: str | None,
                 first: Any = None) -> list[dict[str, Any]] | str:
    """Every node of a Linear connection, page after page, or why a page
    could not be read. query takes the previous page's end cursor as `$after`,
    and path leads from a page's data to the connection. first: the
    connection's first page, when a query has read it already."""
    nodes: list[dict[str, Any]] = []
    after: str | None = None
    used: set[str] = set()
    conn: Any = first
    while True:
        if conn is None:
            data, why = host.linear(query, {**variables, "after": after}, relay)
            if data is None:
                return why
            conn = cast(Any, data)
            for key in path:
                conn = cast(dict[str, Any], conn).get(key) if isinstance(conn, dict) else None
        if not isinstance(conn, dict) or not isinstance(cast(dict[str, Any], conn).get("nodes"), list):
            return f"Linear sent no {path[-1]}"
        page = cast(dict[str, Any], conn)
        nodes += [cast(dict[str, Any], n) for n in page["nodes"]]
        info = cast(dict[str, Any], page.get("pageInfo") or {})
        if info.get("hasNextPage") is not True:
            return nodes
        after = info.get("endCursor")
        # A page with no new cursor would be read for ever.
        if not isinstance(after, str) or after in used:
            return f"Linear gave no next page of {path[-1]}"
        used.add(after)
        conn = None


@dataclass
class LinearChanges:
    """What a Linear team's poll found changed. ids: the changed issues'
    identifiers, such as ENG-12, by id. positions: those of its issues and
    comments. The next poll's lists start LINEAR_OVERLAP before them. seen:
    the update time of each issue and comment this poll listed that the next
    poll's lists may repeat, by id."""

    ids: dict[str, str]
    positions: tuple[str, str]
    seen: dict[str, str]


# How far before its position a list starts, in case Linear shows a write
# later than the update time it gives it (the inquisitor change's task 0.50).
LINEAR_OVERLAP = datetime.timedelta(seconds=60)


def _before(at: str) -> str:
    t = state.parse_iso(at)
    return state.iso(t - LINEAR_OVERLAP) if t is not None else at


def linear_changes(team: str, since: tuple[str, str], seen: dict[str, str],
                   relay: str | None) -> LinearChanges | str:
    """The issues of a Linear team that changed, or had a comment written or
    edited, since LINEAR_OVERLAP before its two positions, leaving out what
    `seen` holds unchanged; or why a page could not be read."""
    ids: dict[str, str] = {}
    found: dict[str, str] = {}
    positions: list[str] = []
    for query, name, start in ((_LINEAR_CHANGED, "issues", since[0]), (_LINEAR_WRITTEN, "comments", since[1])):
        nodes = linear_pages(query, {"team": team, "since": _before(start)}, (name,), relay)
        if isinstance(nodes, str):
            return nodes
        position = start
        for n, node in enumerate(nodes):
            at = node.get("updatedAt")
            stamp = state.parse_iso(at) if isinstance(at, str) else None
            if not isinstance(at, str) or stamp is None:
                return "Linear sent no update time"
            # Only the first page. An issue listed there may change before a
            # later page is read, and that page may hold a still newer change,
            # whose time as the position would skip the first one.
            if n < _LINEAR_LIST and stamp > (state.parse_iso(position) or stamp):
                position = at
            holder = cast(dict[str, Any], node.get("documentContent") or {})
            issue: Any = node if name == "issues" else node.get("issue") or holder.get("issue")
            if not isinstance(issue, dict):
                continue
            key = str(node.get("id"))
            found[key] = at
            if seen.get(key) != at:
                i = cast(dict[str, Any], issue)
                ids[str(i.get("id"))] = str(i.get("identifier"))
        positions.append(position)
    ends = [state.parse_iso(_before(p)) for p in positions]
    floor = min(e for e in ends if e is not None) if all(ends) else None
    kept = {k: at for k, at in found.items() if floor is None or (state.parse_iso(at) or floor) >= floor}
    return LinearChanges(ids, (positions[0], positions[1]), kept)


def _linear_item(issue: dict[str, Any], relay: str | None) -> Item | str:
    """A Linear issue as an Item, with its comments past the first page, or
    why one of their pages could not be read."""
    creator = cast(dict[str, Any], issue.get("creator") or {})
    url = linear_url(str(issue.get("url", "")))
    desc = str(issue.get("description") or "")
    msgs: list[Msg] = [{"surface": "linear", "id": "desc", "url": url, "author": str(creator.get("id", "")),
                        "name": str(creator.get("name", "")), "bot": creator.get("app") is True,
                        "crosspost": False, "text": desc, "at": str(issue.get("createdAt", "")),
                        "reply_to": None, "mentions": [], "kind": "description"}]
    comments = linear_pages(_LINEAR_COMMENTS, {"id": str(issue.get("id"))}, ("issue", "comments"), relay,
                            issue.get("comments") or {})
    if isinstance(comments, str):
        return comments
    msgs += [_linear_comment(c) for c in comments]
    assignee = cast(dict[str, Any], issue.get("assignee") or {}).get("id")
    return Item(f"linear:{issue.get('identifier')}", url, msgs, [str(assignee)] if assignee else [],
                issue_id=str(issue.get("id")))


def _linear_down(why: str, relay: str | None) -> bool:
    """Whether a failed read of one issue is Linear's doing and not that
    issue's: its rate limit, or a request that names no issue fails too."""
    return ("Linear answered 429" in why or "rate limit" in why.lower()
            or host.linear("query { viewer { id } }", {}, relay)[0] is None)


def linear_items(ids: list[str], team: str, relay: str | None) -> tuple[list[Item], dict[str, str]] | str:
    """The Linear issues with these ids, read whole as the relay, and by id why
    each of the others failed; or why Linear itself
    could not be read. An issue Linear no longer gives for the team, as one
    moved to another team, is in neither."""
    items: list[Item] = []
    failed: dict[str, str] = {}
    chunks = [ids[n:n + _LINEAR_LIST] for n in range(0, len(ids), _LINEAR_LIST)]
    while chunks:
        chunk = chunks.pop(0)
        data, why = host.linear(_LINEAR_ISSUES, {"ids": chunk, "team": team, "size": len(chunk)}, relay)
        nodes = cast(dict[str, Any], data.get("issues") or {}).get("nodes") if data is not None else None
        if not isinstance(nodes, list):
            why = why or "Linear sent no issues"
            if _linear_down(why, relay):
                return why
            # One of several issues may be at fault, so each is read alone.
            if len(chunk) == 1:
                failed[chunk[0]] = why
            else:
                chunks = [[i] for i in chunk] + chunks
            continue
        for node in cast(list[Any], nodes):
            issue = cast(dict[str, Any], node)
            item = _linear_item(issue, relay)
            if isinstance(item, Item):
                items.append(item)
            elif _linear_down(item, relay):
                return item
            else:
                failed[str(issue.get("id"))] = item
    return items, failed


# -- Discord --------------------------------------------------------------------------------

def _discord_msg(m: dict[str, Any], channel: str) -> Msg:
    text = str(m.get("content", ""))
    mid = str(m.get("messageId", ""))
    url = str(m.get("url") or f"discord:{channel}/{mid}")
    msg: Msg = {"surface": "discord", "id": mid, "url": url, "author": str(m.get("authorId", "")),
            "name": str(m.get("author", "")), "bot": m.get("bot") is True,
            "crosspost": m.get("crosspost") is True, "text": text, "at": str(m.get("timestamp", "")),
            "reply_to": str(m["replyTo"]) if m.get("replyTo") else None,
            "mentions": mentions(text, "discord"), "kind": "message"}
    if m.get("threadId"):
        msg["thread"] = str(m["threadId"])
    msg["place"] = channel
    return msg


class Page(list[Msg]):
    """A page of a Discord channel's or thread's messages, oldest first.
    older: the id to pass discord_page for the next older page, or None when
    there is none. newest: the newest item's id. Both count the items
    discord-bot leaves out, such as a "joined" notice."""

    older: str | None = None
    newest: str | None = None


def older(msgs: list[Msg]) -> str | None:
    """The id to pass discord_page for the next older page, or None when there
    is none, or the messages are not a Discord page."""
    return msgs.older if isinstance(msgs, Page) else None


def newest(msgs: list[Msg]) -> str | None:
    """The newest item's id on a Discord page, or None when it has none or
    the messages are not a Discord page."""
    return msgs.newest if isinstance(msgs, Page) else None


def discord_read(relay: str, channel: str, thread: str | None = None) -> Page | str:
    """A Discord channel's or thread's latest messages, read by the relay,
    or why they could not be read."""
    return _discord_page(relay, channel, thread, [])


# How Discord refuses a thread the relay cannot use: archived or locked, or
# deleted (Discord's messages for errors 50083, 160005 and 10003).
CANNOT_USE_THREAD = ("archived thread", "thread is archived", "thread is locked", "unknown channel")


def no_thread(why: str) -> bool:
    """Whether a read of or post in a Discord thread failed because the relay
    cannot use that thread (no access, archived, locked or deleted), not for
    a passing reason."""
    return (_refusal(why) == "permission" or any(s in why.lower() for s in CANNOT_USE_THREAD)
            or re.fullmatch(r"thread \d+ not found", why) is not None)


def thread_gone(thread: str, why: str) -> bool:
    """Whether a read of a Discord thread failed because the thread is gone:
    discord-bot's exact error for a thread it cannot find (a `--thread`
    read), or Discord's own for an id it does not know (a `--channel` read)."""
    return why in (f"thread {thread} not found", "Unknown Channel")


def discord_page(relay: str, channel: str, thread: str | None, before: str) -> Page | str:
    """The page of a Discord channel's or thread's messages older than the
    message whose id is `before`, or why it could not be read."""
    return _discord_page(relay, channel, thread, ["--before", before])


def _discord_page(relay: str, channel: str, thread: str | None, extra: list[str]) -> Page | str:
    args = ["--identity", relay, "read", "--limit", "100", *extra]
    args += ["--thread", thread] if thread else ["--channel", channel]
    result, why = host.skill_json("discord-bot", "discord_bot.py", args)
    if result is None:
        return why
    page = Page(sorted((_discord_msg(cast(dict[str, Any], m), thread or channel)
                        for m in cast(list[Any], result.get("messages") or [])),
                       key=lambda m: (m["at"], m["id"])))
    page.older = str(result["nextBefore"]) if result.get("nextBefore") else None
    page.newest = str(result["newest"]) if result.get("newest") else None
    return page


def discord_threads(relay: str, channel: str) -> list[str] | str:
    """The ids of a channel's active threads, those Discord has not archived,
    or why they could not be listed."""
    result, why = host.skill_json("discord-bot", "discord_bot.py",
                                  ["--identity", relay, "threads", "--channel", channel])
    if result is None:
        return why
    return [str(cast(dict[str, Any], t)["threadId"]) for t in cast(list[Any], result.get("threads") or [])]


# -- relay posts ------------------------------------------------------------------------------


@dataclass(frozen=True)
class Sent:
    """A relay post's outcome. ok: it went out (or was changed or deleted).
    refusal: "permission" when the surface refused for lack of permission,
    "text" when for the text or for a reason the service cannot place,
    "failed" when the command failed before the surface answered."""

    ok: bool
    id: str | None = None
    url: str | None = None
    at: str | None = None
    why: str = ""
    refusal: Literal["permission", "text", "failed"] | None = None
    warnings: tuple[str, ...] = ()


def _refusal(why: str) -> Literal["permission", "text", "failed"]:
    low = why.lower()
    if any(s in low for s in ("403", "permission", "missing access", "not accessible", "50013", "50001")):
        return "permission"
    if any(s in low for s in ("could not", "timed out", "connection", "exited", "cannot start")):
        return "failed"
    return "text"


def relay_api(relay: str, method: str, path: str, text: str | None = None) -> tuple[Any, str]:
    """Make a GitHub request as the relay; return its JSON response, or None
    and why. It goes through github-app's `api` command, so the token never
    reaches this service, and github-app sends the text as given, with no
    check of its own (answer-service spec: *A relay post is posted by a host
    command, unvetted*). A post's or an edit's text goes as the body field,
    on standard input."""
    args = ["--identity", relay, "api", "-X", method, path]
    if text is not None:
        args += ["-F", "body=@-"]
    done = host.skill("github-app", "github_app.py", args, text)
    if done.code != 0:
        return None, (done.err.strip() or done.out.strip() or f"github-app exited {done.code}")
    try:
        return (json.loads(done.out) if done.out.strip() else {}), ""
    except ValueError:
        return None, "github-app's answer was not JSON"


# Linear's GraphQL error codes and types saying the relay's token may not
# make the request.
_LINEAR_DENIED = {"forbidden", "authentication_error", "authentication error", "unauthorized"}


def _linear_refusal(answer: dict[str, Any]) -> Literal["permission", "text", "failed"]:
    """The refusal kind of linear-app's failed command, from what it passes
    on: Linear's HTTP `status`, its `errors`, and `tokenRequest` when the
    failed request was linear-app's for a new token. "failed" when no status
    came back; "permission" on 401, 403 or a
    denied error code; "text" for any other status. A token request carries
    no text, so it is "permission" on any 4xx but 408 and 429, which say try
    again later, and otherwise "failed"."""
    status = answer.get("status")
    if not isinstance(status, int):
        return "failed"
    if answer.get("tokenRequest") is True:
        return "permission" if 400 <= status < 500 and status not in (408, 429) else "failed"
    if status in (401, 403):
        return "permission"
    for error in cast(list[Any], answer.get("errors") if isinstance(answer.get("errors"), list) else []):
        ext = cast(dict[str, Any], error).get("extensions") if isinstance(error, dict) else None
        if isinstance(ext, dict) and any(str(cast(dict[str, Any], ext).get(k, "")).lower() in _LINEAR_DENIED
                                         for k in ("code", "type")):
            return "permission"
    return "text"


def _linear_app(relay: str, args: list[str], text: str | None) -> Sent | dict[str, Any]:
    """Run linear-app as the relay, text in a private file named by
    --body-file and deleted once the command returns: its JSON result when
    it says ok, else the failed Sent."""
    file = state.private_input(text) if text is not None else None
    try:
        done = host.skill("linear-app", "linear_app.py",
                          ["--identity", relay, *args, *(["--body-file", str(file)] if file else [])])
    finally:
        if file is not None:
            file.unlink(missing_ok=True)
    try:
        value: Any = json.loads(done.out) if done.out.strip() else None
    except ValueError:
        value = None
    if not isinstance(value, dict):
        return Sent(False, why=done.err.strip() or f"linear-app exited {done.code}", refusal="failed")
    answer = cast(dict[str, Any], value)
    if answer.get("ok") is True:
        return answer
    error = answer.get("error")
    return Sent(False, why=str(error) if error else f"linear-app exited {done.code}",
                refusal=_linear_refusal(answer))


def post(relay: str, thread: state.Thread, text: str) -> Sent:
    """Post text in a thread as the relay."""
    surface = thread.get("surface")
    if surface == "github":
        repo, number = thread.get("repository"), thread.get("number")
        root = thread.get("review_root")
        path = (f"repos/{repo}/pulls/{number}/comments/{root}/replies" if root
                else f"repos/{repo}/issues/{number}/comments")
        result, why = relay_api(relay, "POST", path, text)
        if result is None:
            return Sent(False, why=why, refusal=_refusal(why))
        r = cast(dict[str, Any], result)
        return Sent(True, str(r.get("id")), str(r.get("html_url", "")), str(r.get("created_at", "")))
    if surface == "discord":
        file = state.private_input(text)
        try:
            args = ["--identity", relay, "post", "--channel", thread.get("channel", ""),
                    "--message-file", str(file)]
            # A message's own thread holds no copy of it to reply to.
            reply = None if thread.get("starter_channel") else thread.get("message")
            if reply:
                args += ["--reply-to", reply]
            result, why = host.skill_json("discord-bot", "discord_bot.py", args)
        finally:
            file.unlink(missing_ok=True)
        if result is None:
            return Sent(False, why=why, refusal=_refusal(why))
        return Sent(True, str(result.get("messageId")), str(result.get("url", "")), state.iso(state.now()),
                    warnings=tuple(str(w) for w in cast(list[Any], result.get("warnings") or [])))
    args = ["post", "--issue", thread.get("issue_id") or thread.get("issue", "")]
    if thread.get("parent"):
        args += ["--parent", thread.get("parent", "")]
    result = _linear_app(relay, args, text)
    if isinstance(result, Sent):
        return result
    return Sent(True, str(result.get("id")), linear_url(str(result.get("url", ""))), state.iso(state.now()))


def edit(relay: str, thread: state.Thread, post_id: str, text: str) -> Sent:
    surface = thread.get("surface")
    if surface == "github":
        kind = "pulls" if thread.get("review_root") else "issues"
        result, why = relay_api(relay, "PATCH", f"repos/{thread.get('repository')}/{kind}/comments/{post_id}",
                                text)
        if result is None:
            return Sent(False, why=why, refusal=_refusal(why))
        return Sent(True, post_id, str(cast(dict[str, Any], result).get("html_url", "")))
    if surface == "discord":
        file = state.private_input(text)
        try:
            result, why = host.skill_json("discord-bot", "discord_bot.py",
                                          ["--identity", relay, "edit", "--channel", thread.get("channel", ""),
                                           "--message-id", post_id, "--message-file", str(file)])
        finally:
            file.unlink(missing_ok=True)
        if result is None:
            return Sent(False, why=why, refusal=_refusal(why))
        return Sent(True, post_id, warnings=tuple(str(w) for w in cast(list[Any], result.get("warnings") or [])))
    result = _linear_app(relay, ["edit", "--comment", post_id], text)
    if isinstance(result, Sent):
        return result
    return Sent(True, post_id, linear_url(str(result.get("url", ""))))


def delete(relay: str, thread: state.Thread, post_id: str) -> Sent:
    surface = thread.get("surface")
    if surface == "github":
        kind = "pulls" if thread.get("review_root") else "issues"
        result, why = relay_api(relay, "DELETE", f"repos/{thread.get('repository')}/{kind}/comments/{post_id}")
        return Sent(result is not None, post_id, why=why)
    if surface == "discord":
        result, why = host.skill_json("discord-bot", "discord_bot.py",
                                      ["--identity", relay, "delete", "--channel", thread.get("channel", ""),
                                       "--message-id", post_id])
        return Sent(result is not None, post_id, why=why)
    result = _linear_app(relay, ["delete", "--comment", post_id], None)
    return result if isinstance(result, Sent) else Sent(True, post_id)


class IssueThread(list[Msg]):
    """A Linear issue's comments. team: the key of the team the issue is in,
    or None when Linear did not give it."""

    team: str | None = None


def read_thread(thread: state.Thread, relay: str | None) -> list[Msg] | str:
    """A thread's messages read again, before a post or a question's
    showing, or why they could not be read."""
    surface: Surface | None = thread.get("surface")
    if surface == "github":
        item = github_item(thread.get("repository", ""), thread.get("number", 0))
        return item.msgs if isinstance(item, Item) else f"GitHub answered {item.status}"
    if surface == "discord":
        if relay is None:
            return "no Discord relay is configured"
        return discord_read(relay, thread.get("channel", ""))
    issue = {"id": thread.get("issue_id") or thread.get("issue", "")}
    data, why = host.linear(_LINEAR_THREAD, {**issue, "after": None}, relay)
    if data is None:
        return why
    first = cast(dict[str, Any], data.get("issue") or {})
    comments = linear_pages(_LINEAR_COMMENTS, issue, ("issue", "comments"), relay, first.get("comments") or {})
    if isinstance(comments, str):
        return comments
    out = IssueThread(_linear_comment(c) for c in comments)
    key = cast(dict[str, Any], first.get("team") or {}).get("key")
    out.team = key if isinstance(key, str) else None
    return out
