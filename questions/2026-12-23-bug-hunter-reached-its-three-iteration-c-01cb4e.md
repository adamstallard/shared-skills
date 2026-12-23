---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-23"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-23-bug-hunter-reached-its-three-iteration-c-01cb4e.md"
---
## Question
Bug-hunter reached its three-iteration cap on pull request 167's implementation (spec-check follows Builds on lines from direct lines). It fixed 9 bugs, and the work is staged, not committed. Cause 2 of 3: a rare wrong answer remains. Three changes have all merged: seats, rooms on it, and slots on rooms. seats adds a requirement and slots removes it. The checked branch lacks slots' result, and its proposal lists slots and then an open change that builds on seats. spec-check exits 0 and says to remove the slots line, where it should say to merge main. Listing the open change first gives the right answer. The cause is that a merged dependency's lines are not followed, as the approved spec says, so nothing tells spec-check that slots came after seats. Bug-hunter's fix is to read a merged dependency's lines for ordering only, which may need a change to the approved spec. What should happen?
Inquisitor: a person must decide this (required by bug-hunter).
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Write it down, but not as an issue: the fix is declined. Record the case, why the wrong answer is accepted and why the fix lost in the Rationale entry of the requirement A merged dependency's lines are not followed in spec-check's decision record, on pull request 167, with the reproduction as a test of the current answer.
