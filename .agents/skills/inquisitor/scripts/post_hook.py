#!/usr/bin/env python3
"""The post hook's entry point, run by check-post.sh with Claude Code's
PreToolUse payload on standard input (inquisitor spec: *The post hook vets
what the shared post reader returns*).

The hook blocks only a call that clearly posts. So it first decides
whether the call posts, importing nothing but the shared post reader, so
that little can crash before the decision: hooks pulls in many modules,
and on an unsuitable Python its import fails. Once the call posts, run
imports hooks, which checks the questions in the posts. A crash while
deciding lets the call through with a warning to the user, since nothing
shows the call posts. Once the decision is that the call posts, a crash
blocks it, since its posts cannot be checked.

run returns 0 to let the call through, printing any warning as a
systemMessage on standard output, which Claude Code shows the user, or 2
to block it, with the reasons on standard error, which Claude Code shows
the model. Run as a script, it exits 0, or BLOCK for a block.

Standard library only.
"""

import json
import sys
from pathlib import Path
from typing import Any, cast

# `python3 -I` leaves the script's own folder off sys.path, so put it back
# for the hooks module, which run imports. The shared post reader lives in this repository's
# .agents/lib/gh-shell/, three folders above scripts/.
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib" / "gh-shell"))
import post_reader  # noqa: E402


def decide(raw: str) -> post_reader.Result:
    """What the call posts: NoPost for a payload that is not a JSON object,
    and otherwise what the shared post reader reads in it."""
    try:
        payload = json.loads(raw)
    except ValueError:
        return post_reader.NoPost()
    if not isinstance(payload, dict):
        return post_reader.NoPost()
    return post_reader.read_posts(cast(dict[str, Any], payload), "claude")


def run(raw: str) -> int:
    """0 to let the call through, 2 to block it."""
    try:
        result = decide(raw)
    except Exception as e:  # noqa: BLE001 - nothing shows this call posts
        print(json.dumps({"systemMessage": (
            f"inquisitor: the post hook could not tell whether this call posts "
            f"({type(e).__name__}), so it was not checked.")}))
        return 0
    if isinstance(result, post_reader.NoPost):
        return 0
    if isinstance(result, post_reader.Unreadable):
        problems = [result.why]
    else:
        try:
            import hooks
            problems = hooks.posts_problems(result)
        except BaseException as e:  # noqa: BLE001 - the call posts, so it is blocked
            problems = [f"the hook failed ({type(e).__name__}: {e}), so the post cannot be checked"]
    if not problems:
        return 0
    sys.stderr.write("inquisitor: blocked this post.\n" + "".join(f"  - {p}\n" for p in problems))
    return 2


# The exit that tells check-post.sh to block. Python itself exits 2 when it
# cannot open its script, so a block is 3 here, and the shell turns it
# into the 2 Claude Code reads.
BLOCK = 3

if __name__ == "__main__":
    sys.exit(BLOCK if run(sys.stdin.read()) == 2 else 0)
