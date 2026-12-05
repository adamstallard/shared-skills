#!/bin/sh
# The inquisitor's post hook, run before a Bash call or a GitHub or Linear
# MCP call in Claude Code. It blocks a post holding a question that
# `inquisitor.py vet` did not pass: vet's first call checks a question,
# its second records a verdict. The hook blocks a question with no
# verdict, or with one its place in the post does not allow, such as an
# ask verdict on a question listed as deferred. The work is in
# post_hook.py.
#
# Every payload goes to Python, with no shell pattern tried first: a
# pattern on the payload's JSON text cannot see a gh that the shell joins
# from pieces, such as g''h.
#
# The hook guards against honest mistakes, not against someone trying to
# get past it, so it blocks only a call that clearly posts. post_hook.py
# decides that. Once it has decided, it always exits 0, or 3 to block,
# which this script turns into the 2 Claude Code reads. A block is not 2
# there because Python itself exits 2 when it cannot open its script, and
# that must not block. So any other exit means Python stopped before
# deciding whether the call posts. Then, as when Python 3.11 or newer is
# missing, nothing shows the call posts: the call goes through and the
# user is warned.
#
# Usage: check-post.sh   payload on stdin

# Claude Code shows a systemMessage on standard output to the user. The
# line is JSON written with no escaping, so a message must hold no double
# quote or backslash.
warn() {
  echo "{\"systemMessage\": \"inquisitor: $1\"}"
  exit 0
}
# The hook's modules need 3.11: they import typing.NotRequired.
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1 \
  || warn "python3 3.11 or newer is missing, so this post was not checked; the inquisitor needs python3 3.11 or newer: install it."
# dash takes `cd ""` as the current folder, so cd runs only after dirname
# succeeds.
here=$({ dir=$(dirname -- "$0") && CDPATH= cd -P -- "$dir"; } 2>/dev/null && pwd -P) \
  || warn "the post hook cannot find its folder, so this post was not checked."
python3 -I "$here/post_hook.py"
status=$?
case $status in
  0) exit 0 ;;
  3) exit 2 ;;
esac
warn "the post hook stopped (exit $status) before it could tell whether this call posts, so it was not checked."
