"""Previews and relay posts: the four reserved prefixes, the `Re: ` line,
editing in place, reading the thread before each post, deleting an
automatic post when another relay post was posted first, pending answers, and the records
each post pushes through the `log` and `cite` commands.

Standard library only.
"""

import datetime
import fcntl
import re
import secrets
from typing import Any, Literal, cast

import config
import github
from common import VERSION
from credentials import matches_credentials
from service import record, setup, state, surfaces, threads
from service.protocol import (DoneResponse, ErrorResponse, Notice, PendingDropRequest, Reply, PostedItem, PostRequest,
                              PostResponse, PreviewRecord, PreviewRequest, PreviewResponse)

RESERVED_PREFIXES = state.RESERVED_PREFIXES

FILTER_TEXT = {
    2: ("filter 2, deferrable. Carry on without an answer, list this question as not done in the "
        "current work, and file an issue for it if it outlives the work."),
    3: "filter 3, not a real question. Take the option that has merit, and record what you chose and why.",
    4: "filter 4, cheap to reverse. Pick one, and record what you chose and why.",
}
RECORDED_TEXT = "see the record below."
DEFAULT_SAID = "the inquisitor should have handled it"
# The warning when no miss is logged: the record's commit time is unknown,
# or the agent may have vetted the question before the record existed.
NEWER_RECORD = ("the record's newest commit is not known to be more than 2 hours older than the question, "
                "so no miss is logged")


# -- the posts' text ------------------------------------------------------------------------------

def number(rec: state.QRec) -> str:
    """`question <n>: ` for an item, else nothing."""
    return f"question {rec['item']}: " if "item" in rec else ""


def re_line(rec: state.QRec) -> str:
    """The `Re: ` line a GitHub or Linear relay post ends with, or nothing
    on Discord and for the comment starting a review thread (answer-service
    spec: *A GitHub or Linear relay post names its question in a Re line*)."""
    if rec["surface"] == "discord" or rec.get("no_thread"):
        return ""
    thread = rec.get("thread", {})
    if "review_root" in thread and str(thread["review_root"]) == thread.get("message"):
        return ""
    return f"\n\nRe: {rec.get('re_url', rec.get('url', ''))}"


def ends_in_re(text: str) -> bool:
    lines = text.rstrip("\n").split("\n")
    return lines[-1].startswith("Re: ")


def one_line(text: str) -> str:
    return " ".join(text.split())


def answer_text(rec: state.QRec, text: str, revision: dict[str, Any] | None) -> str:
    body = f"User says: {number(rec)}{text}"
    if revision:
        body += (f"\n\nRephrased question: {one_line(str(revision.get('text', '')))}"
                 f"\nDiscussion: {one_line(str(revision.get('summary', '')))}")
    return body + re_line(rec)


def filter_text(rec: state.QRec, n: int, chosen: bool) -> str:
    return f"Inquisitor: {number(rec)}{FILTER_TEXT[n]}" + ("\nThe person chose this filter." if chosen else "") + re_line(rec)


def recorded_text(rec: state.QRec, url: str) -> str:
    return f"Recorded answer: {number(rec)}{RECORDED_TEXT}\nRecorded in: {url}" + re_line(rec)


_UNSAFE = re.compile(r"[^A-Za-z0-9\-._~/!$&'()*+,;=:@%]")


def blob_url(repository: str, branch: str, path: str) -> str:
    """A file's URL on a branch, its path percent-encoded as GitHub's own
    links are, so no space or line break can break the `Recorded in: ` line
    (answer-service spec: *A recorded answer posted by itself links filter
    1's hit and quotes no answer*)."""
    enc = _UNSAFE.sub(lambda m: "".join(f"%{b:02X}" for b in m.group(0).encode()), path)
    return f"https://github.com/{repository}/blob/{branch}/{enc}"


# -- pending answers ------------------------------------------------------------------------------

def _owe_kept(store: state.Store, rec: state.QRec,
              plans: list[tuple[dict[str, Any], list[str]]] | str) -> list[str] | None:
    """Record as owed (pushed by push_owed) the answer files of an answer
    kept pending. Return the keys of the question's questions-branch files
    those answer files name, or None when no answer file is owed."""
    if not rec.get("files") or not _owe_all(store, rec, plans, "answer", False):
        return None
    return [record.file_key(f) for f in rec.get("files", [])]


def _joined(a: list[str] | None, b: list[str] | None) -> list[str] | None:
    """Both lists of file keys, each key once; None when both are None."""
    return None if a is None and b is None else list(dict.fromkeys([*(a or []), *(b or [])]))


def keep_pending(store: state.Store, rec: state.QRec, text: str, why: str,
                 returns: Literal["check", "poll", "never"], named: list[str] | None = None,
                 revision: dict[str, Any] | None = None, pushed: bool = False) -> None:
    """Keep, as a pending answer, an answer that was not relayed, and mark
    the question pending. named: the keys of the question's files named by
    the answer files pushed so far, for this text or an earlier one, or
    None when no answer file was pushed. pushed: an answer file holding
    this text was pushed. A question with a category, or with no thread,
    keeps nothing on disk (answer-service spec: *A question with a
    category keeps no file of its own*): this function drops the answer
    and leaves the question's status as it is."""
    if rec.get("has_category") or rec.get("no_thread"):
        return
    p: state.Pending = {"question": rec["id"], "text": text, "why": why, "returns": returns}
    if pushed:
        p["pushed"] = True
    if named is not None:
        p["named"] = named
    if revision:
        p["revision"] = cast(Any, revision)
    store.setdefault("pending", {})[rec["id"]] = p
    state.settle(store, rec["id"], "pending")


# Statuses of a question settled in some way other than posting its kept answer.
ELSEWHERE = ("answered", "handled", "closed", "ignored")


def return_pending(store: state.Store, why: Literal["check", "poll"], polled: str | None = None) -> None:
    """Return to the queue, text kept, each pending answer whose channel
    works again (answer-service spec: *A pending answer returns to the queue
    once its channel works again*). polled: the start time of the poll that
    just ran; a channel whose last poll equals it was read by that poll."""
    now = polled or state.iso(state.now())
    for qid, p in list(store.get("pending", {}).items()):
        if p["returns"] != why:
            continue
        rec = state.questions(store).get(qid)
        if rec is None or rec.get("status") in ELSEWHERE:
            continue
        surface = rec["surface"]
        channel = rec.get("channel_key", ":").split(":", 1)[1]
        if why == "check":
            ok = setup.posts_to(store, config.load(), surface, channel)
        else:
            # A stuck item or thread keeps its pending answer from returning:
            # it still cannot be read, though its repository's last poll has
            # moved past it.
            stuck = store.get("stuck", {})
            if surface == "discord":
                where = [str(rec.get("thread", {}).get("channel")), *rec.get("also_read", [])]
                held = [stuck[n] for n in (f"discord:{channel}/{w}" for w in where) if n in stuck]
            else:
                t = rec.get("thread", {})
                item = (f"linear:{t.get('issue')}" if surface == "linear"
                        else f"{t.get('repository')}#{t.get('number')}")
                held = [stuck[item]] if item in stuck else []
            ok = (store.get("last_poll", {}).get(rec.get("channel_key", ""), "") >= (now if polled else now[:16])
                  and all(h["retry_at"] is None for h in held))
        if ok:
            p["returns"] = "never"
            p["why"] = "returned to the queue; confirm it again to post it"
            rec["status"] = "open"
            if p.pop("set_aside", False):
                rec["set_aside"] = True


