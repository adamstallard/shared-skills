"""Polling the question sources: GitHub, Linear, Discord channels, and
questions branches. Also poll positions, ETags, the rate-limit wait, and
fetching the lore clones.

The answer mod, the Claude Code plugin that shows the answer service, asks
for a poll about 60 seconds after each poll ends, only while the answer
service is open. Each poll reads every channel that is on since its poll
position (14 days back on a channel's first poll), merges what each thread
says into the state folder, and lists each message awaiting judgement
(answer-service spec: *The answer service polls only while it is open*;
*A message awaits judgement until its turn ends*).

Standard library only.
"""

import datetime
import re
from dataclasses import dataclass
import subprocess
from pathlib import Path
from typing import Any, Literal, cast

import branches
import config
import github
import search
from common import VERSION
from formats import HandledFile, LogFile, parse
from qtext import Question, question_hash, question_text, read_tag
from service import host, record, setup, state, surfaces, threads
from service.protocol import JudgeRequest, Notice, PollResponse, QuestionView, Reply, SessionRequest, Surface

FIRST_POLL_DAYS = 14
# GitHub's largest page; a full page means another may follow.
PAGE = 100
# An item deleted or moved away is skipped for good rather than holding the
# repository's position back.
GONE = (404, 410)
# An item that fails this many polls in a row stops holding its repository
# back, and is tried again this often.
STUCK_AFTER = 3
RETRY_STUCK = datetime.timedelta(hours=1)
# The accounts of Igors, the agents igor runs, lowercased: the bot_login and
# linear_app_user_id of each `igors/<role>.yaml` file igor_accounts reads.
# Every poll empties this set and fills it again in place. Only a comment by
# one of them whose first line is igor's marker is a handback (the
# answer-service spec's first requirement).
IGOR_ACCOUNTS: set[str] = set()
_IDENTITY_KEYS = {"role", "app_id", "bot_login", "bot_user_id"}
_IDENTITY_LINE = re.compile(r"([a-z_]+):[ \t]+(.+)")
_QUOTED = re.compile(r"""(["'])([^"'\\]+)\1(?:[ \t]+#.*)?""")
# A plain value starting with one of these is refused. YAML refuses most of
# them; `-`, `?` and `:` it allows before a non-space, but no value in this
# file needs them.
_INDICATORS = tuple("\"'#&*!|>%@`{}[],?:-")
# Plain values that igor's parser, using the YAML 1.2 core schema, reads as
# a null, boolean or number rather than a string.
_NOT_STRING = re.compile(r"null|Null|NULL|~|true|True|TRUE|false|False|FALSE|[-+]?[0-9]+|0o[0-7]+|0x[0-9a-fA-F]+"
                         r"|[-+]?(\.[0-9]+|[0-9]+(\.[0-9]*)?)([eE][-+]?[0-9]+)?|[-+]?\.(inf|Inf|INF)|\.(nan|NaN|NAN)")
_MARKER = re.compile(r"(---|\.\.\.)(?:[ \t]+#.*)?")


def _scalar(raw: str) -> tuple[str, bool] | None:
    """A YAML scalar, plain or quoted, with any trailing ` # comment` cut:
    its text and whether it was quoted. None for an empty value, a quoted
    one holding a backslash or a quote, or a plain one that starts with an
    indicator or holds `: `, since igor's YAML parser might read any of
    those as something other than this text."""
    m = _QUOTED.fullmatch(raw)
    if m:
        return m.group(2), True
    plain = re.sub(r"[ \t]+#.*", "", raw)
    # A colon before a space, a tab or the end would start a nested mapping.
    nested = re.search(r":([ \t]|$)", plain) is not None
    return (plain, False) if plain and not plain.startswith(_INDICATORS) and not nested else None


def identity_accounts(role: str, text: str) -> set[str]:
    """The accounts an `igors/<role>.yaml` file names, lowercased, or none
    when the file is off igor's form. That form is one YAML document holding
    exactly: role, equal to <role> from the file's name; app_id and
    bot_user_id, plain numbers; bot_login, ending [bot]; and, optionally,
    linear_app_user_id. role, bot_login and linear_app_user_id must each be
    a value YAML reads as a string. Comment and blank lines are allowed, so
    is one `---` before the first key, and after a `...` only comments
    (answer-service spec: *An identity file names an account only in igor's
    form*)."""
    keys: dict[str, tuple[str, bool]] = {}
    started = ended = False
    for line in text.removeprefix("\ufeff").replace("\r\n", "\n").split("\n"):
        line = line.rstrip(" \t")
        # YAML's whitespace is only space and tab, not str.strip's: a line of
        # other whitespace, such as a no-break space, is content and fails
        # the key match below, so the file names no account.
        if not line.strip(" \t") or line.lstrip(" \t").startswith("#"):
            continue
        marker = _MARKER.fullmatch(line)
        if ended or (marker and marker.group(1) == "---" and (started or keys)):
            return set()
        if marker:
            started, ended = True, marker.group(1) == "..."
            continue
        m = _IDENTITY_LINE.fullmatch(line)
        value = _scalar(m.group(2)) if m else None
        if m is None or value is None or m.group(1) in keys:
            return set()
        keys[m.group(1)] = value
    if not _IDENTITY_KEYS <= set(keys) <= _IDENTITY_KEYS | {"linear_app_user_id"}:
        return set()
    numbers = all(re.fullmatch(r"[0-9]+", keys[k][0]) and not keys[k][1] for k in ("app_id", "bot_user_id"))
    linear = keys.get("linear_app_user_id")
    strings = [v for v in (keys["role"], keys["bot_login"], linear) if v is not None]
    if (keys["role"][0] != role or not numbers or not keys["bot_login"][0].endswith("[bot]")
            or any(not quoted and _NOT_STRING.fullmatch(text) for text, quoted in strings)):
        return set()
    return {v[0].lower() for v in (keys["bot_login"], linear) if v is not None}


def igor_accounts(cfg: config.Config) -> set[str]:
    """The accounts that the `igors/<role>.yaml` files name, read from each
    configured lore clone's remote-tracking default branch as its last fetch
    left it. Files below `igors/` in a subfolder don't count. A clone that
    can't be read names none, and an entry that can't be read is skipped."""
    out: set[str] = set()
    for lore in cfg.lore:
        def git(*args: str) -> str | None:
            try:
                done = subprocess.run(["git", "-C", lore.path, *args], capture_output=True, text=True,
                                      errors="replace", timeout=30)
            except (OSError, subprocess.SubprocessError):
                return None
            return done.stdout if done.returncode == 0 else None
        ref = search.default_ref(Path(lore.path)) if Path(lore.path).is_dir() else None
        if ref is None:
            continue
        names = git("ls-tree", "-z", "--name-only", ref, "igors/")
        for name in (names or "").split("\0"):
            m = re.fullmatch(r"igors/([^/]+)\.yaml", name)
            text = git("show", f"{ref}:{name}") if m else None
            if m and text is not None:
                out |= identity_accounts(m.group(1), text)
    return out

# -- who the person is ------------------------------------------------------------------------

