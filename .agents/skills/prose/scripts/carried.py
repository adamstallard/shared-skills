"""Which text of a doc or a post is carried: sentences copied unchanged from
a source, which a cold read leaves out.

prose.py calls this module, which finds a doc's source (Sources) and tells
which sentences of a text its source holds. prose.py itself fetches the source
of an edited body. Texts are Markdown. A run is the (start, end) offsets,
in the text, of consecutive carried sentences.

Standard library only.
"""

import bisect
import functools
import json
import pathlib
import re
import subprocess
import sys
from typing import Callable, Iterable, NamedTuple, Optional, Sequence, cast

HERE = pathlib.Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))
import compact  # noqa: E402

# Which lines are code, read as compaction and prose.py's verbatim_blocks read them.
# compact.py is untyped.
_fenced = cast(Callable[[list[str]], list[bool]], getattr(compact, "_fenced"))

Run = tuple[int, int]

SPEC_CHECK = HERE.parent.parent / "spec-check" / "scripts" / "spec_check.py"
# Longer than spec-check waits for the few gh calls it makes.
SPEC_CHECK_TIMEOUT = 600


# ---------------------------------------------------------------------------
# Sentences
# ---------------------------------------------------------------------------

class Sentence(NamedTuple):
    """One sentence: its offsets, which for a block's first sentence take in the
    block's list or quote marker; its words, with each run of spaces and line breaks as one
    space and no list or quote marker; the words of its whole block; and the
    heading level of that block, 0 when it is no heading of the text itself.
    An indented or quoted heading is none: it belongs to its list item or
    quote, and OpenSpec reads headings only at the start of a line."""
    start: int
    end: int
    words: str
    block: str
    level: int


_BLANKS = re.compile(r"[ \t\r\n\f\v]+")
_QUOTE = re.compile(r"[ \t]*>[ \t]?")
_HEADING = re.compile(r"(#{1,6})(?=\s|$)")
_ITEM = re.compile(r"(?:[-+*]|([0-9]{1,9})[.)])(?:[ \t]+|$)")
# A line under a heading's text, or one drawn across the page.
_RULE = re.compile(r"(?:=+|-{2,}|[*_]{3,})\s*$")
# The line under a table's header row.
_DELIMITER = re.compile(r"[ \t>]*(?=.*\|)\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)*\|?\s*$")
# A line that names a requirement in a delta: a heading, a bullet under
# REMOVED, or a FROM: or TO: line.
_TITLE = re.compile(r"(?:(FROM|TO):\s*)?(`?)###\s*Requirement:\s*(.+?)\2\s*$", re.I)
# A sentence ends at one of . ? ! and the closing quotes, brackets and markup
# after it: a link's `](url)` and an HTML end tag included.
_END = re.compile(r"[.?!](?:\]\([^()\s]*\)|</[\w-]+>|[\"'\u201d\u2019\u00bb)\]}*_`~])*(?=\s|$)")


def _normal(text: str) -> str:
    return _BLANKS.sub(" ", text).strip(" ")


class _Block:
    """Lines read as one paragraph, list item, heading, table row or line of
    code: its characters, markers left out and lines joined by a space, and
    each one's offset in the text."""

    def __init__(self, start: int, level: int = 0) -> None:
        self.start, self.level = start, level
        self.chars, self.offsets = "", list[int]()

    def add(self, text: str, start: int, end: int) -> None:
        if self.chars:
            self.chars += " "
            self.offsets.append(start)
        self.chars += text[start:end]
        self.offsets.extend(range(start, end))

    def sentences(self) -> Iterable[Sentence]:
        block, at, start = _normal(self.chars), 0, self.start
        ends = [found.end() for found in _END.finditer(self.chars)]
        for end in [*ends, len(self.chars)]:
            words = _normal(self.chars[at:end])
            if words:
                first = at + len(self.chars[at:end]) - len(self.chars[at:end].lstrip())
                last = at + len(self.chars[at:end].rstrip()) - 1
                yield Sentence(self.offsets[first] if at else start, self.offsets[last] + 1,
                               words, block, self.level)
            at = end


