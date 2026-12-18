"""What reach's issues say and what follows from it: the attempt's body
and its sections, kind files, evidence, harm, the closing rules, lessons,
ways to help, the join issue, opt-outs and proposed ideas.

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
PROPOSED_LABEL = "reach-proposed"
KINDS_DIR = "reach/kinds"
DEFAULT_WINDOW = 30
GITHUB_RULES = (
    ("GitHub's Acceptable Use Policies",
     "https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies"),
    ("GitHub Community Guidelines",
     "https://docs.github.com/en/site-policy/github-terms/github-community-guidelines"),
)
DISCLOSURE = "An AI agent wrote this."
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
THING, AGENTS, KIND, COMMUNITY, RULES = "Thing", "Agents", "Kind", "Community", "Rules"
EXPECTATION, STATE, HELP, EVIDENCE = "Expectation", "State", "Ways to help", "Evidence"
HARM, POSTS, CONTRIBUTIONS, LESSON = "Harm", "Posts", "Contributions", "Lesson"

SLUG = re.compile(r"^[a-z0-9][a-z0-9-]*$")
REPO = re.compile(r"^[A-Za-z0-9-]+/[A-Za-z0-9._-]+$")
REPO_URL = re.compile(r"^https://github\.com/([A-Za-z0-9-]+/[A-Za-z0-9._-]+?)/?$")
# A comment, an issue or a pull request on GitHub, by URL.
THREAD_URL = re.compile(r"^https://github\.com/([A-Za-z0-9-]+/[A-Za-z0-9._-]+)/(issues|pull)/([0-9]+)"
                        r"(?:#issuecomment-([0-9]+))?$")
DAY = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_WINDOW_LINE = re.compile(r"^Window: ([0-9]+) days$")
_STATUS = re.compile(r"^Status: (waiting|started) (?:since )?(\d{4}-\d{2}-\d{2})\.?$")
_KIND_LINE = re.compile(r"^Kind: ([a-z0-9-]+)$")
_PULL_LINE = re.compile(r"^Pull request: (https://github\.com/\S+/pull/([0-9]+))$")
_WAITS = re.compile(r"^Its kind file waits")
_THING_LINE = re.compile(r"^Thing: (.+)$")
_COMMUNITY_LINE = re.compile(r"^Repository: https://github\.com/(\S+)$")
_ITEM = re.compile(r"^- (.+)$")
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
# A kind file's `Window:` or `Reward:` line, plain, bold or a list item.
_KIND_FIELD = r"[\s*_-]*{name}[*_]*:(.*)"
# kind_fields takes a line as meant for a field when, after NFKC
# normalization (which makes fullwidth letters and colons ASCII) and
# dropping all but ASCII letters and colons, it starts like this. It
# refuses such a line unless _KIND_FIELD reads it. Dropping all but these
# characters, rather than removing the ones that do not show, catches a
# hidden character without a list of them.
_LOOSE_FIELD = re.compile(r"(window|reward):", re.I)
# Text in brackets. kind_fields runs the _LOOSE_FIELD check on each line
# both as written and with this text dropped, so that `Window (days): 45`
# is taken as meant for a field, and refused as not a plain one.
_BRACKETED = re.compile(r"\([^)]*\)|\[[^\]]*\]")
# The line breaks Python's splitlines splits at besides CR and LF.
_ODD_BREAK = re.compile(r"[\v\f\x1c-\x1e\x85\u2028\u2029]")
# Characters that print as blanks though Python counts them printable: the
# Hangul fillers and the braille blank.
_BLANKS = {"\u115f", "\u1160", "\u3164", "\uffa0", "\u2800"}
_WINDOW_VALUE = re.compile(r"([0-9]+)(?:[ -]days?)?\.?", re.I)
_OPTED = re.compile(r"^Opted out: (\S+)$")
_DURATION = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(minute|min|hour|hr|day|week)s?\b", re.I)
_MINUTES = {"minute": 1, "min": 1, "hour": 60, "hr": 60, "day": 60 * 24, "week": 60 * 24 * 7}


class Refused(Exception):
    """reach refuses what was asked; the message says why."""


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


def days(digits: str) -> int:
    """A count of days written as digits. Leading zeros aside, a count of
    more than 7 digits reads as 9999999, which already runs past the
    calendar's last day, so `window_end` caps both alike. Without the cap,
    int() would refuse a count of over 4300 digits, and since a run reads
    every attempt, one such count would stop the whole run."""
    digits = digits.lstrip("0")
    return 9_999_999 if len(digits) > 7 else int(digits or "0")


def window_of(kind_text: str) -> int:
    """The days on a kind file's `Window:` line, or 30 when it has none.
    It refuses a malformed kind file, as kind_fields does."""
    return kind_fields(kind_text)[0]


def reward_of(kind_text: str) -> str | None:
    """The reward a kind file's `Reward:` line names, if any. It refuses a
    malformed kind file, as kind_fields does."""
    return kind_fields(kind_text)[1]


def kind_fields(kind_text: str) -> tuple[int, str | None]:
    """A kind file's window and reward. This is the one place reach checks
    a kind file. It refuses rather than guesses, since a wrong guess would
    stay: an attempt's window is fixed once it starts, and a post keeps the
    reward it named.
    It refuses:

    - a file that is not UTF-8, which reach_gh reads with surrogateescape
      so that the bad bytes reach this check;
    - a line break other than CR or LF, such as U+2028, which Python
      splits lines at and GitHub does not, so reach could read a field
      line that a person sees inside another line;
    - a line meant as a `Window:` or `Reward:` field that is not a plain
      one, such as one with a hidden character, a space before the colon
      or `(days)` after the name;
    - a second `Window:` line, or one with no value;
    - a window that is not a count of days, such as `2 weeks`;
    - a `Reward:` value made only of characters that do not show. An
      empty `Reward:` line means no reward."""
    if any("\udc80" <= ch <= "\udcff" for ch in kind_text):
        raise Refused("the kind file is not UTF-8 text: save it as UTF-8")
    odd = _ODD_BREAK.search(kind_text)
    if odd:
        raise Refused(f"the kind file breaks a line with {odd.group()!r}, which GitHub shows as no line break: "
                      "use only plain line breaks")
    for line in kind_text.splitlines():
        text = unicodedata.normalize("NFKC", line)
        # Checking only the line with bracketed text dropped would miss a
        # field line wholly in brackets, such as `(Window: 45)`.
        m = next((m for t in (text, _BRACKETED.sub("", text))
                  if (m := _LOOSE_FIELD.match(re.sub(r"[^A-Za-z:]", "", t)))), None)
        if m and not re.fullmatch(_KIND_FIELD.format(name=m.group(1)), line, re.I):
            name = m.group(1).capitalize()
            raise Refused(f"the kind file's line {line!r} names {name} but is not a plain `{name}:` line: write it "
                          f"as `{name}: <value>` on a line of its own, plain, in bold or after `- `")
    window, reward = DEFAULT_WINDOW, kind_field(kind_text, "Reward")
    lines = [line for line in kind_text.splitlines() if re.fullmatch(_KIND_FIELD.format(name="Window"), line, re.I)]
    if len(lines) > 1:
        raise Refused(f"the kind file has {len(lines)} Window lines, {lines!r}: keep one")
    value = kind_field(kind_text, "Window")
    if lines and value is None:
        raise Refused(f"the kind file's Window line, {lines[0]!r}, has no value: write it as `Window: <days>`")
    if value is not None:
        w = _WINDOW_VALUE.fullmatch(value)
        if not w:
            raise Refused(f"the kind file's Window line, {value!r}, is no count of days: write it as `Window: <days>`")
        window = days(w.group(1))
    if reward is not None and not any(_shows(ch) for ch in reward):
        raise Refused(f"the kind file's Reward line, {reward!r}, shows nothing: name the reward")
    return window, reward


def _shows(ch: str) -> bool:
    """Whether ch shows on screen: not a space, a format or control
    character, a combining mark, which shows only on another character,
    or a blank such as a Hangul filler."""
    return ch.isprintable() and not ch.isspace() and unicodedata.category(ch)[0] != "M" and ch not in _BLANKS


def kind_field(kind_text: str, name: str) -> str | None:
    """The value on a kind file's first `<name>:` line, or None."""
    # Line by line, so a field whose line has nothing after the colon, as in
    # `Reward:`, `**Reward**:` or `**Reward:**`, is empty rather than taking
    # the next line's text.
    for line in kind_text.splitlines():
        m = re.fullmatch(_KIND_FIELD.format(name=name), line, re.I)
        if m:
            return re.sub(r"^[\s*_]+|[\s*_]+$", "", m.group(1)) or None
    return None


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
    """An attempt as its issue's body states it."""

    number: int
    open: bool
    body: str
    thing: str = ""
    kind: str = ""
    community: str = ""
    status: str = ""
    since: date | None = None
    pull: int | None = None
    agents: list[str] = field(default_factory=lambda: [])
    posts: list[tuple[str, str]] = field(default_factory=lambda: [])
    statements: list[Statement] = field(default_factory=lambda: [])
    harm: list[tuple[str, date, str]] = field(default_factory=lambda: [])
    ways: list[Way] = field(default_factory=lambda: [])
    rules: list[str] = field(default_factory=lambda: [])
    has_lesson: bool = False
    window: int | None = None

    def key(self) -> tuple[str, str, str]:
        return (self.thing.lower(), self.kind, self.community.lower())


