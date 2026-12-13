# spec-check mechanisms

## Why

spec-check runs one consistency read per review round, and the author of the
change amends each finding on its own. When many findings share one cause, such as a
mechanism built as exceptions to another rule, amending them one at a time
leaves the cause in place, and the next round finds more of the same.

## What Changes

- The consistency read ends by grouping its findings by mechanism. A
  mechanism behind three or more findings gets a finding of its own.
  `sign`, the command that prints a commit's `Spec-check:` value, checks
  that finding's form and counts it as open until the change drops the
  mechanism or a person decides to keep it.
