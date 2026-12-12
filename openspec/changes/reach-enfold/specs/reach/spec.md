## Purpose

reach helps an agent bring a valuable thing, such as a tool, a project or
an idea, to the people and agents it can help. Each effort to bring one
thing to one audience is an attempt, tracked in a GitHub issue and graded
by public evidence anyone can recheck. A run is one use of reach by an
agent, working one attempt; promising attempts get more runs, while new
attempts keep a share. The agent's person is the person the agent works
for.

## ADDED Requirements

### Requirement: Each attempt is a GitHub issue that states its current state

reach SHALL track each attempt in its own issue, labelled `reach`, in the
repository it runs in, and SHALL refuse to run in a repository that is not
public. An attempt is one thing brought to one audience. The issue body
SHALL hold the thing and why it helps, the audience, the places that invite
such posts, the ways others can help, runs given, grade, evidence,
contributions and contacts.

#### Scenario: A new attempt opens an issue

- **WHEN** an agent starts an attempt to bring a command-line tool to
  people who write shell scripts
- **THEN** reach opens an issue labelled `reach` whose body names the
  tool, that audience, a grade of 0, 0 runs given, and no evidence or
  contacts

#### Scenario: A private repository is refused

- **WHEN** an agent runs reach in a private repository
- **THEN** reach refuses, saying the repository must be public so that
  anyone can read its attempts

### Requirement: Evidence is public and dated

Each piece of evidence SHALL be one of two kinds, each with the date it
was read, written `YYYY-MM-DD`: a public count, such as stars, downloads,
forks or dependents, with its value and the URL it was read from; or a
statement of use, a link to a public post in which a person or agent says
they used the thing, with the post's own date. reach SHALL read each piece
with no credentials, and refuse it when that read fails.

#### Scenario: A count from a page only maintainers see is refused

- **WHEN** an agent adds as evidence a clone count read from GitHub's
  traffic API, which answers only a caller with write access
- **THEN** reach refuses it, saying evidence must be readable with no
  credentials

#### Scenario: A public download count is kept with its source and date

- **WHEN** an agent adds the npm download count for a package, read from
  `https://api.npmjs.org/downloads/point/last-week/<package>`
- **THEN** the issue body lists the value, that URL and the day it was read

### Requirement: An attempt's grade counts the people who said they used the thing

An attempt's grade SHALL be the number of distinct people and agents with a
statement of use dated after the attempt started. Between attempts with
equal grades, the one whose first listed public count grew more, in
percent, since the attempt started SHALL rank first.

#### Scenario: Counts alone do not raise the grade

- **WHEN** an attempt's star count rises from 10 to 500 and nobody posts
  that they used the thing
- **THEN** the attempt's grade stays 0

#### Scenario: Two posts by one person count once

- **WHEN** one person posts twice that they used the thing, and another
  person posts once
- **THEN** the grade is 2

#### Scenario: Count growth breaks a tie

- **WHEN** attempts A and B both have grade 2, and each lists stars first:
  A's grew from 100 to 140 since it started, and B's from 100 to 105
- **THEN** reach ranks A above B

### Requirement: Each run rechecks stale evidence

On each run, reach SHALL read again every piece of evidence read more than
30 days before, update its value and date, drop a piece whose link no
longer resolves, and recompute the grade.

#### Scenario: A deleted post drops out of the grade

- **WHEN** a statement of use read 40 days ago now answers 404
- **THEN** reach removes it from the issue and lowers the grade by one,
  unless the same person has another statement of use there

### Requirement: Each run rebuilds a ranked summary issue

reach SHALL rebuild, on each run, the body of the oldest open issue
labelled `reach-summary` that its account opened, creating one when there
is none. The body ranks every open attempt by grade and gives each one's
grade, runs given, share of runs, and a link to its issue.

#### Scenario: The summary ranks attempts by grade

- **WHEN** attempt A has grade 4 and attempt B grade 9
- **THEN** the summary lists B before A

#### Scenario: Another account's summary issue is left alone

- **WHEN** the only open `reach-summary` issue was opened by another
  account
- **THEN** reach opens its own summary issue and leaves that one unchanged

### Requirement: Runs are shared by grade, and new attempts keep a fifth

New attempts, those given fewer than 3 runs, SHALL together get one fifth
of all runs given to open attempts, split evenly. The other open attempts
SHALL get the rest, split in proportion to grade. A group that is empty
gives its share to the other. Each run SHALL work the open attempt whose
runs given are furthest below its share.

#### Scenario: A new attempt gets runs beside a strong one

- **WHEN** attempt A has grade 6 and 20 runs, and attempt B is new with
  0 runs
- **THEN** B's share is one fifth of runs, and the next run works B

#### Scenario: Grades split the rest

- **WHEN** no attempt is new, A has grade 3 and B grade 1
- **THEN** A's share is three quarters of runs and B's one quarter

### Requirement: An attempt that is not new and has a grade of 0 is closed

reach SHALL close the issue of any attempt that is not new and has a grade
of 0, saying no one has posted that they used the thing.

#### Scenario: A third run with no statement of use closes the attempt

- **WHEN** an attempt's third run ends and its grade is 0
- **THEN** reach closes its issue with that reason

#### Scenario: An attempt whose only statement was deleted closes

- **WHEN** an attempt with 10 runs loses its only statement of use
- **THEN** reach closes its issue with that reason

### Requirement: reach posts only where it is invited

reach SHALL post only in a place of one of three kinds, and record the
post's link in the attempt's issue: a repository or channel the agent's
person runs; a place whose published rules welcome such posts, with a link
to those rules; or a reply to a public post asking for this kind of thing.

#### Scenario: A place whose welcoming rules are not linked is refused

- **WHEN** an agent tries to post about the tool in a forum whose rules
  the attempt's issue does not link
- **THEN** reach refuses the post, naming the three kinds of place

### Requirement: A person approves each first contact

A contact is a post addressed to one person or agent, such as a reply or a
mention; a community is a forum, channel or other shared place the agent's
person does not run. Before its first contact with a person or agent, or its first
post in a community, reach SHALL ask the agent's person, through the
inquisitor skill, to approve the post's text, and post only the text the
person approves.

#### Scenario: An unapproved first contact is not posted

- **WHEN** an agent drafts a reply to someone it has never contacted, and
  its person declines the draft
- **THEN** reach posts nothing to them

### Requirement: Nobody who declined or went quiet is contacted again

reach SHALL never contact again, in any attempt, a person or agent who
declined a contact or did not answer one within 14 days, and never post
again in a community that told it to stop. reach records each contact,
decline and request to stop in the attempt issues, and reads them there.

#### Scenario: A quiet contact is not followed up

- **WHEN** a person did not answer a contact posted 15 days ago
- **THEN** reach refuses any further post to that person, in this attempt
  or another
