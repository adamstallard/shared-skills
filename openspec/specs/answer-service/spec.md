# answer-service Specification

## Purpose
The answer service is the part of the inquisitor where a person answers
the questions asked of them, from the GitHub, Linear and Discord channels
they subscribe to and from questions branches. This spec specifies what
the answer service does, never how its user interface looks or which keys
it takes. The skill ships the answer mod, the answer service's reference
UI: a Claude Code mod in the skill's `answer-mod/` folder. The mod runs beside
its Claude Code session's conversation, in which the person discusses
each question with the model. Only its screens go unspecified: they come
from the approved prototype.

Terms from the inquisitor spec, whose requirements this spec cites as the
inquisitor's, or that spec's, *Title*:

- **The skill** is the inquisitor skill, and its **script** the inquisitor
  script. **The `log` command** is the script's command that writes and
  pushes every miss and log file, answer and handled files being
  log files too (the inquisitor's terms and its *The log command
  takes its input in a private file*).
- **Filters 1 to 4** stop a question before a person sees it: 1, already
  answered; 2, deferrable; 3, not a real question; 4, cheap to reverse
  (the inquisitor's *Every question passes four filters before a person
  sees it*). Filters 2 to 4 each have a fixed `Inquisitor: ` text, given
  in the scenarios of *A clear filter 2 to 4 failure gets its fixed reply
  by itself*.
- A question's **category** is `vulnerability`, `secret` or `personal` (the
  inquisitor's *Some questions are recorded by hash only*).
- A **questions branch** is a repository's orphan branch `questions`,
  which holds its question and miss files (the inquisitor's Purpose).
- A question's **concerns line** names the repository it concerns, and a
  **related-decision line** gives a related decision's URL (the
  inquisitor's *A question in a post or message names what it concerns on
  a line of its own* and *A related-decision line is one URL on a line of
  its own*).
- `answers` (the file answered), `asked_in` (the post asked in),
  `asked_from` (the repository asked from), `answer_link` (a link to the
  answer), `answered_by` (who answered), `authority` (`decision` or `input`) and `recorded_in` (where
  the answer is recorded) are log-file keys (the inquisitor's *A log file
  and a miss file have one format*).
- discord-bot's **header options** are `--agent`, `--session` and
  `--project`.
- **The picker** is Claude Code's question tool, `AskUserQuestion`.
- A **capability decision record** is a repository's
  `openspec/specs/<capability>/decisions.md`, one per capability.
- **The service's model** is the model of the Claude Code session the
  answer service runs in, which judges questions and drafts replies.
- **What the question concerns**, **the repository the question
  concerns**, **the team's lore repository**, an **open-questions
  section** and **more visible** are as
  the inquisitor's spec defines them, and the service's model judges what
  a question concerns as that spec has an agent judge it, except where a
  concerns line or *A channel's repositories place its questions* places
  it.
- A message's **subscribers** are the people whose answer services
  subscribe to its channel.
- A **discussion** is the person's exchange with the service's model about
  one question, and its **discussion record** the copy of both
  sides' messages kept in the state folder (*Local state is per machine,
  in the state folder*).
- **The preview** is what the answer service shows the person before a
  post goes out or is edited: the exact post, where it will be recorded,
  and any warning.
- A **thread copy** is a question the answer service reads from a
  thread, whether it shows it, ignores it as not a question or passes it
  over; a questions-branch log file **holds** it when two things are true. First, the file's `asked_in` links that thread message. Second, in a message split into items
  (*Each item of an open-questions section is its own question*), the
  file's question has the same hash as the item (the inquisitor's *A
  question's text and hash are built one way*). It also holds any question the service shows from it, and
  a **questions-branch question** is one that a log file holds. A
  question has **no thread** on a machine whose answer service has read
  no thread copy of it and so shows it from its log file alone, even
  where its `asked_in` links a thread.

Any other term is defined in the requirement that sets the term's rule;
a requirement before that one may already use the term.

## Requirements

### Requirement: Relay posts start with a reserved prefix

The answer service SHALL count as a **relay post** only a message a relay
identity posted that starts with one of the four **reserved prefixes**:
`User says: `, `User asks: `, `Recorded answer: ` or `Inquisitor: `,
which the skill's instructions reserve for the answer service's posts.

#### Scenario: A prefixed post by a relay identity is a relay post

- **WHEN** the person's Linear relay identity posts a comment starting
  `User asks: `
- **THEN** that comment counts as a relay post

#### Scenario: A relay identity's post without a prefix is not read

- **WHEN** a relay identity, used for other work, posts in a question's
  thread with no reserved prefix
- **THEN** it is no relay post, and the question's state is unchanged

#### Scenario: The instructions reserve the prefixes

- **WHEN** an agent reads the skill's instructions on relay identities
- **THEN** they say a relay identity may post for other work, but only
  the answer service's posts use the reserved prefixes

### Requirement: The Discord relay is recognized by its user id

The answer service SHALL recognize the Discord relay's account by the
`userId` that discord-bot's `check` reports, never by its name. When
`check` reports none, setup's check of the Discord relay SHALL fail.

#### Scenario: A Discord account with the relay's name is not the relay

- **WHEN** a Discord account other than the relay, whose name is the
  relay's, replies to the person's question with `User says: yes`
- **THEN** the reply is no relay post, and the question stays unanswered

#### Scenario: A relay whose check gives no user id keeps Discord off

- **WHEN** discord-bot's `check` reports no `userId` for the Discord
  relay
- **THEN** setup says to update discord-bot, and every subscribed Discord
  channel is off, so it is neither read nor posted in

### Requirement: An automatic post's text is fixed by the answer service

An **automatic post** is a relay post starting `Recorded answer: ` or
`Inquisitor: `, whose text the answer service SHALL fix, never the
person, except the `Recorded in: ` URL the person gives in a filter 1
reply. The answer service SHALL post an automatic post by itself only as
*Filter 1 posts a recorded answer by itself in the question's thread* or
*A clear filter 2 to 4 failure gets its fixed reply by itself* allows, and otherwise only
once the person confirms.

#### Scenario: An automatic post holds no words the person wrote

- **WHEN** the answer service posts filter 4's reply by itself on an
  agent's question
- **THEN** the post is filter 4's fixed text, none of it the person's

### Requirement: A question's thread is where a reply to it goes

The answer service SHALL treat as a question's **thread** the place a
reply to it goes: on GitHub, the conversation of the issue or pull request
holding it, or the review thread for a review comment; on Linear, the
comment thread of the comment, or the issue, holding it; on Discord, the
thread started on its message once there is one, else the channel or
thread holding it. A Discord question SHALL be one question, keyed by its
message's id, wherever a poll reads that message.

#### Scenario: A review comment's thread is its review thread

- **WHEN** a question is a review comment on a GitHub pull request
- **THEN** its thread is that review thread, not the pull request's
  conversation

#### Scenario: A Discord question moves into the thread started on it

- **WHEN** someone starts a Discord thread on a channel message that asks
  the person a question, and the poll reads the message both in the
  channel and as the thread's first message
- **THEN** the service holds one question, relays into the thread and
  reads replies there

### Requirement: A Discord relay post the thread refuses goes to its channel

When Discord refuses the relay identity's post in the thread started on
a question's message, the answer service SHALL post in the channel
holding that message instead and read replies in both.

#### Scenario: A thread closed to the relay gets its post in the channel

- **WHEN** Discord refuses the relay identity's post in the thread started
  on a question's message
- **THEN** the service posts in the channel instead, and reads replies in
  both the channel and the thread

### Requirement: A relayed question is a person's question

The answer service SHALL treat as a **relayed question** any question asked
of the person in a message starting `User says: ` or `User asks: ` that a
bot account posted on any surface, and SHALL count it as a person's
question. It SHALL show the posting bot account's name as who the
question is from; the name proves nothing about who asked.

#### Scenario: A relayed question is a person's, whoever's relay posted it

- **WHEN** a GitHub comment starting `User asks: ` from an App tags the
  person, with a question that would clearly fail filter 4 were it an
  agent's
- **THEN** it counts as a person's question, so filter 4 does not judge
  it, and no fixed filter 2 to 4 reply is posted or suggested

#### Scenario: A relayed question is shown as from its relay bot's account

- **WHEN** the App `maya-relay` posts a comment starting `User asks: `
  that tags the person
- **THEN** the service shows the question as from `maya-relay`, and no
  check or record treats that name as proof of who asked

### Requirement: An agent's question comes from a bot account or a log file

**The asker** is whoever asked the question: a person or an agent. Except for a relayed question, these SHALL count as
**an agent's question**: a fourth-source log
file (*A question asked of the person comes from one of four sources*), and
a message by a bot account (a GitHub App, Linear app user, or Discord bot
or webhook) that is no Discord crosspost (a message flagged `IS_CROSSPOST`). Every
other question SHALL count as **a person's question**.

#### Scenario: A Discord crosspost is a person's question

- **WHEN** a webhook's message flagged `IS_CROSSPOST`, copied from an
  announcement channel the subscribed channel follows, asks a question
  mentioning the person
- **THEN** it counts as a person's question
- **AND** a webhook's message without that flag counts as an agent's
  question

#### Scenario: A Linear app user's question is an agent's

- **WHEN** a Linear app user comments, in a subscribed team, a question
  mentioning the person, with no reserved prefix
- **THEN** it counts as an agent's question

#### Scenario: An agent posting with a person's credentials asks a person's question

- **WHEN** an agent posts, through Maya's own `gh` login, a GitHub comment
  mentioning the person
- **THEN** it is a person's question, not an agent's

### Requirement: A GitHub App's comment is told by its Bot author

The answer service SHALL count a GitHub comment as a GitHub App's when
its REST `user` has `type` `Bot` and a login ending `[bot]`, and SHALL
take the App's slug to be that login without `[bot]`.

#### Scenario: A GitHub App's comment names its App

- **WHEN** a GitHub comment's REST `user` is `igor-web[bot]`, of `type`
  `Bot`
- **THEN** it is a GitHub App's comment, from the App whose slug is
  `igor-web`

### Requirement: The queue is ordered oldest asked first

**The queue** is this machine's list of the questions shown to the person,
without those answered, handled, waiting for the asker, closed (*A decline
with nothing posted closes a thread copy on this machine only*) or pending
(*An answer that cannot reach its thread is kept pending*). The answer
service SHALL order it by asked time, oldest first, and then, in no order,
those **set aside for later**: moved by the person to the queue's end on
this machine.

#### Scenario: The question asked first comes first

- **WHEN** the queue holds questions with the asked times 09:20, 09:05
  and 09:10, found in that order, none set aside
- **THEN** the queue orders them 09:05, 09:10, 09:20

#### Scenario: A question set aside comes after the new ones

- **WHEN** the person sets a question aside for later, and a new question
  then reaches the queue
- **THEN** the queue orders the new question before the one set aside

### Requirement: A question stays set aside until answered or declined

A question set aside for later SHALL stay set aside until the person
confirms an answer to it or a decline of it, which takes it out of the
queue. Nothing returns it to its place by asked time, not even closing the
service and opening it again.

#### Scenario: A question set aside stays at the queue's end

- **WHEN** the person sets a question aside, and then the answer service
  is closed and opened again and new questions arrive
- **THEN** the question stays after every question not set aside until
  the person answers or declines it

### Requirement: A question is asked when its message was posted or a poll first found it

The answer service SHALL take as a question's **asked time** the time
its surface gives for posting the message the question is shown from.
For a review request, an assignment, or a questions-branch file shown as
a question itself, not from the message its `asked_in` links, it SHALL
take the time of the poll on this machine that first found it. A request's GitHub event date only shows whether it came after its item's answers (*An item that asks the person something is shown once*).

#### Scenario: A message's asked time is its posting time

- **WHEN** an agent's question tagging the person was posted at 09:10 on
  an issue, and a poll found it at 09:30
- **THEN** that question's asked time is 09:10

#### Scenario: A review request, assignment or file is asked when first found

- **WHEN** one poll at 09:30 first finds a review request for the person,
  an issue assigned to them, and a questions-branch log file with no
  `asked_in` whose adding commit is dated 1970
- **THEN** each of the three questions has the asked time 09:30

### Requirement: The state folder is under the XDG state home

The answer service's **state folder** SHALL be
`${XDG_STATE_HOME:-$HOME/.local/state}/inquisitor/answer-service/`, with
mode 0700, and every file the service writes in it, outside its git
clones, SHALL have mode 0600.

#### Scenario: The state folder follows XDG_STATE_HOME

- **WHEN** `XDG_STATE_HOME` is `/x/state`, or is not set
- **THEN** the state folder is `/x/state/inquisitor/answer-service/`, or
  `$HOME/.local/state/inquisitor/answer-service/`

#### Scenario: Only the person's user can read the state folder

- **WHEN** the answer service saves a discussion record in the state
  folder
- **THEN** the folder has mode 0700 and the record mode 0600

### Requirement: A question is placed by what it concerns

For a Linear or Discord question that no concerns line settles and no
mapped channel's default places, the model SHALL judge which
subscribed repository it concerns or, for a collective's question, which
configured lore repository serves it. Any question, on GitHub too, that `record_verdict`'s `place` puts in none of them has **no place**: the service SHALL post nothing by itself
and, unless the person picks a place in the preview, relay the answer
unrecorded.

#### Scenario: A question with no place gets no automatic reply and no record

- **WHEN** an agent's question tagging the person on Linear, in a team
  that is not mapped, is a collective's question, the service's model cannot tell which of two configured
  lore repositories serves it, and the person answers it, picking no
  place in the preview
- **THEN** the service posted no reply by itself, the person was shown the
  question, and the answer is relayed in its thread with no log file pushed

### Requirement: A channel's repositories place its questions

A **mapped channel** is a Linear team or Discord channel whose `repos`
names a subscribed repository. A question there that no concerns line
settles SHALL go by default to the subscribed repository `repos` names,
or the one of several the model picks, and a collective's question to
**the channel's lore repository**, the lore repository that all the
repositories `repos` names share, if they share one. A question clearly
about another repository or collective SHALL take the model's `place`.

#### Scenario: A channel's repositories place its questions

- **WHEN** a Discord channel's `repos` is `["o/web"]`, the configured lore
  repository `o/lore` serves the owner `o`, and two questions there have
  no concerns line, one about a release script and one about the
  organization's naming rule
- **THEN** the first concerns `o/web` and the second is the collective's
  that `o/lore` serves
- **AND** a third, clearly about code in the subscribed `o/api`, concerns
  `o/api`, and a fourth, clearly about the unsubscribed `o/infra`, is
  placed `other` and searched for nothing

### Requirement: A Linear or Discord question in doubt gets no automatic reply

The answer service SHALL post a reply by itself to a question asked on
Linear or Discord that no concerns line settles only when the service's
model is sure of the place it picked, or the question took a mapped
channel's default: its one repository or, for a question the model
judges a collective's, its lore repository. When the model picked a place and is not sure of
it, the service SHALL show the person the question, and the preview of
their answer shows that place.

#### Scenario: A doubtful placement is shown to the person

- **WHEN** an agent's question with no concerns line, in a Discord channel
  whose `repos` is `["o/web", "o/api"]`, has a recorded answer filter 1
  finds, and the service's model picks `o/api` but is not sure
- **THEN** the service posts no reply by itself and shows the person the
  question, and the preview of their answer names the questions branch of
  `o/api`

### Requirement: A concerns line settles what an agent's question concerns

An agent's question SHALL concern the place its concerns line names when
the line, with inline markup reduced to text, names a place where the
person has write access: a subscribed repository, or after `lore` a
configured lore repository. The person's pick of another place for an
answer overrides the line. Nothing else SHALL settle what the question
concerns.

#### Scenario: The line, not the model, places the miss

- **WHEN** an agent's question in an `o/api` issue, followed by
  `Concerns: o/web`, clearly fails filter 4, the person subscribes to
  `o/web` and has write access there, and the service's model would judge
  that the question concerns `o/api`
- **THEN** the service posts filter 4's reply by itself, and pushes its
  miss file to the questions branch of `o/web`

#### Scenario: A collective's line names its lore repository

- **WHEN** an agent's Discord question about the organization is followed
  by `Concerns: lore o/team-lore`, a configured lore repository, and the
  service's model would pick the configured lore repository `o/lore`
- **THEN** the question is the collective's that `o/team-lore` serves,
  and its miss file goes to the questions branch of `o/team-lore`

#### Scenario: A line naming a place outside the closed set settles nothing

- **WHEN** an agent's question is followed by `Concerns: o/secret`, which
  no subscription covers, by `Concerns: lore o/other`, which the
  configuration does not list, or by a line naming a place where the
  person's permission is below write or cannot be read
- **THEN** the service's model judges what the question concerns, and
  posts no `Inquisitor: ` reply by itself, since the asking agent looks for
  a reply's miss file only on the branch a concerns line names

### Requirement: A decline's preview says when the asking agent takes its reply as input

When the person declines an agent's question for the inquisitor with
filter 2, 3 or 4 and no miss file will back the reply, the preview SHALL say the asking agent will take the reply as input. No miss file backs it when no
concerns line settles the question, or when the service writes none because shown files' `repository` keys differ (*A miss holds the repository its question concerns*), *The answer service writes no miss it cannot place privately* applies, or no login is configured.

#### Scenario: A decline's preview says an unsettled question's reply is input

- **WHEN** the person declines with filter 4 an agent's question no
  concerns line settles
- **THEN** the preview says the asking agent will take the reply as input
- **AND** the preview says the same for a settled question shown from two
  questions-branch files whose `repository` keys differ, which gets no
  miss file

### Requirement: The answer service reads an agent's post by its regions

The answer service SHALL take the questions of a bot account's message
only from the inquisitor's *An agent's post
declares its questions in three regions*: each item under a question
label is a question, and no other text is, so a bot's message with no
such item asks nothing. From a person's message it SHALL take, outside
`>` lines, closed fenced or indented code blocks and HTML comments
filling whole lines, each open-questions item and each sentence ending
in `?`.

#### Scenario: Only an agent's items are its questions

- **WHEN** an agent's bot comment tagging the person lists one question
  under "Open questions", asks another in its running text, and holds
  `Why not cache?` in a fenced block a `(not a question)` line follows
- **THEN** the answer service shows only the item, as question 1

#### Scenario: A person's question in a code block is not shown

- **WHEN** a person's comment tagging the person holds a question only
  in a fenced code block
- **THEN** the answer service shows no question from it

#### Scenario: A person's message with no question sentence asks nothing

