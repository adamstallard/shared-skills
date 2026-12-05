"""Reading one thread: which of its messages ask the person something, and
what the relay posts in it say about each question.

Pure functions over a thread's messages as the surfaces' readers give them
(service/surfaces.py); nothing here reads a surface or the state folder.

Standard library only.
"""

import datetime
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from typing import Literal, NotRequired, TypedDict

import qtext
from qtext import (FoundQuestion, Question, Tag, find_questions, line_kind, question_hash, question_text,
                   read_regions, read_tag, reduce_markup)
from service.protocol import Surface

PREFIXES = ("User says: ", "User asks: ", "Recorded answer: ", "Inquisitor: ")
AUTOMATIC = ("Recorded answer: ", "Inquisitor: ")
# The relay post prefixes that answer or handle a question.
ANSWERING = ("User says: ", *AUTOMATIC)


def when(at: str) -> datetime.datetime:
    """A message's time, compared as a time rather than as text, since
    surfaces write fractions of a second and offsets differently."""
    try:
        return datetime.datetime.fromisoformat(at.replace("Z", "+00:00"))
    except ValueError:
        return datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)


def asks_answer(asked_at: str, replied_at: str, naming: Iterable[tuple[str, str]]) -> bool:
    """Whether the asker's reply to a `User asks: ` post is kept as a reply to
    the question that post was about, rather than judged as a new message.
    It is, unless a relay post answered or handled that question after
    asked_at, the time of the `User asks: ` post, and no later than
    replied_at, the time of the reply.
    naming: the prefix and time of each relay post that names the question."""
    return not any(prefix in ANSWERING and when(asked_at) < when(at) <= when(replied_at) for prefix, at in naming)
PERSON_REQUIRED = "Inquisitor: a person must decide this (required by "
CHOSEN_LINE = "The person chose this filter."
# The first line of every handback, an Igor's comment returning its item to
# a person. igor writes this line first in every handback and starts no other
# comment with it, so text an Igor quotes from its item can't make a handback
# (igor PR #216's *Every handoff comment starts with igor's handback marker*;
# igor calls a handback a handoff comment).
HANDBACK_MARKER = "<!-- igor:handback -->"


def is_handback_text(text: str) -> bool:
    """Whether text's first line is exactly igor's handback marker. A CR
    ends a line, as qtext.py's line splitting has it: a comment edited in
    GitHub's web page has CRLF."""
    return text.replace("\r\n", "\n").replace("\r", "\n").split("\n", 1)[0] == HANDBACK_MARKER


class Msg(TypedDict):
    """One message as a reader gives it. id: the message's id on its surface
    ("desc" for an issue's or pull request's description). author: a GitHub
    login (an App's ends `[bot]`), a Linear user id, or a Discord user id.
    name: the author's display name. reply_to: the id of the
    message it replies to: a Discord reply's target, a Linear comment's
    parent, or a GitHub review comment's `in_reply_to_id`; None when it
    replies to nothing, such as a review thread's first comment.
    mentions: whom it mentions, in order of first mention and each once
    (logins and teams on GitHub, user ids on Linear and Discord), read as
    the answer-service spec reads mentions. bot: posted by a bot account.
    labels: on a Linear comment, the user id each mention's display name
    stands for, keyed by the display name in lower case.
    crosspost: a Discord message flagged IS_CROSSPOST. kind: description,
    comment, review, review-comment or message. thread: the Discord thread a
    channel message started. place: the Discord channel or thread it was
    read in."""

    surface: Surface
    id: str
    url: str
    author: str
    name: str
    bot: bool
    crosspost: bool
    text: str
    at: str
    reply_to: str | None
    mentions: list[str]
    kind: Literal["description", "comment", "review", "review-comment", "message"]
    thread: NotRequired[str]
    place: NotRequired[str]
    labels: NotRequired[dict[str, str]]


