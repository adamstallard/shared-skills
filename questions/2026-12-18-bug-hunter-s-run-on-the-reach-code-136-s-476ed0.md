---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-18"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-18-bug-hunter-s-run-on-the-reach-code-136-s-476ed0.md"
---
## Question
Bug-hunter's run on the reach code (#136) stopped at its cap with two root causes. First: the script decides whether a comment means 'I want to help' with a regex (joins() in reach_model.py), which caused 3 of the 20 bugs, and new phrasings will keep slipping past it. How should reach decide it?
Inquisitor: a person must decide this (required by bug-hunter).
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Agent judges (Recommended)
