---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-23"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-23-bug-hunter-s-second-run-on-pull-request-826cde.md"
---
## Question
Bug-hunter's second run on pull request 167's implementation fixed 6 more bugs and reached its cap again, with one cause left. The case: a dependency's pull request is still open, but the checked branch already holds that change archived (the branch was cut from a pull request that archived its own change before merging). The code treats such a dependency half as already applied and half as still to apply, and that one block needed fixes in three iterations. Three low findings remain in it. In each, exit codes are right and only a non-blocking note is missing: the note that one change's version of a requirement was left out when an unrelated change overwrote it. Bug-hunter's fix is to treat such a dependency exactly like a merged one: its result is in the branch, so it is never archived again. A trial removed about 20 lines. It needs one sentence added to the approved spec, and that note would then not appear for these dependencies, as it already does not for merged ones. What should happen?
Inquisitor: a person must decide this (required by bug-hunter).
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Fix it now
