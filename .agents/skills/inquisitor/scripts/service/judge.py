"""The model's judgements of incoming messages: record_verdict's checks,
the model's two judging turns for each message, the first filter (a
`search` of the recorded answers, called filter 1), and the automatic
replies the code posts by itself
(answer-service spec: *The model's judgements reach the service's code
only through record_verdict*).

In turn 1 the model sets `question`, `category`, `place` and
`place_sure`. The code then runs filter 1 and queues turn 2, in which the
model sets `filter` and `hit`. The code acts on a turn's accepted fields
once that turn ends. A field that no accepted call set counts as its
cautious value.

Automatic posts go out through relay.py. Standard library only.
"""

import subprocess
from typing import Any, Literal, cast

import config
import github
import search
from common import VERSION
from contracts import Concerns, QuestionIn
from service import record, relay, setup, sources, state
from service.protocol import (ErrorResponse, PostedItem, TurnEndRequest, TurnEndResponse,
                              VerdictRequest, VerdictResponse)

QUESTION = ("yes", "no", "unclear")
CATEGORY = ("secret", "vulnerability", "personal", "none")
FILTER = ("1", "2", "3", "4", "none")
TURN_FIELDS = {1: {"question", "category", "place", "place_sure"}, 2: {"filter", "hit"}}
CAUTIOUS: dict[str, Any] = {"question": "unclear", "category": "secret", "filter": "none", "place": "none",
                            "place_sure": "no"}
SAID = "answer service: clearly filter {n}"


def _refuse(why: str) -> VerdictResponse:
    return {"version": VERSION, "ok": True, "accepted": False, "why": why}


def verdict(request: VerdictRequest) -> VerdictResponse | ErrorResponse:
    """Accept or refuse one record_verdict call. A call carrying an agentId,
    naming no message awaiting that turn, or holding a field or value
    outside its closed set is refused, and the message stays as it was."""
    if not state.check_lock(request["session_id"]):
        return state.lost()
    if request.get("agent_id"):
        return _refuse("a subagent's call is refused: only the main conversation judges")
    store = state.load()
    cfg = config.load()
    entry = next((j for j in store.get("judge", []) if j["message"] == request["message"]
                  and j["turn"] == request["turn"]), None)
    if entry is None:
        return _refuse("no message awaits judgement for that turn")
    rec = state.questions(store).get(request["message"])
    if rec is None:
        return _refuse("no such message")
    judged = sources.judge_request(store, cfg, entry)
    fields = cast(dict[str, Any], request["fields"])
    allowed = TURN_FIELDS[request["turn"]]
    for key, value in fields.items():
        if key not in allowed:
            return _refuse(f"{key} is not a field of turn {request['turn']}")
        if key == "question" and value not in QUESTION:
            return _refuse("question must be yes, no or unclear")
        if key == "category" and value not in CATEGORY:
            return _refuse("category must be secret, vulnerability, personal or none")
        if key == "filter":
            if value not in FILTER:
                return _refuse("filter must be 1 to 4 or none")
            if not rec.get("agent") and value not in ("1", "none"):
                return _refuse("a person's question takes only filter 1 or none")
        if key == "hit":
            hits = rec.get("hits", [])
            if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= len(hits):
                return _refuse("hit must be a position in the search's hits")
            if fields.get("filter", store.get("verdicts", {}).get(rec["id"], {}).get("filter")) != "1":
                return _refuse("hit goes only with filter 1")
        if key == "place":
            places = judged["places"] if judged is not None else []
            if not judged or not judged["needs_place"]:
                return _refuse("this question's place is already fixed")
            if value not in places and value not in ("other", "none"):
                return _refuse("place must be one of the places listed, other or none")
        if key == "place_sure":
            if value not in ("yes", "no") or rec["surface"] == "github" or not judged or not judged["needs_place"]:
                return _refuse("place_sure is only for a Linear or Discord question that gets a place")
    store.setdefault("verdicts", {}).setdefault(rec["id"], {}).update(fields)
    state.save(store)
    return {"version": VERSION, "ok": True, "accepted": True}


def _field(store: state.Store, qid: str, key: str) -> Any:
    return store.get("verdicts", {}).get(qid, {}).get(key, CAUTIOUS.get(key))


def _place(store: state.Store, cfg: config.Config, rec: state.QRec) -> None:
    """Set the question's place (what it concerns) from turn 1's place, a
    mapped channel's default, or its GitHub thread's repository
    (answer-service spec: *A channel's repositories place its questions*).
    A place already settled, or fixed by the question's files, is kept."""
    if rec.get("settled") or rec.get("files"):
        return
    value = str(_field(store, rec["id"], "place"))
    sure = _field(store, rec["id"], "place_sure") == "yes"
    repos, lores = sources._places(cfg)  # pyright: ignore[reportPrivateUsage]
    judged = sources.judge_request(store, cfg, {"message": rec["id"], "turn": 1})
    defaults = judged["defaults"] if judged else []
    if value == "none":
        if rec["surface"] == "github":
            repo = rec.get("thread", {}).get("repository")
            if repo and any(r.lower() == repo.lower() for r in repos):
                value, sure = repo, True
        elif len(defaults) == 1:
            value, sure = defaults[0], True
            rec["place_default"] = True
    elif value in defaults:
        rec["place_default"] = True
        sure = True
    rec["place"] = value
    if value in lores:
        rec["place_lore"] = True
    if value not in ("none", "other") and rec["surface"] == "github":
        sure = True
    rec["place_sure"] = sure


