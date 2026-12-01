"""Tests for service/host.py: commands run with no shell, any text they
need passed on standard input; a skill command's JSON result; the keychain;
and Linear requests this process makes with the person's Linear API key in
a header."""

import email.message
import io
import json
import sys
import tempfile
import unittest
import urllib.error
from pathlib import Path
from typing import Any
from unittest import mock

from service import host


class Run(unittest.TestCase):
    # No scenario: argv runs as given, with no shell, standard input passed.
    def test_runs_argv_with_no_shell(self) -> None:
        done = host.run([sys.executable, "-I", "-c",
                         "import sys; print(sys.argv[1]); print(sys.stdin.read()); sys.exit(4)",
                         "$HOME; echo hi"], stdin="body ?")
        self.assertEqual(done, host.Done(4, "$HOME; echo hi\nbody ?\n", ""))

    # No scenario: a command that cannot start, or runs too long, is 127.
    def test_cannot_start_or_timeout_is_127(self) -> None:
        missing = host.run([str(Path(tempfile.mkdtemp()) / "no-such-command")])
        self.assertEqual(missing.code, 127)
        self.assertNotEqual(missing.err, "")
        slow = host.run([sys.executable, "-I", "-c", "import time; time.sleep(5)"], timeout=0.2)
        self.assertEqual((slow.code, slow.out), (127, ""))

    # No scenario: a sibling skill's script runs under this Python, isolated,
    # from the skills folder this skill sits in.
    def test_skill_runs_the_sibling_script(self) -> None:
        with mock.patch.object(host, "run", return_value=host.Done(0, "", "")) as fake:
            host.skill("discord-bot", "discord_bot.py", ["read", "--channel", "1"], stdin="x")
        argv, stdin = fake.call_args.args
        self.assertEqual(argv, [sys.executable, "-I", str(host.SKILLS / "discord-bot" / "scripts" / "discord_bot.py"),
                                "read", "--channel", "1"])
        self.assertEqual(stdin, "x")
        self.assertTrue((host.SKILLS / "inquisitor" / "scripts" / "inquisitor.py").is_file())

    # No scenario: the inquisitor's own script, the same way.
    def test_inquisitor_runs_its_own_script(self) -> None:
        with mock.patch.object(host, "run", return_value=host.Done(0, "", "")) as fake:
            host.inquisitor(["log", "--input", "/p", "--service"])
        self.assertEqual(fake.call_args.args[0], [sys.executable, "-I", str(host.SCRIPT), "log", "--input", "/p",
                                                  "--service"])
        self.assertTrue(host.SCRIPT.is_file())


class SkillJson(unittest.TestCase):
    def result(self, done: host.Done) -> tuple[dict[str, Any] | None, str]:
        with mock.patch.object(host, "skill", return_value=done):
            return host.skill_json("github-app", "github_app.py", ["check"])

    # No scenario: ok true gives the object; anything else gives why.
    def test_ok_or_why(self) -> None:
        self.assertEqual(self.result(host.Done(0, '{"ok": true, "id": 5}', "")), ({"ok": True, "id": 5}, ""))
        self.assertEqual(self.result(host.Done(1, '{"ok": false, "error": "no installation"}', "warn")),
                         (None, "no installation"))
        self.assertEqual(self.result(host.Done(2, "Traceback", " boom \n")), (None, "boom"))
        self.assertEqual(self.result(host.Done(2, "", "")), (None, "github-app exited 2"))
        self.assertEqual(self.result(host.Done(0, '{"ok": "yes"}', "")), (None, "github-app exited 0"))
        self.assertEqual(self.result(host.Done(0, "[1]", "")), (None, "github-app exited 0"))