@dataclass(frozen=True)
class Me:
    """The person running the service: who they are on each surface, and
    relays, which maps each surface to their relay identity's account there
    (a GitHub App's `<slug>[bot]` login, a Linear app user's id, a Discord
    bot's user id)."""

    login: str | None
    linear: str | None = None
    discord: str | None = None
    relays: dict[str, str] = field(default_factory=lambda: {})
    # The teams (`org/team`) or Discord roles (`&id`) the person is in, read
    # for a surface and, on Discord, a channel; None when they cannot be read.
    groups: Callable[[Surface, str | None], set[str] | None] = lambda surface, place: set()
    _groups: dict[tuple[Surface, str | None], set[str] | None] = field(default_factory=lambda: {})

    def person(self, surface: Surface) -> str | None:
        return {"github": self.login, "linear": self.linear, "discord": self.discord}[surface]

    def relay(self, surface: Surface) -> str | None:
        return self.relays.get(surface)

    def same(self, a: str | None, b: str | None) -> bool:
        return a is not None and b is not None and a.lower() == b.lower()

    def names_relay(self, name: str, surface: Surface) -> bool:
        """Whether a mention of name is one of the person's relay on surface:
        name is the relay's account there, or on GitHub is `<slug>` for the
        App `<slug>[bot]` (answer-service spec: *A bot's message to a relay
        reaches the relay's person*)."""
        relay = self.relay(surface)
        if self.same(name, relay):
            return True
        if surface == "github" and relay is not None and relay.lower().endswith("[bot]"):
            return self.same(name, relay[:-len("[bot]")])
        return False

    def named(self, name: str, surface: Surface, place: str | None = None, login: str | None = None) -> bool:
        """Whether a mention of name reaches the person. It does when name
        is the person's account on surface, or login when given, or their
        relay there. It also does when name is a GitHub team (`org/team`)
        or a Discord role (`&id`) and the person's groups hold it or cannot
        be read; the groups are read once per surface, and on Discord once
        per channel (answer-service spec: *A team or role mention reaches
        its members*)."""
        if self.same(name, login or self.person(surface)) or self.names_relay(name, surface):
            return True
        if not ("/" in name if surface == "github" else surface == "discord" and name.startswith("&")):
            return False
        key = (surface, place if surface == "discord" else None)
        if key not in self._groups:
            self._groups[key] = self.groups(*key)
        held = self._groups[key]
        return held is None or name.lower() in held


# -- mentions -------------------------------------------------------------------------

def mentions(text: str, surface: Surface) -> list[str]:
    """Whom a GitHub or Discord message mentions, in order, each once, as
    qtext.mentions reads them: logins and teams on GitHub, user ids and
    `&` role ids on Discord. On Discord a typed `@name` is not a mention,
    so only ids count."""
    out: list[str] = []
    for m in qtext.mentions(text, discord=surface == "discord"):
        if surface == "discord" and not m.name.removeprefix("&").isdigit():
            continue
        if m.name.lower() not in (o.lower() for o in out):
            out.append(m.name)
    return out


# -- relay posts ------------------------------------------------------------------------

_RE_LINE = re.compile(r"Re: (\S+)")
_NUMBER = re.compile(r"question ([1-9][0-9]{0,8}): ")


@dataclass(frozen=True)
class RelayPost:
    """A relay post read from a thread: its prefix, the question number it
    names, the URL its `Re: ` line names, and the message it was read
    from."""

    msg: Msg
    prefix: str
    number: int | None
    re_url: str | None


def is_relay(msg: Msg, me: Me) -> bool:
    """Whether one of the person's relay identities posted msg. A Discord
    bot is matched by its user id, since other accounts can take its name."""
    return me.same(msg["author"], me.relay(msg["surface"]))


def relay_post(msg: Msg, me: Me) -> RelayPost | None:
    """msg as one of the person's relay posts, or None (answer-service spec:
    *Relay posts start with a reserved prefix*)."""
    if not is_relay(msg, me):
        return None
    prefix = next((p for p in PREFIXES if msg["text"].startswith(p)), None)
    if prefix is None:
        return None
    rest = msg["text"][len(prefix):]
    number = _NUMBER.match(rest)
    lines = msg["text"].rstrip("\n").split("\n")
    re_url = None
    if len(lines) > 1:
        m = _RE_LINE.fullmatch(lines[-1].strip())
        re_url = m.group(1) if m else None
    return RelayPost(msg, prefix, int(number.group(1)) if number else None, re_url)


