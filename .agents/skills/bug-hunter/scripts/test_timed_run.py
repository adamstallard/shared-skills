#!/usr/bin/env python3
"""Tests for timed-run.py, the time limit every test run of the skill goes through.

It needs only the standard library. Run it with:

    python3 test_timed_run.py

The cleanup tests run a command that starts a grandchild, as a test runner
started from a shell does, and writes the grandchild's pid to a file, so the
test can check that nothing is left running afterwards.
"""

from __future__ import annotations

import importlib.util
import os
import pathlib
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
RUNNER = HERE / "timed-run.py"
PY = shlex.quote(sys.executable)
LOOP = f"{PY} -c 'while True: pass'"
DEAF = f"{PY} -c 'import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(300)'"


def load_runner():  # type: ignore[no-untyped-def]
    spec = importlib.util.spec_from_file_location("timed_run", RUNNER)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


class TimedRunTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = pathlib.Path(tempfile.mkdtemp(prefix="bh-timed-run-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.pidfile = self.tmp / "grandchild.pid"

    def spawning(self, grandchild: str, then: str = "wait") -> list[str]:
        """A shell that starts a grandchild in the background, records its pid, then runs `then`."""
        return ["sh", "-c", f"{grandchild} & echo $! > {shlex.quote(str(self.pidfile))}; {then}"]

    def run_runner(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-I", str(RUNNER), *args],
            capture_output=True, text=True, timeout=60,
        )

    def grandchild(self) -> int:
        return int(self.pidfile.read_text().strip())

    def assert_gone(self, pid: int) -> None:
        deadline = time.monotonic() + 5
        while alive(pid) and time.monotonic() < deadline:
            time.sleep(0.05)
        if alive(pid):
            os.kill(pid, signal.SIGKILL)
            self.fail(f"process {pid} was left running")

    def test_a_command_in_time_passes_its_exit_code_through(self) -> None:
        result = self.run_runner("10", "--", "sh", "-c", "echo out; exit 3")
        self.assertEqual(result.returncode, 3)
        self.assertEqual(result.stdout, "out\n")
        self.assertRegex(result.stderr, r"timed-run: exit 3 in [0-9.]+s; killed: nothing\n")

    def test_a_grace_of_zero_is_allowed(self) -> None:
        result = self.run_runner("--grace", "0", "10", "--", "true")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_success_is_exit_zero(self) -> None:
        result = self.run_runner("10", "--", "true")
        self.assertEqual(result.returncode, 0)
        self.assertIn("killed: nothing", result.stderr)

    def test_timeout_kills_a_looping_grandchild(self) -> None:
        start = time.monotonic()
        result = self.run_runner("1", "--", *self.spawning(LOOP))
        self.assertLess(time.monotonic() - start, 10)
        self.assertEqual(result.returncode, 124)
        self.assertRegex(result.stderr, r"timed-run: timed out at 1s; killed: process group \d+ \(SIGTERM\)")
        self.assert_gone(self.grandchild())

    def test_a_grandchild_that_ignores_sigterm_gets_sigkill_after_the_grace(self) -> None:
        result = self.run_runner("--grace", "0.5", "1", "--", *self.spawning(DEAF))
        self.assertEqual(result.returncode, 124)
        self.assertIn("(SIGKILL after 0.5s)", result.stderr)
        self.assert_gone(self.grandchild())

    def test_a_process_left_running_by_a_finished_command_is_killed(self) -> None:
        result = self.run_runner("10", "--", *self.spawning(LOOP, then="exit 0"))
        self.assertEqual(result.returncode, 0)
        self.assertRegex(result.stderr, r"exit 0 in [0-9.]+s; killed: process group \d+ \(SIGTERM\)")
        self.assert_gone(self.grandchild())

    def test_the_runner_interrupted_kills_the_group(self) -> None:
        # Whatever stops the runner, such as an outer timeout, signals it.
        runner = subprocess.Popen(
            [sys.executable, "-I", str(RUNNER), "60", "--", *self.spawning(LOOP)],
            stderr=subprocess.PIPE, text=True,
        )
        deadline = time.monotonic() + 10
        while not (self.pidfile.exists() and self.pidfile.read_text().strip()):
            self.assertLess(time.monotonic(), deadline, "the grandchild never started")
            time.sleep(0.05)
        runner.send_signal(signal.SIGTERM)
        _, stderr = runner.communicate(timeout=30)
        self.assertEqual(runner.returncode, 128 + signal.SIGTERM)
        self.assertRegex(stderr, r"interrupted by SIGTERM after [0-9.]+s; killed: process group \d+")
        self.assert_gone(self.grandchild())

    def test_a_command_ended_by_a_signal_exits_128_plus_it(self) -> None:
        result = self.run_runner("10", "--", "sh", "-c", "kill -9 $$")
        self.assertEqual(result.returncode, 128 + 9)

    def test_a_missing_command_exits_127(self) -> None:
        result = self.run_runner("10", "--", str(self.tmp / "no-such-command"))
        self.assertEqual(result.returncode, 127)
        self.assertIn("command not found", result.stderr)

    def test_a_command_that_cannot_run_exits_126(self) -> None:
        script = self.tmp / "not-executable"
        script.write_text("#!/bin/sh\n")
        result = self.run_runner("10", "--", str(script))
        self.assertEqual(result.returncode, 126)

    def test_misuse_exits_125_and_runs_nothing(self) -> None:
        marker = self.tmp / "ran"
        touch = ["touch", str(marker)]
        for args in (["10", *touch], ["0", "--", *touch], ["-1", "--", *touch],
                     ["ten", "--", *touch], ["10", "--"], ["--grace", "-1", "10", "--", *touch],
                     ["--help", "--", *touch], ["-h", "10", "--", *touch]):
            with self.subTest(args=args):
                result = self.run_runner(*args)
                self.assertEqual(result.returncode, 125)
                self.assertIn("timed-run: usage", result.stderr)
                self.assertFalse(marker.exists())

    def test_a_signal_while_the_command_starts_still_clears_its_group(self) -> None:
        # The signal lands inside Popen, after the child exists and before
        # Popen returns: the driver delivers it from a wrapped Popen.
        driver = self.tmp / "driver.py"
        driver.write_text(
            "import importlib.util, os, signal, subprocess, sys\n"
            f"spec = importlib.util.spec_from_file_location('timed_run', {str(RUNNER)!r})\n"
            "module = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(module)\n"
            "real = subprocess.Popen\n"
            "def popen(*args, **kwargs):\n"
            "    proc = real(*args, **kwargs)\n"
            "    os.kill(os.getpid(), signal.SIGTERM)\n"
            "    return proc\n"
            "module.subprocess.Popen = popen\n"
            "sys.exit(module.main(sys.argv[1:]))\n"
        )
        result = subprocess.run(
            [sys.executable, "-I", str(driver), "60", "--", *self.spawning(LOOP)],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 128 + signal.SIGTERM, result.stderr)
        self.assertRegex(result.stderr, r"interrupted by SIGTERM after [0-9.]+s; killed: process group \d+")
        deadline = time.monotonic() + 5
        while not self.pidfile.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        if self.pidfile.exists() and self.pidfile.read_text().strip():
            self.assert_gone(self.grandchild())

    def test_a_leader_that_dies_just_before_the_group_is_signalled_is_not_an_error(self) -> None:
        # On macOS, killpg on a group holding only an unreaped zombie fails
        # with EPERM. The wrapped poll reports the leader alive on its first
        # call, as if it died just after clear_group's poll; the retry inside
        # signal_group then reaps it.
        runner = load_runner()
        proc = subprocess.Popen(["true"], start_new_session=True)
        time.sleep(0.3)  # exited, not reaped
        real_poll = proc.poll
        calls: list[int] = []

        def poll() -> int | None:
            calls.append(1)
            return None if len(calls) == 1 else real_poll()

        proc.poll = poll  # type: ignore[method-assign]
        real_killpg = os.killpg

        # Linux's killpg signals a zombie, so this one refuses as macOS's does.
        def killpg(pgid: int, signum: int) -> None:
            if proc.returncode is None:
                raise PermissionError
            real_killpg(pgid, signum)

        with mock.patch.object(runner.os, "killpg", killpg):
            self.assertEqual(runner.clear_group(proc, proc.pid, 1.0), "nothing")
        proc.wait()

    def test_a_command_the_os_cannot_exec_exits_126(self) -> None:
        script = self.tmp / "no-shebang"
        script.write_text("echo hi\n")
        script.chmod(0o755)
        result = self.run_runner("10", "--", str(script))
        self.assertEqual(result.returncode, 126, result.stderr)
        self.assertIn("timed-run: command cannot be run", result.stderr)

    def test_a_closed_stderr_does_not_change_the_exit_status(self) -> None:
        runner = subprocess.Popen(
            [sys.executable, "-I", str(RUNNER), "10", "--", "sh", "-c", "sleep 0.3; exit 3"],
            stderr=subprocess.PIPE,
        )
        assert runner.stderr is not None
        runner.stderr.close()
        self.assertEqual(runner.wait(timeout=30), 3)

    def test_a_process_that_outlives_sigkill_exits_125(self) -> None:
        # Nothing ordinary outlives SIGKILL, so the driver makes wait_gone
        # always say the group is still there.
        driver = self.tmp / "driver.py"
        driver.write_text(
            "import importlib.util, sys\n"
            f"spec = importlib.util.spec_from_file_location('timed_run', {str(RUNNER)!r})\n"
            "module = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(module)\n"
            "module.wait_gone = lambda proc, pgid, seconds: False\n"
            "sys.exit(module.main(sys.argv[1:]))\n"
        )
        result = subprocess.run(
            [sys.executable, "-I", str(driver), "--grace", "0", "10", "--",
             *self.spawning(LOOP, then="exit 0")],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(result.returncode, 125, result.stderr)
        self.assertRegex(result.stderr, r"timed-run: process group \d+ still has processes after SIGKILL")
        self.assert_gone(self.grandchild())

    def test_a_group_gone_between_the_grace_and_sigkill_reports_sigterm(self) -> None:
        runner = load_runner()
        proc = mock.Mock()
        with mock.patch.object(runner, "signal_group", side_effect=[True, False]), \
                mock.patch.object(runner, "wait_gone", return_value=False):
            self.assertEqual(runner.clear_group(proc, 4242, 0.0), "process group 4242 (SIGTERM)")

    def test_a_group_member_the_runner_may_not_signal_counts_as_alive(self) -> None:
        # A member running as another user refuses every signal with EPERM.
        runner = load_runner()
        proc = mock.Mock()
        with mock.patch.object(runner.os, "killpg", side_effect=PermissionError):
            self.assertTrue(runner.group_alive(4242))
            self.assertTrue(runner.signal_group(proc, 4242, signal.SIGTERM))


if __name__ == "__main__":
    unittest.main()
