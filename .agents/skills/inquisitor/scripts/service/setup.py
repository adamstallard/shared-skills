"""Setup: the person's login, relay checks, subscriptions, the person's
Linear user and team memberships, each channel's guessed repos, the questions-branch push check
and suggested rule, and the optional lore repository.

A channel is on while its relay identity's check and its posting check both
last passed (answer-service spec: *Setup checks each relay identity before
its channels are used*); a Linear team needs its member check to have last
passed as well. A posting check that could not run shows as not
checked, and its channel stays on until a post there is refused for
permission. Each check's last result is kept in the state folder's Store
under `checks`, keyed by surface and channel, or by `linear-member:` and the
team for a member check.

Standard library only.
"""

import dataclasses
import datetime
import json
import re
from pathlib import Path
from typing import Any, cast

import config
import github
from common import VERSION, Refused
from formats import is_login, is_repository
from service import host, state
from service import surfaces as relay_calls
from service.protocol import (Candidate, DoneResponse, ErrorResponse, GuessResponse, Notice,
                              SessionRequest, SetupCheck, SetupCreateLoreRequest,
                              SetupGuessRequest, SetupSaveRequest, SetupStatusResponse, Surface)

SURFACES: tuple[Surface, ...] = ("github", "linear", "discord")
DISCORD_POSTING = ("viewChannel", "readMessageHistory", "sendMessages", "sendMessagesInThreads")
# Branch rule types that refuse a direct push.
REFUSING_RULES = {"pull_request", "update", "required_status_checks", "required_signatures",
                  "required_deployments", "merge_queue", "workflows", "code_scanning"}


# -- configuration ---------------------------------------------------------------------

def surfaces(cfg: config.Config) -> dict[Surface, config.SurfaceConfig]:
    return {s: cfg.answer_service[s] for s in SURFACES if s in cfg.answer_service}


def complete(cfg: config.Config | None = None) -> bool:
    """Whether the configuration lets the queue open (answer-service spec:
    *Setup opens on an incomplete configuration*)."""
    cfg = cfg or config.load()
    if cfg.login is None:
        return False
    return any(s.get("relay") and s.get("subscriptions") for s in surfaces(cfg).values())


def channel_id(sub: Any) -> str | None:
    if isinstance(sub, str):
        return sub
    if isinstance(sub, dict):
        value = cast(dict[str, Any], sub).get("id")
        return value if isinstance(value, str) else None
    return None


def channel_key(surface: Surface, channel: str) -> str:
    return f"{surface}:{channel}"


def channels(cfg: config.Config) -> list[tuple[Surface, str]]:
    out: list[tuple[Surface, str]] = []
    for surface, s in surfaces(cfg).items():
        for sub in s.get("subscriptions", []):
            cid = channel_id(sub)
            if cid is not None:
                out.append((surface, cid))
    return out


def posts_to(store: state.Store, cfg: config.Config, surface: Surface, channel: str) -> bool:
    """Whether the relay may post in a channel: it is subscribed here and on
    (answer-service spec: an unsubscribed channel counts as off)."""
    if (surface, channel) in channels(cfg):
        return is_on(store, surface, channel)
    if surface != "github":
        return False
    # A repository reached through its owner's subscription takes the owner's
    # posting check too. The owner is matched ignoring case, as GitHub
    # matches logins.
    owner = channel.split("/", 1)[0].lower()
    via = next((cid for s, cid in channels(cfg) if s == "github" and cid.lower() == owner), None)
    return via is not None and is_on(store, surface, via) and is_on(store, surface, channel)


def relay_on(store: state.Store, surface: Surface, channel: str) -> bool:
    """Whether a channel's relay checks allow it: its identity check passed
    and its posting check passed or could not run."""
    checks = store.get("checks", {})
    identity = checks.get(channel_key(surface, ""))
    posting = checks.get(channel_key(surface, channel))
    if identity is None or identity["ok"] is not True:
        return False
    if surface == "discord" and "discord-id" not in store.get("relay_accounts", {}):
        # No post of the relay's can be recognized until its user id is saved.
        return False
    return posting is None or posting["ok"] is not False


def is_on(store: state.Store, surface: Surface, channel: str) -> bool:
    """Whether a channel is on: its relay checks allow it, and for a Linear
    team the person's member check last passed."""
    if surface == "linear" and channel and not is_member(store, channel):
        return False
    return relay_on(store, surface, channel)