OFF = "its channel is off or not subscribed here; relay it by hand"


def hold_returned(store: state.Store, team: str) -> None:
    """Make each kept answer that had returned to the queue pending again,
    in a Linear team the person has left. The relay posts nothing there. The
    person can drop the answer, and it returns to the queue if they rejoin
    (answer-service spec: *A Linear team is read and posted in only while
    the person is its member*)."""
    for qid, p in store.get("pending", {}).items():
        rec = state.questions(store).get(qid)
        if rec is not None and rec.get("channel_key") == f"linear:{team}" and rec.get("status") == "open":
            p["returns"] = "check"
            p["why"] = OFF
            # state drops a pending question's set-aside mark; return_pending
            # puts it back, as the person has confirmed no answer or decline.
            if rec.get("set_aside"):
                p["set_aside"] = True
            rec["status"] = "pending"


def _unanswered(rec: state.QRec, kept: state.Pending | None) -> state.QRec:
    """The question with only the questions-branch files that the kept
    answer left unanswered. The answer files pushed while it was kept name
    the files attached by then, not one attached later."""
    named = set(kept.get("named", [])) if kept else set[str]()
    return cast(state.QRec, {**rec, "files": [f for f in rec.get("files", []) if record.file_key(f) not in named]})


def _forget_kept(store: state.Store, rec: state.QRec) -> None:
    """Drop a question's kept answer. The questions-branch files named by
    the answer files pushed for it are answered, so no later decline pushes
    a handled file for them."""
    kept = store.get("pending", {}).pop(rec["id"], None)
    if kept is not None:
        done = rec.get("handled_for", [])
        rec["handled_for"] = [*done, *(k for k in kept.get("named", []) if k not in done)]


def _told(rec: state.QRec, p: state.Pending, because: str = "its question was already settled") -> str:
    said = (f"An answer you had kept was dropped, because {because}: "
            f"{rec.get('url', '')}")
    return said if rec.get("has_category") else f"{said}\nYour answer: {p['text']}"


def drop_settled(store: state.Store) -> list[Notice]:
    """Drop each kept answer whose question is settled, whatever settled it,
    and return a notice for each, which shows the answer's text unless the
    question has a category (answer-service spec: *A settled
    question's kept answer is dropped at an opening*)."""
    told: list[Notice] = []
    for qid, p in list(store.get("pending", {}).items()):
        rec = state.questions(store).get(qid)
        if rec is not None and rec.get("status") in ELSEWHERE:
            _forget_kept(store, rec)
            told.append({"kind": "kept-dropped", "text": _told(rec, p)})
    return told


def drop_pending(request: PendingDropRequest) -> DoneResponse | ErrorResponse:
    """Drop a pending answer, which the person may do while it waits
    (answer-service spec: *A person edits, posts or drops a pending answer
    from its question view*): post nothing, and, when
    the question's record exists, close the question on this machine for
    good and push a handled file for each unanswered questions-branch file
    holding it."""
    if not state.check_lock(request["session_id"]):
        return state.lost()
    store = state.load()
    kept = store.get("pending", {}).pop(request["question"], None)
    if kept is None:
        return _error("no pending answer for that question")
    rec = state.questions(store).get(request["question"])
    if rec is not None:
        for h in record.handled_plans(_unanswered(rec, kept)):
            record.owe(store, "handled", rec["id"], h)
        state.settle(store, rec["id"], "closed")
    store.setdefault("notices", []).extend(record.push_owed(store))
    state.save(store)
    return {"version": VERSION, "ok": True}


# -- reading the thread before a post ---------------------------------------------------------------

def _me(store: state.Store) -> threads.Me:
    from service import sources
    return sources.me(config.load(), store)


def _relay(rec: state.QRec, cfg: config.Config) -> str | None:
    return cfg.answer_service.get(rec["surface"], {}).get("relay")


def _live(store: state.Store, rec: state.QRec, cfg: config.Config, edit: bool = False) -> list[threads.Msg] | str:
    """The messages newer than the last poll in each place a Discord
    question is read (its thread, then also_read), oldest first, without
    moving discord_seen past them. A place deleted since is dropped. When
    Discord refuses to let the relay use the thread started on the question's
    message, that thread is passed over, since the answer then goes to the
    channel. Returns the error instead when any other read fails, or when
    that thread is already stuck (polls retry it hourly). edit: the read is
    for the edit of a post already made, which a stuck thread holds back
    only when the post is in it."""
    from service import sources
    relay = _relay(rec, cfg)
    if relay is None:
        return "no Discord relay is configured"
    cid = rec.get("channel_key", ":").split(":", 1)[1]
    seen = store.get("discord_seen", {})
    t = rec.get("thread", {})
    mid = t.get("message", "")
    if t.get("channel") == cid and mid.isdigit():
        # A thread may have been started on the question's message after that
        # message left the channel's latest page. If so, the question moves
        # to that thread: posts go there and replies are read there.
        page = surfaces.discord_page(relay, cid, None, str(int(mid) + 1))
        if isinstance(page, str):
            return page
        started = next((m.get("thread") for m in page if m["id"] == mid), None)
        if started:
            t["channel"], t["starter_channel"] = started, cid
            rec["also_read"] = sorted((set(rec.get("also_read", [])) | {cid}) - {started})
    post = store.get("relay_posts", {}).get(rec["id"])
    edit_in_channel = edit and post is not None and post.get("channel") == cid
    got: dict[str, threads.Msg] = {}
    stuck = store.get("stuck", {})
    for place in dict.fromkeys(sources.places_of(rec)):
        if not place:
            continue
        own = place == t.get("channel") and bool(t.get("starter_channel"))
        held = stuck.get(f"discord:{cid}/{place}")
        read = surfaces.read_thread(cast(state.Thread, {**t, "channel": place}), relay)
        if not isinstance(read, str) and surfaces.older(read) is not None:
            more = sources.read_new(relay, cid, None if place == cid else place, seen.get(place), None)
            read = more if isinstance(more, str) else more.msgs
        msgs = read
        if isinstance(msgs, str):
            if place != cid and surfaces.thread_gone(place, msgs):
                rec["also_read"] = [p for p in rec.get("also_read", []) if p != place]
                continue
            # A stuck thread may hold replies no poll has read, so its failed
            # read is returned as an error.
            is_stuck = held is not None and held["retry_at"]
            if own and (edit_in_channel if is_stuck else surfaces.no_thread(msgs)):
                continue
            return msgs
        after = sources.snowflake(seen.get(place, ""))
        for m in msgs:
            if sources.snowflake(m["id"]) > after:
                got.setdefault(m["id"], cast(threads.Msg, {**m, "place": place}))
    return sorted(got.values(), key=lambda m: (sources.stamp(m["at"]), sources.snowflake(m["id"])))


