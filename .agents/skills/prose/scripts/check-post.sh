#!/bin/sh
# prose's posting hook, run before a tool call: blocks a GitHub, Discord or
# Linear post whose body does not end with a valid prose footer. The work is in
# prose.py (hook-post). Every payload goes to Python: a shell pattern on the
# JSON text misses a gh the shell joins, such as g''h or one split by a
# backslash-newline.
#
# Usage: check-post.sh [--host <platform>]   payload on stdin
# Cursor blocks the action when a permission hook prints no valid JSON, so
# with --host cursor every path that allows the action prints Cursor's allow
# JSON.
allow() {
  case " $* " in
    *" --host cursor "*|*" --host=cursor "*) printf '{"permission":"allow"}\n' ;;
  esac
  exit 0
}
here=$(CDPATH= cd -P -- "$(dirname -- "$0")" 2>/dev/null && pwd -P) || allow "$@"
payload=$(cat)
# Python's answer when it gives one (exit 0 or 2). On any other exit, such
# as with no python3, allow lets the call through: it exits 0, printing
# Cursor's allow JSON where Cursor needs it.
out=$(printf '%s' "$payload" | python3 "$here/prose.py" hook-post "$@")
code=$?
case $code in
  0|2) [ -z "$out" ] || printf '%s\n' "$out"; exit $code ;;
esac
allow "$@"
