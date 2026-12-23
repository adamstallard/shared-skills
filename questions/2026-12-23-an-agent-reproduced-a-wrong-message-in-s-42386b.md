---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-23"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-23-an-agent-reproduced-a-wrong-message-in-s-42386b.md"
---
## Question
An agent reproduced a wrong message in spec-check on pull request 167. Pull request B is stacked on pull request A and merges into A's branch, so GitHub shows B as merged although main lacks its result. A third change, on a branch cut from main, builds on B's change. spec-check reports an error telling its author to merge main, which does nothing; merging A's branch is what clears it. The author stays blocked until A lands or they work that out. The code never reads which branch a pull request merged into, and the same message is on main today. What should pull request 167 do about it?
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Fix the message
