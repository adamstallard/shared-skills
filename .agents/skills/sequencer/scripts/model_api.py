"""The model step through the repository's API key: one Messages API call,
offering no tools, over the pairs of changes still unchecked (spec: *With an
API key, the model step is one API call with no tools*).

The call goes over raw HTTP with the standard library, not the Anthropic SDK,
so the workflow installs no package for it. The workflow runs with a write
token, so any package it installs could write to the repository; it installs
only what it pins by hash (spec: *The workflow installs the OpenSpec CLI from
the skill's lockfile*).
"""

import http.client
import json
import os
import re
import urllib.error
import urllib.request
from typing import Any, Callable, cast

import record
from order import Inputs, Order
from textrules import inline_code

URL = "https://api.anthropic.com/v1/messages"
MODEL = "claude-opus-5-5"

INSTRUCTIONS = """You check which changes' code will call code another change adds.

Each change below is an OpenSpec change: its proposal, tasks and delta specs.
For each pair listed, decide whether one change's code will call code the
other change adds: a function, class, table, endpoint or command that the
other's tasks create. Only that counts; a shared topic does not.

Reply with one JSON object, and nothing else, in this form:

{"changes": [{"repository": "<owner>/<repo>", "name": "<change>", "hash": "<hash>"}, ...],
 "pairs": [[{"repository": "<owner>/<repo>", "name": "<a>"}, {"repository": "<owner>/<repo>", "name": "<b>"}], ...],
 "code_edges": [{"after": {"repository": "<owner>/<repo>", "name": "<caller>"},
                 "before": {"repository": "<owner>/<repo>", "name": "<callee>"},
                 "reason": "<what it calls, such as: calls claim_item()>"}]}

List in "changes" every change a pair names, with the hash given below; in
"pairs" every pair you checked; in "code_edges" one entry per change whose
code calls the other's, each with a short reason. A pair whose changes call
nothing of each other's gets no edge."""

Post = Callable[[urllib.request.Request], tuple[int, bytes]]


def post(req: urllib.request.Request) -> tuple[int, bytes]:
    """Send req and return the reply's status and body. An HTTP error reply
    is returned too; a connection error is raised. Tests replace this."""
    try:
        with urllib.request.urlopen(req, timeout=600) as resp:
            return resp.status, resp.read()
    except urllib.error.HTTPError as e:
        return e.code, e.read()


def request_body(inp: Inputs, order: Order, called: set[frozenset[str]]) -> dict[str, Any]:
    rec = order.record
    by_id = {c.id: c for c in order.changes}
    keys = sorted({k for p in called for k in p})
    parts = [INSTRUCTIONS, ""]
    for k in keys:
        cid, h = rec.legend[k]
        c = by_id[cid]
        parts += [f"## Change {cid[0]} {cid[1]} (hash {h})", ""]
        for path, text in sorted(c.files.items()):
            parts += [f"### {path}", "", text, ""]
    parts += ["## Pairs to check", ""]
    for p in sorted(called, key=lambda p: sorted(p)):
        a, b = (rec.legend[k][0] for k in sorted(p))
        pair = frozenset((a, b))
        shared = ", ".join(inline_code(n) for n in order.shared_names.get(pair, [])) or "none"
        parts.append(f"- {a[0]} {a[1]} and {b[0]} {b[1]} (names both tasks hold: {shared})")
    del inp
    return {"model": MODEL, "max_tokens": 16000, "thinking": {"type": "adaptive"},
            "output_config": {"effort": "high"}, "fallbacks": "default",
            "messages": [{"role": "user", "content": "\n".join(parts)}]}


def reply_text(data: Any) -> str | None:
    if not isinstance(data, dict) or cast(dict[str, Any], data).get("stop_reason") == "refusal":
        return None
    blocks = cast(list[Any], cast(dict[str, Any], data).get("content") or [])
    return "".join(str(cast(dict[str, Any], b).get("text") or "") for b in blocks
                   if isinstance(b, dict) and cast(dict[str, Any], b).get("type") == "text")


def edges_json(text: str) -> str:
    """The JSON object in a reply: a fenced block's, else from the first `{`
    to the last `}`."""
    m = re.search(r"```(?:json)?\s*\n(.*?)\n```", text, re.S)
    if m:
        return m.group(1)
    if "{" in text and "}" in text:
        return text[text.index("{"):text.rindex("}") + 1]
    return text


def run(rec: record.Record, inp: Inputs, order: Order, today: str, send: Post | None = None) -> str | None:
    """Make the call over every unchecked pair but those whose rows all carry
    today's ` failed` mark, and take the edges file the reply holds into
    rec. Each pair the call covered and left unchecked gets today's mark on
    its rows. Returns the statement for the order's issue when the step
    failed or could not run, else None. Makes no call when no pair is left
    to check."""
    called = {p for p in record.real_unchecked(rec, order.pairs) if not record.excluded(rec, p, today)}
    if not called:
        return None
    key = os.environ.get("ANTHROPIC_API_KEY", "")
    if not key:
        return "The model step did not run: the workflow's run has no `ANTHROPIC_API_KEY`."
    body = json.dumps(request_body(inp, order, called)).encode()
    req = urllib.request.Request(URL, data=body, method="POST", headers={
        "content-type": "application/json", "x-api-key": key, "anthropic-version": "2026-10-21",
        "anthropic-beta": "server-side-fallback-2026-07-01"})
    try:
        status, raw = (send or post)(req)
    except (urllib.error.URLError, OSError, http.client.HTTPException) as e:
        record.mark_failed(rec, called, today)
        return f"The model step's call failed: {inline_code('connection_error')}: {inline_code(str(e))}."
    try:
        data = json.loads(raw.decode("utf-8", errors="replace"))
    except ValueError:
        data = None
    if status != 200:
        err = cast(dict[str, Any], data).get("error") if isinstance(data, dict) else None
        etype = str(cast(dict[str, Any], err).get("type")) if isinstance(err, dict) else f"HTTP {status}"
        emsg = str(cast(dict[str, Any], err).get("message")) if isinstance(err, dict) else ""
        record.mark_failed(rec, called, today)
        return f"The model step's call failed: {inline_code(etype)}: {inline_code(emsg)}."
    text = reply_text(data)
    try:
        if text is None:
            raise record.Refused("the model declined")
        f = record.parse_edges_file(edges_json(text), inp.repository)
    except record.Refused as e:
        record.mark_failed(rec, called, today)
        return f"The model step's reply held no edges file: {inline_code(str(e))}."
    # Take only the pairs asked about: a pair already checked keeps its edges.
    record.take(rec, f, order.pairs, {frozenset(rec.legend[k][0] for k in p) for p in called})
    left = called & record.real_unchecked(rec, order.pairs)
    if left:
        record.mark_failed(rec, left, today)
        return (f"The model step's reply did not check {len(left)} of the {len(called)} pairs it was asked "
                "about: its edges file left them out, or gave hashes other than the record's.")
    return None
