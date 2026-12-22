---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-22"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-22-spec-check-s-rule-says-a-change-needs-a-c53e56.md"
---
## Question
spec-check's rule says a change needs a Builds on line when it relies on a requirement that another open change adds. The new check would flag a change that cites such a requirement by title with no line. Measured on igor's 33 open changes: 58 pairs cite with no line, 16 of them cite each other, and if every cited change got a line, 15 changes would end up building on themselves through others, so full compliance is impossible. The other spec-check change you asked for makes a loop in Builds on lines an error. The sequencer already orders a change after one it cites. Does a change that only cites a requirement need a Builds on line?
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> No line for a citation
