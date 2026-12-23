---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-23"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-23-bug-hunter-reached-its-three-iteration-c-c659b8.md"
---
## Question
Bug-hunter reached its three-iteration cap on pull request 167's implementation (spec-check follows Builds on lines from direct lines). It fixed 9 bugs, and the work is staged, not committed. Cause 1 of 3: the fixes of its third iteration were never read by a finder. They changed how spec-check decides that the tree already holds a merged dependency: it now counts as held when the tree's archive has that change with the same deltas. Each earlier round of fixes in this code had bugs of its own. What should happen?
Inquisitor: a person must decide this (required by bug-hunter).
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> New run
