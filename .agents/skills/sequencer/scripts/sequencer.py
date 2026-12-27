#!/usr/bin/env python3
"""The sequencer: compute the order of a repository's open work, and publish
it in the order's issue and in a block in each ordered item's body.

    sequencer.py order [--json] [--reviewers <login>,...]
    sequencer.py publish [--code-edges <file>] [--model none|api|igor]
    sequencer.py setup-ci [--model-step none|api-key|igor] [--trust-app <slug>]... [--force]

--model api runs the model step in one Claude API call, with the key in
ANTHROPIC_API_KEY; setup-ci's api-key writes a workflow that runs it so.
--model igor labels the order's issue `sequencer: check code` while a pair
is unchecked, for a Sequencer Igor: an AI teammate from adamstallard/igor
that watches for the label and runs the model step.

Run it in a clone of the repository, with gh signed in. It never merges,
approves, closes or reopens anything. Standard library only.
"""

import argparse
import json
import os
import re
import sys
import time
import uuid
from dataclasses import dataclass, field, replace
from datetime import datetime, timezone
from typing import Any, Callable, cast

# `python3 -I` leaves the script's own directory off sys.path.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
# Run as a script, this module is __main__, and setup_ci's
# `from sequencer import ...` would load a second copy with its own Refused
# class, which main would not catch.
sys.modules.setdefault("sequencer", sys.modules[__name__])

import record
import render
from changes import CHANGES, Change, Cli, OpenSpec, Trees, discover, read_requirements
from data import EditRefused, Issue, ReadRefused, Repo
from order import Inputs, Order, Previous, ReviewConfig, WRITE, Writers, compute
from textrules import inline_code

WORKFLOW = ".github/workflows/sequencer.yml"
WORKFLOW_FILE = "sequencer.yml"
CONFIG = ".github/sequencer.json"
LABEL = "sequencer"
CHECK_LABEL = "sequencer: check code"
# The most characters an edges file may take in a dispatch, as
# record.dispatch_length counts them. GitHub accepts 65,535 for all the
# inputs together; the rest is room for the request id and the inputs' names.
DISPATCH_LIMIT = 65000
EXIT_REFUSED = 1
# The reason an item whose body ends inside a code fence gets no block: the
# block would sit inside the fence, no run would read it as a block, and
# each run would add another.
OPEN_FENCE = "its body ends inside a code fence"


class Refused(Exception):
    """The command stops, publishing nothing; the message says why."""


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def sleep(seconds: float) -> None:
    time.sleep(seconds)


def workflow_run() -> bool:
    """Whether this run is the sequencer workflow's own, which reads with its
    own token and applies none of the fallbacks the order's issue's
    statements name (spec: *The workflow, and
    callers without it, read with their own token*)."""
    return os.environ.get("SEQUENCER_WORKFLOW_RUN") == "1"


# --- the default branch's settings ------------------------------------------


def top_env(text: str) -> dict[str, str]:
    """The top-level `env:` entries of a workflow file, values unquoted."""
    out: dict[str, str] = {}
    inside = False
    for line in text.splitlines():
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        if not line[0].isspace():
            inside = line.rstrip() == "env:"
            continue
        if inside:
            m = re.match(r"\s+([A-Za-z_][A-Za-z0-9_]*):\s*(.*?)\s*$", line)
            if m:
                value = re.sub(r"\s+#.*$", "", m.group(2)) if not m.group(2)[:1] in "'\"" else m.group(2)
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "'\"":
                    value = value[1:-1]
                out[m.group(1)] = value
    return out


@dataclass
class Settings:
    workflow: bool
    pinned: int | None
    trusted: set[str]
    reviews: ReviewConfig
    model: str | None


def read_settings(repo: Repo) -> Settings:
    """The workflow's pinned issue, trusted Apps and SEQUENCER_MODEL, and the
    reviewers, all from the default branch (spec: *The trusted Apps are read from the
    default branch's workflow*)."""
    wf = repo.default_file(WORKFLOW)
    env = top_env(wf) if wf is not None else {}
    pinned = int(env["SEQUENCER_ORDER_ISSUE"]) if env.get("SEQUENCER_ORDER_ISSUE", "").isdigit() else None
    trusted: set[str] = set(env.get("SEQUENCER_TRUSTED_APPS", "").split()) if wf is not None else set()
    return Settings(wf is not None, pinned, trusted, review_config(repo.default_file(CONFIG)),
                    env.get("SEQUENCER_MODEL"))