def me(cfg: config.Config, store: state.Store) -> threads.Me:
    """The person and their relays' accounts, as setup's checks read them."""
    accounts = store.get("relay_accounts", {})
    discord = cfg.answer_service.get("discord", {}).get("user")
    relay = cfg.answer_service.get("discord", {}).get("relay", "default")

    def groups(surface: Surface, place: str | None) -> set[str] | None:
        """The person's GitHub teams; or, on Discord, their roles in the
        server of the channel whose id is place, read by the Discord relay.
        None when they can't be read (no channel, no relay, or a failed
        read), which Me.named counts as membership. With no Discord user id
        configured the person holds no role: an empty set, so no role
        mention reaches them."""
        if surface == "github":
            return github.user_teams()
        if not discord:
            return set()
        if not (place and relay):
            return None
        result, _ = host.skill_json("discord-bot", "discord_bot.py",
                                    ["--identity", relay, "roles", "--channel", place, "--user", discord])
        roles = result.get("roles") if result else None
        return {"&" + str(r) for r in cast(list[Any], roles)} if isinstance(roles, list) else None

    return threads.Me(login=github.session_login(cfg.login), linear=cfg.answer_service.get("linear", {}).get("user"),
                      discord=discord, relays={k: accounts[key] for k, key in (("github", "github"), ("linear", "linear"), ("discord", "discord-id"))
                              if key in accounts},
                      groups=groups)


# -- merging a thread's questions into the store ---------------------------------------------

def _thread_of(msg: threads.Msg, item: surfaces.Item | None, channel: str) -> state.Thread:
    t: state.Thread = {"surface": msg["surface"], "channel": channel}
    if item is not None and item.repository is not None and item.number is not None:
        t["repository"], t["number"] = item.repository, item.number
    if msg["kind"] == "review-comment":
        t["review_root"] = int(msg["reply_to"] or msg["id"])
    if msg["surface"] == "linear" and item is not None:
        t["issue"] = item.key.split(":", 1)[1]
        if item.issue_id is not None:
            t["issue_id"] = item.issue_id
        if msg["kind"] == "comment":
            t["parent"] = msg["reply_to"] or msg["id"]
    if msg["id"] != "desc":
        t["message"] = msg["id"]
    return t


def _places(cfg: config.Config) -> tuple[list[str], list[str]]:
    """The subscribed repositories and the configured lore repositories."""
    return setup.subscribed_repositories(cfg), [lore.repository for lore in cfg.lore if lore.repository]


def settle_concerns(lines: tuple[str, ...], cfg: config.Config, login: str | None) -> tuple[str, bool] | None:
    """The place the concerns lines settle, or None. They settle a place
    only when they all name the same one, and the person can write to it:
    a subscribed repository, or a configured lore repository when the line
    reads `Concerns: lore <repository>`
    (answer-service spec: *A concerns line settles what an agent's question
    concerns*)."""
    named = threads.concerns_lines(lines)
    if not named or len({(p.lower(), lore) for p, lore in named}) != 1:
        return None
    place, lore = named[0]
    repos, lores = _places(cfg)
    listed = lores if lore else repos
    if not any(place.lower() == r.lower() for r in listed) or login is None:
        return None
    if github.write_access(place, login) is not True:
        return None
    return place, lore


def _take_replies(rec: state.QRec, found: threads.Found) -> None:
    """Give a question the replies its thread's latest read pairs with it."""
    replies: list[Reply] = [{"author": r["name"], "text": "" if rec.get("has_category") else r["text"],
                             "at": r["at"], "url": r["url"]} for r in found.replies]
    # A new read of the thread can leave out a reply an earlier read paired. Keep
    # each one the person has already seen (in seen_urls).
    held = set(rec.get("seen_urls", [])) - {r["url"] for r in replies}
    rec["replies"] = sorted([r for r in rec.get("replies", []) if r["url"] in held] + replies,
                            key=lambda r: stamp(r["at"]))


def merge(store: state.Store, cfg: config.Config, person: threads.Me, found: threads.Found,
          item: surfaces.Item | None, channel: str, now: str) -> None:
    """Add or update one question a thread asks. A question from a handback that a
    newer one replaced (found.passed) becomes passed. Otherwise a stored question
    that is closed, pending, ignored or judging keeps that status, and any
    other stored question gets the status read_thread gave found."""
    qs = state.questions(store)
    rec = qs.get(found.id)
    msg = found.asked.msg
    if rec is None:
        rec: state.QRec | None = {"id": found.id, "surface": msg["surface"], "kind": "message",
               "asker": "item" if found.handback else "agent" if found.agent else "person",
               "agent": found.agent, "relayed": found.relayed, "asked_by": msg["name"],
               "asked_at": msg["at"], "url": msg["url"],
               "re_url": item.url if msg["kind"] == "description" and item is not None else msg["url"],
               "text": found.asked.text, "hash": sorted(found.asked.hashes)[0],
               "thread": _thread_of(msg, item, channel), "channel_key": channel,
               "new": True, "status": "judging", "replies": [], "chain": found.chain,
               "hashes": sorted(found.asked.hashes)}
        if found.asked.item is not None:
            rec["item"] = found.asked.item
        if found.reach == "writers":
            rec["reach_writers"] = True
        if threads.person_required(found.asked.lines):
            rec["person_required"] = True
        rel = threads.related(found.asked.lines)
        if rel:
            rec["related"] = rel
        if found.agent:
            settled = settle_concerns(found.asked.lines, cfg, person.login)
            if settled is not None:
                rec["concerns"], rec["concerns_lore"], rec["settled"] = settled[0], settled[1], True
        if found.replies_to is not None:
            rec["reply_to_relay"] = found.replies_to.msg["id"]
        qs[found.id] = rec
        if found.state == "open" and not found.passed:
            store.setdefault("judge", []).append({"message": found.id, "turn": 1})
        else:
            rec["status"] = "open"
    if found.passed:
        rec["status"] = "passed"
        store["judge"] = [j for j in store.get("judge", []) if j["message"] != found.id]
        return
    _take_replies(rec, found)
    status = rec.get("status")
    if status in ("closed", "pending", "ignored", "judging"):
        return
    if found.state == "open":
        rec["status"] = "open"
    else:
        state.settle(store, found.id, "waiting" if found.state == "waiting" else found.state)


def _request(person: threads.Me, item: surfaces.Item, found: list[threads.Found]) -> tuple[str, str] | None:
    """The question id and time of the item's review request or assignment
    when it may be a question of its own (answer-service spec: *An item
    that asks the person something is shown once*). The request or
    assignment must name the person. Each question in the description
    and the newest handback must have been answered, by a relay post naming
    it, before the request was made; when that time is unknown, neither the
    description nor the handback may ask anything. A
    later post is not enough, since it may answer the request itself. A
    `User asks: ` post answers nothing, so threads.ANSWERING leaves it
    out."""
    login = person.person(item.msgs[0]["surface"]) if item.msgs else None
    if login is None:
        return None
    lower = login.lower()
    if not any(x.lower() == lower for x in item.requested + item.assignees):
        return None
    at = item.request_at.get(lower, "")
    earlier = [p for p in (threads.relay_post(m, person) for m in item.msgs if m["at"] < at)
               if p is not None and p.prefix in threads.ANSWERING]
    own = [f for f in found if (f.asked.msg["kind"] == "description" or f.handback) and not f.passed]
    if not all(any(threads._names(p, f, item.url)  # pyright: ignore[reportPrivateUsage]
                   for p in earlier) for f in own):
        return None
    return f"{item.key}:request:{at or 'first'}", at


