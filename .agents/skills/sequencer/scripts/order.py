"""The order: edges from every rule, issues tied to pull requests, cycles,
each item's place, merge waits, reviewers' next reviews, and the record of checked
pairs a run computes. Everything here works on data already read; nothing
reads GitHub.

Standard library only.
"""

import re
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timezone
from itertools import combinations

import record
from changes import Change, cite_text, one_spaced, reach, same_repo_head
from data import Author, Comment, Issue, PullRequest, Review
from record import ChangeId, Pair, Record
from textrules import Ref, backticked_names, depends_on, inline_code, named_changes, ties

CAP = 10
WRITE = ("admin", "maintain", "write")
ASSOCIATED = ("OWNER", "MEMBER", "COLLABORATOR")
OVERRIDE = re.compile(r"#([0-9]+) first(?![A-Za-z0-9_])")
# How a cycle's members are ordered, as its mark `ordered by <how>` says.
FEWEST_BROKEN = "fewest broken rules"
NO_CITATIONS = "rules except citations, then age"
OVERRIDDEN = "override"
# The most members a cycle may have for fewest_broken to order it; a larger
# cycle is ordered by NO_CITATIONS. fewest_broken takes about a second for 20
# members, and twice as long for each further one.
SEARCH_LIMIT = 20


class Writers:
    """Who counts as a writer (spec Terms: *A writer*). permissions maps a
    login, in lower case, to its permission; by_association counts writers
    by author association instead (spec: *A token that cannot read
    permissions counts writers by association*)."""

    def __init__(self, trusted: set[str], permissions: dict[str, str], by_association: bool) -> None:
        self.trusted = {t.lower() for t in trusted}
        self.permissions = permissions
        self.by_association = by_association

    def author(self, a: Author) -> bool:
        """Whether a counts as a writer for an item or review it wrote: a
        trusted App's bot, or a person with write access."""
        if a.is_bot:
            return a.login.lower().endswith("[bot]") and a.login[:-5].lower() in self.trusted
        return self.person(a)

    def person(self, a: Author) -> bool:
        """Whether a is a person with write access; no App is."""
        if a.is_bot:
            return False
        if self.by_association:
            return a.association in ASSOCIATED
        return self.permissions.get(a.login.lower()) in WRITE


@dataclass(frozen=True)
class Edge:
    """A rule's finding that after comes after before. kind names the rule;
    detail is a requirement's title or a code edge's reason; setters are the
    items whose text or relations set it. An edge on a tied issue is moved
    onto each pull request tied to that issue: via_after or via_before then
    names the issue it came from."""

    after: int
    before: int
    kind: str
    detail: str = ""
    setters: tuple[int, ...] = ()
    via_after: int | None = None
    via_before: int | None = None


@dataclass
class Listing:
    """An entry listed as not counted, set by one of owner's links."""

    owner: int
    kind: str            # edge, link, issue, tie
    text: str            # for link, issue and tie: the description
    edge: Edge | None = None
    author: str | None = None    # set when no writer opened owner
    seq: int = 0                 # where owner's text names it, among its other links


@dataclass
class Previous:
    """What a run reads back from the order's issue, as the run found it
    when it started."""

    # members -> the minute the cycle was first listed, its `since` time
    cycles: dict[frozenset[int], str] = field(default_factory=lambda: {})
    items: set[int] = field(default_factory=lambda: set())
    refused_blocks: dict[int, str] = field(default_factory=lambda: {})   # "No block:" rows: number, reason
    statements: set[str] = field(default_factory=lambda: set())
    record: Record = field(default_factory=Record)
    has_order: bool = False


@dataclass
class ReviewConfig:
    reviewers: list[str] | None = None
    reviews_needed: int | None = None
    dry_run: list[str] | None = None


@dataclass
class Inputs:
    repository: str
    default_branch: str
    order_issue: int | None
    issues: list[Issue]
    relations_read: bool
    pulls: list[PullRequest]
    changes: list[Change]
    builds_on: dict[int, list[Ref]]
    cli_problem: str | None
    writers: Writers
    previous: Previous
    comments: list[Comment]
    reviews: ReviewConfig
    now: str | None = None          # the publish's minute, `YYYY-MM-DD HH:MM`; None for the order command
    permissions_read: bool = True
    issue_url: str = ""


# The words that open a short entry on an item's line in the order's issue,
# before the numbers of the items the entry names.
AFTER = "after"
MERGES = "merges after"
SHARES = "shares a requirement with"