def review_config(text: str | None) -> ReviewConfig:
    """`.github/sequencer.json`'s reviewers and reviews_needed, or Refused
    naming the field (spec: *A configured number of reviews ends every
    listed reviewer's wait*)."""
    if text is None:
        return ReviewConfig()
    try:
        data = json.loads(text)
    except ValueError as e:
        raise Refused(f"{CONFIG} is not JSON: {e}") from None
    if not isinstance(data, dict):
        raise Refused(f"{CONFIG} is not a JSON object")
    d = cast(dict[str, Any], data)
    reviewers = d.get("reviewers")
    if reviewers is not None and (not isinstance(reviewers, list)
                                  or not all(isinstance(r, str) and r for r in cast(list[Any], reviewers))):
        raise Refused(f"{CONFIG}: `reviewers` is not a list of logins")
    listed = cast(list[str] | None, reviewers)
    needed = d.get("reviews_needed")
    if needed is not None:
        if isinstance(needed, bool) or not isinstance(needed, int):
            raise Refused(f"{CONFIG}: `reviews_needed` is not a number")
        if listed is None:
            raise Refused(f"{CONFIG}: `reviews_needed` is set without a `reviewers` list")
        if needed < 1 or needed > len(listed):
            raise Refused(f"{CONFIG}: `reviews_needed` is {needed}, outside 1 to {len(listed)}, "
                          "the length of the `reviewers` list")
    return ReviewConfig(listed, needed)


# --- gathering ----------------------------------------------------------------


@dataclass
class Context:
    repo: Repo
    settings: Settings
    issue: Issue | None              # the order's issue, when one is used
    ignored: list[int]               # other issues labelled `sequencer`, where the workflow pins one
    inputs: Inputs
    notes: list[str] = field(default_factory=lambda: [])


def order_issue(repo: Repo, settings: Settings, issues: list[Issue],
                writers: Callable[[Issue], bool], strict: bool) -> tuple[Issue | None, list[int]]:
    """The order's issue and the labelled issues ignored beside it (spec:
    *The workflow pins the order's issue*; *The whole order lives in one
    issue's body*). Where the spec stops a publish (no pinned issue, two
    labelled, or one a non-writer opened), strict, for publish, raises
    Refused; otherwise the order's issue is None."""
    labelled = sorted((i for i in issues if LABEL in i.labels), key=lambda i: i.number)
    if settings.workflow:
        pin = repo.issue(settings.pinned) if settings.pinned is not None else None
        if pin is None or not pin.open or LABEL not in pin.labels:
            what = (f"the workflow pins #{settings.pinned}, which is not an open issue labelled `{LABEL}`"
                    if settings.pinned is not None else f"the workflow pins no order's issue ({WORKFLOW} "
                    "has no SEQUENCER_ORDER_ISSUE entry)")
            if strict:
                raise Refused(f"{what}; run `setup-ci --force`")
            return None, []
        return pin, [i.number for i in labelled if i.number != pin.number]
    if len(labelled) > 1:
        if strict:
            raise Refused("two or more open issues are labelled `sequencer`: "
                          + ", ".join(f"#{i.number}" for i in labelled))
        return None, []
    if labelled and not writers(labelled[0]):
        if strict:
            i = labelled[0]
            raise Refused(f"the order's issue #{i.number} was opened by {i.author.login}, who is not a writer")
        return None, []
    return (labelled[0] if labelled else None), []


