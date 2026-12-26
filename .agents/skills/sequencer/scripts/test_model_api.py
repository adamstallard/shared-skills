"""Tests for the model step through the repository's API key. No test
reaches the API: model_api.post is replaced by a fake."""

import http.client
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from typing import Any
from unittest import mock

import model_api
import record
import sequencer
from fake_github import FakeRepo, change_files
from seq_test_support import make_repo, order_issue, order_of, publish

REPO = "adamstallard/shared-skills"
KEY = {"ANTHROPIC_API_KEY": "test-key"}


class FakeApi:
    """Answers each request with the next reply; records the bodies."""

    def __init__(self, *replies: tuple[int, Any]) -> None:
        self.replies = list(replies)
        self.bodies: list[dict[str, Any]] = []
        self.headers: list[dict[str, str]] = []

    def __call__(self, req: urllib.request.Request) -> tuple[int, bytes]:
        data = req.data
        assert isinstance(data, bytes)
        self.bodies.append(json.loads(data))
        self.headers.append({k.lower(): v for k, v in req.header_items()})
        status, reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return status, (reply if isinstance(reply, bytes) else json.dumps(reply).encode())


def text_reply(text: str) -> dict[str, Any]:
    return {"type": "message", "stop_reason": "end_turn", "content": [{"type": "text", "text": text}]}


def two_changes() -> FakeRepo:
    r = make_repo()
    order_issue(r, 40)
    r.add_pull(82, files=change_files("a", tasks="- [ ] add `claim_item()`\n"))
    r.add_pull(90, files=change_files("b", tasks="- [ ] call `claim_item()`\n"))
    return r


def edges_reply(r: FakeRepo, edges: list[tuple[str, str, str]]) -> dict[str, Any]:
    o, _ = order_of(r)
    hashes = {c.id: c.hash or "" for c in o.changes}
    text = record.edges_file_text(hashes, list(o.pairs), [((REPO, a), (REPO, b), why) for a, b, why in edges])
    return text_reply("Here it is:\n```json\n" + text + "\n```")


def api_publish(r: FakeRepo, api: FakeApi, today: str = "2026-11-29",
                env: dict[str, str] | None = None) -> tuple[int, list[str], str]:
    hour = sequencer.datetime.fromisoformat(today + "T10:00:00+00:00")
    with mock.patch.object(model_api, "post", api), mock.patch.object(sequencer, "utc_now", lambda: hour), \
            mock.patch.dict(os.environ, KEY if env is None else env):
        return publish(r, mode="api")


