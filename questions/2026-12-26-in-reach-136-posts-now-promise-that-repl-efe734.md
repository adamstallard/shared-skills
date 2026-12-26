---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-26"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-26-in-reach-136-posts-now-promise-that-repl-efe734.md"
---
## Question
In reach (#136), posts now promise that replying "stop" ends them. Bug-hunter found places where reach never reads that reply: (1) an attempt whose `reach` label someone removed, and (2) a pull request review or a comment on a line of code. Also, (3) reach does not read closed join issues, so its replies in join issues leave the promise out. Which of these should reach start reading?
Inquisitor: a person must decide this (required by bug-hunter).
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> All three
