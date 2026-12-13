"""`tag`: choose whom a question in a post will tag (inquisitor spec: *A
question in a post tags one person who can decide, if there is one*, and
the requirements after it). It tags the first candidate who can decide the
question. Failing that, it tags the login the inquisitor's configuration
names, if that login can decide it and the post goes out as a GitHub App:
any other post goes out as that login, which is never tagged on its own
post. Failing both, it asks through the picker or prints the untagged line.
For a question another skill requires, the people that skill names, given
as --person, replace that choice (*A skill that requires a question may
name whom it tags*), all but the post's own login (*The post's own login
is asked, not tagged*).

Standard library only.
"""

import json
import os
import re
import subprocess
from dataclasses import dataclass
from typing import Iterator

import config
import github
from calls import read_records, unreadable_records_refusal
from common import VERSION, Refused, print_json, verdicts_dir
from contracts import TagResult, VerdictRecord
from formats import is_login, is_repository
from private_files import write_private
from qtext import UNTAGGED_LINE

_HASH = re.compile(r"[0-9a-f]{64}")
# A github-app identity's name, as its script takes it with --identity.
_IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*")


@dataclass(frozen=True)
class TagArgs:
    """hash: the question's hash, as the two calls vetted it; its verdict
    record gives its related earlier decision, what it concerns and its
    files. identity: for a post carrying the tag line that goes out
    through the github-app skill's command, that command's `--identity`;
    going through it makes the post an App's. None for any other post."""

    hash: str
    identity: str | None = None
    persons: tuple[str, ...] = ()


def person_in_session() -> bool:
    """Whether a person is in the session (inquisitor spec, Purpose):
    CLAUDE_CODE_SESSION_ATTENDED is `1`."""
    return os.environ.get("CLAUDE_CODE_SESSION_ATTENDED") == "1"


