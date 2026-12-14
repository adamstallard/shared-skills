## ADDED Requirements

### Requirement: The workflow recomputes the order on issue, review, push and dispatch events, and once a day

The workflow SHALL run the script when an issue is opened, edited,
labelled, closed, reopened or commented on, a comment on a pull request
included; when a pull request is reviewed; when a push reaches the
default branch; when a Sequencer Igor (an Igor in the Sequencer role)
or a session's `publish`
dispatches it; and once a day. It SHALL trigger on neither
`pull_request_target`, which GitHub blocks by default in public
repositories, nor `pull_request`.

#### Scenario: Of the pull request event types, only pull_request_review triggers a run

- **WHEN** `setup-ci` writes the workflow
- **THEN** it triggers on reviews through `pull_request_review`, and on
  neither `pull_request_target` nor `pull_request`

#### Scenario: A commit to the default branch starts a run

- **WHEN** a commit straight to the default branch adds `li` to the
  `reviewers` list in `.github/sequencer.json`
- **THEN** a run starts, and the order's issue names `li`'s next review

#### Scenario: A merge starts a run

- **WHEN** #82 merges into the default branch
- **THEN** a run starts, and the order no longer holds #82

#### Scenario: An issue event starts a run

- **WHEN** a writer opens issue #12 with the line `Depends on #9`
- **THEN** a run starts, and the order holds #12 and #9
- **AND** a run also starts when anyone edits, labels, closes, reopens or
  comments on an issue

#### Scenario: A day without events still gets a run

- **WHEN** no event reaches the repository for a day
- **THEN** the workflow's daily schedule starts a run, which recomputes
  the order

## MODIFIED Requirements

### Requirement: With an API key, every run checks the pairs still unchecked

Where the repository chose its API key, each run that can publish an
order, whatever event or dispatch started it, SHALL make the model step's
one call over every pair of changes still unchecked, leaving out only
pairs that wait after a failed call, because an earlier run, such as one
a `publish` dispatched, may have been cancelled before checking them. A
run cannot publish an order when its order's issue is full or it cannot
edit that issue.

#### Scenario: A comment's run checks the pair a cancelled push run left

- **WHEN** the repository chose its API key, and a writer's push revises
  #90's change, so the pair of #82's and #90's changes is unchecked
- **AND** the writer's agent runs `publish`, which dispatches a run for
  the push, and that run waits behind another run in progress, and GitHub cancels it when
  someone's comment on an issue starts a newer run
- **THEN** the comment's run makes the model step's one API call, which
  covers the pair of #82's and #90's changes

## REMOVED Requirements

### Requirement: The workflow recomputes the order on GitHub events and once a day

**Reason**: Its pull request events triggered through
`pull_request_target`, which GitHub blocks by default in public
repositories.
**Migration**: *The workflow recomputes the order on issue, review, push
and dispatch events, and once a day* replaces it.