@dataclass(frozen=True)
class Entry:
    """One entry of an item's line, in full. An entry about another item,
    which this item waits on or shares a requirement with, sets `waits` to
    one of AFTER, MERGES and SHARES and `number` to that other item. `block`
    says whether the item's block holds the entry; `kept`, whether the
    item's short line holds it as written."""

    text: str
    waits: str = ""
    number: int = 0
    block: bool = True
    kept: bool = False


@dataclass
class Line:
    """An item's line. Its three texts (`segments`, `block` and `short`) are read from one list
    of entries, so they cannot disagree about what the item waits on."""

    number: int  # issue or PR number
    place: int
    entries: list[Entry]
    is_pull: bool

    @property
    def segments(self) -> list[str]:
        """The line in full, as the `order` command prints it."""
        return [e.text for e in self.entries]

    @property
    def block(self) -> list[str]:
        """The entries the item's block holds."""
        return [e.text for e in self.entries if e.block]

    @property
    def short(self) -> list[str]:
        """The line as the order's issue holds it (spec: *An item's line names
        what it waits on by number*; *A line names the pull requests it shares
        a requirement with*). First come the entries marked `kept` that the
        block holds too, as written. Then, for each of AFTER, MERGES and
        SHARES that some entry has as its `waits`, comes one entry: those
        words, then the numbers of all such entries, lowest first. Last come
        the entries marked `kept` that only the line holds. No entry marked
        `kept` holds a reason, so the line gives none."""
        kept = [e for e in self.entries if e.kept]
        out = [e.text for e in kept if e.block]
        for words in (AFTER, MERGES, SHARES):
            numbers = sorted({e.number for e in self.entries if e.waits == words})
            if numbers:
                out.append(f"{words} " + ", ".join(f"#{n}" for n in numbers))
        return out + [e.text for e in kept if not e.block]


@dataclass
class Order:
    lines: list[Line]
    not_counted: list[str]
    statements: list[str]
    next_reviews: list[tuple[str, int]]
    record: Record
    revised: set[str]
    pairs: set[Pair]
    shared_names: dict[Pair, list[str]]
    # Each cycle's members in order; how they are ordered, as in its mark; the
    # minute a publish first listed it, or None before one has; and the URL of
    # the comment that picked its first member, or None without one.
    cycles: list[tuple[list[int], str, str | None, str | None]]
    edges: list[Edge]
    listings: list[Listing]
    changes: list[Change]


def opened(item: Issue | PullRequest) -> tuple[str, int]:
    return (item.created_at, item.number)


def join_and(parts: list[str]) -> str:
    if len(parts) <= 1:
        return "".join(parts)
    return ", ".join(parts[:-1]) + " and " + parts[-1]


def capped(parts: list[str], cap: bool) -> list[str]:
    """parts, at most CAP of them then `and <n> more` when cap is set."""
    if cap and len(parts) > CAP:
        return parts[:CAP] + [f"and {len(parts) - CAP} more"]
    return parts


def phrase(e: Edge, target: str | None, subject: str | None = None) -> str:
    """The reason an edge gives: `depends on it` (target None), `depends on
    #9` (target `#9`), `#43 depends on it` (subject `#43`)."""
    req = e.kind in ("modifies", "removes", "renames", "cites")
    if req:
        obj = f"its {inline_code(e.detail)}" if target is None else f"{target}'s {inline_code(e.detail)}"
    elif e.kind == "branch":
        obj = "its branch" if target is None else f"{target}'s branch"
    elif e.kind == "code":
        found = subject or "it"
        where = "" if target is None else f" after {target}"
        return f"the model step found {found}{where}: {inline_code(e.detail)}" if target or subject \
            else f"the model step found: {inline_code(e.detail)}"
    else:
        obj = "it" if target is None else target
    verb = {"depends": "depends on", "blocked": "blocked by", "builds": "builds on", "branch": "builds on",
            "code": "calls", "modifies": "modifies", "removes": "removes", "renames": "renames",
            "cites": "cites"}[e.kind]
    if subject:
        verb = ("is " + verb) if e.kind == "blocked" else verb
        return f"{subject} {verb} {obj}"
    return f"{verb} {obj}"


def edge_reason(e: Edge) -> str:
    """The phrase for an edge as the line of the item that comes after gives it."""
    target = f"#{e.via_before}" if e.via_before is not None else None
    subject = f"#{e.via_after}" if e.via_after is not None else None
    return phrase(e, target, subject)


def minute(iso: str) -> str:
    """An ISO 8601 time's UTC minute, `YYYY-MM-DD HH:MM`."""
    t = datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(timezone.utc)
    return t.strftime("%Y-%m-%d %H:%M")