def _merge_item(store: state.Store, item: surfaces.Item, found: threads.Found, channel: str, now: str) -> None:
    """Add or update an item question. Its state comes from the relay posts
    about it."""
    qs = state.questions(store)
    rec = qs.get(found.id)
    if rec is None:
        desc = item.msgs[0]
        rec: state.QRec | None = {"id": found.id, "surface": desc["surface"], "kind": "item", "asker": "person", "agent": False,
               "asked_by": desc["name"], "asked_at": now, "url": item.url, "re_url": item.url,
               "text": desc["text"], "hash": "", "thread": _thread_of(desc, item, channel),
               "channel_key": channel, "new": True, "status": "open", "replies": []}
        qs[found.id] = rec
    _take_replies(rec, found)
    if found.post is None or rec.get("status") in ("closed", "pending"):
        return
    if found.state == "open":
        rec["status"] = "open"
    else:
        state.settle(store, found.id, found.state)


def poll_github(store: state.Store, cfg: config.Config, person: threads.Me, notices: list[Notice],
                now: datetime.datetime) -> None:
    """Read each subscribed repository since its poll position, with each
    list's ETag. A rate-limit refusal stops every GitHub request until the
    reset, keeping every poll position and ETag (answer-service spec: *The
    poll reads every GitHub question source*)."""
    if _waiting(store, "rate_limited_until", now) or person.login is None:
        return
    repos: list[str] = []
    for surface, cid in setup.channels(cfg):
        if surface != "github" or not setup.is_on(store, "github", cid):
            continue
        if "/" in cid:
            repos.append(cid)
        else:
            code, out, _ = github.run_gh(["repo", "list", cid, "--limit", "1000", "--json", "nameWithOwner",
                                          "--jq", ".[].nameWithOwner"])
            repos += [r for r in out.split("\n") if r] if code == 0 else []
            if code != 0 and not _take_spent(store, notices, False):
                notices.append({"kind": "check-failed", "text": f"the repositories of {cid} could not be listed"})
    positions = dict(store.get("positions", {}))
    etags = dict(store.get("etags", {}))
    reads: list[tuple[str, surfaces.Item]] = []
    polled: set[str] = set()
    # Stuck items read again this poll. A rate limit later in the poll stops
    # the merge, so these items are removed from `stuck` only at the end of
    # the poll, once their reads are merged.
    recovered: list[str] = []
    for repo in dict.fromkeys(repos):
        key = f"github:{repo}"
        since = positions.get(key) or state.iso(now - datetime.timedelta(days=FIRST_POLL_DAYS))
        numbers: set[int] = set()
        newest = since
        whole = True
        fresh_etags: dict[str, str] = {}
        for path in (f"repos/{repo}/issues?state=all&since={since}&per_page=100",
                     f"repos/{repo}/issues/comments?since={since}&per_page=100",
                     f"repos/{repo}/pulls/comments?since={since}&per_page=100"):
            page = 1
            while True:
                paged = path if page == 1 else f"{path}&page={page}"
                answer = surfaces.gh_get(paged, etags.get(path) if page == 1 else None)
                if answer.reset is not None:
                    _rate_limited(store, notices, answer.reset)
                    return
                if answer.status == 304:
                    break
                body: Any = answer.body
                if answer.status != 200 or not isinstance(body, list):
                    notices.append({"kind": "check-failed", "text": f"GitHub could not be read for {repo} "
                                                                    f"({answer.status})"})
                    whole = False
                    break
                if page == 1 and answer.etag:
                    fresh_etags[path] = answer.etag
                entries = cast(list[Any], body)
                for obj in entries:
                    o = cast(dict[str, Any], obj)
                    url = str(o.get("issue_url") or o.get("pull_request_url") or o.get("url") or "")
                    tail = url.rstrip("/").split("/")[-1]
                    if tail.isdigit():
                        numbers.add(int(tail))
                    stamp = str(o.get("updated_at") or o.get("created_at") or "")
                    newest = max(newest, stamp)
                if len(entries) < PAGE:
                    break
                page += 1
        stuck = store.setdefault("stuck", {})
        numbers |= {s["number"] for s in stuck.values() if s["repository"] == repo and s["retry_at"] is not None
                    and s["retry_at"] <= state.iso(now)}
        for n in sorted(numbers):
            name = f"{repo}#{n}"
            held = stuck.get(name)
            if held is not None and held["retry_at"] is not None and held["retry_at"] > state.iso(now):
                continue
            item = surfaces.github_item(repo, n)
            if isinstance(item, surfaces.GhAnswer):
                if item.reset is not None:
                    _rate_limited(store, notices, item.reset)
                    return
                if item.status in GONE:
                    stuck.pop(name, None)
                elif not _failed_again(stuck, name, repo, n, f"GitHub could not read {name} ({item.status})",
                                       notices, now):
                    whole = False
                continue
            if name in stuck:
                recovered.append(name)
            reads.append((key, item))
        if whole:
            positions[key] = newest
            etags.update(fresh_etags)
            polled.add(key)
    for key, item in reads:
        take_item(store, cfg, person, item, key, state.iso(now))
    for name in recovered:
        store.get("stuck", {}).pop(name, None)
    store["positions"], store["etags"] = positions, etags
    for key in polled:
        store.setdefault("last_poll", {})[key] = state.iso(now)


def _failed_again(stuck: dict[str, state.Stuck], name: str, place: str, n: int, failed: str,
                  notices: list[Notice], now: datetime.datetime) -> bool:
    """Count one more failed read of an item (a GitHub item, a Linear issue
    or a Discord thread). True once it has failed STUCK_AFTER polls in a row: it is then
    skipped, so its place's poll position moves past it, and tried again
    every RETRY_STUCK; a read that succeeds brings it back."""
    held = stuck.setdefault(name, {"repository": place, "number": n, "failures": 0, "retry_at": None})
    held["failures"] += 1
    if held["failures"] < STUCK_AFTER:
        notices.append({"kind": "check-failed", "text": failed})
        return False
    if held["retry_at"] is None:
        notices.append({"kind": "check-failed",
                        "text": f"{failed} on {STUCK_AFTER} polls in a row: it is skipped and tried again every "
                                f"hour"})
    held["retry_at"] = state.iso(now + RETRY_STUCK)
    return True


def _waiting(store: state.Store, key: Literal["rate_limited_until", "graphql_limited_until"],
             now: datetime.datetime) -> bool:
    """Whether a spent budget of GitHub's has not reset yet. Forgets one that has."""
    t = state.parse_iso(store.get(key) or "")
    if t is not None and t > now:
        return True
    store[key] = None
    if key == "rate_limited_until":
        store["rate_told"] = False
    return False


def _take_spent(store: state.Store, notices: list[Notice], own: bool) -> set[str]:
    """GitHub's hourly budgets that are used up. For each, store its reset,
    which the reads using that budget wait for, and tell the person once.
    own: ask only about the REST budget of the person's own gh login, for a
    login that could not be read."""
    resets = {name: state.iso(datetime.datetime.fromtimestamp(at, datetime.timezone.utc))
              for name, at in github.spent_budgets(own).items() if name == "core" or not own}
    if "core" in resets:
        # A wait that is over must not keep this one from being told.
        _waiting(store, "rate_limited_until", state.now())
        _rate_limited(store, notices, resets["core"])
    if "graphql" in resets and store.get("graphql_limited_until") != resets["graphql"]:
        store["graphql_limited_until"] = resets["graphql"]
        notices.append({"kind": "rate-limit",
                        "text": f"GitHub's hourly GraphQL limit is used up: the questions branches are not read, "
                                f"and a subscribed owner's repositories not polled, until {resets['graphql']}."})
    return set(resets)