def gather(repo: Repo, cli: OpenSpec, *, strict: bool, now: str | None,
           dry_reviewers: list[str] | None = None) -> Context:
    settings = read_settings(repo)
    repository = repo.repository()
    issues = repo.open_issues()
    pulls = repo.open_pulls()
    applies_statements = settings.workflow and not workflow_run()

    # The order's issue's statements of reads not made decide the fallbacks
    # (counting writers by association, skipping "blocked by" relations)
    # only where the workflow pins it and this run is not the workflow's, so
    # the issue is read first there.
    pinned_issue: Issue | None = None
    ignored: list[int] = []
    if settings.workflow:
        pinned_issue, ignored = order_issue(repo, settings, issues, lambda _: True, strict)
    prev_text = render.inner(pinned_issue.body) if pinned_issue else None
    told: set[str] = render.previous(prev_text).statements if applies_statements else set()

    logins: set[str] = set()
    for it in [*issues, *pulls]:
        logins.add(it.author.login)
    for p in pulls:
        logins |= {r.author.login for r in p.reviews}
    by_assoc = render.PERMISSIONS in told
    perms: dict[str, str] = {}
    if not by_assoc:
        for login in sorted(logins):
            if login.endswith("[bot]"):
                continue
            perm = repo.permission(login)
            if perm is None:
                by_assoc = True
                break
            perms[login.lower()] = perm
    writers = Writers(settings.trusted, perms, by_assoc)

    issue = pinned_issue
    if not settings.workflow:
        issue, ignored = order_issue(repo, settings, issues, lambda i: writers.author(i.author), strict)
        prev_text = render.inner(issue.body) if issue else None
    comments = repo.comments(issue.number) if issue else []
    if by_assoc is False and issue is not None:
        extra = {c.author.login for c in comments if not c.author.is_bot} - {k for k in perms}
        for login in sorted(extra):
            if login.lower() in perms:
                continue
            perm = repo.permission(login)
            if perm is None:
                by_assoc = True
                writers = Writers(settings.trusted, perms, True)
                break
            perms[login.lower()] = perm

    relations_read = render.RELATIONS not in told
    if relations_read:
        rel = repo.blocked_by([i.number for i in issues])
        if rel is None:
            relations_read = False
        else:
            for i in issues:
                i.blocked_by, i.total_blocked_by = rel.get(i.number, ([], 0))

    trees = Trees(repo)
    found = discover(repo, trees, repo.default_sha(), pulls,
                     lambda p: writers.author(p.author))
    problem = cli.problem() if found.changes else None
    if problem is None and any(c.pr is not None and not c.problem for c in found.changes):
        default_tree = trees.tree(repo.default_sha())
        specs = {e.path: trees.text(e.sha) for e in default_tree
                 if e.path.startswith("openspec/specs/") and e.mode in ("100644", "100755")}
        settings_files = {e.path[len("openspec/"):]: trees.text(e.sha) for e in default_tree
                          if (e.path == "openspec/config.yaml" or e.path.startswith("openspec/schemas/"))
                          and e.mode in ("100644", "100755")}
        read_requirements(cli, found.changes, specs, settings_files)

    reviews = replace(settings.reviews, dry_run=dry_reviewers) if dry_reviewers is not None else settings.reviews
    prev = render.previous(prev_text)
    inputs = Inputs(repository, repo.default_branch(), issue.number if issue else None, issues,
                    relations_read, pulls, found.changes, found.builds_on, problem, writers, prev,
                    comments, reviews, now, permissions_read=not by_assoc,
                    issue_url=f"https://github.com/{repository}/issues/{issue.number}" if issue else "")
    return Context(repo, settings, issue, ignored, inputs)


# --- order ----------------------------------------------------------------------


def change_ref(c: Change) -> dict[str, Any]:
    return {"repository": c.repository, "name": c.name}


def order_json(ctx: Context, order: Order, text: str) -> dict[str, Any]:
    """`order --json`: each item by repository and number (spec: *order
    --json names an item by repository and number*), its place, edges and
    lines; each change's hash or why it has none, and its files where a
    writer opened its pull request; the pairs and the names both changes'
    tasks hold; and the order's issue's text."""
    repo = ctx.inputs.repository
    writer = {p.number: ctx.inputs.writers.author(p.author) for p in ctx.inputs.pulls}

    def item(n: int) -> dict[str, Any]:
        return {"repository": repo, "number": n}
    items: list[dict[str, Any]] = []
    for ln in order.lines:
        items.append({**item(ln.number), "kind": "pull_request" if ln.is_pull else "issue",
                      "place": ln.place, "line": ln.segments,
                      "after": [{**item(e.before), "reason": e.kind, "detail": e.detail}
                                for e in order.edges if e.after == ln.number]})
    changes: list[dict[str, Any]] = []
    for c in order.changes:
        d: dict[str, Any] = {**change_ref(c), "hash": c.hash,
                             "pull_request": item(c.pr) if c.pr is not None else None}
        if c.problem:
            d["not_checked"] = c.problem
        elif c.refused:
            d["not_checked"] = f"the OpenSpec CLI refused it: {c.refused}"
        if c.pr is not None and writer.get(c.pr) and not c.problem:
            d["files"] = c.files
        changes.append(d)
    unchecked = record.real_unchecked(order.record, order.pairs)
    pairs: list[dict[str, Any]] = []
    for p in sorted(order.pairs, key=lambda p: sorted(p)):
        keys = frozenset(k for k in (order.record.key_for(c) for c in p) if k is not None)
        pairs.append({"changes": [{"repository": c[0], "name": c[1]} for c in sorted(p)],
                      "checked": keys not in unchecked, "shared_names": order.shared_names.get(p, [])})
    return {"repository": repo, "order_issue": item(ctx.inputs.order_issue) if ctx.inputs.order_issue else None,
            "items": items,
            "cycles": [{"members": [item(m) for m in ms], "ordered_by": how, "since": since}
                       for ms, how, since, _ in order.cycles],
            "changes": changes, "pairs": pairs,
            "next_reviews": [{"reviewer": r, **item(n)} for r, n in order.next_reviews],
            "text": text}