def _clone(repo: str) -> None:
    """Fetch a subscribed repository's default branch into the service's
    clone just before filter 1 checks a question placed in it."""
    path = search.subscribed_clone(repo)
    try:
        if path.exists():
            subprocess.run(["git", "-C", str(path), "fetch", "--quiet", "origin"], capture_output=True, timeout=300)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            github.run_gh(["repo", "clone", repo, str(path), "--", "--no-checkout", "--quiet"])
    except (OSError, subprocess.SubprocessError):
        pass


def run_search(rec: state.QRec, cfg: config.Config) -> list[dict[str, Any]]:
    """Filter 1's hits for a question (answer-service spec: *Filter 1 runs
    on every incoming question not placed `other`*). A question placed
    `other`, and an item question, are searched for nothing; one with no
    place is searched in `global` lore alone. One whose turn-1 category is
    anything but `none` is searched as `secret`, which `search` keeps to
    this machine's sources, and no clone is fetched for it."""
    if rec.get("kind") == "item" or rec.get("place") == "other":
        return []
    concerns: Concerns = {}
    where = record.place(rec)
    if where is not None:
        repo, lore = where
        if lore:
            concerns["lore"] = repo
        else:
            concerns["repository"] = repo
            if not rec.get("has_category"):
                _clone(repo)
        concerns["asked_from"] = record.asked_from(rec, repo, False)
    question: QuestionIn = {"kind": "text", "question": rec.get("text", ""), "concerns": concerns}
    if rec.get("has_category"):
        question["category"] = "secret"
    result = search.filter1(question, service=True)
    return [cast(dict[str, Any], dict(h)) for h in result["hits"]]


def _hit_url(hit: dict[str, Any]) -> str:
    """A hit's URL: the URL search gave as its location, if any; else a
    questions-branch file's URL on that branch, or a decision document's
    on its default branch. Never a URL written inside the file."""
    where = str(hit.get("where", ""))
    if where.startswith("https://"):
        return where
    repo = str(hit.get("repository") or "")
    branch = "questions" if hit.get("source") == "questions-branch" else "HEAD"
    return relay.blob_url(repo, branch, str(hit.get("path") or where))


def _thread_ok(store: state.Store, rec: state.QRec) -> bool:
    """Whether the service may post in a question's thread by itself."""
    if rec.get("no_thread") or rec.get("has_category"):
        return False
    channel = rec.get("channel_key", ":").split(":", 1)[1]
    return setup.posts_to(store, config.load(), rec["surface"], channel)


def _sure(rec: state.QRec) -> bool:
    """Whether a Linear or Discord question's place lets the service reply
    by itself (answer-service spec: *A Linear or Discord question in doubt
    gets no automatic reply*)."""
    return rec["surface"] == "github" or bool(rec.get("settled") or rec.get("place_sure") or rec.get("place_default"))


def _repeats(rec: state.QRec, text: str) -> bool:
    from service import threads
    return threads.automatic_text(text) in rec.get("chain", [])


