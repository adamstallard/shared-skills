---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-18"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-18-in-145-gh-shell-hand-backs-a-hand-back-t-4a98b0.md"
---
## Question
In #145 (gh-shell hand-backs), a hand-back the hook cannot judge, such as `echo done && gh pr ready 7`, only gets a note after the call, so nothing stops an agent repeating that form. Should the hook instead block such a hand-back before the call, with the note's reason, so the agent must rerun the gh call alone?
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Block before the call (Recommended)