def compute(inp: Inputs) -> Order:
    repo = inp.repository
    pulls = {p.number: p for p in inp.pulls}
    issues = {i.number: i for i in inp.issues if i.number != inp.order_issue and i.number not in pulls}
    items: dict[int, Issue | PullRequest] = {**issues, **pulls}
    writer = {n: inp.writers.author(it.author) for n, it in items.items()}
    login = {n: it.author.login for n, it in items.items()}
    candidates: list[Edge] = []
    listings: list[Listing] = []
    unlisted: list[int] = []

    def outside(ref: Ref, owner: int) -> str:
        return ref.text() if writer[owner] else inline_code(ref.text())

    seq: dict[Edge, int] = {}

    def listing(owner: int, kind: str, text: str, edge: Edge | None = None) -> None:
        n = seq[edge] if edge is not None and edge in seq else len(seq) + len(listings)
        listings.append(Listing(owner, kind, text, edge, None if writer[owner] else login[owner], n))

    def candidate(e: Edge) -> None:
        seq.setdefault(e, len(seq) + len(listings))
        candidates.append(e)

    # Explicit links, item by item: Depends on lines in the order the text
    # names them, then "blocked by" relations, Builds on lines and stacked
    # base branches.
    for n in sorted(items):
        it = items[n]
        for ref in depends_on(it.body, repo):
            if not ref.local:
                listing(n, "link", f"depends on {outside(ref, n)}, in another repository")
            elif ref.number != n and ref.number in items:
                candidate(Edge(n, ref.number, "depends", setters=(n,)))
        if isinstance(it, Issue) and inp.relations_read:
            seen = 0
            for b in it.blocked_by:
                if b.repository.lower() == repo.lower():
                    seen += 1
                    if b.open and b.number in items and b.number != n:
                        candidate(Edge(n, b.number, "blocked", setters=(n,)))
                elif b.visibility == "PUBLIC":
                    seen += 1
                    ref = Ref(b.repository, b.number, False)
                    listing(n, "link", f"blocked by {outside(ref, n)}, in another repository")
            if it.total_blocked_by > seen:
                unlisted.append(n)
        if isinstance(it, PullRequest):
            for ref in inp.builds_on.get(n, []):
                if not ref.local:
                    listing(n, "link", f"builds on {outside(ref, n)}, in another repository")
                elif ref.number in pulls and ref.number != n:
                    candidate(Edge(n, ref.number, "builds", setters=(n,)))
                elif ref.number in issues:
                    listing(n, "issue", f"builds on #{ref.number}, an issue")
            for q in inp.pulls:
                if q.number != n and same_repo_head(q, repo) and q.head_ref == it.base_ref:
                    candidate(Edge(n, q.number, "branch", setters=(n,)))

    # Requirements' dependencies (spec: *A change that modifies another
    # change's requirement comes after it*; *... names another change's
    # requirement ...*).
    readable = [c for c in inp.changes if c.pr is not None and not c.problem and not c.refused]
    if inp.cli_problem is None:
        titles = {c.id: [(t, one_spaced(t)) for t in sorted(c.requirements)] for c in readable}
        for d in readable:
            text = cite_text(d)
            for c in readable:
                if c.pr == d.pr or d.pr is None or c.pr is None:
                    continue
                touched = {t for _, t in d.touched}
                for kind, t in sorted(d.touched, key=lambda k: (k[1], k[0])):
                    if t in c.requirements:
                        candidate(Edge(d.pr, c.pr, kind, t, (d.pr, c.pr)))
                for t, spaced in titles[c.id]:
                    if t not in touched and spaced in text:
                        candidate(Edge(d.pr, c.pr, "cites", t, (d.pr, c.pr)))

    # The record and its code edges.
    by_id = {c.id: c for c in inp.changes}
    pair_changes = [c for c in inp.changes if c.pr is not None and c.hash and writer.get(c.pr, False)]
    pairs: set[Pair] = {frozenset((a.id, b.id)) for i, a in enumerate(pair_changes)
                        for b in pair_changes[i + 1:] if a.pr != b.pr}
    in_pairs = {c for p in pairs for c in p}
    upd = record.update(inp.previous.record, {cid: by_id[cid].hash or "" for cid in in_pairs}, pairs,
                        {cid: pr for cid in in_pairs if (pr := by_id[cid].pr) is not None})
    for (ka, kb), reason in sorted(upd.record.edges.items()):
        a, b = by_id[upd.record.legend[ka][0]], by_id[upd.record.legend[kb][0]]
        if a.pr is not None and b.pr is not None and a.pr != b.pr:
            candidate(Edge(a.pr, b.pr, "code", reason, (a.pr, b.pr)))

    counted: list[Edge] = []
    for e in candidates:
        bad = next((s for s in e.setters if not writer[s]), None)
        if bad is not None:
            listing(bad, "edge", "", e)
        else:
            counted.append(e)

    # Ties (spec: *An issue takes the place of an open pull request tied to it*).
    tied: dict[int, list[int]] = {}
    tie_kind: dict[tuple[int, int], bool] = {}
    has_tie: set[int] = set()
    closing_notes: dict[int, list[str]] = {}
    for p in sorted(pulls.values(), key=lambda p: p.number):
        targets: list[tuple[Ref, bool]] = []
        line_closes: list[Ref] = []
        for t in ties(p.body, repo):
            targets.append((t.ref, t.closing))
            if t.closing:
                line_closes.append(t.ref)
        closing = {(r.lower(), n) for r, n in p.closing_refs}
        for r, num in p.closing_refs:
            local = r.lower() == repo.lower()
            targets.append((Ref(repo if local else r, num, local), True))
        if targets:
            has_tie.add(p.number)
        seen_t: set[int] = set()
        for ref, is_closing in targets:
            if not ref.local or ref.number not in issues or ref.number in seen_t:
                continue
            seen_t.add(ref.number)
            if writer[p.number]:
                tied.setdefault(ref.number, []).append(p.number)
                tie_kind[(ref.number, p.number)] = is_closing
            else:
                listing(p.number, "tie", f"tied to #{ref.number}")
        if p.base_ref == inp.default_branch:
            notes: list[str] = []
            for ref in line_closes:
                if (ref.repository.lower(), ref.number) not in closing:
                    shown = ref.text() if ref.local or writer[p.number] else inline_code(ref.text())
                    note = f"{shown} is not among GitHub's closing references: write `Closes` before it"
                    if note not in notes:
                        notes.append(note)
            if notes:
                closing_notes[p.number] = notes

    selected = {n for e in counted for n in (e.after, e.before) if n in issues} | set(tied)
    for i in tied:
        tied[i].sort(key=lambda n: opened(pulls[n]))
    rep = {i: ps[0] for i, ps in tied.items()}

    # Move each tied issue's edges onto its pull requests.
    graph: list[Edge] = []
    for e in counted:
        afters = [(p, e.after) for p in tied[e.after]] if e.after in tied else [(e.after, None)]
        befores = [(p, e.before) for p in tied[e.before]] if e.before in tied else [(e.before, None)]
        for a, va in afters:
            for b, vb in befores:
                if a == b or (va is not None and b in tied.get(va, [])) or (vb is not None and a in tied.get(vb, [])):
                    continue
                graph.append(Edge(a, b, e.kind, e.detail, e.setters, va, vb))
    graph = sorted(set(graph), key=lambda e: (e.after, e.before, e.kind, e.detail, e.via_after or 0, e.via_before or 0))
    nodes = sorted(set(pulls) | (selected - set(tied)))

    # Cycles and places.
    after_of: dict[int, set[int]] = {n: set() for n in nodes}
    for e in graph:
        after_of[e.after].add(e.before)
    not_cited: dict[int, set[int]] = {n: set() for n in nodes}
    for e in graph:
        if e.kind != "cites":
            not_cited[e.after].add(e.before)
    age = {n: opened(items[n]) for n in nodes}

    cycles: list[tuple[list[int], str, str | None, str | None]] = []
    position: dict[int, tuple[int, int]] = {}
    places: dict[int, int] = {}
    chosen: dict[int, str] = {}
    cycle_of: dict[int, tuple[list[int], str, str | None]] = {}
    for place, members in enumerate(_by_place(nodes, after_of, age), 1):
        if len(members) > 1:
            since = inp.previous.cycles.get(frozenset(members)) or inp.now
            large = len(members) > SEARCH_LIMIT
            how, link = NO_CITATIONS if large else FEWEST_BROKEN, None
            first: list[int] = []
            if since and frozenset(members) in inp.previous.cycles:
                pick = _override(inp, members, since)
                if pick:
                    first = [pick[0]]
                    how, link = OVERRIDDEN, pick[1]
                    chosen[pick[0]] = pick[1]
            rest = [m for m in members if m not in first]
            if large:
                members = first + [m for group in _by_place(rest, not_cited, age) for m in group]
            else:
                members = first + fewest_broken(rest, after_of, not_cited)
            cycles.append((members, how, since, link))
            for m in members:
                cycle_of[m] = (members, how, since)
        for idx, m in enumerate(members):
            position[m] = (place, idx)
            places[m] = place
    for i, p in rep.items():
        places[i] = places[p]

    # Notes on the later of two pull requests: merge waits (spec: *Pull
    # requests that change the same files merge one after another*) and
    # reports of a requirement both change (spec: *Two changes to one
    # requirement are reported*). Neither moves a pull request.
    pair_notes: dict[int, list[Entry]] = {}
    # For each change, lines_name holds the changes named in its `Builds on:`
    # lines, and builds adds those reached through the named changes' own lines.
    # Changes are told apart by name, not by pull request number: a pull request
    # may hold several changes, and a change may be in several pull requests.
    owned = [(c.pr, c) for c in inp.changes if c.pr is not None and writer[c.pr]]
    lines_name = {c.name: {name for name, r in named_changes(c.files.get("proposal.md", ""), repo) if r.local}
                  for _, c in owned}
    builds = {name: reach(lines_name, name) for name in lines_name}
    unlinked: dict[frozenset[int], set[tuple[str, str]]] = {}
    for (p, c), (q, d) in combinations(owned, 2):
        if p != q and d.name not in builds[c.name] and c.name not in builds[d.name]:
            unlinked.setdefault(frozenset((p, q)), set()).update(c.targets & d.targets)
    plist = sorted(pulls.values(), key=lambda p: position[p.number])
    for j, later in enumerate(plist):
        for earlier in plist[:j]:
            common = sorted(set(later.files) & set(earlier.files))
            if common and writer[earlier.number]:
                files = join_and(capped([inline_code(f) for f in common], not writer[later.number]))
                pair_notes.setdefault(later.number, []).append(Entry(
                    f"{MERGES} #{earlier.number}: both change {files}; once #{earlier.number} merges, "
                    f"merge {inline_code(later.base_ref)} into this one", MERGES, earlier.number))
            both = unlinked.get(frozenset((later.number, earlier.number)))
            if both:
                titles = [inline_code(t) for t in sorted((t for _, t in both), key=lambda t: (t.casefold(), t))]
                pair_notes.setdefault(later.number, []).append(Entry(
                    f"this and #{earlier.number} both change the "
                    f"requirement{'s' if len(titles) > 1 else ''} {join_and(titles)}; whichever is "
                    "archived second needs a `Builds on:` line naming the other", SHARES, earlier.number))

    # Lines.
    lines: list[Line] = []
    on_line = {n for n in nodes} | set(tied)
    by_owner: dict[int, list[Listing]] = {}
    for li in sorted(listings, key=lambda li: li.seq):
        by_owner.setdefault(li.owner, []).append(li)
    for n in nodes:
        segs: list[Entry] = []
        if n in cycle_of:
            members, how, since = cycle_of[n]
            # The entry below is the cycle's mark. It lists the cycle's other
            # members lowest number first, never in the cycle's order: the
            # mark then stays as it is when two of the others swap places
            # (spec: *A cycle's mark names the other members by number*).
            others = join_and([f"#{m}" for m in sorted(members) if m != n])
            segs.append(Entry(f"in a cycle with {others}, ordered by {how}" + (f" since {since} UTC" if since else ""),
                              kept=True))
        groups: dict[int, list[str]] = {}
        early: dict[int, list[str]] = {}
        for e in graph:
            if e.after != n:
                continue
            if position[e.before] < position[n]:
                groups.setdefault(e.before, []).append(edge_reason(e))
            else:
                early.setdefault(e.before, []).append(phrase(e, f"#{e.before}", "it"))
        # These entries make the item's block as well as its line. The
        # `before` entries, then the `after` entries, then each kind of pair
        # note are listed in the order of the numbers of the items they name,
        # never of those items' places in the order. A block then changes
        # only when what its item waits on changes (spec: *A block lists its
        # entries by the numbers they name*).
        for b in sorted(early):
            reasons = early[b]
            segs.append(Entry(f"before #{b}, though " + "; ".join(_uniq(reasons))))
        for b in sorted(groups):
            segs.append(Entry(f"{AFTER} #{b}: " + "; ".join(_uniq(groups[b])), AFTER, b))
        if n in chosen:
            segs.append(Entry(f"chosen at {chosen[n]}"))
        segs += sorted(pair_notes.get(n, []), key=lambda e: (e.waits != MERGES, e.number))
        segs += [Entry(note) for note in closing_notes.get(n, [])]
        if n in pulls and n not in has_tie:
            segs.append(Entry("tied to no issue", block=False, kept=True))
        segs += _line_listings(by_owner.get(n, []), n, not writer[n])
        lines.append(Line(n, places[n], segs, n in pulls))
    for i in tied:
        p = rep[i]
        how = f"closed by #{p}" if tie_kind[(i, p)] else f"#{p} does part of it"
        lines.append(Line(i, places[i], [Entry(how, kept=True)] + _line_listings(by_owner.get(i, []), i, not writer[i]),
                          False))
    order_key = {n: (position[n][0], position[n][1], 0, n) for n in nodes}
    for i in tied:
        pp = position[rep[i]]
        order_key[i] = (pp[0], pp[1], 1, i)
    lines.sort(key=lambda ln: order_key[ln.number])

    # Listings for items the order does not hold.
    not_counted: list[str] = []
    for owner in sorted(by_owner):
        if owner in on_line:
            continue
        entries = [_list_entry(li) for li in by_owner[owner]]
        if not writer[owner] and len(entries) > CAP:
            entries = entries[:CAP] + [f"#{owner}: and {len(entries) - CAP} more"]
        not_counted += entries

    statements = _statements(inp, unlisted, upd.record, pairs, by_id, writer)
    shared = _shared_names(pairs, by_id)
    reviews = _next_reviews(inp, pulls, nodes, graph, position)
    return Order(lines, not_counted, statements, reviews, upd.record, upd.revised, pairs, shared,
                 cycles, graph, listings, inp.changes)