def _blocks(text: str) -> Iterable[_Block]:
    lines = text.split("\n")
    fenced = _fenced([line.removesuffix("\r") for line in lines])
    block: Optional[_Block] = None
    # The column where the text of the last list item starts.
    item: Optional[int] = None
    table = False
    offset = 0
    for line, below, code in zip(lines, [*lines[1:], ""], fenced):
        begin, offset = offset, offset + len(line) + 1
        end = begin + len(line.rstrip())
        at = begin
        while not code:
            quote = _QUOTE.match(text, at, end)
            if not quote:
                break
            at = quote.end()
        body = text[at:end].lstrip()
        # A line starting with `|` is a row only in a table: elsewhere it goes
        # on with its paragraph, as a wrapped shell pipe does.
        table = "|" in body and (table or bool(_DELIMITER.match(below)))
        if not body:
            if block:
                yield block
            block = None
            continue
        indent = len(text[at:end].expandtabs(4)) - len(body.expandtabs(4))
        at = end - len(body)
        start = begin + len(line) - len(line.lstrip())
        alone = code or (block is None and indent - (item or 0) >= 4)
        level = 0
        if not alone:
            heading, marker = _HEADING.match(body), _ITEM.match(body)
            # In Markdown, a line starting `2.` goes on with a paragraph,
            # unless it is the next item of a list.
            if marker and block and marker.group(1) not in (None, "1") \
                    and (item is None or indent >= item):
                marker = None
            if heading:
                alone, level = True, len(heading.group(1)) if at == begin else 0
            elif _RULE.match(body) or table:
                alone = True
            elif marker:
                if block:
                    yield block
                block, item = _Block(start), indent + max(2, marker.end())
                at += marker.end()
                body = body[marker.end():]
                if not body:
                    continue
            title = None if alone else _TITLE.match(body)
            # A bullet that names a requirement, or a FROM: or TO: line.
            if title and (title.group(1) or block and not block.chars):
                if block and block.chars:
                    yield block
                    block = None
                block = block or _Block(start)
                block.add(text, at, end)
                yield block
                block = None
                continue
        if block and (alone or block.chars and body.startswith("<!--")):
            yield block
            block = None
        if block is None:
            block = _Block(start, level)
            if not alone and item is not None and indent < item:
                item = None
        block.add(text, at, end)
        if alone or body.endswith("-->"):
            yield block
            block = None
    if block:
        yield block


@functools.lru_cache(maxsize=64)
def sentences(text: str) -> tuple[Sentence, ...]:
    """The sentences of a Markdown text, in order. Each ends at a `.`, `?` or
    `!`, with any closing quote, bracket or markup, that whitespace follows,
    or where its paragraph, list item, heading, table row or line of code
    ends."""
    return tuple(sentence for block in _blocks(text) for sentence in block.sentences())


def _runs(found: Iterable[tuple[Sentence, bool]]) -> list[Run]:
    """The runs of a text. found pairs each of its sentences, in order, with
    whether it is carried."""
    runs: list[Run] = []
    after = False
    for sentence, held in found:
        if held and after:
            runs[-1] = (runs[-1][0], sentence.end)
        elif held:
            runs.append((sentence.start, sentence.end))
        after = held
    return runs


def written(text: str, runs: Sequence[Run]) -> list[Run]:
    """The offsets of each sentence of text that no run holds."""
    return [(s.start, s.end) for s in sentences(text)
            if not any(start <= s.start and s.end <= end for start, end in runs)]


# ---------------------------------------------------------------------------
# Lines
# ---------------------------------------------------------------------------

@functools.lru_cache(maxsize=64)
def _line_starts(text: str) -> tuple[int, ...]:
    return (0, *(found.end() for found in re.finditer("\n", text)))


def within(text: str, first: int, last: int, spans: Sequence[Run]) -> list[Run]:
    """The spans that reach into lines first to last of text."""
    starts = [*_line_starts(text), len(text) + 1]
    low, high = starts[min(first, len(starts) - 1) - 1], starts[min(last, len(starts) - 1)]
    return [(start, end) for start, end in spans if start < high and end > low]


def mark(token: str) -> tuple[str, str]:
    """The marks that open and close a run of carried text in this token's
    brief."""
    return f"[carried {token}]", f"[/carried {token}]"


def marked_lines(text: str, runs: Sequence[Run], token: str, first: int, last: int) -> list[str]:
    """Lines first to last of text, with each run of carried text in them
    between this token's marks. A run that goes on past either line is
    marked as far as the lines go."""
    starts = [*_line_starts(text), len(text) + 1]
    low, high = starts[first - 1], starts[last] - 1
    opening, closing = mark(token)
    out, at = "", low
    for start, end in runs:
        shown = text[max(start, low):min(end, high)]
        if not shown.strip():
            continue
        start = max(start, low) + len(shown) - len(shown.lstrip())
        end = start + len(shown.strip())
        out += text[at:start] + opening + text[start:end] + closing
        at = end
    return (out + text[at:high]).split("\n")