def member_key(team: str) -> str:
    return "linear-member:" + team


def is_member(store: state.Store, team: str) -> bool:
    """Whether the last read found the person a member of the Linear team.
    A read that failed, or none yet, counts as not a member (answer-service
    spec: *A Linear team is read and posted in only while the person is its
    member*)."""
    check = store.get("checks", {}).get(member_key(team))
    return check is not None and check["ok"] is True


def hidden_team(store: state.Store, cfg: config.Config, team: str) -> bool:
    """Whether a Linear team's questions are hidden. A subscribed team is
    hidden while the person's member check has not passed, having failed or
    not run yet. An unsubscribed team is hidden from a read that found the
    current Linear user is not a member until a read finds they are. With no
    read yet it is shown, since a missing relay or user can leave it unread.
    posts_to refuses to post in an unsubscribed team."""
    if ("linear", team) in channels(cfg):
        return not is_member(store, team)
    user = cfg.answer_service.get("linear", {}).get("user")
    left = store.get("left_teams", {})
    return team in left and (not user or left[team] == user)


def read_member(store: state.Store, relay: str | None, team: str, user: str) -> bool | str:
    """linear_member's answer, kept in left_teams when the read worked."""
    member = relay_calls.linear_member(relay, team, user)
    if member is True:
        store.get("left_teams", {}).pop(team, None)
    elif member is False:
        store.setdefault("left_teams", {})[team] = user
    return member


def check_unsubscribed(store: state.Store, cfg: config.Config) -> list[str]:
    """Read the person's membership of each unsubscribed Linear team with a
    question in the queue, pending or waiting to be judged. Returns the
    teams this read, and not the last one, found the Linear user is not a
    member of (answer-service spec: *A team the person left stays hidden
    when it is not subscribed*)."""
    linear = cfg.answer_service.get("linear", {})
    user, relay = linear.get("user"), linear.get("relay")
    if not isinstance(user, str) or not user or not relay:
        return []
    subscribed = {cid for s, cid in channels(cfg) if s == "linear"}
    held = {rec["id"] for rec in state.queue(store)} | {e["message"] for e in store.get("judge", [])}
    teams = {rec.get("channel_key", ":").split(":", 1)[1] for rec in state.questions(store).values()
             if rec["surface"] == "linear" and (rec["id"] in held or rec.get("status") == "pending")}
    gone: list[str] = []
    for team in sorted(teams - subscribed):
        was = store.get("left_teams", {}).get(team) == user
        if read_member(store, relay, team, user) is False and not was:
            gone.append(team)
    return gone


def check_member(store: state.Store, cfg: config.Config, team: str) -> bool:
    """Read through the Linear relay whether the person, the `linear`
    object's `user`, is a member of the team; keep the result as a check.
    With no `user` or no relay it reads nothing and the check fails."""
    linear = cfg.answer_service.get("linear", {})
    user = linear.get("user")
    check: state.Check = {"surface": "linear", "channel": team, "name": "your membership", "ok": False}
    if not isinstance(user, str) or not user:
        check["fix"] = "setup has no Linear user for you: give setup your Linear email"
    elif not linear.get("relay"):
        check["fix"] = "no Linear relay is configured to read whether you are a member"
    else:
        member = read_member(store, linear.get("relay"), team, user)
        if isinstance(member, str):
            check["fix"] = f"whether you are a member could not be read: {member}"
        else:
            check["ok"] = member
            if not member:
                check["fix"] = f"you are not a member of Linear team {team}"
    store.setdefault("checks", {})[member_key(team)] = check
    return check["ok"] is True


def turn_off(store: state.Store, surface: Surface, channel: str, why: str) -> None:
    """A post refused for permission counts as a failed posting check, so
    the channel stays off until the next opening reruns it."""
    store.setdefault("checks", {})[channel_key(surface, channel)] = {
        "surface": surface, "channel": channel, "name": "relay can post", "ok": False, "fix": why}


# -- checks ------------------------------------------------------------------------------

