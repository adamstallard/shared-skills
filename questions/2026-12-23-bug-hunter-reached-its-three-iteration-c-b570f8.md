---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-23"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-23-bug-hunter-reached-its-three-iteration-c-b570f8.md"
---
## Question
Bug-hunter reached its three-iteration cap on pull request 167's implementation (spec-check follows Builds on lines from direct lines). It fixed 9 bugs, and the work is staged, not committed. Cause 3 of 3: four mutation survivors in the function that archives the chain were never judged. A survivor is a deliberate one-line break of the code that no test caught, so each is probably a gap in the tests. The lines they sat on have changed since. What should happen?
Inquisitor: a person must decide this (required by bug-hunter).
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> New run