def _post_to(relay: str, rec: state.QRec, text: str) -> tuple[surfaces.Sent, state.Thread]:
    """Post in the question's thread; a message's answer that cannot go in
    the thread started on it goes in its channel instead. Returns where it
    went."""
    t = rec.get("thread", {})
    sent = surfaces.post(relay, t, text)
    parent = t.get("starter_channel")
    if sent.ok or not parent or not (sent.refusal == "permission" or surfaces.no_thread(sent.why)):
        return sent, t
    back = cast(state.Thread, {k: v for k, v in t.items() if k != "starter_channel"})
    back["channel"] = parent
    return surfaces.post(relay, back, text), back


def _relay_post(store: state.Store, rec: state.QRec, sent: surfaces.Sent, url: str, text: str,
                where: state.Thread) -> state.RelayPost:
    """The record of a relay post just made. On Discord it is also kept by
    its message id, so a later check knows the question was answered without
    finding the post on a page. That record keeps the place the post went,
    since the question's thread can move to a thread started on its
    message."""
    post: state.RelayPost = {"question": rec["id"], "surface": rec["surface"], "id": sent.id or "", "url": url,
                             "text": text}
    if rec["surface"] == "discord":
        post["channel"] = where.get("channel", "")
        if sent.id:
            prefix = state.prefix_of(text)
            store.setdefault("discord_posts", {})[sent.id] = {
                "mine": True, "question": rec["id"], "prefix": prefix, "at": sent.at or state.iso(state.now()),
                "place": post["channel"], "url": url, "text": text}
    return post


def _after_question(msgs: list[threads.Msg], rec: state.QRec, asked_at: str) -> list[threads.Msg]:
    """The messages after the question: those with a later time than it was
    asked, and those with the same time that follow its message in the
    thread."""
    at = next((i for i, m in enumerate(msgs) if m["url"] == rec.get("url")), None)
    return [m for i, m in enumerate(msgs)
            if m["at"] > asked_at or (at is not None and i > at and m["at"] == asked_at)]


def check_thread(store: state.Store, rec: state.QRec, cfg: config.Config, edit: bool = False) -> tuple[str, str]:
    """Fetch a question's thread just before a post, and record what it
    shows. Returns the first that holds: ("failed", why) when it cannot be
    read; ("settled", why) when a relay post there answers or handles the
    question; ("moved", why) when its Linear issue is in another team;
    ("reply", why) when a reply not shown with the question is there; else
    ("ok", "")."""
    if rec["surface"] == "discord":
        return _check_discord(store, rec, cfg, edit)
    msgs = surfaces.read_thread(rec.get("thread", {}), _relay(rec, cfg))
    if isinstance(msgs, str):
        return "failed", f"the thread could not be read: {msgs}"
    person = _me(store)
    key = rec["id"].rsplit(":", 1)[0] if rec.get("kind") == "message" else rec["id"]
    found = threads.read_thread(key, msgs, person, set(), False, rec.get("re_url", ""))
    mine = next((f for f in found if f.id == rec["id"]), None)
    settled = mine is not None and mine.state in ("answered", "handled")
    if mine is not None and settled:
        state.settle(store, rec["id"], mine.state)
    team = rec.get("channel_key", ":").split(":", 1)[1]
    moved = isinstance(msgs, surfaces.IssueThread) and msgs.team is not None and msgs.team.lower() != team.lower()
    if moved:
        from service import sources
        # issue_moved closes this question too unless it is already settled,
        # so it comes after the settle above.
        sources.issue_moved(store, rec.get("thread", {}).get("issue", ""), store.setdefault("notices", []))
    if settled:
        return "settled", "a relay post in the thread already answers or handles the question"
    seen = {r["url"] for r in rec.get("replies", [])} | set(rec.get("seen_urls", []))
    if moved:
        return "moved", "the question's Linear issue moved to another team"
    asked_at = rec.get("asked_at", "")
    # An automatic post, whoever's relay made it, asks this person nothing,
    # so it never stops the post (answer-service spec: *Another person's
    # automatic answer deletes nothing*).
    after = _after_question(msgs, rec, asked_at)
    # A reply in a Linear comment thread or a GitHub review thread links to
    # the thread's first message, whichever message it answers. The root is
    # the question's own message when that starts the thread. A message that
    # links to nothing may answer the question too, so it also counts.
    t = rec.get("thread", {})
    root = str(t.get("parent") or t.get("review_root") or t.get("message", ""))
    unseen = [m for m in after if m["url"] not in seen and not threads.is_relay(m, person)
              and not (m["bot"] and m["text"].startswith(threads.AUTOMATIC))
              and m["url"] != rec.get("url") and (m["reply_to"] or "") in ("", root)]
    if unseen:
        rec.setdefault("replies", []).extend(
            {"author": m["name"], "text": "" if rec.get("has_category") else m["text"], "at": m["at"],
             "url": m["url"]} for m in unseen)
        # A reply stops a post only once: seen_urls remembers it, since a
        # poll rebuilds the replies from the thread.
        rec["seen_urls"] = rec.get("seen_urls", []) + [m["url"] for m in unseen]
        return "reply", "a reply arrived in the thread since the question was shown"
    return "ok", ""


def _answer_floor(rec: state.QRec) -> datetime.datetime:
    """When the asker last replied to a `User asks: ` post about a Discord
    question (answered_at), or else when it was asked. Only relay posts
    newer than that set its state now."""
    from service import sources
    return max(sources.stamp(rec.get("asked_at", "")), sources.stamp(rec.get("answered_at", "")))


def latest_post(store: state.Store, rec: state.QRec, msgs: list[threads.Msg] = []) -> str | None:
    """The prefix of the latest relay post from another machine that names a
    Discord question and is newer than _answer_floor. Callers settle the
    question by it. The post is one a poll recorded, or one in msgs, the
    messages read since the last poll."""
    from service import sources
    posts = store.get("discord_posts", {})
    floor = _answer_floor(rec)
    named = [(sources.stamp(p["at"]), p["prefix"]) for p in posts.values()
             if p["question"] == rec["id"] and not p.get("mine") and sources.stamp(p["at"]) > floor
             and p["prefix"] in sources.SETTLES]
    person = _me(store)
    for m in msgs:
        p = threads.relay_post(m, person)
        if (p is not None and m["id"] not in posts and p.prefix in sources.SETTLES
                and rec["id"] in sources.post_questions(store, rec.get("channel_key", ""), m, p)):
            named.append((sources.stamp(m["at"]), p.prefix))
    return max(named)[1] if named else None


