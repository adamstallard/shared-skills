"""The inquisitor's configuration,
`${XDG_CONFIG_HOME:-$HOME/.config}/shared-skills/inquisitor.json`.

The inquisitor script, inquisitor.py, reads `login` and `lore`; the answer
service also reads and saves
`answer_service` (answer-service spec: *The answer service's configuration
is a section of the inquisitor's configuration*), keeping every key it does
not write.

load() is built in the implementation plan's part P2, and
save_answer_service() in its part P8a. Standard library only.
"""

import json
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Literal, TypedDict, cast

from common import Refused, config_path
from formats import is_login, is_repository


@dataclass(frozen=True)
class LoreRepo:
    """One entry of `lore`: the local clone's path, and the owners or
    repositories (`owner/repo`) whose questions it holds lore for. repository is the clone's
    origin as `owner/repo`, read from the clone, or None when unreadable."""

    path: str
    owners: tuple[str, ...] = ()
    repos: tuple[str, ...] = ()
    repository: str | None = None


class Channel(TypedDict, total=False):
    """A Linear team or Discord channel subscription: `id`, and `repos` once
    setup has guessed them."""

    id: str
    repos: list[str]


class SurfaceConfig(TypedDict, total=False):
    """One surface's object in `answer_service`. relay names the surface's
    relay identity, the bot that posts for the person, by the name its
    relay skill takes with `--identity`. On GitHub, subscriptions
    are `owner/repo` or `owner` strings; on Linear and Discord, Channel
    objects. `user` is the person's Linear or Discord user id, on those
    surfaces only."""

    relay: str
    subscriptions: list[Any]
    user: str


AnswerServiceConfig = dict[Literal["github", "linear", "discord"], SurfaceConfig]


@dataclass(frozen=True)
class Config:
    """The keys the script reads. raw is the whole file as parsed, so a save
    keeps keys nobody here writes."""

    login: str | None = None
    lore: tuple[LoreRepo, ...] = ()
    answer_service: AnswerServiceConfig = field(default_factory=lambda: {})
    raw: dict[str, Any] = field(default_factory=lambda: {})


_ORIGIN = re.compile(r"(?:https://github\.com/|ssh://git@github\.com/|git@github\.com:)"
                     r"([^/\s]+/[^/\s]+?)(?:\.git)?/?")


def origin_repository(clone: Path) -> str | None:
    """The clone's `origin` remote as `owner/repo`, when it is a github.com
    URL in https, ssh:// or git@ form naming a well-formed repository;
    otherwise None, including when git fails."""
    try:
        done = subprocess.run(["git", "-C", str(clone), "remote", "get-url", "origin"],
                              capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.SubprocessError):
        return None
    m = _ORIGIN.fullmatch(done.stdout.strip()) if done.returncode == 0 else None
    return m.group(1) if m and is_repository(m.group(1)) else None


def _strings(value: Any, check: Any) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(v for v in cast(list[Any], value) if isinstance(v, str) and check(v))


def load() -> Config:
    """The configuration, or an empty Config when the file is missing.
    Refuses (common.Refused) a file it cannot read, that is not JSON, or
    that holds no JSON object. A `login` off GitHub's login syntax is read
    as None; a `lore` entry without a string `path` is
    skipped, and owners and repositories off their syntax are dropped."""
    path = config_path()
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return Config()
    except OSError as e:
        raise Refused(f"cannot read {path}: {e.strerror}") from e
    try:
        parsed: Any = json.loads(text)
    except json.JSONDecodeError as e:
        raise Refused(f"{path} is not valid JSON: {e}") from e
    if not isinstance(parsed, dict):
        raise Refused(f"{path} does not hold a JSON object")
    raw = cast(dict[str, Any], parsed)
    login = raw.get("login")
    lore: list[LoreRepo] = []
    entries: Any = raw.get("lore")
    for entry in cast(list[Any], entries) if isinstance(entries, list) else []:
        if not isinstance(entry, dict):
            continue
        e = cast(dict[str, Any], entry)
        clone = e.get("path")
        if not isinstance(clone, str) or not clone:
            continue
        clone = str(Path(clone).expanduser())
        lore.append(LoreRepo(path=clone, owners=_strings(e.get("owners"), is_login),
                             repos=_strings(e.get("repos"), is_repository),
                             repository=origin_repository(Path(clone))))
    service: Any = raw.get("answer_service")
    return Config(login=login if isinstance(login, str) and is_login(login) else None,
                  lore=tuple(lore),
                  answer_service=cast(AnswerServiceConfig, service) if isinstance(service, dict) else {},
                  raw=raw)


