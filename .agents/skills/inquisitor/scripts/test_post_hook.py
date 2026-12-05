"""Tests for post_hook.py and check-post.sh, which runs it: a call goes
through with a warning when the hook cannot tell whether the call posts,
and is blocked when the hook fails after deciding that the call posts."""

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

import hooks
import post_hook

HERE = Path(__file__).resolve().parent
CHECK_POST = HERE / "check-post.sh"
COMMENT = {"tool_name": "Bash", "tool_input": {"command": "gh issue comment 7 --body-file body.md"}}
VIEW = {"tool_name": "Bash", "tool_input": {"command": "gh pr view 7"}}


class Script(unittest.TestCase):
    """check-post.sh as Claude Code runs it, with a payload on standard input."""

    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp())
        os.chmod(self.dir, 0o700)
        (self.dir / "body.md").write_text("Open questions:\n\n- Should retries back off?\n")
        self.bin = self.dir / "bin"
        self.bin.mkdir()
        # The fake python3 comes first; /usr/bin and /bin supply dirname,
        # which check-post.sh runs. With no python3 at all, PATH is self.bin
        # alone.
        self.path = f"{self.bin}:/usr/bin:/bin"

    def fake_python(self, version_ok: bool, exit_code: int) -> None:
        """A python3 on PATH that passes or fails the version check, and
        exits exit_code when run on post_hook.py."""
        script = self.bin / "python3"
        script.write_text("#!/bin/sh\n"
                          f'case "$1" in -c) exit {0 if version_ok else 1} ;; esac\n'
                          f"exit {exit_code}\n")
        script.chmod(0o755)

    def hook(self, payload: dict[str, Any], path: str) -> subprocess.CompletedProcess[str]:
        env = {"PATH": path, "HOME": str(self.dir), "XDG_STATE_HOME": str(self.dir / "state")}
        return subprocess.run(["/bin/sh", str(CHECK_POST)], input=json.dumps(payload), capture_output=True,
                              text=True, env=env, cwd=self.dir, timeout=60)

    def warning(self, done: subprocess.CompletedProcess[str]) -> str:
        self.assertEqual(done.returncode, 0)
        return json.loads(done.stdout)["systemMessage"]

    def test_without_python3_3_11_the_call_goes_through_with_a_warning(self) -> None:
        # @scenario inquisitor: Without python3 3.11 the post hook warns and lets the call through
        message = ("inquisitor: python3 3.11 or newer is missing, so this post was not checked; "
                   "the inquisitor needs python3 3.11 or newer: install it.")
        with self.subTest("missing"):
            self.assertEqual(self.warning(self.hook(COMMENT, str(self.bin))), message)
        with self.subTest("older"):
            self.fake_python(version_ok=False, exit_code=3)
            self.assertEqual(self.warning(self.hook(COMMENT, self.path)), message)

    def test_python_stopping_before_deciding_lets_the_call_through(self) -> None:
        # @scenario inquisitor: A failure blocks a call only once the hook knows it posts
        # The script's part: any exit but post_hook.py's own 0 and 3, such as
        # Python's 2 for a script it cannot open, lets the call through.
        for code in (1, 2, 120):
            with self.subTest(code=code):
                self.fake_python(version_ok=True, exit_code=code)
                self.assertEqual(self.warning(self.hook(COMMENT, self.path)), (
                    f"inquisitor: the post hook stopped (exit {code}) before it could tell whether "
                    "this call posts, so it was not checked."))

    # No scenario: check-post.sh turns post_hook.py's exit 3 into the 2
    # Claude Code reads as a block, and passes its 0 through silently.
    def test_the_block_exit_becomes_2(self) -> None:
        self.fake_python(version_ok=True, exit_code=post_hook.BLOCK)
        self.assertEqual(self.hook(COMMENT, self.path).returncode, 2)
        self.fake_python(version_ok=True, exit_code=0)
        done = self.hook(COMMENT, self.path)
        self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_an_unvetted_question_is_blocked_through_the_script(self) -> None:
        # @scenario inquisitor: An unvetted question is blocked
        # With the real python3: a comment holding a question no verdict
        # passed is blocked, and a call that posts nothing goes through.
        path = f"{Path(sys.executable).parent}:/usr/bin:/bin"
        done = self.hook(COMMENT, path)
        self.assertEqual(done.returncode, 2, done.stderr)
        self.assertIn("inquisitor: blocked this post.", done.stderr)
        self.assertIn("Should retries back off?", done.stderr)
        done = self.hook(VIEW, path)
        self.assertEqual((done.returncode, done.stdout, done.stderr), (0, "", ""))


class Run(unittest.TestCase):
    """post_hook.run in this process."""

    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp())
        os.chmod(self.dir, 0o700)
        patch = mock.patch.dict(os.environ, {"XDG_STATE_HOME": str(self.dir / "state")})
        patch.start()
        self.addCleanup(patch.stop)

    def run_hook(self, payload: Any) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = post_hook.run(json.dumps(payload))
        return code, out.getvalue(), err.getvalue()

    def test_a_failure_while_deciding_passes_and_after_deciding_blocks(self) -> None:
        # @scenario inquisitor: A failure blocks a call only once the hook knows it posts
        posting = {"tool_name": "Bash", "tool_input": {"command": "gh issue comment 7 --body 'Should we X?'"}}
        with mock.patch.object(post_hook.post_reader, "read_posts", side_effect=KeyError("tool_input")):
            code, out, err = self.run_hook(posting)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(json.loads(out)["systemMessage"], (
            "inquisitor: the post hook could not tell whether this call posts (KeyError), so it was not checked."))
        with mock.patch.object(hooks, "posts_problems", side_effect=ValueError("bad record")):
            code, out, err = self.run_hook(posting)
        self.assertEqual((code, out), (2, ""))
        self.assertIn("the hook failed (ValueError: bad record), so the post cannot be checked", err)

    # No scenario: a call that posts nothing never reaches
    # hooks.posts_problems, so its failure cannot block the call.
    def test_a_call_that_posts_nothing_never_reaches_the_checks(self) -> None:
        with mock.patch.object(hooks, "posts_problems", side_effect=AssertionError("not reached")):
            self.assertEqual(self.run_hook(VIEW), (0, "", ""))
            self.assertEqual(post_hook.run("not json"), 0)

    # No scenario: a post the reader cannot read is blocked with its reason.
    def test_an_unreadable_post_is_blocked_with_the_reader_s_reason(self) -> None:
        with mock.patch.object(post_hook.post_reader, "read_posts",
                               return_value=post_hook.post_reader.Unreadable("the body is in a variable")):
            code, out, err = self.run_hook(COMMENT)
        self.assertEqual((code, out), (2, ""))
        self.assertEqual(err, "inquisitor: blocked this post.\n  - the body is in a variable\n")


if __name__ == "__main__":
    unittest.main()
