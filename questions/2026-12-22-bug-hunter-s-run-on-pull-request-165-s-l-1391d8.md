---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-22"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-22-bug-hunter-s-run-on-pull-request-165-s-l-1391d8.md"
---
## Question
Bug-hunter's run on pull request 165's last commit (a rename's FROM and TO lines are no citation) reported a root cause it did not act on. The sequencer's script decides which lines of a change are its own requirement headers by matching a pattern, not by using the titles the OpenSpec CLI actually read. Two rare mismatches follow, and no spec in the repository has either today: a removal written as a bullet can still cite a shorter title inside its own, and a line starting with four hashes is left out although the CLI does not read it as a requirement header. Bug-hunter recommends leaving a line out only when its title is among the titles the CLI returned for that change, which the script already holds and does not use. What should happen to it?
Inquisitor: a person must decide this (required by bug-hunter).
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Write it down
