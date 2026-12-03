"""Owed pushes: the answer, handled, miss and citation files the answer
service pushes through the inquisitor's `log --service` and `cite
--service` commands.

Each owed push is recorded in the state folder before the post it waits
for, so it survives a crash (answer-service spec: *A questions-branch
answer's file is pushed after its post*; *A handled file is pushed once its
close takes effect*; *A miss or citation file's push is owed and retried as
a handled file's is*; *An owed push refused for good is not retried*).

Each push runs inquisitor.py as a subprocess. A log push passes its input
in a private file in the state folder, deleted after the run; a citation
push passes only arguments.

Standard library only.
"""

import datetime
import json
import secrets
from typing import Any, Literal, cast

import config
import github
from service import host, state
from service.protocol import Notice

# A failed push whose reason holds one of these will fail the same way
# again, so it is not retried.
FOR_GOOD = ("403", "404", "rule", "protected", "not accessible", "push access", "permission",
            "credential", "needs a first commit", "is not in the form", "does not read as")


def owe(store: state.Store, kind: Literal["answer", "handled", "miss", "citation"], question: str,
        payload: dict[str, Any], flags: list[str] | None = None, wait_url: bool = False) -> state.Owed:
    """Record an owed push. wait_url: the push waits for its relay post's
    URL, which attach_url gives it."""
    owed: state.Owed = {"id": secrets.token_hex(6), "kind": kind, "question": question,
                        "input": payload, "flags": flags or [], "wait_url": wait_url}
    store.setdefault("owed", []).append(owed)
    return owed


def attach_url(store: state.Store, owed_id: str, url: str, reply_id: str | None = None,
               surface: str | None = None) -> None:
    """Give an owed push its post's URL. An answer's `answer_link` and
    `recorded_in` become that URL. For a miss, when reply_id and surface are
    given, the miss's `name` becomes that reply: its surface and id."""
    for owed in store.get("owed", []):
        if owed["id"] != owed_id:
            continue
        owed["url"] = url
        payload = owed["input"]
        if owed["kind"] == "answer":
            answer = cast(dict[str, Any], payload.setdefault("answer", {}))
            answer["answer_link"] = url
            answer["recorded_in"] = url
        if owed["kind"] == "miss" and reply_id is not None and surface is not None:
            miss = cast(dict[str, Any], payload.setdefault("miss", {}))
            miss["name"] = {"kind": surface, "value": reply_id}


def drop(store: state.Store, owed_id: str) -> None:
    store["owed"] = [o for o in store.get("owed", []) if o["id"] != owed_id]


def _run(owed: state.Owed) -> tuple[Literal["done", "retry", "refused"], str]:
    payload = owed["input"]
    if owed["kind"] == "citation":
        args = ["cite", "--lore", str(payload["lore"]), "--entry", str(payload["entry"]), "--service"]
        done = host.inquisitor(args)
    else:
        path = state.private_input(json.dumps(payload, ensure_ascii=False))
        try:
            done = host.inquisitor(["log", "--input", str(path), "--service", *owed["flags"]])
        finally:
            try:
                path.unlink()
            except OSError:
                pass
    if done.code == 1:
        return "refused", done.err.strip() or "the command refused it"
    if done.code != 0:
        return "retry", done.err.strip() or f"the command exited {done.code}"
    try:
        result: Any = json.loads(done.out.strip().split("\n")[-1])
    except (ValueError, IndexError):
        return "retry", "the command's result was unreadable"
    status = cast(dict[str, Any], result).get("status") if isinstance(result, dict) else None
    if status in ("pushed", "taken", "skipped"):
        return "done", ""
    why = str(cast(dict[str, Any], result).get("why", "the push failed"))
    return ("refused" if any(s in why for s in FOR_GOOD) else "retry"), why


def push_owed(store: state.Store) -> list[Notice]:
    """Push every owed file not waiting for its post's URL. A push refused
    for good is dropped and the person told why; any other failure stays
    owed for the next poll or opening. Nothing is pushed while a
    reset of either of GitHub's hourly budgets, found by a poll, is ahead,
    since a file refused for a spent budget would be dropped."""
    if state.github_limited(store):
        return []
    notices: list[Notice] = []
    keep: list[state.Owed] = []
    for owed in store.get("owed", []):
        if owed["wait_url"] and "url" not in owed:
            keep.append(owed)
            continue
        outcome, why = _run(owed)
        if outcome == "retry":
            keep.append(owed)
        elif outcome == "refused":
            notices.append({"kind": "push-failed",
                            "text": f"The {owed['kind']} file for question {owed['question']} was not "
                                    f"logged and will not be retried: {why}"})
    store["owed"] = keep
    return notices