def order_text_extra(ctx: Context, order: Order) -> str:
    """What `order` prints after the order's issue's text, for the model
    step: each open change's hash, the names both changes of each pair hold
    in their tasks, and the files of each change a writer's pull request
    holds."""
    writer = {p.number: ctx.inputs.writers.author(p.author) for p in ctx.inputs.pulls}
    out = ["", "## Changes", ""]
    for c in order.changes:
        where = f"#{c.pr}" if c.pr is not None else "default branch"
        out.append(f"- {c.repository} {c.name} ({where}): " + (c.hash or f"no hash: {c.problem}"))
    if order.pairs:
        out += ["", "## Names both changes' tasks hold", ""]
        for p in sorted(order.pairs, key=lambda p: sorted(p)):
            a, b = sorted(p)
            names = ", ".join(inline_code(n) for n in order.shared_names.get(p, [])) or "none"
            out.append(f"- {a[1]} and {b[1]}: {names}")
    for c in order.changes:
        if c.pr is None or not writer.get(c.pr) or c.problem:
            continue
        for path, text in sorted(c.files.items()):
            fence = "`" * max(3, 1 + max((len(r) for r in re.findall(r"`+", text)), default=0))
            out += ["", f"### {c.repository} {c.name}: {path}", "", fence, text, fence]
    return "\n".join(out)


def cmd_order(repo: Repo, cli: OpenSpec, as_json: bool, reviewers: list[str] | None) -> int:
    ctx = gather(repo, cli, strict=False, now=None, dry_reviewers=reviewers)
    order = compute(ctx.inputs)
    text = render.issue_text(order, ignored_lines(ctx.ignored), {}, full=True)
    if as_json:
        print(json.dumps(order_json(ctx, order, text), indent=2, sort_keys=True))
    else:
        print(text + order_text_extra(ctx, order))
    return 0


def ignored_lines(ignored: list[int]) -> list[str]:
    if not ignored:
        return []
    return [f"Issues labelled `{LABEL}` and ignored: " + ", ".join(f"#{n}" for n in ignored) + "."]


# --- publish ------------------------------------------------------------------


@dataclass
class ModelStep:
    """How publish runs the model step: mode, as --model gives it; edges, an
    edges file's text from --code-edges."""

    mode: str = "none"
    edges: str | None = None


def take_file(rec: record.Record, text: str, repository: str, pairs: set[record.Pair]) -> str | None:
    """Take an edges file into rec; the statement saying why it was refused,
    or None."""
    try:
        f = record.parse_edges_file(text, repository)
    except record.Refused as e:
        return f"The edges file was refused, and none of its pairs counts as checked: {inline_code(str(e))}."
    record.take(rec, f, pairs)
    return None


def blocks_and_refused(ctx: Context, order: Order, bodies: dict[int, str]) -> tuple[dict[int, str], dict[int, str]]:
    """Each ordered item's block, and the items known before any edit to have
    no block, each with why: its body, as bodies holds it, has unmatched
    markers or ends inside a code fence, or the order's issue named it under `No block:` at
    the last run, unless that was for a refused edit and its body now holds
    the block."""
    blocks = {ln.number: render.block_text(order, ln.number, ctx.inputs.issue_url) for ln in order.lines}
    refused: dict[int, str] = {}
    for n, b in bodies.items():
        if n in blocks and render.markers_ok(b) is False:
            refused[n] = "its markers are unmatched"
        elif n in blocks and not render.markers_ok(render.place(b, blocks[n])):
            refused[n] = OPEN_FENCE
        elif n in blocks and n in ctx.inputs.previous.refused_blocks:
            why = ctx.inputs.previous.refused_blocks[n]
            if why != "the edit was refused" or render.place(b, blocks[n]) != b:
                refused[n] = why
    return blocks, refused


