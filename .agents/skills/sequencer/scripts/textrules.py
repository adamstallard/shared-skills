"""The sequencer's reading of text: `Depends on`, tie and `Builds on:`
lines, code fences, backticked names, and the inline code that makes outside
text inert.

Standard library only. Nothing here reads GitHub.
"""

import re
from dataclasses import dataclass

# <owner> holds letters, digits and `-`; <repo> adds `.` and `_` (spec: *A
# Depends on line names items by number, with or without their repository*).
# A reference ends where a letter, digit or `_` would continue it, so `#9x`
# names nothing.
_REF = re.compile(r"(?:([A-Za-z0-9-]+)/([A-Za-z0-9._-]+))?#([0-9]+)(?![A-Za-z0-9_])")
_CLOSING = ("closes", "closed", "close", "fixes", "fixed", "fix",
            "resolves", "resolved", "resolve")
_CLOSING_LINE = re.compile(r"(?i)(" + "|".join(_CLOSING) + r") ")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_CODE_SPAN = re.compile(r"(`+)([^`\n](?:.*?[^`\n])?)\1(?!`)")


@dataclass(frozen=True, order=True)
class Ref:
    """A `#<number>` or `<owner>/<repo>#<number>` reference. Where it names
    no repository, or names the one being read in any letter case,
    repository is the one being read and local is True."""

    repository: str
    number: int
    local: bool

    def text(self) -> str:
        return f"#{self.number}" if self.local else f"{self.repository}#{self.number}"


@dataclass(frozen=True)
class Tie:
    """A body line tying a pull request to an issue. closing is True for a
    line starting with a closing keyword, False for `Part of`."""

    ref: Ref
    closing: bool


def unfenced(text: str) -> list[bool]:
    """For each line of text, whether it lies outside code fences, a fence's
    own lines counting as inside. A fence opens with three or more backticks
    or tildes, indented at most three spaces (a backtick run followed by
    another backtick on its line opens none), and closes with a run of the
    same character at least as long and nothing after it; an unclosed fence
    runs to the end. Lines end only at "\n", as GitHub shows them;
    str.splitlines would also end one at "\u2028", "\x0c" and others."""
    out: list[bool] = []
    fence: str | None = None
    for line in (raw.removesuffix("\r") for raw in text.split("\n")):
        m = _FENCE.match(line)
        if fence is None:
            if m and not (m.group(1)[0] == "`" and "`" in m.group(2)):
                fence = m.group(1)
                out.append(False)
                continue
            out.append(True)
        else:
            out.append(False)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not m.group(2).strip():
                fence = None
    return out


def unfenced_lines(text: str) -> list[str]:
    """The lines of text outside code fences, a fence's own lines left out."""
    lines = [raw.removesuffix("\r") for raw in text.split("\n")]
    return [line for line, outside in zip(lines, unfenced(text)) if outside]


def _ref(m: re.Match[str], repository: str) -> Ref:
    owner, repo, number = m.group(1), m.group(2), int(m.group(3))
    if owner is None or f"{owner}/{repo}".lower() == repository.lower():
        return Ref(repository, number, True)
    return Ref(f"{owner}/{repo}", number, False)


def parse_refs(text: str, repository: str, keywords: tuple[str, ...] = ()) -> list[Ref]:
    """The references at the start of text, separated by commas or `and`,
    or by one of keywords, in any letter case, repeated before a later
    reference. They end at the first other text."""
    kw = r"(?:(?:" + "|".join(keywords) + r")\s+)?" if keywords else ""
    seps = [r"\s*,\s*(?:and\s+)?" + kw, r"\s+and\s+" + kw]
    if keywords:
        seps.append(r"\s+(?:" + "|".join(keywords) + r")\s+")
    sep = re.compile("|".join(seps), re.IGNORECASE)
    refs: list[Ref] = []
    pos = len(text) - len(text.lstrip(" \t"))
    while True:
        m = _REF.match(text, pos)
        if not m:
            return refs
        refs.append(_ref(m, repository))
        s = sep.match(text, m.end())
        if not s:
            return refs
        pos = s.end()


def depends_on(body: str, repository: str) -> list[Ref]:
    """The references of every `Depends on ` line outside code fences, in
    the order the body names them."""
    refs: list[Ref] = []
    for line in unfenced_lines(body):
        if line.startswith("Depends on "):
            refs += parse_refs(line[len("Depends on "):], repository)
    return refs


def ties(body: str, repository: str) -> list[Tie]:
    """The references of every tie line outside code fences: `Part of `
    (case-sensitive), or a closing keyword in any letter case followed by a
    space. A keyword repeated before a later reference adds it too, as in
    `Closes #1 and closes #2`."""
    out: list[Tie] = []
    for line in unfenced_lines(body):
        if line.startswith("Part of "):
            out += [Tie(r, False) for r in parse_refs(line[len("Part of "):], repository)]
            continue
        m = _CLOSING_LINE.match(line)
        if m:
            out += [Tie(r, True) for r in parse_refs(line[m.end():], repository, _CLOSING)]
    return out


def builds_on(proposal: str, repository: str) -> list[Ref]:
    """The references in the parentheses of every `Builds on:` line outside
    code fences, read by the rules of a `Depends on` line."""
    return [r for _, r in named_changes(proposal, repository)]


def named_changes(proposal: str, repository: str) -> list[tuple[str, Ref]]:
    """Each reference that builds_on gives, paired with the change name that
    stands before the parentheses on the same line."""
    out: list[tuple[str, Ref]] = []
    for line in unfenced_lines(proposal):
        if line.startswith("Builds on:") and "(" in line:
            name, _, refs = line[len("Builds on:"):].partition("(")
            out += [(name.strip(), r) for r in parse_refs(refs, repository)]
    return out


def one_line(text: str) -> str:
    """text with each line break written as a space."""
    return text.replace("\r\n", " ").replace("\r", " ").replace("\n", " ")


def inline_code(text: str) -> str:
    """text as inline code: its line breaks as spaces, delimited by a
    backtick run longer than any in it, padded with a space where it starts
    or ends with a backtick or is blank (spec: *Text from a pull request or the model
    is written inert*)."""
    text = one_line(text)
    longest = max((len(r) for r in re.findall(r"`+", text)), default=0)
    fence = "`" * (longest + 1)
    pad = " " if text.startswith("`") or text.endswith("`") or not text.strip() else ""
    return f"{fence}{pad}{text}{pad}{fence}"


def backticked_names(text: str) -> set[str]:
    """The text of each inline code span in text, stripped, empty ones
    left out."""
    return {m.group(2).strip() for m in _CODE_SPAN.finditer(text) if m.group(2).strip()}