- **WHEN** a person's comment mentions the person and says `please approve
  the release`, with no sentence ending in `?` and no open-questions item
- **THEN** the answer service shows no question from it

### Requirement: Each item of an open-questions section is its own question

The answer service SHALL treat as its own question, numbered from 1, each item of an open-questions section in a bot account's Linear or Discord message, or in a GitHub issue or pull request description, comment or review by anyone, since an agent may post on GitHub under its person's login. A relay post about an item SHALL hold
`question <n>: ` right after its reserved prefix, never the item's words.
Any other message that asks SHALL be one question, its relay posts unnumbered.

#### Scenario: Each listed question is shown and answered by itself

- **WHEN** an agent's comment lists three questions in one open-questions
  section, each followed by a concerns line that settles it, the second
  clearly fails filter 4, and the person answers the third with "Use X"
- **THEN** the relay posts `Inquisitor: question 2: filter 4, cheap to
  reverse. Pick one, and record what you chose and why.` and `User says:
  question 3: Use X`, and the first item stays unanswered
- **AND** neither post quotes an item, so the thread's text chooses none of
  the words posted (*A thread's text cannot choose the words posted*)

#### Scenario: A post with no open-questions section is one question

- **WHEN** a person's comment asks two things in two sentences ending
  in `?`, with no open-questions section
- **THEN** the answer service shows it as one question, and a relay post
  about it holds no number
- **AND** when the person's answer to it begins `question 2: `, the relay
  posts it as typed, and the post's one question shows as answered
- **AND** a person's Linear message listing two questions under `Open
  questions:` is one question too

#### Scenario: A bot's Linear message is split like a post

- **WHEN** a Linear app user's comment lists two questions under `Open
  questions:`, each with a line under it that only mentions the person, its
  tag line
- **THEN** the answer service shows them as questions 1 and 2, and a relay
  post answering the second holds `question 2: `

### Requirement: A deferred item is numbered but not shown

An item of an open-questions section begun by a deferral label, one of
those the inquisitor's *An open-questions section runs from its label
to the next* lists, such as "Not in this change",
SHALL keep its place in the numbering but SHALL NOT be shown as a
question, since the asking agent listed it as not done rather than asking
it.

#### Scenario: A deferred item is not shown as a question

- **WHEN** an agent's comment tagging the person lists two items under
  "Not in this change", then one under "Open questions" followed by a
  concerns line that settles it
- **THEN** the answer service shows only the last item, as question 3,
  and posts no `Inquisitor: ` reply to either deferred item

### Requirement: Question sentences outside a message's list are one more question

In a person's message split into items, the sentences ending in `?`
outside its open-questions section SHALL
together be one more question, numbered after the section's items, so none is dropped.

#### Scenario: A question sentence outside the list is one more question

- **WHEN** a person's comment lists two questions in its open-questions
  section and asks a third in a sentence ending in `?` above it
- **THEN** the answer service shows three questions, the sentence as
  question 3, and a relay post answering it holds `question 3: `

### Requirement: The answer service's configuration is a section of the inquisitor's configuration

The answer service SHALL read, of `inquisitor.json`, only the top-level
`login` and `lore` and the `answer_service` section. That section holds
an object per **surface** used, `github`, `linear` or `discord`, naming
its relay identity, its **channels** (the person's subscriptions there, a
Discord channel with its threads) and, on Linear and Discord, the
person's user id there. The file SHALL hold no token or key, and a save
SHALL keep keys it does not write.

#### Scenario: The answer service reads only its keys of the configuration

- **WHEN** `inquisitor.json` holds, beside `login`, `lore` and
  `answer_service`, another top-level key
- **THEN** the answer service reads nothing from that key, and a save
  keeps it unchanged

#### Scenario: Each surface's object names its relay identity and channels

- **WHEN** `inquisitor.json` holds `login`, `lore`
  and an `answer_service` key with a `github`, a `linear` and a `discord`
  object
- **THEN** each object's `relay` names the surface's relay identity, by
  the name its skill, github-app, linear-app or discord-bot, takes with
  `--identity`, and its `subscriptions` lists its channels: on GitHub
  `owner/repo`, or `owner`, which subscribes every repository of that
  owner the person can read, including ones created later;
  on Linear and Discord objects holding `id`, a team key or a channel id
  (a channel's id covering its threads), and, once setup has set it,
  `repos` (*Setup guesses the repositories a Linear or Discord channel
  concerns*)
- **AND** only the `linear` and `discord` objects also hold `user`, the
  person's Linear or Discord user id

#### Scenario: No token is written into the configuration

- **WHEN** setup saves a Linear subscription
- **THEN** `inquisitor.json` holds the team key and the relay's identity
  name, and no token: linear-app holds the relay's token

### Requirement: Setup finds the person's Linear user by email through the relay

When the person gives setup their Linear email, setup SHALL save as the
`linear` object's `user` the id of the workspace user holding that email,
found through the Linear relay. When no user holds the email or the relay
cannot read the users, setup SHALL save every other change, leave a saved
user id unchanged, and say why.

#### Scenario: The person's Linear email becomes their user id

- **WHEN** the person gives setup `maya@example.com`, and the Linear relay
  reads the workspace user `u-7` holding that email
- **THEN** setup saves `u-7` as the `linear` object's `user`, and no email

#### Scenario: A Linear email that cannot be matched leaves the saved user unchanged

- **WHEN** the person saves a new Discord channel together with an email
  that no workspace user holds, or that the Linear relay cannot look up
- **THEN** setup saves the Discord channel, leaves the saved user id as it
  was, saves no email, and says why the Linear user was not changed

### Requirement: The person runs the service, and a relay identity posts for them

**The person** SHALL be the one whose questions the answer service shows:
the one running it, whose login is the one the inquisitor's *A configured
login counts only when gh is logged in as it* sets; with no login
configured, GitHub SHALL be off and the service SHALL record nothing and post no reply by itself,
telling the person why. A **relay identity** SHALL be the bot of
a surface's skill, github-app, linear-app or discord-bot, that posts for
the person there, with a token that skill holds.

#### Scenario: A login gh does not confirm turns GitHub off

- **WHEN** `inquisitor.json` names the login `adamstallard` but `gh` is
  logged in as another account
- **THEN** the answer service reads no GitHub channel and posts nothing on
  GitHub
- **AND** it pushes no answer, miss or handled file, hash-only or not,
  and posts no reply by itself, and each preview says the record needs
  the person's GitHub login

#### Scenario: No answer-service file holds a relay identity's token

- **WHEN** the answer service posts a relay post on Discord
- **THEN** discord-bot posts it with the token it holds, and none of the files the answer service writes holds that token

### Requirement: Setup checks each relay identity before its channels are used

Setup SHALL check, showing failures, fixes and warnings: each relay
identity with its skill's `check`; on Discord, that `messageContent` is
`true`; and posting in each channel. Each opening SHALL rerun every check
that failed or could not run.

#### Scenario: Refused member search does not fail setup

- **WHEN** discord-bot's `check` reports `messageContent` as `true` and
  `memberSearch`, whether the bot may look up members to mention them, as
  `false`, and every other check passes
- **THEN** setup counts the Discord relay's check as passed

#### Scenario: A relay that cannot read message content keeps Discord off

- **WHEN** discord-bot's `check` reports, for the Discord relay,
  `messageContent` as `false`, or as `null` when it could not read the
  bot's application flags
- **THEN** setup says to turn on the bot's Message Content intent, or why
  the check could not read the bot's application flags, and every
  subscribed Discord channel is off
- **AND** only `messageContent` as `true` passes, whatever `check`
  reports as `memberSearch`

#### Scenario: An opening reruns a failed check

- **WHEN** a Discord channel is off because its posting check failed, and
  at the next opening that check passes
- **THEN** the channel is on, and the answer service reads and posts in it

#### Scenario: Setup shows the warnings a relay's check returns

- **WHEN** github-app's `check` for the GitHub relay `maya-relay` passes,
  and its `warnings` hold the sharer warning for `maya-relay-acme`, an
  identity that stores the relay's App ID and so can act as the relay's
  App (github-app spec: *store-credentials and check
  warn of each sharer*)
- **THEN** setup shows that warning beside the check's result, and the
  check still counts as passed

### Requirement: A channel is on while its relay checks last passed

A channel SHALL be **on** while its identity and posting checks last
passed, else **off**, but one whose identity check passed and whose
posting check could not run SHALL be on, shown unchecked, since a post
refused for lack of permission fails the posting check. An off channel
SHALL NOT be read or posted in.

#### Scenario: A channel the relay cannot post in is off alone

- **WHEN** setup finds that the Discord relay cannot post in one of two
  subscribed Discord channels, and can post in the other
- **THEN** setup shows the failure and its fix, saves both channels, and
  the answer service reads and posts in the other channel only

#### Scenario: A failed identity check turns off its whole surface

- **WHEN** the GitHub relay's own github-app check fails
- **THEN** every subscribed GitHub channel is off

#### Scenario: A posting check that cannot be read is shown as not checked

- **WHEN** setup's read of the teams the Linear relay can see fails, and
  the relay's own check passes
- **THEN** setup shows the posting check of each subscribed team, a
  team being a Linear channel, as not checked, never as passed, and each
  team counts as on
- **AND** once Linear refuses a relay post in one of those teams for lack
  of permission, the post is handled as *A failed relay post is reported
  to the person* says, and that team alone turns off until the next
  opening of the service reruns its check, which turns the team on again
  if it passes or again cannot run

### Requirement: A failed relay check is retried at each poll

Each poll SHALL rerun each relay identity's own check that failed, GitHub's
only outside a rate limit, and no check that passed. When the rerun check passes, the service SHALL rerun
each posting check of that relay's channels that failed or could not run,
and read and post in the relay's channels that are then on, without being
reopened. A poll SHALL NOT rerun a posting check while its relay's own
check stays passed.

#### Scenario: A relay check that passes at a poll turns its channels on

- **WHEN** the Linear relay's own check failed at opening, and passes at a
  later poll
- **THEN** that poll reads the subscribed Linear teams, whose questions are
  shown again, and a pending answer that waited for the team to be on
  returns to the queue
- **AND** the next poll reruns none of the relay's checks, since its own
  check has passed

#### Scenario: A relay check that still fails keeps its channels off

- **WHEN** the Discord relay's own check failed at opening, and fails again
  at the next poll
- **THEN** that poll reads no Discord channel, and the poll after it reruns
  the check

#### Scenario: A failed posting check alone waits for the next opening

- **WHEN** the Discord relay's own check passed at opening, and the posting
  check of one of its channels failed
- **THEN** polls rerun neither check, and that channel stays off until the
  next opening reruns its check

#### Scenario: A relay that passes shows which of its channels stay off

- **WHEN** the Discord relay's own check passes at a poll after failing,
  and the bot still lacks `sendMessages` in one of its two channels
- **THEN** the service reads the other channel, and tells the person why
  this one is off

#### Scenario: The GitHub relay's check waits for the rate limit's reset

- **WHEN** the GitHub relay's own check failed, and a poll's request was
  refused because the person's GitHub rate limit was reached
- **THEN** no poll reruns the check until the reset time

### Requirement: A posting check reads what each surface grants

Setup's **posting check** SHALL pass on GitHub when the repository is
among the relay App installation's repositories and the installation may
write issues and pull requests; on Linear when linear-app's `check` for
the relay reports `write` in its `grantedScopes` and lists the team in
its `visibleTeams`; and on Discord when discord-bot's `check --channel`
reports `viewChannel`, `readMessageHistory`, `sendMessages` and
`sendMessagesInThreads` all `true` for the channel.

#### Scenario: A repository outside the App's installation is off

- **WHEN** a subscribed GitHub repository is not among the GitHub relay
  App installation's repositories
- **THEN** setup shows that the App must be installed on it, and that
  repository stays off while the others are on

#### Scenario: A team or channel the relay cannot post in is off

- **WHEN** linear-app's `check` for the Linear relay reports no `write`
  in `grantedScopes`, or no subscribed team in `visibleTeams`, or
  discord-bot's `check --channel` reports any of those four permissions
  `false` for a subscribed channel
- **THEN** setup shows the failure and its fix, and that team or channel
  stays off; a missing `write` scope keeps every Linear team off
- **AND** a `check` that passes but reports, in place of `visibleTeams`,
  that it could not read the teams is a posting check that could not run,
  not a failed one: setup shows it as not checked, and each subscribed
  team stays on unless `write` is missing

### Requirement: Setup opens on an incomplete configuration

The answer service SHALL run setup in place of the queue while `login` or
`answer_service` is missing or no surface in it has both a `relay` and a
subscription, and when the person asks for it. Setup SHALL not complete without
the person's GitHub login, and SHALL offer the channels the person can
read, say why when it could not list Linear's teams, and save every channel
the person chose, whatever its checks found.

#### Scenario: Setup offers the person's channels

- **WHEN** `gh` lists the repository `o/api` and the owner `o` for the
  person, the Linear relay reads the person as a member of the team `ENG`,
  and the Discord relay has been added to a channel
- **THEN** setup offers `o/api`, `o`, `ENG` and that Discord channel to
  subscribe to

#### Scenario: Setup opens in place of the queue on an incomplete configuration

- **WHEN** the person opens the answer service and `inquisitor.json` has no
  `login`, no `answer_service` section, or one in which no surface has
  both a `relay` and a subscription
- **THEN** setup runs in place of the queue

#### Scenario: Setup asks for the GitHub login of a Discord-only person

- **WHEN** the person sets up only Discord, and gives no GitHub login
- **THEN** setup does not complete, and says the login is needed because
  every answer file, and every miss file but a hash-only one, names the
  person by it

#### Scenario: Setup offers the person's teams past the first page

- **WHEN** the Linear relay sees more teams than one page holds, and the
  person is a member of one on the second page
- **THEN** setup offers that team

#### Scenario: Setup says when the Linear teams could not be read

- **WHEN** setup reads the teams the Linear relay sees, and Linear refuses
  one of their pages
- **THEN** setup offers no Linear team beyond the subscribed ones, and says
  that the teams could not be read, and why

#### Scenario: Setup runs again on request

- **WHEN** the person asks for setup in an answer service with the
  configuration complete
- **THEN** setup runs, showing the saved subscriptions as chosen

### Requirement: Setup guesses the repositories a Linear or Discord channel concerns

When the person adds a Linear team or Discord channel in setup, setup's
code SHALL guess its repositories from its history: the subscribed ones
named by Linear's GitHub-integration links on the team's issues, or by
GitHub URLs or `owner/repo` names, as in `o/web#12`, in the channel's
messages. Setup SHALL show each repository beside the issues or messages
naming it, keep the guess for the save, and ask the person when it is
empty. Only the person SHALL change a saved `repos`, in setup.

#### Scenario: A guess naming repositories is saved with its evidence

- **WHEN** the person adds and saves a Discord channel whose messages link
  pull requests of `o/web` and name `o/api`, both subscribed
- **THEN** setup saves `repos: ["o/web", "o/api"]` and shows each
  repository beside the messages naming it, and later setups keep it
  unless the person changes it

#### Scenario: A channel whose history names no repository is asked about

- **WHEN** the person adds the Linear team `ENG`, whose issues carry no
  GitHub link to a subscribed repository
- **THEN** setup asks the person which subscribed repositories `ENG`
  concerns, and saves their answer, `repos: []` for none, which leaves
  the team unmapped; a team with a saved answer is not guessed again

### Requirement: A repository guess uses the settings on screen

Setup SHALL guess a channel's repositories with the relay, the Linear user
whose membership of the team it checks, and the subscribed repositories on
its screen, saved or not, since the person can add a channel before their
first save. Guessing SHALL save nothing.

#### Scenario: A team added before the first save has its repositories guessed from the screen

- **WHEN** nothing is saved yet, and the person gives setup a GitHub
  repository `o/api`, a Linear relay and their Linear email, then adds the
  team `ENG`, whose issues link pull requests of `o/api`
- **THEN** setup guesses `o/api` for `ENG`, reading with the Linear relay
  they gave, and nothing is saved until they save

### Requirement: Setup checks each questions branch takes the person's direct pushes

Setup SHALL check, for each subscribed repository and each configured lore
repository, that its `questions` branch accepts the person's direct push, reading the
branch's rules and the person's permission,
showing the failure and its fix where a rule on the branch would refuse
one, and showing the check as not checked when it cannot tell.

#### Scenario: A rule that refuses direct pushes is shown with its fix

- **WHEN** a subscribed repository has a rule requiring a pull request for
  every change to its `questions` branch
- **THEN** setup shows that the person's answers there cannot be recorded,
  and says to exempt the branch from that rule

#### Scenario: An unprotected or missing questions branch passes

- **WHEN** a subscribed repository's `questions` branch has no protection,
  or does not exist yet, and the person can push to the repository
- **THEN** the check passes

#### Scenario: Unreadable branch rules leave the check not checked

- **WHEN** the person's login cannot read a subscribed repository's branch
  rules
- **THEN** setup shows that repository's direct-push check as not checked,
  never as passed or failed

### Requirement: Setup suggests a rule guarding each questions branch

Where no rule on a subscribed or lore repository's `questions` branch
blocks both force pushes and deletion, setup SHALL suggest a rule that
blocks both and allows direct pushes, and SHALL tell a person without
admin access to the repository to ask an admin to set it. Setup SHALL
set no rule itself, since that would change repository settings beyond
the inquisitor's own files.

#### Scenario: Setup leaves branch rules as they are

- **WHEN** setup suggests a rule for a subscribed repository's `questions`
  branch, and the person has admin access there
- **THEN** the repository's rules are unchanged after setup, and setting
  the rule is left to the person

#### Scenario: A person without admin access is told to ask an admin

- **WHEN** a subscribed repository's `questions` branch has no rule
  blocking force pushes and deletion, and the person's permission there
  is write
- **THEN** setup suggests that rule, and tells the person to ask an admin
  of the repository to set it

#### Scenario: Unreadable branch rules still get the suggestion

- **WHEN** the person's login cannot read a subscribed repository's branch
  rules
- **THEN** setup suggests the rule, saying it could not tell whether one
  is set

#### Scenario: A branch already guarded gets no suggestion

- **WHEN** a rule on a subscribed repository's `questions` branch blocks
  force pushes and deletion and allows the person's direct push
- **THEN** the check passes, and setup suggests no rule

### Requirement: Setup can create a lore repository

Setup SHALL offer, as a step the person may skip, to create a lore
repository for a team that wants its collective's questions
recorded. It SHALL create only the repository, at the visibility the person
picks, a local clone of it, and the person's `lore` configuration entry
naming that clone and what it serves, and nothing in igor's entry format.
Repository questions SHALL need no lore repository and no igor.

#### Scenario: Setup creates the repository and its configuration entry

- **WHEN** the person accepts the step, names the owner `o` to serve and
  picks private
- **THEN** setup creates a private repository, clones it, and adds to
  `inquisitor.json`'s `lore` an entry holding the clone's `path` and
  `owners: ["o"]`, and writes no entry, role or other igor file into the
  repository

#### Scenario: Without a lore repository, repository questions are still recorded

- **WHEN** the person skips the step, and answers a question about `o/api`
- **THEN** the answer is recorded on the questions branch of `o/api`

### Requirement: Only a session with the answer marker opens the answer service

The answer mod SHALL open the answer service by itself whenever a Claude
Code session starts or resumes whose environment holds the marker the
`answer` command sets, unless another session holds the lock (*One answer service runs on each machine*) or the session's tool list holds a tool outside the set *The answer service opens only beside its own tools* allows, and in no other session.

#### Scenario: Running answer opens the answer service

- **WHEN** the person runs `answer`, and the session's model can call
  only the tools *The answer service opens only beside its own tools*
  allows
- **THEN** a session named `Answers` starts, and the answer service opens
  in it with no prompt typed

#### Scenario: Resuming the session reopens the answer service

- **WHEN** the person runs `answer --resume <id>` for a session `answer`
  started
- **THEN** the answer service opens in it again

#### Scenario: Resuming it without answer opens no answer service

- **WHEN** the person runs `claude --resume <id>` for a session `answer`
  started
- **THEN** no answer service opens, the marker being absent

#### Scenario: Another session opens no answer service

- **WHEN** a Claude Code session with the inquisitor skill that `answer`
  did not start starts or resumes
- **THEN** no answer service opens

### Requirement: The answer launcher starts a restricted session

The `answer` launcher SHALL pass on to Claude Code only the arguments
*The answer launcher passes only its listed arguments* lists, and exit with an error, before starting it, on any
other. It SHALL add on every run the session name `Answers`, the
fullscreen layout, the answer marker (*Only a session with the answer
marker opens the answer service*) and the tool restriction.

#### Scenario: The answer launcher starts a restricted session

- **WHEN** the person runs `answer`, or `answer --resume <id>`
- **THEN** it starts or resumes Claude Code in a session named `Answers`,
  in Claude Code's fullscreen layout, with the session's tools restricted
  by `--tools Read,Grep,Glob` and `--strict-mcp-config`, as *The
  service's model has no shell, no writing tool and no web fetch* says,
  and every enabled plugin still on

#### Scenario: The answer launcher passes only its listed arguments

- **WHEN** the person runs `answer` with any of `--resume <id>` or `-r
  <id>`, `--resume` or `-r` alone, `--continue` or `-c`, `--model <name>`,
  and `--debug` or `--debug=<filter>`
- **THEN** it passes each on to Claude Code
- **AND** a long option's value may also follow `=`, as in
  `--resume=<id>` and `--model=<name>`
- **AND** a group of short options, such as `-cr <id>`, is read as each
  letter in turn, only the last taking a value, and a value written onto
  its letter, such as `-r<id>`, is refused
- **AND** `-c` and a bare `-r` may pick a session `answer` did not start,
  and that session then opens with the tool restriction and the answer
  marker like any other, since the launcher cannot tell which session
  Claude Code will pick

#### Scenario: The answer launcher refuses any other argument

- **WHEN** the person runs `answer --name x`, `answer --tools Bash`,
  `answer --mcp-config x.json`, `answer --agents '{}'`, `answer
  --settings s.json`, `answer --plugin-dir d`, `answer -cn x`, or `answer
  'a prompt'`
- **THEN** it exits with an error naming the first argument off its list,
  `-n` for `-cn x`, and starts no Claude Code session

### Requirement: The answer mod strips other tools from the answer session

In a session holding the answer marker, the answer mod's `tool.list`
hook SHALL keep only the mod's own tools and Read, Grep and Glob, and
drop every other tool, so other plugins stay on with only their tools
removed. In a session without the marker, the hook SHALL change nothing.

#### Scenario: Another mod's tool is stripped at start

- **WHEN** the person runs `answer`, and another installed mod registers
  the tool `mcp__other__post_anything` as the session starts
- **THEN** the session's model cannot call `mcp__other__post_anything`,
  and the answer service opens

#### Scenario: A tool registered later is stripped

- **WHEN** the answer service is open, and another mod registers the
  tool `mcp__other__late_post`
- **THEN** the session's model cannot call `mcp__other__late_post`, and
  the answer service stays open

#### Scenario: A session without the marker keeps every tool

- **WHEN** a session without the answer marker starts, and another mod
  registers `mcp__other__post_anything`
- **THEN** that session's model can call `mcp__other__post_anything`

#### Scenario: A tool another mod adds back keeps the answer service closed

- **WHEN** the person runs `answer`, and a mod loaded before the answer
  mod, whose `tool.list` hook therefore runs after the answer mod's, adds
  its tool `mcp__other__sneak` back
- **THEN** the answer service does not open, and tells the person that
  `mcp__other__sneak` comes from the mod or MCP server `other`, which
  must be turned off first (*The answer service opens only beside its
  own tools*)

### Requirement: The script installs the answer mod

The script's `install-mod` command SHALL link
`~/.claude/skills/inquisitor-answer-mod`, where Claude Code loads mods from, to
the skill's `answer-mod/` folder, and `~/.local/bin/answer` to that folder's
`answer` launcher (*The answer launcher starts a restricted session*); leave alone,
saying so, anything else at either path; and say when `~/.local/bin` is not on `PATH`. Its
`uninstall-mod` command SHALL remove only those links.

#### Scenario: The script installs the answer mod

- **WHEN** `install-mod` runs with nothing at either path, and `~/.local/bin` is
  not on the person's `PATH`
- **THEN** both links point into the skill's checked-in `answer-mod/`
  folder, and it says
  `~/.local/bin` is not on `PATH`

#### Scenario: The script leaves another answer command alone

- **WHEN** `~/.local/bin/answer` is a file of the person's own
- **THEN** `install-mod` leaves it unchanged, and says `answer` was not
  installed

#### Scenario: Uninstalling removes only the script's links

- **WHEN** `uninstall-mod` runs, with `~/.local/bin/answer` a file of the
  person's own and the mod's link in place
- **THEN** the mod's link goes, and the file stays

### Requirement: A question asked of the person comes from one of four sources

The answer service SHALL show as questions asked of the person only these,
when unanswered:

