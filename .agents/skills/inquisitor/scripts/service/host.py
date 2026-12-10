"""The answer service's host commands: the relay skills' scripts
(github-app, linear-app, discord-bot) and the inquisitor's own commands.
The service also reads Linear through linear-app's script.

run() takes an argument vector and uses no shell. Callers pass a command's
text, such as a post body, on standard input or in a private file they
write, never in its arguments (answer-service spec: *A relay post is posted
by a host command, unvetted*). A Linear query and its variables are not
such text: linear-app's `query` takes them as arguments. Tests replace
run() and linear().

Standard library only.
"""

import json
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

SKILLS = Path(__file__).resolve().parents[3]
SCRIPT = Path(__file__).resolve().parents[1] / "inquisitor.py"


@dataclass(frozen=True)
class Done:
    code: int
    out: str
    err: str


def run(argv: list[str], stdin: str | None = None, timeout: float = 120) -> Done:
    """Run argv with no shell. Returns code 127 when it cannot start or
    times out."""
    try:
        done = subprocess.run(argv, input=stdin, capture_output=True, text=True, timeout=timeout)
    except (OSError, subprocess.SubprocessError) as e:
        return Done(127, "", str(e))
    return Done(done.returncode, done.stdout, done.stderr)


def skill(name: str, script: str, args: list[str], stdin: str | None = None) -> Done:
    """Run a sibling skill's script, such as discord-bot's discord_bot.py."""
    return run([sys.executable, "-I", str(SKILLS / name / "scripts" / script), *args], stdin)


def skill_json(name: str, script: str, args: list[str],
               stdin: str | None = None) -> tuple[dict[str, Any] | None, str]:
    """A skill command's JSON result when it says ok, else None and why."""
    done = skill(name, script, args, stdin)
    try:
        value: Any = json.loads(done.out) if done.out.strip() else None
    except ValueError:
        value = None
    if isinstance(value, dict):
        obj = cast(dict[str, Any], value)
        if obj.get("ok") is True:
            return obj, ""
        error = obj.get("error")
        if isinstance(error, str):
            return None, error
    return None, (done.err.strip() or f"{name} exited {done.code}")


def inquisitor(args: list[str], stdin: str | None = None) -> Done:
    """Run the inquisitor's own script, such as `log --service`."""
    return run([sys.executable, "-I", str(SCRIPT), *args], stdin)


def linear(query: str, variables: dict[str, Any], relay: str | None) -> tuple[dict[str, Any] | None, str]:
    """One GraphQL query to Linear as the Linear relay identity, through
    linear-app's `query`, so the relay's token stays inside linear-app
    (answer-service spec: *The answer service reads GitHub as the person,
    and Linear and Discord as their relays*). Callers put values such as a
    team key in variables, never in the query text, so no value can rewrite
    the query.
    Returns the data, or None and why."""
    if not relay:
        return None, "no Linear relay is configured"
    result, why = skill_json("linear-app", "linear_app.py",
                             ["--identity", relay, "query", "--query", query,
                              "--variables", json.dumps(variables)])
    if result is None:
        return None, why
    data = result.get("data")
    return (cast(dict[str, Any], data), "") if isinstance(data, dict) else (None, "Linear sent no data")
