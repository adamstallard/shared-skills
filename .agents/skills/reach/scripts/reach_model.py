"""What reach's issues say and what follows from it: the attempt's body
and its sections, kind files, evidence, harm, the closing rules, lessons,
ways to help, the join issue, opt-outs, ideas and dismissals.

Standard library only. Nothing here reads GitHub.
"""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta

from reach_text import (add_to_section, check_no_at, clean_title, close_sections, fence,
                        redact_emails, replace_in_section, section_lines)

LABEL = "reach"
JOIN_LABEL = "reach-join"
OPT_OUT_LABEL = "reach-opt-outs"
DISMISSED_LABEL = "reach-dismissed"
IDEA_LABEL = "reach-idea"
KINDS_DIR = "reach/kinds"
DEFAULT_WINDOW = 30
GITHUB_RULES = (
    ("GitHub's Acceptable Use Policies",
     "https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies"),
    ("GitHub Community Guidelines",
     "https://docs.github.com/en/site-policy/github-terms/github-community-guidelines"),
)
# The sentence in every attempt's Expectation section saying when its
# assumption counts as holding (reach spec: *Each attempt tests a stated
# expectation*).
HOLDS = "It holds if a statement of benefit is posted within the window."
# The reasons for hiding a comment or locking a thread that count as harm;
# housekeeping ones, such as outdated, resolved or duplicate, do not
# (reach spec: *Harm GitHub shows an agent's account is recorded*).
HIDE_HARM = {"abuse", "spam", "off-topic", "low-quality"}
LOCK_HARM = {"too heated", "off-topic", "spam"}