def on_open(store: state.Store) -> list[Notice]:
    """At opening, handle each owed push whose post never got its URL,
    because the service stopped between recording the push and the post.
    A handled file or citation holds no URL, so it is pushed when
    check_thread finds a relay post in the thread that answers or handles
    its question, kept while the thread cannot be read, and dropped
    otherwise. An answer or miss file would hold the post's URL or reply id,
    so without it the file is dropped. Then push the rest."""
    from service import relay
    cfg = config.load()
    keep: list[state.Owed] = []
    posted: dict[str, str] = {}
    for o in store.get("owed", []):
        if not o["wait_url"] or "url" in o:
            keep.append(o)
            continue
        if o["kind"] not in ("handled", "citation"):
            continue
        rec = state.questions(store).get(o["question"])
        if rec is None:
            continue
        if o["question"] not in posted:
            posted[o["question"]] = relay.check_thread(store, rec, cfg)[0]
        if posted[o["question"]] == "settled":
            o["wait_url"] = False
            keep.append(o)
        elif posted[o["question"]] == "failed":
            keep.append(o)
    store["owed"] = keep
    return push_owed(store)


# -- where a record goes ------------------------------------------------------------------------

def place(rec: state.QRec) -> tuple[str, bool] | None:
    """What a question concerns, as (repository, is a lore repository), or
    None when it has no place (placed `other`, or none could be told)."""
    concerns = rec.get("concerns")
    if concerns:
        return concerns, bool(rec.get("concerns_lore"))
    p = rec.get("place")
    if p and p not in ("other", "none"):
        return p, bool(rec.get("place_lore"))
    return None


def thread_visibility(rec: state.QRec) -> github.Visibility | None:
    """The visibility of a question's thread: a GitHub repository's, or
    None (read as private) on Linear and Discord, whose readers the service
    cannot check. A question with no thread takes the least visible of the
    repositories its files name (branch, repository, asked_from), or None
    when any of them cannot be told."""
    return thread_visibility_read(rec)[0]


def thread_visibility_read(rec: state.QRec, skip: str = "") -> tuple[github.Visibility | None, list[str],
                                                                     github.Visibility | None]:
    """Three values. First, the thread's visibility, which thread_visibility
    returns: None counts as private, and is also the value for a thread off
    GitHub, one with no repository, or a question with no thread and no
    files. Second,
    the repositories whose visibility could not be read; when any is listed,
    the first value is None. Third, the least visible of the visibilities
    that were read (inquisitor spec: *An unreadable visibility that changes
    an outcome is reported*). For a question with no thread, any of its
    files' repositories named `skip` is left out."""
    thread = rec.get("thread", {})
    if rec.get("no_thread"):
        order = {"private": 0, "internal": 1, "public": 2}
        ranks: list[github.Visibility] = []
        unreadable: list[str] = []
        for f in rec.get("files", []):
            for repo in (f["branch"], f["repository"], f["asked_from"]):
                if repo and not _same_repo(repo, skip):
                    v = github.visibility(repo)
                    if v is None:
                        if not any(_same_repo(repo, u) for u in unreadable):
                            unreadable.append(repo)
                    else:
                        ranks.append(v)
        least = min(ranks, key=lambda v: order[v]) if ranks else None
        return (None if unreadable else least), unreadable, least
    repo = thread.get("repository")
    if rec["surface"] != "github" or not repo:
        return None, [], None
    v = github.visibility(repo)
    return v, ([repo] if v is None else []), v


def _same_repo(a: str, b: str) -> bool:
    """GitHub matches a repository's owner and name without regard to case."""
    return bool(a) and a.lower() == b.lower()


def only_repository(rec: state.QRec, repo: str) -> bool:
    """Whether every repository the question's source names (see _repos) is
    repo, ignoring case; False when it names none. A caller then compares no
    visibility between repo and the question's source, readable or not,
    since a repository is never more visible than itself (inquisitor spec:
    *An unreadable visibility counts against sharing*)."""
    named = _repos(rec)
    return bool(named) and all(_same_repo(r, repo) for r in named)


def _repos(rec: state.QRec) -> list[str]:
    """The repositories a question's source names: its GitHub thread's, or
    with no thread its files' branch, repository and asked_from."""
    if rec.get("no_thread"):
        return [r for f in rec.get("files", [])
                for r in (f["branch"], f["repository"], f["asked_from"]) if r]
    repo = rec.get("thread", {}).get("repository")
    return [repo] if rec["surface"] == "github" and repo else []


