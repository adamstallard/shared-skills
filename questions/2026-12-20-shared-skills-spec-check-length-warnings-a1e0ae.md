---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/igor"
asked: "2026-12-20"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-20-shared-skills-spec-check-length-warnings-a1e0ae.md"
---
## Question
shared-skills spec-check length warnings: bug-hunter hit its 3-iteration cap. Iteration 3's fix (new delta_headers and requirement_body in spec_check.py, which locate headers with OpenSpec's fence rule) has 3 regression tests seen red then green and a passing suite, but no finder pass. What should happen before the commit?
Inquisitor: a person must decide this (required by bug-hunter).
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> New bug-hunter run on that code
