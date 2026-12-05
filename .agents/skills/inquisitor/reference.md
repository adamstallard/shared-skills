# Inquisitor: specific cases

SKILL.md holds what every task needs. Read a section here when its case
comes up.

## What ends a question round

- A hand-back to a person ends a round, as spec-check's SKILL.md defines
  one: a pull request opened or marked ready, a review requested. With a
  person in the session, so does each end of your turn; with none, the
  end of your run.
- A push to a draft pull request that requests no review ends no round.
- A subagent's result ends no round, since no person receives it. A
  question in it that blocked none of the subagent's steps, and blocks
  none of yours, waits for the end of your own round, with your
  questions.

## Where a question may go

- **With a person in the session**, a Linear team or Discord channel
  is too wide when someone who can read it cannot read the question's
  repository: ask through the picker instead.
- **Outside any git repository**, ask a question about an organization
  only through the picker, and post it nowhere.
- **With no person in the session**:
  - a question about a private repository, met while working in a public
    one, is posted in the private repository;
  - an organization's question is posted in the repository it was asked
    from;
  - where you cannot read the visibility of the place a post would go,
    post nothing, and say in your report that you did not.

## Recording in special cases

- **The person closes the picker without answering**: log nothing for
  that question, and say in your report that it was not logged.
- **The person answers in their own message** while `gh` is logged in
  as a login other than `inquisitor.json`'s, or none is configured: log
  nothing, and tell the person their answer was not logged, and why.
- **A lore repository more visible than the entry's source**: generalise
  away the private context, then ask the person in the picker, showing
  the entry and the lore repository and warning that it is more visible.
  Pass `--confirm-visible` to `$I lore` only on their yes. If they
  decline, open no pull request, and tell them so.
