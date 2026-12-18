---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-18"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-18-both-of-reach-s-scoped-bug-hunter-runs-1-7e9d3e.md"
---
## Question
Both of reach's scoped bug-hunter runs (#136) hit the 3-iteration cap again. No finder pass has read the last fixes: comment_in and the Unicode-aware trim in kind_field (run 1), and the days() rewrite plus lesson and window_end (run 2, also not mutation-tested). They are real code paths that decide windows and which comments count. What now?
Inquisitor: a person must decide this (required by bug-hunter).
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> One run scoped to them (Recommended)