def _rate_limited(store: state.Store, notices: list[Notice], reset: str) -> None:
    """Stop polling GitHub until its rate limit resets, telling the person once."""
    store["rate_limited_until"] = reset
    if not store.get("rate_told"):
        store["rate_told"] = True
        notices.append({"kind": "rate-limit",
                        "text": f"GitHub refused a poll for its rate limit: GitHub is not polled until {reset}."})


def take_item(store: state.Store, cfg: config.Config, person: threads.Me, item: surfaces.Item,
              channel: str, now: str) -> None:
    """Merge every question an issue or pull request asks."""
    login = person.person(item.msgs[0]["surface"]) if item.msgs else None
    assignee_is_me = login is not None and any(a.lower() == login.lower() for a in item.assignees)

    def read(requests: list[tuple[str, str]], closed: list[str]) -> list[threads.Found]:
        return threads.read_thread(item.key, item.msgs, person, IGOR_ACCOUNTS, assignee_is_me, item.url,
                                   requests=requests, closed=closed)
    found = read([], [])
    prefix = f"{item.key}:request:"
    known = [(qid, "" if qid == f"{prefix}first" else qid.removeprefix(prefix))
             for qid in state.questions(store) if qid.startswith(prefix)]
    stored = [r for r in known if state.questions(store)[r[0]].get("status") != "closed"]
    closed = [at for qid, at in known if (qid, at) not in stored]
    request = _request(person, item, found)
    new = [request] if request is not None and request[0] not in state.questions(store) else []
    if known or new:
        found = read(stored + new, closed)
        if new and any((f.asked.msg["kind"] == "description" or f.handback) and not f.passed
                       and not f.id.startswith(prefix) and f.state in ("open", "waiting") for f in found):
            found = read(stored, closed)
    for f in found:
        if f.id.startswith(prefix):
            _merge_item(store, item, f, channel, now)
        else:
            merge(store, cfg, person, f, item, channel, now)


def poll_linear(store: state.Store, cfg: config.Config, person: threads.Me, notices: list[Notice],
                now: datetime.datetime) -> None:
    # Membership decides what is shown, so each poll checks it for every
    # subscribed team, even one whose relay checks turned it off. Items are
    # read only for a team the relay checks allow.
    teams = [cid for s, cid in setup.channels(cfg) if s == "linear"]
    if not teams or cfg.login is None:
        return
    from service import relay as relays
    relay = cfg.answer_service.get("linear", {}).get("relay")
    positions = store.setdefault("positions", {})
    named = store.setdefault("named_teams", {})
    for team in teams:
        before = store.get("checks", {}).get(setup.member_key(team))
        if not setup.check_member(store, cfg, team):
            check = store.get("checks", {}).get(setup.member_key(team))
            why = check.get("fix", "") if check else ""
            relays.hold_returned(store, team)
            # The team is named in a notice when the reason changes, not at
            # every poll. What was named is kept apart from the check, which
            # setup's status also writes without telling the person.
            if named.get(team) != why:
                named[team] = why
                notices.append({"kind": "channel-off", "text": f"Linear team {team} is not read: {why}"})
            continue
        # Membership is back if the last check failed, or if the team was
        # named and setup's status has run the check since.
        if named.pop(team, None) is not None or before is None or before["ok"] is not True:
            relays.return_pending(store, "check")
        if not setup.relay_on(store, "linear", team):
            continue
        channel = f"linear:{team}"
        floor = state.iso(now - datetime.timedelta(days=FIRST_POLL_DAYS))
        since = positions.get(channel) or floor, positions.get(f"{channel}:comments") or floor
        seen = store.setdefault("linear_seen", {})
        changes = surfaces.linear_changes(team, since, seen.get(channel, {}), relay)
        read = changes if isinstance(changes, str) else _read_linear(store, channel, changes.ids, relay, now)
        if isinstance(changes, str) or isinstance(read, str):
            notices.append({"kind": "check-failed", "text": f"Linear team {team} could not be read: {read}"})
            continue
        items, failed = read
        stuck = store.setdefault("stuck", {})
        whole = True
        for issue, why in failed.items():
            name = f"linear:{changes.ids[issue]}"
            if not _failed_again(stuck, name, channel, 0, f"Linear issue {changes.ids[issue]} could not be read: {why}",
                                 notices, now):
                whole = False
            stuck[name]["issue"] = issue
        for item in items:
            for old in {r.get("thread", {}).get("issue", "") for r in state.questions(store).values()
                        if item.issue_id is not None and r["surface"] == "linear"
                        and r.get("channel_key") != channel and r.get("thread", {}).get("issue_id") == item.issue_id}:
                issue_moved(store, old, notices)
            take_item(store, cfg, person, item, channel, state.iso(now))
        if whole:
            positions[channel], positions[f"{channel}:comments"] = changes.positions
            seen[channel] = changes.seen
            store.setdefault("last_poll", {})[channel] = state.iso(now)


def _read_linear(store: state.Store, channel: str, ids: dict[str, str], relay: str | None,
                 now: datetime.datetime) -> tuple[list[surfaces.Item], dict[str, str]] | str:
    """A Linear team's changed issues read whole, and those that could not
    be, or why Linear could not be read. Stuck issues due a retry are added
    to `ids` and read, and those not yet due left out. One that is read, or that Linear
    no longer gives for the team, is stuck no more, and the failure count of
    one this poll did not list starts over."""
    stuck = store.setdefault("stuck", {})
    held = {s.get("issue", ""): (name, s["retry_at"]) for name, s in stuck.items() if s["repository"] == channel}
    due = {i: name.split(":", 1)[1] for i, (name, at) in held.items() if at is not None and at <= state.iso(now)}
    waiting = {i for i, (_, at) in held.items() if at is not None and i not in due}
    ids.update(due)
    wanted = [i for i in ids if i not in waiting]
    read = surfaces.linear_items(wanted, channel.split(":", 1)[1], relay)
    if not isinstance(read, str):
        for i, (name, _) in held.items():
            if i not in waiting and i not in read[1]:
                stuck.pop(name, None)
    return read


def poll_unsubscribed(store: state.Store, cfg: config.Config, notices: list[Notice]) -> None:
    """Read which unsubscribed Linear teams the person is not in, tell them
    of each newly found one, and make pending again each returned answer in
    a hidden team."""
    from service import relay as relays
    for team in setup.check_unsubscribed(store, cfg):
        notices.append({"kind": "channel-off", "text": f"Linear team {team}'s questions are hidden: "
                                                       "you are not a member of it"})
    for team in store.get("left_teams", {}):
        if setup.hidden_team(store, cfg, team):
            relays.hold_returned(store, team)


# How many messages a Discord read asks for, left-out items counted, and how
# many pages a poll reads in one place, the latest included.
READ_PAGE = 100
MAX_PAGES = 10
# What a relay post's prefix makes of the question it names.
SETTLES: dict[str, state.Status] = {"User says: ": "answered", "Recorded answer: ": "answered",
                                    "Inquisitor: ": "handled", "User asks: ": "waiting"}
# The statuses a later message can no longer change. A question with any
# other status is in play.
OUT_OF_PLAY = ("answered", "handled", "closed", "passed", "ignored")


def snowflake(mid: str) -> int:
    """A Discord id as a number: ids grow with time."""
    return int(mid) if mid.isdigit() else 0


