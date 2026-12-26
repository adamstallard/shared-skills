"""The text the sequencer writes, between its markers: the order's issue and
each item's block. Also reads back what a run needs from the order's issue,
and places text between markers in a body.

Standard library only.
"""

import re

import record
from textrules import unfenced
from order import FEWEST_BROKEN, NO_CITATIONS, OVERRIDDEN, Order, Previous

BEGIN = "<!-- sequencer:begin -->"
END = "<!-- sequencer:end -->"
OUT_OF_DATE = "This order is out of date: the order's issue is full."
LIMIT = 65536
PERMISSIONS = "Permissions were not read: writers are counted by author association."
RELATIONS = '"Blocked by" relations were not read.'

_ITEM = re.compile(r"^- ([0-9]+)\\\. #([0-9]+)(?: — (.*))?$")
# `age` is the mark on orders published by earlier versions of the script. It
# is read so that their cycles keep their since time.
_HOW = "|".join(re.escape(how) for how in (FEWEST_BROKEN, NO_CITATIONS, OVERRIDDEN, "age"))
_CYCLE = re.compile(r"in a cycle with ((?:#[0-9]+)(?:(?:, | and )#[0-9]+)*), ordered by (?:" + _HOW + ")"
                    r"(?: since ([0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}) UTC)?(?: · |$)")
_REFUSED = re.compile(r"^- #([0-9]+): (the edit was refused|its body could not be read)$")


def issue_text(order: Order, extra: list[str], refused: dict[int, str], full: bool = False) -> str:
    """The order's issue's text between its markers: `# Order`, then the
    statements, one line per item, the edges not counted, each reviewer's
    next review, the items with no block, and the record of checked pairs.

    Where an item has a block, its line names what it
    waits on by number and gives no reason, since its block gives the
    reasons. The line is in full, reasons included, for each item in
    refused, which has no block, and for every item where full is set, as
    `order` prints it (spec: *`order` and items with no block keep reasons
    on the line*)."""
    parts: list[str] = ["# Order", ""]
    statements = order.statements + extra
    if statements:
        parts += statements + [""]
    for ln in order.lines:
        entries = ln.segments if full or ln.number in refused else ln.short
        tail = (" — " + " · ".join(entries)) if entries else ""
        parts.append(f"- {ln.place}\\. #{ln.number}{tail}")
    if not order.lines:
        parts.append("No open item.")
    if order.not_counted:
        parts += ["", "Not counted:"] + [f"- {t}" for t in order.not_counted]
    if order.next_reviews:
        parts += ["", "Next reviews:"] + [f"- {_code(r)}: #{n}" for r, n in order.next_reviews]
    if refused:
        parts += ["", "No block:"] + [f"- #{n}: {why}" for n, why in sorted(refused.items())]
    parts += ["", "Record of checked pairs:", record.render(order.record)]
    return "\n".join(parts)


def _code(text: str) -> str:
    from textrules import inline_code
    return inline_code(text)


def block_text(order: Order, number: int, issue_url: str) -> str:
    """An item's block: `# Sequencer`, a link to the order's issue, and what
    it waits on, with each reason. It never gives the item's place: the
    block would then change, and the body be edited, each time an item
    ahead of it in the order merged or closed, or a new one took a place
    ahead of it."""
    ln = next(ln for ln in order.lines if ln.number == number)
    lines = ["# Sequencer", "", f"Listed in the [order]({issue_url})."]
    if ln.block:
        lines.append("")
        lines += [f"- {s}" for s in ln.block]
    return "\n".join(lines)


def marker_lines(body: str) -> list[tuple[int, str]]:
    """Each marker line of body outside code fences, with its line index."""
    return [(i, line) for (i, line), outside in zip(enumerate(body.split("\n")), unfenced(body))
            if outside and line.rstrip("\r") in (BEGIN, END)]


def markers_ok(body: str) -> bool | None:
    """True for exactly one begin line followed by one end line, None for no
    marker line, False for any other marker lines."""
    found = [line.rstrip("\r") for _, line in marker_lines(body)]
    if not found:
        return None
    return found == [BEGIN, END]


def inner(body: str) -> str | None:
    """The text between a body's markers, or None without matched ones."""
    if not markers_ok(body):
        return None
    lines = body.split("\n")
    (b, _), (e, _) = marker_lines(body)
    return "\n".join(lines[b + 1:e])


def place(body: str, text: str | None) -> str:
    """body with text between its markers: replacing what is there, or, with
    no markers, added at its end, or just before its last non-blank line
    when that line starts `prose ✓`. text None removes the block, markers included.
    Nothing outside the markers changes, so removing a block restores the
    body it was added to. Assumes markers_ok(body) is not False."""
    lines = body.split("\n")
    found = marker_lines(body)
    if found:
        (b, _), (e, _) = found
        if text is None:
            return "\n".join(lines[:b] + lines[e + 1:])
        return "\n".join(lines[:b + 1] + text.split("\n") + lines[e:])
    if text is None:
        return body
    block = [BEGIN, *text.split("\n"), END]
    if not body:
        return "\n".join(block)
    idx = max((i for i, line in enumerate(lines) if line.strip()), default=-1)
    if idx >= 0 and lines[idx].startswith("prose ✓"):
        at = idx
    else:
        at = len(lines) - 1 if lines[-1] == "" else len(lines)
    return "\n".join(lines[:at] + block + lines[at:])


def previous(text: str | None) -> Previous:
    """What a run reads back from the order's issue's text between its
    markers: each cycle's since time, the items, the items named with no
    block because their edit was refused, the statements of reads not made,
    and the record."""
    prev = Previous()
    if text is None:
        return prev
    prev.has_order = text.strip() not in ("", "# Order")
    for line in text.split("\n"):
        line = line.removesuffix("\r")
        m = _ITEM.match(line)
        if m:
            n = int(m.group(2))
            prev.items.add(n)
            c = _CYCLE.match(m.group(3) or "")
            if c and c.group(2):
                members = {n, *(int(x) for x in re.findall(r"#([0-9]+)", c.group(1)))}
                prev.cycles[frozenset(members)] = c.group(2)
            continue
        r = _REFUSED.match(line)
        if r:
            prev.refused_blocks[int(r.group(1))] = r.group(2)
        if line in (PERMISSIONS, RELATIONS):
            prev.statements.add(line)
    prev.record = record.parse(text)
    return prev


def mark_out_of_date(text: str) -> str:
    """The text with the out-of-date line just below `# Order`, once, in
    the line ending of the `# Order` line."""
    lines = text.split("\n")
    bare = [line.removesuffix("\r") for line in lines]
    if OUT_OF_DATE in bare:
        return text
    i = bare.index("# Order") if "# Order" in bare else -1
    end = "\r" if i >= 0 and lines[i].endswith("\r") else ""
    return "\n".join(lines[:i + 1] + [OUT_OF_DATE + end] + lines[i + 1:])