def _identity_check(surface: Surface, relay: str) -> tuple[state.Check, dict[str, Any] | None]:
    """A relay identity's own check, and its result."""
    if surface == "github":
        result, why = host.skill_json("github-app", "github_app.py", ["--identity", relay, "check"])
        ok = result is not None
        fix = f"github-app's check failed for {relay}: {why}" if not ok else None
        if result is not None:
            perms = cast(dict[str, Any], result.get("permissions") or {})
            lacking = [k for k in ("issues", "pull_requests") if perms.get(k) not in ("write", "admin")]
            if lacking:
                ok, fix = False, ("grant the App " + ", ".join(f"{k}: write" for k in lacking)
                                  + " and accept the new permissions on its installation")
            result = dict(result, repositoryNames=installation_repositories(relay))
    elif surface == "linear":
        result, why = host.skill_json("linear-app", "linear_app.py", ["--identity", relay, "check"])
        ok = result is not None
        fix = None if ok else f"linear-app's check failed for {relay}: {why}"
    else:
        result, why = host.skill_json("discord-bot", "discord_bot.py", ["--identity", relay, "check"])
        ok = result is not None
        fix = None if ok else f"discord-bot's check failed for {relay}: {why}"
        if result is not None and result.get("messageContent") is not True:
            ok = False
            if result.get("messageContent") is None:
                fix = ("the check could not read the bot's application flags: "
                       f"{result.get('messageContentError', 'no reason given')}")
            else:
                fix = "turn on the bot's Message Content intent in the Discord developer portal"
        elif result is not None and not isinstance(result.get("userId"), str):
            # A Discord relay post is recognized only by the bot's user id.
            ok, fix = False, "update the discord-bot skill: its check gave no user id for the bot"
    check: state.Check = {"surface": surface, "name": f"{surface} relay {relay} passes its check", "ok": ok}
    if fix:
        check["fix"] = fix
    # The setup screen shows them under the check's row, and a warning fails
    # no check (answer-service spec: *Setup shows the warnings a relay's
    # check returns*).
    warnings = [str(w) for w in cast(list[Any], (result or {}).get("warnings") or [])]
    if warnings:
        check["warnings"] = warnings
    return check, result


REPOSITORY_PAGES = 100  # 10,000 repositories; an installation with more is not plausible


def installation_repositories(relay: str) -> list[str] | None:
    """The full names of the repositories the GitHub relay App's
    installation can reach, read as the relay through github-app's `api`,
    or None when a page cannot be read. Paged with per_page and page in
    the endpoint, since `api` refuses gh's --paginate."""
    names: list[str] = []
    for page in range(1, REPOSITORY_PAGES + 1):
        result, _ = relay_calls.relay_api(relay, "GET", f"installation/repositories?per_page=100&page={page}")
        if not isinstance(result, dict):
            return None
        listed: Any = cast(dict[str, Any], result).get("repositories")
        if not isinstance(listed, list):
            return None
        batch = cast(list[Any], listed)
        names += [str(cast(dict[str, Any], r).get("full_name")) for r in batch if isinstance(r, dict)]
        if len(batch) < 100:
            return names
    return names


def relay_account(surface: Surface, result: dict[str, Any] | None) -> str | None:
    """The account a relay identity posts as, from its check: a GitHub
    App's `<slug>[bot]` login, a Linear app user's id (linear-app's check
    prints it as `userId`, beside the name in `user`), a Discord bot's
    name."""
    if result is None:
        return None
    if surface == "github":
        app = result.get("app")
        return f"{app}[bot]" if isinstance(app, str) else None
    if surface == "linear":
        user = result.get("userId")
        return user if isinstance(user, str) else None
    bot = result.get("bot")
    return bot if isinstance(bot, str) else None