def _check_discord(store: state.Store, rec: state.QRec, cfg: config.Config, edit: bool) -> tuple[str, str]:
    """check_thread on Discord: the record holds every relay post and later
    reply a poll read; only messages since the last poll are fetched."""
    from service import sources
    msgs = _live(store, rec, cfg, edit)
    if isinstance(msgs, str):
        return "failed", f"the thread could not be read: {msgs}"
    person = _me(store)
    answer = latest_post(store, rec, msgs)
    if answer is not None and sources.SETTLES[answer] in ("answered", "handled"):
        state.settle(store, rec["id"], sources.SETTLES[answer])
        return "settled", "a relay post in the thread already answers or handles the question"
    seen = {r["url"] for r in rec.get("replies", [])} | set(rec.get("seen_urls", []))
    # An automatic post, whoever's relay made it, asks this person nothing,
    # so it never stops the post (thread_reply leaves it out; answer-service
    # spec: *Another person's automatic answer deletes nothing*).
    unseen: dict[str, Reply] = {}
    for r in [*rec.get("thread_replies", []),
              *(sources.reply_of(m, rec) for m in msgs
                if sources.thread_reply(store, rec, m, person))]:
        if r["url"] not in seen:
            unseen.setdefault(r["url"], r)
    rec.pop("thread_replies", None)
    if unseen:
        rec.setdefault("replies", []).extend(unseen.values())
        # A reply stops a post only once: seen_urls remembers it.
        rec["seen_urls"] = rec.get("seen_urls", []) + list(unseen)
        return "reply", "a reply arrived in the thread since the question was shown"
    return "ok", ""


def _after_automatic(store: state.Store, rec: state.QRec, cfg: config.Config, sent: surfaces.Sent,
                     where: state.Thread) -> bool:
    """Read the thread once more after an automatic post, and delete it when
    another of the person's relay posts naming the question came first, or
    at the same time with an id sorting first byte by byte (answer-service
    spec: *An automatic post is deleted when another relay post came
    first*). True when it was deleted."""
    relay = _relay(rec, cfg)
    if rec["surface"] == "discord":
        return _after_automatic_discord(store, rec, cfg, sent, where)
    msgs = surfaces.read_thread(where, relay)
    if isinstance(msgs, str) or relay is None or sent.id is None:
        return False
    person = _me(store)
    key = rec["id"].rsplit(":", 1)[0]
    found = threads.read_thread(key, msgs, person, set(), False, rec.get("re_url", ""))
    me_at = next((m["at"] for m in msgs if m["id"] == sent.id), sent.at or "")
    posts = [threads.relay_post(m, person) for m in msgs if m["id"] != sent.id]
    mine = next((f for f in found if f.id == rec["id"]), None)
    for p in posts:
        if p is None or mine is None:
            continue
        if not threads._names(p, mine, rec.get("re_url", "")):  # pyright: ignore[reportPrivateUsage]
            continue
        earlier = p.msg["at"] < me_at or (p.msg["at"] == me_at and p.msg["id"].encode() < sent.id.encode())
        if earlier:
            gone = surfaces.delete(relay, where, sent.id)
            if gone.ok:
                store.get("relay_posts", {}).pop(rec["id"], None)
                state.settle(store, rec["id"], "handled" if p.prefix == "Inquisitor: " else
                             "waiting" if p.prefix == "User asks: " else "answered")
                return True
    return False


def _after_automatic_discord(store: state.Store, rec: state.QRec, cfg: config.Config, sent: surfaces.Sent,
                             where: state.Thread) -> bool:
    """_after_automatic on Discord, from the recorded relay posts and those
    since the last poll. Only posts newer than _answer_floor count (the
    asker's last answer, else the question): the asker has already replied
    after any older post."""
    from service import sources
    relay = _relay(rec, cfg)
    msgs = _live(store, rec, cfg)
    if isinstance(msgs, str) or relay is None or sent.id is None:
        return False
    person = _me(store)
    posts = store.get("discord_posts", {})
    floor = _answer_floor(rec)
    others = [(p["at"], pid, p["prefix"]) for pid, p in posts.items() if p["question"] == rec["id"] and pid != sent.id]
    for m in msgs:
        p = threads.relay_post(m, person)
        if (p is not None and m["id"] not in posts
                and rec["id"] in sources.post_questions(store, rec.get("channel_key", ""), m, p)):
            others.append((m["at"], m["id"], p.prefix))
    me_at = sources.stamp(next((m["at"] for m in msgs if m["id"] == sent.id), sent.at or ""))
    earlier = sorted((sources.stamp(at), pid, prefix) for at, pid, prefix in others
                     if sources.stamp(at) > floor
                     and (sources.stamp(at) < me_at
                          or (sources.stamp(at) == me_at and pid.encode() < sent.id.encode())))
    if not earlier:
        return False
    gone = surfaces.delete(relay, where, sent.id)
    if not gone.ok:
        return False
    store.get("relay_posts", {}).pop(rec["id"], None)
    posts.pop(sent.id, None)
    prefix = earlier[-1][2]
    state.settle(store, rec["id"], "handled" if prefix == "Inquisitor: " else
                 "waiting" if prefix == "User asks: " else "answered")
    return True


def automatic(store: state.Store, cfg: config.Config, rec: state.QRec, text: str,
              kind: Literal["recorded", "inquisitor"], owed: list[state.Owed]) -> PostedItem | None:
    """Post an automatic post by itself. Nothing is posted when the thread
    fetch just before fails, finds the question settled or finds an unseen
    reply, when there is no relay, or when the text looks like a credential.
    Otherwise it posts (on Discord, to the channel if the thread started on
    the question's message refuses),
    gives each owed push its URL, and reads the thread again. owed pushes
    are recorded before the post and dropped when it does not go out."""
    relay = _relay(rec, cfg)
    status, why = check_thread(store, rec, cfg)
    if status != "ok" or relay is None or matches_credentials(text):
        for o in owed:
            record.drop(store, o["id"])
        if status == "reply":
            rec["status"] = "open"
        if status == "failed":
            store.setdefault("notices", []).append({"kind": "push-failed",
                                                    "text": f"Nothing was posted by itself: {why}"})
        return None
    state.save(store)
    sent, where = _post_to(relay, rec, text)
    if not sent.ok or sent.url is None:
        for o in owed:
            record.drop(store, o["id"])
        store.setdefault("notices", []).append({"kind": "push-failed", "text": f"An automatic reply was not posted: {sent.why}"})
        if sent.refusal == "permission":
            setup.turn_off(store, rec["surface"], rec.get("channel_key", ":").split(":", 1)[1], sent.why)
        rec["status"] = "open"
        return None
    for o in owed:
        record.attach_url(store, o["id"], sent.url, sent.id, rec["surface"])
    store.setdefault("relay_posts", {})[rec["id"]] = _relay_post(store, rec, sent, sent.url, text, where)
    state.settle(store, rec["id"], "answered" if kind == "recorded" else "handled")
    state.save(store)
    _after_automatic(store, rec, cfg, sent, where)
    return {"question": rec["id"], "url": sent.url, "text": text, "kind": kind}