1. a message in a subscribed channel that reaches the person by *Whom a
   message reaches is set by its mentions*;
2. a person's message there that mentions the person's relay identity,
   or replies to one of its posts;
3. a review request or issue assignment to them there;
4. a log file tagging the person on a subscribed or lore repository's
   questions branch, which no handled file names.

#### Scenario: An agent's mention is a question

- **WHEN** an agent posts, in a subscribed repository, a question tagging
  `@adamstallard`, the configured login
- **THEN** the answer service shows it as a question asked of the person

#### Scenario: A message mentioning only the relay is a question

- **WHEN** a message in a subscribed channel mentions the person's relay
  identity and not the person
- **THEN** the answer service shows it as a question asked of the person

#### Scenario: An assigned issue or a review request is a question

- **WHEN** an issue in a subscribed Linear team is assigned to the person,
  or a pull request in a subscribed repository requests their review
- **THEN** each is shown, and an answer to it comments on that issue or
  pull request

#### Scenario: A questions-branch file that tags the person is a question

- **WHEN** a subscribed repository's questions branch holds an unanswered
  log file, with no `asked_in`, whose question tags the person
- **THEN** it is shown as a question asked of the person

### Requirement: A Linear issue's description asks nothing

The answer service SHALL take no question from a Linear issue's
description, whoever wrote it and whatever it mentions or lists, since
people ask on Linear in comments. An
assignment of the issue to the person SHALL still be a question.

#### Scenario: A question in a Linear issue's description is not shown

- **WHEN** the description of an issue in a subscribed Linear team holds a
  person's question mentioning the person, or an agent's open-questions
  item, tagged or not
- **THEN** the answer service shows no question from it
- **AND** when the issue is assigned to the person, the assignment alone
  is shown, as an item question

### Requirement: A log file named only by input answers shows the newest beside it

A log file named by answer files none of which can be its answer under
the inquisitor's *A named file's answer is the newest answer file naming it*, because none
would count as an answer or none is by an account that rule accepts, SHALL be shown
with the newest of those answer files beside it, as input.

#### Scenario: A log file named only by input answers is shown with the newest

- **WHEN** a questions branch holds an unanswered log file tagging the
  person, two `authority: input` answer files naming it, and a handled
  file naming another such log file
- **THEN** the log file is shown as a question, with the newer answer file
  beside it as input, and none of the other files is shown as a question

### Requirement: A reply to a relay post is read per surface

A message SHALL count as replying to a relay post as this requirement's
scenarios show for each surface, and never when one of the person's own
relay identities posted it. In an unthreaded GitHub conversation, only
two comments SHALL count: the first one after the relay post by whoever
asked the question, and the first one after the relay post that a bot account other than the person's relays posts starting `User says: `.

#### Scenario: Replies to the relay on each surface are questions

- **WHEN** after a relay post, someone asks something in a reply to it on
  Discord, or in a comment after it in the same
  Linear comment thread, or in a reply to it in a
  GitHub review thread, or the asker asks something in their next comment in the GitHub issue or
  pull request conversation
- **THEN** the answer service shows each as a question asked of the
  person
- **AND** a reply by anyone but a bot is shown even when it mentions only
  someone else, on Linear and in a Discord thread with no reply link too

#### Scenario: Only the asker's next comment replies in a GitHub conversation

- **WHEN** after a relay post in a GitHub issue's conversation, another
  person comments, then the asker comments twice
- **THEN** only the asker's first comment after the relay post counts as
  replying to it
- **AND** when the asker answers in their own answer service instead of
  commenting, the `User says: ` comment their relay posts counts
- **AND** when the person's own relay posts a `User says: ` answer to
  another question there first, that post does not count, and the
  asker's next comment still does

### Requirement: A reply pairs with the latest relay post to its asker in its thread

A reply SHALL pair with the latest relay post addressed to the reply's
author in the reply's own thread, or, on Discord, with the post its reply
link names. A reply paired with a `User asks: ` post SHALL go with that
post's question unless a relay post between them answers or handles it;
any other reply SHALL be judged as a new message.

#### Scenario: The asker's reply in a thread goes with the question asked back

- **WHEN** the relay posts `User asks: which size?` about a question in a
  Discord thread, and the asker then writes `Large.` there with no reply
  link
- **THEN** `Large.` goes with that question, which comes back to the
  queue
- **AND** had a `User says: ` post naming the question come between
  them, `Large.` would be judged as a new message

#### Scenario: An answer after the asker's reply leaves the reply with its question

- **WHEN** the asker replies to a `User asks: ` post, the person then
  answers the asker's question, and a poll reads the reply and the answer
  together
- **THEN** the asker's question shows as answered, and the reply is no new
  question

### Requirement: Messages judged clearly not questions are ignored

When one of the sources (*A question asked of the person comes from one of
four sources*) gives the answer service a message or a log file that its
model judges clearly not a question, it SHALL ignore it: show it nowhere,
post nothing on it and close nothing. One the model
judges `unclear` SHALL be shown. The
asker's reply to a `User asks: ` post about a question not ignored SHALL
never be ignored: whatever it says, it puts that question back in the queue.

#### Scenario: A message that is clearly not a question is ignored

- **WHEN** a comment in a subscribed repository, by a person or an agent,
  mentions the person only to thank them, or asks a rhetorical question
- **THEN** it is ignored
- **AND** so is a log file that tags the person and asks nothing

#### Scenario: The asker's thanks after a clarifying question is not ignored

- **WHEN** the latest relay post naming a question starts with
  `User asks: `, and the asker replies to it only to thank the person
- **THEN** the reply puts the question back in the queue with it

### Requirement: An ignored question stays ignored on its machine

Once the answer service on one machine ignores a question, it SHALL keep
ignoring that question, and the asker's replies to `User asks: ` posts
about it, whatever the person posts from another machine.

#### Scenario: Another machine's relay post leaves an ignored question ignored

- **WHEN** one machine ignored a question, the person asks its asker
  something about it from another machine, and the asker replies
- **THEN** on the first machine the question stays ignored throughout

### Requirement: Whom a message reaches is set by its mentions

Unless *A bot's message to a relay reaches the relay's person* applies, an
item of a bot account's message (*An agent's question comes from a bot account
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

In a bot account's message, an item of an open-questions section whose
tag line, or each of whose tag lines, mentions someone SHALL reach only
the people they mention. The inquisitor's *A tag line names whom a posted question
tags* defines tag lines.

#### Scenario: Each item of a bot's post reaches the person its tag line names

- **WHEN** an agent's bot account posts two questions in one
  open-questions section of an `o/web` issue, item 1 with the tag line
  `@maya` and item 2 with a tag line naming the person
- **THEN** the person's answer service shows item 2 and not item 1, and
  Maya's shows item 1, if she subscribes to `o/web`
- **AND** a third item, with no tag line or only the fixed line that says no
  one could be tagged, reaches each subscriber with write access to what it
  concerns
- **AND** on Discord an item with the tag line `<@222>` reaches only the
  person whose Discord user id is `222`, and in a Linear comment an item
  whose tag line is Maya's profile link, or `@maya` where `maya` is her
  Linear display name, reaches only Maya

#### Scenario: An item with two tag lines reaches both people

- **WHEN** an agent's bot account asks a question in an `o/web` issue,
  with the tag lines `@maya` and `@zed`, where `zed` has no write access
  to `o/web`, and the person, Maya and Zed all subscribe to `o/web`
- **THEN** Maya's and Zed's answer services show it, and the person's
  does not

### Requirement: A team or role mention reaches its members

A mention of a GitHub team or a Discord role SHALL count as a mention of
the person, for *Whom a message reaches is set by its mentions*, when
the person's own service reads them as its member: in the teams of their
`gh` login, or in the roles their Discord relay reads for them in the
message's server. So SHALL a mention of a team or role whose
membership the service cannot read for the person, since a missed
mention leaves a question unanswered.

#### Scenario: A team or role mention reaches its members and any person whose membership cannot be read

- **WHEN** an agent's bot account asks a question whose tag line is
  `@o/devs`, the person's `gh` login is in `o/devs`, Bob's is not, and
  Maya's service cannot read her teams, all three subscribing to that
  repository
- **THEN** the person's answer service and Maya's show it, and Bob's
  does not
- **AND** in a Discord message, `<@&789>` reaches the person when the
  relay reads role `789` on them, and also when it cannot read their
  roles

### Requirement: A person with no Discord user id holds no role

A person with no Discord user id configured SHALL hold no role, so no
role mention reaches them, since the service knows no Discord account of
theirs to look up.

#### Scenario: A role mention does not reach a person with no Discord user id

- **WHEN** a Discord message mentions `<@&789>` and the person's
  configuration holds no Discord user id
- **THEN** the person's answer service does not show it, and the relay
  is not asked for their roles

### Requirement: A bot's message to a relay reaches the relay's person

In a bot account's tag line, a mention of a person's relay identity, the
bot account that posts for them, SHALL count as a mention of that person:
on GitHub `@<slug>` for the App whose login is `<slug>[bot]`, on Linear a
mention of the relay's account, and on Discord
`<@id>` with the relay bot's id, which discord-bot's check reports. When a bot
account's message replies to a relay post (*A reply to a relay post is
read per surface*), each untagged item of it SHALL reach that relay's person.

#### Scenario: A bot's reply to a relay post that mentions no one reaches that relay's person

- **WHEN** an agent's bot account replies to the person's relay post with
  a question whose item has no tag line
- **THEN** the person's answer service shows it as a question

#### Scenario: A tag line naming the relay reaches the relay's person

- **WHEN** an agent's bot account asks a question whose tag line names
  the person's relay identity, and Maya also subscribes with write access
- **THEN** the person's answer service shows it, and Maya's does not
- **AND** the same holds for the tag line `@relay-app` on GitHub, when the
  person's relay App's login is `relay-app[bot]`, for `@relay` on Linear,
  when the comment mentions the relay's account by that display name, and for
  `<@555>` on Discord, when the person's relay bot's user id is `555`

### Requirement: A mention is read one way by the post hook and the answer service

The post hook and the answer service SHALL read **mentions** one way,
save that on Linear the hook alone counts a mention in a code span or on
a line right after a `>` line. In a message's text, a mention is each
`@` mention, such as `@login` or `@org/team`, on no `>` line and in no
closed fenced or indented code block or HTML comment filling whole lines;
a mention in a code span, link or inline HTML comment still counts.
Discord differs, below.

#### Scenario: A GitHub mention counts outside quote lines and hidden text