def made(mid: str) -> datetime.datetime:
    """When a Discord id was made: its bits above the lowest 22 count the
    milliseconds since 2015
    (https://discord.com/developers/docs/reference#snowflakes)."""
    return datetime.datetime(2015, 1, 1, tzinfo=datetime.timezone.utc) + datetime.timedelta(
        milliseconds=snowflake(mid) >> 22)


@dataclass(frozen=True)
class Read:
    """A Discord place's new messages, oldest first; top: the newest item's
    id, new or not, readable or not, which the next read goes back to; cut:
    the read stopped at MAX_PAGES with new messages left unread; started:
    the threads started on any message read, even one seen before."""

    msgs: list[threads.Msg]
    top: str | None
    cut: bool
    started: list[str]


def read_new(relay: str, cid: str, where: str | None, after: str | None, floor: datetime.datetime | None,
             keep: frozenset[str] = frozenset()) -> Read | str:
    """A Discord place's messages newer than the message whose id is
    `after`, read by paging back from the latest; or why the place could not
    be read. With no message seen there yet (`after` None), it reads back to
    the date `floor`, taking ids in `keep` whatever their age."""
    page = surfaces.discord_read(relay, cid, where)
    if isinstance(page, str):
        return page
    got = {m["id"]: m for m in page}
    newest = surfaces.newest(page)
    cut = False
    for n in range(MAX_PAGES):
        before = surfaces.older(page)
        if before is None or (after is not None and snowflake(before) <= snowflake(after)) or (
                floor is not None and made(before) < floor):
            break
        if n == MAX_PAGES - 1:
            cut = True
            break
        page = surfaces.discord_page(relay, cid, where, before)
        if isinstance(page, str):
            return page
        for m in page:
            got.setdefault(m["id"], m)
    new = [m for m in got.values() if (after is None or snowflake(m["id"]) > snowflake(after))
           and (floor is None or stamp(m["at"]) >= floor or m["id"] in keep)]
    ids = list(got) if newest is None else [*got, newest]
    top = max(ids, key=snowflake) if ids else None
    return Read(sorted(new, key=lambda m: (stamp(m["at"]), snowflake(m["id"]))), top, cut,
                [m["thread"] for m in got.values() if "thread" in m])


def post_questions(store: state.Store, channel: str, m: threads.Msg, p: threads.RelayPost) -> list[str]:
    """The questions a Discord relay post names: by its Re line, by replying
    to their message, or, with neither, by being in the thread started on
    their message (Discord gives no way to reply to a thread's starter from
    inside the thread). For a message listing several questions, only the
    one with the post's item number."""
    qs = [r for r in state.questions(store).values() if r.get("channel_key") == channel]
    if p.re_url is not None:
        hits = [r for r in qs if threads.url_key(r.get("url", "")) == threads.url_key(p.re_url)]
    elif m["reply_to"] is not None:
        hits = [r for r in qs if r.get("thread", {}).get("message") == m["reply_to"]]
    else:
        hits = [r for r in qs if r.get("thread", {}).get("starter_channel")
                and r.get("thread", {}).get("channel") == m.get("place")]
    return [r["id"] for r in hits if r.get("item") == p.number]


def places_of(rec: state.QRec) -> list[str]:
    """Where a Discord question is read: its thread, then its other places."""
    return [str(rec.get("thread", {}).get("channel", "")), *rec.get("also_read", [])]


def thread_reply(store: state.Store, rec: state.QRec, m: threads.Msg, person: threads.Me) -> bool:
    """Whether a later message in one of a Discord question's places is a
    reply the person has to see before a post: never a relay or automatic
    post. In a thread, every other message is. In a channel, only one
    replying to its message or to a relay post about it, or mentioning the
    asker."""
    asked = rec.get("thread", {}).get("message", "")
    later = (snowflake(m["id"]) > snowflake(asked) if asked.isdigit() and m["id"].isdigit()
             else stamp(m["at"]) > stamp(rec.get("asked_at", "")))
    if not (m.get("place") in places_of(rec) and later and m["id"] != asked and m["url"] != rec.get("url")
            and not threads.is_relay(m, person) and not (m["bot"] and m["text"].startswith(threads.AUTOMATIC))):
        return False
    to = m["reply_to"] or ""
    post = store.get("discord_posts", {}).get(to)
    if (to and to == asked) or (post is not None and post["question"] == rec["id"]):
        return True
    if m.get("place") == rec.get("channel_key", ":").split(":", 1)[1]:
        return bool(rec.get("asker_id")) and rec.get("asker_id") in m["mentions"]
    return True


def reply_of(m: threads.Msg, rec: state.QRec) -> Reply:
    return {"author": m["name"], "text": "" if rec.get("has_category") else m["text"], "at": m["at"],
            "url": m["url"]}


def poll_discord(store: state.Store, cfg: config.Config, person: threads.Me, notices: list[Notice],
                 now: datetime.datetime) -> None:
    """Add each Discord channel's and thread's messages newer than the last
    one read there. The record is the truth: a known question changes only
    by a new message (a relay post naming it, the asker's reply, its thread
    starting), never by what a page lacks."""
    relay = cfg.answer_service.get("discord", {}).get("relay")
    if not relay:
        return
    seen_ids = store.setdefault("discord_seen", {})
    stuck = store.setdefault("stuck", {})
    for surface, cid in setup.channels(cfg):
        if surface != "discord" or not setup.is_on(store, "discord", cid):
            continue
        channel = f"discord:{cid}"
        qs = state.questions(store)
        floor = now - datetime.timedelta(days=FIRST_POLL_DAYS)
        known = frozenset(str(r.get("thread", {}).get("message", "")) for r in qs.values()
                          if r.get("channel_key") == channel)
        reads: dict[str | None, Read] = {}
        got = read_new(relay, cid, None, seen_ids.get(cid), None if cid in seen_ids else floor)
        if isinstance(got, str):
            notices.append({"kind": "check-failed", "text": f"Discord channel {cid} could not be read: {got}"})
            continue
        reads[None] = got
        # Besides the channel's active threads, the poll reads threads whose last
        # read failed, hourly once stuck, the threads of questions still in play,
        # and threads started on the messages it read, since Discord may have
        # archived any of them.
        due = [name.rsplit("/", 1)[1] for name, s in stuck.items() if s["repository"] == channel
               and (s["retry_at"] or "") <= state.iso(now)]
        homes = [p for r in qs.values() if r.get("channel_key") == channel and r.get("status") not in OUT_OF_PLAY
                 for p in places_of(r) if p and p != cid]
        active = surfaces.discord_threads(relay, cid)
        new: dict[str | None, list[threads.Msg]] = {None: got.msgs}
        whole = True
        if isinstance(active, str):
            notices.append({"kind": "check-failed",
                            "text": f"The active threads of Discord channel {cid} could not be listed: {active}"})
            active, whole = [], False
        thread_ids = list(dict.fromkeys([*active, *got.started, *due, *homes]))
        gone: set[str] = set()
        for where in thread_ids:
            name = f"discord:{cid}/{where}"
            held = stuck.get(name)
            if held is not None and (held["retry_at"] or "") > state.iso(now):
                continue
            got = read_new(relay, cid, where, seen_ids.get(where), None if where in seen_ids else floor, known)
            if isinstance(got, str):
                msgs = got
                if surfaces.thread_gone(where, msgs):
                    gone.add(where)
                    stuck.pop(name, None)
                    seen_ids.pop(where, None)
                    _thread_deleted(store, channel, cid, where, notices)
                elif not _failed_again(stuck, name, channel, snowflake(where),
                                       f"Discord thread {where} in channel {cid} could not be read: {msgs}",
                                       notices, now):
                    whole = False
                continue
            stuck.pop(name, None)
            reads[where] = got
            # A thread's starter message belongs to the channel, so its copy
            # read in the thread gets the channel's form of its link.
            new[where] = [cast(threads.Msg, {**m, "url": f"discord:{cid}/{m['id']}"})
                          if m.get("thread") == where and m["url"] == f"discord:{where}/{m['id']}" else m
                          for m in got.msgs]
        _take_discord(store, cfg, person, cid, new, gone, now)
        for where, got in reads.items():
            place = where or cid
            if got.top is not None and snowflake(got.top) > snowflake(seen_ids.get(place, "")):
                seen_ids[place] = got.top
            if got.cut:
                notices.append({"kind": "check-failed",
                                "text": f"Discord {'thread ' + where if where else 'channel ' + cid} had more than "
                                        f"{MAX_PAGES * READ_PAGE} messages since the last poll; the older ones were "
                                        f"not read"})
        if whole:
            store.setdefault("last_poll", {})[channel] = state.iso(now)