def publish(repo: Repo, cli: OpenSpec, step: ModelStep, out: Callable[[str], None]) -> int:
    settings = read_settings(repo)
    viewer = repo.viewer()
    if settings.workflow and not workflow_run():
        return dispatch(repo, step.edges, out)
    now_dt = utc_now()
    now = now_dt.strftime("%Y-%m-%d %H:%M")
    ctx = gather(repo, cli, strict=True, now=now)
    if viewer is not None and viewer.is_bot and not settings.workflow:
        slug = viewer.login[:-5] if viewer.login.endswith("[bot]") else viewer.login
        out(f"{inline_code(slug)} is not trusted, since the trusted Apps are listed only in {WORKFLOW}: the "
            "issues and pull requests it opens set no edges or ties, and it cannot create the order's issue. "
            "A person with write access should run `setup-ci`.")
    issue = ctx.issue
    if issue is None:
        # gather reads permissions only for the items' authors, which may not include the viewer.
        if viewer is None or viewer.is_bot or not (ctx.inputs.writers.person(viewer)
                                                   or repo.permission(viewer.login) in WRITE):
            raise Refused("there is no order's issue, and a writer must open it: run this as a person with "
                          "write access, or have one run `setup-ci`")
        number = repo.create_issue("Sequencer order", f"{render.BEGIN}\n# Order\n{render.END}\n", [LABEL])
        out(f"Opened the order's issue #{number}.")
        issue = Issue(number, "Sequencer order", repo.body(number), viewer, now_dt.isoformat(), [LABEL])
        ctx.issue = issue
        ctx.inputs.order_issue = number
        ctx.inputs.issue_url = f"https://github.com/{ctx.inputs.repository}/issues/{number}"
    if render.markers_ok(issue.body) is False:
        raise Refused(f"the order's issue #{issue.number}'s markers do not match: it needs exactly one "
                      f"`{render.BEGIN}` line followed by one `{render.END}` line")

    order = compute(ctx.inputs)
    rec = order.record
    extra = ignored_lines(ctx.ignored)
    changed = False
    if step.edges is not None:
        note = take_file(rec, step.edges, ctx.inputs.repository, order.pairs)
        if note:
            extra.append(note)
            out(note)
        changed = True
    bodies = {i.number: i.body for i in ctx.inputs.issues} | {p.number: p.body for p in ctx.inputs.pulls}
    # Some items are known to have no block before any edit, from their
    # bodies and from the last order. Their `No block:` rows are part of the
    # text whose length decides, before any model is called, whether the
    # order's issue is full.
    text0 = render.issue_text(order, extra, blocks_and_refused(ctx, order, bodies)[1])
    full0 = len(render.place(repo.body(issue.number), render.mark_out_of_date(text0))) > render.LIMIT
    if step.mode == "api" and not full0:
        import model_api
        note = model_api.run(rec, ctx.inputs, order, now_dt.strftime("%Y-%m-%d"))
        if note:
            extra.append(note)
        changed = True
    if changed:
        order = compute(replace(ctx.inputs, previous=replace(ctx.inputs.previous, record=rec)))

    blocks, refused = blocks_and_refused(ctx, order, bodies)
    text = render.issue_text(order, extra, refused)

    body = repo.body(issue.number)
    if render.markers_ok(body) is False:
        raise Refused(f"the order's issue #{issue.number}'s markers do not match")
    if len(render.place(body, render.mark_out_of_date(text))) > render.LIMIT:
        return publish_full(repo, issue, body, out)
    new = render.place(body, text)
    if not render.markers_ok(new):
        # The new body's markers would be fenced: the next run would read no
        # order and add another block.
        raise Refused(f"the order's issue #{issue.number}'s body ends inside a code fence, so no body was "
                      "edited: close the code fence")
    if new != body:
        try:
            repo.edit_body(issue.number, new)
        except EditRefused as e:
            raise Refused(f"the order's issue #{issue.number} could not be edited ({e}), so no body was edited")
        out(f"Edited the order's issue #{issue.number}.")
    if step.mode == "igor":
        want = bool(record.real_unchecked(order.record, order.pairs))
        set_label(repo, issue, want, out)

    edits_refused: dict[int, str] = {n: w for n, w in refused.items() if w in ("its markers are unmatched", OPEN_FENCE)}
    for ln in order.lines:
        n = ln.number
        if n in edits_refused:
            continue
        try:
            b = repo.body(n)
        except ReadRefused:
            edits_refused[n] = "its body could not be read"
            continue
        if render.markers_ok(b) is False:
            edits_refused[n] = "its markers are unmatched"
            continue
        nb = render.place(b, blocks[n])
        if not render.markers_ok(nb):
            edits_refused[n] = OPEN_FENCE
            continue
        if nb != b:
            try:
                repo.edit_body(n, nb)
                out(f"Edited #{n}'s block.")
            except EditRefused:
                edits_refused[n] = "the edit was refused"
    labelled = {i.number for i in ctx.inputs.issues if LABEL in i.labels}
    leaving = (ctx.inputs.previous.items | {n for n, b in bodies.items() if render.markers_ok(b)}) \
        - {ln.number for ln in order.lines} - {issue.number} - labelled
    for n in sorted(leaving):
        try:
            b = repo.body(n)
        except ReadRefused:
            continue
        if render.markers_ok(b):
            nb = render.place(b, None)
            try:
                repo.edit_body(n, nb)
                out(f"Removed #{n}'s block.")
            except EditRefused as e:
                out(f"Could not remove #{n}'s block: {e}")
    if edits_refused != refused:
        text2 = render.issue_text(order, extra, edits_refused)
        body = repo.body(issue.number)
        new = body if render.markers_ok(body) is False else render.place(body, text2)
        if render.markers_ok(body) is False:
            out("Could not name the items with no block in the order's issue: its markers do not match.")
        elif len(render.place(body, render.mark_out_of_date(text2))) > render.LIMIT:
            # Not publish_full: item blocks were edited already, so the order
            # just written stays, not marked out of date.
            out(f"Could not name the items with no block in the order's issue: it would pass GitHub's "
                f"{render.LIMIT} characters.")
        elif not render.markers_ok(new):
            out("Could not name the items with no block in the order's issue: its body ends inside a code fence.")
        elif new != body:
            try:
                repo.edit_body(issue.number, new)
            except EditRefused as e:
                out(f"Could not name the items with no block in the order's issue: {e}")
    for n, why in sorted(edits_refused.items()):
        out(f"#{n} has no block: {why}.")
    return 0


