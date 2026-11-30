## MODIFIED Requirements

### Requirement: A relay post is posted by a host command, unvetted

The answer service SHALL post by a host command, never the model's tool
call: the skill of the surface's relay identity, run as an argument
vector with no shell and given the text on standard input or in a
private file. On Linear that skill is linear-app, given the text in a
private file, and on GitHub github-app's `api`, given the text on
standard input; each skill holds the relay's token itself, so the
service never does. Neither prose's posting check nor any of the
inquisitor skill's filters, the inquisitor's post hook among them, SHALL
apply to a relay post. The answer service SHALL itself scan each relay
post's text for the token shapes that the inquisitor spec's *The
credential patterns are a closed list of token shapes* lists, and SHALL
post no text that matches one.

#### Scenario: A relay post carries no prose footer and is not vetted

- **WHEN** the person relays an answer holding a question of the kind the
  inquisitor's post hook vets in an agent's post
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

#### Scenario: A GitHub relay post goes through github-app's api

- **WHEN** the person relays an answer to a GitHub question, later edits
  it, and the service deletes one of its own automatic GitHub posts, those
  it makes without the person (*An automatic post is deleted when another
  relay post came first*)
- **THEN** the answer service posts, edits and deletes through
  github-app's `api` as the relay identity, passing the post's and the
  edit's text on standard input, and the relay's token reaches no
  program but github-app and its keychain tool

#### Scenario: A Linear relay post goes through linear-app

- **WHEN** the person relays an answer to a Linear question and later
  edits it
- **THEN** the answer service posts the answer with linear-app's `post`
  and edits it with `edit`, each text in a private file named by
  `--body-file`, and no request the service makes itself holds the
  relay's token
- **AND** the service takes the `url` that `post` prints, removes the
  issue's title slug, keeps the `#comment-` anchor, and records the result
  as the `answer_link` of the question's log file on its questions
  branch, since a Linear `answer_link` is a slugless URL
  (the inquisitor's scenario *Where an answer_link may be written*)

#### Scenario: An automatic Linear post is deleted through linear-app

- **WHEN** the service deletes one of its own automatic Linear posts
  (*An automatic post is deleted when another relay post came first*)
- **THEN** it runs linear-app's `delete` for it, and no request the
  service makes itself holds the relay's token

### Requirement: Setup checks each relay identity before its channels are used

Setup SHALL check, showing failures, fixes and warnings: each relay
identity by its skill's check; on Discord, that `messageContent` is
`true`; and posting in each channel. A channel is **on** while its
identity and posting checks last passed, else **off**, but one whose
posting check could not run SHALL be on, shown not checked, until a
post there is refused for permission. An off channel SHALL NOT be read
or posted in; each opening of the service SHALL rerun each check that
failed or could not run.

#### Scenario: Refused member search does not fail setup

- **WHEN** discord-bot's `check` reports `messageContent` as `true` and
  `memberSearch`, whether the bot may look up members to mention them, as
  `false`, and every other check passes
- **THEN** setup counts the Discord relay's check as passed

#### Scenario: A channel the relay cannot post in is off alone

- **WHEN** setup finds that the Discord relay cannot post in one of two
  subscribed Discord channels, and can post in the other
- **THEN** setup shows the failure and its fix, saves both channels, and
  the answer service reads and posts in the other channel only

#### Scenario: A failed identity check turns off its whole surface

- **WHEN** the GitHub relay's own github-app check fails
- **THEN** every subscribed GitHub channel is off

#### Scenario: A relay that cannot read message content keeps Discord off

- **WHEN** discord-bot's `check` reports, for the Discord relay,
  `messageContent` as `false`, or as `null` when it could not read the
  bot's application flags
- **THEN** setup says to turn on the bot's Message Content intent, or why
  the check could not read it, and every Discord channel is off
- **AND** only `messageContent` as `true` passes, whatever `check`
  reports as `memberSearch`

#### Scenario: A posting check that cannot be read is shown as not checked

- **WHEN** setup's read of the teams the Linear relay can see fails, and
  the relay's own check passes
- **THEN** setup shows each subscribed team's posting check, a Linear
  channel's, as not checked, never as passed, and each team counts as on
- **AND** once Linear refuses a relay post in one of those teams for lack
  of permission, the post is handled as *A failed relay post is reported
  to the person* says, and that team alone turns off until the next
  opening of the service reruns its check, which turns the team on again
  if it passes or again cannot run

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