def _take_discord(store: state.Store, cfg: config.Config, person: threads.Me, cid: str,
                  new: dict[str | None, list[threads.Msg]], gone: set[str], now: datetime.datetime) -> None:
    """Apply one Discord channel's new messages, by place, to the record."""
    channel = f"discord:{cid}"
    posts = store.setdefault("discord_posts", {})
    qs = state.questions(store)
    every = sorted({m["id"]: m for msgs in new.values() for m in msgs}.values(),
                   key=lambda m: (stamp(m["at"]), snowflake(m["id"])))
    taken: set[str] = set()
    relayed = [(m, p) for m in every if (p := threads.relay_post(m, person)) is not None]

    def batch(qid: str) -> list[tuple[str, str]]:
        """Every relay post in this poll naming the question, recorded yet or
        not. It is worked out at each call, not up front, so that a thread
        this poll started is known by then."""
        return [(p.prefix, m["at"]) for m, p in relayed if qid in post_questions(store, channel, m, p)]
    # Known questions change only by new messages.
    for m in every:
        p = threads.relay_post(m, person)
        if p is not None:
            if m["id"] in posts:
                taken.add(m["id"])
                continue
            for qid in post_questions(store, channel, m, p):
                posts[m["id"]] = {"question": qid, "prefix": p.prefix, "at": m["at"], "place": m.get("place", cid),
                                  "url": m["url"], "text": m["text"] if not qs[qid].get("has_category") else p.prefix}
                # A question closed, pending or ignored keeps its status. One
                # being judged takes the post's status when its judging ends.
                if qs[qid].get("status") not in ("closed", "pending", "ignored", "judging") and p.prefix in SETTLES:
                    state.settle(store, qid, SETTLES[p.prefix])
                taken.add(m["id"])
            continue
        asked = _paired(posts, qs, person, cid, m)
        rec = qs.get(asked["question"]) if asked is not None else None
        # The prefix and asker checks come first, since finding the posts
        # that name the question scans the whole store.
        if (asked is not None and rec is not None and asked["prefix"] == "User asks: " and (
                person.same(m["author"], rec.get("asker_id")) or (not rec.get("asker_id")
                                                                 and m["name"] == rec.get("asked_by")))
                and threads.asks_answer(asked["at"], m["at"], [
                    *((p["prefix"], p["at"]) for p in posts.values() if p["question"] == rec["id"]),
                    *batch(rec["id"])])):
            # The asker's answer to a `User asks: ` post goes with its question.
            if all(r["url"] != m["url"] for r in rec.get("replies", [])):
                rec.setdefault("replies", []).append(reply_of(m, rec))
            rec["answered_at"] = max(rec.get("answered_at", m["at"]), m["at"], key=stamp)
            if rec.get("status") == "waiting":
                rec["status"] = "open"
            taken.add(m["id"])
            continue
        for rec in qs.values():
            t = rec.get("thread", {})
            if rec.get("channel_key") != channel or t.get("message") != m["id"]:
                continue
            taken.add(m["id"])
            started = m.get("thread")
            if started and started not in gone and m.get("place") == started and t.get("channel") != started:
                # A thread started on its message is where it is answered now.
                t["channel"], t["starter_channel"] = started, cid
                rec["also_read"] = sorted((set(rec.get("also_read", [])) | {cid}) - {started})
    # New questions.
    found: dict[str, tuple[threads.Found, surfaces.Item, str]] = {}
    places: dict[str, set[str]] = {}
    # The thread started on each question's message, from any copy that knows it.
    started_on: dict[str, str] = {}
    for where, msgs in new.items():
        place = where or cid
        fresh = [m for m in msgs if m["id"] not in taken]
        if not fresh:
            continue
        item = surfaces.Item(f"discord:{place}", "", [*_context(store, person, place), *fresh])
        ids = {m["id"] for m in fresh}
        askers = {pid: qs[p["question"]].get("asker_id", "") for pid, p in posts.items()
                  if p["place"] == place and p["question"] in qs}
        elsewhere = [m for m in every if m.get("place", cid) != place and threads.relay_post(m, person) is not None]
        for f in threads.read_thread(item.key, item.msgs, person, IGOR_ACCOUNTS, False, "", where is not None,
                                     askers, elsewhere):
            if f.asked.msg["id"] not in ids or f.id in qs:
                continue
            home = f.asked.msg.get("thread") or place
            if home in gone:
                home = cid
            found[f.id] = _joined(found[f.id], (f, item, home)) if f.id in found else (f, item, home)
            places.setdefault(f.id, set()).add(place)
            if "thread" in f.asked.msg:
                started_on[f.id] = f.asked.msg["thread"]
    for f, item, home in found.values():
        merge(store, cfg, person, f, item, channel, state.iso(now))
        rec = qs.get(f.id)
        if rec is None:
            continue
        rec["asker_id"] = f.asked.msg["author"]
        answers = [r["at"] for r in f.replies if r["author"] == f.asked.msg["author"]]
        if answers:
            rec["answered_at"] = max(answers, key=stamp)
        t = rec.setdefault("thread", {})
        t["channel"] = home
        if home != cid and started_on.get(f.id) == home:
            t["starter_channel"] = cid
            places[f.id].add(cid)
        others = places[f.id] - {home}
        if others:
            rec["also_read"] = sorted(others)
        if f.post is not None and f.post.msg["id"] not in posts:
            posts[f.post.msg["id"]] = {"question": f.id, "prefix": f.post.prefix, "at": f.post.msg["at"],
                                       "place": f.post.msg.get("place", cid), "url": f.post.msg["url"],
                                       "text": f.post.prefix if rec.get("has_category") else f.post.msg["text"]}
    # Later messages in a question's places are recorded in thread_replies,
    # which hold its next post until the person has seen them.
    for m in every:
        if m["id"] in taken:
            continue
        for rec in qs.values():
            if (rec.get("channel_key") == channel and rec.get("status") not in OUT_OF_PLAY
                    and thread_reply(store, rec, m, person)
                    and all(r["url"] != m["url"] for r in [*rec.get("replies", []), *rec.get("thread_replies", [])])):
                rec.setdefault("thread_replies", []).append(reply_of(m, rec))


