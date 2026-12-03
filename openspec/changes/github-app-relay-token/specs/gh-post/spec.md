## ADDED Requirements

### Requirement: The reader reads the github-app skill's api command as gh api

The shared post reader SHALL read a github-app `api` call as the `gh api`
call with the same arguments, under every rule of this spec for a `gh api`
call, and report any post it makes as sent through the github-app skill. The form
read so is `python` or `python3`, then github-app's script by its path or by
a variable assigned that path earlier in the line, then
any `--identity` options, each as `--identity <value>` or
`--identity=<value>`, then `api`.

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

#### Scenario: Four commands each hold an api word

- **WHEN** a hook asks about `python3 /abs/github_app.py --identity=a
  --identity b api repos/o/r/pulls/5`, `python3 -m github_app api
  repos/o/r/pulls/5`, `python3 -mpkg.github_app.__main__ api
  repos/o/r/pulls/5`, and `python3.12 -u "$G" api repos/o/r/pulls/5`
- **THEN** each holds an api word, so the reader judges it as `gh api
  repos/o/r/pulls/5`, which sends no post
- **AND** with `-X POST -f body=x` added, each is unreadable

### Requirement: An api word counts wherever its command names github-app

An api word after a word that names github-app's script or module SHALL count
wherever in a command the two stand, so it counts even where another command
runs the script or only prints it.

#### Scenario: A github-app api write that another command runs is unreadable

- **WHEN** a hook asks about `env python3 /abs/github_app.py api
  repos/o/r/issues/5/comments -f body=x`, about `xargs python3
  /abs/github_app.py api repos/o/r/issues/5/comments -f body=x`, and about
  `echo python3 /abs/github_app.py api repos/o/r/issues/5/comments -f
  body=x`, which only prints the call
- **THEN** the reader reports each command as unreadable, since each holds an
  api word whose call writes, and is no canonical form
- **AND** it reports that `bash -c 'python3 /abs/github_app.py api
  repos/o/r/issues/5/comments -f body=x'` sends no post: the quotes make one
  word of the whole call, so no word of it is `api`

### Requirement: A command run by a variable may hold an api word

An `api` SHALL be an api word too after a simple command's first word, when
that word is a variable alone, or after its second, when both are, since
the first may be python, with only `--identity` options between. This holds
on a line that names `gh` or github-app's script or module and, after the
first word, also where such an option stands between. A line holding such
an api word holds github-app's post word.

#### Scenario: A github-app api call run by a variable clearly posts

- **WHEN** a hook asks about `"$G" --identity b api
  repos/o/r/issues/5/comments -X POST --input c.json`, alone or after
  `G=/abs/github_app.py;`
- **AND** about `PY=python3; G=/abs/github_app.py; "$PY" "$G" api
  repos/o/r/issues/5/comments -X POST --input c.json`
- **THEN** the reader reports each line as unreadable
- **AND** it reports that `"$G" --identity b api repos/o/r/pulls/5` sends
  no post

#### Scenario: A command run by a variable with no sign of github-app holds no api word

- **WHEN** a hook asks about `"$ROOT/dev.sh" api -f compose.yml`, whose
  first word is not a variable alone, and about `G=/x/glab; "$G" api p -f
  a=b`, on a line with no `--identity` that names neither `gh` nor
  github-app's script or module
- **THEN** the reader reports that each sends no post

## MODIFIED Requirements

### Requirement: A skill's script clearly posts by its subcommand

A script's subcommand is the first word after its path or module name
that is not an option the script takes or its value, as
`--identity relay` is. discord-bot's script or module SHALL clearly post
when its subcommand is a **discord-bot post word**: `post`, `edit` or
`thread`, and linear-app's when it is `post` or `edit`. Any other script
or module, run alone or by python, SHALL clearly post when followed, past
any `--identity` options, by a `gh` command that posts, alone or after
`run [--]`. A command holding an api word (*An api word is an api after
a word that may name github-app*) SHALL clearly post when the api word
and the words after it, read as a `gh api` call, clearly post.

#### Scenario: A discord-bot post outside the reader's form is unreadable

- **WHEN** a hook asks about `/abs/discord_bot.py post --message-file
  m.md`, run without `python3`, and about `echo hi && python3 -m
  discord_bot post --message-file m.md`
- **THEN** the reader reports each command as unreadable, since each
  clearly posts and is no canonical form, so the post hooks block it
- **AND** it reports that `python3 -m pytest discord_bot.py -k edit` and
  `python3 /abs/discord_bot.py read --channel post` send no post, since
  the first runs pytest, not discord-bot, and the second's subcommand,
  `read`, is no discord-bot post word