def changed_sections(text: str, runs: Sequence[Run]) -> list[tuple[int, int]]:
    """The (first, last) lines of each section holding a sentence that no
    run holds. A sentence belongs to the section of the nearest heading at or
    above it, which goes on to the next heading of the same or a higher
    level; the text before the first heading is a section too."""
    starts = _line_starts(text)

    def line(offset: int) -> int:
        return bisect.bisect_right(starts, offset)

    headings = sorted({(line(s.start), s.level) for s in sentences(text) if s.level})
    found: list[tuple[int, int]] = []
    for start, _ in written(text, runs):
        above = [heading for heading in headings if heading[0] <= line(start)]
        first, level = above[-1] if above else (1, 6)
        ends = [number for number, other in headings if number > first and other <= level]
        found.append((first, ends[0] - 1 if ends else len(starts)))
    merged: list[tuple[int, int]] = []
    for first, last in sorted(set(found)):
        if merged and first <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(merged[-1][1], last))
        else:
            merged.append((first, last))
    return merged


# ---------------------------------------------------------------------------
# Comparing a text with its source
# ---------------------------------------------------------------------------

def body_runs(text: str, source: str) -> list[Run]:
    """The carried runs of an edited body, compared with the body it
    replaces."""
    held = {sentence.words for sentence in sentences(source)}
    return _runs((sentence, sentence.words in held) for sentence in sentences(text))


def _requirement(block: str) -> str:
    """The name of the requirement a line names, or ""."""
    title = _TITLE.match(block)
    return re.sub(r"[ \t]+#+[ \t]*$", "", title.group(3)).strip() if title else ""


def _section(block: str) -> str:
    """The title of a `##` heading, in lower case."""
    return re.sub(r"[ \t]+#+[ \t]*$", "", block.lstrip("#")).strip().lower()


def _requirements(spec: str) -> dict[str, set[str]]:
    """{name: its sentences, the title's and its scenarios' included} for
    each requirement of a spec."""
    found: dict[str, set[str]] = {}
    held: set[str] = set()
    for sentence in sentences(spec):
        if sentence.level == 2:
            held = set()
        elif sentence.level == 3 and _requirement(sentence.block):
            held = found.setdefault(_requirement(sentence.block), set())
        held.add(sentence.words)
    return found


def _renames(delta: str) -> dict[str, str]:
    """{new name: old name} of each requirement a delta renames."""
    found: dict[str, str] = {}
    section, old = "", ""
    for sentence in sentences(delta):
        title = _TITLE.match(sentence.block)
        if sentence.level == 2:
            section, old = _section(sentence.block), ""
        elif section == "renamed requirements" and title:
            side = (title.group(1) or "").upper()
            if side == "FROM":
                old = _requirement(sentence.block)
            elif side == "TO":
                found[_requirement(sentence.block)] = old
    return found


def delta_runs(text: str, base: str) -> list[Run]:
    """The carried runs of an open change's delta spec. base is the
    spec it is compared with: its capability's spec before the change, "" when
    there is none."""
    held, renames = _requirements(base), _renames(text)
    section = ""
    source: set[str] = set()

    def carried(sentence: Sentence) -> bool:
        nonlocal section, source
        name = _requirement(sentence.block)
        if sentence.level == 2:
            section, source = _section(sentence.block), set[str]()
            return True
        if section == "modified requirements" and sentence.level == 3 and name:
            source = held.get(renames.get(name, name), set[str]())
        if section == "removed requirements" and name:
            return name in held
        if section == "renamed requirements" and name \
                and sentence.block.upper().startswith("FROM:"):
            return name in held
        return sentence.words in source

    return _runs([(sentence, carried(sentence)) for sentence in sentences(text)])


def archive_runs(text: str, deltas: Sequence[str], new: str) -> list[Run]:
    """The carried runs of a spec in force, compared with the archived deltas
    for its capability. new is the capability when the commit creates the
    spec, else ""."""
    written_by_archive = [f"# {new} Specification", "## Purpose", "## Requirements"] if new else []
    held: set[str] = set()
    for delta in deltas:
        held |= {sentence.words for sentence in sentences(delta)}
        written_by_archive += [f"### Requirement: {name}" for name in _renames(delta)]
    for heading in written_by_archive:
        held |= {sentence.words for sentence in sentences(heading)}
    return _runs((sentence, sentence.words in held) for sentence in sentences(text))


# ---------------------------------------------------------------------------
# Finding a file's source
# ---------------------------------------------------------------------------

_DELTA = re.compile(r"openspec/changes/(?!archive/)([^/]+)/specs/(.+)/spec\.md")
_SPEC = re.compile(r"openspec/specs/(.+)/spec\.md")
_ARCHIVED = re.compile(r"openspec/changes/archive/([^/]+)/")
_ARCHIVED_DELTA = re.compile(r"openspec/changes/archive/[^/]+/specs/(.+)/spec\.md")
_OPEN = re.compile(r"openspec/changes/(?!archive/)([^/]+)/")
_DATE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}-")
_BUILDS_ON = re.compile(r"Builds on:", re.I)


