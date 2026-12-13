# gh-shell hand-backs

## Why

The shared library `.agents/lib/gh-shell/` decides whether a tool call hands
a pull request back to a reviewer, and which pull request it names, but no
spec of its own describes it. spec-check's and the inquisitor's specs each
restated parts of that definition, in words that disagreed with each other.

## What Changes

- A new capability, `gh-shell`, defines once, as the code does today, a
  hand-back and a judged command: one whose output a hook may trust to
  name the hand-back's pull request. spec-check's and prose's hooks use
  gh-shell, and spec-check's and the inquisitor's requirements cite it.