#### Scenario: A script's argument ending in /gh starts no gh command

- **WHEN** a hook asks about `python3 /x/prose.py check --goals-for cmd/gh
  "$GOALS" -F msg.txt`
- **THEN** the reader reports that it sends no post, since no `gh`
  follows the script
- **AND** it reports `python3 -I /abs/github_app.py --identity b gh pr
  comment 5 --body x` as unreadable, since it clearly posts and, with
  `-I` before the script, is no canonical form

#### Scenario: A linear-app post outside the reader's form is unreadable

- **WHEN** a hook asks about `/abs/linear_app.py post --issue ENG-5
  --body-file c.md`, run without `python3`
- **THEN** the reader reports the command as unreadable, since the forms
  in which it finds linear-app's script (*The reader reads linear-app's
  post and edit only from a body file*) put `python3` before it, so the
  post hooks block it

#### Scenario: An api call outside the github-app skill's form is unreadable

- **WHEN** a hook asks about `G=/abs/github_app.py; python3 -u "$G" api
  repos/o/r/issues/5/comments -X POST --input c.json`, about
  `/abs/github_app.py --identity maya-relay api repos/o/r/issues/5/comments -X POST --input c.json`, and
  about `python3 -m github_app --identity=a --identity=maya-relay api
  repos/o/r/issues/5/comments -X POST --input c.json`, where `c.json`
  exists, so a missing file is not what blocks any of them
- **THEN** the reader reports each command as unreadable, so the post
  hooks block it: each clearly posts, and none is in the form that *The
  reader reads the github-app skill's api command as gh api* reads. The
  first has an option before the script, the second runs without
  `python3`, and the third names a module

### Requirement: A command mentions a gh post verb by one of a closed list of word sequences

A line the reader cannot split SHALL be unreadable when its text
**mentions** a gh post verb by holding one of these sequences, each
part anywhere after the one before it:

- `gh`, then `pr` or `issue`, then a post verb listed for that word;
- `gh`, then `api`;
- a word naming github-app's script or module, then `api`, github-app's
  post word;
- a python word, then a word holding a `$` or backtick, which may stand
  for github-app's script, then `api`, which is github-app's post word
  here too;
- a word naming discord-bot's script or module, then a discord-bot post
  word;
- a word naming linear-app's script or module, then `post` or `edit`;

and otherwise the reader SHALL report that it sends no post.

#### Scenario: The gh post verbs are a closed list

- **WHEN** a hook asks about a command
- **THEN** its gh post verbs are `gh pr` with `create`, `new`, `edit`,
  `comment`, `review`, `revert`, `close` or `reopen`; `gh issue` with
  `create`, `new`, `edit`, `comment`, `close` or `reopen`; a `gh api`
  call or github-app `api` call, either one not a read; a discord-bot
  `post`, `edit` or `thread` call; and a linear-app `post` or `edit`
  call, each of the three skills' calls a gh post verb though it holds
  no gh word
- **AND** a command's words count whether quoted or not, and `gh`, `pr`,
  `issue`, `api` and each verb count only as whole
  words, with no letter, digit or `_` just before and no letter, digit,
  `_` or `-` just after, so `--comments` holds no `comment` and
  `--comment` holds one; and `api` counts only with no `/` or `.` just
  before or after it, so `gh repo view o/api` mentions no post verb
- **AND** a word names discord-bot's script when it ends in
  `discord_bot.py`, and its module when, with any leading `-m` dropped, it
  is `discord_bot` or `discord_bot.__main__`, or ends in `.discord_bot` or
  `.discord_bot.__main__`, and names linear-app's or github-app's script
  or module by the same rule with `linear_app` or `github_app` in place of
  `discord_bot`; and a python word is `python`, `python3`,
  `python3.<n>` or a path ending in one

#### Scenario: A line the reader can't split is judged by what it mentions

- **WHEN** a hook asks about the command `git commit -m "$(cat <<'EOF' …
  EOF)"`, whose heredoc holds the line `Teach the reader about gh pr
  comment`, and about ``echo `date`; gh api user``
- **THEN** the reader reports each as unreadable, though the first only
  mentions a post command and runs none
- **AND** it reports that `git commit -F msg.txt`, ``echo `date`; gh pr
  view 5`` and `gh pr merge 5 --body "$(cat c)"` send no post
- **AND** it reports ``echo `date`; python3 /abs/github_app.py api
  repos/o/r/issues/5/comments -X POST --input c.json``, and the same line
  with `"$G"` as the script, as unreadable