def _uniq(xs: list[str]) -> list[str]:
    out: list[str] = []
    for x in xs:
        if x not in out:
            out.append(x)
    return out


def _line_listings(lis: list[Listing], owner: int, cap: bool) -> list[Entry]:
    parts: list[str] = []
    for li in lis:
        if li.kind == "edge" and li.edge is not None:
            e = li.edge
            head = "" if e.after == owner else f"#{e.after} "
            text = f"{head}after #{e.before}: {phrase(e, None)}"
        else:
            text = li.text
        if li.author is not None:
            text += f", opened by {inline_code(li.author)}"
        parts.append(f"not counted: {text}")
    return [Entry(part, block=False, kept=True) for part in capped(parts, cap)]


def _list_entry(li: Listing) -> str:
    if li.kind == "edge" and li.edge is not None:
        e = li.edge
        text = f"#{e.after} after #{e.before}: {phrase(e, None)}"
    else:
        text = f"#{li.owner}: {li.text}"
    if li.author is not None:
        text += f", opened by {inline_code(li.author)}"
    return text


def _by_place(nodes: list[int], after: dict[int, set[int]], age: dict[int, tuple[str, int]]) -> list[list[int]]:
    """nodes grouped by place, in order: a cycle's members share a group,
    earliest opened first, and any other node has its own. A group can go next
    once every group it comes after is placed; of the groups that can, the one
    whose earliest member was opened first does. after maps a node to the nodes
    it comes after, and those that are not in nodes are ignored."""
    held = set(nodes)
    within = {n: after[n] & held for n in nodes}
    comps = [sorted(c, key=lambda n: age[n]) for c in _sccs(nodes, within)]
    comp_of = {n: i for i, c in enumerate(comps) for n in c}
    preds = [{comp_of[b] for n in c for b in within[n]} - {i} for i, c in enumerate(comps)]
    left = sorted(range(len(comps)), key=lambda i: age[comps[i][0]])
    done: set[int] = set()
    out: list[list[int]] = []
    while left:
        nxt = next(i for i in left if preds[i] <= done)
        left.remove(nxt)
        done.add(nxt)
        out.append(comps[nxt])
    return out