# -- previews ---------------------------------------------------------------------------------------

def _error(message: str) -> ErrorResponse:
    return {"version": VERSION, "ok": False, "error": message}


def _subscribed_or_lore(repo: str, cfg: config.Config) -> tuple[str, bool] | None:
    for r in setup.subscribed_repositories(cfg):
        if r.lower() == repo.lower():
            return r, False
    for lore in cfg.lore:
        if lore.repository and lore.repository.lower() == repo.lower():
            return lore.repository, True
    return None


def _picked(rec: state.QRec, request: PreviewRequest, cfg: config.Config) -> state.QRec | str:
    """A copy of the question with the preview's pick of a place applied, or
    why the pick is refused. post() calls this again on the stored request,
    so it builds its records from the same pick the preview showed."""
    work = cast(state.QRec, dict(rec))
    picked = request.get("place")
    if picked is None:
        return work
    if request["action"] not in ("answer", "decline", "agree"):
        return "a place is picked only for an answer or a decline"
    if state.place_fixed(rec):
        return "this question's place is fixed"
    if request["action"] == "decline" and rec.get("settled"):
        return "a concerns line settles this question's place"
    where = _subscribed_or_lore(picked, cfg)
    if where is None:
        return f"{picked} is no subscribed or lore repository"
    work["concerns"], work["concerns_lore"] = where
    work.pop("place", None)
    return work


def _record_view(rec: state.QRec, plans: list[tuple[dict[str, Any], list[str]]] | str) -> PreviewRecord:
    if isinstance(plans, str):
        return {"place": None, "visibility": None, "not_recorded": plans}
    if not plans:
        return {"place": None, "visibility": None, "not_recorded": "nothing is recorded"}
    branch = cast(dict[str, str], plans[0][0]["branch"])
    repo = branch.get("repository") or branch.get("lore") or ""
    # github.visibility answers None when a read fails, so two calls can
    # answer differently. "visibility" and the more_visible_than check both
    # take the place's visibility from this one call; otherwise the band
    # could show a visibility the warning did not rest on.
    visibility = github.visibility(repo)
    view: PreviewRecord = {"place": repo, "visibility": visibility}
    warn, unreadable = record.wider(repo, visibility, rec)
    if warn:
        view["more_visible_than"] = (rec.get("url", "") if not rec.get("no_thread")
                                     else ", ".join(f["path"] for f in rec.get("files", [])))
        if unreadable:
            view["unreadable_sources"] = unreadable
    return view


def preview(request: PreviewRequest) -> PreviewResponse | ErrorResponse:
    """Build the exact post and the record before anything goes out."""
    if not state.check_lock(request["session_id"]):
        return state.lost()
    store = state.load()
    cfg = config.load()
    rec = state.questions(store).get(request["question"])
    if rec is None:
        return _error(f"no question {request['question']!r}")
    if not rec.get("has_category") and store.get("screen") != rec["id"]:
        return _error("a preview is made only for the question on screen")
    action = request["action"]
    if "revision" in request and action != "answer":
        return _error("a rephrasing comes only with an answer")
    login = github.session_login(cfg.login)
    warnings: list[str] = []
    response: PreviewResponse = {"version": VERSION, "ok": True, "id": "pv-" + secrets.token_hex(6),
                                 "post": None, "record": {"place": None, "visibility": None}, "warnings": warnings}
    if login is None:
        warnings.append("the record needs your GitHub login")
    work = _picked(rec, request, cfg)
    if isinstance(work, str):
        return _error(work)
    picked = request.get("place")
    if picked is not None:
        from service import judge
        hits = judge.run_search(work, cfg)
        decision = next((h for h in hits if h.get("label") == "decision"), None)
        if decision is not None:
            warnings.append(f"filter 1 found a recorded answer in {decision.get('where')}")
    text = request.get("text", "")
    revision = cast(dict[str, Any] | None, request.get("revision"))

    if action == "answer":
        if not text.strip():
            return _error("the answer is empty")
        channel = rec.get("channel_key", ":").split(":", 1)[1]
        if rec.get("status") == "pending" and not setup.posts_to(store, cfg, rec["surface"], channel):
            return _error("its channel is off here, so no post is offered: relay the text by hand, "
                          "then drop the answer")
        if ends_in_re(text):
            response["reword"] = ("the answer's last line starts `Re: `, which a reader would take for the "
                                  "line naming the question; reword it")
            return _store(store, response, rec, request)
        if matches_credentials(text):
            response["reword"] = "the answer holds a string shaped like a credential, so it is not posted"
            return _store(store, response, rec, request)
        response["post"] = None if rec.get("no_thread") else answer_text(rec, text, revision)
        plans = record.answer_plans(work, login, text, revision, True)
        response["record"] = _record_view(work, plans)
        if rec.get("no_thread"):
            reach = _reaches_run(rec)
            if reach:
                response["reaches_run"] = reach
            else:
                warnings.append("the question has no thread here, so the asker gets nothing")
    elif action == "ask":
        if rec.get("no_thread"):
            return _error("the question has no thread here, so there is no asker to ask")
        if not text.strip() or ends_in_re(text) or matches_credentials(text):
            return _error("the question cannot be posted as written: reword it")
        tag = f"@{rec.get('asked_by')} " if rec["surface"] == "github" and not rec.get("agent") else ""
        response["post"] = f"User asks: {number(rec)}{tag}{text}" + re_line(rec)
        response["record"] = {"place": None, "visibility": None, "not_recorded": "a question to the asker is not recorded"}
    elif action in ("decline", "agree"):
        built = _decline(store, cfg, work, request, login, warnings)
        if isinstance(built, str):
            return _error(built)
        response["post"], response["record"] = built
    else:
        built_edit, why = _edit_text(store, rec, text, cfg)
        if built_edit is None:
            return _error(why)
        response["post"] = built_edit
        kept = store.get("relay_posts", {}).get(rec["id"])
        if kept is not None and edit_records(rec, kept["text"], built_edit):
            response["record"] = _record_view(work, record.answer_plans(work, login, text, None, True))
        else:
            response["record"] = {"place": None, "visibility": None, "not_recorded": "the edit pushes no new file"}
    wider = response["record"].get("more_visible_than")
    if wider:
        warnings.append(f"the record on the questions branch of {response['record']['place']} is more visible "
                        f"than {wider}; confirm the record or reword")
    return _store(store, response, rec, request)