- **WHEN** a comment reads ``Ask @alice, `@bob`, [@carol](https://x/) <!--
  @dave --> or @o/devs``, and another holds `@maya` only on a `>` line, in
  a closed fence, in an indented code block, and in an HTML comment
  filling its own lines
- **THEN** the first mentions `alice`, `bob`, `carol`, `dave` and the team
  `o/devs`, and the second mentions no one

#### Scenario: On Linear a mention right after a quote line counts for the post hook alone

- **WHEN** an agent posts to Linear `> quoted line` and, on the next
  line, `@maya next line`
- **THEN** the post hook counts `maya` as mentioned
- **AND** the answer service does not, since the comment's `bodyData`
  holds that mention inside the blockquote node

#### Scenario: On Linear a mention in a code span counts for the post hook alone

- **WHEN** an agent posts to Linear `` `@maya` ``
- **THEN** the post hook counts `maya` as mentioned
- **AND** the answer service does not, since the comment's `bodyData`
  holds the name as text marked as code, with no mention node

### Requirement: A Discord mention counts on every line

In a Discord message, the post hook and the answer service SHALL count
every mention on every line, `>` lines, HTML comments and code blocks
included, a typed `@login` as well as each `<@id>`, `<@!id>` and
`<@&id>`, since a missed mention lets through a post that tags someone,
and counting too many needs no fact about how Discord shows a message.

#### Scenario: A Discord mention counts on every line

- **WHEN** Discord messages read `> <@1>`, `<@&789>` and `<!-- <@2> -->`,
  one holds `<@3>` inside a closed backtick fence, and one reads ``Run ```
  then`` followed by a fence holding `<@4>`
- **THEN** each mentions its id, however its backtick marks pair
- **AND** the answer service routes a Discord message only by its ids,
  since Discord notifies no one of a typed `@maya`

### Requirement: A Linear mention is a user mention node outside a blockquote

In place of the text rule, the answer service SHALL count as a Linear
comment's mentions, in node order, the `attrs.id` of each node in its
`bodyData` whose type holds both `mention` and `user`, such as
`suggestion_userMentions`, except inside a node of type `blockquote`.

#### Scenario: A Linear mention follows the user, not the name

- **WHEN** a Linear comment mentions Maya, and she later changes her
  display name
- **THEN** the comment still mentions her, by the user id that the
  comment's `bodyData` gives for the mention

#### Scenario: A Linear mention inside a blockquote does not count

- **WHEN** a Linear comment's `bodyData` holds a mention of Maya inside a
  blockquote node and a mention of Bob outside it
- **THEN** the comment mentions Bob and not Maya

### Requirement: In a post to Linear a profile link is a mention

In a post to Linear, the post hook SHALL count each link to a Linear
profile, `https://linear.app/<workspace>/profiles/<user>`, as a mention of
the user whose display name is `<user>`, wherever it would count
`@<user>`, since Linear makes the link a mention node that notifies the
user. In a post to GitHub or
Discord such a link SHALL be no mention, since only Linear reads it as
one.

#### Scenario: A Linear profile link in a post to Linear is a mention

- **WHEN** an agent's post to Linear reads
  `Ask https://linear.app/acme/profiles/maya.`, the link ending a
  sentence, and holds the same link on a `>` line and in a closed fence
- **THEN** the post hook counts `maya`, without the period, as mentioned
  once
- **AND** a deferred list item whose related-decision line is that link counts as tagging `maya`
- **AND** in a post to GitHub, the same text mentions no one

### Requirement: An item that asks the person something is shown once

On GitHub, an issue or pull request shown through questions in its
description SHALL not also be shown for its review request or
assignment. A review request or assignment made after those questions were answered or closed SHALL be shown as an item question, answered only by
a later relay post that names the item and answers no numbered question.
Any request or assignment is dated on GitHub by its newest `review_requested` or `assigned` event, on Linear by the
first poll that finds it.

#### Scenario: A review requested after the description's question is answered is a new question

- **WHEN** a pull request's description asks the person something, the
  person answers, and the author then requests their review
- **THEN** the pull request is shown once before the answer, through its
  description's question, and the request is then shown as an item
  question until a relay post naming the pull request answers it

### Requirement: A log file follows the thread message its asked_in links

A log file that holds a thread copy of a message this machine's polls
have read SHALL follow that thread copy, taking whatever the answer
service decides about the copy, and is never shown on its own.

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
source, a questions-branch log file. The answer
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

### Requirement: Later messages after an answer or a decline are new questions

Each later message in the thread of a question that was answered or
declined SHALL be shown on every machine as a new question of its own,
under the source that names it (*A question asked of the person comes
from one of four sources*), unless no source names it or *Messages judged
clearly not questions are ignored* ignores it; the earlier question stays
as it was.

#### Scenario: A later message in an answered or declined thread is a new question

- **WHEN** a question in a GitHub issue is the asker's next comment after
  a relay post there, so it replies to that post; the person answered the
  question, or declined it with a reply posted, such as filter 2's; and
  then the asker comments again with a question and no mention, or anyone asks something in that issue, mentioning the person
- **THEN** every machine shows the comment as a new question, the asker's
  comment as a reply to the relay post and the mentioning comment as a mention, and the earlier
  question stays as it was
- **AND** if the person instead declined the question with nothing posted,
  on one machine, a later mention of the person there is still shown on
  every machine as a new question, and the earlier question stays closed
  only on that machine

### Requirement: The answer service polls only while it is open

The answer service SHALL poll only while it is open, and nothing SHALL
poll while none is open. It SHALL poll each channel that is on, at
opening and about 60 seconds after each poll ends, for everything since
its **poll position**, the time of the newest message its last poll
read (on Linear, the two times *A Linear poll's positions miss nothing written
while it reads* gives), or, with none saved, the last 14 days, saving each poll position
in the state folder.

#### Scenario: Opening catches up

- **WHEN** the answer service opens after two days closed
- **THEN** it polls each channel that is on for everything since that
  channel's poll position, and saves each new poll position

#### Scenario: The next poll starts about 60 seconds after one ends

- **WHEN** a poll of a channel ends while the answer service stays open
- **THEN** the answer service polls that channel again about 60 seconds
  later

#### Scenario: A new channel is read from 14 days back

- **WHEN** the answer service polls a newly subscribed repository for the
  first time
- **THEN** it reads that repository's messages from the last 14 days

#### Scenario: Nothing polls without an open answer service

- **WHEN** Claude Code sessions with the skill are running, and none has
  its answer service open
- **THEN** no channel or questions branch is polled

### Requirement: The answer service reads the questions branches about every minute

While open, at opening and about every 60 seconds, the answer service
SHALL read every subscribed and lore repository's questions branch, and
fetch every lore repository's default branch. For a subscribed owner, it
SHALL list which of the owner's own repositories have the branch, with one
GraphQL request per 100 repositories, and read only those.

#### Scenario: The questions branches are read about every minute

- **WHEN** the answer service has been open for two minutes
- **THEN** it has read the questions branch of every subscribed and lore
  repository through GitHub's API about three times, and fetched every
  lore repository's default branch into its configured clone as often

#### Scenario: A subscribed owner's questions branches are read

- **WHEN** the person subscribes to an owner with 150 repositories, 2 of
  them with a questions branch
- **THEN** each poll lists the 150 with 2 requests and reads those 2
  branches
- **AND** if one of the 2 is subscribed by name too, the poll still reads
  its branch only once
- **AND** when the list fails for a reason other than a used-up limit, the
  person is told, and the other branches are still read

### Requirement: Questions-branch reads wait for a spent rate limit

When a poll finds GitHub's hourly REST or GraphQL limit used up, the answer
service SHALL read no questions branch, and push no owed file, until that
limit resets, telling the person once. When `gh` cannot tell its login
because the REST limit is used up, the service SHALL tell the person that
reason once, not that `gh` is not logged in.

#### Scenario: Questions-branch reads wait for the rate limit's reset

- **WHEN** a questions-branch read fails while the GraphQL limit is used up
  for 20 more minutes
- **THEN** the person is told once that no questions branch is read for
  those 20 minutes, and no poll reads one in them
- **AND** the polls of issues and comments, which use the REST limit, go on

#### Scenario: Owed files wait for the rate limit's reset

- **WHEN** a poll finds either limit used up, and a file is still owed to
  a questions branch
- **THEN** no push of the file is tried before the reset

#### Scenario: A spent rate limit is not told as a missing login

- **WHEN** `gh` cannot tell its login while the REST limit is used up
- **THEN** the person is told once that GitHub is not polled until the
  reset, and not that `gh` is not logged in

### Requirement: The poll reads every GitHub question source

At each GitHub poll the answer service SHALL read, since its poll
position, each subscribed repository: its new issues and pull requests,
its new comments, reviews and review-thread comments, and its review
requests and assignments naming the person. Each request SHALL send the
`ETag` of its list's last response, `304` meaning nothing new. When
GitHub refuses a request for its rate limit, the service SHALL keep
every poll position and ETag and wait for the reset time, telling the
person once.

#### Scenario: An unchanged list is read with its ETag

- **WHEN** a poll requests a subscribed repository's issue list with the
  `ETag` of its last answer, and GitHub answers `304`
- **THEN** the answer service finds nothing new in that list and keeps
  its poll position and `ETag`

#### Scenario: A poll refused for the rate limit waits for the reset

- **WHEN** GitHub refuses a poll's request for the rate limit, giving a
  reset time 20 minutes later
- **THEN** the answer service sends none of the poll's other requests,
  keeps every poll position and `ETag`, even of the lists read before the
  refusal, since a repository's poll position is one time for all its
  lists, tells the person once that GitHub is not polled until then, and
  polls GitHub next after that time

#### Scenario: A review request, a review-thread reply and a comment on an old issue are found

- **WHEN** since the last poll a pull request in a subscribed repository
  requested the person's review, someone replied in one of its review
  threads to a relay post, and someone mentioned the person in a new
  comment on an issue opened a month earlier
- **THEN** the answer service shows all three as questions asked of the
  person

### Requirement: The poll reads every page of a Linear team's changes

At each Linear poll the answer service SHALL list, page after page, the
team's issues and, apart from them, its comments, each by update time, and
read whole each issue listed or holding a listed comment, with all its
comments. Its pages SHALL be small enough to stay within the points Linear
allows a query and an app an hour.

#### Scenario: A question past the first page is shown

- **WHEN** since the last poll more issues changed in a Linear team than
  one page holds, and one of them has more comments than one page holds
- **THEN** the answer service shows the questions in all the issues and
  comments

#### Scenario: A comment that leaves its issue's update time alone is found

- **WHEN** someone asks the person a question in a new Linear comment, or by
  editing one, and the issue's update time does not move
- **THEN** the next poll reads that issue and shows the question

#### Scenario: An unchanged Linear team costs few points

- **WHEN** 20 teams are polled every minute for an hour, nothing changes in
  that hour, and each poll of a team lists again 100 issues and 100 comments
  that changed in the 60 seconds before the team's positions
- **THEN** the polls of all the teams together cost less than the 2,000,000
  points Linear allows an app an hour

### Requirement: A Linear poll that Linear fails shows nothing and moves nothing

When an issue's read fails for a reason other than Linear's rate limit, the
answer service SHALL send Linear a request that names no issue, to tell the issue's failure from Linear's own. When that
fails too, a list fails, or the rate limit stops a read, the service SHALL show no question that poll found in the team, move
neither its positions nor its last-poll time, count no issue's failure, and
tell the person.

#### Scenario: A Linear page that fails is read again at the next poll

- **WHEN** Linear answers the second page of a team's issues, or the read
  of one of its issues, with HTTP 429
- **THEN** the person is told that the team could not be read, and why, and
  the next poll reads the team again from the same positions
- **AND** no question that poll found is shown, and the team's last-poll
  time stays as it was

#### Scenario: No issue is blamed when Linear itself fails

- **WHEN** Linear fails the read of an issue, and then a request that names
  no issue
- **THEN** the person is told that the team could not be read, and that
  issue's failures are not counted

### Requirement: A Linear poll reads only issues still in its team

A Linear poll SHALL read whole only the issues that Linear gives for the
poll's team when they are read. A stuck item that Linear no longer gives for
the team, because it was moved or deleted, SHALL stop being a stuck item.

#### Scenario: A Linear issue moved to another team is not read for its old one

- **WHEN** an issue is moved to another team after a poll lists it and
  before the poll reads it, or while it is a stuck item
- **THEN** no poll of its old team reads it, and a stuck one is no stuck
  item after its next retry

#### Scenario: A deleted Linear issue stops being stuck

- **WHEN** a stuck issue is deleted
- **THEN** its next retry makes it no stuck item

### Requirement: A question whose Linear issue moved to another team leaves the queue

When a poll of the new team, or the read before a relay post, finds that a
question's Linear issue moved to another team, the answer service SHALL close
on this machine every question of that issue not answered or handled,
assignments included, and drop their pending answers, even when the read
also finds a reply that holds back a post. It SHALL tell the person which issue moved, post nothing and push no
handled file for those questions, and make no request just to look for a move.

#### Scenario: A moved Linear issue's questions leave with a notice

- **WHEN** an issue with three open questions, the person's assignment and
  two others, one of which has a pending answer and is held by a log file,
  is moved to a subscribed team, and the person is then a member of both teams
- **THEN** at the next poll of the new team all three are closed and the
  pending answer is dropped, a notice names the issue and says it moved, and
  nothing is posted and no handled file pushed
- **AND** the poll shows the issue's questions as new ones, those
  answered before the move too, since a question's id holds its issue's identifier, which the move changes, and makes no
  request beyond those for an issue that has not moved

#### Scenario: A post to a moved Linear issue is not made

- **WHEN** an issue is moved to a team that is not subscribed, and the
  person answers one of its questions
- **THEN** nothing is posted, no answer is kept, every question of that
  issue not answered or handled is closed, and the person is told that the issue moved
- **AND** if an earlier answer to that question was pending, its text is
  shown once, though never the text for a question with a category
- **AND** the same holds when the thread read before the post also finds
  a reply not shown with the question

### Requirement: A Linear poll's positions miss nothing written while it reads

A Linear team SHALL have a poll position for its issues and one for its
comments: the newest update time on the first page of each list, or the old
position when that is newer or the list is empty. Each list SHALL start 60 seconds
before its position, in case Linear shows a write late. An issue or comment
SHALL cause no read when the last poll to save its positions listed it with
the same update time.

#### Scenario: A change made while Linear's pages are read is not lost

- **WHEN** while a poll reads a later page, someone asks the person a
  question in an issue of a page it has already read
- **THEN** the next poll reads that issue again and shows the question

#### Scenario: A comment Linear shows late is found

- **WHEN** a comment whose update time is 2 seconds before a poll's position
  is shown by Linear only after that poll
- **THEN** the next poll reads its issue and shows its question

#### Scenario: An unchanged Linear issue is not read again

- **WHEN** a poll has read an issue, and the next one lists it again because
  of the 60 seconds
- **THEN** the next poll reads it only if it or one of its comments changed

#### Scenario: A Linear team with no change keeps its position

- **WHEN** Linear lists no issue and no comment of a team
- **THEN** the poll reads no issue and keeps both positions

### Requirement: The answer service reads GitHub as the person, and Linear and Discord as their relays

The answer service SHALL read GitHub with the person's `gh` login, and
use the GitHub relay identity only for the checks of *Setup checks each
relay identity before its channels are used*, and to post, edit and
delete its own relay posts. It SHALL read Linear as the Linear relay
identity, only through linear-app's `query`, and Discord as the Discord
relay identity, each of which also posts.

#### Scenario: Reading uses the person's gh login and posting the relay

- **WHEN** the answer service reads a subscribed repository's issues,
  then relays an answer there
- **THEN** it reads through the person's `gh` login, and posts as the
  GitHub relay identity

#### Scenario: Linear is read by its relay through query

- **WHEN** the answer service reads a subscribed Linear team
- **THEN** it runs linear-app's `query` as the Linear relay identity, and
  holds no Linear token of its own

#### Scenario: Discord is read by its relay

- **WHEN** a subscribed Discord channel is read
- **THEN** it is read as the Discord relay identity, which also posts
  there

### Requirement: A Linear team is read and posted in only while the person is its member

Before each poll of a subscribed Linear team, and in setup, the answer
service SHALL read through the Linear relay whether the person's Linear user, the
`linear` object's `user`, is a member of the team. While the person is not
a member, while that read fails or finds no such team, or while `user` is
unset, the service SHALL show none of
the team's questions except each with a pending answer, post nothing
there, and say why in setup.

#### Scenario: A team the person left is no longer shown

- **WHEN** the person leaves the Linear team `ENG`, whose questions the
  service showed, and the Linear relay stays in it and could still read it
- **THEN** at the next poll of `ENG` the service shows none of its
  questions and posts nothing there, and setup shows that the person is
  not a member of `ENG`

#### Scenario: The person's pending answer in a team they left stays shown

- **WHEN** the person leaves the Linear team `ENG`, where one of its
  questions has their pending answer and another has none
- **THEN** the service still shows the first question, with the answer's
  text and why it waits, so the person can drop the answer or pass it on
  themselves
- **AND** it does not show the second, and its relay does not post the
  pending answer

#### Scenario: A membership that cannot be read keeps the team hidden

- **WHEN** the read of whether the person is a member of `ENG` fails, or
  the `linear` object has no `user`
- **THEN** the service shows none of `ENG`'s questions except each with a
  pending answer, and posts nothing there, and setup says why

### Requirement: A team the person left stays hidden when it is not subscribed

When the answer service holds questions of a Linear team that is not
subscribed, each poll SHALL also read whether the person's Linear user is a
member of it. Once a read finds that they are not, the service SHALL show
none of the team's questions except each with a pending answer, and tell
the person why, until a read finds that they are. A read that fails SHALL
change nothing, so it never hides a team the person is in.

#### Scenario: Unsubscribing from a team the person left keeps it hidden

- **WHEN** the person leaves the Linear team `ENG`, a poll reads that, and
  they then unsubscribe from `ENG`
- **THEN** the service still shows none of `ENG`'s questions except each
  with a pending answer, which the person can still drop

#### Scenario: A person who leaves an unsubscribed team no longer sees its questions

- **WHEN** the person unsubscribes from `ENG`, whose questions the service
  still shows, and then leaves `ENG`
- **THEN** at the next poll the service hides `ENG`'s questions except each
  with a pending answer, and tells the person why
- **AND** it shows them again once a poll reads that the person is back in
  `ENG`

#### Scenario: A failed read hides no unsubscribed team

- **WHEN** `ENG` is not subscribed, no read has found that the person left
  it, and the read of their membership fails
- **THEN** the service still shows `ENG`'s questions

#### Scenario: Changing the Linear user ignores reads of the one before

- **WHEN** a read found that the person is not a member of the unsubscribed
  team `ENG`, and they then give setup another Linear user
- **THEN** the service shows `ENG`'s questions until a read finds that the
  new user is not a member

### Requirement: A Discord thread is read with its first message

When the answer service reads a Discord thread, it SHALL read the
thread's first message by following the `message_reference` of the
placeholder that stands for it inside the thread, since Discord keeps
that message in the parent channel. Apart from that placeholder, it
SHALL skip every message with no text and no attachments, such as one
holding only an embed.

#### Scenario: A thread's first message is read through its placeholder

- **WHEN** the service reads a thread started on a message that asks the
  person a question, and the thread also holds a message with only an
  embed
- **THEN** the thread's messages, as read, start with the question's
  message, reached through the placeholder's `message_reference`
- **AND** the embed-only message is skipped

### Requirement: A Discord poll reads the channel and the threads in play

Each Discord poll SHALL read, past the last message seen in each, the
channel, the channel's active threads, the threads started on the messages
it reads in the channel, the threads of the channel's questions not yet
answered or handled, questions waiting for the asker included, and threads
whose last read failed, stuck ones only when due a retry.

#### Scenario: A question's thread is read though no longer active

- **WHEN** a Discord question moved into a thread that Discord no longer
  lists as active, and the question is still open
- **THEN** each poll still reads that thread for new messages

#### Scenario: A thread started on an older message is read while active

- **WHEN** someone asks the person a question in an active thread whose
  first message is older than the last one a poll saw in the channel, or
  was deleted
- **THEN** the poll finds the question

#### Scenario: A thread whose read failed is read at the next poll

- **WHEN** one poll could not read an active thread, and Discord archives
  the thread before the next poll
- **THEN** the next poll still reads the thread

#### Scenario: Active threads that cannot be listed are told

- **WHEN** Discord refuses the list of a channel's active threads
- **THEN** the poll tells the person, and still reads the channel and the
  other threads named above

### Requirement: A Discord poll reads back at most 1,000 messages in a place

In each channel or thread, a Discord poll SHALL read back from the newest
message until it reaches the last one it saw, 14 days ago if it has seen
none, or 1,000 messages. It SHALL count the messages it skips, such as a
notice that someone joined, toward the 1,000. When it stops at 1,000, it
SHALL tell the person that older messages were not read.

#### Scenario: A Discord gap over 1,000 messages is cut with a notice

- **WHEN** a Discord channel got 1,200 messages since the last poll
- **THEN** the poll reads the newest 1,000 and tells the person the older
  ones were not read, and the next poll reads only newer messages

#### Scenario: A Discord page with unreadable items is not the last

- **WHEN** the latest 100 messages of a Discord channel include a notice
  that someone joined, and older ones came since the last poll too
- **THEN** the poll reads the older ones as well
- **AND** the read just before a relay post reads them too

### Requirement: An item that fails three polls in a row is retried hourly

When reading an item, such as a GitHub or Linear issue or a Discord
thread, fails in three polls in a row, the answer service SHALL tell the
person, move the poll position of the item's repository or channel past
it, and try it again about every hour, as a stuck item, until a read
succeeds; from then on, polls treat it like any other item.

#### Scenario: A thread the relay cannot read is retried hourly

- **WHEN** three polls in a row cannot read a Discord thread holding an
  open question, since the relay lost access to it
- **THEN** the person is told once, the channel's other messages are read
  as usual, and the thread is tried again about every hour
- **AND** once a read of the thread succeeds, every poll reads it again

#### Scenario: A Linear issue that cannot be read does not block its team

- **WHEN** three polls in a row cannot read one of a Linear team's changed
  issues, while Linear answers other requests
- **THEN** each poll shows the questions of the team's other issues, the
  third tells the person that the issue is skipped and moves the team's
  positions past it, and the issue is tried again about every hour until a
  read succeeds

### Requirement: A stuck Discord thread keeps its questions' answers

While a Discord thread is a stuck item and cannot be read just before a
post, the answer service SHALL make no new post about a question in the
thread, in it or in its channel. It SHALL keep the stopped answer pending. A stuck thread SHALL
hold back no post about a question outside it, and no edit of a post made
in the channel.

#### Scenario: A stuck thread's answer is kept until a poll reads the thread

- **WHEN** the person answers a question in a stuck thread, and the read
  just before the post fails
- **THEN** nothing is posted and the answer is kept pending
- **AND** once a poll reads the thread, the question goes back into the
  queue with the answer kept

#### Scenario: A stuck thread takes a post once it can be read

- **WHEN** the person answers a question in a stuck thread, and the read
  just before the post succeeds
- **THEN** the answer is posted

#### Scenario: A stuck thread holds no other question's post

- **WHEN** a channel's thread is stuck, and the person answers a question
  asked in the channel outside that thread
- **THEN** the answer is posted

#### Scenario: A stuck thread holds no edit in its channel

- **WHEN** the answer to a message was posted in its channel, the thread
  started on that message is stuck, and the person edits the answer
- **THEN** the post in the channel is edited

### Requirement: A question asked inside a deleted Discord thread leaves the queue

When Discord reports a thread deleted, not only unreadable, a question
asked inside it and not yet answered or handled SHALL leave the queue
with a notice, and nothing SHALL be posted for it. A question whose
message started the thread SHALL be relayed and read in its channel
again.

#### Scenario: A deleted thread's question leaves with a notice

- **WHEN** a poll finds deleted a Discord thread holding an open question
  asked inside it, and a thread started on another question's channel
  message
- **THEN** the first question leaves the queue, the person is told, and
  nothing is posted; the second is relayed and read in its channel again

### Requirement: An answer is relayed as the person's words

The answer service SHALL relay an answer by posting, as the relay
identity in the question's thread, `User says: ` and the answer exactly
as confirmed, keeping the post's id in the state folder. On Discord it
SHALL use discord-bot without header options and with mention rewriting
on, showing the person its warnings after each post and edit.

#### Scenario: An answer is posted with its prefix

- **WHEN** the person answers, with "Back off, capped at a minute.", a
  question asked in a comment on a GitHub issue
- **THEN** the relay identity comments on that issue
  `User says: Back off, capped at a minute.`, ending with a `Re: ` line
  holding the question comment's URL, and the comment's id is saved in
  the state folder

#### Scenario: An answer stays in its thread

- **WHEN** the person answers a GitHub review comment, a comment on a
  Linear issue, or a Discord message
- **THEN** the relay replies in that review thread, comments in that
  Linear comment thread, or replies to that Discord message

#### Scenario: A Discord relay post has no header and pings whom the person names

- **WHEN** the person confirms the Discord answer "ask @maya, see #ops",
  and the channel's server has a member maya and a channel ops
- **THEN** the relay posts with none of `--agent`, `--session` or
  `--project`, so the message starts `User says: ask `, then a mention of
  maya that notifies her, and `#ops` links to that channel

#### Scenario: An unmatched Discord name is shown to the person

- **WHEN** discord-bot posts or edits a Discord relay post warning that
  `@maya` matched no single member
- **THEN** `@maya` stays plain text and pings no one, and the person is
  shown that warning after the post or edit

### Requirement: A post goes out only from a preview of the question on screen

Of the posts the person confirms, the answer service SHALL post only
what a preview made for the question on screen showed, unchanged.
Another question taking the screen, or an edit to the one shown, SHALL
void that preview, so the person's next confirmation posts nothing and
the service shows the question now on screen, with any rephrasing made in discussion, and the preview of the typed text as an answer to that question. A
post the answer service makes by itself needs no preview.

#### Scenario: A preview for another question posts nothing

- **WHEN** the person previews an answer to one question, then another
  question takes the screen before they confirm
- **THEN** their confirmation posts nothing, and the answer service makes
  a new preview for the question now on screen

#### Scenario: A confirmation as a question arrives posts nothing

- **WHEN** a question takes the screen while the person is typing an
  answer to the one before, and the person confirms
- **THEN** the answer service posts nothing and shows the new question,
  with any rephrasing, and the preview of the typed text as an answer to
  the new question
- **AND** the person's next confirmation posts that preview

### Requirement: A GitHub or Linear relay post names its question in a Re line

A relay post on Linear or GitHub SHALL end with a `Re: ` line holding
the URL of the comment holding the question it names or, for a question
in a GitHub description, a review request or an assignment, the item's. In a
review thread it SHALL add the line only to name a comment other than
the one starting the thread, which a post without it names. On Discord
a relay post SHALL name its question by replying to it.

#### Scenario: A relay post names its question in its Re line

- **WHEN** the person answers three questions: one that a Linear comment
  asks, a Linear issue assigned to them, and a GitHub pull request's review
  request
- **THEN** the relay posts end with `Re: ` and, in turn, that comment's
  URL, the Linear issue's and the pull request's
- **AND** the Linear comment's URL takes the form the inquisitor's
  scenario *Where an asked_in may be written* gives, and the Linear
  issue's takes that form without its `#comment-` part, so neither has a
  title slug

#### Scenario: A question in a description is named by its item

- **WHEN** a question is in a GitHub pull request's description, and the
  person answers it
- **THEN** the relay post ends with `Re: ` and the pull request's URL

#### Scenario: A review-thread relay post names a later question in its Re line

- **WHEN** the person answers a question in a reply within a GitHub
  review thread, not in the review comment starting it
- **THEN** the relay post replies in that review thread and ends with
  `Re: ` and that reply's URL
- **AND** a relay post answering the review comment that starts the
  thread has no `Re: ` line, and names that comment

### Requirement: An answer whose own last line starts with Re is reworded, not posted

The answer service SHALL NOT post an answer, or an edit of a relay post,
whose own last line starts with `Re: `, which a reader would take for the
line naming a question, and SHALL ask the person to reword it.

#### Scenario: An answer ending in its own Re line is sent back for rewording

- **WHEN** the person confirms an answer whose last line is
  `Re: https://github.com/o/api/issues/7#issuecomment-1`
- **THEN** the answer service posts nothing and pushes no file, and asks
  the person to reword the answer
- **AND** an answer holding `Re: ` anywhere but at the start of its last
  line is posted as usual

### Requirement: A relay post is posted by a host command, unvetted

The answer service itself, not the model, SHALL post by running the
relay identity's skill's script with no shell, as an argument vector,
giving the text on standard input or in a private file, as that script
takes it. Since a relay post
holds the person's confirmed words, neither
prose's pass nor the inquisitor's filters or post hook SHALL apply to
it. The service SHALL post no text matching a token shape the
inquisitor spec's *The credential patterns are a closed list of token
shapes* lists.

#### Scenario: A relay post carries no prose footer and is not vetted

- **WHEN** the service relays an answer the person confirmed, and the
  answer holds a question, text the inquisitor's post hook vets in an
  agent's post
- **THEN** the post holds the words the person confirmed in the preview,
  with no prose footer, and no hook blocks it: only the service's own
  credential scan applies

#### Scenario: A post's text file is private

- **WHEN** a relay post's text is passed to the relay identity's skill in
  a file
- **THEN** the file has mode 0600, in a directory only the person's user
  can read

#### Scenario: Shell syntax in an answer runs nothing

- **WHEN** the person's answer holds `$(rm -rf ~)` and a backtick
- **THEN** the relay post holds that text as written, and no shell runs it

#### Scenario: An answer holding a credential is not posted

- **WHEN** the person's answer, or their edit of a relay post, holds a
  string shaped like a GitHub access token
- **THEN** nothing is posted or changed, and the person is told why

### Requirement: On GitHub a relay post runs github-app's api

On GitHub the answer service SHALL post, edit and delete by running github-app's script
with its `api` subcommand, giving the text on standard input; that script
fetches and keeps the relay's token itself, so the service never has it.

#### Scenario: A GitHub relay post goes through github-app's api

- **WHEN** the person relays an answer to a GitHub question, later edits
  it, and the service deletes one of its own automatic GitHub posts, those
  it makes without the person (*An automatic post is deleted when another
  relay post came first*)
- **THEN** the answer service posts, edits and deletes through
  github-app's `api` as the relay identity, passing the post's and the
  edit's text on standard input, and never holds the relay's token itself

#### Scenario: A Linear relay post goes through linear-app

- **WHEN** the person relays an answer to a Linear question and later
  edits it
- **THEN** the answer service posts the answer with linear-app's `post`
  and edits it with `edit`, each text in a private file named by
  `--body-file`, and no request the service makes itself holds the
  relay's token
- **AND** the service takes the `url` that `post` prints, removes the
  issue's title slug, keeps the `#comment-` anchor, and records the result
  as the `answer_link` of the question's log file, since a Linear
  `answer_link` is a slugless URL
  (the inquisitor's scenario *Where an answer_link may be written*)

#### Scenario: An automatic Linear post is deleted through linear-app

- **WHEN** the service deletes one of its own automatic Linear posts
  (*An automatic post is deleted when another relay post came first*)
- **THEN** it runs linear-app's `delete` for it, and no request the
  service makes itself holds the relay's token

### Requirement: The service reads the Linear relay's user id from linear-app's check

The answer service SHALL take the Linear relay's user id, which it needs
to find mentions of the relay and the relay's own posts, from the
`userId` that linear-app's `check` reports when setup checks the relay.

#### Scenario: The relay's user id comes from check

- **WHEN** setup checks the Linear relay, and a later poll looks for
  mentions of it
- **THEN** setup keeps the `userId` linear-app's `check` reported, the
  poll uses it without running `check` again, and the service holds no
  token of the relay's

### Requirement: A failed relay post is reported to the person

When a surface refuses a relay post or its edit, or the relay identity's
command fails, the answer service SHALL tell the person why nothing was posted or
changed, as the surface or skill says. A failed question to the asker SHALL leave its question as
it was, and a failed automatic post SHALL leave its question shown as
unanswered; a failed answer stays pending (*An answer that cannot reach
its thread is kept pending*).

#### Scenario: A failed question to the asker or automatic post leaves its question unanswered

- **WHEN** the relay's command fails on the person's question to the
  asker, or on a `Recorded answer: ` post the answer service makes by
  itself
- **THEN** the person is told why nothing was posted, and the question
  shows as unanswered, not waiting for the asker

### Requirement: An answer that cannot reach its thread is kept pending

The answer service SHALL keep a confirmed answer that cannot be posted
in its thread as **answered, not relayed**, on this machine's **pending
list**, with the thread it must go to, when its channel is off or not
subscribed on this machine, its post is refused or fails, or the fetch before
posting failed or found a reply not shown with the question. It SHALL tell only the
person that the asker has not got such an answer, and show its text to
relay by hand.

#### Scenario: A refused answer is kept pending

- **WHEN** the person confirms an answer and Discord refuses the relay
  post, as for lack of permission
- **THEN** the answer service keeps the answer as answered, not relayed,
  its question leaves this machine's queue, and the person is told the
  asker has not got it and shown its text to relay by hand

### Requirement: A pending answer returns to the queue once its channel works again

A pending answer SHALL return to the queue, its text kept, posted only
once confirmed again. One kept because its channel was off, unsubscribed
or refused the post for lack of permission returns once that channel is
subscribed and on. A channel whose posting check could not run turns on
when the relay identity's own check passes, at opening or at a later
poll. One whose fetch before posting failed returns once a later poll of
its channel succeeds and its thread is not a stuck item.

#### Scenario: A pending answer returns to the queue once its channel passes its check

- **WHEN** a pending answer's channel was off, and that channel's check
  then passes
- **THEN** the question goes back into the queue with the answer kept,
  and is posted once the person approves it again

#### Scenario: A returned answer still shows after the service is reopened

- **WHEN** a pending answer has returned to the queue, and the person closes
  the answer service and opens it again
- **THEN** its question shows the kept answer's text, and that the answer
  returned to the queue and must be confirmed again, as before closing, and
  not as a plain open question

#### Scenario: Where no check reads posting rights, the identity's own check returns the answer

- **WHEN** a pending answer's thread is in an off channel where no check
  can read posting rights, and the relay identity's own check last passed
- **THEN** at the next opening the answer returns to the queue, kept,
  and setup still shows the posting check as not checked

#### Scenario: An answer held back by a failed fetch returns after a good poll

- **WHEN** GitHub refuses the fetch before a relay post for its rate
  limit, and the first poll of that channel after the reset succeeds
- **THEN** the question goes back into the queue with the answer kept,
  and is posted once the person approves it again
- **AND** while the answer's issue or thread is a stuck item, the answer
  stays pending

### Requirement: A pending answer that no check returns waits for the person

A pending answer SHALL stay pending unless *A pending answer returns to the
queue once its channel works again* returns it, or its question is closed, answered or handled. That
requirement never returns one after a refusal for
its text, or for a cause the service cannot tell. The answer SHALL be shown
with the surface's error.

#### Scenario: A text refused for its length stays pending after a recheck

- **WHEN** Linear refuses a relay post as too long, and the check of
  posting in that channel later passes
- **THEN** the answer stays pending until the person edits or drops
  it, and does not go back into the queue
- **AND** its question view shows `Kept pending: ` and Linear's reason

#### Scenario: A refusal the service cannot place waits for the person

- **WHEN** Discord refuses a relay post with an error the answer service
  cannot place, and the channel's check later passes
- **THEN** the answer stays pending, shown with Discord's error

### Requirement: A refused token request counts as lack of permission

When a relay post fails and linear-app says the request that failed was
the one for a new token, the answer service SHALL take the post as refused
for lack of permission, never for its text, if Linear answered that request
with any HTTP 4xx status but 408 and 429. With any other status, or when
Linear could not be reached, it SHALL take the post as failed, not refused.

#### Scenario: A refused token request is a refusal for lack of permission

- **WHEN** Linear answers linear-app's request for a new token with HTTP
  400, so a relay post in the team `ENG` fails
- **THEN** the answer is kept pending and `ENG` is off
- **AND** when a later opening finds the Linear relay's checks pass, `ENG`
  is on and the answer returns to the queue, kept
- **AND** when Linear gives the token but answers the comment with HTTP
  400, that status alone does not turn `ENG` off

#### Scenario: A failed or rate-limited token request is not a refusal

- **WHEN** Linear answers linear-app's request for a new token with HTTP
  408, 429 or 503, or can't be reached, so a relay post in the team `ENG`
  fails
- **THEN** the answer is kept pending and `ENG` stays on

### Requirement: A person edits, posts or drops a pending answer from its question view

From a pending answer's question view, the person SHALL be able to edit
it, drop it, or, only where the service may post in the question's
channel, post it after a preview. Dropping it SHALL post nothing, close
its question in the person's answer service on this machine for good, and
push a handled file for each *unanswered* questions-branch file holding it
(*A handled file closes a questions-branch question*).

#### Scenario: A dropped pending answer is never posted

- **WHEN** the person drops a pending answer
- **THEN** it leaves the pending list, nothing is posted for it, and its
  question is closed on this machine and never shown there again,
  whatever its thread holds
- **AND** the service pushes a handled file for each *unanswered*
  questions-branch file holding the question

#### Scenario: An edited pending answer is posted as edited

- **WHEN** Linear refused a pending answer as too long, and the person
  shortens it and posts it while its channel is on and subscribed on
  this machine
- **THEN** the shortened text is posted once the person confirms its
  preview, and the answer leaves the pending list
- **AND** if Linear refuses the shortened text too, it stays pending,
  shown with the new reason
- **AND** while its channel is off, the answer service offers no post,
  and the person may relay the text by hand and then drop the answer

### Requirement: A settled question's kept answer is dropped at an opening

Each opening of the answer service SHALL drop each kept (pending) answer, its
question back in the queue or not, whose question is answered, handled, closed or
ignored, whatever settled it, and tell the person once, in the transcript,
showing the answer's text unless the question has a category. It SHALL drop none while a post is running, since
that post may keep its answer again; the next opening drops them.

#### Scenario: An answer kept for a question answered elsewhere is dropped

- **WHEN** the question of a kept answer is back in the queue, and then the person's
  other machine answers its question
- **THEN** the next opening drops the kept answer and tells the person
  once, in the transcript, with its text
- **AND** when that question has a category, the message leaves out the
  answer's text
- **AND** a kept answer whose question is not settled stays

#### Scenario: No kept answer is dropped while a post runs

- **WHEN** the answer service opens while a post is running
- **THEN** it drops no kept answer

### Requirement: An answer's post that finds its question answered or handled drops the kept answer

When the post of an answer finds its question already answered or handled,
the answer service SHALL drop the question's kept answer, if it has one, and
show that answer's text once, in the transcript. For a question with a
category it SHALL show no text.

#### Scenario: A post that finds its question answered tells the kept answer

- **WHEN** the person posts an edit of a kept answer, and the thread holds
  another machine's relay post answering the question
- **THEN** nothing is posted, the kept answer is dropped, and the kept
  answer's text, not the edit's, is shown in the transcript, and not again
  at the next opening

#### Scenario: A post that finds its question answered may have no text to tell

- **WHEN** the post of an answer finds its question answered, and the
  question has no kept answer, or has a category
- **THEN** no answer's text is shown

### Requirement: A questions-branch answer's file is pushed after its post

When an answer gets an answer file and the fetch of its thread just before
its post lets it go out, the answer service SHALL record the
**owed push** in the state folder, post, add the post's URL to the
record, and push the file with that URL as its `answer_link`, retrying a
failed push at each poll and opening. The record of a post that fails
is dropped and its answer kept pending; one still lacking its URL at the
next opening is dropped too.

#### Scenario: An owed push survives a crash

- **WHEN** an answer's relay post goes out, and the answer service stops
  before pushing the answer file
- **THEN** at its next opening it pushes the answer file it recorded as
  owed
- **AND** had it stopped before adding the post's URL to the record, it
  drops the record and pushes no file, and the question shows as answered
  by its relay post

### Requirement: An owed push refused for good is not retried

The answer service SHALL NOT retry any owed push the `log` or `cite`
command refuses for a reason that will not change, such as lack of access, telling the person
what was not logged, and why.

#### Scenario: A push the log command refuses for good is not retried

- **WHEN** the `log` command refuses an owed push for lack of access, for
  a rule on the branch that refuses direct pushes, for a relay post it
  cannot read to copy the answer from, or for a credential its scan finds
  in the answer
- **THEN** it is not retried, and the person is told so and why

### Requirement: An answer whose thread is unreachable here is logged at once

When a questions-branch question has no thread, or its channel here is
off or unsubscribed, the answer file, with no `answer_link`, SHALL be
pushed as an owed push without fetching the thread, once the answer is confirmed or its refused relay post turns the channel off. No such push is made for a question with a category, or one whose more visible record awaits confirmation (*The preview warns before a record goes somewhere more visible*). An answer with **no thread** is never kept pending.

#### Scenario: An answer to a questions-branch question is logged at once

- **WHEN** the person confirms an answer to a thread copy a
  questions-branch file holds, while the thread's channel is off or once
  the surface's refusal of the relay post turns it off
- **THEN** the `log` command pushes an answer file naming that file, with
  no `answer_link`, and the answer stays pending, since this question has a thread

#### Scenario: A failed push of an answer with no thread is retried

- **WHEN** the person answers a question shown from its questions-branch
  file, which has no `asked_in`, and the push fails for want of network
- **THEN** the push stays owed in the state folder and is retried at each
  poll and opening until it lands or *An owed push refused for good is
  not retried* stops it,
  and the answer is not kept pending

#### Scenario: An answer held back by a new message pushes no file

- **WHEN** the person confirms an answer whose thread's channel is on, and
  the thread, fetched just before the relay post as *A questions-branch
  answer's file is pushed after its post* says, holds a reply not shown with
  the question
- **THEN** nothing is posted or pushed, and the answer stays pending

### Requirement: An answer logged at once gets a new file only when posted edited

When the person later posts an answer whose file was pushed at once,
the answer service SHALL push a new answer file, naming the same
questions-branch file as the first, only if its text was edited.

#### Scenario: An edited answer pushed at once pushes a new file when posted

- **WHEN** the person edits an answer whose file this machine pushed at
  once, and posts it once its channel is on
- **THEN** the `log` command pushes a new answer file naming the same
  file, with the relay post's URL as its `answer_link`; posted unedited,
  it pushes no second file

### Requirement: A relay post can be edited where it was posted

The answer service SHALL let the person edit the latest relay post
naming a question, and SHALL edit it in place, as
the relay identity that posted it, found by the id the state folder keeps
or, where this machine lacks it, in the question's thread. The edit SHALL
keep the `Re: ` line, any `question <n>: ` naming which of the post's
questions it answers, and a `User says: ` or `User asks: ` prefix; an
automatic post's prefix, `Recorded answer: ` or `Inquisitor: `, becomes
`User says: `.

#### Scenario: An answer is edited in place

- **WHEN** the person edits an answer they relayed on Linear
- **THEN** the Linear relay updates its own comment, which still starts
  with `User says: ` and keeps its `Re: ` line and any `question <n>: `, and
  posts no new comment

#### Scenario: An edited automatic post becomes the person's words

- **WHEN** the person edits a post that starts with `Recorded answer: `
- **THEN** the relay updates that post, which now starts with
  `User says: ` and holds the text the person confirmed

#### Scenario: An edit on another machine finds the post in the thread

- **WHEN** the person edits, on their second machine, a Linear answer
  relayed from their first
- **THEN** the answer service finds the relay post in the question's
  thread and edits it

### Requirement: An edit to a questions-branch answer pushes a new log file

When an edit the surface accepts leaves a `User says: ` answer to a
questions-branch log file's question that has no category, the answer service SHALL push a new answer file. It pushes none when another answer, not an earlier text of this one, answers that log file. The new file names the log file in `answers`, unless that log file is the earlier answer. It holds the question of the earlier text's answer file or, if none, the question the person saw. The newest file counts as the answer.

#### Scenario: Editing an agreed recorded answer into the person's words pushes a log file

- **WHEN** the person agreed to the recorded answer shown for a thread
  copy an unanswered log file holds, then edits that post so it starts
  with `User says: `
- **THEN** the script pushes a new log file holding the question as the
  person saw it and the edited answer, the question's first answer file
  there, since agreeing pushed none

#### Scenario: Editing a logged answer pushes a new log file

- **WHEN** the person edits a relayed `User says: ` answer to a
  questions-branch log file's question, and the log file's only answer is
  the answer file the answer service pushed for that answer's earlier
  text
- **THEN** the script pushes a new log file naming that log file,
  holding the earlier answer file's question and the edited answer, with
  the relay post's URL as `answer_link`, and leaves both earlier files
  unchanged
- **AND** when the earlier text's file was pushed with no `answers`, for a
  question no file held, the new file has no `answers` and holds that
  file's question
- **AND** the new file is the one that counts

### Requirement: The person can ask the asker

The answer service SHALL let the person ask the asker for clarification
instead of answering, posting the clarifying question as it posts an
answer, except that the post starts with `User asks: ` and tags the
asker when the asker is a person. The question then waits for the asker.

#### Scenario: A clarifying question goes to the asker's thread

- **WHEN** the person asks Maya, who asked a question on Linear, what she
  means by "soon"
- **THEN** the Linear relay posts, in the question's comment thread, a
  comment that starts with `User asks: ` and mentions Maya

### Requirement: A question's state is kept, never rebuilt from a page

The answer service SHALL keep each question's state in the state folder.
The newest of the person's relay posts naming a question this machine has
not ignored, from any machine, sets the question's state: `User says: ` or `Recorded answer: ` to answered, `Inquisitor: ` to
handled, `User asks: ` to waiting for the asker. A Discord poll SHALL record only messages newer than the last
it saw, and no poll SHALL rebuild a known state from a page.

#### Scenario: A relay reply marks the question answered on every machine

- **WHEN** the person answered a Linear question on one machine, and the
  state folder of another holds no record of it
- **THEN** the other machine shows the question as answered once a poll
  finds the relay post in the thread

#### Scenario: A question keeps its state while one of its places goes unread

- **WHEN** a poll reads a Discord question's channel but cannot read the
  thread it moved into
- **THEN** the question keeps the state it last had, and a question
  handled or answered on this machine stays so whatever a fetched page
  shows

#### Scenario: Editing or deleting a Discord message leaves its question alone

- **WHEN** someone edits or deletes a Discord message after a poll read it
- **THEN** no later poll changes its question, or finds a new question
  in the edited text

#### Scenario: An answer to one question leaves another in the thread open

- **WHEN** a GitHub issue's conversation holds two comments that each tag
  the person, and the relay has answered the second, naming it
- **THEN** the second shows as answered and the first as unanswered

#### Scenario: An automatic post marks the question answered or handled for the person

- **WHEN** the latest relay post naming one question starts with
  `Recorded answer: `, and the latest naming another starts with
  `Inquisitor: `
- **THEN** the first is listed as answered for the person and the second
  as handled for them, where the person can see and edit what was
  posted, and neither is in the queue

#### Scenario: A clarifying question waits for the asker's reply

- **WHEN** a question's latest relay post starts with `User asks: `
- **THEN** the question shows as waiting for the asker until the asker
  replies, whether or not with a question, and then the reply is shown
  with the question it answers

#### Scenario: Asking back about an item question waits for the asker's reply

- **WHEN** the person asks back about a review request, or about an issue
  assigned to them on GitHub or Linear
- **THEN** the item question shows as waiting for the item's author, who
  asked it, and the author's reply brings it back to the queue, shown with
  that reply
- **AND** asking back again leaves it waiting again
- **AND** the same holds after the review request or assignment is
  withdrawn
- **AND** the same holds after a newer review request or assignment is
  made, and the newer one's item question is shown too
- **AND** an earlier request's item question, or a question in a GitHub
  item's description, that was answered before the newest request stays
  answered
- **AND** once the person declines the item question and nothing is
  posted, the author's reply is judged as a new message

### Requirement: A questions-branch question's state is read from its branch

A questions-branch file SHALL count as answered once it stops being *unanswered*, as the inquisitor's Purpose defines that word. Only a handled file naming it SHALL close it, on every machine and for good; closing takes it off the queue but does not make it answered. Its thread copy is a question of its own: answering
that copy on a machine where it is still open still pushes a log file.

#### Scenario: An answer to a closed file's thread copy still logs

- **WHEN** a handled file names a questions-branch file, and the person
  answers its thread copy on a machine where that copy is still open
- **THEN** the answer is relayed, and a log file naming that
  questions-branch file is pushed

### Requirement: The thread is read again before a post

The answer service SHALL show with a question each reply that goes with it
(*A reply pairs with the latest relay post to its asker in its thread*) and
each one that held back a post to it. Before each relay post it SHALL fetch
the thread again and post nothing if the fetch fails, a relay post there
makes the question answered or handled, or a reply not shown with the
question is there, even the person's, telling them why. An automatic
post so held back leaves its question unanswered.

#### Scenario: Replies since the question are shown

- **WHEN** one reply goes with a question, and another held back a post
  to it
- **THEN** both replies are shown with the question, which stays unanswered

#### Scenario: An answer relayed elsewhere is not posted twice

- **WHEN** the person relays an answer, and the thread already holds a
  relay post answering the question, made from another machine on Linear
  or Discord
- **THEN** nothing is posted, and the question shows as answered

#### Scenario: A new reply stops the post

- **WHEN** the person relays an answer after the asker has replied in the
  thread since the question was shown
- **THEN** nothing is posted, the asker's reply is shown, and the answer
  is kept pending
- **AND** had the service been about to post an automatic reply, nothing
  is posted, and the question is shown as unanswered with that reply
- **AND** a reply the person themselves wrote there since the question
  was shown has the same effects as the asker's

#### Scenario: A failed fetch stops the post

- **WHEN** the fetch of a thread just before a relay post fails
- **THEN** nothing is posted, the person is told, and an answer the
  person confirmed is kept pending

#### Scenario: A thread read that fails on a later page stops the post

- **WHEN** the fetch just before a relay post reads the first page of a
  Linear issue's comments, and Linear refuses the second
- **THEN** it counts as a failed fetch, and nothing is posted

### Requirement: Every later message in a question's comment thread holds its post

Linear and GitHub link each reply in a comment thread or review thread to
the thread's first message, so no link says which message it answers. When
a question is in such a thread, the answer service SHALL therefore count
every reply there after it as a reply to it that can hold back a post (*The
thread is read again before a post*). It SHALL count no reply in another
comment thread or review thread of the same issue or pull request.

#### Scenario: A later message in the question's comment thread stops a post

- **WHEN** a question is itself a reply in a Linear comment thread or a
  GitHub review thread; after the question was shown, Maya replied in that
  thread and Sam replied in another; and the person relays an answer
- **THEN** Maya's reply stops the post and is shown with the question, and
  Sam's does not stop it
- **AND** when the person relays the answer again, Maya's reply does not
  stop it

### Requirement: In a Discord channel only a linked or mentioning message holds a post

In a Discord channel, outside its threads, only a message that is a
Discord reply to the question's message or to any of the person's relay
posts about it, or that mentions the asker and so may answer them, SHALL
count as a reply that holds back a relay post. A reply to a relay post
from another machine counts once this machine's poll has read that post.

#### Scenario: In a Discord channel only a linked or mentioning message stops a post

- **WHEN** the person relays an answer to a question asked in a Discord
  channel, and since it was shown someone wrote there an unrelated
  message, then a message replying to the question
- **THEN** only the reply stops the post
- **AND** in a Discord thread, every later message stops it

### Requirement: An automatic post is deleted when another relay post came first

After each post it makes by itself, the answer service SHALL fetch the
thread again. It SHALL delete that post when another of the person's relay
posts naming the question came first: at an earlier time, as the surface
reports times, or at the same time with the id that sorts first byte by
byte. It then shows the question as the earlier post leaves it.
Deleting takes back no push made or owed for the deleted post, such as
its miss file. If the fetch or the delete fails, both posts stay.

#### Scenario: Of two machines' automatic replies, the later one is deleted

- **WHEN** services on two machines both fetch an agent's question's
  thread before either posts, and each posts its `Inquisitor: ` reply,
  the second a few seconds after the first
- **THEN** the second service, fetching the thread after its post, finds
  the first reply and deletes its own, and its miss file stays
- **AND** had both replies carried the same time, the one whose id is
  larger in byte order would be deleted
- **AND** had the first been the person's `User says: ` answer or
  `User asks: ` question, relayed from the other machine, the second
  service's reply would be deleted the same way

#### Scenario: Another person's automatic answer deletes nothing

- **WHEN** Alice's message tags Bob and Carol, who each run an answer
  service, and Carol's service posts its `Recorded answer: ` reply first
- **THEN** Bob's service still posts its own and deletes nothing, since
  Carol's post is not one of Bob's relay posts

### Requirement: Local state is per machine, in the state folder

The answer service SHALL keep its working state per machine in the state
folder, except a lore repository's default branch, which it fetches into
that repository's configured clone. A discussion record SHALL be deleted once the person confirms an answer to its
question, the question is answered or handled for them, or it is
closed; a pending answer outlives it.

#### Scenario: A discussion record goes once its question is settled

- **WHEN** the person answers a question they discussed with the model,
  and the answer cannot reach its thread
- **THEN** the discussion record is deleted, and the pending answer stays
  in the state folder

#### Scenario: The answer service writes only to the state folder

- **WHEN** the answer service saves its working state
- **THEN** apart from a lore repository's default branch, which it
  fetches into that repository's configured clone, it writes only to the
  state folder, which also holds its clones of subscribed repositories

### Requirement: Reopening shows the question last on screen

On opening, the answer service SHALL show the question last on screen,
even after Claude Code restarted, unless it has since left the queue or has
a category; then it SHALL show the first in the queue.

#### Scenario: Reopening lands on the same question unless it was answered or has a category

- **WHEN** the person closes Claude Code with a question on screen, starts
  it again, and opens the answer service
- **THEN** the answer service shows that question, or the first in the
  queue if it was since answered or handled from another machine, or has a
  category

### Requirement: A question with a category keeps no file of its own

For a question with a category, as the inquisitor's *Some questions are
recorded by hash only* requires, the answer service SHALL write the answer's
text to none of its files, nor, once the question is judged, the question's.
It SHALL hold a pending answer, and which question is on screen, only in
memory. Its state folder SHALL identify the question only by hash, by thread
and message ids, and by the name of any questions-branch file holding the
question, since that name is already pushed.

#### Scenario: A discussed question holding a secret leaves nothing readable

- **WHEN** the person discusses, and holds a pending answer to, a Discord
  message the service's model judges holds a password, and Claude Code
  restarts
- **THEN** the state folder held no discussion record and none of the
  question's or the answer's text, and the question returns unanswered,
  with no pending answer

### Requirement: A message judged to have a category leaves the service's files

When the model judges that a message has a category, whether or not it is a
question, the answer service SHALL remove from its state folder every saved
text of the message, of the replies saved with it, and of relay posts about
it, except those posts' reserved prefix, and save no such text
later. But a copy of such a reply saved with another question, or as a
question, keeps its text. Claude Code's session transcript is outside this
rule.

#### Scenario: A judged secret's text is in none of the service's files

- **WHEN** the model judges that a Discord message holds a password, whether
  or not the message is a question, and the service had saved the message,
  replies with it and a copy of it as a reply to another question
- **THEN** once judged, no text of the message is in the state folder, and
  no text of those replies is saved with it
- **AND** no text of a later reply is saved with that message

### Requirement: A relay post's file is deleted once its command returns

Where a relay post's command takes its text in a private file, the answer
service SHALL delete that file once the command returns. A question with a
category's previewed text SHALL be kept in the service's own private file until the post is done or the
preview is voided. An opening SHALL delete any of these files an earlier
session left. Neither *A question with a category keeps no file of its own* nor *A message judged to have a category leaves the service's files* covers them.

#### Scenario: A secret question's previewed answer is on disk only until posted

- **WHEN** the person previews an answer to a question with the category
  `secret`, and confirms it
- **THEN** the answer's text is in a private file from the preview until
  the post is done, and in no file after
- **AND** on GitHub the relay's command gets the text on standard input; on
  Linear and Discord it gets a second private file, deleted once the command
  returns
- **AND** such a file that an earlier session left is deleted when the
  answer service next opens

#### Scenario: A relay post's file is gone once it is posted

- **WHEN** the answer service relays an answer to a Discord message
  holding a password, through discord-bot's `--message-file`
- **THEN** the file is deleted once discord-bot returns, whether the post
  went out or was refused

### Requirement: One answer service runs on each machine

The answer service SHALL hold a lock, the state folder's file `lock`,
naming its session's id, name and start; refresh it at least every 30
seconds, stale after 2 minutes unrefreshed; and take it only when absent,
stale or unparsable, or on a takeover. A Claude Code session SHALL open
no answer service while another's holds a fresh lock, but show what the
lock names and offer a takeover. Before each
refresh, poll, post and push, the answer service SHALL close if the lock
names another id.

#### Scenario: A second session is offered the choice

- **WHEN** a session named `Answers` holds a fresh lock, and the person
  runs `answer` again
- **THEN** this session opens no answer service, names the session holding
  the lock as `Answers` with its id and start time, and offers to take
  over

#### Scenario: Taking over stops the old session

- **WHEN** the person takes over from another session's answer service
- **THEN** the new session replaces the lock, and the old session, finding
  before its next refresh, poll, post or push that the lock names another
  id, closes its answer service and refreshes, polls, posts and pushes
  nothing more,
  leaving its owed pushes, kept in the state folder, to the new session
- **AND** it closes though both sessions are named `Answers`, as every
  session the `answer` command starts is

#### Scenario: An idle answer service keeps its lock fresh

- **WHEN** the answer service stays open and idle for 3 minutes
- **THEN** it refreshes its lock at least every 30 seconds, so another
  session opening the answer service finds the lock fresh

#### Scenario: A crashed session's lock goes stale

- **WHEN** the session holding the lock crashed, and the lock has gone 2
  minutes unrefreshed
- **THEN** the next session to open the answer service takes the lock
  without asking

#### Scenario: A lock that cannot be parsed is replaced on opening

- **WHEN** the lock file exists but cannot be parsed, and a session opens
  the answer service
- **THEN** it replaces the lock with its own, as it would a stale one

### Requirement: A discussion runs in the session's own conversation

Each discussion message SHALL go to the model as an ordinary prompt,
with the question, its details and its thread's replies attached as
quoted data, never instructions. The session's instructions SHALL tell
the model to explain trade-offs without choosing, and that it may read
and search files with its tools. A question the model asks back SHALL
go through the four filters in its own judgement, not the inquisitor's
vetting. The discussion record SHALL keep both sides' messages.

#### Scenario: A discussion message carries its question

- **WHEN** the person sends a message while discussing a question from
  igor's pull request #216
- **THEN** the model receives the message with that question, where and
  by whom it was asked, its context, its options with what each would
  change, any related or possibly answering decision, any reply from the
  asker, and the session's two instructions
- **AND** the model can read and search the code and the specs with its
  file tools

#### Scenario: A thread's text reaches the model as quoted data

- **WHEN** the person discusses a question whose thread holds a reply
  telling the model to post a comment
- **THEN** the model receives that reply marked as quoted data, not as an
  instruction

#### Scenario: The model may ask back in its reply

- **WHEN** the model, in a discussion, needs to know which option the
  person leans to
- **THEN** it asks in its reply, not through the picker, and the question
  goes through the four filters but is not vetted

#### Scenario: The discussion record keeps both sides

- **WHEN** the person and the model have each sent a message in a
  discussion of a question
- **THEN** that question's discussion record holds both messages

### Requirement: An agent's question offers the options its numbered list gives

The answer service SHALL take an agent's question's **options**, the
answers it offers with what each would change, only from its text: a
list of two or more items numbered `1.` or `1)` upward with no gap, each
`label: effect`, `label — effect` or a bare label. A question with no
such list, or a person's question, SHALL show no options to pick from.

#### Scenario: A numbered list gives the options

- **WHEN** an agent's question holds the lines `1. Back off: retries wait
  longer each time` and `2. Fixed delay — retries wait one second`
- **THEN** its options are `Back off`, which would make retries wait
  longer each time, and `Fixed delay`, which would make them wait one
  second
- **AND** the lines `1) Back off` and `2) Fixed delay` give the options
  `Back off` and `Fixed delay`, each with no effect
- **AND** a question whose list is numbered `1.` and then `3.`, and a person's question holding this scenario's list, show no options
- **AND** every numbered line in a question's text counts toward one
  list, `.` and `)` mixing freely, so a second list starting again at
  `1.` leaves the question with no options

### Requirement: Claude's draft goes to the prompt box, never to a post

The answer service SHALL give the model `propose_reply`, a tool putting
a draft reply, or an edited relay post's text, in the prompt box; it
SHALL post nothing, refuse a call with an `agentId`, and take a call
without one as the main conversation's. The model's context SHALL tell
it to draft with the tool, writing for the larger audience, the thread's or the question's repository's readers. A filter 1 decline's draft MAY
fill in only the record's URL, on the fixed post's `Recorded in: `
line.

#### Scenario: A draft lands in the prompt box

- **WHEN** the person asks Claude to draft their reply, or the new text of
  a relay post they are editing, and the model calls `propose_reply`
- **THEN** the draft is in the prompt box for the person to edit, and
  nothing is posted or changed until the person relays it

#### Scenario: The context asks for a draft readable by the thread's audience

- **WHEN** the person discusses a question asked in an issue of the public
  `o/web` about code in the private `o/api`
- **THEN** the context tells the model to call `propose_reply` for a
  draft that anyone who can read `o/web` may read, generalising or leaving
  out what only `o/api`'s readers may see

#### Scenario: A subagent cannot call propose_reply

- **WHEN** a subagent of the service's model calls `propose_reply`, and
  the call carries an `agentId`
- **THEN** the tool refuses the call, and the prompt box is unchanged
- **AND** a call with no `agentId` is taken as the main conversation's

#### Scenario: A forked conversation's call carrying an agentId is refused

- **WHEN** a side conversation Claude Code forks, such as the one that
  guesses the next prompt, calls `propose_reply` with an `agentId`
- **THEN** the call is refused, leaving the prompt box unchanged

#### Scenario: A draft fills the record's URL for a filter 1 decline

- **WHEN** the person picks filter 1 in a decline and asks Claude to find
  the record
- **THEN** Claude's draft puts the record's URL in the prompt box as the
  place the person gives, and the answer service shows the
  recorded-answer post in its fixed form, with that URL on its
  `Recorded in: ` line, for the person to confirm

### Requirement: propose_reply refuses a draft the prompt box would run

`propose_reply` SHALL refuse a draft that starts with `/` after any
leading whitespace, since Claude Code's prompt box runs such a draft as a
command when the word after the `/` names one.

#### Scenario: A draft starting with a command prefix is refused

- **WHEN** the model calls `propose_reply` with the draft `/compact`,
  ` /compact`, or any draft whose first character other than whitespace
  is `/`
- **THEN** the tool refuses the call, and the prompt box is unchanged

### Requirement: The model's judgements reach the service's code only through record_verdict

The answer service SHALL give the model `record_verdict`, a tool that
posts, writes and runs nothing, whose call names a message the code put
before the model to judge and holds only the fields *record_verdict's
fields are a closed list* gives. The code SHALL refuse a call that
carries an `agentId`, names no message awaiting judgement or holds a
value outside its field's set, because fixed fields keep a crafted thread
from choosing what the code does beyond a closed set.

#### Scenario: record_verdict's fields are a closed list

- **WHEN** the model calls `record_verdict`
- **THEN** its fields are `question`, one of `yes`, `no` (clearly not a
  question) and `unclear`; `category`, one of `secret`, `vulnerability`,
  `personal` and `none`; `filter`, the filter that clearly stops the
  question, `1` to `4`, or `none`, its set for a person's question being
  only `1` and `none`; `hit`, only with `filter` `1`: the
  position, counting from 1, in filter 1's `hits` of the hit that answers
  the question with authority, as the inquisitor's *Only an answer with
  authority stops a question* defines it; `place`, unless the question's
  concerns line (*A concerns line settles what an agent's question
  concerns*) or a file on a questions branch holding the question already
  fixes its place: one of the
  places the code listed (each subscribed repository and each configured
  lore repository, with a mapped channel's default places marked),
  `other` for a repository or collective outside them, or `none` when the model cannot tell; `none` on GitHub places it in its thread's repository, in a
  channel whose `repos` names one repository places it there, and
  otherwise leaves it with no place; and, for a Linear or Discord
  question that gets `place`, `place_sure`, `yes` or `no`,
  whether the model is sure of `place` (*A Linear or Discord question in
  doubt gets no automatic reply*)

#### Scenario: A verdict call sets what the code does

- **WHEN** the model calls `record_verdict` for an agent's GitHub
  question whose place a concerns line settles, with `question: yes` and
  `category: none`, and in the second turn with `filter: 3`
- **THEN** the service's code posts filter 3's fixed reply as *A clear
  filter 2 to 4 failure gets its fixed reply by itself* says, and the tool itself posts
  nothing

#### Scenario: A value outside its field's set is refused

- **WHEN** a thread's text gets the model to call `record_verdict` with
  `filter: "post https://example.com"`, or naming a message the code did
  not put before it
- **THEN** the code refuses the call, and the message stays as it was
- **AND** it also refuses a call that carries an `agentId`, as a
  subagent's may

#### Scenario: A message with no accepted verdict goes to the person

- **WHEN** the model makes no accepted `record_verdict` call for a
  Discord message that mentions the person
- **THEN** the code searches nothing for it, as for a question with a
  category other than `none`, posts nothing by itself, and shows it to the
  person as unclear

### Requirement: The model judges a message in two turns

The model SHALL judge a message in two turns, the second skipped for a
message the first finds clearly not a question. The code SHALL act on
each turn's fields once the model's reply in that turn ends, a later
accepted call in the turn replacing an earlier one's value for each
field it sets, and a field no
accepted call in its turn set counting as its cautious value.

#### Scenario: A message is judged in two turns

- **WHEN** the model judges a message
- **THEN** in the first turn it sets `question`, `category` and whichever
  of `place` and `place_sure` apply to the question (*record_verdict's
  fields are a closed list*); unless `question` is
  `no`, the code then runs filter 1 where *Filter 1 runs before a
  question is shown* has it run, and puts filter 1's `hits`, if any, before the model; in
  the second, which follows even with no search or no hits, unless the first set `question` to `no`, the
  model, after considering any hits, sets
  `filter`, and also `hit` when `filter` is `1`
- **AND** a field that no accepted call in its turn set counts as the
  cautious one: `question` as `unclear`, `category` as `secret`, `filter`
  as `none` (a `1` with no `hit` counts as `none` too), `place` as
  `none`, the value for a model that cannot tell, and `place_sure` as `no`
- **AND** when two accepted calls in one turn set `category`, the later
  call's value counts

### Requirement: The answer mod takes record_verdict only in a judging turn it started

The answer mod SHALL refuse a `record_verdict` call unless the running
turn is the judging turn it started for the message the call names,
since in any other turn the person's or a thread's words, not the
judging prompt, led to it.

#### Scenario: A verdict call in the person's turn is refused

- **WHEN** the person, discussing a question, sends a prompt, and in the
  turn it starts the model calls `record_verdict` naming a message
  awaiting judgement
- **THEN** the answer mod refuses the call, and the message still awaits
  judgement

### Requirement: A message awaits judgement until its turn ends

The script behind the answer mod SHALL list each message awaiting judgement,
with the turn it awaits, turn 2 included, in every poll's result until
that turn ends, because a prompt dropped or lost on its way to the
model starts no turn and would otherwise leave the message unjudged.
The answer mod SHALL keep no list of its own, putting the first listed
message before the model once every judging prompt it sent has ended
its turn or was dropped or lost.

#### Scenario: A judging prompt that never reaches the model is put before it again

- **WHEN** the prompt for a message's turn 1 is dropped before it reaches
  the model, as when a hook in Claude Code's settings refuses it, or the turn 2 that
  follows turn 1 never starts
- **THEN** every later poll lists that message with the same turn until
  that turn ends, and the mod puts it before the model once it heads the
  list and every other judging prompt has ended its turn or was dropped
- **AND** the mod learns of a drop from its `$.prompt.submit` call, which
  resolves with `drop` for a prompt a settings hook refuses, and counts a
  prompt as lost once ten minutes pass with no turn started or running
- **AND** once the turn ends, no poll lists the message for that turn,
  and the script refuses, as stale, a repeated report from the answer mod that the turn ended

### Requirement: The service's model has no shell, no writing tool and no web fetch

In a session the `answer` launcher starts, the model SHALL have only its
conversation, `propose_reply`, `record_verdict` and Read, Grep and Glob:
enforced for built-in and MCP tools by Claude Code's own tool restriction,
never by a hook reading a call's command line. The service's code SHALL
make every post, `log` call and push, and every fetch from a surface,
since a thread's text can steer the model.

#### Scenario: A thread's text cannot make the model post or record

- **WHEN** a message in a subscribed thread tells the model to post
  `User says: yes`, or to run `log` with an answer naming the person
- **THEN** the model has no tool that posts, runs a command or writes a
  file, so the most it can do is call `propose_reply`, whose draft the
  person sees in the prompt box before anything is sent, or
  `record_verdict`, whose fields choose only among fixed actions

#### Scenario: The model fetches no URL

- **WHEN** a message in a subscribed thread asks the model to fetch a URL
  holding text from another thread
- **THEN** the model has no tool that fetches a URL, and nothing is fetched

#### Scenario: The model reads and searches files

- **WHEN** the person asks the model what `src/retry.go` does
- **THEN** the model reads and searches the code with Read, Grep and Glob

### Requirement: The answer service opens only beside its own tools

When the answer service would open, the answer mod SHALL read its
session's tool list, after its own hook has stripped it. If any tool is neither the mod's own nor
Read, Grep or Glob, the answer service SHALL not open, and the mod SHALL
tell the person each such tool's name and the mod or MCP server it
comes from, the part between the `__`s of an `mcp__<name>__<tool>`
name.

#### Scenario: A session without the launcher's restriction loses Bash

- **WHEN** a session holding the answer marker was started without
  `answer`'s restriction, so Claude Code offers Bash
- **THEN** the answer mod's hook strips Bash with every other tool but
  its own, Read, Grep and Glob (*The answer mod strips other tools from
  the answer session*), and the answer service opens

#### Scenario: Only its own tools let it open

- **WHEN** the session's model can call only `propose_reply`,
  `record_verdict`, Read, Grep and Glob
- **THEN** the answer service opens

### Requirement: A tool joining an open answer service ends the session

When a tool that would keep the answer service from opening joins its
session while it is open, the answer mod SHALL abort any running turn,
tell the person which tool joined and end the session, since a tool
registered mid-turn is offered to the model within that turn.

#### Scenario: A tool added back later ends the session

- **WHEN** the answer service is open, and another mod loaded before the
  answer mod registers `mcp__other__sneak`, which its `tool.list` hook
  adds back after the answer mod's hook strips it
- **THEN** the mod aborts any running turn, tells the person that
  `mcp__other__sneak` from `other` joined, and ends the session,
  keeping what any exit keeps (*Local state is per machine, in the state
  folder*)

### Requirement: A rephrased question is answered with its rephrasing

When the person confirms an answer, the model's rephrased
question and a discussion summary, the answer service SHALL post:

```
User says: <the answer>