class Call(unittest.TestCase):
    def test_no_tools(self) -> None:
        # @scenario sequencer: The model step's call offers no tools
        r = two_changes()
        api = FakeApi((200, edges_reply(r, [("b", "a", "calls claim_item()")])))
        api_publish(r, api)
        self.assertEqual(len(api.bodies), 1)
        body = api.bodies[0]
        self.assertNotIn("tools", body)
        self.assertNotIn("mcp_servers", body)
        self.assertEqual(body["model"], "claude-opus-5-5")
        self.assertEqual(api.headers[0]["x-api-key"], "test-key")
        prompt = body["messages"][0]["content"]
        self.assertIn("call `claim_item()`", prompt)
        self.assertIn("names both tasks hold: `claim_item()`", prompt)
        self.assertIn("after #82: the model step found: `calls claim_item()`", r.pulls[90].body)

    def test_no_unchecked_pair_no_call(self) -> None:
        # @scenario sequencer: No unchecked pair makes no call
        r = two_changes()
        api_publish(r, FakeApi((200, edges_reply(r, []))))
        api = FakeApi()
        r.add_pull(95)
        api_publish(r, api)
        self.assertEqual(api.bodies, [])

    def test_comment_run_checks_pair_push_revised(self) -> None:
        # @scenario sequencer: A comment's run checks the pair a push revised
        # The push revises #90's change, one of the pair.
        r = two_changes()
        api_publish(r, FakeApi((200, edges_reply(r, []))))
        # A push to #90's branch revises its change and starts no run. The
        # next api_publish stands for the run that a later comment starts.
        r.heads["head90"]["openspec/changes/b/tasks.md"] = "- [ ] revised\n"
        api = FakeApi((200, edges_reply(r, [])))
        api_publish(r, api)
        self.assertEqual(len(api.bodies), 1)
        prompt = api.bodies[0]["messages"][0]["content"]
        self.assertIn(f"- {REPO} a and {REPO} b", prompt)
        self.assertNotIn("were not checked", r.issues[40].body)

    def test_revised_pair_unchecked_after_failed_call(self) -> None:
        # @scenario sequencer: A code edge goes when a change is revised
        # api_publish runs the API-key model step; head90 is #90's branch,
        # holding its change b.
        r = two_changes()
        api_publish(r, FakeApi((200, edges_reply(r, [("b", "a", "calls claim_item()")]))))
        self.assertNotIn("were not checked", r.issues[40].body)
        self.assertIn("model step found", r.pulls[90].body)
        # A push to head90 revises change b.
        r.heads["head90"]["openspec/changes/b/tasks.md"] = "- [ ] revised\n"
        err = {"type": "error", "error": {"type": "api_error", "message": "Internal server error"}}
        api_publish(r, FakeApi((500, err)))
        self.assertIn("Build dependencies between changes' code were not checked.", r.issues[40].body)
        self.assertNotIn("model step found", r.issues[40].body)

    def test_prose_reply_checks_nothing(self) -> None:
        # @scenario sequencer: A reply that does not parse checks nothing
        r = two_changes()
        api_publish(r, FakeApi((200, text_reply("I think b calls a."))))
        body = r.issues[40].body
        self.assertIn("Build dependencies between changes' code were not checked.", body)
        self.assertIn("The model step's reply held no edges file", body)
        self.assertNotIn("model step found", body)

    def test_too_large(self) -> None:
        # @scenario sequencer: A request too large for the API says so
        r = two_changes()
        err = {"type": "error", "error": {"type": "request_too_large", "message": "Request exceeds the maximum size"}}
        api_publish(r, FakeApi((413, err)))
        body = r.issues[40].body
        self.assertIn("The model step's call failed: `request_too_large`: `Request exceeds the maximum size`.", body)
        self.assertIn("Build dependencies between changes' code were not checked.", body)

    def test_connection_error(self) -> None:
        r = two_changes()
        api_publish(r, FakeApi((0, urllib.error.URLError("no route"))))
        self.assertIn("The model step's call failed: `connection_error`", r.issues[40].body)

    def test_missing_key(self) -> None:
        r = two_changes()
        api = FakeApi()
        api_publish(r, api, env={})
        self.assertEqual(api.bodies, [])
        self.assertIn("has no `ANTHROPIC_API_KEY`", r.issues[40].body)


