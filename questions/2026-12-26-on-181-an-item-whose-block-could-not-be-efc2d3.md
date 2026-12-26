---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-26"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-26-on-181-an-item-whose-block-could-not-be-efc2d3.md"
---
## Question
On #181, an item whose block could not be written keeps its full reasons on its line in the order's issue. Bug-hunter found a trap in that: if those full lines push the order past GitHub's limit, the sequencer stops editing bodies, so the block is never retried, the line stays long, and the order stays out of date even though it would fit with that line short. What should such an item's line hold?
Inquisitor: a person must decide this (required by bug-hunter).
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Always the short line
