---
repository: "adamstallard/shared-skills"
asked_from: "adamstallard/shared-skills"
asked: "2026-12-19"
answered_by: "adamstallard"
authority: "decision"
recorded_in: "questions/2026-12-19-a-prose-cold-read-of-the-new-github-app-99b97f.md"
---
## Question
A prose cold read of the new github-app test (spec PR for the bot file) found that the test under the tag `@scenario github-app: The bot file is reused only for the same App` passed a second, separate config instead of changing the identity's App ID. The agent fixed that code: the test now sets the identity's App ID to 456 and reruns with the same config. But prose counts the finding as unfixed, because the finding sits on the tag line itself, which must copy the scenario name exactly and cannot change. Keep the tag line as is, with the finding marked kept because the code under it was fixed?
Inquisitor: a person must decide this (required by prose).
Recorded: adamstallard/shared-skills questions branch (public)
## Answer
> Keep as is