class Replies(unittest.TestCase):
    def test_refusal_is_no_edges_file(self) -> None:
        r = two_changes()
        api_publish(r, FakeApi((200, {"stop_reason": "refusal", "content": [{"type": "text", "text": "{}"}]})))
        self.assertIn("held no edges file: `the model declined`", r.issues[40].body)

    def test_non_json_reply_is_no_edges_file(self) -> None:
        r = two_changes()
        code, _, _ = api_publish(r, FakeApi((200, b"<html>")))
        self.assertEqual(code, 0)
        self.assertIn("The model step's reply held no edges file", r.issues[40].body)

    def test_open_brace_only_is_no_edges_file(self) -> None:
        r = two_changes()
        code, _, _ = api_publish(r, FakeApi((200, text_reply("b calls a { roughly"))))
        self.assertEqual(code, 0)
        self.assertIn("The model step's reply held no edges file", r.issues[40].body)

    def test_unfenced_edges_file_is_taken(self) -> None:
        r = two_changes()
        fenced = edges_reply(r, [("b", "a", "calls claim_item()")])["content"][0]["text"]
        bare = "Here it is: " + fenced.split("```json\n")[1].split("\n```")[0] + " Done."
        api_publish(r, FakeApi((200, text_reply(bare))))
        self.assertIn("after #82: the model step found: `calls claim_item()`", r.pulls[90].body)
        self.assertNotIn("did not check", r.issues[40].body)

    def test_reply_with_no_edges_file_waits(self) -> None:
        r = two_changes()
        api_publish(r, FakeApi((200, text_reply("I think b calls a."))))
        self.assertIn(" failed 2026-11-29\n", r.issues[40].body)
        api = FakeApi()
        api_publish(r, api)
        self.assertEqual(api.bodies, [])


    def test_connection_dropped_mid_reply(self) -> None:
        r = two_changes()
        code, _, _ = api_publish(r, FakeApi((0, http.client.IncompleteRead(b'{"type":"mess', 5000))))
        self.assertEqual(code, 0)
        self.assertIn("The model step's call failed: `connection_error`", r.issues[40].body)
        self.assertIn(" failed 2026-11-29\n", r.issues[40].body)

    def test_reply_checking_no_asked_pair_waits(self) -> None:
        # @scenario sequencer: A pair a reply leaves unchecked waits for the next day
        r = two_changes()
        empty = text_reply('{"changes": [], "pairs": [], "code_edges": []}')
        api_publish(r, FakeApi((200, empty)))
        body = r.issues[40].body
        self.assertIn("The model step's reply did not check 1 of the 1 pairs it was asked about: its edges file "
                      "left them out, or gave hashes other than the record's.", body)
        self.assertIn(" failed 2026-11-29\n", body)
        api = FakeApi()
        api_publish(r, api)
        self.assertEqual(api.bodies, [])

    def test_reply_cannot_recheck_a_pair_not_asked_about(self) -> None:
        r = two_changes()
        api_publish(r, FakeApi((200, edges_reply(r, [("b", "a", "calls claim_item()")]))))
        r.add_pull(95, files=change_files("c", tasks="- [ ] call `claim_item()`\n"))
        api = FakeApi((200, edges_reply(r, [])))
        api_publish(r, api)
        self.assertNotIn(f"- {REPO} a and {REPO} b", api.bodies[0]["messages"][0]["content"])
        self.assertIn("after #82: the model step found: `calls claim_item()`", r.pulls[90].body)


    def test_pair_left_out_the_same_day_stays_unchecked(self) -> None:
        r = two_changes()
        r.add_pull(95, files=change_files("c", tasks="- [ ] call `claim_item()`\n"))
        o, _ = order_of(r)
        hashes = {c.id: c.hash or "" for c in o.changes}
        pairs = [p for p in o.pairs if p != frozenset(((REPO, "a"), (REPO, "b")))]
        api_publish(r, FakeApi((200, text_reply(record.edges_file_text(hashes, pairs, [])))))
        r.add_pull(97, files=change_files("d", tasks="- [ ] call `claim_item()`\n"))
        api_publish(r, FakeApi((200, edges_reply(r, []))))
        api = FakeApi((200, edges_reply(r, [])))
        api_publish(r, api, today="2026-11-30")
        self.assertEqual(len(api.bodies), 1)
        self.assertIn(f"- {REPO} a and {REPO} b", api.bodies[0]["messages"][0]["content"])

    def test_checked_pair_stays_checked_when_reply_checks_nothing(self) -> None:
        rec = record.Record()
        names = "abcde"
        for i, n in enumerate(names):
            rec.legend[f"0{i}"] = (("o/r", n), "h" + n)
        pairs = {frozenset((("o/r", x), ("o/r", y))) for i, x in enumerate(names) for y in names[i + 1:]}
        rec.edges[("04", "00")] = "calls a"
        rec.rows = [record.Row("04", False, ("01", "02", "03"))]
        asked = {frozenset((("o/r", "e"), ("o/r", x))) for x in "bcd"}
        record.take(rec, record.EdgesFile({c: h for c, h in rec.legend.values()}, [], []), pairs, asked)
        self.assertNotIn(frozenset(("04", "00")), rec.unchecked())
        self.assertEqual(rec.edges, {("04", "00"): "calls a"})


