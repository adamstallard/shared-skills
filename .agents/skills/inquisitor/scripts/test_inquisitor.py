"""Tests for inquisitor.py, the command line: each command reaches its
module's function with its flags, a refusal and an unbuilt command exit
as documented, and the script runs as `python3 -I` from any folder."""

import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import branch_search
import calls
import cite
import common
import hooks
import inquisitor
import install_mod
import log_command
import lore
import search
import tagging

SCRIPT = Path(__file__).resolve().parent / "inquisitor.py"


def run(argv: list[str]) -> tuple[int, str]:
    """main(argv)'s exit code and standard error."""
    err = io.StringIO()
    with contextlib.redirect_stderr(err):
        code = inquisitor.main(argv)
    return code, err.getvalue()


class Dispatch(unittest.TestCase):
    """Each command calls its function once, with the flags as parsed."""

    def called(self, target: Any, name: str, argv: list[str]) -> Any:
        """The one argument target.name was called with when main ran argv."""
        with mock.patch.object(target, name, return_value=0) as fake:
            self.assertEqual(run(argv), (0, ""))
        fake.assert_called_once()
        return fake.call_args.args[0] if fake.call_args.args else None

    # No scenario: the command table of the implementation plan, flag by flag.
    def test_vet_first_and_second_call(self) -> None:
        a = self.called(calls, "run", ["vet", "--post", "b.md", "--repository", "o/api", "--lore", "o/lore"])
        self.assertEqual(a, calls.VetArgs(questions=None, post="b.md", repository="o/api", lore="o/lore",
                                          pass_token=None, verdicts=None))
        a = self.called(calls, "run", ["vet", "--pass", "tok", "--verdicts", "-"])
        self.assertEqual((a.pass_token, a.verdicts, a.questions), ("tok", "-", None))
        a = self.called(calls, "run", ["vet", "--questions", "q.json"])
        self.assertEqual(a.questions, "q.json")

    # No scenario: as above.
    def test_tag(self) -> None:
        a = self.called(tagging, "run", ["tag", "--hash", "abc", "--identity", "bot"])
        self.assertEqual(a, tagging.TagArgs(hash="abc", identity="bot"))
        self.assertIsNone(self.called(tagging, "run", ["tag", "--hash", "abc"]).identity)

    # No scenario: as above.
    def test_log_and_misses(self) -> None:
        a = self.called(log_command, "run", ["log", "--input", "f", "--service", "--asked-from", "o/api",
                                             "--hash-only", "--confirm-visible"])
        self.assertEqual(a, log_command.LogArgs(input="f", service=True, asked_from="o/api",
                                                hash_only=True, confirm_visible=True))
        a = self.called(log_command, "run", ["log", "--input", "f"])
        self.assertEqual(a, log_command.LogArgs(input="f", service=False, asked_from=None,
                                                hash_only=False, confirm_visible=False))
        a = self.called(log_command, "run_misses", ["misses", "--repository", "o/api", "--filter", "2"])
        self.assertEqual(a, log_command.MissesArgs(repository="o/api", lore=None, filter="2"))

    # No scenario: as above.
    def test_cite_lore_and_search(self) -> None:
        a = self.called(cite, "run", ["cite", "--lore", "o/lore", "--entry", "e1", "--service"])
        self.assertEqual(a, cite.CiteArgs(lore="o/lore", entry="e1", service=True))
        a = self.called(lore, "run", ["lore", "--input", "f", "--confirm-visible"])
        self.assertEqual(a, lore.LoreArgs(input="f", confirm_visible=True))
        self.assertEqual(self.called(search, "run", ["search", "--input", "-"]), search.SearchArgs(input="-"))

    # No scenario: as above; igor runs these three, and their JSON is a
    # contract with igor.
    def test_branch_search_miss_check_and_file_answer(self) -> None:
        a = self.called(branch_search, "run_branch_search",
                        ["branch-search", "--repository", "o/api", "--item", "o/web", "--linear"])
        self.assertEqual(a, branch_search.BranchSearchArgs(repository="o/api", item="o/web", linear=True))
        a = self.called(branch_search, "run_miss_check",
                        ["miss-check", "--repository", "o/api", "--surface", "discord", "--id", "9"])
        self.assertEqual(a, branch_search.MissCheckArgs(repository="o/api", surface="discord", id="9"))
        a = self.called(branch_search, "run_file_answer",
                        ["file-answer", "--repository", "o/api", "--date", "2026-10-20", "--suffix", "a1b2c3"])
        self.assertEqual(a, branch_search.FileAnswerArgs(repository="o/api", date="2026-10-20", suffix="a1b2c3"))

    # No scenario: the mod and hook commands take no flags; the hooks get
    # standard input as is.
    def test_mod_and_hook_commands(self) -> None:
        for name, fn in (("install-mod", "install"), ("uninstall-mod", "uninstall")):
            with self.subTest(name=name), mock.patch.object(install_mod, fn, return_value=0) as fake:
                self.assertEqual(run([name]), (0, ""))
                fake.assert_called_once_with()
        for name, fn in (("hook-ask", "run_ask"), ("hook-post", "run_post")):
            with self.subTest(name=name), mock.patch.object(hooks, fn, return_value=2) as fake, \
                    mock.patch.object(sys, "stdin", io.StringIO('{"tool_name": "Bash"}')):
                self.assertEqual(run([name]), (2, ""))
                fake.assert_called_once_with('{"tool_name": "Bash"}')

    # No scenario: the exit code is the function's.
    def test_the_function_s_exit_code_is_returned(self) -> None:
        with mock.patch.object(search, "run", return_value=4):
            self.assertEqual(run(["search", "--input", "-"]), (4, ""))