def reviewers(repository: str) -> list[str] | None:
    """The lines of `.inquisitor/reviewers` on the repository's default
    branch, or None when there is no such file or it cannot be read."""
    if not is_repository(repository):
        return None
    try:
        done = subprocess.run(
            ["gh", "api", "-H", "Accept: application/vnd.github.raw",
             f"repos/{repository}/contents/.inquisitor/reviewers"],
            capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    return [line.strip() for line in done.stdout.splitlines() if line.strip()]


def candidates(record: VerdictRecord, target: str) -> Iterator[str]:
    """The tagging candidates in order, each a login in GitHub's syntax:
    the approver of the related earlier decision, the logins listed in the
    reviewers file of what the question concerns, then the author of the
    last commit to each file it concerns."""
    related = record.get("related")
    if related:
        approver = github.decision_approver(related)
        if approver and is_login(approver):
            yield approver
    for login in reviewers(target) or []:
        if is_login(login):
            yield login
    for path in record.get("files", []):
        author = github.last_commit_author(target, path)
        if author and is_login(author):
            yield author


def _result(lines: list[str], picker: bool = False) -> TagResult:
    return {"version": VERSION, "lines": lines, "picker": picker}


def choose(record: VerdictRecord, identity: str | None) -> tuple[TagResult, str | None]:
    """The TagResult for a question (a tag, untagged, or ask through the
    picker), and the github-app identity to record with its verdict. That
    identity is the identity argument, returned only when the configured
    login is tagged for an App's post; otherwise it is None. The script
    takes the agent's word that when it passes --identity, the post goes
    out through that App."""
    target = _target(record)
    for login in candidates(record, target):
        if github.write_access(target, login) is True:
            return _result([f"@{login}"]), None
    login = github.session_login(config.load().login)
    attended = person_in_session()
    if login is None:
        return (_result([], picker=True) if attended else _result([UNTAGGED_LINE])), None
    if github.write_access(target, login) is not True:
        return _result([UNTAGGED_LINE]), None
    if identity is not None:
        return _result([f"@{login}"]), identity
    if attended:
        return _result([], picker=True), None
    return _result([UNTAGGED_LINE]), None


def choose_named(persons: tuple[str, ...], identity: str | None) -> tuple[TagResult, str | None]:
    """The TagResult for a question whose requiring skill names whom it
    tags. Each login in persons but the post's own gets a tag line, in
    order; no one's write access is checked. The post's own login is the
    one `gh api user` reads. A post through an App (identity given) goes
    out as the App's bot login, which ends in `[bot]` and so fails the
    login syntax every --person passes. When the post's own login is
    named, picker is true with a person in the session.

    When gh cannot read the login a plain post goes out as, any named
    login may be it, so a plain post is refused. For an App's post, the
    identity returned is the identity argument when a tag line names that
    login, or when it cannot be read; otherwise None. run records it with
    the verdict, and the post hook then blocks a plain gh post of the
    question (*A tag made for an App's post goes out only through
    github-app*)."""
    plain = github.gh_login()
    if plain is None and identity is None:
        raise Refused("gh cannot read the login this post goes out as, so a --person login "
                      "may be its own; run tag again once `gh api user` works")
    plain_key = plain.lower() if plain is not None else None
    own = None if identity is not None else plain_key
    lines: list[str] = []
    seen: set[str] = set()
    named_own = False
    for login in persons:
        key = login.lower()
        if key == own:
            named_own = True
        elif key not in seen:
            seen.add(key)
            lines.append(f"@{login}")
    may_tag_plain = plain_key in seen if plain_key is not None else bool(seen)
    recorded = identity if identity is not None and may_tag_plain else None
    return _result(lines, picker=named_own and person_in_session()), recorded


def _target(record: VerdictRecord) -> str:
    """The repository whose write access decides the question: the one it
    concerns, or the lore repository for a team's question."""
    concerns = record.get("concerns", {})
    target = concerns.get("repository") or concerns.get("lore")
    if target is None:
        raise Refused("this question is about one person's way of working, which is never posted")
    return target


def _record_identity(record: VerdictRecord, identity: str | None) -> None:
    """Write identity into the question's verdict record, or remove it
    when identity is None. The spec has the post hook read it: a post
    holding a tag made for an App's post goes out only through github-app
    as that identity (inquisitor spec: *A tag made for an App's post goes
    out only through github-app*). Each run of `tag` for the question
    replaces what an earlier run recorded, whether it ends in a tag,
    untagged or the picker."""
    if record.get("identity") == identity:
        return
    updated: VerdictRecord = {**record}
    if identity is None:
        updated.pop("identity", None)
    else:
        updated["identity"] = identity
    write_private(verdicts_dir() / f"{record['hash']}.json", json.dumps(updated))


def run(args: TagArgs) -> int:
    """Print a contracts.TagResult."""
    if not _HASH.fullmatch(args.hash):
        raise Refused("--hash must be a question's hash, 64 lowercase hex characters")
    if args.identity is not None and not _IDENTITY.fullmatch(args.identity):
        raise Refused("--identity must name a github-app identity")
    for login in args.persons:
        if not is_login(login):
            raise Refused(f"--person {login!r} is not a GitHub login")
    records = read_records({args.hash})
    if records is None:
        raise unreadable_records_refusal({args.hash})
    record = records.get(args.hash)
    if record is None or record["verdict"] != "ask":
        raise Refused("no `ask` verdict recorded for this hash in the last 2 hours; run the two "
                      "calls on the question first")
    if "category" in record:
        raise Refused("a question with a category goes in no post: ask the person directly, or "
                      "in the repository's private security advisory")
    if args.persons:
        if "requires" not in record:
            raise Refused("--person is only for a question another skill requires, and this "
                          "question's `ask` names no requiring skill")
        _target(record)
        result, identity = choose_named(args.persons, args.identity)
    else:
        result, identity = choose(record, args.identity)
    _record_identity(record, identity)
    print_json(result)
    return 0
