#!/bin/sh
# prose's hook after a tool call: when the call handed a pull request back for
# review, tells the agent that the current-state pass is due: fixing the
# title and docs that still describe the work as unfinished (prose's SKILL.md,
# *After a hand-back*). When it created one whose body has no link line
# (`Closes #N` or `Part of #N`), says to add them. The work is in prose.py
# (hook-handback), which gets every payload: a shell pattern on the JSON text
# would miss a gh the shell joins, such as g''h, and a call it missed would
# get no note, with nothing to report it.
#
# Usage: handback-notice.sh [--host <platform>]   payload on stdin
here=$(CDPATH= cd -P -- "$(dirname -- "$0")" 2>/dev/null && pwd -P) || exit 0
# With no python3 there is no note to give.
command -v python3 >/dev/null 2>&1 || exit 0
exec python3 "$here/prose.py" hook-handback "$@"