def automatic_text(text: str) -> str:
    """An automatic post's text without its `Re: ` line, its
    `question <n>: ` number and the chosen line, so repeats compare equal
    (answer-service spec: *No automatic post repeats one in its chain of
    replies*)."""
    lines = [line for line in text.rstrip("\n").split("\n")
             if not _RE_LINE.fullmatch(line.strip()) and line.strip() != CHOSEN_LINE]
    out = "\n".join(lines).strip()
    for p in AUTOMATIC:
        if out.startswith(p):
            out = p + _NUMBER.sub("", out[len(p):], count=1)
    return out


_COMMENT_KEY = re.compile(r"#(?:issuecomment-|discussion_r|pullrequestreview-|comment-)([0-9a-f]+)$")
_ITEM_KEY = re.compile(r"https://(?:github\.com/([^/]+/[^/]+)/(?:issues|pull)/([0-9]+)|"
                       r"linear\.app/[^/]+/issue/([A-Z][A-Z0-9]*-[0-9]+))")


def url_key(url: str) -> str:
    """A key two URLs of one message share, whichever of a pull request's
    `/issues/` and `/pull/` forms or title slug they use."""
    m = _ITEM_KEY.match(url)
    item = (m.group(1).lower() + "#" + m.group(2) if m.group(1) else m.group(3)) if m else url
    c = _COMMENT_KEY.search(url)
    return item + ("/" + c.group(1) if c else "")


# -- questions in a message -----------------------------------------------------------

@dataclass
class Asked:
    """One question a message asks. item: its number, or None for a message
    that is one question. hashes: the hashes a questions-branch file may
    hold this question under. tags: the mentions its tag lines hold. lines:
    the lines after it. deferred: it is listed under a deferral label, so
    the message does not ask it now."""

    msg: Msg
    item: int | None
    text: str
    hashes: set[str]
    tags: tuple[Tag, ...] = ()
    lines: tuple[str, ...] = ()
    deferred: bool = False


def _hash(q: FoundQuestion) -> str:
    return question_hash(question_text(q.question))


def _tags(lines: tuple[str, ...]) -> tuple[Tag, ...]:
    """The mentions a question's tag lines hold."""
    return tuple(tag for tag in map(read_tag, lines) if tag is not None)


def splits(msg: Msg) -> bool:
    """Whether a message's open-questions items are questions of their own:
    on GitHub whoever wrote it, since an agent may post there under its
    person's login, elsewhere a bot account's (answer-service spec: *Each
    item of an open-questions section is its own question*)."""
    return msg["surface"] == "github" or msg["bot"]


def by_agent(msg: Msg) -> bool:
    """Whether msg is an agent's, read by its regions: posted by a bot
    account, and neither a Discord crosspost nor a relayed question, one
    starting `User says: ` or `User asks: ` (answer-service spec: *A
    relayed question is a person's question*)."""
    return msg["bot"] and not msg["crosspost"] and not msg["text"].startswith(("User says: ", "User asks: "))


