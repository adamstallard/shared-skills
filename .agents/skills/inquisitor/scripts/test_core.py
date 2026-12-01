"""Tests for service/core.py: one request in, one response out, each
command to its handler, and every error a `{version, ok: false, error}`
response rather than a crash."""

import contextlib
import io
import json
import sys
import typing
import unittest
from typing import Any, get_args
from unittest import mock

import common
from service import core, protocol, state


class Answer(unittest.TestCase):
    # No scenario: every command the protocol defines has a handler, and
    # no handler serves a command the protocol lacks.
    def test_every_protocol_command_has_a_handler(self) -> None:
        commands = {c for kind in get_args(protocol.Request)
                    for c in get_args(typing.get_type_hints(kind)["command"])}
        self.assertEqual(set(core.HANDLERS), commands)

    def test_the_mod_s_set_aside_request_sets_the_question_aside(self) -> None:
        # @scenario answer-service: A question set aside comes after the new ones
        # The core's part: the answer mod's set-aside request is saved in the
        # state folder, so the queue puts the question after the new ones.
        from test_state import World
        w = World(self)
        w.lock()
        w.question("github:o/api#7:11")
        w.question("github:o/api#7:12", asked_at="2026-10-20T09:30:00Z")
        response = core.answer(json.dumps({"command": "set-aside", "session_id": "s1",
                                           "question": "github:o/api#7:11"}))
        self.assertEqual(response, {"version": 1, "ok": True})
        self.assertTrue(w.rec("github:o/api#7:11").get("set_aside"))
        self.assertEqual([q["id"] for q in state.queue(state.load())],
                         ["github:o/api#7:12", "github:o/api#7:11"])

    # No scenario: a request reaches its command's handler and its answer
    # is the response, as is.
    def test_a_request_reaches_its_handler(self) -> None:
        seen: list[Any] = []

        def handler(request: Any) -> dict[str, object]:
            seen.append(request)
            return {"version": 1, "ok": True, "items": []}

        with mock.patch.dict(core.HANDLERS, {"pending.list": handler}):
            self.assertEqual(core.answer('{"command": "pending.list", "x": 1}'),
                             {"version": 1, "ok": True, "items": []})
        self.assertEqual(seen, [{"command": "pending.list", "x": 1}])

    # No scenario: what cannot be a request gets an error response.
    def test_a_bad_request_gets_an_error(self) -> None:
        for text, error in (("not json", "the request is not JSON"),
                            ("[1]", "the request is not a JSON object"),
                            ('{"command": "drop"}', "unknown command: 'drop'"),
                            ('{"command": 3}', "unknown command: 3"),
                            ("{}", "unknown command: None")):
            with self.subTest(text=text):
                self.assertEqual(core.answer(text), {"version": common.VERSION, "ok": False, "error": error})

    # No scenario: a refusal or an unbuilt handler is an error response
    # carrying its message.
    def test_a_refusal_or_unbuilt_handler_is_an_error(self) -> None:
        for exc, error in ((common.Refused("the lock is held"), "the lock is held"),
                           (common.NotBuilt("P8b", "poll"), "poll is not built (owned by P8b)")):
            with self.subTest(error=error), \
                    mock.patch.dict(core.HANDLERS, {"poll": mock.Mock(side_effect=exc)}):
                self.assertEqual(core.answer('{"command": "poll"}'),
                                 {"version": 1, "ok": False, "error": error})

    # No scenario: main reads standard input and writes one JSON line,
    # text kept as written.
    def test_main_writes_one_json_line(self) -> None:
        out = io.StringIO()

        def context(request: Any) -> dict[str, object]:
            return {"version": 1, "ok": True, "text": "é"}

        with mock.patch.dict(core.HANDLERS, {"context": context}), \
                mock.patch.object(sys, "stdin", io.StringIO('{"command": "context"}')), \
                contextlib.redirect_stdout(out):
            self.assertEqual(core.main(), 0)
        self.assertEqual(out.getvalue(), '{"version": 1, "ok": true, "text": "é"}\n')
        self.assertEqual(json.loads(out.getvalue())["text"], "é")


if __name__ == "__main__":
    unittest.main()