def _posting_check(surface: Surface, relay: str, channel: str,
                   identity: dict[str, Any] | None) -> state.Check:
    """Whether the relay can post in one channel (answer-service spec: *A
    posting check reads what each surface grants*). ok None: not checked."""
    check: state.Check = {"surface": surface, "channel": channel, "name": "relay can post", "ok": None,
                          "relay": relay}
    if surface == "github":
        names = identity.get("repositoryNames") if identity else None
        if not isinstance(names, list):
            check["fix"] = "the App's installation repositories could not be listed"
            return check
        listed = {str(n).lower() for n in cast(list[Any], names)}
        if is_repository(channel):
            check["ok"] = channel.lower() in listed
        else:
            check["ok"] = any(n.split("/")[0] == channel.lower() for n in listed)
        if not check["ok"]:
            check["fix"] = f"install the {relay} App on {channel}"
    elif surface == "linear":
        # Scopes are judged before teams, so a missing write scope fails each
        # team's check even when linear-app could not list the teams. A check
        # naming no granted scopes, or no team list at all, is not checked.
        granted = identity.get("grantedScopes") if identity else None
        if not isinstance(granted, list):
            check["fix"] = "not checked: linear-app's check named no scopes Linear granted the relay"
            return check
        if "write" not in cast(list[Any], granted):
            check["ok"] = False
            check["fix"] = (f"Linear did not grant {relay} the write scope: add write to `scopes` in "
                            f"linear-app's config for {relay}, which revokes the tokens it holds")
            return check
        teams = identity.get("visibleTeams") if identity else None
        if not isinstance(teams, list):
            why = identity.get("visibleTeamsError") if identity else None
            check["fix"] = f"not checked: {why or 'linear-app could not list the teams the relay sees'}"
            return check
        check["ok"] = channel in {str(t) for t in cast(list[Any], teams)}
        if not check["ok"]:
            check["fix"] = f"add the {relay} Linear app to team {channel}"
    else:
        result, why = host.skill_json("discord-bot", "discord_bot.py",
                                      ["--identity", relay, "check", "--channel", channel])
        perms: Any = cast(dict[str, Any], result.get("defaultChannel") or {}).get("permissions") if result else None
        if not isinstance(perms, dict) or "ok" in perms:
            check["fix"] = f"not checked: {why or 'the channel permissions could not be read'}"
            return check
        p = cast(dict[str, Any], perms)
        missing = [k for k in DISCORD_POSTING if p.get(k) is not True]
        check["ok"] = not missing
        if missing:
            check["fix"] = f"give the bot {', '.join(missing)} in channel {channel}"
    return check


def branch_check(repository: str, login: str | None) -> list[SetupCheck]:
    """The questions-branch checks (answer-service spec: *Setup checks each
    questions branch takes the person's direct pushes*; *Setup suggests a
    rule guarding each questions branch*). Sets no rule."""
    name = f"questions branch of {repository} takes your direct push"
    rules: Any = None
    code, out, _ = github.run_gh(["api", f"repos/{repository}/rules/branches/questions"])
    if code == 0:
        try:
            rules = json.loads(out)
        except ValueError:
            rules = None
    access = github.write_access(repository, login) if login else None
    if not isinstance(rules, list):
        return [{"surface": "github", "channel": repository, "name": name, "ok": None,
                 "fix": "your login cannot read this branch's rules"},
                {"surface": "github", "channel": repository, "name": "questions branch guard",
                 "ok": None, "fix": _suggestion(repository, login, "could not tell whether a rule "
                                                "blocking force pushes and deletion is set")}]
    types = {str(cast(dict[str, Any], r).get("type")) for r in cast(list[Any], rules) if isinstance(r, dict)}
    refusing = sorted(types & REFUSING_RULES)
    checks: list[SetupCheck] = []
    if refusing:
        checks.append({"surface": "github", "channel": repository, "name": name, "ok": False,
                       "fix": f"answers there cannot be recorded: exempt the questions branch from "
                              f"the rule ({', '.join(refusing)}) refusing direct pushes"})
    else:
        check: SetupCheck = {"surface": "github", "channel": repository, "name": name, "ok": access}
        if not access:
            check["fix"] = f"you need write access to {repository}"
        checks.append(check)
    guarded = {"non_fast_forward", "deletion"} <= types
    guard: SetupCheck = {"surface": "github", "channel": repository, "name": "questions branch guard",
                         "ok": guarded}
    if not guarded:
        guard["fix"] = _suggestion(repository, login, "no rule blocks force pushes and deletion")
    checks.append(guard)
    return checks


def _suggestion(repository: str, login: str | None, why: str) -> str:
    text = (f"{why}: add a rule on {repository}'s questions branch blocking force pushes and "
            "deletion and allowing direct pushes")
    admin = None
    if login:
        code, out, _ = github.run_gh(["api", f"repos/{repository}/collaborators/{login}/permission"])
        if code == 0:
            try:
                admin = json.loads(out).get("permission") == "admin"
            except (ValueError, AttributeError):
                admin = None
    return text + ("" if admin else "; ask an admin of the repository to set it")


