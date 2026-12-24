---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-24"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-24-pull-request-169-makes-prose-s-posting-h-6e89e7.md"
---
## Question
Pull request #169 makes prose's posting hook let through `gh api` writes to GitHub's git data (blobs, trees, commits, refs), since they post nothing. One form is hard to recognise: a command with an unquoted `$(...)` before the endpoint, such as `gh api -X POST -f sha=$(git rev-parse HEAD) repos/o/r/git/refs`. The code that handles it needed three rounds of bug-hunter fixes, and two rarer shapes are still blocked by mistake. No real post gets through because of it. In about 87,500 real commands from this machine, none needed that code; writing the endpoint first avoids the block. What should happen to it?
Inquisitor: a person must decide this (required by bug-hunter).
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Drop that code
