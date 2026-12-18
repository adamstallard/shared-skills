"""reach's text rules: sections that each end with a `(not a question)`
line, text others wrote fenced, no `@` outside a fence, titles with no `?`,
and the sequencer's block, the text another skill keeps between its
`<!-- sequencer:begin -->` and `<!-- sequencer:end -->` lines, left as it
was (reach spec: *Text others wrote is
fenced*, *Every text reach writes passes the inquisitor's post hook*).

Standard library only. Nothing here reads GitHub.
"""

import re

NOT_A_QUESTION = "(not a question)"
SEQ_BEGIN = "<!-- sequencer:begin -->"
SEQ_END = "<!-- sequencer:end -->"
# The footer that prose's sign adds to a post. reach drops it from a body
# it wrote before editing that body, since the edit is signed afresh.
FOOTER = re.compile(r"^prose ✓ [0-9a-f]{6}(?: \(cold read deferred to the hand-back\))?$")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
_HEADING = re.compile(r"^ {0,3}#{1,6}(?:\s|$)")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")


class TextRefused(Exception):
    """A text breaks one of reach's text rules; the message says which."""


def outside_fences(lines: list[str]) -> list[bool]:
    """For each line, whether it lies outside code fences; a fence's own
    lines count as inside. A fence closes with a run of its character at
    least as long, and nothing after it."""
    out: list[bool] = []
    fence: str | None = None
    for line in lines:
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


def fence(text: str, info: str = "text") -> str:
    """text in a backtick fence longer than any backtick run in it, so
    nothing in it notifies, links, or reads as a `Depends on` line, which
    the sequencer would take as a dependency between issues."""
    longest = max((len(m.group(0)) for m in re.finditer(r"`+", text)), default=0)
    ticks = "`" * max(3, longest + 1)
    return f"{ticks}{info}\n{text.rstrip()}\n{ticks}"


def redact_emails(text: str) -> str:
    """text with each email address replaced, so a quote stores no address
    (reach spec: *reach stores only what a person posted in public*)."""
    return _EMAIL.sub("[email address removed]", text)


def check_no_at(text: str, what: str) -> None:
    """Refuse text holding an `@` outside a code fence."""
    lines = text.split("\n")
    for line, outside in zip(lines, outside_fences(lines)):
        if outside and "@" in line:
            raise TextRefused(f"{what} holds an `@` outside a code fence, in {line.strip()!r}: "
                              "reach writes no `@`, so it mentions no one; write the name without it")


def clean_title(title: str) -> str:
    """A title with no `?` and no `@`, which the post hook and the no-mention
    rule allow: each `?` becomes nothing, each `@` nothing."""
    cleaned = " ".join(title.replace("?", "").replace("@", "").split())
    if not cleaned:
        raise TextRefused("the title is empty once its `?` and `@` are taken out")
    return cleaned


def strip_footers(body: str) -> str:
    """body without the prose footers a past signing left, outside fences."""
    lines = body.replace("\r\n", "\n").split("\n")
    keep = [line for line, outside in zip(lines, outside_fences(lines))
            if not (outside and FOOTER.match(line.strip()))]
    return "\n".join(keep)


def _starts(lines: list[str]) -> list[int]:
    """The index of each line that starts a section: a heading outside
    fences, or the sequencer's begin marker, whose block is one section
    whose text reach never touches."""
    out: list[int] = []
    in_block = False
    for i, (line, outside) in enumerate(zip(lines, outside_fences(lines))):
        if not outside:
            continue
        if line.strip() == SEQ_BEGIN:
            in_block = True
            out.append(i)
        elif line.strip() == SEQ_END:
            in_block = False
        elif not in_block and _HEADING.match(line):
            out.append(i)
    return out


def split_sections(body: str) -> list[list[str]]:
    """body's lines split into sections; the first may be text before any
    heading. Joining the sections' lines gives body back with LF line
    endings: GitHub's web editor saves CRLF."""
    lines = body.replace("\r\n", "\n").split("\n")
    starts = _starts(lines)
    cuts = sorted({0, *starts, len(lines)})
    return [lines[a:b] for a, b in zip(cuts, cuts[1:])]


def _close(section: list[str]) -> list[str]:
    """A section ending with a `(not a question)` line after a blank line,
    so it lies outside any list, with trailing blank lines kept after it."""
    end = len(section)
    while end > 0 and not section[end - 1].strip():
        end -= 1
    body, tail = section[:end], section[end:]
    if not body:
        return section
    if body[-1].strip() == NOT_A_QUESTION:
        return section
    return [*body, "", NOT_A_QUESTION, *(tail or [""])]


def close_sections(body: str) -> str:
    """body with a `(not a question)` line ending each section that lacks
    one, the sequencer's block counting as a section whose line goes below
    its end marker. It also makes line endings LF and ends the text with
    one newline."""
    out: list[str] = []
    for section in split_sections(body.rstrip("\n")):
        out += _close(section)
    while out and not out[-1].strip():
        out.pop()
    return "\n".join(out) + "\n"


def heading_of(section: list[str]) -> str | None:
    """A section's `## ` heading text, or None."""
    if section and section[0].startswith("## "):
        return section[0][3:].strip()
    return None


def section_lines(body: str, name: str) -> list[str] | None:
    """The lines of body's `## <name>` section, heading and trailing
    `(not a question)` and blank lines left out; None with no such section."""
    for section in split_sections(body):
        if heading_of(section) == name:
            inner = section[1:]
            while inner and (not inner[-1].strip() or inner[-1].strip() == NOT_A_QUESTION):
                inner = inner[:-1]
            while inner and not inner[0].strip():
                inner = inner[1:]
            return inner
    return None


def add_to_section(body: str, name: str, new: list[str]) -> str:
    """body with new lines added at the end of its `## <name>` section,
    above that section's `(not a question)` line. With no such section, a
    new one goes before the sequencer's block, or at the end without one.
    Lines others added stay; reach's old prose footers go."""
    sections = split_sections(strip_footers(body).rstrip("\n"))
    for k, section in enumerate(sections):
        if heading_of(section) != name:
            continue
        end = len(section)
        while end > 1 and (not section[end - 1].strip() or section[end - 1].strip() == NOT_A_QUESTION):
            end -= 1
        kept = section[:end]
        if len(kept) == 1:
            kept = [*kept, ""]
        sections[k] = [*kept, *new, *section[end:]]
        return close_sections("\n".join(line for s in sections for line in s))
    at = next((k for k, s in enumerate(sections) if s and s[0].strip() == SEQ_BEGIN), len(sections))
    if at > 0 and sections[at - 1] and sections[at - 1][-1].strip():
        sections[at - 1] = [*sections[at - 1], ""]
    sections.insert(at, [f"## {name}", "", *new, ""])
    return close_sections("\n".join(line for s in sections for line in s))


def replace_in_section(body: str, name: str, pattern: re.Pattern[str], line: str) -> str:
    """body with the first line of its `## <name>` section matching pattern
    replaced by line. Like add_to_section, it drops old prose footers and
    closes sections even when no line matches."""
    sections = split_sections(strip_footers(body).rstrip("\n"))
    for k, section in enumerate(sections):
        if heading_of(section) != name:
            continue
        for i, text in enumerate(section):
            if i and pattern.match(text):
                sections[k] = [*section[:i], line, *section[i + 1:]]
                return close_sections("\n".join(x for s in sections for x in s))
    return close_sections(strip_footers(body))
