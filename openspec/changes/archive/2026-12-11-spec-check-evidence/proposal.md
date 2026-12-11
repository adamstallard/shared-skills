# spec-check evidence

## Why

Each entry in a decision record rests on evidence: outside docs, measurements
and citations of code at a pinned commit. Nothing checks that the evidence
still holds, so a page can vanish, or cited code can change, while the
decision it supports stands unquestioned (shared-skills issue #98).

## What Changes

- spec-check gains an `evidence` command, which checks the links behind
  each decision record entry, and a weekly workflow job, which publishes
  the command's report to one issue. Its existing consistency read gains a
  step that reads whether each piece of evidence still says what its entry
  claims.