def fewest_broken(members: list[int], after: dict[int, set[int]], not_cited: dict[int, set[int]]) -> list[int]:
    """members, given earliest opened first, in the order the spec's *A cycle's
    members break the fewest rules* chooses. It compares two orders by
    the pairs they break through an edge that is not a citation; if those tie,
    by all the pairs they break; and if those tie too, by age, earliest opened
    first. after maps a member to the members its
    edges put it after, and not_cited does so without its citations.

    An order's cost is those two counts in one number. The search finds the
    least cost of ordering each set of members, smaller sets first. If a member
    goes first in a set, it breaks its pair with each other member of the set
    that an edge puts it after, whatever order the others take. So the cost is
    that of those pairs plus the least cost of the others. A set is a bit mask,
    bit i standing for members[i]."""
    n = len(members)
    # The cost of a pair broken through an edge that is not a citation. It is
    # greater than the number of pairs of members, so that one such pair costs
    # more than every pair broken through citations.
    weight = n * n

    def mask(befores: set[int]) -> int:
        return sum(1 << i for i, m in enumerate(members) if m in befores)
    rows = [(1 << i, mask(not_cited[m]), mask(after[m])) for i, m in enumerate(members)]
    least = [0] * (1 << n)
    for s in range(1, 1 << n):
        least[s] = min([least[s ^ bit] + weight * (strong & s).bit_count() + (every & s).bit_count()
                        for bit, strong, every in rows if s & bit])
    out: list[int] = []
    s = (1 << n) - 1
    while s:
        # Of the members in s, those not yet placed, the earliest opened that
        # can go next at the least cost.
        i = next(i for i, (bit, strong, every) in enumerate(rows) if s & bit and least[s] ==
                 least[s ^ bit] + weight * (strong & s).bit_count() + (every & s).bit_count())
        out.append(members[i])
        s ^= rows[i][0]
    return out


