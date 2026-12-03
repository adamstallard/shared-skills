#!/bin/sh
# The inquisitor's picker hook, run before an AskUserQuestion call in Claude
# Code: blocks a question that `inquisitor.py vet`, called twice for it, did
# not record as ask. The work is in inquisitor.py (hook-ask). This script
# fails open: only exit 2 from Python blocks the call; anything else, a
# crash included, lets it through.
#
# Usage: check-ask.sh   payload on stdin
# cd runs only after dirname succeeds. Otherwise dash would run `cd ""`, stay
# in the current folder, and Python would exit 2 for want of inquisitor.py.
here=$({ dir=$(dirname -- "$0") && CDPATH= cd -P -- "$dir"; } 2>/dev/null && pwd -P) || exit 0
python3 -I "$here/inquisitor.py" hook-ask
[ $? -eq 2 ] && exit 2
exit 0