def _run_identity(store: state.Store, surface: Surface, relay: str) -> tuple[state.Check, dict[str, Any] | None]:
    """Run a relay identity's own check, and keep its
    result, and the relay's account when the check names one."""
    identity, result = _identity_check(surface, relay)
    store.setdefault("checks", {})[channel_key(surface, "")] = identity
    account = relay_account(surface, result)
    if account is not None:
        store.setdefault("relay_accounts", {})[surface] = account
    # threads.is_relay and Me.names_relay match a Discord relay only by its
    # user id. Its name, in relay_accounts["discord"], is only shown beside
    # questions.
    user_id = result.get("userId") if surface == "discord" and result else None
    if isinstance(user_id, str):
        store.setdefault("relay_accounts", {})["discord-id"] = user_id
    return identity, result


def retry_relays(store: state.Store, cfg: config.Config) -> list[Notice]:
    """Rerun each relay identity's own check whose last result is a failure,
    except the GitHub relay's while GitHub refuses requests for its rate
    limit. When one now passes, rerun its channels' posting checks whose last
    result is not a pass by this relay, and return a notice for each that fails (answer-service spec: *A failed relay check is retried at each poll*)."""
    notices: list[Notice] = []
    reset = state.parse_iso(store.get("rate_limited_until") or "")
    for surface, s in surfaces(cfg).items():
        relay = s.get("relay")
        before = store.get("checks", {}).get(channel_key(surface, ""))
        if not relay or before is None or before["ok"] is not False:
            continue
        if surface == "github" and reset is not None and reset > state.now():
            continue
        identity, result = _run_identity(store, surface, relay)
        if identity["ok"] is not True:
            continue
        for sub in s.get("subscriptions", []):
            cid = channel_id(sub)
            if cid is None:
                continue
            key = channel_key(surface, cid)
            old = store.get("checks", {}).get(key)
            # A poll that overlapped a change of relay in setup may have saved
            # the old relay's pass.
            if old is not None and old["ok"] is True and old.get("relay", relay) == relay:
                continue
            posting = _posting_check(surface, relay, cid, result)
            store.setdefault("checks", {})[key] = posting
            if posting["ok"] is False:
                notices.append(_off_notice(posting))
    return notices


def _off_notice(check: state.Check) -> Notice:
    where = f" ({check['channel']})" if "channel" in check else ""
    return {"kind": "channel-off" if where else "check-failed",
            "text": f"{check['name']}{where}: {check.get('fix', 'failed')}"}


def run_checks(cfg: config.Config, store: state.Store) -> list[SetupCheck]:
    """Run every check and return each result to show. The identity and
    posting checks' results replace the store's `checks`; the login and
    branch checks are only returned."""
    shown: list[SetupCheck] = []
    login = github.session_login(cfg.login)
    first: SetupCheck = {"surface": "login", "name": "gh is logged in as the configured login",
                         "ok": login is not None}
    if login is None:
        reset = github.spent_budgets(True).get("core")
        first["fix"] = ("set `login` to the login `gh api user` gives, or log gh in as it" if reset is None else
                        "GitHub's hourly limit is used up: run setup again after "
                        + state.iso(datetime.datetime.fromtimestamp(reset, datetime.timezone.utc)))
    shown.append(first)
    checks: dict[str, state.Check] = {}
    store["checks"] = checks
    for surface, s in surfaces(cfg).items():
        relay = s.get("relay")
        if not relay:
            if surface == "linear":
                # A team with no relay to read its membership is hidden, so
                # setup says why.
                for sub in s.get("subscriptions", []):
                    cid = channel_id(sub)
                    if cid is not None:
                        check_member(store, cfg, cid)
                        shown.append(cast(SetupCheck, dict(checks[member_key(cid)])))
            continue
        identity, result = _run_identity(store, surface, relay)
        shown.append(cast(SetupCheck, dict(identity)))
        for sub in s.get("subscriptions", []):
            cid = channel_id(sub)
            if cid is None:
                continue
            posting = _posting_check(surface, relay, cid, result if identity["ok"] else None)
            checks[channel_key(surface, cid)] = posting
            shown.append(cast(SetupCheck, dict(posting)))
            if surface == "linear":
                check_member(store, cfg, cid)
                shown.append(cast(SetupCheck, dict(checks[member_key(cid)])))
    repos = [cid for surface, cid in channels(cfg) if surface == "github" and is_repository(cid)]
    repos += [lore.repository for lore in cfg.lore if lore.repository]
    for repo in dict.fromkeys(repos):
        shown += branch_check(repo, login)
    return shown


