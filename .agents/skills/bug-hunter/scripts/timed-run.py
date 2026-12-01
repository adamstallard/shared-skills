#!/usr/bin/env python3
"""Run one command with a time limit, and leave none of its processes behind.

    python3 -I timed-run.py [--grace SECONDS] SECONDS -- COMMAND [ARG...]

The command starts in a new session, so it and everything it starts share one
process group. At the time limit the whole group gets SIGTERM, then SIGKILL
for anything still alive after the grace period (5 seconds by default). A
command that finishes in time has its group cleared the same way, in case it
left something running in the background. A timeout set on an outer shell
kills only that shell, and the test processes it started keep running.

One line on stderr says how the command ended and what was killed:

    timed-run: exit 0 in 2.31s; killed: nothing
    timed-run: timed out at 90s; killed: process group 4242 (SIGTERM)

The exit status is the command's own, or 128 plus the signal that ended it;
124 when the time limit was reached; 125 when the runner was misused or a
process outlived SIGKILL; 126 or 127 when the command cannot be run. If the
runner itself gets SIGTERM, SIGINT or SIGHUP, it clears the group and exits
with 128 plus that signal.

A process that starts a session of its own leaves the group, and the runner
cannot see it.
"""

from __future__ import annotations

import argparse
import os
import signal
import subprocess
import sys
import time
from types import FrameType

PREFIX = "timed-run:"
EXIT_TIMEOUT = 124
EXIT_FAILED = 125
EXIT_CANNOT_RUN = 126
EXIT_NOT_FOUND = 127
POLL_SECONDS = 0.05
KILL_WAIT_SECONDS = 5.0
FORWARDED = (signal.SIGTERM, signal.SIGINT, signal.SIGHUP)


class Survived(Exception):
    """A process in the group was still alive after SIGKILL."""


# Signals the runner received, oldest first. The handler only records them,
# so a signal can never interrupt Popen or the cleanup halfway.
received: list[int] = []


def report(message: str) -> None:
    # Unbuffered and unchecked: with stderr closed, a failed write would
    # replace the command's exit status with Python's 120.
    try:
        os.write(2, f"{PREFIX} {message}\n".encode())
    except OSError:
        pass


def group_alive(pgid: int) -> bool:
    try:
        os.killpg(pgid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


def wait_gone(proc: subprocess.Popen[bytes], pgid: int, seconds: float) -> bool:
    deadline = time.monotonic() + seconds
    while True:
        proc.poll()  # reap the leader, or its zombie keeps the group alive
        if not group_alive(pgid):
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(POLL_SECONDS)


def signal_group(proc: subprocess.Popen[bytes], pgid: int, signum: int) -> bool:
    """Signal the group; False when it is empty."""
    try:
        os.killpg(pgid, signum)
    except ProcessLookupError:
        return False
    except PermissionError:
        # macOS refuses with EPERM, not ESRCH, when the group holds only the
        # leader's unreaped zombie. Reap it and ask again.
        proc.poll()
        try:
            os.killpg(pgid, signum)
        except ProcessLookupError:
            return False
        except PermissionError:
            return True
    return True


def clear_group(proc: subprocess.Popen[bytes], pgid: int, grace: float) -> str:
    """Kill everything left in the group; say what that took."""
    proc.poll()
    if not signal_group(proc, pgid, signal.SIGTERM):
        return "nothing"
    if wait_gone(proc, pgid, grace):
        return f"process group {pgid} (SIGTERM)"
    if not signal_group(proc, pgid, signal.SIGKILL):
        return f"process group {pgid} (SIGTERM)"
    if wait_gone(proc, pgid, KILL_WAIT_SECONDS):
        return f"process group {pgid} (SIGKILL after {grace:g}s)"
    raise Survived(f"process group {pgid} still has processes after SIGKILL")


def exit_status(returncode: int) -> int:
    return 128 - returncode if returncode < 0 else returncode


def on_signal(signum: int, frame: FrameType | None) -> None:
    received.append(signum)


def parse(argv: list[str]) -> tuple[float, float, list[str]]:
    if "--" not in argv:
        report("usage: timed-run.py [--grace SECONDS] SECONDS -- COMMAND [ARG...]")
        sys.exit(EXIT_FAILED)
    split = argv.index("--")
    parser = argparse.ArgumentParser(prog="timed-run.py", exit_on_error=False)
    parser.add_argument("--grace", type=float, default=5.0)
    parser.add_argument("seconds", type=float)
    try:
        args = parser.parse_args(argv[:split])
    except (argparse.ArgumentError, SystemExit):
        report("usage: timed-run.py [--grace SECONDS] SECONDS -- COMMAND [ARG...]")
        sys.exit(EXIT_FAILED)
    seconds: float = args.seconds
    grace: float = args.grace
    command = argv[split + 1 :]
    if not command or not seconds > 0 or not grace >= 0:
        report("usage: SECONDS must be above 0, --grace at least 0, and COMMAND given")
        sys.exit(EXIT_FAILED)
    return seconds, grace, command


def main(argv: list[str]) -> int:
    seconds, grace, command = parse(argv)
    for signum in FORWARDED:
        signal.signal(signum, on_signal)
    start = time.monotonic()
    try:
        proc = subprocess.Popen(command, start_new_session=True)
    except FileNotFoundError:
        report(f"command not found: {command[0]}; killed: nothing")
        return EXIT_NOT_FOUND
    except OSError as error:
        report(f"command cannot be run: {command[0]}: {error.strerror}; killed: nothing")
        return EXIT_CANNOT_RUN
    pgid = proc.pid
    deadline = start + seconds
    try:
        while True:
            if received:
                name = signal.Signals(received[0]).name
                killed = clear_group(proc, pgid, grace)
                report(f"interrupted by {name} after {time.monotonic() - start:.2f}s; killed: {killed}")
                return 128 + received[0]
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                killed = clear_group(proc, pgid, grace)
                report(f"timed out at {seconds:g}s; killed: {killed}")
                return EXIT_TIMEOUT
            try:
                returncode = proc.wait(timeout=min(POLL_SECONDS, remaining))
                break
            except subprocess.TimeoutExpired:
                continue
        elapsed = time.monotonic() - start
        killed = clear_group(proc, pgid, grace)
        status = exit_status(returncode)
        report(f"exit {status} in {elapsed:.2f}s; killed: {killed}")
        return status
    except Survived as survived:
        report(f"{survived}")
        return EXIT_FAILED


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
