#!/bin/sh
# spec-check's hand-back hook, run before and after a tool call: while an
# OpenSpec change at a pull request's head has no recorded consistency read,
# it blocks handing the pull request back for review, and after a hand-back
# it makes the pull request a draft again. The work is in handback.py, which gets every payload: a shell
# pattern on the JSON text would miss a gh the shell joins, such as g''h, and
# let that hand-back through unjudged.
#
# Usage: check-handback.sh [--host <platform>]   payload on stdin
# Cursor blocks the action when a permission hook prints no valid JSON, so
# every path that allows the action before it runs prints Cursor's allow JSON.
allow() {
  case " $* " in
    *" --host cursor "*|*" --host=cursor "*)
      case "$payload" in
        *'"postToolUse"'*|*'"afterShellExecution"'*|*'"afterMCPExecution"'*) ;;
        *) printf '{"permission":"allow"}\n' ;;
      esac ;;
  esac
  exit 0
}
payload=
here=$(CDPATH= cd -P -- "$(dirname -- "$0")" 2>/dev/null && pwd -P) || allow "$@"
payload=$(cat)
# Python's answer when it gives one (exit 0 or 2). On any other exit, such
# as with no python3, allow lets the call through: it exits 0, printing
# Cursor's allow JSON where Cursor needs it.
out=$(printf '%s' "$payload" | python3 "$here/handback.py" "$@")
code=$?
case $code in
  0|2) [ -z "$out" ] || printf '%s\n' "$out"; exit $code ;;
esac
allow "$@"
