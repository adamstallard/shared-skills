## ADDED Requirements

### Requirement: A handback is an Igor's comment holding igor's marker

The answer service SHALL count as a **handback** only a comment whose
first line is exactly igor's handback marker, `<!-- igor:handback -->`,
a CR or LF ending the line, and that an Igor wrote as its GitHub App or
Linear app user (igor PR #216's graceful-handoff spec, where a handback
is a handoff comment).

**An Igor's log file**, which later requirements use, SHALL be an unanswered
questions-branch log file whose `asked_in` links a handback.

#### Scenario: An Igor comment without the handback marker is not a handback

- **WHEN** an Igor posts, on an issue assigned to the person, a comment
  without the handback marker, after a handback that is still unanswered
- **THEN** the answer service still shows the earlier handback, and does
  not treat the new comment as one

#### Scenario: A marker below a comment's first line makes no handback

- **WHEN** an Igor's comment on an issue assigned to the person quotes
  `<!-- igor:handback -->` on its second line
- **THEN** the answer service does not treat the comment as a handback

#### Scenario: An Igor's marked Linear comment is a handback

- **WHEN** an Igor's Linear app user comments, on an issue in a
  subscribed team assigned to the person, holding igor's handback marker
  and mentioning no one
- **THEN** the answer service shows it as that issue's handback, reaching
  the person as the assignee

#### Scenario: Another App's marked comment is not a handback

- **WHEN** a GitHub App or a Linear app user that no configured lore
  repository's `igors/` file names, even a GitHub App whose slug starts
  with `igor-`, comments on an issue assigned to
  the person, holding igor's handback marker; it mentions no one and replies to no
  relay post, so no other rule makes it reach the person
- **THEN** it is not a handback, so it does not reach the person as the
  issue's assignee

### Requirement: An account is an Igor's only when igor's identity file names it

The answer service SHALL count an account as an Igor's only when an
`igors/<role>.yaml` file (igor PR #216's surface-adapter spec) on a
configured lore repository's default branch names it: the file's
`bot_login` is its login on GitHub, or its `linear_app_user_id` its id
on Linear.

#### Scenario: An App an identity file names is an Igor's

- **WHEN** the configured lore repository `o/lore` holds
  `igors/reviewer.yaml` with `bot_login: igor-acme-reviewer[bot]`, and
  `igor-acme-reviewer[bot]` posts a comment holding igor's handback marker
  on an issue assigned to the person
- **THEN** the answer service shows the comment as that issue's handback

### Requirement: An identity file names an account only in igor's form

The answer service SHALL take an account from an `igors/<role>.yaml`
file only when the file is in the form `igor identity <role>` prints:
one `key: value` line each for `role` (equal to `<role>`), `app_id` and
`bot_user_id` (digits), `bot_login` (a GitHub login ending `[bot]`)
and, only where the Igor acts on Linear, `linear_app_user_id` (a
lowercase UUID), in the order `role`, `app_id`, `bot_login`,
`bot_user_id`, `linear_app_user_id`, each line ending in a line feed,
with no other line.

#### Scenario: An identity file off igor's form names no account

- **WHEN** `o/lore`'s `igors/reviewer.yaml` holds a `#` comment line, a
  blank line, a CR line end, a quoted value or its keys in another
  order, or its `role` is not `reviewer`
- **THEN** no account counts as an Igor's by that file

### Requirement: Only an item's newest handback is shown

An issue or pull request an Igor handed back SHALL be shown only through
the questions its newest handback asks. Older handbacks are **passed over**:
each machine works this out from the thread alone, writes no file for
them, and never shows them again, even once the newest is answered.

#### Scenario: A newer handback passes over an older unanswered one

- **WHEN** an issue assigned to the person holds an Igor's handback no
  relay post names, and the Igor posts a newer handback on it
- **THEN** every answer service that reads the issue shows only the newer
  handback, never shows
  the older one's log file again, and an answer to the newer names only
  the newer one's log file

### Requirement: A handback's untagged question goes to the item's assignee

A handback's question with no tag line SHALL reach the assignee of the
handback's issue or pull request. It SHALL reach them under the first
source of *A question asked of the person comes from one of four
sources*, as if it mentioned them, even where they subscribe to nothing
there. The Igor's log file that follows the handback (*An Igor's log file
follows its own handback comment*) SHALL reach the assignee with that
question.