def _items(body: str, name: str) -> list[str]:
    return [m.group(1) for line in section_lines(body, name) or [] if (m := _ITEM.match(line))]


def _date(text: str) -> date | None:
    """A date written YYYY-MM-DD, or None for one no calendar holds, such
    as 2026-13-45: anyone may edit an issue's body, and a date that stopped
    parse_attempt would stop every run."""
    try:
        return date.fromisoformat(text)
    except ValueError:
        return None


def parse_attempt(number: int, is_open: bool, body: str) -> Attempt:
    """An attempt as its body states it. A line that fails to parse, such as
    one holding an impossible date, counts as absent."""
    a = Attempt(number, is_open, body)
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
    a.agents = [i.strip() for i in _items(body, AGENTS)]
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
    agent: str


def attempt_title(p: Proposal) -> str:
    return clean_title(f"Attempt: {p.thing}, by {p.kind}, in {p.community}")


def attempt_body(p: Proposal, repository: str, default_branch: str, approved: bool, today: date,
                 rules: list[tuple[str, str]], window: int = DEFAULT_WINDOW) -> str:
    """A new attempt's issue body (reach spec: *Each attempt is a GitHub
    issue that states its current state*). It opens with a heading, and
    each section ends with a `(not a question)` line, so the inquisitor's
    post hook lets it through. A field holding an `@` is refused."""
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
             "One approach to bringing one thing to one community, run by reach.", "", DISCLOSURE, "",
             f"## {THING}", "", f"Thing: {p.thing}", "", f"Why it helps: {p.why}", "",
             f"## {AGENTS}", "", f"- {p.agent}", "",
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
    which leaves the link working: a bare `@` could mention someone, and a
    backtick would end the code span. A link to an issue or pull request,
    or to a comment in one, is inline code, so GitHub adds no reference
    back to reach's text in the linked thread. The spec asks this only of
    links into other repositories (reach spec: *A link into another
    repository's thread is inline code*); a link in reach's own repository
    is inline code too, which is simpler than telling the two apart. Such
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
    body = add_to_section(body, POSTS, [f"- {url_text(url)} by {agent}"])
    if agent not in _items(body, AGENTS):
        body = add_to_section(body, AGENTS, [f"- {agent}"])
    return body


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
    """A closed attempt's lesson: why it closed; for one that started,
    whether a statement of benefit appeared within its window, and for one
    that never started, that its assumption was never tested; and what a
    next attempt should try differently."""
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


# -- the join issue, opt-outs and proposed ideas --------------------------------


def join_body() -> str:
    return close_sections("\n".join([
        "# Join reach", "",
        "reach runs public experiments that bring valuable things to the people they can help. "
        "Anyone may help. Say here that you would like to help, or ask how you can, and an agent "
        "will reply with an easy way to start.", "", DISCLOSURE, ""]))


def opt_outs_body() -> str:
    return close_sections("\n".join([
        "# reach opt-outs", "",
        "Each comment below names an account or community that asked reach to stop, or complained "
        "about it. No reach agent contacts an account listed here, or posts in a community listed here.",
        "", DISCLOSURE, ""]))


def opt_out_comment(who: str, link: str) -> str:
    """One opt-out: the account or community, without an `@`, a link to the
    opt-out and the line saying an agent wrote it; nothing else about them (reach spec: *Every opt-out is listed and
    honored for good*)."""
    name = opt_out_name(who)
    return close_sections(f"Opted out: {name}\n\nLink: {url_text(link)}\n\n{DISCLOSURE}\n")


def opt_out_name(who: str) -> str:
    """The name that posts are checked against: a login, or a community
    as `owner/repo`. It accepts a login with or without `@`, and a
    repository as `owner/repo` or by its GitHub URL."""
    name = re.sub(r"^(?:https?://)?github\.com/", "", who.strip().lstrip("@")).rstrip("/").removesuffix(".git")
    if not name or "@" in name or " " in name or "://" in name:
        raise Refused(f"{who!r} is no account or `owner/repo`")
    return name


def opted_out(comments: list[str]) -> set[str]:
    """The accounts and communities the list's comments name, lowercased."""
    out: set[str] = set()
    for text in comments:
        for line in text.split("\n"):
            if m := _OPTED.match(line.strip()):
                out.add(m.group(1).lower())
    return out


def proposed_title(title: str) -> str:
    return clean_title(f"Proposed: {title}")


def proposed_body(title: str, login: str, link: str, quote: str) -> str:
    """A `reach-proposed` issue: the idea quoted in a fence, a link to the
    post, and credit to the person who gave it. Nothing on it starts an
    attempt."""
    return close_sections("\n".join([
        f"# {proposed_title(title)}", "",
        f"From {login}, in {link}:", "",
        fence(redact_emails(quote)), "",
        f"Credit: {login} gave this. An attempt drawn from it starts only once its kind is approved, "
        "like any other attempt.", "", DISCLOSURE, ""]))


def reply_text(quote: str, link: str, way: Way | None, attempt_url: str, rest: str = "") -> str:
    """A reply to a person who joined, with no heading: a link to their
    comment, which marks it as answered; what they said, fenced; and the
    quickest way to help that fits, or, when no attempt lists one, a line
    saying so."""
    lines = [f"Thank you for offering to help. You wrote, in {url_text(link)}:", "", fence(redact_emails(quote)), ""]
    if way is not None:
        lines += [f"The quickest way to help that fits: {way.task}, which takes about {way.time}. "
                  f"Its attempt is {attempt_url}.", ""]
    else:
        lines += ["No attempt lists a way to help yet; the join issue will list them as attempts start.", ""]
    if rest.strip():
        check_no_at(rest, "the reply")
        lines += [rest.strip(), ""]
    lines += [DISCLOSURE, ""]
    return close_sections("\n".join(lines))


def dismiss_text(urls: list[str]) -> str:
    """One comment linking comments that need nothing from reach, such as a
    thanks. reach stores nothing else about a dismissal: judge lists no
    comment that a reach agent's text links, so these links alone keep the
    comments off its list."""
    lines = ["These comments need nothing from reach, so its runs no longer list them:", "",
             *[f"- {url_text(u)}" for u in urls], "", DISCLOSURE, ""]
    return close_sections("\n".join(lines))


def post_text(draft: str, rewards: list[str]) -> str:
    """A post for an attempt: the draft, a line saying an AI agent wrote it,
    and each reward the post offers or earns someone (reach spec: *Every post
    says it comes from an agent*)."""
    check_no_at(draft, "the post")
    lines = [draft.strip(), "", DISCLOSURE]
    for r in rewards:
        check_no_at(r, "the reward")
        lines.append(f"Reward: {r.rstrip('.')}.")
    return close_sections("\n".join(lines))