def _reaches_run(rec: state.QRec) -> str | None:
    """The warning line when igor would also pass the answer to an Igor's run
    on an item in a repository more visible than the one holding the answer
    (answer-service spec: *The preview says when an answer also reaches a
    more visible item's run*)."""
    for f in rec.get("files", []):
        if f["asked_in"] is None and f["asked_from"] and f["asked_from"].lower() != f["branch"].lower():
            if github.more_visible(github.visibility(f["asked_from"]), github.visibility(f["branch"])):
                return (f"the answer is also passed to an Igor's run on an item in {f['asked_from']}, "
                        "and that run must not quote it in the item")
    return None


def _decline(store: state.Store, cfg: config.Config, rec: state.QRec, request: PreviewRequest,
             login: str | None, warnings: list[str]) -> tuple[str | None, PreviewRecord] | str:
    action = request["action"]
    reason = request.get("reason", 2 if action == "agree" else 1)
    if action == "agree":
        if "recorded" not in rec:
            return "no recorded answer is shown beside this question"
        if not rec.get("agent"):
            url = rec["recorded"]["recorded_in"]
            post = None if rec.get("no_thread") else recorded_text(rec, url)
            if _more_private(url, rec):
                warnings.append("posting the reply shows that the record exists")
            return post, {"place": None, "visibility": None, "not_recorded": "agreeing records no file"}
    if reason == 1:
        return None, {"place": None, "visibility": None, "not_recorded": "a decline with nothing to answer logs no miss"}
    if not rec.get("agent"):
        return "only an agent's question can be declined for the inquisitor"
    n = 1 if action == "agree" else request.get("filter")
    if n is None:
        return "a decline for the inquisitor names a filter"
    if rec.get("person_required") and n != 1:
        return "a question a person must decide can be declined only with filter 1"
    unasked = bool(request.get("unasked"))
    if unasked and n != 3:
        return "the agent shouldn't have asked goes only with filter 3"
    post: str | None = None
    quiet = rec.get("no_thread") or rec.get("has_category") or unasked
    if n == 1:
        url = request.get("recorded_in") or (rec["recorded"]["recorded_in"] if "recorded" in rec else "")
        if not url or any(c.isspace() for c in url):
            return "the record's URL is missing or holds a space or line break"
        if not quiet:
            post = recorded_text(rec, url)
            if _more_private(url, rec):
                warnings.append("posting the reply shows that the record exists")
    elif not quiet:
        post = filter_text(rec, n, True)
    if action == "agree" and not record.recorded_before_vetting(rec, rec.get("hit")):
        return post, {"place": None, "visibility": None, "not_recorded": NEWER_RECORD}
    said = request.get("note") or DEFAULT_SAID
    # The plan is built as confirmed: posting a preview that warned of a
    # more visible record is the person's confirmation, so the preview shows
    # the record the decline would then push.
    plan = record.miss_plan(rec, login, str(n), said, True, n != 1 and post is not None)
    if isinstance(plan, str):
        if n != 1 and post is not None:
            warnings.append("no miss file will back the reply, so the asking agent will take it as input")
        return post, {"place": None, "visibility": None, "not_recorded": plan}
    if n != 1 and post is not None and not rec.get("settled"):
        warnings.append("no concerns line settles the question, so the asking agent will take the reply as input")
    return post, _record_view(rec, [plan])


def _more_private(url: str, rec: state.QRec) -> bool:
    """Whether a record at url is more private than the question's thread
    (answer-service spec: *A recorded answer is posted by itself only when
    no more private than its thread*)."""
    m = re.match(r"https://github\.com/([^/]+/[^/]+)/", url)
    record_vis = github.visibility(m.group(1)) if m else None
    if rec["surface"] != "github":
        return record_vis != "public"
    if m and record.only_repository(rec, m.group(1)):
        return False
    return github.more_visible(record.thread_visibility(rec), record_vis)


def edit_records(rec: state.QRec, old: str, new: str) -> bool:
    """Whether an edit pushes a new answer file: the edited text is a
    `User says: ` answer, and the question is a questions-branch one or the
    old post was automatic (answer-service spec: *An edit to a questions-branch
    answer pushes a new log file*; *An answer is recorded by a new log
    file*)."""
    return new.startswith("User says: ") and (bool(rec.get("files")) or old.startswith(threads.AUTOMATIC))


def _kept_text(rec: state.QRec, text: str) -> str:
    """A relay post's text as the state folder keeps it: for a question with
    a category, only its reserved prefix, so no answer text is on disk."""
    if not rec.get("has_category"):
        return text
    return state.prefix_of(text)


def find_post(store: state.Store, rec: state.QRec, cfg: config.Config) -> state.RelayPost | None:
    """The latest relay post naming a question: by the id the state folder
    keeps or, where this machine lacks it, found in the thread (answer-
    service spec: *A relay post can be edited where it was posted*)."""
    kept = store.get("relay_posts", {}).get(rec["id"])
    if kept is not None:
        return kept
    if rec["surface"] == "discord":
        # Another machine's post a poll recorded; it is edited where it is.
        named = [(p["at"], pid, p) for pid, p in store.get("discord_posts", {}).items() if p["question"] == rec["id"]]
        if not named:
            return None
        _, pid, latest = max(named, key=lambda x: (x[0], x[1]))
        found_post: state.RelayPost = {"question": rec["id"], "surface": "discord", "id": pid, "url": latest["url"],
                                       "text": latest["text"], "channel": latest["place"]}
        store.setdefault("relay_posts", {})[rec["id"]] = found_post
        return found_post
    msgs = surfaces.read_thread(rec.get("thread", {}), _relay(rec, cfg))
    if isinstance(msgs, str):
        return None
    key = rec["id"].rsplit(":", 1)[0]
    found = threads.read_thread(key, msgs, _me(store), set(), False, rec.get("re_url", ""))
    mine = next((f for f in found if f.id == rec["id"]), None)
    if mine is None or mine.post is None:
        return None
    m = mine.post.msg
    post: state.RelayPost = {"question": rec["id"], "surface": rec["surface"], "id": m["id"], "url": m["url"],
                             "text": _kept_text(rec, m["text"])}
    store.setdefault("relay_posts", {})[rec["id"]] = post
    return post