# Section names of an attempt's issue body.
THING, KIND, COMMUNITY, RULES = "Thing", "Kind", "Community", "Rules"
EXPECTATION, STATE, HELP, EVIDENCE = "Expectation", "State", "Ways to help", "Evidence"
HARM, POSTS, CONTRIBUTIONS, LESSON = "Harm", "Posts", "Contributions", "Lesson"
# The section of a join issue's body that lists the accounts running reach.
AGENTS = "Agents"

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
REPO = re.compile(r"^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$")
REPO_URL = re.compile(r"^https://github\.com/([A-Za-z0-9-]+/[A-Za-z0-9._-]+?)/?$")
# A comment's ref (see reach_gh.Comment.ref).
REF = r"(?:issuecomment-|discussion_r|pullrequestreview-)[0-9]+"
# An issue or a pull request on GitHub, or a comment in one, by URL.
THREAD_URL = re.compile(r"^https://github\.com/([A-Za-z0-9-]+/[A-Za-z0-9._-]+)/(issues|pull)/([0-9]+)"
                        rf"(?:#({REF}))?$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_WINDOW_LINE = re.compile(r"^Window: ([0-9]+) days$")
_STATUS = re.compile(r"^Status: (waiting|started) (?:since )?(\d{4}-\d{2}-\d{2})\.?$")
_KIND_LINE = re.compile(r"^Kind: ([a-z0-9-]+)$")
_PULL_LINE = re.compile(r"^Pull request: (https://github\.com/\S+/pull/([0-9]+))$")
_WAITS = re.compile(r"^Its kind file waits")
_THING_LINE = re.compile(r"^Thing: (.+)$")
_COMMUNITY_LINE = re.compile(r"^Repository: https://github\.com/(\S+)$")
_AGENT = re.compile(r"^- (\S+)\s*$")
# _POST, _STATEMENT and _HARM_ITEM read a URL bare or in backticks: url_text
# writes a link to an issue or pull request, or to a comment in one, in
# backticks, and any other link bare, as bodies older than that hold every
# link.
_POST = re.compile(r"^- `?(https://github\.com/[^\s`]+)`? by (\S+)$")
_STATEMENT = re.compile(r"^- Statement of benefit, posted (\d{4}-\d{2}-\d{2}), read (\d{4}-\d{2}-\d{2}): `?([^\s`]+)`?$")
_HARM_ITEM = re.compile(r"^- (.+?), seen (\d{4}-\d{2}-\d{2}): `?([^\s`]+)`?$")
# A URL that starts as a link to an issue or pull request, in any
# repository and in any case, so it also matches a link to a comment in one.
_THREAD_LINK = re.compile(r"^https://github\.com/[^/\s]+/[^/\s]+/(?:issues|pull)/[0-9]+", re.I)
# GitHub's address written with http or https, with or without `www.`,
# in any case. url_text rewrites it to `https://github.com/` in a link to
# an issue, pull request or comment, and in no other link.
_GITHUB = re.compile(r"^https?://(?:www\.)?github\.com/", re.I)
# A kind file's fields. A line is a field only when fullmatch matches it
# whole against one of these; every other line is description text.
_KIND_WINDOW = re.compile(r"Window: ([0-9]+)")
_KIND_REWARD = re.compile(r"Reward: (.*)")
# The line breaks Python's splitlines splits at besides CR and LF.
_ODD_BREAK = re.compile(r"[\v\f\x1c-\x1e\x85\u2028\u2029]")
# Characters that print as blanks though Python counts them printable: the
# Hangul fillers and the braille blank.
_BLANKS = {"\u115f", "\u1160", "\u3164", "\uffa0", "\u2800"}
_OPTED = re.compile(r"^Opted out: (\S+)$")
_DURATION = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(minute|min|hour|hr|day|week)s?\b", re.I)
_MINUTES = {"minute": 1, "min": 1, "hour": 60, "hr": 60, "day": 60 * 24, "week": 60 * 24 * 7}


class Refused(Exception):
    """reach refuses what was asked; the message says why."""


def disclosure(repository: str) -> str:
    """The line in every post saying an agent wrote it, for which repository,
    and how to opt out. The promise holds because each run reads the replies
    to every post (reach spec: *A run reads every thread reach posted in*)."""
    return f'An AI agent wrote this for `{repository}`. Reply "stop" and nobody from there will post to you again.'


def repo_of(community: str) -> str:
    """A community as `owner/repo`, from that form or its GitHub URL;
    anything else is refused, since reach runs attempts only in GitHub
    repositories (reach spec: *reach posts only in GitHub issues and pull
    requests*)."""
    text = community.strip()
    if REPO.match(text):
        return text
    m = REPO_URL.match(text)
    if m:
        return m.group(1)
    raise Refused(f"{community!r} is no GitHub repository: reach runs attempts only in GitHub repositories")


def day(d: date) -> str:
    return d.isoformat()


def parse_day(text: str) -> date:
    when = _date(text) if DAY.match(text) else None
    if when is None:
        raise Refused(f"{text!r} is no date written YYYY-MM-DD")
    return when


# -- kinds --------------------------------------------------------------------


def kind_path(slug: str) -> str:
    return f"{KINDS_DIR}/{slug}.md"


# The largest count days() returns, and so the largest window kind-pr
# accepts: days() reads any larger count as this one.
MAX_DAYS = 9_999_999


def days(digits: str) -> int:
    """A count of days written as digits. Leading zeros aside, a count of
    more than 7 digits reads as 9999999, which already runs past the
    calendar's last day, so `window_end` caps both alike. Without the cap,
    int() would refuse a count of over 4300 digits, and since a run reads
    every attempt, one such count would stop the whole run."""
    digits = digits.lstrip("0")
    return MAX_DAYS if len(digits) > 7 else int(digits or "0")


def window_of(kind_text: str) -> int:
    """The days on a kind file's `Window:` line. It refuses a malformed
    kind file, as kind_fields does."""
    return kind_fields(kind_text)[0]


def reward_of(kind_text: str) -> str | None:
    """The reward a kind file's `Reward:` line names, if any. It refuses a
    malformed kind file, as kind_fields does."""
    return kind_fields(kind_text)[1]


def kind_file(slug: str, description: bytes, reward: str | None, window: int) -> str:
    """The kind file kind-pr proposes, built from its arguments: a heading,
    the `Reward:` and `Window:` fields, then the description. The fields
    come before the description so that no markup in it, such as an open
    code fence, can hide them in GitHub's rendered view."""
    # surrogateescape keeps bytes that are not UTF-8 for kind_fields to refuse.
    text = description.decode("utf-8", errors="surrogateescape")
    if any(_KIND_WINDOW.fullmatch(line) or _KIND_REWARD.fullmatch(line) for line in text.splitlines()):
        raise Refused("the description holds a `Window:` or `Reward:` line: leave it out, and give the window "
                      "with --window and the reward with --reward")
    text = text.strip("\r\n")
    if not any(_shows(ch) for ch in text):
        raise Refused("the description file is empty, or shows nothing: describe the kind")
    if not 1 <= window <= MAX_DAYS:
        raise Refused(f"--window {window}: give the window as a whole number of days from 1 to {MAX_DAYS}")
    fields: list[str] = []
    if reward is not None:
        if len(reward.splitlines()) > 1:
            raise Refused("--reward holds a line break: name the reward on one line")
        # Every post names the reward, and the posts' text check refuses any
        # `@` there. A tag such as `<details>` would hide, on GitHub, the
        # rest of each post and the `Window:` line below it in the kind file.
        for ch in "@<":
            if ch in reward:
                raise Refused(f"--reward holds `{ch}`: name the reward without it")
        fields.append(f"Reward: {reward.strip()}")
    fields.append(f"Window: {window}")
    out = "\n".join([f"# {slug}", "", *fields, "", text, ""])
    kind_fields(out)  # refuses a malformed file before the pull request exists
    return out


def kind_fields(kind_text: str) -> tuple[int, str | None]:
    """A kind file's window and reward, refusing a malformed file (reach
    spec: *A malformed kind file is refused*). This is the one place reach
    checks whether a kind file is well formed. Every caller decodes kind
    files with surrogateescape, so text that is not UTF-8 arrives here as
    surrogate characters, and a line break other
    than CR or LF is refused because Python splits lines at it and GitHub
    does not, so reach could read a field that a person sees inside
    another line."""
    if any("\udc80" <= ch <= "\udcff" for ch in kind_text):
        raise Refused("the kind file is not UTF-8 text: save it as UTF-8")
    odd = _ODD_BREAK.search(kind_text)
    if odd:
        raise Refused(f"the kind file breaks a line with {odd.group()!r}, which GitHub shows as no line break: "
                      "use only plain line breaks")
    windows = [line for line in kind_text.splitlines() if _KIND_WINDOW.fullmatch(line)]
    if not windows:
        raise Refused("the kind file has no line that is exactly `Window: <days>`, such as `Window: 30`: add that "
                      "line, or fix the one meant as it")
    if len(windows) > 1:
        raise Refused(f"the kind file has {len(windows)} Window lines, {windows!r}: keep one")
    rewards = [m.group(1).strip() for line in kind_text.splitlines() if (m := _KIND_REWARD.fullmatch(line))]
    if len(rewards) > 1:
        raise Refused(f"the kind file has {len(rewards)} `Reward:` lines, {rewards!r}: keep one")
    reward = rewards[0] if rewards else None
    if reward is not None and not any(_shows(ch) for ch in reward):
        raise Refused(f"the kind file's Reward line, {reward!r}, shows nothing: name the reward")
    m = _KIND_WINDOW.fullmatch(windows[0])
    assert m
    return days(m.group(1)), reward


def _shows(ch: str) -> bool:
    """Whether ch shows on screen: not a space, a format or control
    character, a combining mark, which shows only on another character,
    or a blank such as a Hangul filler."""
    return ch.isprintable() and not ch.isspace() and unicodedata.category(ch)[0] != "M" and ch not in _BLANKS


# -- ways to help ---------------------------------------------------------------


@dataclass(frozen=True)
class Way:
    """One way to help, as an attempt's issue lists it: `- <task> (<time>;
    <skills>)`."""

    task: str
    time: str
    skills: tuple[str, ...]
    attempt: int = 0

    def minutes(self) -> float:
        m = _DURATION.search(self.time)
        if not m:
            return float("inf")
        return float(m.group(1)) * _MINUTES[m.group(2).lower()]

    def line(self) -> str:
        return f"- {self.task} ({self.time}; {', '.join(self.skills)})"


_WAY = re.compile(r"^- (.+) \(([^;()]+); ([^()]*)\)$")


def parse_way(text: str) -> Way:
    """A way to help from `<task> | <time> | <skills, comma separated>`."""
    parts = [p.strip() for p in text.split("|")]
    if len(parts) != 3 or not all(parts):
        raise Refused(f"{text!r}: write a way to help as `<task> | <time> | <skills>`, "
                      "such as `write a getting-started page | 1 hour | writing, docs`")
    if any(c in "();" for c in parts[1] + parts[2]):
        raise Refused(f"{text!r}: leave parentheses and `;` out of a way's time and skills")
    if not _DURATION.search(parts[1]):
        raise Refused(f"{parts[1]!r}: give the time a way to help needs as minutes, hours, days or weeks")
    return Way(parts[0], parts[1], tuple(s.strip() for s in parts[2].split(",") if s.strip()))


def easiest_way(ways: list[Way], fits: list[str]) -> Way | None:
    """The way that takes the least time among those whose task or skills
    hold a word of `fits`, or among all ways when no way holds one (reach spec: *A newcomer
    is pointed to the easiest way to help that fits*)."""
    words = [f.lower() for f in fits if f.strip()]

    def fitting(w: Way) -> bool:
        text = " ".join((w.task, *w.skills)).lower()
        return any(word in text for word in words)

    pool = [w for w in ways if fitting(w)] or ways
    return min(pool, key=lambda w: (w.minutes(), w.attempt)) if pool else None


# -- an attempt -----------------------------------------------------------------


@dataclass(frozen=True)
class Statement:
    posted: date
    read: date
    url: str


@dataclass
class Attempt:
    """An attempt as its issue's body states it, and the account that opened
    the issue."""

    number: int
    open: bool
    body: str
    thing: str = ""
    kind: str = ""
    community: str = ""
    status: str = ""
    since: date | None = None
    pull: int | None = None
    posts: list[tuple[str, str]] = field(default_factory=lambda: [])
    statements: list[Statement] = field(default_factory=lambda: [])
    harm: list[tuple[str, date, str]] = field(default_factory=lambda: [])
    ways: list[Way] = field(default_factory=lambda: [])
    rules: list[str] = field(default_factory=lambda: [])
    has_lesson: bool = False
    window: int | None = None
    author: str = ""

    def accounts(self) -> set[str]:
        """The accounts that work on the attempt, lowercased: the one that
        opened its issue, and each one with a post the issue lists."""
        return {x.lower() for x in (self.author, *(account for _, account in self.posts))}

    def key(self) -> tuple[str, str, str]:
        return (self.thing.lower(), self.kind, self.community.lower())


def _date(text: str) -> date | None:
    """A date written YYYY-MM-DD, or None for one no calendar holds, such
    as 2026-13-45: anyone may edit an issue's body, and a date that stopped
    parse_attempt would stop every run."""
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def parse_attempt(number: int, is_open: bool, body: str, author: str = "") -> Attempt:
    """An attempt as its body states it. A line that fails to parse, such as
    one holding an impossible date, counts as absent."""
    a = Attempt(number, is_open, body, author=author)
    for line in section_lines(body, THING) or []:
        if m := _THING_LINE.match(line):
            a.thing = m.group(1).strip()
    for line in section_lines(body, KIND) or []:
        if m := _KIND_LINE.match(line):
            a.kind = m.group(1)
        elif m := _PULL_LINE.match(line):
            a.pull = int(m.group(2))
    for line in section_lines(body, COMMUNITY) or []:
        if m := _COMMUNITY_LINE.match(line):
            a.community = m.group(1).rstrip("/")
    for line in section_lines(body, STATE) or []:
        if (m := _STATUS.match(line)) and (since := _date(m.group(2))):
            a.status, a.since = m.group(1), since
    for line in section_lines(body, POSTS) or []:
        if m := _POST.match(line):
            a.posts.append((m.group(1), m.group(2)))
    for line in section_lines(body, EVIDENCE) or []:
        if (m := _STATEMENT.match(line)) and (posted := _date(m.group(1))) and (read := _date(m.group(2))):
            a.statements.append(Statement(posted, read, m.group(3)))
    for line in section_lines(body, HARM) or []:
        if (m := _HARM_ITEM.match(line)) and (seen := _date(m.group(2))):
            a.harm.append((m.group(1), seen, m.group(3)))
    for line in section_lines(body, HELP) or []:
        if m := _WAY.match(line):
            a.ways.append(Way(m.group(1), m.group(2).strip(),
                              tuple(s.strip() for s in m.group(3).split(",") if s.strip()), number))
    a.rules = [line for line in section_lines(body, RULES) or []]
    a.has_lesson = section_lines(body, LESSON) is not None
    for line in section_lines(body, EXPECTATION) or []:
        if m := _WINDOW_LINE.match(line):
            a.window = days(m.group(1))
    return a


@dataclass(frozen=True)
class Proposal:
    thing: str
    why: str
    kind: str
    community: str
    assumption: str
    ways: tuple[Way, ...]


def attempt_title(p: Proposal) -> str:
    return clean_title(f"Attempt: {p.thing}, by {p.kind}, in {p.community}")


def attempt_body(p: Proposal, repository: str, default_branch: str, approved: bool, today: date,
                 rules: list[tuple[str, str]], window: int = DEFAULT_WINDOW) -> str:
    """A new attempt's issue body (reach spec: *Each attempt is a GitHub
    issue that states its current state*)."""
    for what, text in (("the thing", p.thing), ("why it helps", p.why), ("the assumption", p.assumption),
                       *(("a way to help", w.task) for w in p.ways)):
        check_no_at(text, what)
    if approved:
        kind = [f"Kind: {p.kind}",
                f"File: https://github.com/{repository}/blob/{default_branch}/{kind_path(p.kind)}"]
        status = f"Status: started {day(today)}"
    else:
        kind = [f"Kind: {p.kind}", "Its kind file waits in a pull request for a person to merge it."]
        status = f"Status: waiting since {day(today)}"
    lines = [f"# {attempt_title(p)}", "",
             "One approach to bringing one thing to one community, run by reach.", "", disclosure(repository), "",
             f"## {THING}", "", f"Thing: {p.thing}", "", f"Why it helps: {p.why}", "",
             f"## {KIND}", "", *kind, "",
             f"## {COMMUNITY}", "", f"Repository: https://github.com/{p.community}", "",
             f"## {RULES}", "", *[f"- {name}: {url}" for name, url in rules], "",
             f"## {EXPECTATION}", "", f"Assumption: {p.assumption}", "", HOLDS, "",
             *([f"Window: {window} days", ""] if approved else []),
             f"## {STATE}", "", status, ""]
    if p.ways:
        lines += [f"## {HELP}", "", *[w.line() for w in p.ways], ""]
    return close_sections("\n".join(lines))


def rules_wanted(community_rules: list[tuple[str, str]]) -> list[tuple[str, str]]:
    """GitHub's rules, then the community rules the caller found, such as
    its code of conduct and contributing guide."""
    return [*GITHUB_RULES, *community_rules]


def missing_rules(a: Attempt, wanted: list[tuple[str, str]]) -> list[tuple[str, str]]:
    text = "\n".join(a.rules)
    return [(name, url) for name, url in wanted if url not in text]


# -- edits of an attempt's body -------------------------------------------------


def with_rules(body: str, rules: list[tuple[str, str]]) -> str:
    return add_to_section(body, RULES, [f"- {name}: {url}" for name, url in rules])


def url_text(url: str) -> str:
    """A URL as reach writes it. Each `@` and backtick is percent-encoded,
    which leaves the link working, so that no `@` mentions anyone and no
    backtick ends a code span. A link to an issue or pull request, or to
    a comment in one, is inline code (reach spec: *A link into another
    repository's thread is inline code*). Links into reach's own
    repository are inline code too, which is simpler than telling them
    from links into others. Such
    a link written with `http://` or `www.` is written as
    `https://github.com/`, the only form the patterns that read reach's
    issue bodies back, such as _POST, accept."""
    text = url.replace("@", "%40").replace("`", "%60")
    thread = _GITHUB.sub("https://github.com/", text)
    return f"`{thread}`" if _THREAD_LINK.match(thread) else text


def with_count(body: str, value: str, what: str, url: str, today: date) -> str:
    check_no_at(what, "the count's description")
    return add_to_section(body, EVIDENCE, [f"- Public count, read {day(today)}: {value} {what}, {url_text(url)}"])


def with_statement(body: str, url: str, posted: date, today: date) -> str:
    return add_to_section(body, EVIDENCE,
                          [f"- Statement of benefit, posted {day(posted)}, read {day(today)}: {url_text(url)}"])


def with_harm(body: str, what: str, url: str, today: date) -> str:
    return add_to_section(body, HARM, [f"- {what}, seen {day(today)}: {url_text(url)}"])


def with_post(body: str, url: str, agent: str) -> str:
    return add_to_section(body, POSTS, [f"- {url_text(url)} by {agent}"])


def with_contribution(body: str, handle: str, when: date, link: str, comment: str) -> str:
    """A contribution's line: the handle, the work's date and link, and a
    link to the comment that pointed to the work, which marks that comment
    as answered."""
    return add_to_section(body, CONTRIBUTIONS,
                          [f"- {handle}, {day(when)}: {url_text(link)}, from {url_text(comment)}"])


def with_pull(body: str, url: str) -> str:
    return add_to_section(body, KIND, [f"Pull request: {url}"])


def started(body: str, repository: str, default_branch: str, kind: str, today: date, window: int) -> str:
    body = replace_in_section(body, STATE, _STATUS, f"Status: started {day(today)}")
    body = add_to_section(body, EXPECTATION, [f"Window: {window} days"])
    body = replace_in_section(body, KIND, _WAITS, "Its kind was approved when a person merged its pull request.")
    return add_to_section(body, KIND, [
        f"File: https://github.com/{repository}/blob/{default_branch}/{kind_path(kind)}"])


def with_lesson(body: str, lesson: list[str]) -> str:
    return add_to_section(body, LESSON, lesson)


# -- closing --------------------------------------------------------------------


def window_end(since: date, window: int) -> date:
    """The last day of a window; a window past the calendar's end ends
    there, rather than stopping every run with an overflow."""
    return since + timedelta(days=min(window, (date.max - since).days))


def statements_in_window(a: Attempt, window: int) -> list[Statement]:
    if a.since is None:
        return []
    end = window_end(a.since, window)
    return [s for s in a.statements if a.since <= s.posted <= end]


def close_reason(a: Attempt, window: int, today: date) -> str | None:
    """Why a started attempt closes now, or None (reach spec: *Attempts
    with no net benefit are closed*)."""
    if a.status != "started" or a.since is None:
        return None
    if len(a.harm) > len(a.statements):
        return "harm"
    if today > window_end(a.since, window) and not statements_in_window(a, window):
        return "window"
    return None


NEXT = {
    "harm": "try an approach that asks less of the community, or a community that has asked for this kind of help",
    "window": "try a different kind, or ask the people it reaches to say in public whether the thing helped them",
    "refused": "propose an approach that answers the reasons given on the refused pull request",
    "person": "read the reasons given on this issue before trying a similar attempt",
}


def lesson(a: Attempt, reason: str, window: int, pull_url: str = "") -> list[str]:
    """A closed attempt's lesson (reach spec: *Each attempt tests a stated
    expectation*)."""
    appeared = "appeared" if statements_in_window(a, window) else "did not appear"
    seen = f"A statement of benefit within {window} days: {appeared}."
    if reason == "harm":
        entries = "entry" if len(a.harm) == 1 else "entries"
        why = (f"Why it closed: it drew more harm ({len(a.harm)} {entries}) than statements of benefit "
               f"({len(a.statements)}).")
    elif reason == "window":
        why = (f"Why it closed: reach found no statement of benefit within {window} days, so its assumption "
               "did not hold.")
    elif reason == "refused":
        why = f"Why it closed: its kind was refused, since the pull request proposing it, {pull_url}, was closed unmerged."
    else:
        why = "Why it closed: a person closed its issue."
    if a.status != "started":
        seen = "Its assumption was never tested, since the attempt never started."
    return [why, "", seen, "", f"Next time: {NEXT[reason]}."]


# -- harm -----------------------------------------------------------------------


def hide_harm(reason: str) -> str | None:
    r = reason.strip().lower().replace("_", "-")
    return f"Hidden comment ({r})" if r in HIDE_HARM else None


def lock_harm(reason: str) -> str | None:
    r = reason.strip().lower().replace("_", " ").replace("-", " ")
    r = "off-topic" if r == "off topic" else r
    return f"Locked issue ({r})" if r in LOCK_HARM else None


# -- the join issue, opt-outs, ideas and dismissals -----------------------------


def join_body(agent: str, repository: str) -> str:
    return close_sections("\n".join([
        "# Join reach", "",
        "reach runs public experiments that bring valuable things to the people they can help. "
        "Anyone may help. Say here that you would like to help, or ask how you can, and an agent "
        "will reply with an easy way to start.", "", disclosure(repository), "",
        f"## {AGENTS}", "", "The accounts that run reach here:", "", f"- {agent}", ""]))


def listed_agents(body: str) -> set[str]:
    """The accounts a join issue's body lists, lowercased. A line that
    is not `- <account>`, as after a hand edit, lists no one."""
    return {m.group(1).lower() for line in section_lines(body, AGENTS) or [] if (m := _AGENT.match(line))}


def with_agent(body: str, agent: str) -> str:
    return add_to_section(body, AGENTS, [f"- {agent}"])


def opt_outs_body(repository: str) -> str:
    return close_sections("\n".join([
        "# reach opt-outs", "",
        "Each comment below names an account or community that asked reach to stop, or complained "
        f"about it. Agents running reach in `{repository}` post to no account and in no community listed here.",
        "", disclosure(repository), ""]))


def opt_out_comment(who: str, link: str, repository: str) -> str:
    """The comment that lists one opt-out: the account or community, without
    an `@`, which would notify it, a link to its request or complaint, and the
    line saying an agent wrote the comment; nothing else about them (reach spec: *Every opt-out is
    listed where each run finds it*)."""
    name = opt_out_name(who)
    return close_sections(f"Opted out: {name}\n\nLink: {url_text(link)}\n\n{disclosure(repository)}\n")


def opt_out_name(who: str) -> str:
    """The name that posts are checked against: a login, or a community
    as `owner/repo`. It accepts a login with or without `@`, and a
    repository as `owner/repo` or by its GitHub URL."""
    name = re.sub(r"^(?:https?://)?github\.com/", "", who.strip().lstrip("@")).rstrip("/").removesuffix(".git")
    if not name or "@" in name or " " in name or "://" in name:
        raise Refused(f"{who!r} is no account or `owner/repo`")
    return name


def opted_out(comment: str) -> set[str]:
    """The accounts and communities a comment on the opt-out list enters,
    lowercased."""
    return {m.group(1).lower() for line in comment.split("\n") if (m := _OPTED.match(line.strip()))}


def idea_title(title: str) -> str:
    return clean_title(f"Idea: {title}")


def idea_body(title: str, login: str, link: str, quote: str, repository: str) -> str:
    """A `reach-idea` issue's body: the idea quoted in a fence, a link to the
    comment that gave it, and credit to the comment's writer."""
    return close_sections("\n".join([
        f"# {idea_title(title)}", "",
        f"From {login}, in {link}:", "",
        fence(redact_emails(quote)), "",
        f"Credit: {login} gave this. An attempt drawn from it starts only once its kind is approved, "
        "like any other attempt.", "", disclosure(repository), ""]))


def reply_text(quote: str, link: str, way: Way | None, attempt_url: str, repository: str, rest: str = "") -> str:
    """A reply to a person who joined. It holds a link to their
    comment, which marks it as answered; what they said, fenced; and
    `way`, or, when it is None, a line saying that no attempt lists a way to
    help."""
    lines = [f"Thank you for offering to help. You wrote, in {url_text(link)}:", "", fence(redact_emails(quote)), ""]
    if way is not None:
        lines += [f"The quickest way to help that fits: {way.task}, which takes about {way.time}. "
                  f"Its attempt is {attempt_url}.", ""]
    else:
        lines += ["No attempt lists a way to help yet; the join issue will list them as attempts start.", ""]
    if rest.strip():
        check_no_at(rest, "the reply")
        lines += [rest.strip(), ""]
    lines += [disclosure(repository), ""]
    return close_sections("\n".join(lines))


def dismissed_body(repository: str) -> str:
    return close_sections("\n".join([
        "# reach dismissals", "",
        f"Each comment below links comments that need no answer from the agents running reach in `{repository}`, "
        "such as a thanks. reach's runs read these links to know which comments an agent has already looked at.",
        "", disclosure(repository), ""]))


def dismiss_text(urls: list[str], repository: str) -> str:
    """One comment linking comments that need nothing from reach, such as a
    thanks. reach stores nothing else about a dismissal: judge lists no
    comment that a reach agent's text links, so these links alone keep the
    comments off its list."""
    lines = ["These comments need nothing from reach, so its runs no longer list them:", "",
             *[f"- {url_text(u)}" for u in urls], "", disclosure(repository), ""]
    return close_sections("\n".join(lines))


def post_text(draft: str, rewards: list[str], repository: str) -> str:
    """A post for an attempt: the draft, a line saying an AI agent wrote it,
    and each reward the post offers or earns someone (reach spec: *Every post
    says it comes from an agent*)."""
    check_no_at(draft, "the post")
    lines = [draft.strip(), "", disclosure(repository)]
    for r in rewards:
        check_no_at(r, "the reward")
        lines.append(f"Reward: {r.rstrip('.')}.")
    return close_sections("\n".join(lines))
