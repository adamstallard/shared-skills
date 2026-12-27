"""The record of checked pairs in the order's issue, and the edges file that
the model step (an AI that reads the code of unchecked pairs) writes.

The record (spec: *The order's issue records which pairs were checked*)
holds three lists: `legend:` (key, repository, name, hash, pull request), `code edges:`
(`X>Y <reason>`, X after Y) and `unchecked:`. A row `X: Y Z` marks X's
pairs with Y and Z unchecked; `X * -Y -Z` marks X's pairs with every listed
change but Y and Z. A ` failed <date>` mark on a row says the model step
failed on those pairs that day. Every other pair of listed changes is checked.

Standard library only.
"""

import json
import re
from dataclasses import dataclass, field
from typing import Any, cast

from textrules import one_line

DIGITS = "0123456789abcdefghijklmnopqrstuvwxyz"
_KEY = re.compile(r"[0-9a-z]{2}")
_FAILED = re.compile(r" failed (\d{4}-\d\d-\d\d)$")

ChangeId = tuple[str, str]   # (repository, name)
Pair = frozenset[ChangeId]


def key_value(key: str) -> int:
    return DIGITS.index(key[0]) * 36 + DIGITS.index(key[1])


def key_of(value: int) -> str:
    return DIGITS[value // 36] + DIGITS[value % 36]


def next_key(used: set[str]) -> str:
    """`00` in an empty legend; otherwise the key after the highest, or,
    once the highest is `zz`, the lowest free key (spec Terms: *A change's
    key*)."""
    if not used:
        return "00"
    high = max(key_value(k) for k in used)
    if high < 36 * 36 - 1:
        return key_of(high + 1)
    for v in range(36 * 36):
        if key_of(v) not in used:
            return key_of(v)
    raise ValueError("every key is in use")


@dataclass
class Row:
    """One row of `unchecked:`. all_but is False for a list `X: Y Z`, whose
    others are the keys named; True for `X * -Y -Z`, whose others are the
    keys excepted."""

    key: str
    all_but: bool
    others: tuple[str, ...]
    failed: str | None = None

    def text(self) -> str:
        if self.all_but:
            body = " ".join([f"{self.key} *", *(f"-{k}" for k in self.others)])
        else:
            body = f"{self.key}: " + " ".join(self.others)
        return body + (f" failed {self.failed}" if self.failed else "")

    def length(self) -> int:
        """The row's characters, less any ` failed <date>` mark."""
        return len(Row(self.key, self.all_but, self.others).text())

    def covers(self, keys: list[str]) -> set[frozenset[str]]:
        """The pairs of keys this row holds, among keys."""
        if self.key not in keys:
            return set()
        if self.all_but:
            return {frozenset((self.key, k)) for k in keys if k != self.key and k not in self.others}
        return {frozenset((self.key, k)) for k in self.others if k in keys and k != self.key}


@dataclass
class Record:
    legend: dict[str, tuple[ChangeId, str]] = field(default_factory=lambda: {})   # key -> (change, hash)
    edges: dict[tuple[str, str], str] = field(default_factory=lambda: {})          # (after, before) -> reason
    rows: list[Row] = field(default_factory=lambda: [])
    prs: dict[str, int] = field(default_factory=lambda: {})   # key -> its pull request, where the legend gives it

    def key_for(self, change: ChangeId) -> str | None:
        return next((k for k, (c, _) in self.legend.items() if c == change), None)

    def unchecked(self) -> set[frozenset[str]]:
        keys = sorted(self.legend)
        out: set[frozenset[str]] = set()
        for row in self.rows:
            out |= row.covers(keys)
        return out

    def all_pairs(self) -> set[frozenset[str]]:
        keys = sorted(self.legend)
        return {frozenset((a, b)) for i, a in enumerate(keys) for b in keys[i + 1:]}

    def checked(self) -> set[frozenset[str]]:
        return self.all_pairs() - self.unchecked()


def parse(text: str) -> Record:
    """The record in the text between the order's issue's markers: the
    first code fence whose first line inside is `legend:`. A line that does not
    parse is skipped. An empty record when there is none."""
    lines = [line.removesuffix("\r") for line in text.split("\n")]
    rec = Record()
    for i, line in enumerate(lines):
        m = re.fullmatch(r"(`{3,})\s*", line)
        if not m or i + 1 >= len(lines) or lines[i + 1] != "legend:":
            continue
        section = ""
        for body in lines[i + 1:]:
            if body == m.group(1):
                break
            if body in ("legend:", "code edges:", "unchecked:"):
                section = body
                continue
            _parse_line(rec, section, body)
        return rec
    return rec


def _parse_line(rec: Record, section: str, line: str) -> None:
    if section == "legend:":
        parts = line.split(" ")
        pr = re.fullmatch(r"#([0-9]+)", parts[-1])
        if pr:
            parts = parts[:-1]
        if len(parts) >= 4 and _KEY.fullmatch(parts[0]) and "/" in parts[1]:
            rec.legend[parts[0]] = ((parts[1], " ".join(parts[2:-1])), parts[-1])
            if pr:
                rec.prs[parts[0]] = int(pr.group(1))
    elif section == "code edges:":
        m = re.match(r"([0-9a-z]{2})>([0-9a-z]{2}) (.*)$", line)
        if m:
            rec.edges[(m.group(1), m.group(2))] = m.group(3)
    elif section == "unchecked:":
        failed = None
        fm = _FAILED.search(line)
        if fm:
            failed, line = fm.group(1), line[:fm.start()]
        m = re.fullmatch(r"([0-9a-z]{2}) \*((?: -[0-9a-z]{2})*)", line)
        if m:
            rec.rows.append(Row(m.group(1), True, tuple(k[1:] for k in m.group(2).split()), failed))
            return
        m = re.fullmatch(r"([0-9a-z]{2}):((?: [0-9a-z]{2})+)", line)
        if m:
            rec.rows.append(Row(m.group(1), False, tuple(m.group(2).split()), failed))


def shortest_rows(keys: list[str], unchecked: set[frozenset[str]],
                  pairs: set[frozenset[str]] | None = None) -> list[Row]:
    """`unchecked:` in its shortest form (spec: *Each change's unchecked
    pairs take the shorter of two row forms*). All-but rows come first,
    from the highest key down: a change gets one where it is shorter than
    a list of the change's partners not yet covered. Each pair left then
    goes in the list of its higher-keyed change. Rows sort by their key.

    pairs, by default every two keys, are the pairs that exist. An all-but
    row excepts only the checked ones among them, so it may also cover two
    keys that are no pair; a reader counts only pairs that exist."""
    keys = sorted(keys, key=key_value)
    all_but: dict[str, Row] = {}
    covered: set[frozenset[str]] = set()
    for k in reversed(keys):
        partners = sorted((o for o in keys if o != k and frozenset((k, o)) in unchecked
                           and frozenset((k, o)) not in covered), key=key_value)
        if not partners:
            continue
        checked = tuple(o for o in keys if o != k and frozenset((k, o)) not in unchecked
                        and (pairs is None or frozenset((k, o)) in pairs))
        row = Row(k, True, checked)
        if row.length() < Row(k, False, tuple(partners)).length():
            all_but[k] = row
            covered |= row.covers(keys)
    lists: dict[str, list[str]] = {}
    for pair in unchecked - covered:
        a, b = sorted(pair, key=key_value)
        lists.setdefault(b, []).append(a)
    rows = list(all_but.values()) + [Row(k, False, tuple(sorted(v, key=key_value))) for k, v in lists.items()]
    return sorted(rows, key=lambda r: key_value(r.key))


def render(rec: Record) -> str:
    """The record as the fenced block the order's issue holds, the fence
    longer than any backtick run inside it (spec: *The record of checked
    pairs is inert text*)."""
    lines = ["legend:"]
    for k in sorted(rec.legend, key=key_value):
        (repo, name), h = rec.legend[k]
        lines.append(f"{k} {repo} {one_line(name)} {h}" + (f" #{rec.prs[k]}" if k in rec.prs else ""))
    lines.append("code edges:")
    for (a, b) in sorted(rec.edges, key=lambda e: (key_value(e[0]), key_value(e[1]))):
        lines.append(f"{a}>{b} {one_line(rec.edges[(a, b)])}")
    lines.append("unchecked:")
    lines += [r.text() for r in rec.rows]
    longest = max((len(r) for line in lines for r in re.findall(r"`+", line)), default=0)
    fence = "`" * max(3, longest + 1)
    return "\n".join([fence, *lines, fence])


# --- the edges file ---------------------------------------------------------
#
# The model step's output, a JSON object reusing `order --json`'s change form
# ({"repository": "<owner>/<repo>", "name": "<name>"}):
#
#   {"changes": [{"repository": ..., "name": ..., "hash": ...}, ...],
#    "pairs": [[<change>, <change>], ...],
#    "code_edges": [{"after": <change>, "before": <change>, "reason": ...}, ...]}
#
# "changes" gives the hash, from the `order` run the model step read, of every
# change a pair names; "pairs" are the pairs it checked; "code_edges" what it
# found, each edge between the two changes of a pair it checked.


@dataclass
class EdgesFile:
    hashes: dict[ChangeId, str]
    pairs: list[Pair]
    edges: list[tuple[ChangeId, ChangeId, str]]


class Refused(Exception):
    """`publish` takes nothing from this edges file; the message says why."""


def _change(obj: Any, where: str, repository: str) -> ChangeId:
    if not isinstance(obj, dict):
        raise Refused(f"{where} is not a change object")
    d = cast(dict[str, Any], obj)
    repo, name = d.get("repository"), d.get("name")
    if not isinstance(name, str) or not name:
        raise Refused(f"{where} names no change")
    if not isinstance(repo, str) or not repo:
        raise Refused(f"{where} names the change {name!r} without its repository")
    if repo.lower() != repository.lower():
        raise Refused(f"{where} names {repo} {name}, in another repository than {repository}")
    return (repository, name)


def parse_edges_file(text: str, repository: str) -> EdgesFile:
    """The edges file in text, or Refused naming the first thing wrong.
    Every change it names must carry the repository `publish` runs in, the
    argument repository (spec: *publish takes an edges file only when each
    change names the repository publish runs in*). Every edge must have a
    reason (spec: *The model step orders changes whose code calls each
    other's code*) and join the two changes of a pair the file checks, and
    every change a pair names must have a hash in "changes"."""
    try:
        data = json.loads(text)
    except ValueError as e:
        raise Refused(f"it is not JSON ({e})") from None
    if not isinstance(data, dict):
        raise Refused("it is not a JSON object")
    d = cast(dict[str, Any], data)
    pairs: list[Pair] = []
    for i, p in enumerate(_list(d, "pairs")):
        if not isinstance(p, list) or len(cast(list[Any], p)) != 2:
            raise Refused(f"pair {i + 1} is not two changes")
        pl = cast(list[Any], p)
        a, b = _change(pl[0], f"pair {i + 1}", repository), _change(pl[1], f"pair {i + 1}", repository)
        if a == b:
            raise Refused(f"pair {i + 1} names {a[1]} twice")
        pairs.append(frozenset((a, b)))
    edges: list[tuple[ChangeId, ChangeId, str]] = []
    for i, e in enumerate(_list(d, "code_edges")):
        if not isinstance(e, dict):
            raise Refused(f"edge {i + 1} is not an object")
        ed = cast(dict[str, Any], e)
        a = _change(ed.get("after"), f"edge {i + 1}", repository)
        b = _change(ed.get("before"), f"edge {i + 1}", repository)
        reason = ed.get("reason")
        if not isinstance(reason, str) or not reason.strip():
            raise Refused(f"edge {i + 1}, {repository} {a[1]} after {repository} {b[1]}, has no reason")
        if frozenset((a, b)) not in pairs:
            raise Refused(f"edge {i + 1}, {a[1]} after {b[1]}, is between changes of no pair it checked")
        edges.append((a, b, reason))
    hashes: dict[ChangeId, str] = {}
    for i, c in enumerate(_list(d, "changes")):
        cid = _change(c, f"change {i + 1}", repository)
        h = cast(dict[str, Any], c).get("hash")
        if not isinstance(h, str) or not h:
            raise Refused(f"change {i + 1} ({cid[1]}) has no hash")
        hashes[cid] = h
    for i, p in enumerate(pairs):
        for c in sorted(p):
            if c not in hashes:
                raise Refused(f"pair {i + 1} names {c[1]}, which \"changes\" gives no hash")
    return EdgesFile(hashes, pairs, edges)


def _list(d: dict[str, Any], key: str) -> list[Any]:
    v = d.get(key, [])
    if not isinstance(v, list):
        raise Refused(f"\"{key}\" is not a list")
    return cast(list[Any], v)


def edges_file_text(hashes: dict[ChangeId, str], pairs: list[Pair],
                    edges: list[tuple[ChangeId, ChangeId, str]]) -> str:
    """An edges file holding pairs, the hashes of the changes they name, and
    the edges between them, compact and with sorted keys."""
    named = sorted({c for p in pairs for c in p})

    def ref(c: ChangeId) -> dict[str, str]:
        return {"repository": c[0], "name": c[1]}
    return json.dumps({
        "changes": [{**ref(c), "hash": hashes[c]} for c in named],
        "pairs": [[ref(c) for c in sorted(p)] for p in sorted(pairs, key=lambda p: sorted(p))],
        "code_edges": [{"after": ref(a), "before": ref(b), "reason": r} for a, b, r in edges],
    }, sort_keys=True, separators=(",", ":"))


def dispatch_length(text: str) -> int:
    """How many characters text takes as a workflow dispatch's input, written
    as JSON in ASCII: a quote takes two, and a character outside ASCII six or
    twelve. GitHub's documentation doesn't say whether its limit counts
    characters or bytes; in ASCII the two are equal."""
    return len(json.dumps(text))


def split_edges_file(text: str, repository: str, limit: int) -> list[str]:
    """The edges file text as one or more self-contained edges files, each
    at most limit long by dispatch_length, each holding the hashes of the
    changes its pairs name. A session's publish splits a long file this way
    before dispatching it, as a Sequencer Igor, the AI teammate that runs the
    model step, splits its own (spec: *A Sequencer Igor splits an edges file
    too long for one dispatch*). A text within limit is returned as it is,
    unparsed; past it, raises Refused for a file that does not parse, or a
    single pair too long for limit."""
    if dispatch_length(text) <= limit:
        return [text]
    f = parse_edges_file(text, repository)
    parts: list[str] = []
    chunk: list[Pair] = []

    def build(ps: list[Pair]) -> str:
        names = {c for p in ps for c in p}
        return edges_file_text({c: f.hashes[c] for c in names}, ps,
                               [e for e in f.edges if frozenset((e[0], e[1])) in ps])
    for p in f.pairs:
        if chunk and dispatch_length(build(chunk + [p])) > limit:
            parts.append(build(chunk))
            chunk = []
        chunk.append(p)
        if dispatch_length(build(chunk)) > limit:
            raise Refused(f"the pair {' and '.join(sorted(c[1] for c in p))} alone passes the {limit} "
                          "characters one workflow dispatch can carry")
    # A file with no pairs still gives one part: without a part, publish would
    # start no run, and the order would not be recomputed.
    parts.append(build(chunk))
    return parts


# --- a run's record -----------------------------------------------------------


@dataclass
class Update:
    """A run's record, and the keys of the changes new or revised in it."""

    record: Record
    revised: set[str]


def update(prev: Record, current: dict[ChangeId, str], pairs: set[Pair],
           prs: dict[ChangeId, int] | None = None) -> Update:
    """The record a run computes (spec: *A checked pair is kept while both
    its changes are unchanged*). current maps each change in a pair to its
    hash, and the legend holds only those, so a change left out loses its
    key and code edges. A new change gets a new key, and a revised one its
    new hash, its code edges dropped. Every pair holding a new or revised
    change is unchecked, and so is every pair whose changes the previous
    legend gave one pull request: pairs never joins two changes of one pull
    request, so such a pair has split since (spec: *A pair split from one
    pull request is unchecked*). prs gives each change's pull request, for
    the legend. Rows are in their shortest form. A row keeps its ` failed`
    mark only when it is written exactly as before and covers no new or
    revised change."""
    rec = Record()
    revised: set[str] = set()
    used = set(prev.legend)
    for change in sorted(current):
        key = prev.key_for(change)
        if key is None:
            key = next_key(used)
            used.add(key)
            revised.add(key)
        elif prev.legend[key][1] != current[change]:
            revised.add(key)
        rec.legend[key] = (change, current[change])
        if prs and change in prs:
            rec.prs[key] = prs[change]
    keep = set(rec.legend) - revised
    rec.edges = {e: r for e, r in prev.edges.items() if e[0] in keep and e[1] in keep}
    old_unchecked = prev.unchecked()
    key_pairs = _key_pairs(rec, pairs)
    # The last run saw these two changes in one pull request, so it did not
    # treat them as a pair, and no model step checked them.
    was_one_pr = {p for p in key_pairs if len({prev.prs.get(k) for k in p} - {None}) == 1
                  and all(k in prev.prs for k in p)}
    unchecked = {p for p in key_pairs if p & revised or p in old_unchecked or p in was_one_pr}
    _set_rows(rec, unchecked, key_pairs, prev.rows, revised)
    return Update(rec, revised)


def _key_pairs(rec: Record, pairs: set[Pair]) -> set[frozenset[str]]:
    out: set[frozenset[str]] = set()
    for p in pairs:
        keys = [rec.key_for(c) for c in p]
        if None not in keys:
            out.add(frozenset(k for k in keys if k is not None))
    return out


def _set_rows(rec: Record, unchecked: set[frozenset[str]], key_pairs: set[frozenset[str]],
              old_rows: list[Row], revised: set[str]) -> None:
    keys = sorted(rec.legend)
    marks = {Row(r.key, r.all_but, r.others).text(): r.failed for r in old_rows if r.failed}
    rows = shortest_rows(keys, unchecked, key_pairs)
    for r in rows:
        mark = marks.get(r.text())
        if mark and not any(p & revised for p in r.covers(keys) if p in key_pairs):
            r.failed = mark
    rec.rows = rows


def real_unchecked(rec: Record, pairs: set[Pair]) -> set[frozenset[str]]:
    """The pairs, as keys, that exist and some row covers."""
    return rec.unchecked() & _key_pairs(rec, pairs)


def take(rec: Record, f: EdgesFile, pairs: set[Pair], asked: set[Pair] | None = None) -> int:
    """Record as checked each pair of f that is in pairs (and in asked, where
    given) and whose two hashes match the legend; its code edges become f's.
    Then rewrite the `unchecked:` rows for pairs. Returns the number of
    pairs taken. A row whose text the rewrite leaves unchanged keeps its
    ` failed` mark."""
    key_pairs = _key_pairs(rec, pairs)
    unchecked = rec.unchecked() & key_pairs
    taken = 0
    for p in f.pairs:
        if p not in pairs or (asked is not None and p not in asked):
            continue
        a, b = sorted(p)
        ka, kb = rec.key_for(a), rec.key_for(b)
        if ka is None or kb is None or rec.legend[ka][1] != f.hashes[a] or rec.legend[kb][1] != f.hashes[b]:
            continue
        taken += 1
        unchecked.discard(frozenset((ka, kb)))
        for e in [(ka, kb), (kb, ka)]:
            rec.edges.pop(e, None)
        for x, y, reason in f.edges:
            if frozenset((x, y)) == p:
                kx, ky = rec.key_for(x), rec.key_for(y)
                if kx is not None and ky is not None:
                    rec.edges[(kx, ky)] = reason
    _set_rows(rec, unchecked, key_pairs, rec.rows, set())
    return taken


def excluded_pairs(rec: Record, today: str) -> set[frozenset[str]]:
    """The pairs of legend keys that the model step leaves out of its call:
    each is covered by some row, and every row covering it carries a
    ` failed <date>` mark with today's date (spec requirement: *With an API
    key, a pair whose call failed waits for a revision or the next day*). A
    revision frees a pair because the next publish drops its rows' marks."""
    keys = sorted(rec.legend)
    failed: set[frozenset[str]] = set()
    other: set[frozenset[str]] = set()
    for r in rec.rows:
        (failed if r.failed == today else other).update(r.covers(keys))
    return failed - other


def mark_failed(rec: Record, called: set[frozenset[str]], today: str) -> None:
    """Mark with today's date each row covering a pair the failed call
    covered, replacing any earlier mark."""
    keys = sorted(rec.legend)
    for r in rec.rows:
        if r.covers(keys) & called:
            r.failed = today