class Exits(unittest.TestCase):
    # No scenario: an unbuilt command exits 3 and names the build part that
    # owns it.
    def test_not_built_exits_3(self) -> None:
        with mock.patch.object(lore, "run", side_effect=common.NotBuilt("P5", "lore")):
            self.assertEqual(run(["lore", "--input", "f"]),
                             (common.EXIT_NOT_BUILT, "inquisitor: lore is not built (owned by P5)\n"))

    # No scenario: a refusal exits 1 with its message on standard error.
    def test_refused_exits_1(self) -> None:
        with mock.patch.object(cite, "run", side_effect=common.Refused("no such entry")):
            self.assertEqual(run(["cite", "--lore", "o/lore", "--entry", "x"]),
                             (common.EXIT_REFUSED, "inquisitor: no such entry\n"))

    # No scenario: argparse's usage errors exit 2, before any command runs.
    def test_usage_errors_exit_2(self) -> None:
        for argv in (["bogus"], [], ["tag"], ["miss-check", "--repository", "o/a", "--surface", "slack",
                                              "--id", "1"], ["misses", "--filter", "5"],
                     ["vet", "Should we retry?"]):
            with self.subTest(argv=argv), contextlib.redirect_stderr(io.StringIO()), \
                    self.assertRaises(SystemExit) as caught:
                inquisitor.main(argv)
            self.assertEqual(caught.exception.code, 2)


class AsAScript(unittest.TestCase):
    """The script run as the skill runs it: `python3 -I <path>`, from a
    folder that is not its own."""

    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp())
        os.chmod(self.dir, 0o700)
        self.env = {**os.environ, "HOME": str(self.dir), "XDG_STATE_HOME": str(self.dir / "state"),
                    "XDG_CONFIG_HOME": str(self.dir / "config")}

    def script(self, *args: str, stdin: str = "") -> subprocess.CompletedProcess[str]:
        return subprocess.run([sys.executable, "-I", str(SCRIPT), *args], input=stdin, capture_output=True,
                              text=True, env=self.env, cwd=self.dir, timeout=60)

    def shared(self, name: str, value: dict[str, Any]) -> Path:
        path = self.dir / name
        path.write_text(json.dumps(value))
        path.chmod(0o644)
        return path

    def test_a_questions_file_others_can_read_is_refused(self) -> None:
        # @scenario inquisitor: A questions file others can read is refused
        # The scenario's first case, through the CLI: a 0644 file in a
        # private directory.
        path = self.shared("q.json", {"version": 1, "questions": [
            {"kind": "text", "question": "Should retries back off?", "concerns": {"repository": "o/api"}}]})
        done = self.script("vet", "--questions", str(path))
        self.assertEqual(done.returncode, common.EXIT_REFUSED)
        self.assertEqual(done.stdout, "")
        self.assertIn("write it with mode 0600 in a private directory", done.stderr)
        self.assertIn("mktemp -d", done.stderr)
        self.assertFalse((self.dir / "state").exists())

    def test_a_log_command_input_others_can_read_is_refused(self) -> None:
        # @scenario inquisitor: A log command input others can read is refused
        path = self.shared("l.json", {"version": 1, "kind": "answer", "branch": {"repository": "o/api"},
                                      "question": "Should retries back off?", "repository": "o/api",
                                      "answer": {"answered_by": "alice", "authority": "decision",
                                                 "text": "Yes."}})
        done = self.script("log", "--input", str(path))
        self.assertEqual(done.returncode, common.EXIT_REFUSED)
        self.assertEqual(done.stdout, "")
        self.assertIn("write it with mode 0600 in a private directory", done.stderr)
        self.assertFalse((self.dir / "state").exists())

    # No scenario: the service command answers one JSON request with one
    # JSON response, through the script.
    def test_the_service_command_answers_json(self) -> None:
        done = self.script("service", stdin='{"command": "nothing"}')
        self.assertEqual(done.returncode, 0)
        self.assertEqual(json.loads(done.stdout),
                         {"version": 1, "ok": False, "error": "unknown command: 'nothing'"})


if __name__ == "__main__":
    unittest.main()
