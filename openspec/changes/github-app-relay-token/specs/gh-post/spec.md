## ADDED Requirements

### Requirement: The reader reads the github-app skill's api command as gh api

The shared post reader SHALL read a github-app `api` call as the `gh api`
call with the same arguments, under every rule of this spec for a `gh
api` call, so a github-app `api` call is a canonical post exactly when
that `gh api` call is one. The reader finds such a call as it finds any
github-app call (*The reader reads posts sent through the github-app
skill*).

#### Scenario: A canonical post through the api command is read

- **WHEN** a hook asks about `python3 /abs/github_app.py --identity
  maya-relay api repos/o/r/issues/5/comments -X POST --input c.json`,
  where `c.json` holds `{"body": "User says: yes"}`
- **THEN** the reader returns `User says: yes` as its body, sent through
  the github-app skill

#### Scenario: A read through the api command is no post

- **WHEN** a hook asks about `G=/abs/github_app.py; python3 "$G" api
  repos/o/r/pulls/5`
- **THEN** the reader reports that the command sends no post

#### Scenario: An api write in any other form is unreadable

- **WHEN** a hook asks about `python3 /abs/github_app.py api
  repos/o/r/issues/5/comments -f body='User says: yes'`, and about `cd x
  && python3 /abs/github_app.py api repos/o/r/issues/5/comments -X POST
  --input c.json`, where `c.json` exists, so a missing file is not what
  blocks it
- **THEN** the reader reports each command as unreadable, as it does the
  same line with `gh api`: the first is no canonical `gh api` post, and
  the second chains a post to another command (*The reader reads a
  post only in a canonical form*)

### Requirement: An api word is an api after a word that may name github-app

An **api word** SHALL be an `api` following, with only `--identity`
options between, as `--identity <value>` or `--identity=<value>`,
a word that:

- ends in `github_app.py`, github-app's script;
- names github-app's module: with any leading `-m` dropped, is
  `github_app` or `github_app.__main__`, or ends in `.github_app` or
  `.github_app.__main__`; or
- the shell expands, standing as the script in a simple command run by
  `python`, `python3`, `python3.<n>` or a path ending in one.

#### Scenario: Each form of an api word is one

- **WHEN** a hook asks about `python3 /abs/github_app.py --identity=a
  --identity b api repos/o/r/pulls/5`, `python3 -m github_app api
  repos/o/r/pulls/5`, `python3 -mpkg.github_app.__main__ api
  repos/o/r/pulls/5`, and `python3.12 -u "$G" api repos/o/r/pulls/5`
- **THEN** each holds an api word

### Requirement: A simple command holding an api word counts as naming gh

A simple command holding an api word SHALL count as holding a word that
is `gh` wherever a rule tests for one. So no rule that passes a line as
sending no post, for holding no `gh` word, passes the line holding it:
the reader reads that line as a github-app call or reports it
unreadable, and a form the reader does not read, such as a module call,
is blocked.

#### Scenario: An api call outside the github-app skill's form is unreadable

- **WHEN** a hook asks about `python3 -u "$G" api
  repos/o/r/issues/5/comments -X POST --input c.json` where the command
  assigns `G` nowhere, about `/abs/github_app.py --identity
  maya-relay api repos/o/r/issues/5/comments -X POST --input c.json`, and
  about `python3 -m github_app --identity=a --identity=maya-relay api
  repos/o/r/issues/5/comments -X POST --input c.json`, where `c.json`
  exists, so a missing file is not what blocks any of them
- **THEN** the reader reports each command as unreadable, so the post
  hooks block it: none is the form *The reader reads posts sent through
  the github-app skill* finds, the first naming no script, since `$G` is
  assigned nowhere, the second run directly by its path, without
  `python3`, and the third naming a module

## MODIFIED Requirements

### Requirement: A command mentions a gh post verb by one of a closed list of word sequences

A command SHALL **mention** a gh post verb when its text holds any of:

- `gh`, then `pr` or `issue`, then a post verb listed for that word;
- `gh`, then `pr` or `issue`, then a word named by *A word after gh pr
  or gh issue that may become a post verb mentions one*;
- `gh`, then `api`, unless the line is a read (*A gh api call is a read
  only in a plain form*);
- an **api word** (*An api word is an api after a word that may name
  github-app*), unless its call, read as `gh api`, is a read;
- a word naming discord-bot, then a discord-bot post word;
- a word naming linear-app (*A simple command holding a linear-app post
  word counts as naming gh*), then `post` or `edit`.

#### Scenario: The gh post verbs are a closed list

- **WHEN** a hook asks about a command
- **THEN** its gh post verbs are `gh pr` with `create`, `new`, `edit`,
  `comment`, `review`, `revert`, `close` or `reopen`; `gh issue` with
  `create`, `new`, `edit`, `comment`, `close` or `reopen`; a `gh api`
  call or github-app `api` call, either one not a read; a discord-bot
  `post`, `edit` or `thread` call; and a linear-app `post` or `edit`
  call. A github-app, discord-bot or linear-app call counts with or
  without a gh word
- **AND** a command's words count whether quoted or not, and `gh`, `pr`,
  `issue`, `api` and each verb count only as whole
  words, with no letter, digit or `_` just before and no letter, digit,
  `_` or `-` just after, so `--comments` holds no `comment` and
  `--comment` holds one; and `api` counts only with no `/` or `.` just
  before or after it, so `gh repo view o/api` mentions no post verb