def _sccs(nodes: list[int], succ: dict[int, set[int]]) -> list[list[int]]:
    """Tarjan's strongly connected components, iteratively."""
    index: dict[int, int] = {}
    low: dict[int, int] = {}
    on: set[int] = set()
    stack: list[int] = []
    out: list[list[int]] = []
    counter = 0
    for root in nodes:
        if root in index:
            continue
        work: list[tuple[int, list[int]]] = [(root, sorted(succ[root]))]
        index[root] = low[root] = counter
        counter += 1
        stack.append(root)
        on.add(root)
        while work:
            v, rest = work[-1]
            if rest:
                w = rest.pop(0)
                if w not in index:
                    index[w] = low[w] = counter
                    counter += 1
                    stack.append(w)
                    on.add(w)
                    work.append((w, sorted(succ[w])))
                elif w in on:
                    low[v] = min(low[v], index[w])
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[v])
            if low[v] == index[v]:
                comp: list[int] = []
                while True:
                    w = stack.pop()
                    on.discard(w)
                    comp.append(w)
                    if w == v:
                        break
                out.append(sorted(comp))
    return out


def _override(inp: Inputs, members: list[int], since: str) -> tuple[int, str] | None:
    """The member named by the latest `#<n> first` comment that counts (a
    writer's own, posted in a later minute than since, naming a member), and
    the comment's link (spec: *A cycle override is read from the order's
    issue*)."""
    best: tuple[str, int, str] | None = None
    for c in inp.comments:
        m = OVERRIDE.match(c.body.lstrip())
        if not m or int(m.group(1)) not in members or not inp.writers.person(c.author):
            continue
        if minute(c.created_at) <= since:
            continue
        if best is None or c.created_at >= best[0]:
            best = (c.created_at, int(m.group(1)), c.url)
    return (best[1], best[2]) if best else None