class Keychain(unittest.TestCase):
    def get(self, platform: str, done: host.Done) -> tuple[str | None, list[str]]:
        with mock.patch.object(sys, "platform", platform), \
                mock.patch.object(host, "run", return_value=done) as fake:
            key = host.keychain_get("adam")
        return key, fake.call_args.args[0]

    def test_the_key_comes_from_the_keychain_and_no_argument_holds_it(self) -> None:
        # @scenario answer-service: The person's Linear key appears in no command's arguments
        # The keychain's part: the command that reads the key names only the
        # service and account; the key comes back on its standard output.
        key, argv = self.get("darwin", host.Done(0, "lin_api_secret\n", ""))
        self.assertEqual(key, "lin_api_secret")
        self.assertEqual(argv, ["security", "find-generic-password", "-s", "inquisitor-linear", "-a", "adam", "-w"])
        key, argv = self.get("linux", host.Done(0, "lin_api_secret", ""))
        self.assertEqual(key, "lin_api_secret")
        self.assertEqual(argv, ["secret-tool", "lookup", "service", "inquisitor-linear", "account", "adam"])

    # No scenario: no key, or a failed lookup, is None.
    def test_no_key_is_none(self) -> None:
        for done in (host.Done(44, "", "not found"), host.Done(0, "  \n", ""), host.Done(1, "partial", "")):
            with self.subTest(done=done):
                self.assertIsNone(self.get("darwin", done)[0])

    # No scenario: the command the person runs to store the key prompts for
    # it rather than taking it as an argument.
    def test_the_store_command_takes_no_key(self) -> None:
        with mock.patch.object(sys, "platform", "darwin"):
            self.assertEqual(host.keychain_command("adam"),
                             "security add-generic-password -s inquisitor-linear -a adam -w")
        with mock.patch.object(sys, "platform", "linux"):
            self.assertEqual(host.keychain_command("adam"),
                             "secret-tool store --label inquisitor-linear service inquisitor-linear account adam")


class Response(io.BytesIO):
    def __enter__(self) -> "Response":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


class Linear(unittest.TestCase):
    def call(self, reply: Any) -> tuple[tuple[dict[str, Any] | None, str], list[Any]]:
        sent: list[Any] = []

        def urlopen(req: Any, timeout: float) -> Response:
            sent.append(req)
            if isinstance(reply, BaseException):
                raise reply
            return Response(reply if isinstance(reply, bytes) else json.dumps(reply).encode())

        with mock.patch("urllib.request.urlopen", urlopen), \
                mock.patch("subprocess.run", side_effect=AssertionError("no command runs")):
            result = host.linear("query($t: String!) { team(id: $t) { id } }", {"t": "ENG"}, "lin_api_secret")
        return result, sent

    def test_the_key_goes_in_this_process_s_header(self) -> None:
        # @scenario answer-service: The person's Linear key appears in no command's arguments
        # The request's part: this process sends the request, the key only in
        # its Authorization header, and no command runs.
        result, sent = self.call({"data": {"team": {"id": "t1"}}})
        self.assertEqual(result, ({"team": {"id": "t1"}}, ""))
        (req,) = sent
        self.assertEqual((req.full_url, req.get_method()), (host.LINEAR_API, "POST"))
        self.assertEqual(req.get_header("Authorization"), "lin_api_secret")
        body = json.loads(req.data)
        self.assertEqual(body, {"query": "query($t: String!) { team(id: $t) { id } }", "variables": {"t": "ENG"}})
        self.assertNotIn("lin_api_secret", req.data.decode())

    # No scenario: each way a request fails says why and gives no data.
    def test_failures_say_why(self) -> None:
        refused = urllib.error.HTTPError(host.LINEAR_API, 401, "no", email.message.Message(), io.BytesIO())
        self.addCleanup(refused.close)
        cases: list[tuple[Any, str]] = [
            (refused, "Linear answered 401"),
            (urllib.error.URLError("offline"), "Linear could not be reached"),
            (b"not json", "Linear could not be reached"),
            ([1], "Linear's answer was not JSON"),
            ({"errors": [{"message": "bad"}], "data": {"x": 1}}, "Linear refused the request: "),
            ({"data": None}, "Linear sent no data"),
        ]
        for reply, why in cases:
            with self.subTest(why=why):
                (data, message), _ = self.call(reply)
                self.assertIsNone(data)
                self.assertTrue(message.startswith(why), message)


if __name__ == "__main__":
    unittest.main()