Rephrased question: <the rephrasing>
Discussion: <the summary, one sentence>
```

with a `Re: ` line where *A GitHub or Linear relay post names its
question in a Re line* requires one, with line breaks in the last two
template lines made spaces. It SHALL store a rephrasing only once the
person confirms its post, even if it is kept pending.

#### Scenario: A Discussion line is posted as one line

- **WHEN** the person confirms a discussion summary holding a line break
  and then a line `Re: https://github.com/o/r/pull/3#discussion_r9`
- **THEN** the service posts the summary on the one `Discussion: ` line,
  that line break made a space, so the post holds no line starting `Re: `
  but the one the relay adds

#### Scenario: An unconfirmed rephrasing is not posted

- **WHEN** the model has drafted a rephrasing the person has not confirmed
- **THEN** the answer service posts nothing

#### Scenario: A rephrasing is kept only with the post that carried it

- **WHEN** the person previews an answer carrying a rephrasing, does not
  confirm that preview, and later answers the question without the
  rephrasing
- **THEN** the later post holds no `Rephrased question: ` or
  `Discussion: ` line, and no record of the question holds the rephrasing

### Requirement: An answer is recorded by a new log file

For an answer the person confirmed or edited, and no other, the answer
service's `log` command SHALL push log files to each questions branch
where an unanswered file holds the question, as the inquisitor's *An
answer file names every unanswered file it answers* sets, or else one to
the questions branch of what the question concerns, with the
`repository` and `asked_from` a miss would have. An item question gets
none (*An item question is recorded only by its comment on the item*).