#### Scenario: A handback that mentions no one reaches the assignee

- **WHEN** an Igor's handback that mentions no one is on an issue or a
  pull request assigned to the person
- **THEN** the handback reaches the person's answer service under the
  first source, as a message that mentions them would

#### Scenario: An Igor log file on someone else's item is not shown

- **WHEN** an Igor's log file links a handback comment that mentions no
  one, on an issue assigned to someone else
- **THEN** this person's answer service shows neither the issue nor the
  log file

#### Scenario: An Igor log file on an unassigned item is shown to no one

- **WHEN** an Igor's log file links a handback that mentions no one, on
  an issue no one is assigned
- **THEN** no answer service shows the handback or its log file until
  someone is assigned the issue, and then only the assignee's

### Requirement: An Igor's log file follows its own handback comment

An Igor's log file's `asked_in` links a handback comment on an item. Where
a person's answer service reads that item, the log file SHALL be shown,
answered and passed over (*Only an item's newest handback is shown*) with
the comment's question it **holds**. A Linear issue, which belongs to no
repository, counts as that item whatever the file's `asked_from`; a GitHub
issue or pull request counts only in the repository `asked_from` names.
Otherwise the file is judged on its own.

#### Scenario: An Igor's log file follows its handback comment

- **WHEN** an Igor's log file's `asked_in` is the URL of its
  handback comment on an issue assigned to the person, and the person
  answers that handback
- **THEN** the answer service relays the answer on the issue and pushes
  an answer file naming the log file

#### Scenario: A later Igor question on an answered item follows its handback comment

- **WHEN** the person answered an Igor's question on an assigned issue,
  and a later run posts a new handback there with a new log file whose
  `asked_in` is the new handback's URL, and the person answers it
- **THEN** the new handback is shown as the issue's newest handback, the
  answer is relayed on the issue, and an answer file naming the new log
  file is pushed

#### Scenario: An Igor question about another repository follows its handback

- **WHEN** an Igor's log file has `repository: o/api` and `asked_from:
  o/web`, and its `asked_in` links a handback on an issue in `o/web`, a
  subscribed repository
- **THEN** the answer service follows the link, and an answer to that
  handback names the log file
- **AND** a log file with `asked_from: o/web` whose `asked_in` links a
  handback on an issue in the subscribed `o/api` is judged on its own,
  not with that handback

#### Scenario: An Igor's log file follows its Linear handback comment

- **WHEN** an Igor's log file has as `asked_in` the URL of its Igor's
  handback comment on a Linear issue in a subscribed team, and sits on a
  private repository's questions branch, the only kind a Linear
  `asked_in` may be written on, and the person answers that handback
- **THEN** the answer service relays the answer on the Linear issue and
  pushes an answer file naming the log file, and never shows the log file
  on its own

### Requirement: The preview says when an answer also reaches a more visible item's run

When the person is about to confirm an answer to a log file an Igor pushed,
which has no `asked_in`, and whose `asked_from` names a repository more visible than
the one whose questions branch holds the file, the preview SHALL add one
line: the answer is also passed to an Igor's run on an item in the
repository `asked_from` names, and that run must not quote it in the
item.

#### Scenario: The preview says an answer also reaches a more visible item's run

- **WHEN** the person is about to confirm an answer to the log file an
  Igor pushed, for its worker on an issue of the public `o/web`, to the
  questions branch of the private `o/api`, with no `asked_in` and with
  `asked_from: "o/web"`
- **THEN** the preview adds one line saying the answer is also passed to
  the Igor's run on that issue, and that the run must not quote it there

## MODIFIED Requirements

### Requirement: Messages judged clearly not questions are ignored

When one of the sources (*A question asked of the person comes from one of
four sources*) gives the answer service a message or a log file that the
service's model judges clearly not a question, the service SHALL ignore it:
show it nowhere, post nothing on it and close nothing. An Igor's handback
that holds no question the person could answer counts as clearly not a
question. A message or log file the model judges `unclear` SHALL be shown.
For a question the service did not ignore, the asker's reply to a
`User asks: ` post about it SHALL never be ignored: whatever the reply
says, it puts the question back in the person's queue of questions.

#### Scenario: A message that is clearly not a question is ignored

- **WHEN** a comment in a subscribed repository, by a person or an agent,
  mentions the person only to thank them, or asks a rhetorical question
- **THEN** it is ignored
- **AND** so is a log file that tags the person and asks nothing
- **AND** so is an Igor's handback that reaches the person as its issue's
  assignee (*A handback's untagged question goes to the item's
  assignee*) and says only that the work waits on a question recorded
  elsewhere, or only that a question waits or stops the work, since it
  holds no question the person could answer

#### Scenario: The asker's thanks after a clarifying question is not ignored

- **WHEN** the latest relay post naming a question starts with
  `User asks: `, and the asker replies to it only to thank the person
- **THEN** the reply puts the question back in the queue with it

### Requirement: Whom a message reaches is set by its mentions

Unless *A bot's message to a relay reaches the relay's person* or *A
handback's untagged question goes to the item's assignee* applies, an item
of a bot account's message (*An agent's question comes from a bot account
or a log file*) with no tag line that mentions anyone SHALL reach each
subscriber with write access to what the item concerns, or no one when the
item has no place (*A question is placed by what it concerns*). A person's
message, or a relayed question, SHALL reach each person it mentions.

#### Scenario: A bot's message that mentions no one reaches whoever can decide it

- **WHEN** an agent's bot account asks, in an `o/web` issue, a question
  about `o/web` that mentions no one, and the person and Maya subscribe
  to `o/web`, the person with write access there and Maya without
- **THEN** the person's answer service shows it, and Maya's does not

#### Scenario: A bot's untagged item with no place reaches no one

- **WHEN** an agent's bot account asks a question that mentions no one in a
  Linear team mapped to no repository, and the service's model places the
  question `other`, or `none` because the model cannot tell
- **THEN** the question reaches no answer service

#### Scenario: A person's message reaches everyone it mentions

- **WHEN** a person's comment mentions `@maya` and then the person
- **THEN** the person's answer service shows it as a question

### Requirement: Each item of a bot's message reaches the person its tag line mentions

In a bot account's message (*Whom a message reaches is set by its
mentions*), an item of an open-questions section with a tag line (the
inquisitor's *A tag line names the person a posted question tags*)
that mentions someone SHALL reach only the person it mentions.

#### Scenario: Each item of a bot's post reaches the person its tag line names

- **WHEN** an agent's bot account posts two questions in one
  open-questions section, item 1 with the tag line `@maya` and item 2
  with the tag line naming the person
- **THEN** the person's answer service shows item 2 and not item 1, and
  Maya's shows item 1, if she subscribes to that repository
- **AND** a third item, with no tag line or only the fixed line that says no
  one could be tagged, reaches each subscriber with write access to what it
  concerns, or, in a handback, the assignee of the handed-back issue or pull
  request
- **AND** on Discord an item with the tag line `<@222>` reaches only the
  person whose Discord user id is `222`, and in a Linear comment one whose
  tag line is Maya's profile link or `@maya`, for her Linear display name,
  reaches only Maya

### Requirement: An item that asks the person something is shown once

An issue or pull request shown through questions in its newest handback
or, on GitHub, its description SHALL not also be shown for its review
request or assignment. A review request or assignment made after the
questions in that handback or description were answered or closed SHALL be
shown as an item question (*An item question is recorded only by its
comment on the item*). Only a later relay post that names the item, and
answers none of the numbered questions, SHALL answer it.
Any request or assignment is dated on GitHub by its newest `review_requested` or `assigned` event, on Linear by the
first poll that finds it.

#### Scenario: A handed-back pull request is not also a review request

- **WHEN** a handed-back pull request assigned to the person also requests
  their review
- **THEN** it is shown only through its newest handback

#### Scenario: A review requested after the description's question is answered is a new question

- **WHEN** a pull request's description asks the person something, the
  person answers, and the author then requests their review
- **THEN** the pull request is shown once before the answer, through its
  description's question, and the request is then shown as an item
  question until a relay post naming the pull request answers it

### Requirement: A log file follows the thread message its asked_in links

A log file that holds a thread copy of a message this machine's polls
have read SHALL follow that thread copy, taking whatever the answer
service decides about the copy, and is never shown on its own; an Igor's log
file instead follows its handback comment, as *An Igor's log file follows
its own handback comment* says.

#### Scenario: A questions-branch file follows the message it links

- **WHEN** an agent's post in a subscribed repository tags the person, and
  a questions-branch log file's `asked_in` is that post's URL
- **THEN** the question is shown once, from the post's thread

#### Scenario: Declining or ignoring the linked message settles the file

- **WHEN** the person declines the message a log file's `asked_in` links,
  or the message is ignored as not a question
- **THEN** the log file is not shown on its own either

#### Scenario: Each item's file follows only its own item

- **WHEN** an agent's post lists two questions in one open-questions
  section, each logged in its own file whose `asked_in` is the post's URL,
  and the person answers item 2 and declines item 1
- **THEN** the answer file names only the file whose question has item
  2's hash, and the handled file names only the one with item 1's hash

### Requirement: A log file with no followed link is judged on its own

A log file that holds no thread copy (a term of this spec's Purpose) of a message this machine's polls
have read SHALL be judged on its own, as a question of the fourth
source, a questions-branch log file, save that an Igor's log file
follows its handback comment as *An Igor's log file follows its own
handback comment* says. The answer
service SHALL NOT pair a file with a message by text similarity.

#### Scenario: A log file linking a message this machine has not read is shown on its own

- **WHEN** a log file's `asked_in` links a message in a channel this
  machine does not subscribe to or has off, on a surface it has off or
  cannot read, or posted more than 14 days before this machine's first
  poll of the channel
- **THEN** the log file is shown on its own, as a question of the fourth
  source

#### Scenario: A log file with no asked_in is shown on its own

- **WHEN** a lore repository holds an unanswered log file with no
  `asked_in`, whose question tags `@adamstallard`, the person running this service,
  and a comment in an issue this machine polled asks the same question in
  the same words
- **THEN** the log file and the message are shown as two questions, and
  neither is paired with the other

### Requirement: An item question is recorded only by its comment on the item

A review request or an assigned issue shown as a question in its own
right, not through a handback or a question in its description, is an
**item question**, whose asker is the item's author. The answer service
SHALL record an answer to one only by the comment it posts on the item, and
SHALL write no log file or miss for it and run no filter 1 on it, since the
item has no question text to hash or search.

#### Scenario: An answer to a review request is recorded only on the item

- **WHEN** the person answers, or declines, a pull request requesting
  their review that no handback is on
- **THEN** filter 1 does not run on it, the relay posts any confirmed
  comment on the pull request, and no log file or miss is pushed for it
- **AND** the answer's preview says that comment is the only record

### Requirement: The preview shows where an answer will be recorded

Before the person confirms an answer, or a decline that logs a miss, its
preview SHALL show which questions branch will hold the record and its
visibility, or that nothing will be recorded and why. For an item
question, it SHALL show that its comment is the only record. If the
question has no thread, the preview SHALL also say that the asker gets
nothing, unless *The preview says when an answer also reaches a more
visible item's run* applies.

#### Scenario: The preview names the branch and its visibility

- **WHEN** the person is about to confirm an answer to a question about
  the private `o/api`, asked in an issue of `o/api`
- **THEN** the preview shows that the question and the answer will be
  recorded on the questions branch of `o/api`, which is private

#### Scenario: The preview reports a branch visibility it could not read

- **WHEN** the person is about to confirm an answer to a question about
  the private `o/api`, having picked in the preview the questions branch
  of the lore repository `o/lore`, whose visibility cannot be read
- **THEN** the preview says that the service could not read the
  visibility of `o/lore` and treated it as public, and so warns that the
  record would go somewhere more visible (the inquisitor's *An
  unreadable visibility that changes an outcome is reported*)

#### Scenario: The preview says when nothing will be recorded

- **WHEN** the person is about to confirm an answer to a question with no
  thread, and the question has a category or the person cannot push to
  the questions branch of what it concerns
- **THEN** the preview says the answer will not be recorded, why, and
  that the asker will not receive it
