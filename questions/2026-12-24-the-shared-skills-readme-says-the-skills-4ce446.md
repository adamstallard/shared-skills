---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-24"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-24-the-shared-skills-readme-says-the-skills-4ce446.md"
---
## Question
The shared-skills README says the skills need Python 3.9 or later, the version Apple's Command Line Tools install. On this Mac's Python 3.9.6, the prose, inquisitor and github-app scripts crash as they start. Your own `python3` is newer, so you are not affected, but someone following the README on a new Mac would be. The inquisitor's own README already asks for 3.11, and CI tests only 3.12. Which should give way, the README or the code?
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Raise it to 3.11