def wider(place: str, visibility: github.Visibility | None,
          rec: state.QRec) -> tuple[bool, list[str]]:
    """Whether a record on the questions branch of `place`, whose
    visibility is `visibility`, is more visible than the question's thread
    or files, which the preview shows as a warning; and the repositories
    whose unreadable visibility, counted as private, is what made it so.
    The place's own repository is left out of the comparison
    (answer-service spec: *A record in its source's own repository is not
    more visible*)."""
    repos = _repos(rec)
    if repos and all(_same_repo(r, place) for r in repos):
        return False, []
    source, unreadable, read = thread_visibility_read(rec, skip=place)
    if not github.more_visible(visibility, source):
        return False, []
    # The unread repositories are listed only when the visibilities that
    # were read would not have raised the warning by themselves.
    if unreadable and not (read and github.more_visible(visibility, read)):
        return True, unreadable
    return True, []


def more_visible(branch: str, rec: state.QRec) -> bool:
    """Whether a record on the questions branch of repository `branch`
    would be more visible than the question's thread or files, as the
    function wider judges it."""
    return wider(branch, github.visibility(branch), rec)[0]


def asked_from(rec: state.QRec, branch: str, confirmed: bool) -> str:
    """A record's `asked_from` (answer-service spec: *A miss records who
    judged it and where it was asked from*)."""
    if confirmed:
        return branch
    froms = [f["asked_from"] for f in rec.get("files", []) if f["asked_from"]]
    if froms:
        order = {"private": 0, "internal": 1, "public": 2}
        return min(froms, key=lambda r: order.get(github.visibility(r) or "private", 0))
    repo = rec.get("thread", {}).get("repository")
    if rec["surface"] == "github" and repo:
        return repo
    return branch


def _branch_key(repo: str, lore: bool) -> dict[str, str]:
    return {"lore": repo} if lore else {"repository": repo}


VETTED_WITHIN = datetime.timedelta(hours=2)


def recorded_before_vetting(rec: state.QRec, hit: dict[str, Any] | None) -> bool:
    """Whether the decision hit names, by its file's newest commit, was
    committed more than 2 hours before rec's question was asked. The post
    hook passes no question vetted over 2 hours earlier, so such a decision
    existed when the agent vetted the question (answer-service spec:
    *Filter 1's answer by itself to an agent's question logs a miss*).
    False when either time is unknown, as for an issue, which no commit
    holds."""
    committed = hit.get("committed") if hit is not None else None
    asked = rec.get("asked_at")
    if not isinstance(committed, str) or not isinstance(asked, str):
        return False
    try:
        then = datetime.datetime.fromisoformat(committed.replace("Z", "+00:00"))
        now = datetime.datetime.fromisoformat(asked.replace("Z", "+00:00"))
        return now - then > VETTED_WITHIN
    except (ValueError, TypeError):
        return False


def miss_plan(rec: state.QRec, login: str | None, filter_: str, said: str, confirmed: bool,
              backs_reply: bool) -> tuple[dict[str, Any], list[str]] | str:
    """The `log` input and flags for a miss, or why none is written
    (answer-service spec: *The answer service writes no miss it cannot place
    privately*; *A miss holds the repository its question concerns*; *A miss
    more visible than its thread is pushed as a hash-only file*). A miss
    on a question with files and no thread is named here by the first file's
    path. Any other is named by its message's URL and, when the message lists
    its questions, the question's number. For a miss that justifies a posted
    reply, attach_url later replaces that name with the reply's id."""
    if rec.get("has_category"):
        return "the question has a category, so no miss file is written"
    if login is None:
        return "no GitHub login is configured, so no miss file is written"
    where = place(rec)
    if where is None:
        return "the question concerns no place the answer service lists, so no miss file is written"
    repo, lore = where
    if github.write_access(repo, login) is not True:
        return f"you cannot push to the questions branch of {repo}, so no miss file is written"
    files = rec.get("files", [])
    if files and len({f["repository"] for f in files}) > 1:
        return ("the questions-branch files holding the question name different repositories, "
                "so no miss file is written")
    flags: list[str] = []
    wider = more_visible(repo, rec)
    if wider and not confirmed:
        if not backs_reply:
            return (f"the questions branch of {repo} is more visible than where the question was asked, "
                    "and you did not confirm the miss, so no miss file is written")
        flags.append("--hash-only")
    payload: dict[str, Any] = {"version": 1, "kind": "miss", "branch": _branch_key(repo, lore)}
    if "--hash-only" not in flags:
        payload["question"] = rec.get("text", "")
        repository = files[0]["repository"] if files else (None if lore else repo)
        if repository:
            payload["repository"] = repository
        if not rec.get("no_thread") and rec["surface"] != "github" and not confirmed:
            payload["asked_in"] = rec.get("url", "")
    miss: dict[str, Any] = {"filter": filter_, "said": said, "said_by": login}
    if not rec.get("no_thread"):
        miss["asked_by"] = rec.get("asked_by", "")
    if files and rec.get("no_thread"):
        miss["name"] = {"kind": "file", "value": files[0]["path"]}
    else:
        miss["name"] = {"kind": "message", "value": rec.get("url", ""),
                        **({"item": rec["item"]} if "item" in rec else {})}
    payload["miss"] = miss
    flags += ["--asked-from", asked_from(rec, repo, confirmed)]
    if confirmed and wider:
        flags.append("--confirm-visible")
    return payload, flags