_SURFACE_KEYS = {"relay", "subscriptions", "user"}
_CHANNEL_KEYS = {"id", "repos"}
_NAME = re.compile(r"[A-Za-z0-9_.-]{1,100}")


def is_linear_user(text: str) -> bool:
    return re.fullmatch(r"[A-Za-z0-9-]{1,64}", text) is not None


def _check_section(section: Any) -> AnswerServiceConfig:
    """Returns section when every key in it is one the answer-service spec
    names and every value is well formed; otherwise refuses it. With only
    those keys allowed, no secret such as a token can reach the config
    file."""
    if not isinstance(section, dict):
        raise Refused("answer_service must be a JSON object")
    out: AnswerServiceConfig = {}
    for surface, value in cast(dict[str, Any], section).items():
        if surface not in ("github", "linear", "discord"):
            raise Refused(f"answer_service has no surface {surface!r}: only github, linear and discord")
        if not isinstance(value, dict):
            raise Refused(f"answer_service.{surface} must be a JSON object")
        obj = cast(dict[str, Any], value)
        extra = set(obj) - _SURFACE_KEYS
        if surface == "github" and "user" in obj:
            extra.add("user")
        if extra:
            raise Refused(f"answer_service.{surface} holds keys it may not: {', '.join(sorted(extra))}")
        relay = obj.get("relay")
        if relay is not None and (not isinstance(relay, str) or not _NAME.fullmatch(relay)):
            raise Refused(f"answer_service.{surface}.relay must be an identity name")
        if surface == "discord" and "user" in obj and not (isinstance(obj["user"], str) and obj["user"].isdigit()):
            raise Refused("answer_service.discord.user must be a Discord user id")
        if surface == "linear" and "user" in obj and not (
                isinstance(obj["user"], str) and is_linear_user(obj["user"])):
            raise Refused("answer_service.linear.user must be a Linear user id")
        subs: Any = obj.get("subscriptions", [])
        if not isinstance(subs, list):
            raise Refused(f"answer_service.{surface}.subscriptions must be a list")
        for sub in cast(list[Any], subs):
            if surface == "github":
                if not isinstance(sub, str) or not (is_repository(sub) or is_login(sub)):
                    raise Refused(f"a GitHub subscription must be owner/repo or owner, not {sub!r}")
                continue
            if not isinstance(sub, dict) or set(cast(dict[str, Any], sub)) - _CHANNEL_KEYS:
                raise Refused(f"a {surface} subscription must be an object holding only id and repos")
            channel = cast(dict[str, Any], sub)
            if not isinstance(channel.get("id"), str) or not _NAME.fullmatch(channel["id"]):
                raise Refused(f"a {surface} subscription needs an id")
            repos: Any = channel.get("repos", [])
            if not isinstance(repos, list) or not all(isinstance(r, str) and is_repository(r)
                                                       for r in cast(list[Any], repos)):
                raise Refused(f"{surface} channel {channel['id']}: repos must list owner/repo names")
        out[surface] = cast(SurfaceConfig, obj)
    return out


def save_answer_service(section: AnswerServiceConfig, login: str | None = None) -> None:
    """Write `answer_service`, and `login` when given, keeping every other
    key in the file. A section that _check_section refuses, or a login that
    is not one, is refused (common.Refused) with nothing written, so no
    secret such as a token reaches the file."""
    checked = _check_section(section)
    if login is not None and not is_login(login):
        raise Refused(f"{login!r} is not a GitHub login")
    path = config_path()
    raw = dict(load().raw)
    raw["answer_service"] = checked
    if login is not None:
        raw["login"] = login
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(raw, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)