def _paired(posts: dict[str, state.DiscordPost], qs: dict[str, state.QRec], person: threads.Me, cid: str,
            m: threads.Msg) -> state.DiscordPost | None:
    """The recorded relay post a Discord message replies to, read as
    threads.read_thread reads it: the post its reply link names, or, with no
    reply link, in a thread, the latest post before it there about one of
    its author's questions."""
    if m["reply_to"] is not None:
        return posts.get(m["reply_to"])
    if m.get("place", cid) == cid:
        return None

    def asked_by_author(p: state.DiscordPost) -> bool:
        rec = qs.get(p["question"])
        return rec is not None and (person.same(m["author"], rec.get("asker_id")) or (
            not rec.get("asker_id") and m["name"] == rec.get("asked_by")))
    return max((p for p in posts.values() if p["place"] == m.get("place") and stamp(p["at"]) < stamp(m["at"])
                and asked_by_author(p)), key=lambda p: stamp(p["at"]), default=None)


def _context(store: state.Store, person: threads.Me, place: str) -> list[threads.Msg]:
    """The relay posts recorded in a Discord place, as messages, so a new
    reply to one is read as replying to it."""
    relay = person.relay("discord") or ""
    return [{"surface": "discord", "id": pid, "url": p["url"], "author": relay, "name": relay, "bot": True,
             "crosspost": False, "text": p["text"] if p["text"].startswith(p["prefix"]) else p["prefix"] + p["text"],
             "at": p["at"], "reply_to": None, "mentions": [], "kind": "message", "place": place}
            for pid, p in store.get("discord_posts", {}).items() if p["place"] == place]


def _thread_deleted(store: state.Store, channel: str, cid: str, thread: str, notices: list[Notice]) -> None:
    """A deleted Discord thread is no place of its channel's questions any
    more: a message's own thread gives its question back to the channel, and
    a question asked inside the thread leaves the queue, posting nothing."""
    for r in state.questions(store).values():
        if r.get("channel_key") != channel:
            continue
        if thread in r.get("also_read", []):
            r["also_read"] = [x for x in r.get("also_read", []) if x != thread]
        t = r.get("thread", {})
        if t.get("channel") != thread:
            continue
        if t.get("starter_channel") == cid:
            t["channel"] = cid
            t.pop("starter_channel")
            r["also_read"] = [x for x in r.get("also_read", []) if x != cid]
        elif r.get("status") not in OUT_OF_PLAY:
            _leave_queue(store, r)
            notices.append({"kind": "check-failed",
                            "text": f"A question's Discord thread was deleted, so it left the queue: {r.get('url', '')}"})


def _leave_queue(store: state.Store, rec: state.QRec) -> None:
    """Close a question whose thread was deleted or whose issue moved,
    dropping its pending answer."""
    store.get("pending", {}).pop(rec["id"], None)
    store["judge"] = [j for j in store.get("judge", []) if j["message"] != rec["id"]]
    state.settle(store, rec["id"], "closed")


def issue_moved(store: state.Store, issue: str, notices: list[Notice]) -> None:
    """Take every question of a Linear issue that moved to another team out
    of the queue, posting nothing, and tell the person once. issue: the
    identifier the issue had in the team its questions were asked in."""
    left = [r for r in state.questions(store).values()
            if r["surface"] == "linear" and r.get("thread", {}).get("issue") == issue
            and r.get("status") not in OUT_OF_PLAY]
    for r in left:
        _leave_queue(store, r)
    if left:
        notices.append({"kind": "check-failed", "text": f"Linear issue {issue} moved to another team, so its "
                                                        f"questions left the queue: {left[0].get('url', '')}"})


def _joined(first: tuple[threads.Found, surfaces.Item, str],
            later: tuple[threads.Found, surfaces.Item, str]) -> tuple[threads.Found, surfaces.Item, str]:
    """One Discord question read in two places, as one copy. The copy whose
    relay post is latest sets its state. The first copy read keeps the
    thread it is answered in, unless only the later copy knows a thread was
    started on its message. The replies from both places attach."""
    f, g = first[0], later[0]
    home = later[2] if "thread" in g.asked.msg and "thread" not in f.asked.msg else first[2]
    def at(x: threads.Found) -> str:
        return x.post.msg["at"] if x.post is not None else ""
    lead = g if at(g) > at(f) else f
    urls = {m["url"] for m in f.replies}
    lead.replies = f.replies + [m for m in g.replies if m["url"] not in urls]
    return lead, first[1], home


def stamp(at: str) -> datetime.datetime:
    """A message's time, compared as a time rather than as text, since
    Discord writes fractions of a second and an offset."""
    try:
        return datetime.datetime.fromisoformat(at.replace("Z", "+00:00"))
    except ValueError:
        return datetime.datetime.min.replace(tzinfo=datetime.timezone.utc)


def _tags(question: str, person: threads.Me) -> bool:
    """Whether a logged question's tag lines name the person: their GitHub
    login, a team they are in, or a team whose members can't be read. The
    last counts because a missed mention leaves a question unanswered
    (answer-service spec: *A team or role mention reaches its members*).
    In a log file a Discord or Linear tag names no one, since the person
    is matched by their GitHub login alone."""
    tags = (read_tag(line) for line in question.split("\n")[1:])
    return any(person.named(tag.name, "github") for tag in tags if tag is not None and tag.kind == "github")


# -- questions branches ---------------------------------------------------------------------------