def is_open_delta(path: str) -> bool:
    """Whether path is a delta spec of a change that is not archived."""
    return bool(_DELTA.fullmatch(path))


class Sources:
    """Finds the carried runs of a commit's docs. show(treeish, path) gives a
    file's text at a treeish, or None when it has no such file; names(treeish)
    lists the files under openspec/ there; a treeish of "" is the index; branch is the default branch, "" when
    the clone has none; parents are the commit's. bases holds the base spec
    each delta was compared with, by the delta's path: those an earlier call
    recorded, and those this one finds. warn is called with the reason when
    a stacked change, one whose proposal has a `Builds on:` line, is compared
    with the default branch only."""

    def __init__(self, root: str, parents: Sequence[str], branch: str,
                 show: Callable[[str, str], Optional[str]],
                 names: Callable[[str], list[str]],
                 bases: dict[str, str], warn: Callable[[str], None]) -> None:
        self.root, self.parents, self.branch = root, parents, branch
        self.show, self.names, self.bases, self.warn = show, names, bases, warn
        self._stacked: dict[str, Optional[dict[str, str]]] = {}
        self._archived: Optional[dict[str, list[str]]] = None

    def runs(self, path: str, text: str) -> Optional[list[Run]]:
        """The carried runs of the staged file at path, or None when it has
        no source."""
        delta, spec = _DELTA.fullmatch(path), _SPEC.fullmatch(path)
        if delta:
            if path not in self.bases:
                self.bases[path] = self._base(delta.group(1), delta.group(2))
            return delta_runs(text, self.bases[path])
        if spec:
            deltas = self._archived_deltas().get(spec.group(1), [])
            if deltas:
                new = all(self.show(parent, path) is None for parent in self.parents)
                return archive_runs(text, deltas, spec.group(1) if new else "")
        return None

    def _base(self, change: str, capability: str) -> str:
        """The base spec of a capability that an open change's delta changes."""
        if change not in self._stacked:
            text = self.show("", f"openspec/changes/{change}/proposal.md") or ""
            proposal = text.replace("\r\n", "\n").split("\n")
            stacked = any(_BUILDS_ON.match(line) and not code
                          for line, code in zip(proposal, _fenced(proposal)))
            self._stacked[change] = self._base_specs(change) if stacked else None
        specs = self._stacked[change]
        if specs is not None:
            return specs.get(capability, "")
        return self.branch and self.show(self.branch, f"openspec/specs/{capability}/spec.md") or ""

    def _base_specs(self, change: str) -> Optional[dict[str, str]]:
        """What spec-check's base-specs command prints for a stacked change;
        None, with a warning, when it gives none."""
        try:
            result = subprocess.run([sys.executable, str(SPEC_CHECK), "base-specs", change],
                                    cwd=self.root, capture_output=True, check=False,
                                    timeout=SPEC_CHECK_TIMEOUT)
        except (OSError, subprocess.SubprocessError) as error:
            why = str(error)
        else:
            printed = result.stdout.decode("utf-8", "replace")
            why = result.stderr.decode("utf-8", "replace").strip() or printed.strip() \
                or f"it exited {result.returncode}"
            if result.returncode == 0:
                try:
                    specs: object = json.loads(printed)
                except ValueError:
                    specs = None
                if isinstance(specs, dict):
                    return {str(name): str(text) for name, text
                            in cast(dict[object, object], specs).items()}
                why = "it printed no JSON object"
        self.warn(f"{change} builds on another change, but spec-check's base-specs command gave "
                  f"no specs for it, so its text was compared with the default branch only: {why}")
        return None

    def _archived_deltas(self) -> dict[str, list[str]]:
        """{capability: the text of each delta for it} of the changes that
        the commit moves into openspec/changes/archive/."""
        if self._archived is None:
            staged = self.names("")
            before = [name for parent in self.parents for name in self.names(parent)]
            closed = _directories(_OPEN, before) - _directories(_OPEN, staged)
            moved = {name for name in _directories(_ARCHIVED, staged)
                     - _directories(_ARCHIVED, before)
                     # `openspec archive` puts a date before the name, unless
                     # the name starts with one.
                     if {name, _DATE.sub("", name, count=1)} & closed}
            self._archived = {}
            for name in staged:
                within_archive, delta = _ARCHIVED.match(name), _ARCHIVED_DELTA.fullmatch(name)
                if within_archive and delta and within_archive.group(1) in moved:
                    self._archived.setdefault(delta.group(1), []).append(self.show("", name) or "")
        return self._archived


def _directories(pattern: re.Pattern[str], names: Iterable[str]) -> set[str]:
    return {found.group(1) for name in names if (found := pattern.match(name))}