def recheck(store: state.Store) -> list[Notice]:
    """At each opening: rerun the checks. A pending answer held until its
    channel's check passes goes back to the queue once that check passes
    (answer-service spec: *A pending answer returns to the queue once its
    channel works again*)."""
    cfg = config.load()
    run_checks(cfg, store)
    store["named_teams"] = {c.get("channel", ""): c.get("fix", "") for key, c in store.get("checks", {}).items()
                            if key.startswith(member_key("")) and c["ok"] is False}
    notices = [_off_notice(check) for check in store.get("checks", {}).values() if check["ok"] is False]
    from service import relay
    relay.return_pending(store, "check")
    return notices


# -- candidates -------------------------------------------------------------------------

def candidates(cfg: config.Config, failed: list[SetupCheck] | None = None) -> list[Candidate]:
    """The channels setup offers, the subscribed ones included. A failed read of the
    Linear teams adds a check saying why to `failed`."""
    subscribed: set[tuple[Surface, str]] = set(channels(cfg))
    out: list[Candidate] = []
    code, text, _ = github.run_gh(["api", "user/repos?per_page=100&affiliation=owner,collaborator,"
                                   "organization_member", "--paginate", "--jq", ".[].full_name"])
    repos = [line for line in text.split("\n") if is_repository(line)] if code == 0 else []
    owners = sorted({r.split("/")[0] for r in repos})
    for o in owners:
        out.append({"surface": "github", "id": o, "name": f"{o} (owner)",
                    "subscribed": ("github", o) in subscribed})
    for r in sorted(repos):
        out.append({"surface": "github", "id": r, "name": r, "subscribed": ("github", r) in subscribed})
    linear = cfg.answer_service.get("linear", {})
    user = linear.get("user")
    if isinstance(user, str) and user and linear.get("relay"):
        # Only the teams the person is a member of, as the relay reads them.
        teams = relay_calls.linear_pages(
            "query($user: ID!, $after: String) { teams(first: 100, after: $after) { pageInfo { hasNextPage endCursor } "
            "nodes { key name members(first: 1, filter: {id: {eq: $user}}) { nodes { id } } } } }",
            {"user": user}, ("teams",), linear.get("relay"))
        if isinstance(teams, str):
            if failed is not None:
                failed.append({"surface": "linear", "name": "Linear's teams can be listed", "ok": False,
                               "fix": f"Linear's teams could not be read: {teams}"})
            teams = []
        for t in teams:
            members = cast(list[Any], cast(dict[str, Any], t.get("members") or {}).get("nodes") or [])
            if isinstance(t.get("key"), str) and members:
                out.append({"surface": "linear", "id": t["key"], "name": str(t.get("name", t["key"])),
                            "subscribed": ("linear", t["key"]) in subscribed})
    relay = cfg.answer_service.get("discord", {}).get("relay")
    if relay:
        result, _ = host.skill_json("discord-bot", "discord_bot.py", ["--identity", relay, "check"])
        default = cast(dict[str, Any], (result or {}).get("defaultChannel") or {})
        if isinstance(default.get("id"), str):
            out.append({"surface": "discord", "id": default["id"], "name": str(default.get("name", "")),
                        "subscribed": ("discord", default["id"]) in subscribed})
    for surface, cid in sorted(subscribed):
        if not any(c["surface"] == surface and c["id"] == cid for c in out):
            out.append({"surface": surface, "id": cid, "name": cid, "subscribed": True})
    return out


# -- handlers -----------------------------------------------------------------------------

def _status(cfg: config.Config, store: state.Store) -> SetupStatusResponse:
    checks = run_checks(cfg, store)
    response: SetupStatusResponse = {"version": VERSION, "ok": True, "complete": complete(cfg),
                                     "config": cast(dict[str, object], dict(cfg.answer_service)),
                                     "checks": checks, "candidates": candidates(cfg, checks)}
    if cfg.login is None:
        checks.insert(0, {"surface": "login", "name": "your GitHub login", "ok": False,
                          "fix": "setup needs your GitHub login: every answer file, and every miss "
                                 "file but a hash-only one, names you by it"})
    return response


def status(request: SessionRequest) -> SetupStatusResponse | ErrorResponse:
    if not state.check_lock(request["session_id"]):
        return state.lost()
    store = state.load()
    response = _status(config.load(), store)
    state.save(store)
    return response