def file_key(f: state.FileRef) -> str:
    """A questions-branch file's key: its branch, lore flag and path."""
    return f"{f['branch']}|{f['lore']}|{f['path']}"


def handled_plans(rec: state.QRec) -> list[dict[str, Any]]:
    """The input for the inquisitor's `log` command that writes a handled
    file, one for each questions-branch file in rec's files (answer-service
    spec: *A handled file closes a questions-branch question*). A file in
    rec's handled_for already has its handled file owed or pushed, and is
    left out."""
    done = set(rec.get("handled_for", []))
    return [{"version": 1, "kind": "handled", "branch": _branch_key(f["branch"], f["lore"]),
             "closes": f["path"].rsplit("/", 1)[-1]} for f in rec.get("files", []) if file_key(f) not in done]


def owe_handled(store: state.Store, rec: state.QRec) -> None:
    """Owe, at once, a handled file for each file handled_plans lists, and
    add those files to handled_for, so no later answer or decline owes
    them again. Only for a push that no post waits for: a push that waits
    is dropped if its post fails, and marking its file here would leave
    that file with no handled file for good."""
    for h in handled_plans(rec):
        owe(store, "handled", rec["id"], h)
    rec["handled_for"] = [*rec.get("handled_for", []), *(file_key(f) for f in rec.get("files", [])
                                                        if file_key(f) not in rec.get("handled_for", []))]


def answer_plans(rec: state.QRec, login: str | None, text: str, revision: dict[str, Any] | None,
                 confirmed: bool) -> list[tuple[dict[str, Any], list[str]]] | str:
    """The answer files an answer pushes, or why none is (answer-service
    spec: *An answer is recorded by a new log file*). When files hold the
    question, one goes to each questions branch holding any of those files,
    naming them; otherwise one goes to the branch of what the question
    concerns.
    If any of those branches cannot be pushed to, none is written."""
    if rec.get("kind") == "item":
        return "this comment on the item is the only record"
    if rec.get("has_category"):
        return "the question has a category, so it is recorded by hash only"
    if login is None:
        return "the record needs your GitHub login"
    files = rec.get("files", [])
    groups: dict[tuple[str, bool], list[state.FileRef]] = {}
    for f in files:
        groups.setdefault((f["branch"], f["lore"]), []).append(f)
    if not groups:
        where = place(rec)
        if where is None:
            return "the question concerns no place the answer service lists"
        groups[where] = []
    out: list[tuple[dict[str, Any], list[str]]] = []
    for (repo, lore), held in groups.items():
        if github.write_access(repo, login) is not True:
            return f"you cannot push to the questions branch of {repo}"
        answer: dict[str, Any] = {"answered_by": login, "authority": "decision", "text": text}
        if held:
            answer["answers"] = [f["path"].rsplit("/", 1)[-1] for f in held]
        if revision:
            answer["rephrased"] = " ".join(str(revision.get("text", "")).split())
            answer["discussion"] = " ".join(str(revision.get("summary", "")).split())
        payload: dict[str, Any] = {"version": 1, "kind": "answer", "branch": _branch_key(repo, lore),
                                   "question": rec.get("text", ""), "answer": answer}
        repository = held[0]["repository"] if held else (None if lore else repo)
        if repository:
            payload["repository"] = repository
        if not rec.get("no_thread"):
            payload["asked_in"] = rec.get("url", "")
        wider = confirmed and more_visible(repo, rec)
        flags = ["--asked-from", asked_from(rec, repo, wider)]
        if wider:
            flags.append("--confirm-visible")
        out.append((payload, flags))
    return out