def asked(msg: Msg) -> list[Asked]:
    """The questions a message asks (answer-service spec: *The answer
    service reads an agent's post by its regions*). A Linear issue's
    description asks nothing (*A Linear issue's description asks nothing*).
    An agent's message asks
    only its open-questions items, read by qtext.read_regions, deferred ones
    numbered but marked, and with no item asks nothing. A person's message
    asks nothing when qtext.find_questions finds no question in it. When
    splits(msg) holds and the message has a section, it asks each item, deferred
    ones numbered but marked, then the sentences outside the section as
    one more question. Otherwise the whole message is one question."""
    if msg["surface"] == "linear" and msg["kind"] == "description":
        return []
    if by_agent(msg):
        return [Asked(msg, q.item, q.question.question, {_hash(q)}, _tags(q.lines), q.lines, q.deferred)
                for q in read_regions(msg["text"]).items]
    found = find_questions(msg["text"])
    if not found:
        return []
    items = [q for q in found if q.item is not None]
    loose = [q for q in found if q.item is None]
    if not items or not splits(msg):
        hashes = {_hash(q) for q in found}
        hashes.add(question_hash(question_text(Question(kind="text", question=msg["text"]))))
        lines = tuple(line for q in found for line in q.lines)
        return [Asked(msg, None, msg["text"], hashes, _tags(lines), lines)]
    out = [Asked(msg, q.item, q.question.question, {_hash(q)}, _tags(q.lines), q.lines, q.deferred)
           for q in items]
    if loose:
        number = max(q.item or 0 for q in items) + 1
        lines = tuple(line for q in loose for line in q.lines)
        out.append(Asked(msg, number, "\n".join(q.raw for q in loose), {_hash(q) for q in loose},
                         _tags(lines), lines))
    return out


def person_required(lines: tuple[str, ...]) -> bool:
    """Whether one of the lines after a question starts, markup reduced,
    with the person-required wording (answer-service spec: *A question with
    a person-required line gets no filter 2 to 4 reply*)."""
    return any(" ".join(reduce_markup(line).split()).startswith(PERSON_REQUIRED) for line in lines)


_CONCERNS = re.compile(r"Concerns: (lore )?(\S+)")


def concerns_lines(lines: tuple[str, ...]) -> list[tuple[str, bool]]:
    """The places concerns lines name, markup reduced: (place, is lore)."""
    out: list[tuple[str, bool]] = []
    for line in lines:
        m = _CONCERNS.fullmatch(" ".join(reduce_markup(line).split()))
        if m:
            out.append((m.group(2), bool(m.group(1))))
    return out


def related(lines: tuple[str, ...]) -> str | None:
    for line in lines:
        if line_kind(line) == "related":
            return line.strip().removeprefix("Related: ")
    return None


# -- whom a message reaches ---------------------------------------------------------------

Reach = Literal["me", "other", "writers", "assignee", "no one"]


def _tagged(tag: Tag, msg: Msg, me: Me) -> bool | None:
    """Whether a tag line in msg names the person, or None when it names
    no one on msg's surface (answer-service spec: *Each item of a bot's
    message reaches the person its tag line mentions*).

    - `@<name>` names the person when <name> is their GitHub login, on
      every surface. In a message on GitHub it also names them when <name>
      is a team of theirs. On Linear it also names them when <name> is the
      display name of their Linear account in a mention the comment holds.
    - A Discord user's or role's tag counts only on Discord, where it
      names the person by their Discord user id or a role they hold.
    - A Linear user's tag, `@` and a display name no GitHub login could be
      or a profile link, counts only on Linear, and only when the comment
      holds a mention by that display name; Linear makes such a mention
      only for a real user. It names the person when that mention is of
      their Linear account.

    On Linear the tag is read from the comment's `body`, which Linear gives
    back exactly as it was sent, `@<name>` or the profile link (task 0.47
    in the inquisitor change's tasks.md)."""
    surface = msg["surface"]
    place = msg.get("place")
    user = msg.get("labels", {}).get(tag.name.lower()) if surface == "linear" else None
    if tag.kind == "github":
        return me.named(tag.name, surface, place, me.login) or (user is not None and me.named(user, "linear"))
    if tag.kind in ("role", "discord"):
        return me.named(tag.name, "discord", place) if surface == "discord" else None
    return None if user is None else me.named(user, "linear")