def save(request: SetupSaveRequest) -> SetupStatusResponse | ErrorResponse:
    """Save every channel the person chose, whatever its checks found, keep
    every key not written, and check again. When a Linear email is
    matched to no user, a saved user id stays, any other saved `user` is
    dropped, and the response's `unsaved` says why."""
    if not state.check_lock(request["session_id"]):
        return state.lost()
    login = request.get("login")
    answer_service = cast(dict[str, Any], request["config"])
    unsaved = ""
    try:
        linear = answer_service.get("linear")
        if isinstance(linear, dict) and "@" in str(cast(dict[str, Any], linear).get("user", "")):
            section = dict(cast(dict[str, Any], linear))
            found, unsaved = linear_user(section)
            del section["user"]
            user = found or config.load().answer_service.get("linear", {}).get("user")
            if isinstance(user, str) and config.is_linear_user(user):
                section["user"] = user
            answer_service = {**answer_service, "linear": section}
        config.save_answer_service(cast(config.AnswerServiceConfig, answer_service), login)
    except Refused as e:
        return {"version": VERSION, "ok": False, "error": str(e)}
    store = state.load()
    response = _status(config.load(), store)
    if unsaved:
        response["unsaved"] = unsaved
        response["checks"].insert(0, {"surface": "linear", "name": "your Linear user", "ok": False,
                                      "fix": unsaved})
    state.save(store)
    return response


def linear_user(linear: dict[str, Any]) -> tuple[str | None, str]:
    """The id of the Linear workspace user holding the email the person gave
    as `user`, found through the Linear relay, or None and why none was
    found (answer-service spec: *Setup finds the person's
    Linear user by email through the relay*)."""
    email = str(linear.get("user", "")).strip()
    relay = linear.get("relay")
    data, why = host.linear("query($email: String!) { users(filter: {email: {eqIgnoreCase: $email}}) { nodes { id } } }",
                            {"email": email}, relay if isinstance(relay, str) else None)
    if data is None:
        return None, f"Linear's users could not be read: {why}"
    nodes = cast(list[Any], cast(dict[str, Any], data.get("users") or {}).get("nodes") or [])
    found = cast(dict[str, Any], nodes[0]).get("id") if nodes else None
    if not isinstance(found, str):
        return None, f"no Linear user has the email {email}"
    return found, ""


_GITHUB_URL = re.compile(r"https://github\.com/([A-Za-z0-9-]+/[A-Za-z0-9._-]+)")
_NAMED = re.compile(r"(?<![\w/.-])([A-Za-z0-9-]+/[A-Za-z0-9._-]+)(?=#\d|[\s.,;:)!?]|$)")


def named_repositories(text: str) -> set[str]:
    """The `owner/repo` names a message gives, by GitHub URL or by name, as
    in `o/web#12`."""
    found = {m.group(1).removesuffix(".git") for m in _GITHUB_URL.finditer(text)}
    found |= {m.group(1) for m in _NAMED.finditer(text)}
    return {r for r in found if is_repository(r)}


def subscribed_repositories(cfg: config.Config) -> list[str]:
    return [c for s, c in channels(cfg) if s == "github" and is_repository(c)]


def subscribed_owners(cfg: config.Config) -> list[str]:
    """The owners subscribed whole."""
    return [c for s, c in channels(cfg) if s == "github" and not is_repository(c)]


def _subscribed(repo: str, cfg: config.Config) -> bool:
    for s, c in channels(cfg):
        if s == "github" and (c.lower() == repo.lower() or c.lower() == repo.split("/")[0].lower()):
            return True
    return False


