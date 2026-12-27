"""Helpers the sequencer's tests share: a repository with writers, and the
order or publish run on it."""

import io
import os
import re
from contextlib import redirect_stderr
from typing import Any
from unittest import mock

import render
import sequencer
from changes import OpenSpec
from fake_github import REPO, FakeCli, FakeRepo
from order import Line, Order, compute

WRITERS = {"li": "write", "maya": "write", "ana": "admin"}

WORKFLOW_TEXT = """name: sequencer
on: [push]
env:
  SEQUENCER_ORDER_ISSUE: {issue}
  SEQUENCER_TRUSTED_APPS: "{apps}"
  SEQUENCER_MODEL: none
jobs: {{}}
"""


def no_sleep(seconds: float) -> None:
    del seconds


def make_repo(**kw: Any) -> FakeRepo:
    r = FakeRepo(**kw)
    r.permissions.update({k: v for k, v in WRITERS.items() if k not in r.permissions})
    return r


def with_workflow(r: FakeRepo, issue: int = 200, apps: str = "") -> FakeRepo:
    r.default_files[sequencer.WORKFLOW] = WORKFLOW_TEXT.format(issue=issue, apps=apps)
    if issue not in r.issues:
        r.add_issue(issue, f"{render.BEGIN}\n# Order\n{render.END}\n", labels=("sequencer",), created=0)
    return r


def order_of(r: FakeRepo, cli: OpenSpec | None = None, now: str | None = None,
             reviewers: list[str] | None = None) -> tuple[Order, str]:
    """The order of r, and its text as `order` prints it, with every line in full."""
    ctx = sequencer.gather(r, cli or FakeCli(), strict=False, now=now, dry_reviewers=reviewers)
    o = compute(ctx.inputs)
    return o, render.issue_text(o, sequencer.ignored_lines(ctx.ignored), {}, full=True)


def line(o: Order, n: int) -> Line:
    return next(ln for ln in o.lines if ln.number == n)


def text_of(o: Order, n: int) -> str:
    """#n's line in full."""
    return " · ".join(line(o, n).segments)


def holds(o: Order, n: int) -> bool:
    return any(ln.number == n for ln in o.lines)


def index(o: Order, n: int) -> int:
    return [ln.number for ln in o.lines].index(n)


def publish(r: FakeRepo, cli: OpenSpec | None = None, mode: str = "none", edges: str | None = None,
            env: dict[str, str] | None = None) -> tuple[int, list[str], str]:
    """Run publish; its exit code, its output lines and its stderr."""
    out: list[str] = []
    err = io.StringIO()
    with mock.patch.dict(os.environ, env or {}, clear=False), mock.patch.object(sequencer, "sleep", no_sleep):
        if not env or "SEQUENCER_WORKFLOW_RUN" not in env:
            os.environ.pop("SEQUENCER_WORKFLOW_RUN", None)
        with redirect_stderr(err):
            try:
                code = sequencer.publish(r, cli or FakeCli(), sequencer.ModelStep(mode, edges), out.append)
            except sequencer.Refused as e:
                print(f"sequencer: {e}", file=err)
                code = 1
    return code, out, err.getvalue()


def order_issue(r: FakeRepo, n: int = 40, author: str = "li") -> None:
    from fake_github import person
    r.add_issue(n, "", author=person(author), labels=("sequencer",), created=0)


def issue_line(r: FakeRepo, n: int, issue: int = 40) -> str:
    """What #n's line in the order's issue says, after its place and number."""
    for ln in body_of(r, issue).split("\n"):
        m = re.fullmatch(rf"- [0-9]+\\\. #{n}(?: — (.*))?", ln)
        if m:
            return m.group(1) or ""
    raise AssertionError(f"the order's issue has no line for #{n}")


def body_of(r: FakeRepo, n: int) -> str:
    item = r.issues.get(n) or r.pulls.get(n) or r.closed.get(n)
    assert item is not None
    return item.body


__all__ = ["REPO"]
