## MODIFIED Requirements

### Requirement: A relay post is posted by a host command, unvetted

The answer service SHALL post by a host command, never the model's tool
call: the relay's skill, run as an argument vector with no shell and
given the text on standard input or in a private file. On Linear that
skill is linear-app, given the text in a private file, and on GitHub
github-app's `api`, given the text on standard input; each skill holds
the relay's token itself, so the service never does. Neither prose's pass
nor any of the inquisitor skill's filters, its post hook among them, SHALL
apply to a relay post. The answer service SHALL itself scan each relay
post's text for the token shapes that the inquisitor spec's *The
credential patterns are a closed list of token shapes* lists, and SHALL
post no text that matches one.

#### Scenario: A relay post carries no prose footer and is not vetted

- **WHEN** the person relays an answer holding a question that the
  inquisitor's post hook would vet in an agent's post
- **THEN** the post holds the person's words as confirmed, with no prose
  footer, and no hook blocks it: only the service's own credential scan
  applies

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
  it, and the service deletes one of its own automatic GitHub posts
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
- **AND** the service records as the log file's `answer_link` the `url`
  that `post` prints, with the issue's title slug removed and the
  `#comment-` anchor kept, since a Linear `answer_link` is a slugless URL
  (the inquisitor's scenario *Where an answer_link may be written*)

#### Scenario: An automatic Linear post is deleted through linear-app

- **WHEN** the service deletes one of its own automatic Linear posts
  (*An automatic post is deleted when another relay post came first*)
- **THEN** it runs linear-app's `delete` for it, and no request the
  service makes itself holds the relay's token

### Requirement: Setup checks each relay identity before its channels are used

Setup SHALL check each relay identity by its skill's check; on Discord,
that `messageContent` is `true`; and posting in each subscribed channel.
It SHALL show each failure with its fix, and each warning a check
returns. A channel is **on** while its identity and
posting checks last passed, else **off**. As an exception, a channel whose posting check could not run SHALL
stay on, shown not checked, until a post there is refused for permission. An off
channel SHALL not be read or posted in; each opening SHALL rerun failed
and unrun checks.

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
- **THEN** every subscribed GitHub channel stays off

#### Scenario: A relay that cannot read message content keeps Discord off

- **WHEN** discord-bot's `check` reports, for the Discord relay,
  `messageContent` as `false`, or as `null` when it could not read the
  bot's application flags
- **THEN** setup says to turn on the bot's Message Content intent, or why
  the check could not read it, and every Discord channel stays off
- **AND** only `messageContent` as `true` passes, whatever `check`
  reports as `memberSearch`

#### Scenario: A posting check that cannot be read is shown as not checked

- **WHEN** setup's read of the teams the Linear relay can see fails, and
  the relay's own check passes
- **THEN** setup shows the team's posting check as not checked, never as
  passed, and the team counts as on
- **AND** once Linear refuses a relay post there for lack of permission,
  the refusal counts as a failed posting check: the post is handled as *A failed relay post is
  reported to the person* says, and the team stays off until the next
  opening

#### Scenario: An opening reruns a failed check

- **WHEN** a Discord channel is off because its posting check failed, and
  at the next opening that check passes
- **THEN** the channel is on, and the answer service reads and posts in it

#### Scenario: Setup shows the warnings a relay's check returns

- **WHEN** github-app's `check` for the GitHub relay `maya-relay` passes,
  and its `warnings` hold the warning that github-app's *store-credentials and
  check warn when the relay's App backs another stored identity* returns
  for `maya-relay-acme`, which stores the relay's App ID
- **THEN** setup shows that warning beside the check's result, and the
  check still counts as passed

## REMOVED Requirements

### Requirement: The README warns that a relay's token can be printed

**Reason**: Neither relay skill hands a relay identity's token to a
command that can print it: github-app refuses (github-app spec: *No
github-app command hands a relay identity's token to a program*), and so
does linear-app (linear-app spec: *No command prints a relay identity's
token*).

**Migration**: The inquisitor's README gives no such warning for either
relay.