def _statements(inp: Inputs, unlisted: list[int], rec: Record, pairs: set[Pair],
                by_id: dict[ChangeId, Change], writer: dict[int, bool]) -> list[str]:
    out: list[str] = []
    if not inp.permissions_read:
        out.append("Permissions were not read: writers are counted by author association.")
    if not inp.relations_read:
        out.append('"Blocked by" relations were not read.')
    elif unlisted:
        out.append('Items with "blocked by" relations not listed: ' + ", ".join(f"#{n}" for n in unlisted) + ".")
    cut = [p.number for p in sorted(inp.pulls, key=lambda p: p.number) if p.files_cut]
    if cut:
        out.append("Pull requests whose changed files GitHub may have cut short: " + ", ".join(f"#{n}" for n in cut) + ".")
    if not inp.changes:
        out.append("Dependencies between requirements were not checked: no open OpenSpec change.")
    elif inp.cli_problem:
        out.append(f"Dependencies between requirements were not checked: {inp.cli_problem}")
    bad = [c for c in inp.changes if c.pr is not None and (c.problem or (c.refused and not inp.cli_problem))]
    if bad:
        out.append("These changes were not checked:")
        per: dict[int, list[str]] = {}
        for c in bad:
            why = c.problem or f"the OpenSpec CLI refused it: {inline_code(c.refused or '')}"
            assert c.pr is not None
            per.setdefault(c.pr, []).append(f"- #{c.pr} {inline_code(c.name)}: {why}")
        for pr in sorted(per):
            out += _cap_lines(per[pr], pr, not writer.get(pr, False))
    out += unchecked_lines(rec, pairs, by_id)
    outsiders = [c for c in inp.changes if c.pr is not None and not writer.get(c.pr, False)]
    if outsiders:
        out.append("Build dependencies of these changes' code were not checked: no writer opened their pull requests.")
        per2: dict[int, list[str]] = {}
        for c in outsiders:
            assert c.pr is not None
            per2.setdefault(c.pr, []).append(f"- #{c.pr} {inline_code(c.name)}")
        for pr in sorted(per2):
            out += _cap_lines(per2[pr], pr, True)
    return out


