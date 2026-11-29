"""The answer service's host commands and requests: the relay skills'
scripts (github-app, linear-app, discord-bot), the inquisitor's own
commands, the keychain, and requests to Linear's GraphQL API made with the
person's key.

run() takes an argument vector and uses no shell. Callers pass a command's
text, such as a post body, on standard input or in a private file they
write, never in its arguments (answer-service spec: *A relay post is posted
by a host command, unvetted*). Tests replace run() and linear().

Standard library only.
"""

import json
import subprocess
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

SKILLS = Path(__file__).resolve().parents[3]
SCRIPT = Path(__file__).resolve().parents[1] / "inquisitor.py"
LINEAR_API = "https://api.linear.app/graphql"
KEYCHAIN_SERVICE = "inquisitor-linear"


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


def keychain_get(account: str) -> str | None:
    """The person's Linear API key from the system keychain, held in memory
    only (answer-service spec: *The person's Linear key reaches the service
    only from the keychain*), or None when there is none."""
    if sys.platform == "darwin":
        done = run(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", account, "-w"])
    else:
        done = run(["secret-tool", "lookup", "service", KEYCHAIN_SERVICE, "account", account])
    key = done.out.strip()
    return key if done.code == 0 and key else None


def keychain_command(account: str) -> str:
    """The command the person runs in their own terminal to store their
    Linear API key."""
    if sys.platform == "darwin":
        return f"security add-generic-password -s {KEYCHAIN_SERVICE} -a {account} -w"
    return f"secret-tool store --label {KEYCHAIN_SERVICE} service {KEYCHAIN_SERVICE} account {account}"


def linear(query: str, variables: dict[str, Any], key: str) -> tuple[dict[str, Any] | None, str]:
    """One GraphQL request to Linear with the person's key, sent in a
    header by this process, never in a command's arguments. Callers put any
    text in variables, never in the query, so text cannot change the query
    itself. Returns the data, or None and why."""
    body = json.dumps({"query": query, "variables": variables}).encode()
    req = urllib.request.Request(LINEAR_API, data=body, method="POST",
                                 headers={"Content-Type": "application/json", "Authorization": key})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            value: Any = json.loads(resp.read().decode())
    except urllib.error.HTTPError as e:
        return None, f"Linear answered {e.code}"
    except (urllib.error.URLError, OSError, ValueError) as e:
        return None, f"Linear could not be reached: {e}"
    if not isinstance(value, dict):
        return None, "Linear's answer was not JSON"
    obj = cast(dict[str, Any], value)
    errors = obj.get("errors")
    if errors:
        return None, f"Linear refused the request: {json.dumps(errors)[:300]}"
    data = obj.get("data")
    return (cast(dict[str, Any], data), "") if isinstance(data, dict) else (None, "Linear sent no data")