def reaches(msg: Msg, me: Me, asked_q: Asked | None, replies_to_my_relay: bool, handback: bool) -> Reach:
    """Whom a message, or one question of it, reaches (answer-service spec:
    *Whom a message reaches is set by its mentions*, and the spec's
    requirements after that one). A mention of the person's relay counts
    as a mention of the person.

    - A message no agent posted (by_agent) reaches the person when any of
      its mentions names them, and otherwise someone else ("other").
    - An agent's item with tag lines reaches whom they name (_tagged).
      An item whose tags all name no one on its surface falls to the
      next rule.
    - An agent's item whose tags reach no one reaches the person when its
      message replies to their relay post. Failing that, when handback is
      true (an Igor's comment handing back an issue or pull request), it
      reaches the assignee; otherwise "writers": each subscriber with write access
      to the repository its question concerns, whom the caller works out
      once it has placed the question in a repository."""
    surface = msg["surface"]
    place = msg.get("place")
    if not by_agent(msg):
        return "me" if any(me.named(m, surface, place) for m in msg["mentions"]) else "other"
    tags = [hit for t in asked_q.tags if (hit := _tagged(t, msg, me)) is not None] if asked_q else []
    if tags:
        return "me" if any(tags) else "other"
    if replies_to_my_relay:
        return "me"
    if handback:
        return "assignee"
    return "writers"


# -- a thread's questions and their state ------------------------------------------------

Status = Literal["open", "answered", "handled", "waiting"]


@dataclass
class Found:
    """A question a thread asks the person. id: the core's key for it.
    replies_to: the relay post its message replies to. post: the latest
    relay post naming it; state: what that post makes it. replies: the
    messages after it the person is shown with it. chain: the automatic
    posts' texts earlier in its chain of replies."""

    id: str
    asked: Asked
    agent: bool
    relayed: bool
    handback: bool
    reach: Reach
    replies_to: RelayPost | None = None
    state: Status = "open"
    post: RelayPost | None = None
    replies: list[Msg] = field(default_factory=lambda: [])
    chain: list[str] = field(default_factory=lambda: [])
    passed: bool = False


def _replied(msgs: list[Msg], posts: dict[str, RelayPost], me: Me,
             asker_of: dict[str, str], in_thread: bool = False) -> dict[str, RelayPost]:
    """For each message replying to one of the person's relay posts, that
    post (answer-service spec: *A reply to a relay post is read per
    surface*): the latest relay post before it, in its own thread, about a
    question its author asked. On Discord a reply link wins; a message with
    no reply link is paired only when it is in a thread (in_thread). On
    Linear and in review threads, a message whose author asked none of the
    questions those posts are about takes the latest relay post before it
    there. On GitHub's flat comments, each post takes one message from
    its asker and one relayed `User says: ` post."""
    out: dict[str, RelayPost] = {}
    took: set[tuple[str, str]] = set()
    ordered = sorted(msgs, key=lambda m: (m["at"], m["id"]))
    for i, m in enumerate(ordered):
        if m["id"] in posts:
            continue
        if m["surface"] == "discord":
            linked = posts.get(m["reply_to"] or "")
            if linked is not None:
                out[m["id"]] = linked
                continue
            if m["reply_to"] is not None or not in_thread:
                continue
        earlier = [posts[e["id"]] for e in ordered[:i] if e["id"] in posts and _same_thread(e, m)]
        mine = [p for p in earlier if me.same(asker_of.get(p.msg["id"], ""), m["author"])]
        if m["surface"] == "github" and m["kind"] != "review-comment":
            if mine and (mine[-1].msg["id"], "asker") not in took:
                out[m["id"]] = mine[-1]
                took.add((mine[-1].msg["id"], "asker"))
                continue
            first = next((p for p in earlier if (p.msg["id"], "relay") not in took), None)
            if first is not None and m["bot"] and m["text"].startswith("User says: "):
                out[m["id"]] = first
                took.add((first.msg["id"], "relay"))
        elif mine:
            out[m["id"]] = mine[-1]
        elif earlier and m["surface"] != "discord":
            out[m["id"]] = earlier[-1]
    return out


