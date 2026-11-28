## MODIFIED Requirements

### Requirement: A relay post is posted by a host command, unvetted

The answer service SHALL post by a host command, never the model's tool
call: the relay's skill, run as an argument vector with no shell and
given the text on standard input or in a private file. On Linear that
skill is linear-app, given the text in a private file, and on GitHub
github-app's `api`, given the text on standard input; each skill holds
the relay's token itself, so the service never does. Neither prose's pass
nor any of the inquisitor's hooks or filters SHALL apply to a relay post. The answer service SHALL scan
each relay post's text for the token shapes listed in the inquisitor
spec's *The credential patterns are a closed list of token shapes*, and
post none that matches.

#### Scenario: A relay post carries no prose footer and is not vetted

- **WHEN** the person relays an answer holding a question, a question
  the inquisitor's post hook would vet in an agent's post
- **THEN** the post holds the person's words exactly as they confirmed them, with no prose
  footer, and no hook blocks it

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

#### Scenario: An automatic Linear post is deleted through linear-app

- **WHEN** the service deletes one of its own automatic Linear posts
  (*An automatic post is deleted when another relay post came first*)
- **THEN** it runs linear-app's `delete` for it, and no request the
  service makes itself holds the relay's token

## REMOVED Requirements

### Requirement: The README warns that a relay's token can be printed

**Reason**: Neither relay skill hands a relay identity's token to a
command that can print it: github-app refuses (github-app spec: *No
github-app command hands a relay identity's token to a program*), and so
does linear-app (linear-app spec: *No command prints a relay identity's
token*).

**Migration**: The inquisitor's README gives no such warning for either
relay.