def poll_branches(store: state.Store, cfg: config.Config, person: threads.Me, notices: list[Notice],
                  now: datetime.datetime) -> None:
    """Read the questions branch of every subscribed repository, of every
    repository of a subscribed owner, and of every lore repository. An
    unanswered log file tagging the person attaches to the thread question
    its asked_in links, or else is a question of its own. A log file that a
    decision answer names is answered. A handled file closes the file it
    names
    (answer-service spec: *A log file follows the thread message its
    asked_in links*; *A log file with no followed link is judged on its
    own*; *A handled file closes a questions-branch question*). No branch
    is read while one of GitHub's hourly budgets is known to be used up."""
    if person.login is None:
        return
    if _waiting(store, "rate_limited_until", now) or _waiting(store, "graphql_limited_until", now):
        return
    repos, lores = _places(cfg)
    qs = state.questions(store)
    read = {r.lower(): r for r in [*repos, *lores]}
    for owner in setup.subscribed_owners(cfg):
        found = branches.with_branch(owner)
        if found is None:
            if _take_spent(store, notices, False):
                return
            notices.append({"kind": "check-failed",
                            "text": f"the questions branches of {owner}'s repositories could not be listed"})
        for r in found or []:
            read.setdefault(r.lower(), r)
    for branch in read.values():
        files = branches.list_files(branch)
        if files is None:
            if _take_spent(store, notices, False):
                return
            notices.append({"kind": "check-failed", "text": f"the questions branch of {branch} could not be read"})
            continue
        lore = branch in lores
        parsed = [(f.path, parse(f.path, f.content, lore)) for f in files]
        closed = {p.closes for _, p in parsed if isinstance(p, HandledFile)}
        answerers: dict[str, set[str]] = {}
        for _, p in parsed:
            if isinstance(p, LogFile) and p.answer is not None and p.answer.authority == "decision":
                for n in p.answer.answers:
                    answerers.setdefault(n, set()).add(p.answer.answered_by.lower())
        named = set(answerers)
        for path, p in parsed:
            if not isinstance(p, LogFile) or p.answer is not None:
                continue
            name = path.rsplit("/", 1)[-1]
            ref: state.FileRef = {"branch": branch, "path": path, "lore": lore, "repository": p.repository,
                                  "asked_from": p.asked_from, "asked_in": p.asked_in}
            fid = f"file:{branch}:{path}"
            holders = [r for r in qs.values() if any(f["path"] == path and f["branch"] == branch
                                                     for f in r.get("files", []))]
            if name in closed:
                # A handled file closing this file settles the file's own
                # question only. A thread copy holding the file is a question
                # of its own and keeps the file in its list, so answering that
                # copy still pushes a log file naming the file.
                if fid in qs:
                    state.settle(store, fid, "closed")
                continue
            if name in named:
                if fid in qs and qs[fid].get("status") not in ("closed", "answered"):
                    state.settle(store, fid, "answered")
                # When only the person answered the file, the file stays on the
                # questions holding it, so an edit of that answer still names
                # the file. Anyone else's answer takes it off them.
                if answerers[name] != {person.login.lower()}:
                    for r in holders:
                        r["files"] = [f for f in r.get("files", [])
                                      if not (f["path"] == path and f["branch"] == branch)]
                continue
            if not _tags(p.question, person):
                continue
            digest = question_hash(question_text(Question(kind="post", question=p.question)))
            copy = None
            if p.asked_in is not None:
                # A message with no open-questions section asks one question,
                # so the file attaches to that message's question even when
                # its words differ from the file's. A numbered item of an
                # open-questions section is matched by its hash, so each
                # item's file attaches only to its own item.
                key = threads.url_key(p.asked_in)
                copy = next((r for r in qs.values() if r.get("kind") == "message"
                             and threads.url_key(r.get("url", "")) == key
                             and ("item" not in r or digest in r.get("hashes", []))), None)
            if copy is not None:
                if not any(f["path"] == path and f["branch"] == branch for f in copy.get("files", [])):
                    copy.setdefault("files", []).append(ref)
                continue
            if fid in qs:
                continue
            rec: state.QRec = {"id": fid, "surface": "github", "kind": "file", "asker": "questions-branch",
                               "agent": True, "asked_by": branch, "asked_at": state.iso(now),
                               "url": f"https://github.com/{branch}/blob/{branches.BRANCH}/{path}",
                               "text": p.question, "hash": digest, "no_thread": True, "new": True,
                               "status": "judging", "replies": [], "files": [ref],
                               "concerns": p.repository or branch, "concerns_lore": p.repository is None,
                               "settled": True, "hashes": [digest]}
            qs[fid] = rec
            store.setdefault("judge", []).append({"message": fid, "turn": 1})


def fetch_lore(cfg: config.Config) -> None:
    """Fetch every configured lore repository's default branch into its
    clone. The answer-service spec's *The answer service reads the
    questions branches about every minute* has each poll do this as well as
    reading the questions branches."""
    for lore in cfg.lore:
        if Path(lore.path).is_dir():
            try:
                subprocess.run(["git", "-C", lore.path, "fetch", "--quiet", "origin"], capture_output=True,
                               timeout=120)
            except (OSError, subprocess.SubprocessError):
                pass


# -- the poll ----------------------------------------------------------------------------------------

def judge_request(store: state.Store, cfg: config.Config, entry: state.JudgeEntry) -> JudgeRequest | None:
    """The prompt's data for one message awaiting judgement."""
    rec = state.questions(store).get(entry["message"])
    if rec is None:
        return None
    repos, lores = _places(cfg)
    defaults: list[str] = []
    if rec["surface"] != "github":
        cid = rec.get("channel_key", ":").split(":", 1)[1]
        sub = next((s for s in cfg.answer_service.get(rec["surface"], {}).get("subscriptions", [])
                    if setup.channel_id(s) == cid), None)
        if isinstance(sub, dict):
            defaults = [r for r in cast(list[str], cast(dict[str, Any], sub).get("repos", [])) if r in repos]
    fixed = bool(rec.get("settled") or rec.get("files"))
    needs_place = not fixed and rec.get("kind") != "item"
    request: JudgeRequest = {
        "message": rec["id"], "turn": entry["turn"],
        "text": "" if rec.get("has_category") else rec.get("text", ""),
        "needs_place": needs_place, "needs_place_sure": needs_place and rec["surface"] != "github",
        "places": repos + lores if needs_place else [], "defaults": defaults if needs_place else [],
        "person_question": not rec.get("agent"),
    }
    if entry["turn"] == 2:
        request["hits"] = rec.get("hits", [])
    return request


def listed(store: state.Store, cfg: config.Config) -> list[JudgeRequest]:
    out: list[JudgeRequest] = []
    for entry in store.get("judge", []):
        rec = state.questions(store).get(entry["message"])
        # A hidden team's messages are not offered for judgement. The check
        # is here, not in judge_request, which a verdict and a turn end also
        # call, so a turn already under way still ends as for a shown team.
        if rec is not None and rec["surface"] == "linear" and \
                setup.hidden_team(store, cfg, rec.get("channel_key", ":").split(":", 1)[1]):
            continue
        r = judge_request(store, cfg, entry)
        if r is not None:
            out.append(r)
    return out


def views(store: state.Store, cfg: config.Config) -> list[QuestionView]:
    """The queue and the pending answers' questions, as the mod shows them."""
    out: list[QuestionView] = []
    for rec in state.queue(store) + [q for q in state.questions(store).values() if q.get("status") == "pending"]:
        surface: Surface = rec["surface"]
        # A hidden team's questions are left out, except those with a pending
        # answer, which the person can drop or relay by hand.
        if surface == "linear" and rec["id"] not in store.get("pending", {}) and setup.hidden_team(store, cfg, rec.get("channel_key", ":").split(":", 1)[1]):
            continue
        relay = store.get("relay_accounts", {}).get(surface) or cfg.answer_service.get(surface, {}).get("relay")
        v = state.view(rec, relay)
        kept = store.get("pending", {}).get(rec["id"])
        if kept is not None:
            v["kept"] = {"text": kept["text"], "why": kept["why"]}
        out.append(v)
    return out


def poll(request: SessionRequest) -> PollResponse | state.ErrorResponse:
    if not state.check_lock(request["session_id"]):
        return state.lost()
    cfg = config.load()
    store = state.load()
    IGOR_ACCOUNTS.clear()
    IGOR_ACCOUNTS.update(igor_accounts(cfg))
    for rec in state.questions(store).values():
        rec["new"] = False
    now = state.now()
    # Before me(), which copies the relay accounts this saves.
    notices = setup.retry_relays(store, cfg)
    person = me(cfg, store)
    if person.login is None and "core" not in _take_spent(store, notices, True):
        notices.append({"kind": "login", "text": "GitHub is off and nothing is recorded or posted by "
                                                 "itself: gh is not logged in as the configured login"})
    poll_github(store, cfg, person, notices, now)
    poll_linear(store, cfg, person, notices, now)
    poll_unsubscribed(store, cfg, notices)
    poll_discord(store, cfg, person, notices, now)
    poll_branches(store, cfg, person, notices, now)
    fetch_lore(cfg)
    notices += record.push_owed(store)
    from service import relay
    relay.return_pending(store, "poll", state.iso(now))
    # Every poll: a check may have passed in setup, or while a post that
    # still saw its channel off kept an answer.
    relay.return_pending(store, "check")
    notices += store.pop("notices", [])
    state.save(store)
    return {"version": VERSION, "ok": True, "questions": views(store, cfg), "judge": listed(store, cfg),
            "notices": notices, "rate_limited_until": store.get("rate_limited_until")}
