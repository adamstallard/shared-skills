#!/bin/sh
# prose's first-write gate, run before a tool call: blocks every file write
# (Write, Edit, MultiEdit, NotebookEdit, any file) and GitHub post in a
# session until prose.py has printed its rules there (its start, check or
# sign call). The work is
# in prose.py (hook-gate), which gets every payload hook.json's matcher sends
# here: file-writing tools, Bash and GitHub MCP tools. A shell pattern on the
# JSON text would miss a gh the shell joins, such as g''h.
#
# It fails open: the message reaches the agent only when prose.py exits 2
# with one, so a missing python3, a crash or an unreadable state directory
# lets the call through, silently.
here=$(CDPATH= cd -P -- "$(dirname -- "$0")" 2>/dev/null && pwd -P) || exit 0
out=$(python3 "$here/prose.py" hook-gate 2>/dev/null)
code=$?
if [ "$code" -eq 2 ] && [ -n "$out" ]; then
  printf '%s\n' "$out" >&2
  exit 2
fi
exit 0