def unchecked_lines(rec: Record, pairs: set[Pair], by_id: dict[ChangeId, Change]) -> list[str]:
    """What the order's issue says of the pairs no model step checked (spec:
    *The order says plainly what it did not check*): one sentence when no
    pair counts as checked, else one line per row of `unchecked:`."""
    if not pairs:
        return []
    unchecked_pairs = record.real_unchecked(rec, pairs)
    all_keys = {frozenset(k for k in (rec.key_for(c) for c in p) if k is not None) for p in pairs}
    if unchecked_pairs >= all_keys:
        return ["Build dependencies between changes' code were not checked."]
    if not unchecked_pairs:
        return []
    out = ["Build dependencies between these changes' code were not checked:"]
    per_pr = Counter(by_id[cid].pr for cid, _ in rec.legend.values())

    def name_of(k: str) -> str:
        """A change by its pull request, and by name too where that pull
        request holds another change. Otherwise `but #80` would seem to
        except every change #80 holds."""
        d = by_id[rec.legend[k][0]]
        return f"#{d.pr} {inline_code(d.name)}" if per_pr[d.pr] > 1 else f"#{d.pr}"
    for row in rec.rows:
        if not (row.covers(sorted(rec.legend)) & unchecked_pairs):
            continue
        c = by_id[rec.legend[row.key][0]]
        prs = _uniq([name_of(k) for k in row.others if k in rec.legend])
        if row.all_but:
            what = "with every other change" + (f" but {join_and(prs)}" if prs else "")
        else:
            what = f"with {join_and(prs)}"
        out.append(f"- #{c.pr} {inline_code(c.name)}: {what}")
    return out


def _cap_lines(lines: list[str], pr: int, cap: bool) -> list[str]:
    if cap and len(lines) > CAP:
        return lines[:CAP] + [f"- #{pr}: and {len(lines) - CAP} more"]
    return lines


def _shared_names(pairs: set[Pair], by_id: dict[ChangeId, Change]) -> dict[Pair, list[str]]:
    names = {cid: backticked_names(by_id[cid].files.get("tasks.md", "")) for p in pairs for cid in p}
    out: dict[Pair, list[str]] = {}
    for p in pairs:
        a, b = sorted(p)
        out[p] = sorted(names[a] & names[b])
    return out


def counting(r: Review, head: str) -> bool:
    """Whether a review counts at head (spec: *A pull request awaits a
    reviewer until they review its current head*)."""
    if r.commit != head or r.state in ("PENDING", "DISMISSED"):
        return False
    return r.state in ("APPROVED", "CHANGES_REQUESTED") or bool(r.body.strip()) or r.starts_thread


def awaited(inp: Inputs, p: PullRequest, writers: Writers) -> list[str]:
    """The reviewers p awaits."""
    if p.draft:
        return []
    author = p.author.login.lower()
    done = {r.author.login.lower() for r in p.reviews if counting(r, p.head_sha)}
    cfg = inp.reviews
    if cfg.dry_run is not None:
        return [r for r in cfg.dry_run if r.lower() != author and r.lower() not in done]
    if cfg.reviewers is not None:
        listed = [r for r in cfg.reviewers if r.lower() != author]
        if cfg.reviews_needed is not None and sum(r.lower() in done for r in listed) >= cfg.reviews_needed:
            return []
        return [r for r in listed if r.lower() not in done]
    latest: dict[str, tuple[str, bool, str]] = {}
    for ev in p.request_events:
        k = ev.reviewer.lower()
        if k not in latest or ev.at >= latest[k][0]:
            latest[k] = (ev.at, ev.removed, ev.reviewer)
    names = {k: v[2] for k, v in latest.items() if not v[1]}
    for r in p.requested:
        names.setdefault(r.lower(), r)
    team_done = any(counting(r, p.head_sha) and r.author.login.lower() != author
                    and writers.author(r.author) for r in p.reviews)
    out: list[str] = []
    for k, name in sorted(names.items()):
        if k == author:
            continue
        if name.startswith("@"):
            if not team_done:
                out.append(name)
        elif k not in done:
            out.append(name)
    return out


def _next_reviews(inp: Inputs, pulls: dict[int, PullRequest], nodes: list[int],
                  graph: list[Edge], position: dict[int, tuple[int, int]]) -> list[tuple[str, int]]:
    afters: dict[int, set[int]] = {n: set() for n in nodes}
    for e in graph:
        afters[e.before].add(e.after)

    def downstream(n: int) -> int:
        seen: set[int] = set()
        todo = list(afters[n])
        while todo:
            m = todo.pop()
            if m not in seen:
                seen.add(m)
                todo += afters[m]
        seen.discard(n)
        return len(seen)
    best: dict[str, tuple[str, int, tuple[int, int], int]] = {}
    for p in pulls.values():
        for r in awaited(inp, p, inp.writers):
            k = r.lower()
            score = (-downstream(p.number), position[p.number])
            cur = best.get(k)
            if cur is None or score < (-cur[1], cur[2]):
                best[k] = (r, -score[0], position[p.number], p.number)
    return [(v[0], v[3]) for _, v in sorted(best.items())]