def _edit_text(store: state.Store, rec: state.QRec, text: str, cfg: config.Config) -> tuple[str | None, str]:
    """An edited relay post's text, keeping its `Re: ` line, its number and
    a `User says: ` or `User asks: ` prefix; an automatic post's becomes
    `User says: `. Or None and why not."""
    post = find_post(store, rec, cfg)
    if post is None:
        return None, "no relay post naming the question was found to edit"
    if not text.strip() or ends_in_re(text) or matches_credentials(text):
        return None, "the edit cannot be posted as written: reword it"
    prefix = "User asks: " if post["text"].startswith("User asks: ") else "User says: "
    return f"{prefix}{number(rec)}{text}" + re_line(rec), ""


def _store(store: state.Store, response: PreviewResponse, rec: state.QRec, request: PreviewRequest) -> PreviewResponse:
    # Known gap: a preview of a question with a category keeps its answer's
    # text in the state folder until it is posted or voided, because a post
    # names only its preview and each command runs in a process of its own.
    store.setdefault("previews", {})[response["id"]] = {
        "id": response["id"], "question": rec["id"], "action": request["action"], "post": response["post"],
        "record": response["record"], "request": cast(dict[str, Any], dict(request))}
    if response.get("reword"):
        store.get("previews", {}).pop(response["id"], None)
    state.save(store)
    return response


# -- posts ------------------------------------------------------------------------------------------------

def _owe_all(store: state.Store, rec: state.QRec, plans: list[tuple[dict[str, Any], list[str]]] | str,
             kind: Literal["answer", "miss"], wait: bool) -> list[state.Owed]:
    if isinstance(plans, str):
        return []
    return [record.owe(store, kind, rec["id"], p, f, wait) for p, f in plans]


def post(request: PostRequest) -> PostResponse | ErrorResponse:
    """Send what a preview showed, unchanged."""
    # Shared with other posts; an opening's cleanup takes it alone.
    with state.holding("post.mutex", fcntl.LOCK_SH):
        return _post(request)


def _post(request: PostRequest) -> PostResponse | ErrorResponse:
    if not state.check_lock(request["session_id"]):
        return state.lost()
    store = state.load()
    cfg = config.load()
    pv = store.get("previews", {}).pop(request["preview"], None)
    if pv is None:
        return _error("no such preview: make a new one for the question on screen")
    rec = state.questions(store).get(pv["question"])
    if rec is None:
        return _error("the preview's question is gone")
    if not rec.get("has_category") and store.get("screen") != rec["id"]:
        state.save(store)
        return _error("the preview was made for a question no longer on screen")
    req = cast(PreviewRequest, pv["request"])
    picked = _picked(rec, req, cfg)
    if isinstance(picked, str):
        state.save(store)
        return _error(picked)
    # The person posts a preview that warned of a more visible record by
    # pressing Enter again; that is the confirmation.
    confirmed = bool(pv["record"].get("more_visible_than"))
    login = github.session_login(cfg.login)
    text = req.get("text", "")
    revision = cast(dict[str, Any] | None, req.get("revision"))
    action = pv["action"]
    warnings: list[str] = []
    relay = _relay(rec, cfg)
    channel = rec.get("channel_key", ":").split(":", 1)[1]
    on = not rec.get("no_thread") and setup.posts_to(store, cfg, rec["surface"], channel)

    def done(status: Literal["posted", "pending", "held", "failed"], why: str = "", url: str | None = None) -> PostResponse:
        kept_now = store.get("pending", {}).get(rec["id"]) if status == "pending" else None
        if status == "pending" and kept_now is None:
            # keep_pending kept nothing, as for a question with a category:
            # nothing waits to be relayed, so the post failed.
            status = "failed"
            why = f"{why}; nothing was kept to relay later, since a question with a category keeps no pending answer"
        notices = store.pop("notices", [])
        warnings.extend(n["text"] for n in notices)
        state.save(store)
        response: PostResponse = {"version": VERSION, "ok": True, "status": status, "warnings": warnings}
        if why:
            response["why"] = why
        if kept_now is not None:
            response["returns"] = kept_now["returns"]
        if url:
            response["url"] = url
        return response

    if action in ("decline", "agree") and req.get("reason", 2 if action == "agree" else 1) == 1:
        state.settle(store, rec["id"], "closed")
        rec["declined_nothing"] = True
        _forget_kept(store, rec)
        record.owe_handled(store, rec)
        warnings += [n["text"] for n in record.push_owed(store)]
        return done("posted")

    # A kept answer whose answer file was pushed gets no new answer file
    # for the same text (answer-service spec: *An answer logged at once
    # gets a new file only when posted edited*). Kept again, edited or not,
    # it keeps the list of files its answer files named: those files stay
    # answered, so a drop pushes them no handled file.
    kept = store.get("pending", {}).get(rec["id"])
    prior = kept.get("named") if kept else None
    same = bool(kept and kept.get("pushed") and kept["text"] == text)
    if action == "answer":
        if revision and not rec.get("has_category"):
            rec["revision"] = cast(Any, revision)
        if rec.get("has_category"):
            # The handled file is owed as soon as the person posts the
            # answer, even if the post then fails, and pushed with the next
            # owed pushes; a retry after a failure owes none again.
            record.owe_handled(store, rec)
        plans = record.answer_plans(picked, login, text, revision, True)
        if rec.get("no_thread"):
            _owe_all(store, rec, plans, "answer", False)
            state.settle(store, rec["id"], "answered")
            warnings += [n["text"] for n in record.push_owed(store)]
            return done("posted")
        if not on:
            new = None if same else _owe_kept(store, rec, plans)
            keep_pending(store, rec, text, OFF,
                         "check", _joined(prior, new), revision, same or new is not None)
            warnings += [n["text"] for n in record.push_owed(store)]
            return done("pending", "its channel is off here")
    if pv["post"] is None:
        return _post_nothing(store, rec, picked, req, pv["record"], login, warnings, done)
    if not on and action != "answer":
        # An answer to an off channel was kept pending above; every other
        # post there, such as a decline, an agreement, an edit or a question
        # to the asker, is refused.
        return done("failed", "its channel is off here, so nothing is posted")
    if relay is None:
        return done("failed", "no relay identity is configured for this surface")
    status, why = check_thread(store, rec, cfg, action == "edit")
    if action == "edit" and status != "failed" and not (status == "moved" and rec.get("status") == "closed"):
        # An answered question is "settled" by the very post being edited, so
        # the edit goes out. It is refused when check_thread has just closed
        # the question because its Linear issue moved, as it does one still
        # waiting on the edited `User asks: ` post.
        status, why = "ok", ""
    if status != "ok":
        if action == "answer":
            if status in ("settled", "moved"):
                # The question was settled without this post, or left the
                # queue: post nothing and delete any kept answer. Return its text to show once
                # only if the question has no category.
                _forget_kept(store, rec)
                response = done("held", why)
                if kept is not None and not rec.get("has_category"):
                    response["dropped"] = (_told(rec, kept, why) if status == "moved" else _told(rec, kept))
                return response
            keep_pending(store, rec, text, why, "poll" if status == "failed" else "never", prior, revision, same)
        return done("held" if status == "reply" else "failed", why)
    owed: list[state.Owed] = []
    if action == "answer" and not same:
        owed = _owe_all(store, rec, record.answer_plans(picked, login, pv["post"], revision, True), "answer", True)
        if rec["surface"] == "github":
            for o in owed:
                cast(dict[str, Any], o["input"]["answer"]).pop("text", None)
    elif action in ("decline", "agree"):
        n = 1 if action == "agree" else int(req.get("filter") or 1)
        plan = record.miss_plan(picked, login, str(n), req.get("note") or DEFAULT_SAID, confirmed, n != 1)
        if (rec.get("agent") and not isinstance(plan, str)
                and (action != "agree" or record.recorded_before_vetting(rec, rec.get("hit")))):
            owed.append(record.owe(store, "miss", rec["id"], plan[0], plan[1], True))
        for h in record.handled_plans(_unanswered(rec, kept)):
            owed.append(record.owe(store, "handled", rec["id"], h, None, True))
    state.save(store)
    if action == "edit":
        existing = store.get("relay_posts", {}).get(rec["id"])
        if existing is None:
            return done("failed", "the relay post to edit was not found")
        where = cast(state.Thread, {**rec.get("thread", {}), "channel": existing.get("channel")
                                    or rec.get("thread", {}).get("channel", "")})
        sent = surfaces.edit(relay, where, existing["id"], pv["post"])
    else:
        sent, where = _post_to(relay, rec, pv["post"])
    warnings.extend(sent.warnings)
    if not sent.ok:
        for o in owed:
            record.drop(store, o["id"])
        if sent.refusal == "permission":
            setup.turn_off(store, rec["surface"], channel, sent.why)
        if action == "answer":
            new = None
            if not same and sent.refusal == "permission":
                new = _owe_kept(store, rec, record.answer_plans(rec, login, text, revision, True))
            keep_pending(store, rec, text, f"the surface refused the post: {sent.why}",
                         "check" if sent.refusal == "permission" else "never", _joined(prior, new), revision,
                         same or new is not None)
            warnings += [n["text"] for n in record.push_owed(store)]
            return done("pending", sent.why)
        return done("failed", sent.why)
    posted_before = store.get("relay_posts", {}).get(rec["id"])
    url: str = sent.url or (posted_before["url"] if action == "edit" and posted_before else "")
    for o in owed:
        record.attach_url(store, o["id"], url, sent.id, rec["surface"])
    if action == "edit" and posted_before is not None:
        records = edit_records(rec, posted_before["text"], pv["post"])
        posted_before["text"] = _kept_text(rec, pv["post"])
        if posted_before["id"] in store.get("discord_posts", {}):
            store.get("discord_posts", {})[posted_before["id"]]["text"] = posted_before["text"]
        plans = record.answer_plans(rec, login, pv["post"], None, True)
        if records and not isinstance(plans, str):
            for p, f in plans:
                if rec["surface"] != "github":
                    cast(dict[str, Any], p["answer"])["answer_link"] = url
                    cast(dict[str, Any], p["answer"])["recorded_in"] = url
                else:
                    cast(dict[str, Any], p["answer"]).pop("text", None)
                    cast(dict[str, Any], p["answer"])["answer_link"] = url
                record.owe(store, "answer", rec["id"], p, f)
    else:
        kept_text = _kept_text(rec, pv["post"])
        store.setdefault("relay_posts", {})[rec["id"]] = _relay_post(store, rec, sent, url, kept_text, where)
        _forget_kept(store, rec)
        if action == "ask":
            state.settle(store, rec["id"], "waiting")
        elif pv["post"].startswith("Inquisitor: "):
            state.settle(store, rec["id"], "handled")
        else:
            state.settle(store, rec["id"], "answered")
        _cite(store, rec, req)
    warnings += [n["text"] for n in record.push_owed(store)]
    return done("posted", url=url)