def _same_thread(a: Msg, b: Msg) -> bool:
    """Whether two messages are in one conversation: one Discord channel or
    thread, one Linear comment thread or GitHub review thread, or a GitHub
    item's flat comments."""
    if a["surface"] == "discord":
        return a.get("place") == b.get("place")
    if a["surface"] == "github" and "review-comment" not in (a["kind"], b["kind"]):
        return True
    return (a["reply_to"] or a["id"]) == (b["reply_to"] or b["id"]) and a["kind"] == b["kind"]


def _names(post: RelayPost, found: "Found", item_url: str) -> bool:
    """Whether a relay post names a question: by its Re line; with none, on
    Discord by replying to it or sitting in the thread started on it, and in
    a review thread by replying to the thread's first comment when that is
    the question; and, for an item, by its number."""
    msg = found.asked.msg
    if post.re_url is not None:
        target = url_key(post.re_url)
        if target != url_key(msg["url"]) and not (msg["kind"] == "description" and target == url_key(item_url)):
            return False
    elif msg["surface"] == "discord":
        # A post in the thread started on a message cannot reply to it, so
        # with no reply it names that message by where it is.
        own = post.msg["reply_to"] is None and "thread" in msg and post.msg.get("place") == msg["thread"]
        if post.msg["reply_to"] != msg["id"] and not own:
            return False
    elif msg["kind"] == "review-comment":
        if post.msg["reply_to"] != msg["id"] or msg["reply_to"] is not None:
            return False
    else:
        return False
    if found.asked.item is None:
        return True
    return post.number == found.asked.item