def guess_repos(request: SetupGuessRequest) -> GuessResponse | ErrorResponse:
    """Guess the subscribed repositories a Linear team or Discord channel
    concerns from its history (answer-service spec: *Setup guesses the
    repositories a Linear or Discord channel concerns*), using the
    answer_service settings on screen, saved or not. Saves nothing. On an
    empty list, the setup screen asks the person for the repositories."""
    if not state.check_lock(request["session_id"]):
        return state.lost()
    cfg = dataclasses.replace(config.load(), answer_service=cast(config.AnswerServiceConfig, request["config"]))
    texts: list[str] = []
    if request["surface"] == "discord":
        relay = cfg.answer_service.get("discord", {}).get("relay")
        if not relay:
            return {"version": VERSION, "ok": False, "error": "no Discord relay is given to read the channel"}
        result, why = host.skill_json("discord-bot", "discord_bot.py",
                                      ["--identity", relay, "read", "--channel", request["channel"],
                                       "--limit", "100"])
        if result is None:
            return {"version": VERSION, "ok": False, "error": f"cannot read the channel: {why}"}
        texts = [str(cast(dict[str, Any], m).get("content", "")) for m in cast(list[Any], result.get("messages") or [])]
    else:
        linear = dict(cast(dict[str, Any], request["config"].get("linear") or {}))
        if "@" in str(linear.get("user", "")):
            linear["user"], why = linear_user(linear)
            if linear["user"] is None:
                return {"version": VERSION, "ok": False, "error": f"Linear team {request['channel']} is not read: {why}"}
            section: dict[str, Any] = {**request["config"], "linear": linear}
            cfg = dataclasses.replace(cfg, answer_service=cast(config.AnswerServiceConfig, section))
        # The check's result is not saved: polls would take it as true of the
        # saved settings, and the settings on screen may never be saved.
        store = state.load()
        if not check_member(store, cfg, request["channel"]):
            check = store.get("checks", {}).get(member_key(request["channel"]))
            fix = check.get("fix", "") if check else ""
            return {"version": VERSION, "ok": False, "error": f"Linear team {request['channel']} is not read: {fix}"}
        data, why = host.linear(
            "query($team: String!) { issues(first: 100, filter: {team: {key: {eq: $team}}}) "
            "{ nodes { attachments { nodes { url } } } } }", {"team": request["channel"]},
            cfg.answer_service.get("linear", {}).get("relay"))
        if data is None:
            return {"version": VERSION, "ok": False, "error": why}
        for issue in cast(list[Any], cast(dict[str, Any], data.get("issues") or {}).get("nodes") or []):
            for a in cast(list[Any], cast(dict[str, Any], cast(dict[str, Any], issue).get("attachments") or {}).get("nodes") or []):
                texts.append(str(cast(dict[str, Any], a).get("url", "")))
    found: set[str] = set()
    for text in texts:
        found |= {r for r in named_repositories(text) if _subscribed(r, cfg)}
    return {"version": VERSION, "ok": True, "repos": sorted(found)}


def create_lore(request: SetupCreateLoreRequest) -> DoneResponse | ErrorResponse:
    """Create a lore repository, clone it, and add its `lore` entry (answer-
    service spec: *Setup can create a lore repository*). Writes nothing into
    the repository."""
    if not state.check_lock(request["session_id"]):
        return state.lost()
    repo, path = request["repository"], Path(request["path"]).expanduser()
    if not is_repository(repo):
        return {"version": VERSION, "ok": False, "error": f"{repo!r} is not owner/repo"}
    serves = request["serves"]
    if not serves or not all(is_login(s) or is_repository(s) for s in serves):
        return {"version": VERSION, "ok": False, "error": "serves must name owners or owner/repo"}
    if path.exists():
        return {"version": VERSION, "ok": False, "error": f"{path} already exists"}
    # SetupCreateLoreRequest carries no visibility yet, so a request may add
    # one beyond the protocol; without it the repository is private.
    picked = cast(dict[str, Any], request).get("visibility")
    visibility = "--public" if picked == "public" else "--internal" if picked == "internal" else "--private"
    code, _, err = github.run_gh(["repo", "create", repo, visibility])
    if code != 0:
        return {"version": VERSION, "ok": False, "error": f"gh could not create {repo}: {err.strip()}"}
    code, _, err = github.run_gh(["repo", "clone", repo, str(path)])
    if code != 0:
        return {"version": VERSION, "ok": False, "error": f"gh could not clone {repo}: {err.strip()}"}
    cfg = config.load()
    raw = dict(cfg.raw)
    entries: list[Any] = list(cast(list[Any], raw.get("lore") or [])) if isinstance(raw.get("lore"), list) else []
    entry: dict[str, Any] = {"path": str(path)}
    owners = [s for s in serves if is_login(s)]
    repos = [s for s in serves if is_repository(s)]
    if owners:
        entry["owners"] = owners
    if repos:
        entry["repos"] = repos
    entries.append(entry)
    raw["lore"] = entries
    cpath = config.config_path()
    cpath.parent.mkdir(parents=True, exist_ok=True)
    tmp = cpath.with_name(cpath.name + ".tmp")
    tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(cpath)
    return {"version": VERSION, "ok": True}
