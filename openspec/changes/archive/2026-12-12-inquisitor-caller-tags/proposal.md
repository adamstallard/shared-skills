# Inquisitor: caller-named tags

## Why

The inquisitor tags each posted question with one person who has write
access to what it concerns. The reach skill, specified on the open branch
`spec/reach-enfold`, asks its approvers through the inquisitor before it
tries a new kind of outreach, such as a referral program. An approver may
have no write access, so they would never be tagged and their answer
service would never show them the question.

## What Changes

- A skill that requires a question may name whom the question tags, with
  or without write access. Filter 1 still counts only answers from people
  with write access.

## Impact

- Open pull request #128 (Igor-worker mode, a draft) also modifies the
  answer-service requirement *Each item of a bot's message reaches the
  person its tag line mentions*, so whichever merges second restates it
  with both edits. #128 also lets the question of an Igor worker, an agent that
  igor runs, name a requiring skill, and adds a rule that tags such a
  question as *A question in a post tags one person who can decide, if
  there is one* would. Whichever merges second says whether a worker's
  question tags the people its skill names.