class Modes(unittest.TestCase):
    def test_other_modes_make_no_call(self) -> None:
        for mode in ("none", "igor"):
            r = two_changes()
            api = FakeApi()
            with mock.patch.object(model_api, "post", api), mock.patch.dict(os.environ, KEY):
                publish(r, mode=mode)
            self.assertEqual(api.bodies, [])
            self.assertNotIn("model step did not run", r.issues[40].body)

    def test_full_issue_makes_no_call(self) -> None:
        r = two_changes()
        api_publish(r, FakeApi((200, edges_reply(r, []))))
        r.heads["head90"]["openspec/changes/b/tasks.md"] = "- [ ] revised\n"
        api = FakeApi()
        with mock.patch.object(sequencer.render, "LIMIT", 100):
            api_publish(r, api)
        self.assertEqual(api.bodies, [])

    def test_issue_full_only_with_its_no_block_rows_makes_no_call(self) -> None:
        # Five bodies have unmatched markers, which the run sees before it
        # calls any model. The limit is set so that the order fits without
        # their `No block:` rows and is full with them.
        def five() -> FakeRepo:
            r = make_repo()
            order_issue(r, 40)
            r.add_pull(82, files=change_files("a", tasks="- [ ] add `claim_item()`\n"))
            r.add_pull(90, f"Depends on #82\n{sequencer.render.BEGIN}",
                       files=change_files("b", tasks="- [ ] call `claim_item()`\n"))
            for n in range(91, 95):
                r.add_pull(n, f"text\n{sequencer.render.BEGIN}")
            return r
        r = five()
        api_publish(r, FakeApi((200, edges_reply(r, []))))
        whole = len(r.issues[40].body)
        r = five()
        api = FakeApi((200, edges_reply(r, [])))
        with mock.patch.object(sequencer.render, "LIMIT", whole + len(sequencer.render.OUT_OF_DATE)):
            _, out, _ = api_publish(r, api)
        self.assertTrue(any("is full" in line for line in out), out)
        self.assertEqual(api.bodies, [])

    def test_call_is_made_only_when_the_out_of_date_line_would_fit(self) -> None:
        # Before any model is called, the order's text is what a publish with
        # no model step writes.
        r = two_changes()
        publish(r)
        fits = len(r.issues[40].body)
        marked = fits + len(sequencer.render.OUT_OF_DATE) + 1
        for limit, calls in ((marked, 1), (marked - 1, 0), (fits, 0)):
            r = two_changes()
            api = FakeApi((200, edges_reply(r, [])))
            with mock.patch.object(sequencer.render, "LIMIT", limit):
                api_publish(r, api)
            self.assertEqual(len(api.bodies), calls, limit)


class Script(unittest.TestCase):
    SCRIPT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "sequencer.py")

    def test_runs_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as cwd:
            done = subprocess.run([sys.executable, "-I", self.SCRIPT, "--help"], cwd=cwd,
                                  capture_output=True, text=True)
        self.assertEqual(done.returncode, 0, done.stderr)

    def test_setup_ci_refusal_caught_when_run_as_script(self) -> None:
        from fake_github import person
        # Load sequencer.py as running it as a script does: under a module
        # name other than sequencer.
        spec = importlib.util.spec_from_file_location("__seqmain__", self.SCRIPT)
        assert spec is not None and spec.loader is not None
        main_module = importlib.util.module_from_spec(spec)
        saved = {n: sys.modules[n] for n in ("sequencer", "setup_ci") if n in sys.modules}
        try:
            for n in ("sequencer", "setup_ci"):
                sys.modules.pop(n, None)
            sys.modules["__seqmain__"] = main_module
            spec.loader.exec_module(main_module)
            import setup_ci as fresh
            with tempfile.TemporaryDirectory() as clone:
                def run_cmd(args: list[str]) -> tuple[int, str]:
                    return 0, clone + "\n"
                with mock.patch.object(fresh, "run_cmd", run_cmd):
                    code = main_module.main(["setup-ci"], repo=make_repo(me=person("zed")))
        finally:
            sys.modules.pop("__seqmain__", None)
            sys.modules.update(saved)
        self.assertEqual(code, 1)


class Failed(unittest.TestCase):
    def test_failed_pair_waits(self) -> None:
        # @scenario sequencer: A pair whose call failed waits for a revision or the next day
        r = two_changes()
        api_publish(r, FakeApi((500, {"type": "error", "error": {"type": "api_error", "message": "x"}})))
        self.assertRegex(r.issues[40].body, r"\nunchecked:\n[a-z0-9]{2}[: ][^\n]* failed 2026-11-29\n")
        api = FakeApi()
        api_publish(r, api)
        self.assertEqual(api.bodies, [])
        api = FakeApi((529, {"type": "error", "error": {"type": "overloaded_error", "message": "y"}}))
        api_publish(r, api, today="2026-11-30")
        self.assertEqual(len(api.bodies), 1)
        self.assertIn(" failed 2026-11-30\n", r.issues[40].body)
        self.assertNotIn("2026-11-29", r.issues[40].body.split("Record of")[1])
        r.heads["head82"]["openspec/changes/a/tasks.md"] = "- [ ] revised\n"
        api = FakeApi((200, edges_reply(r, [])))
        api_publish(r, api, today="2026-11-30")
        self.assertEqual(len(api.bodies), 1)
        self.assertNotIn(" failed ", r.issues[40].body)


if __name__ == "__main__":
    unittest.main()