def set_label(repo: Repo, issue: Issue, want: bool, out: Callable[[str], None]) -> None:
    have = CHECK_LABEL in issue.labels
    if want and not have:
        repo.add_label(issue.number, CHECK_LABEL)
        out(f"Labelled #{issue.number} `{CHECK_LABEL}`.")
    elif have and not want:
        repo.remove_label(issue.number, CHECK_LABEL)
        out(f"Removed `{CHECK_LABEL}` from #{issue.number}.")


def publish_full(repo: Repo, issue: Issue, body: str, out: Callable[[str], None]) -> int:
    """A full order's issue: keep the last order, marked out of date, or
    leave an issue with no order as it is; edit no item, call no model, and
    remove `sequencer: check code` (spec: *A full order's issue keeps the
    last order, marked out of date*)."""
    text = render.inner(body)
    if text is not None and render.previous(text).has_order:
        new = render.place(body, render.mark_out_of_date(text))
        if new != body:
            try:
                repo.edit_body(issue.number, new)
            except EditRefused as e:
                out(f"The order's issue #{issue.number} could not be edited: {e}")
    set_label(repo, issue, False, out)
    out(f"The order's issue #{issue.number} is full: the order would pass GitHub's {render.LIMIT} characters, "
        "so no item's block was edited.")
    return 0


# --- dispatching the workflow ----------------------------------------------------