def read_thread(key: str, msgs: list[Msg], me: Me, igor: set[str], assignee_is_me: bool,
                item_url: str, in_thread: bool = False, askers: dict[str, str] | None = None,
                elsewhere: list[Msg] | None = None, requests: list[tuple[str, str]] | None = None,
                closed: list[str] | None = None) -> list[Found]:
    """The questions a thread asks the person, each with its state from the
    latest relay post naming it (answer-service spec: *The thread is the
    durable record of an answer*). key: the thread's key, from which each
    question's id is made. igor: the
    logins of the Igors' accounts. in_thread:
    the messages were read in a Discord thread. askers: for relay posts
    whose question's message is not in msgs, the author of that question,
    by post id. elsewhere: relay posts read in the question's other
    places. They can answer a question, but no message in msgs counts as a
    reply to one. requests: the id and time of each review request
    or assignment that is a question of its own, asked by the description's
    author; they come first in the list returned. A relay post that names
    the item, and no numbered question, is about the description's question
    and every request made before the post. A question or request answered
    before the newest request made before the post is left out. closed:
    the time of each request whose question is closed. Such a question takes
    no reply, but its request can be that newest request."""
    posts: dict[str, RelayPost] = {}
    for m in msgs:
        p = relay_post(m, me)
        if p is not None:
            posts[m["id"]] = p
    by_url = {url_key(m["url"]): m for m in msgs}
    asker_of: dict[str, str] = {}
    for p in posts.values():
        target = by_url.get(url_key(p.re_url)) if p.re_url else None
        if target is None and p.msg["reply_to"] is not None:
            target = next((m for m in msgs if m["id"] == p.msg["reply_to"]), None)
        if target is None and p.re_url is not None and url_key(p.re_url) == url_key(item_url):
            target = next((m for m in msgs if m["kind"] == "description"), None)
        if target is None and p.re_url is None and p.msg["surface"] == "discord":
            # A post in the thread started on a message is about that message.
            target = next((m for m in msgs if "thread" in m and m["thread"] == p.msg.get("place")), None)
        if target is not None:
            asker_of[p.msg["id"]] = target["author"]
        elif askers and p.msg["id"] in askers:
            asker_of[p.msg["id"]] = askers[p.msg["id"]]
    others = [p for p in (relay_post(m, me) for m in elsewhere or []) if p is not None]
    replied = _replied(msgs, posts, me, asker_of, in_thread)
    handbacks = [m for m in msgs if m["bot"] and m["author"].lower() in igor and is_handback_text(m["text"])]
    newest = max(handbacks, key=lambda m: (m["at"], m["id"]))["id"] if handbacks else None

    out: list[Found] = []
    desc = next((m for m in msgs if m["kind"] == "description"), None)
    request_at = dict(requests or [])
    if desc is not None:
        out += [Found(fid, Asked(desc, None, desc["text"], set()), False, False, False, "me") for fid in request_at]

    def about_item(post: RelayPost) -> bool:
        return post.number is None and post.re_url is not None and url_key(post.re_url) == url_key(item_url)

    def may_name(post: RelayPost, f: Found) -> bool:
        if f.id in request_at:
            return about_item(post) and post.msg["at"] > request_at[f.id]
        return _names(post, f, item_url)

    def names(post: RelayPost, f: Found) -> bool:
        if not may_name(post, f):
            return False
        before = [at for at in [*request_at.values(), *(closed or [])] if at < post.msg["at"]]
        if not before or not about_item(post) or f.asked.msg["kind"] != "description":
            return True
        return not any(p.prefix in ANSWERING and p.msg["at"] < max(before) and may_name(p, f) for p in posts.values())

    for m in sorted(msgs, key=lambda m: (m["at"], m["id"])):
        if m["id"] in posts or is_relay(m, me) or me.same(m["author"], me.person(m["surface"])):
            continue
        replies_to = posts.get(replied[m["id"]].msg["id"]) if m["id"] in replied else None
        # The asker's reply to a `User asks: ` post goes with the question it asked about.
        about = [f for f in out if names(replies_to, f)] if (
            replies_to is not None and replies_to.prefix == "User asks: ") else []
        # A post about a request can be about several questions; any other is about one.
        if not any(f.id in request_at for f in about):
            about = about[:1]
        if replies_to is not None and about and me.same(m["author"], about[0].asked.msg["author"]):
            took = [f for f in about if asks_answer(replies_to.msg["at"], m["at"], [
                (p.prefix, p.msg["at"]) for p in [*posts.values(), *others] if names(p, f)])]
            for f in took:
                f.replies.append(m)
            # A handback that replies still asks its own questions. It is told
            # by its marker alone here, since relay.py passes no Igor accounts.
            if took and not (m["bot"] and is_handback_text(m["text"])):
                continue
        relayed = m["bot"] and m["text"].startswith(("User says: ", "User asks: "))
        agent = by_agent(m)
        handback = m["id"] in {h["id"] for h in handbacks}
        mentions_relay = any(me.names_relay(x, m["surface"]) for x in m["mentions"])
        for a in asked(m):
            if a.deferred:
                continue
            reach = reaches(m, me, a if agent else None, replies_to is not None, handback)
            if not agent and reach == "other" and (mentions_relay or replies_to is not None):
                reach = "me"
            if reach == "other" or reach == "no one" or (reach == "assignee" and not assignee_is_me):
                continue
            # A Discord question is keyed by its message alone, so its
            # channel copy and a thread's copy of it are one question.
            base = f"discord:{m['id']}" if m["surface"] == "discord" else f"{key}:{m['id']}"
            fid = base + (f"#{a.item}" if a.item is not None else "")
            f = Found(fid, a, agent, relayed, handback, reach, replies_to)
            f.passed = handback and m["id"] != newest
            if replies_to is not None and replies_to.prefix in AUTOMATIC:
                f.chain.append(automatic_text(replies_to.msg["text"]))
                earlier = next((g for g in out if names(replies_to, g)), None)
                if earlier is not None:
                    f.chain += earlier.chain
            out.append(f)
    for f in out:
        naming = [p for p in posts.values() if names(p, f)]
        if not naming:
            continue
        latest = max(naming, key=lambda p: (p.msg["at"], p.msg["id"]))
        f.post = latest
        if latest.prefix == "User asks: ":
            f.state = "open" if any(when(r["at"]) >= when(latest.msg["at"]) for r in f.replies) else "waiting"
        elif latest.prefix == "Inquisitor: ":
            f.state = "handled"
        else:
            f.state = "answered"
        if latest.prefix != "User asks: ":
            f.replies = [r for r in f.replies if r["at"] > latest.msg["at"]]
    return out
