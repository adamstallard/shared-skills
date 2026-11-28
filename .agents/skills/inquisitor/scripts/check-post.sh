#!/bin/sh
# The inquisitor's post hook, run before a Bash call or a GitHub or Linear
# MCP call in Claude Code. It blocks a post holding a question that
# `inquisitor.py vet` did not pass: vet's first call checks a question,
# its second records a verdict, and the hook blocks a question whose
# verdict is missing or does not fit where the post asks it. The work is
# in inquisitor.py (hook-post).
#
# Every payload goes to Python, with no shell pattern tried first: a
# pattern on the payload's JSON text cannot see a gh that the shell joins
# from pieces, such as g''h.
#
# Python decides whether the call posts. When it exits with anything but
# 0 (let through) or 2 (block), or this script cannot find its own folder,
# the call is blocked, since a published post cannot be taken back.
# Without python3, nothing can tell whether the call posts at all. The
# hook guards against honest mistakes, not against someone trying to get
# past it, so then it lets the call through and warns the user.
#
# Usage: check-post.sh   payload on stdin
fail() {
  echo "inquisitor: blocked this call, since the post hook failed ($1) and what it posts cannot be checked." >&2
  exit 2
}
if ! command -v python3 >/dev/null 2>&1; then
  # Claude Code shows a systemMessage to the user. The message holds no
  # double quote or backslash, so this line is valid JSON with no escaping.
  echo '{"systemMessage": "inquisitor: python3 is missing, so this post was not checked; the inquisitor needs python3: install it."}'
  exit 0
fi
here=$(CDPATH= cd -P -- "$(dirname -- "$0")" 2>/dev/null && pwd -P) || fail "its folder cannot be found"
python3 -I "$here/inquisitor.py" hook-post
status=$?
case $status in
  0|2) exit $status ;;
esac
fail "exit $status"