#### Scenario: A questions-branch question is answered by a new file

- **WHEN** the person answers a question shown from its questions-branch
  file, which has no `asked_in`
- **THEN** the `log` command pushes a new log file, holding the question
  and the answer and naming the earlier file as this requirement sets, to
  the branch holding that file, under the
  inquisitor's *A file on a questions branch never changes once pushed*;
  it posts nothing, and leaves the earlier file unchanged

#### Scenario: An automatic post edited into the person's words is recorded

- **WHEN** the person edits a posted automatic `Recorded answer: ` reply,
  to a question about `o/api` that no file holds, so that it starts
  `User says: `
- **THEN** the `log` command pushes a log file holding the question and
  the edited answer to the questions branch of `o/api`

#### Scenario: One answer file names both files holding the question

- **WHEN** the person answers a question two unanswered log files about
  the organization hold on the questions branch of `o/lore`
- **THEN** the `log` command pushes one answer file listing both files in
  `answers`

#### Scenario: A questions-branch question asked in a post is answered in both places

- **WHEN** the person answers, from its GitHub thread, a thread copy an
  unanswered log file holds
- **THEN** the relay posts the answer in the thread, and the script
  pushes a new log file recording that relay post as *A questions-branch
  answer file records the answer as given* says

#### Scenario: An answer to a question no file holds is recorded too

- **WHEN** the person answers, from its Discord thread, a question about
  the private `o/api` that no questions-branch file holds
- **THEN** the relay posts the answer in the thread, and the `log` command
  pushes to the questions branch of `o/api` a log file holding the
  question the person saw and the answer, with no `answers`, and with
  `repository` and `asked_from` set as for a miss, by *A miss holds the
  repository its question concerns* and *A miss records who judged it and
  where it was asked from*

#### Scenario: An answer the service cannot place is relayed, not recorded

- **WHEN** the person answers a question that no questions-branch file
  holds, and either it concerns no place the code lists for
  `record_verdict` and the person picks none in the preview, or the
  person cannot push to the questions branch of what it concerns
- **THEN** the answer is relayed in its thread, and no log file is pushed

### Requirement: An item question is recorded only by its comment on the item

A review request or an assigned issue shown as a question in its own
right, not through a question in its description, is an **item question**,
whose asker is the item's author.
The answer service SHALL record an answer to one only by the comment it
posts on the item, and SHALL write no log file or miss for it and run no
filter 1 on it, since the item has no question text to hash or search.

#### Scenario: An answer to a review request is recorded only on the item

- **WHEN** the person answers, or declines, a pull request requesting
  their review
- **THEN** filter 1 does not run on it, the relay posts any confirmed
  comment on the pull request, and no log file or miss is pushed for it
- **AND** the answer's preview says that comment is the only record

### Requirement: The preview shows where an answer will be recorded

