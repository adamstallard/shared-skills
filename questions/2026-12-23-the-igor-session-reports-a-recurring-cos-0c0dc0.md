---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-23"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-23-the-igor-session-reports-a-recurring-cos-0c0dc0.md"
---
## Question
The Igor session reports a recurring cost in the prose skill. A cold read covers every changed passage whole, and every finding must be fixed or kept by a person. But a commit often carries text it did not write and must not change: a MODIFIED requirement in an OpenSpec delta repeats main's sentences, and a copy of another open change's requirement must match it word for word. On igor pull request 228, cold reads of main's own sentences gave 13 to 16 findings each; fixing them made the copies drift from main, and the consistency read pushed sentences back. On igor pull request 150, 9 findings in another change's text meant the commit could not be signed. Should prose report findings in carried text separately, for whoever owns that text, without blocking the signature, and with the commit not allowed to reword them?
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Neither option as offered: ignore carried text. Its findings do not block the commit and are not collected or routed; the text is fixed the next time prose runs on its source document.
