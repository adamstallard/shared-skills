"""Tests for service/host.py: commands run with no shell, any text they
need passed on standard input; a skill command's JSON result; and Linear
reads made as the Linear relay through linear-app's query."""

import sys
import tempfile
import unittest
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


class Linear(unittest.TestCase):
    def call(self, done: host.Done, relay: str | None = "answers-bot") -> tuple[tuple[dict[str, Any] | None, str], list[list[str]]]:
        with mock.patch.object(host, "run", return_value=done) as fake:
            result = host.linear("query($t: String!) { team(id: $t) { id } }", {"t": "ENG"}, relay)
        return result, [c.args[0] for c in fake.call_args_list]

    def test_linear_is_read_by_its_relay_through_query(self) -> None:
        # @scenario answer-service: Linear is read by its relay through query
        result, argvs = self.call(host.Done(0, '{"ok": true, "identity": "answers-bot", "data": {"team": {"id": "t1"}}}', ""))
        self.assertEqual(result, ({"team": {"id": "t1"}}, ""))
        (argv,) = argvs
        self.assertEqual(argv[2].rsplit("/", 3)[-3:], ["linear-app", "scripts", "linear_app.py"])
        self.assertEqual(argv[3:], ["--identity", "answers-bot", "query", "--query",
                                    "query($t: String!) { team(id: $t) { id } }", "--variables", '{"t": "ENG"}'])

    # No scenario: a refusal, a failed command, a reply with no data or no
    # relay gives no data and says why.
    def test_failures_say_why(self) -> None:
        cases: list[tuple[host.Done, str]] = [
            (host.Done(1, '{"ok": false, "error": "Linear rejected the query: bad", "status": 200}', ""),
             "Linear rejected the query: bad"),
            (host.Done(2, "", "boom"), "boom"),
            (host.Done(0, '{"ok": true, "data": null}', ""), "Linear sent no data"),
        ]
        for done, why in cases:
            with self.subTest(why=why):
                (data, message), _ = self.call(done)
                self.assertIsNone(data)
                self.assertEqual(message, why)
        (data, message), argvs = self.call(host.Done(0, "", ""), relay=None)
        self.assertEqual((data, message, argvs), (None, "no Linear relay is configured", []))


if __name__ == "__main__":
    unittest.main()