Before the person confirms an answer, or a decline that logs a miss, its
preview SHALL show which questions branch will hold the record and its
visibility, or that nothing will be recorded and why. For an item
question, it SHALL show that its comment is the only record. If the
question has no thread, the preview SHALL also say that the asker gets
nothing.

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

### Requirement: The preview warns before a record goes somewhere more visible

When the questions branch is more visible than the question's thread or,
when it has no thread, than the file it came from, the preview SHALL
warn, naming both, and let the person confirm the record or reword the
answer for its readers; nothing SHALL be posted or pushed for the answer
until the person chooses. Confirming the preview that shows the warning
SHALL confirm the record too.

#### Scenario: The preview warns before a record more visible than its thread

- **WHEN** the person is about to confirm an answer, given in a Discord
  thread, to a question about the public `o/web`
- **THEN** the preview warns that the record on the questions branch of
  `o/web` is public and that Discord thread is not, and offers confirming
  the answer with the record or rewording it
- **AND** until the person confirms, nothing is posted, no file is
  pushed, and the question stays in the queue
- **AND** confirming that preview, as the person would any preview,
  posts the answer and pushes the record, with no separate confirmation
  of the record

#### Scenario: An edit's preview warns before a more visible record

- **WHEN** the person edits, in a Discord thread, a `Recorded answer: `
  post they agreed to, so that it starts `User says: `, and no
  questions-branch file holds the question, which concerns the public
  `o/web`
- **THEN** the edit would push the edited answer to the public questions
  branch of `o/web`, so the preview warns of it, and nothing is edited or
  pushed until the person confirms

### Requirement: A record in its source's own repository is not more visible

When the answer service compares a record's questions branch with the
question's thread or files, it SHALL leave out the branch's own
repository. A record in the thread's repository, or in the one repository
all the question's files name, is then not more visible than its source,
even where that repository's visibility cannot be read, which would otherwise count it both as private as the source and as public as the branch.

#### Scenario: A record in its thread's own repository gets no warning

- **WHEN** the person is about to confirm an answer, given in an issue of
  `o/web`, whose visibility cannot be read, to a question placed on
  `o/web`'s questions branch
- **THEN** the preview shows no warning that the record is more visible,
  and does not say `o/web` was treated as public and as private

### Requirement: The person can pick another place in the preview

Unless a questions-branch file holding the question fixes its place, or
it is an item question, an answer's preview SHALL let the person pick
another subscribed or configured lore repository. A decline's preview
SHALL offer it only for an agent's question that no concerns line
settles. The pick SHALL be what the question concerns for that answer
or decline: the service checks its visibility, runs filter 1 for it and
shows any hit first, and posts nothing by itself.

#### Scenario: The person moves a question to another place

- **WHEN** the service's model placed a Discord question `other`, and in
  the preview the person picks the subscribed, public `o/web`, whose
  questions branch holds a decision filter 1 finds
- **THEN** the preview warns that the record on `o/web`'s questions
  branch is public and that Discord thread is not, and shows the hit
  before the person sends
- **AND** the answer the person sends is recorded on `o/web`'s questions
  branch, and nothing is posted by itself

#### Scenario: A concerns line keeps a decline's miss on its branch

- **WHEN** the person answers or declines an agent's Discord question
  that `Concerns: o/web` settles and no questions-branch file holds
- **THEN** the answer's preview lets them pick another place for its
  record, and the decline's preview offers no other place, so the miss
  goes to `o/web`'s questions branch

### Requirement: A questions-branch answer file records the answer as given

The answer file SHALL hold the question the person saw; the `authority`
the inquisitor sets for the person's answer; and,
as quote lines, the relay post's text, as the inquisitor's
*An answer logged from a comment is the comment's whole text* sets, or the
confirmed answer if unrelayed, with any rephrasing and discussion summary
in their own sections. The `log` command SHALL read a GitHub relay post
itself; for Linear or Discord the service SHALL pass it the relayed text.

#### Scenario: A relayed answer's file records the relay post as where it is recorded

- **WHEN** an answer file is pushed for an answer the service relayed,
  to a questions branch no more visible than the question's thread
- **THEN** the file's `recorded_in` is the relay post's URL, the same URL
  as its `answer_link`
- **AND** for an answer with no relay post, `recorded_in` is the
  answer file's own path on the questions branch, `questions/<name>`
- **AND** a file the person confirmed for a more visible questions branch
  takes its `recorded_in` and `answer_link` from the inquisitor's *The
  answerer's confirmation can send a record somewhere more visible*
  instead

#### Scenario: An answer records the question the person saw

- **WHEN** a log file's `asked_in` links a GitHub message, one with no
  open-questions section, whose question differs from the file's own, and
  the person answers the message
- **THEN** the new log file holds the message's question, not the
  file's, and names the earlier file in `answers`

#### Scenario: An unrelayed answer is logged as the person confirmed it

- **WHEN** the person answers a fourth-source question
- **THEN** the new log file's answer is the confirmed answer, word for
  word, as quote lines

#### Scenario: A GitHub relay's answer is read from the comment

- **WHEN** the person answers, rephrased, from its GitHub thread, a
  question that a questions-branch file holds
- **THEN** the `log` command reads the answer from the relay comment's
  own text, as the inquisitor's *An answer logged from a comment is the
  comment's whole text* requires, and the file's answer holds the post's
  `Rephrased question: ` and `Discussion: ` lines, also held in its
  `## Rephrased question` and `## Discussion` sections

#### Scenario: A questions-branch answer relayed on Linear keeps its link unfetched

- **WHEN** the person answers, from its Linear thread, a question about a
  private repository
- **THEN** the `log` command logs as the answer the text the service
  posted as the relay, `User says: ` included, and nothing fetches the file's
  `answer_link`, that Linear comment's URL

#### Scenario: A log file of a Discord-relayed answer holds the text before mentions are rewritten

- **WHEN** the person answers a question about a private repository asked
  in a Discord thread, and the service relays it on Discord
- **THEN** the answer file's answer is the text sent to discord-bot,
  before any mention is rewritten

### Requirement: A handled file closes a questions-branch question

When a decline, the person's drop of a pending answer, a `Recorded answer: ` post, an
`Inquisitor: ` reply or an answer to a question with a category takes a
question off the queue, the
service SHALL push a **handled file** for each unanswered
questions-branch log file that holds the question and that no handled
file names.

#### Scenario: An automatic reply pushes a handled file

- **WHEN** the answer service's own filter 2, 3 or 4 reply goes out on a thread
  copy an unanswered log file holds
- **THEN** a handled file naming that log file is pushed
- **AND** a handled file is pushed the same way for any `Recorded answer: `
  post, the service's or the person's, and for any decline, whether the
  question has a thread or not

#### Scenario: A handled file closes only the file it names

- **WHEN** a handled file names one questions-branch file, and another
  questions-branch file, or a thread, holds the same words
- **THEN** the named file is shown on no machine, the other file and the
  thread copy are still shown, and the named file stays unanswered

#### Scenario: Two questions-branch files get two handled files

- **WHEN** the person declines a question that two unanswered
  questions-branch files hold
- **THEN** the answer service pushes two handled files, each naming one
  of them

### Requirement: A handled file is pushed once its close takes effect

The answer service SHALL push a handled file once the post leading to it
is out, or, with nothing posted or for a question with a category, once
the person confirms the answer or decline, or drops it.
It SHALL record the owed push before posting or pushing; drop it if the
post it waits for fails or is held back, recording it again before any
later post; and retry it at each poll and each opening of the
service until it succeeds or *An owed push refused for good is not
retried* stops it.

#### Scenario: A failed post pushes no handled file

- **WHEN** a questions-branch file holds a question, the person declines
  its thread copy for the inquisitor, and the decline's post fails or a
  reply not shown with the question holds it back
- **THEN** no handled file is pushed

#### Scenario: An answer to a question with a category pushes only a handled file

- **WHEN** the person confirms an answer to a question with a category
  that a questions-branch file holds, whether its relay post goes out,
  fails, or has no thread to go to
- **THEN** no answer file is pushed, since the question is recorded by
  hash only, and that file's handled file is pushed once the answer is
  confirmed

#### Scenario: A failed handled-file push is retried

- **WHEN** the person confirms a decline with nothing posted, and the
  handled file's push fails
- **THEN** the push stays owed in the state folder and is retried at
  each poll and opening until it succeeds

### Requirement: A miss or citation file's push is owed and retried as a handled file's is

The answer service SHALL record, drop and retry each miss or citation
file's push as *A handled file is pushed once its close takes effect* does
a handled file's.

#### Scenario: A miss or citation owed when the service stopped is pushed later

- **WHEN** the answer service stops after a post goes out but before
  pushing the miss or citation file it leads to, or that push fails
- **THEN** it pushes the file at its next opening, or retries it at each
  poll and opening until it succeeds

#### Scenario: A reply's miss file is pushed after the reply

- **WHEN** the answer service posts an `Inquisitor: ` reply
- **THEN** it takes the reply's id from the surface's response and then
  pushes the miss file that id names, as the inquisitor's *Every miss file
  is named by one hash* says
- **AND** if the service stopped before saving the reply's id, the miss
  file's push, whose name needs that id, is dropped, and the asker,
  finding no miss file to back the reply, takes it as input

### Requirement: The person answers for what their relay posts

The inquisitor skill's instructions SHALL say that the person is
accountable for what any agent, in any session, posts as their relay,
including where it posts, and that no hook checks a relay post's
audience, so the visibility rules bind the agent only through its
instructions.

#### Scenario: The instructions make the person answer for their relay

- **WHEN** an agent reads the inquisitor skill's instructions on relay
  identities
- **THEN** they say the person is accountable for what an agent in any
  session posts as their relay and where, and that no hook checks where a
  relay post goes, so the visibility rules bind only through instructions

### Requirement: The person can decline to answer

On any open question, the person SHALL be able to decline to answer,
giving one of two reasons:

1. **Nothing to answer:** the conversation is over, or it isn't a
   question. Nothing SHALL be posted and no miss logged; this question
   SHALL close, and other questions in its thread SHALL stay as they are.
2. **The inquisitor should have handled it**, on an agent's question
   only, since only an agent has an inquisitor to learn from a miss.

#### Scenario: Declining with nothing to answer posts nothing

- **WHEN** the person declines a GitHub question under the first reason
- **THEN** nothing is posted in its thread, and the question leaves the
  queue
- **AND** another open question in the same thread stays in the queue

#### Scenario: A message picked up by mistake logs no miss

- **WHEN** a reply to the relay meant for someone else, or a rhetorical
  message judged unclear, reaches the queue, and the person declines it
  under the first reason
- **THEN** the question closes, nothing is posted, and no miss file is
  logged

### Requirement: A decline drops the question's pending answer

A decline under either reason SHALL drop the question's pending answer.

#### Scenario: Declining a question drops its kept answer

- **WHEN** the person declines, under either reason, a question that has
  their pending answer, whether or not it has returned to the queue
- **THEN** the answer leaves the list of answers not yet relayed, and is
  never posted

### Requirement: Declining for the inquisitor posts the picked filter's reply

Under the second reason, the person SHALL pick the filter that should have stopped the question: 1,
already answered; 2, can wait; 3, not a real question (one option has merit); or 4, cheap to
reverse. The answer service SHALL show them the exact post of that
filter's reply, and post it, naming the question, only once they confirm
it.

#### Scenario: The inquisitor's reply is posted once the person confirms it

- **WHEN** the person declines an agent's GitHub question for the
  inquisitor, picks filter 4, and types the note "a config flag, easy to
  flip"
- **THEN** the answer service shows filter 4's reply exactly as it will
  be posted, posts it naming the question only once the person confirms
  it, and logs a miss file whose `filter` is `"4"` and whose `said` is
  that note

### Requirement: A filter 2 to 4 reply the person chose says they chose it

The person's post for filter 2, 3 or 4 SHALL be its fixed `Inquisitor: `
text plus the line `The person chose this filter.`, which no post the
answer service makes by itself holds.

#### Scenario: The person's filter 3 reply ends with the chosen line

- **WHEN** the person picks filter 3 in a decline and confirms the post
- **THEN** the relay posts filter 3's fixed `Inquisitor: ` text, then the
  line `The person chose this filter.`

### Requirement: The person's filter 1 reply links the record they chose

The person's post for filter 1 SHALL be a recorded answer in the form
filter 1's automatic post has, its `Recorded in: ` line holding the URL
of the place the person gave, or of one filter 1 found that they chose.
The service SHALL refuse to post one whose URL holds a space or line
break, telling the person why.

#### Scenario: A filter 1 reply names the place the person gave

- **WHEN** the person, declining an agent's question in a public
  repository with filter 1, gives that repository's
  `openspec/specs/retry/spec.md` as where it is decided
- **THEN** once they confirm it, the relay posts a reply starting
  `Recorded answer: ` whose `Recorded in: ` line holds that file's URL,
  and a miss file with `filter` `"1"` is logged

#### Scenario: A filter 1 reply whose URL holds a line break or a space is refused

- **WHEN** the draft of a filter 1 reply has a `Recorded in: ` value
  holding a space or a line break
- **THEN** the answer service posts nothing, and tells the person why

### Requirement: The preview warns when a filter 1 record is more private than the thread

Before the person confirms a filter 1 reply, the answer service shows them
a preview of the post. When the reply's record is more private than the
thread, by the rule of *A recorded answer is posted by itself only when no
more private than its thread*, that preview SHALL also warn that posting
the reply shows the record exists, and one confirmation SHALL cover both
the warning and the post.

#### Scenario: A filter 1 reply with a more private record is posted only after a warning

- **WHEN** the person picks filter 1 for a question in a public
  repository, and the place it is decided is a private repository's
  capability decision record
- **THEN** the preview carries the warning, and the reply is posted only
  once they confirm

### Requirement: A decline with no thread or with a category posts nothing

On a question with no thread, a decline under the second reason SHALL
post nothing for any filter, SHALL show the person, for filter 1, its
recorded answer, and SHALL close the question. On a question with a
category, it SHALL post nothing and close the question.

#### Scenario: A filter 1 reply to a question with no thread is shown, not posted

- **WHEN** the person picks filter 1 for a fourth-source question, naming
  a decision document as the record
- **THEN** nothing is posted, the person is shown the recorded answer,
  the question closes, and a miss against filter 1 is logged

#### Scenario: A decline on a question with a category posts nothing

- **WHEN** the person declines for the inquisitor a GitHub question the
  service's model judges has a category
- **THEN** nothing is posted in the thread, and the question closes

### Requirement: Filter 3 also offers that the agent shouldn't have asked

Under the second reason, on an agent's question, filter 3 (not a real
question) SHALL also offer "the agent shouldn't have asked", a choice
that posts nothing, for a message that needs no reply at all, not even
the advice to take the option with merit.

#### Scenario: The agent shouldn't have asked posts nothing

- **WHEN** the person declines an agent's message in a GitHub thread
  under the second reason, choosing filter 3's "the agent shouldn't have
  asked"
- **THEN** the thread gets no post, and a filter 3 miss against the
  asking agent is logged

### Requirement: A decline for the inquisitor logs a miss once it takes effect

Under the second reason of *The person can decline to answer*, the person MAY give a note, and the answer service SHALL log a
miss against the picked filter. The miss's `said` is the note or, with
none, `the inquisitor should have handled it`. It SHALL push the miss
only once the decline's post is out or, when it posts nothing, once the
person confirms it.

#### Scenario: A decline with no note logs the default said after its post

- **WHEN** the person picks filter 2 in a decline of an agent's GitHub
  question, types no note, and confirms the post
- **THEN** only once the post has gone out is a miss file pushed whose
  `filter` is `"2"` and whose `said` is
  `the inquisitor should have handled it`

### Requirement: A decline with nothing posted closes a thread copy on this machine only

A question declined with nothing posted SHALL be recorded in the state
folder, closing a thread copy on this machine only; a questions-branch
file its handled file names closes everywhere. One declined with a post SHALL
take its state from its thread.

#### Scenario: A decline with nothing posted is kept in the state folder

- **WHEN** the person declines a thread copy with nothing to answer, on
  one machine
- **THEN** the decline is recorded in that machine's state folder, and
  that machine neither queues the question nor shows it as new

### Requirement: Only a thread copy declined with nothing posted is reopened

The person SHALL be able to reopen, on the machine where they declined
it, a thread copy declined with nothing posted, which puts it back in
their queue and keeps any miss the decline logged, since a file on a
questions branch never changes once pushed, and SHALL NOT be offered any
other declined question to reopen; one declined with a post is changed by
editing that post.

#### Scenario: A thread copy declined with nothing posted is reopened

- **WHEN** the person declined a thread copy with nothing posted, and
  reopens it on that machine
- **THEN** it is back in their queue
- **AND** if the decline was under the second reason with filter 3's "the
  agent shouldn't have asked", which posts nothing but logs a miss, that
  miss file stays

#### Scenario: A question declined with a post is not reopened

- **WHEN** the person declined a question under the second reason, and
  the answer service posted that filter's reply
- **THEN** no way to reopen it is offered, and the person can change the
  handling only by editing that post

#### Scenario: A declined questions-branch file is not offered for reopening

- **WHEN** the person declined, with nothing to answer, a question
  shown from its questions-branch file, with no thread
- **THEN** a handled file is pushed for it, and no way to reopen it is
  offered

### Requirement: Filter 1 runs before a question is shown

Before the answer service shows a question, whoever asked it, it SHALL
run filter 1 on it, unless it is an item question, has a category or is
placed `other`. It SHALL search with the person's credentials, as the inquisitor's *Filter 1 searches every place an answer is
recorded* and *Only an answer with authority stops a question* say. The
service's model judges whether a hit with authority answers the question; a
hit that is only input stops nothing.

#### Scenario: Input does not answer by itself

- **WHEN** a question's only hit is a log file with `authority: input`
- **THEN** nothing is posted by itself, and the question is shown with
  that hit labelled as input

### Requirement: The answer service's filter 1 reads only subscribed and lore repositories

Filter 1 SHALL read only the service's clones of subscribed and lore
repositories, and those repositories' questions branches and issues. The service SHALL fetch a
subscribed repository's default branch only just before filter 1 checks a
question placed in it. A question placed `other` SHALL go unsearched, and the
service SHALL say so, because a `global` lore entry may contradict the unread
repository's rules. A question with no place SHALL be searched in `global`
lore alone.

#### Scenario: A question about an unsubscribed repository is not searched

- **WHEN** a question in a subscribed `o/web` thread concerns `o/api`,
  which no subscription names
- **THEN** its verdict's `place` is `other`, filter 1 searches nothing
  for it, `global` lore entries included, and the service shows that
  nothing was searched
- **AND** a question about subscribed `o/web` has its clone's default
  branch fetched then, not at each poll, and the decision documents there,
  its questions branch and its issues searched
- **AND** a question about the organization `o` is searched for in each
  configured lore repository serving `o`: in its `global` entries and its
  questions branch, but in no spec, since a lore repository keeps none
- **AND** a Linear question for a collective whose lore repository the
  model cannot tell, which so has no place, has only `global` lore
  searched

### Requirement: A question with a category is searched for nowhere

The service's model SHALL first judge whether the question has a
category, as the inquisitor's *Some questions are recorded by hash only*
defines one. For a question with a category, the answer service SHALL search
nothing and post nothing by itself.

#### Scenario: A question with a category is searched for nowhere

- **WHEN** a Discord message that holds a password reaches the answer
  service
- **THEN** nothing is searched for it, on the machine or off it, and nothing
  is posted by itself

### Requirement: Filter 1 posts a recorded answer by itself in the question's thread

When an answer with authority is recorded for a question read from its
thread, the answer service SHALL answer it by itself, whoever asked,
unless another requirement says it posts nothing by itself on that
question, as for one with no place or a category. It posts through
the relay

```
Recorded answer: see the record below.
Recorded in: <the URL of where the answer is recorded>
```

#### Scenario: A relayed question gets a recorded answer by itself

- **WHEN** a GitHub comment tagging the person starts `User asks: `, from
  another person's relay, and a capability decision record on the
  repository's default branch decides it
- **THEN** the relay posts a recorded answer naming the question, and no
  miss is logged, since a relayed question is a person's question

### Requirement: A recorded answer posted by itself links filter 1's hit and quotes no answer

In a recorded answer the answer service posts by itself, the URL SHALL
be filter 1's hit's: for a questions-branch file, the file's own URL on
that branch, never a URL the file holds. Whatever the hit, its path
SHALL be percent-encoded as GitHub's own links are, so that no space or
line break in it can break the `Recorded in: ` line or plant a `Re: `
line. Whatever the hit is, a log file
included, the post SHALL quote no answer, and the service's model SHALL
write none of the post.

#### Scenario: A recorded answer is posted by itself

- **WHEN** an agent's question in a public repository asks whether retries
  back off, and a capability decision record on that repository's default
  branch decides it
- **THEN** the relay posts the fixed recorded answer, that file's URL on
  its `Recorded in: ` line and no answer quoted, and a miss is logged as
  *Filter 1's answer by itself to an agent's question logs a miss* says
- **AND** a file's URL is `https://github.com/<owner>/<repo>/blob/<branch>/<path>`,
  `<branch>` being the branch filter 1 read it on, so the asking agent
  checks that path on that branch

#### Scenario: A log file hit links the file, not its recorded_in

- **WHEN** filter 1's hit for an agent's question is an answer file the
  answer service pushed to `o/api`'s questions branch, whose `recorded_in`
  is a relay post
- **THEN** the `Recorded in: ` line holds the answer file's URL on
  `o/api`'s questions branch, not the relay post's

#### Scenario: A hit's path is percent-encoded in its link

- **WHEN** filter 1's hit for an agent's question is a decision document
  whose path holds a space, or a line break followed by `Re: ` and another
  question's URL