def _decide(store: state.Store, cfg: config.Config, rec: state.QRec) -> list[PostedItem]:
    """Act on turn 2: post a recorded answer or a fixed reply by itself
    where every rule allows; else leave the question open with `recorded`
    or `suggested` set, for the answer mod to show beside it. On Discord, a
    question another machine's relay post answered meanwhile is settled by
    that post, and nothing is posted."""
    posted: list[PostedItem] = []
    login = github.session_login(cfg.login)
    filter_ = str(_field(store, rec["id"], "filter"))
    hit_n = store.get("verdicts", {}).get(rec["id"], {}).get("hit")
    hits = rec.get("hits", [])
    if rec.get("status") == "judging":
        rec["status"] = "open"
    rec["judged"] = True
    if rec["surface"] == "discord":
        # A relay post from another machine, this person's other machine or
        # another person's, may have answered it while it was judged: settle
        # by that post and post nothing.
        answer = relay.latest_post(store, rec)
        if answer is not None:
            from service import sources
            state.settle(store, rec["id"], sources.SETTLES[answer])
            return posted
    may_post = (login is not None and _thread_ok(store, rec) and record.place(rec) is not None and _sure(rec))
    if filter_ == "1" and isinstance(hit_n, int) and 1 <= hit_n <= len(hits) and hits[hit_n - 1].get("label") == "decision":
        hit = hits[hit_n - 1]
        url = _hit_url(hit)
        rec["hit"] = hit
        rec["recorded"] = {"recorded_in": url, "quote": str(hit.get("quote", ""))}
        text = relay.recorded_text(rec, url)
        private = relay._more_private(url, rec)  # pyright: ignore[reportPrivateUsage]
        # A log file is as private as the repository it was asked from, and
        # a repository whose visibility cannot be read counts as private.
        # When that repository is what stops the post, the person is told so
        # beside the question
        # (inquisitor spec: *An unreadable visibility that changes an
        # outcome is reported*).
        asked_from = hit.get("asked_from")
        if isinstance(asked_from, str) and not private and not record.only_repository(rec, asked_from):
            seen = github.visibility(asked_from)
            # True when the thread is more visible than the asking repository.
            private = github.more_visible(record.thread_visibility(rec), seen)
            if private and seen is None and may_post:
                rec["recorded"]["unreadable"] = asked_from
        if may_post and not private and not _repeats(rec, text):
            owed: list[state.Owed] = []
            if rec.get("agent") and record.recorded_before_vetting(rec, hit):
                plan = record.miss_plan(rec, login, "1", SAID.format(n=1), False, False)
                if not isinstance(plan, str):
                    owed.append(record.owe(store, "miss", rec["id"], plan[0], plan[1], True))
            for h in record.handled_plans(rec):
                owed.append(record.owe(store, "handled", rec["id"], h, None, True))
            if hit.get("source") == "lore-entry" and hit.get("repository"):
                entry = str(hit.get("path") or hit.get("where") or "").rsplit("/", 1)[-1].removesuffix(".md")
                owed.append(record.owe(store, "citation", rec["id"], {"lore": hit["repository"], "entry": entry},
                                       None, True))
            item = relay.automatic(store, cfg, rec, text, "recorded", owed)
            if item is not None:
                posted.append(item)
        return posted
    if filter_ in ("2", "3", "4") and rec.get("agent") and not rec.get("person_required") and not rec.get("relayed"):
        n = int(filter_)
        text = relay.filter_text(rec, n, False)
        plan = record.miss_plan(rec, login, filter_, SAID.format(n=n), False, True)
        if rec.get("settled") and may_post and not isinstance(plan, str) and not _repeats(rec, text):
            owed = [record.owe(store, "miss", rec["id"], plan[0], plan[1], True)]
            owed += [record.owe(store, "handled", rec["id"], h, None, True) for h in record.handled_plans(rec)]
            item = relay.automatic(store, cfg, rec, text, "inquisitor", owed)
            if item is not None:
                posted.append(item)
                return posted
        rec["suggested"] = {"filter": cast(Literal[2, 3, 4], n),
                            "why": f"The service's model judged that the question fails filter {n}."}
    return posted


def turn_end(request: TurnEndRequest) -> TurnEndResponse | ErrorResponse:
    """Act on a turn's accepted fields once the model's reply ends. A
    turn-end naming no message awaiting that turn is refused, so no turn is
    acted on twice."""
    if not state.check_lock(request["session_id"]):
        return state.lost()
    store = state.load()
    cfg = config.load()
    queue = store.get("judge", [])
    entry = next((j for j in queue if j["message"] == request["message"] and j["turn"] == request["turn"]), None)
    if entry is None:
        return {"version": VERSION, "ok": False, "error": "no message awaits the end of that turn"}
    store["judge"] = [j for j in queue if j is not entry]
    rec = state.questions(store).get(request["message"])
    posted: list[PostedItem] = []
    nxt = None
    if rec is not None and request["turn"] == 1:
        if _field(store, rec["id"], "question") == "no":
            state.settle(store, rec["id"], "ignored")
        else:
            if _field(store, rec["id"], "category") != "none":
                rec["has_category"] = True
                rec.pop("text", None)
                rec["replies"] = [{**r, "text": ""} for r in rec.get("replies", [])]
                state.drop_discussion(rec["id"])
            _place(store, cfg, rec)
            if rec.get("reach_writers"):
                where = record.place(rec)
                login = github.session_login(cfg.login)
                if where is None or login is None or github.write_access(where[0], login) is not True:
                    state.settle(store, rec["id"], "ignored")
                    state.save(store)
                    return {"version": VERSION, "ok": True, "next": None, "posted": [], "notices": []}
            rec["hits"] = run_search(rec, cfg)
            store["judge"].insert(0, {"message": rec["id"], "turn": 2})
            nxt = sources.judge_request(store, cfg, store["judge"][0])
    elif rec is not None:
        posted = _decide(store, cfg, rec)
    notices = store.pop("notices", [])
    notices += record.push_owed(store)
    state.save(store)
    return {"version": VERSION, "ok": True, "next": nxt, "posted": posted, "notices": notices}