def _cite(store: state.Store, rec: state.QRec, req: PreviewRequest) -> None:
    """A person's cite of a lore entry pushes a citation file (answer-service
    spec: *A person's cite of an active entry in scope pushes a citation
    file*). A cite is agreeing to a recorded answer, or declining at filter
    1 for the second reason; a question with a category gets none. Filter 1
    shows only active entries in scope, so the citation goes only to the
    lore entry filter 1 showed beside the question, rec["hit"]: another
    entry the person names may be inactive or out of scope."""
    if rec.get("has_category"):
        return
    if not (req["action"] == "agree" or (req["action"] == "decline" and req.get("reason") == 2
                                           and int(req.get("filter") or 0) == 1)):
        return
    url = req.get("recorded_in") or (rec["recorded"]["recorded_in"] if "recorded" in rec else None)
    hit = rec.get("hit")
    if url is None or hit is None or hit.get("source") != "lore-entry":
        return
    m = re.match(r"https://github\.com/([^/]+/[^/]+)/blob/[^/]+/entries/([^/]+)\.md$", url)
    shown = str(hit.get("path") or hit.get("where") or "").rsplit("/", 1)[-1].removesuffix(".md")
    repo = str(hit.get("repository") or "")
    if m and repo and m.group(1).lower() == repo.lower() and m.group(2) == shown:
        record.owe(store, "citation", rec["id"], {"lore": repo, "entry": m.group(2)})


def _post_nothing(store: state.Store, rec: state.QRec, picked: state.QRec, req: PreviewRequest,
                  pv_record: PreviewRecord, login: str | None, warnings: list[str], done: Any) -> PostResponse:
    """A confirmed decline or agreement that posts nothing: it closes the
    question and pushes its miss and handled files at once."""
    action = req["action"]
    if rec.get("agent") and action in ("decline", "agree"):
        n = 1 if action == "agree" else int(req.get("filter") or 1)
        plan = record.miss_plan(picked, login, str(n), req.get("note") or DEFAULT_SAID,
                                bool(pv_record.get("more_visible_than")), False)
        if action == "agree" and not record.recorded_before_vetting(rec, rec.get("hit")):
            warnings.append(NEWER_RECORD)
        elif isinstance(plan, str):
            warnings.append(plan)
        else:
            record.owe(store, "miss", rec["id"], plan[0], plan[1])
        _cite(store, rec, req)
    _forget_kept(store, rec)
    record.owe_handled(store, rec)
    state.settle(store, rec["id"], "closed")
    if not rec.get("no_thread") and rec.get("kind") == "message":
        rec["declined_nothing"] = True
    warnings += [n["text"] for n in record.push_owed(store)]
    return cast(PostResponse, done("posted"))
