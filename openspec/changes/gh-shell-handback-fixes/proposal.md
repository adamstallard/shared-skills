# gh-shell hand-back fixes

## Why

gh-shell uses three separate word filters to decide whether a command
holds a hand-back, whether a hook may trust what the command printed to
name its pull request, and whether to give a reason. The filters
disagree, so spec-check's hook lets through hand-backs that name their
pull request and repository (issues #141, #142 and #143).

## What Changes

- gh-shell finds a hand-back in every gh call. It judges whether a hook
  may trust the command's output to name the hand-back's pull request by
  one list of what may stand beside it. spec-check's hook blocks, before
  the call, every hand-back gh-shell finds and does not judge, and tells
  the agent gh-shell's reason.
