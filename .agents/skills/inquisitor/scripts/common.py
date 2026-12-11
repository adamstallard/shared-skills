"""What every module of the inquisitor script shares: the JSON version, the
error a command that is not built raises, and the paths the specs fix.

Standard library only.
"""

import json
import os
import sys
from pathlib import Path
from typing import Any, NoReturn

# The helper that finds inquisitor.json, shared with linear-app so both find
# the file by one rule, is in .agents/lib/config-home/. parents[3] of this
# file is .agents/; resolve() follows an installed skill's symlink back to
# the clone that holds it.
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib" / "config-home"))
from config_home import inquisitor_config_path  # noqa: E402

# Every JSON object a command prints, or the answer service's core
# replies with, carries "version": VERSION. igor reads what branch-search,
# miss-check and file-answer print, so changing the shape of any of those
# three means a new version and the agreement of igor's maintainers.
VERSION = 1

# Exit codes. 0: done. 1: refused, the message says why. 2: usage error
# (argparse). 3: the command, or the part of it asked for, is not built.
EXIT_REFUSED = 1
EXIT_NOT_BUILT = 3


class NotBuilt(Exception):
    """Raised by a command, or a part of one, that is not written yet. The
    argument `what` names it. inquisitor.py prints the message on standard
    error and exits EXIT_NOT_BUILT; the answer service's core returns it as
    an error response."""

    def __init__(self, what: str) -> None:
        super().__init__(f"{what} is not built")
        self.what = what


class Refused(Exception):
    """A command refusing its input. Every command raises it before writing
    anything; the CLI prints the message to stderr as is and exits
    EXIT_REFUSED."""


def config_path() -> Path:
    """`${XDG_CONFIG_HOME:-$HOME/.config}/shared-skills/inquisitor.json`
    (inquisitor spec: *The inquisitor's configuration is found under the XDG
    config home*)."""
    return inquisitor_config_path()


def state_home() -> Path:
    """`${XDG_STATE_HOME:-$HOME/.local/state}`."""
    value = os.environ.get("XDG_STATE_HOME")
    return Path(value) if value else Path.home() / ".local" / "state"


def verdicts_dir() -> Path:
    """Where the second call keeps verdict records (inquisitor spec: *The two
    calls' files and records stay private*)."""
    return state_home() / "inquisitor" / "verdicts"


def service_state_dir() -> Path:
    """The answer service's state folder (answer-service spec: *The state
    folder is under the XDG state home*)."""
    return state_home() / "inquisitor" / "answer-service"


def igor_run() -> str | None:
    """`worker` or `igor` when IGOR_RUN has exactly that value, else None
    (inquisitor spec: *The script tells an Igor's run by IGOR_RUN*)."""
    value = os.environ.get("IGOR_RUN")
    return value if value in ("worker", "igor") else None


def print_json(obj: Any) -> None:
    """Print one JSON object on one line to stdout."""
    sys.stdout.write(json.dumps(obj, ensure_ascii=False, sort_keys=False) + "\n")


def refuse(message: str) -> NoReturn:
    raise Refused(message)
