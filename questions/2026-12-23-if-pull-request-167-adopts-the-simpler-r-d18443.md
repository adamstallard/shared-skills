---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-23"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-23-if-pull-request-167-adopts-the-simpler-r-d18443.md"
---
## Question
If pull request 167 adopts the simpler rule for merged dependencies, spec-check uses the pull request's copy of a merged change even when main's copy was edited after the merge, and says nothing. Every change now open on main that could be compared had been edited after its first merge, so this will happen. Should spec-check report a non-blocking note when the two copies differ, saying the pull request's copy was used and to merge main if behind, or to name the later pull request that edited the change? The agent estimates about 5 lines and one scenario; it is not built.
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Add the note