def dispatch(repo: Repo, edges: str | None, out: Callable[[str], None],
             attempts: int = 5, polls: int = 360, interval: float = 10.0) -> int:
    """Dispatch the workflow instead of editing, as publish does when it is
    called outside the workflow and the default branch holds the workflow
    (spec: *Where the workflow exists, a session's publish
    dispatches it*): each part of a long edges file in turn, waiting for
    each part's run. A part whose run was cancelled is sent again, up to
    attempts times in all. The first run that ends in neither success nor a
    cancellation raises Refused, and no later part is sent."""
    try:
        parts = record.split_edges_file(edges, repo.repository(), DISPATCH_LIMIT) if edges else [""]
    except record.Refused as e:
        raise Refused(f"the edges file was refused: {e}") from None
    for i, part in enumerate(parts, 1):
        for attempt in range(attempts):
            request = uuid.uuid4().hex
            inputs = {"request": request, **({"edges": part} if part else {})}
            try:
                repo.dispatch(WORKFLOW_FILE, inputs)
            except (EditRefused, ReadRefused) as e:
                if i > 1 or attempt > 0:
                    raise Refused(f"GitHub refused the workflow dispatch of part {i} of {len(parts)} ({e}); "
                                  "the runs dispatched before it may have edited the order") from None
                raise Refused(f"GitHub refused the workflow dispatch ({e}), so nothing was edited") from None
            run = None
            for _ in range(polls):
                sleep(interval)
                run = next((r for r in repo.runs(WORKFLOW_FILE) if request in r.title), None)
                if run is not None and run.status == "completed":
                    break
            if run is None or run.status != "completed":
                raise Refused(f"the dispatched run for part {i} of {len(parts)} did not finish in time")
            if run.conclusion == "success":
                out(f"The workflow run {run.id} published part {i} of {len(parts)}.")
                break
            if run.conclusion != "cancelled":
                raise Refused(f"the workflow run for part {i} of {len(parts)} ended in {run.conclusion}, so publish "
                              "stopped there; the run may have edited some bodies: "
                              f"https://github.com/{repo.repository()}/actions/runs/{run.id}")
            out(f"GitHub cancelled the workflow run {run.id}; dispatching part {i} again.")
        else:
            raise Refused(f"GitHub cancelled the run for part {i} of {len(parts)} {attempts} times")
    return 0


# --- command line ---------------------------------------------------------------


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sequencer.py", description="Compute and publish the order of open work.",
                                allow_abbrev=False)
    sub = p.add_subparsers(dest="command", required=True)
    o = sub.add_parser("order", help="print the order, editing nothing", allow_abbrev=False)
    o.add_argument("--json", action="store_true")
    o.add_argument("--reviewers", help="comma-separated logins, in place of the configured and requested ones")
    pb = sub.add_parser("publish", help="publish the order", allow_abbrev=False)
    pb.add_argument("--code-edges", metavar="FILE", help="the model step's edges file")
    pb.add_argument("--model", choices=("none", "api", "igor"), default="none")
    pb.add_argument("--reviewers", help=argparse.SUPPRESS)
    s = sub.add_parser("setup-ci", help="write the workflow and pin the order's issue", allow_abbrev=False)
    s.add_argument("--model-step", choices=("none", "api-key", "igor"))
    s.add_argument("--trust-app", action="append", default=[], metavar="SLUG")
    s.add_argument("--force", action="store_true")
    return p


def main(argv: list[str] | None = None, repo: Repo | None = None, cli: OpenSpec | None = None) -> int:
    args = parser().parse_args(argv)
    try:
        if repo is None:
            from ghrepo import GhRepo
            repo = GhRepo(os.environ.get("GH_REPO") or None)
        cli = cli or Cli()
        if args.command == "order":
            reviewers = [r.strip() for r in args.reviewers.split(",") if r.strip()] if args.reviewers else None
            return cmd_order(repo, cli, args.json, reviewers)
        if args.command == "setup-ci":
            import setup_ci
            return setup_ci.run(repo, args.model_step, args.trust_app, args.force, print)
        if args.reviewers is not None:
            raise Refused(f"publish takes no reviewer list: reviewers come from {CONFIG}, "
                          "or from GitHub's review requests")
        edges = None
        if args.code_edges:
            with open(args.code_edges, encoding="utf-8") as f:
                edges = f.read()
        return publish(repo, cli, ModelStep(args.model, edges), print)
    except Refused as e:
        print(f"sequencer: {e}", file=sys.stderr)
        return EXIT_REFUSED
    except ReadRefused as e:
        print(f"sequencer: the read of {e} failed, so nothing was published", file=sys.stderr)
        return EXIT_REFUSED


if __name__ == "__main__":
    sys.exit(main())


__all__ = ["CHANGES", "Previous", "main"]