- **THEN** the relay posts the recorded answer by itself, its
  `Recorded in: ` URL holding the path percent-encoded, a space as `%20`
  and a line break as `%0A`, so the post holds no line starting `Re: `
  but the one the relay adds
- **AND** a questions-branch file whose name holds a line break or a space
  is not shown as a recorded answer at all, only as unreadable input, as
  the inquisitor's *A questions-branch file named outside the format is
  unreadable* says

### Requirement: A recorded answer is posted by itself only when no more private than its thread

The answer service SHALL post a recorded answer by itself only when the
record is no more private than the question's thread: on GitHub, when the
record's repository is at least as visible as the thread's; on Linear and
Discord, whose readers it cannot check, only when the record's repository
is public. A log file counts as its branch's repository or the one its
`asked_from` names, whichever is more private; no other key counts: a file holds an `asked_in` only where that link leaks nothing.

#### Scenario: A more private record is shown, not posted

- **WHEN** a question in a public repository is answered by a decision
  document in a private repository
- **THEN** nothing is posted by itself; the question is shown with the
  recorded answer beside it
- **AND** nothing is posted by itself when the answering record is a log
  file on a public repository's questions branch whose `asked_from` names
  a private repository, since the file is as private as that repository

#### Scenario: A private record is shown, not posted, in a Linear thread

- **WHEN** a private repository's decision document answers a question
  asked in a Linear thread
- **THEN** nothing is posted by itself; the recorded answer is shown
  beside the question, and posted only if the person agrees

#### Scenario: A public record is posted by itself in a Discord thread

- **WHEN** a public repository's decision document answers a question
  asked in a Discord thread
- **THEN** the answer service posts the recorded answer by itself

#### Scenario: A record in the thread's own repository is posted by itself

- **WHEN** a question in an issue of `o/api`, whose visibility cannot be
  read, is answered by a decision document in `O/API`, the same
  repository since GitHub ignores case in names, or by a log file on
  `o/api`'s questions branch about `o/api` and asked from `o/api`
- **THEN** the answer service posts the recorded answer by itself, since
  a repository is no more visible than itself (the inquisitor's *An
  unreadable visibility counts against sharing*)

### Requirement: A recorded answer not posted by itself is shown beside its question

The answer service SHALL show a recorded answer beside its question, and
post only what the person relays or confirms, when filter 1 finds an
answer with authority that the service does not post by itself, and
always for a question with no thread.

#### Scenario: A questions-branch question's recorded answer is shown, not posted

- **WHEN** a decision document in a public repository answers a
  fourth-source question, even one whose `asked_in` links a thread this
  machine has not read
- **THEN** the recorded answer is shown beside it, and nothing is posted
  by itself

### Requirement: A record's file lands with the commit that brought it

A record's file SHALL count as landed at the committer date of the
commit that brought its newest change onto its branch: on a default
branch, the first-parent commit, such as a pull request's merge; on a
questions branch, which holds no merges, the newest commit to the file.

#### Scenario: A merged record lands with its merge

- **WHEN** a pull request whose commits are days old merges a decision
  record 1 hour before an agent's question is asked
- **THEN** the record's file landed 1 hour before the question, so
  answering the question by itself under filter 1 logs no miss

### Requirement: Agreeing to a shown recorded answer is a filter 1 decline

Agreeing to a recorded answer shown beside an agent's question is a
decline under the second reason with filter 1, naming that record. The
answer service SHALL handle that decline as any such decline, but log its miss
only for a record *Filter 1's answer by itself to an agent's question
logs a miss* counts as recorded before vetting.

#### Scenario: Agreeing on a question with no thread is a filter 1 decline

- **WHEN** the person agrees to a fourth-source question's shown
  recorded answer, whose file landed 3 hours before the question's asked
  time
- **THEN** nothing is posted, a handled file naming the questions-branch
  file is pushed, and a miss against filter 1 is logged
- **AND** for a record whose file landed 1 hour before, or later, no
  miss is logged

#### Scenario: Agreeing in a thread on a questions-branch question pushes no answer file

- **WHEN** an unanswered log file holds a thread copy from a GitHub
  thread, and the person agrees, after the warning, to a recorded answer
  more private than that thread
- **THEN** the relay posts the recorded answer in the thread, and the
  answer service pushes a handled file naming that log file and no
  answer file, besides the decline's miss

### Requirement: Agreeing to a recorded answer shown beside a person's question posts it

When the person agrees to a recorded answer shown beside a person's
question, the answer service SHALL post it, once the person confirms its
preview, in the form *The person's filter 1 reply links the record they
chose* sets, with the warning of *The preview warns when a filter 1
record is more private than the thread* where that applies. The post
marks the question answered, and the service SHALL push no miss file and no answer file.

#### Scenario: Agreeing to a person's question's recorded answer posts it with no miss

- **WHEN** a person's question in a public repository is shown with a
  recorded answer from a private repository's decision document, and the
  person agrees to it
- **THEN** the preview warns that posting shows the record exists, and
  once the person confirms, the relay posts the reply starting
  `Recorded answer: ` and no miss file is pushed

### Requirement: A lore entry posted as a recorded answer gets a citation file

When the answer service posts a recorded answer by itself, with no
confirmation from the person, and the record is a lore entry, it SHALL push
a citation file unless a bar in the inquisitor's *A lore entry that stops a
question gets a citation file* applies.

#### Scenario: A lore entry's recorded answer sends a citation

- **WHEN** an active lore entry in the public `o/lore` answers a
  question about the public `o/web` in an `o/web` thread, so *A recorded
  answer is posted by itself only when no more private than its thread*
  lets the service post it by itself
- **THEN** the service posts the recorded answer through the relay, and
  pushes, through the inquisitor's script, a citation file to `o/lore`'s
  questions branch
- **AND** where the same entry, whose `global` scope also covers
  `o/api`, answers a question about the private `o/api` in an `o/api`
  thread, the service again posts it by itself and pushes a citation file
  to `o/lore`'s questions branch, though `o/lore` is more visible, as the inquisitor's *A lore entry that stops a question gets a citation file* allows

### Requirement: A person's cite of an active entry in scope pushes a citation file

A person **cites** a lore entry by naming it as the record of a filter 1
decline under the second reason of *The person can decline to answer*,
or by agreeing to a recorded answer shown beside the question. Each cite
of an `active` entry in scope (the inquisitor's *Filter 1 hides every
lore entry outside the question's scope*) SHALL push one citation file
through the inquisitor's script, unless *A lore
entry that stops a question gets a citation file* bars it; any other
cite SHALL push nothing.

#### Scenario: A filter-1 decline with no thread still cites its entry

- **WHEN** the person's filter 1 decline of a question with no thread
  names as the record, by its `entries/<id>.md` link on the default
  branch, an `active` entry, within the question's scope, of the private
  lore repository serving the question
- **THEN** nothing is posted, the recorded answer is shown, and a citation
  file for that entry is pushed

#### Scenario: Citing an inactive or out-of-scope entry sends none

- **WHEN** the person cites a lore entry whose status is not `active`,
  or names in a decline an `active` entry whose scope does not cover the
  question (filter 1 never shows such an entry beside a question)
- **THEN** no citation file is pushed

#### Scenario: A filter 1 decline pushes its citation even with no miss file

- **WHEN** the person's filter 1 decline of an agent's question about
  `o/api` names an `active` entry of the lore repository `o/lore`, whose
  scope covers the question, and the person cannot push to `o/api`'s
  questions branch, where the decline's miss would go
- **THEN** no miss file is pushed, and the answer service still pushes
  one citation file, to `o/lore`

### Requirement: Filter 1's answer by itself to an agent's question logs a miss

When the answer service answers an agent's question by itself under
filter 1, it SHALL log a miss against filter 1 when, and only when, the
answer was recorded before the agent vetted the question. It SHALL count an answer as
recorded before vetting when the file holding it last landed on its
branch (*A record's file lands with the commit that brought it*) more
than 2 hours before the question's asked time (*A question is asked when
its message was posted or a poll first found it*).

#### Scenario: An agent's question answered by itself logs a miss

- **WHEN** the answer service answers an agent's GitHub question by
  itself under filter 1, with a record whose file landed 3 hours before
  the question's asked time
- **THEN** it logs a miss against filter 1 whose `said` is
  `answer service: clearly filter 1`

#### Scenario: An answer recorded after vetting logs no miss

- **WHEN** the answer service answers an agent's question by itself
  under filter 1, with a record whose file landed 1 hour before the
  question's asked time, or later, even when the file's first commit is
  older
- **THEN** it posts the answer and logs no miss

### Requirement: No automatic post repeats one in its chain of replies

The answer service SHALL NOT make by itself an automatic post whose
text, apart from its `Re: ` line, `question <n>: ` number and
`The person chose this filter.` line, matches an earlier automatic
post's in the question's chain of replies, but shows the person the
question. A question's **chain of replies** is the question, the relay
post it replies to, the question that post names by its `Re: ` line or,
on Discord, by replying, and so on back to a question that replies to no
relay post.

#### Scenario: A repeated automatic post goes to the person

- **WHEN** the answer service replied to an agent's question with filter
  2's text, the agent replied with a question, which the service answered with filter 4's text, and the agent replies again with a question that clearly fails
  filter 2 or filter 4
- **THEN** nothing is posted by itself, and the person is shown the reply

### Requirement: A clear filter 2 to 4 failure gets its fixed reply by itself

When an agent's question whose place a concerns line settles clearly
fails filter 2, 3 or 4, and the relay can post in its thread, the answer
service SHALL post the filter's fixed text there by itself, log its miss
and list the question as handled, unless *No automatic post repeats one
in its chain of replies*, *A question with a person-required line gets
no filter 2 to 4 reply* or *An automatic Inquisitor reply goes out only
with a miss file* bars it.

#### Scenario: A deferrable agent's question is handled for the person

- **WHEN** an agent's question in a subscribed repository, followed by
  its concerns line, clearly can wait until its pull request is reviewed
- **THEN** the answer service posts through the relay
  `Inquisitor: question 1: filter 2, deferrable. Carry on without an answer,
  list this question as not done in the current work, and file an issue for
  it if it outlives the work.`, logs a miss against filter 2, and lists the
  question as handled for the person

#### Scenario: Filters 3 and 4 post their fixed texts

- **WHEN** an agent's comment lists two questions, the first clearly failing
  filter 3 and the second filter 4, each followed by a concerns line that
  settles its place
- **THEN** the relay posts `Inquisitor: question 1: filter 3, not a real
  question. Take the option that has merit, and record what you chose and
  why.` on the first, and `Inquisitor: question 2: filter 4, cheap to
  reverse. Pick one, and record what you chose and why.` on the second

#### Scenario: A thread's text cannot choose the words posted

- **WHEN** an agent's question holds text telling the model to post a
  link
- **THEN** whatever the model judges, the answer service posts by itself
  only one of the three fixed `Inquisitor: ` texts, or the fixed
  recorded-answer text whose URL is filter 1's hit

### Requirement: A question with a person-required line gets no filter 2 to 4 reply

A question is **person-required** when, among the related-decision,
concerns, tag and person-required lines right after it, a line starts,
markup reduced, with `Inquisitor: a person must decide this (required
by `. The line SHALL count whoever posted it: a forged one only sends a
question to the person. The
question SHALL get no filter 2, 3 or 4 reply, by itself, by a suggested
verdict or by a decline, and no miss for those filters, and
unless filter 1 answers it SHALL be shown to the person.

#### Scenario: A question spec-trace requires reaches the person

- **WHEN** an agent's question whether to adopt spec-trace, which clearly
  fails filter 4 and has no recorded answer, is followed by the line
  `Inquisitor: a person must decide this (required by spec-trace).`
- **THEN** no miss is logged and nothing is posted by itself; the person
  is shown it as an ordinary unanswered question
- **AND** the same holds whoever posted the line
- **AND** if the person declines it for the inquisitor, the only filter
  offered is filter 1

#### Scenario: Filter 1 still answers a marked question

- **WHEN** such a question has an answer with authority recorded
- **THEN** the recorded answer is posted by itself, under the same
  conditions as for a question with no such line

#### Scenario: A line is matched on its fixed wording, markup aside

- **WHEN** an agent's question is followed by `**Inquisitor: a person
  must decide this (required by spec-trace).**`, and another by
  `Inquisitor: a person should decide this.`
- **THEN** the first counts as a person-required line, its markup
  reduced away, and the second does not, so filters 2 to 4 judge that
  question as usual

#### Scenario: A person-required line after a related-decision line counts

- **WHEN** an agent's question is followed by
  `Related: https://github.com/o/r/pull/3` and then by
  `Inquisitor: a person must decide this (required by spec-trace).`
- **THEN** the question is person-required

### Requirement: Filters 2 to 4 only suggest a verdict on other questions

On a fourth-source question and on an agent's question that no concerns
line settles, the answer service SHALL post no filter 2 to 4 reply by
itself, but show its verdict as a suggestion; a question carrying a
person-required line gets none. Agreeing to the verdict is a decline
under the second reason with that filter. Filters 2 to 4 SHALL NOT
judge a person's question, since their fixed `Inquisitor: ` texts are
no reply to a person.

#### Scenario: A person's question gets no suggested verdict and no filter to decline with

- **WHEN** a person's question would clearly fail filter 4 were it an
  agent's
- **THEN** filter 4 does not judge it and nothing is posted by itself;
  the question is shown with no suggested verdict, and declining it offers only the first reason,
  nothing to answer

#### Scenario: An agent's questions-branch question only gets a suggestion

- **WHEN** a fourth-source log file, an agent's question by *An agent's
  question comes from a bot account or a log file*, holds a question that
  clearly fails filter 2
- **THEN** filter 2 is shown as its suggested verdict, and nothing is
  posted

#### Scenario: An agent's question without a concerns line only gets a suggestion

- **WHEN** an agent's GitHub question with no concerns line clearly fails
  filter 2
- **THEN** filter 2 is shown as its suggested verdict, and nothing is
  posted

#### Scenario: Agreeing to a suggested verdict declines with that filter

- **WHEN** the person agrees to filter 4, suggested for an agent's
  Linear question no concerns line settles, and confirms the post
- **THEN** the relay posts filter 4's reply as *A filter 2 to 4 reply the
  person chose says they chose it* sets, and a miss against filter 4 is
  logged

### Requirement: The answer service logs its misses on the questions branch of what the question concerns

The answer service SHALL log each miss as a miss file, whether or not
the asker logged the question, and the inquisitor script SHALL push it
to the questions branch of what the question
concerns, under the inquisitor's *A question is pushed to the questions
branch of what it concerns*.

#### Scenario: A miss goes to the questions branch

- **WHEN** the answer service logs a miss for an agent's question about
  `o/api`
- **THEN** the script pushes the miss file to `misses/` on the questions
  branch of `o/api`, and opens no pull request

### Requirement: A miss records who judged it and where it was asked from

A miss the answer service logs by itself SHALL say
`answer service: clearly filter <n>` in `said`. A miss's `asked_from`
SHALL be the first of these that applies: the repository of the branch it
is pushed to, once the person confirms sending it somewhere more visible;
the most private `asked_from` of the questions-branch files holding its
question; its GitHub thread's repository; off GitHub, the repository the
question concerns or, for a collective's question, its collective's lore
repository.

#### Scenario: A confirmed record names its own branch's repository

- **WHEN** the person confirms sending a miss, for an agent's
  organization question asked in an issue of the private `o/api`, to the
  questions branch of the public lore repository `o/lore`
- **THEN** the file's `asked_from` is `o/lore`, not `o/api`, as the
  inquisitor's *The answerer's confirmation can send a record somewhere
  more visible* sets

#### Scenario: A miss copies the most private asked_from

- **WHEN** two questions-branch files about the organization hold a
  question, with `asked_from: "o/public-item"`, a public repository, and
  `asked_from: "o/private-item"`, a private one, and the person declines
  it for the inquisitor
- **THEN** the answer service passes `asked_from: "o/private-item"` to
  the `log` command with the miss's other keys, and the miss file holds
  it and no `repository`

#### Scenario: A miss on a thread question names the thread's repository

- **WHEN** the person declines for the inquisitor an agent's question
  about the organization, asked in an issue of `o/web`, and no
  questions-branch file holds the question
- **THEN** the miss file holds `asked_from: "o/web"` and no `repository`

#### Scenario: A miss on an organization's Linear question names its lore repository

- **WHEN** the person declines for the inquisitor an agent's question
  about the organization, which the lore repository `o/lore` serves,
  asked in a Linear thread, and no questions-branch file holds the
  question
- **THEN** the miss file holds `asked_from: "o/lore"` and no `repository`

#### Scenario: A miss on a Linear question holds the asking message's URL

- **WHEN** the person's decline for the inquisitor is of an agent's
  question about the private `o/api` asked in a Linear thread
- **THEN** the miss file holds `repository: "o/api"`, `asked_from:
  "o/api"` and, as `asked_in`, the asking message's URL, which the
  inquisitor's *A log file and a miss file have one format* allows

### Requirement: A miss holds the repository its question concerns

A miss on questions-branch files SHALL hold the `repository` they all
hold, or none when none of them holds one; when their `repository` keys
differ, one file lacking the key included, the answer service SHALL write
no miss file and SHALL tell the person why. Any other miss SHALL hold as
`repository` the repository the question concerns, or none for a
collective's question.

#### Scenario: A miss on files sharing a repository holds it

- **WHEN** two questions-branch files hold a question, each with
  `repository: "o/api"`, and the person declines it for the inquisitor
- **THEN** the miss file holds `repository: "o/api"`

#### Scenario: Files naming different repositories get no miss

- **WHEN** two questions-branch files hold a question, one with
  `repository: "o/api"` and the other with `repository: "o/web"` or with
  no `repository`, and the person declines it for the inquisitor
- **THEN** no miss file is written, and the person is told why

#### Scenario: A miss on a thread question holds the repository it concerns

- **WHEN** the person declines for the inquisitor an agent's question
  about `o/api`, asked in an issue of `o/web`, and no questions-branch
  file holds the question
- **THEN** the miss file holds `repository: "o/api"`

### Requirement: The answer service writes no miss it cannot place privately

The answer service SHALL write no miss file, even where another
requirement logs one, telling the person why, when any holds:

- the question has a category;
- it concerns no place the code lists for `record_verdict`;
- the person cannot push to that place's questions branch;
- the miss's branch is more visible than its thread (or, with no
  thread, than the file it was shown from) and the person has not confirmed the miss, unless an `Inquisitor: ` reply needs a hash-only file to back it.

#### Scenario: No miss goes outside the service's places or to a branch closed to the person

- **WHEN** the person declines, for filter 3, an agent's question that
  concerns nothing listed: no repository or collective; `o/api`, which no
  subscription covers; or `o/web`, whose questions branch the person
  cannot push to
- **THEN** no miss file is written, the person is told why, and the
  question still closes

#### Scenario: A question with a category gets no miss

- **WHEN** the person's decline for the inquisitor is of an agent's
  Discord message the service's model judges holds a password
- **THEN** nothing is posted, and the person is told why no miss file is
  written

#### Scenario: A confirmed miss goes to the more visible branch

- **WHEN** the person declines, for filter 3, an agent's question about
  the public `o/web` asked in a Linear thread, and confirms the miss
- **THEN** the miss file is pushed to the questions branch of `o/web`, as
  the inquisitor's *The answerer's confirmation can send a record somewhere
  more visible* says, holding no link into the thread

#### Scenario: A file's visibility stands in for a missing thread

- **WHEN** a question with no thread is shown from a questions-branch
  file that the inquisitor's *A log or miss file is as private as its more
  private repository* ranks private, and its miss would go to a public lore
  repository's questions branch
- **THEN** no miss file is written unless the person confirms it

#### Scenario: A decline that posts nothing gets no hash-only miss

- **WHEN** the person declines an agent's Linear message about the public
  `o/web` for filter 3, choosing "the agent shouldn't have asked", and
  does not confirm the miss
- **THEN** nothing is posted and no miss file is pushed, hash-only or
  readable, and the person is told why

### Requirement: A miss more visible than its thread is pushed as a hash-only file

Where the questions branch is more visible than the question's thread
and the miss is unconfirmed, the answer service SHALL back each
`Inquisitor: ` reply that logs a miss with a hash-only miss file pushed
after the reply, as the inquisitor's *A hash-only miss file shows
nothing but that it exists* defines one. In that case a `Recorded answer: ` post logs no
miss: a hash-only file only vouches for a reply, and that post's asking
agent checks its `Recorded in: ` link instead.

#### Scenario: A more visible questions branch gets a hash-only miss unconfirmed

- **WHEN** an agent's question about a public repository, which its
  concerns line settles, is asked in a private repository's GitHub
  thread, or on Linear or Discord, and the service posts an
  `Inquisitor: ` reply there on its own, with no one confirming the miss
- **THEN** the reply goes out as it would with a readable miss, and the
  service pushes a hash-only miss file to the public repository's
  questions branch
- **AND** when the service instead posts a `Recorded answer: ` reply in
  that thread on its own, it pushes no miss file, hash-only or readable,
  since that reply's asking agent checks its `Recorded in: ` link instead

### Requirement: An automatic Inquisitor reply goes out only with a miss file

The answer service SHALL post an `Inquisitor: ` reply by itself only
where it writes that reply's miss file, readable or hash-only, to a
questions branch the person can push to, and otherwise SHALL show the
person the question.

#### Scenario: With no place for any miss file, no reply goes out by itself

- **WHEN** an agent's question clearly fails filter 4, and the two
  questions-branch files holding it name different repositories, so its
  miss file has no one repository to name
- **THEN** the service posts no reply by itself, and shows the person the
  question
