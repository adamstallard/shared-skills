## ADDED Requirements

### Requirement: The reader reads linear-app's post and edit only from a body file

The reader (*The shared post reader reads a post's body from an
allow-list*) SHALL find a call of `linear_app.py` in the forms *The
reader reads posts sent through the github-app skill* lists, and read
a `post` or `edit` only with
`--body-file <file>` given once, the file the next separate word and an
existing regular file, other options anywhere, reporting any other
unreadable (*The reader reads a post only in a canonical form*), and
report the file's text as a Linear message's body.

#### Scenario: A Linear post or edit is read from its file

- **WHEN** a hook asks about `python3 /abs/linear_app.py --identity
  answers-bot post --issue ENG-5 --body-file c.md`, and about the same
  call with `edit --comment 9` in place of `post --issue ENG-5`, where
  `c.md` holds `User says: yes`
- **THEN** the reader returns `User says: yes` as each one's body, as a
  Linear message, so the inquisitor's post hook blocks each, since the
  body starts with the reserved prefix `User says: ` (answer-service's
  *Relay posts start with a reserved prefix*)
- **AND** it reports the same `post` call with `cd x && ` before it as
  unreadable, as *The reader reads a post only in a canonical form* says

#### Scenario: A Linear comment given any other way is unreadable

- **WHEN** a hook asks about `python3 /abs/linear_app.py post --issue
  ENG-5 --body c.md`, about `python3 /abs/linear_app.py post --issue
  ENG-5 --body-file=c.md`, about `printf 'User says: yes' | python3
  /abs/linear_app.py post --issue ENG-5 --body-file /dev/stdin`, whose
  `/dev/stdin` is no regular file, about `python3 /abs/linear_app.py post
  --issue ENG-5 --body-file a.md --body-file b.md`, about the same call
  with one `--body-file` naming a file that does not exist, and about
  the module calls `python3 -m linear_app post --issue ENG-5 --body-file
  c.md` and `python3 -mpkg.linear_app.__main__ edit --comment 9
  --body-file c.md`
- **THEN** the reader reports each command as unreadable

#### Scenario: A Linear delete or check is no post

- **WHEN** a hook asks about `python3 /abs/linear_app.py delete --comment
  9` and `python3 /abs/linear_app.py check`
- **THEN** the reader reports that each command sends no post

## MODIFIED Requirements

### Requirement: A skill's script clearly posts by its subcommand

discord-bot's script or module SHALL clearly post (*A command clearly
posts only in a closed list of forms*) when its subcommand,
its first word after the script's options and their values, such as
`--identity relay`, is a **discord-bot post word**, `post`, `edit` or
`thread`; linear-app's script or module SHALL clearly post when its
subcommand, read the same way, is `post` or `edit`. github-app's script, or any script
`python3` runs, SHALL
clearly post when its arguments hold a `gh` command that clearly posts.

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

#### Scenario: A linear-app post outside the reader's form is unreadable

- **WHEN** a hook asks about `/abs/linear_app.py post --issue ENG-5
  --body-file c.md`, run without `python3`, a form *The reader reads
  linear-app's post and edit only from a body file* does not read
- **THEN** the reader reports the command as unreadable, so the post
  hooks block it

### Requirement: A command mentions a gh post verb by one of a closed list of word sequences

A line the reader cannot split SHALL be unreadable when its text
**mentions** a gh post verb by holding one of these word sequences,
each word anywhere after the one before it:

- `gh`, then `pr` or `issue`, then a post verb listed for that word;
- `gh`, then `api`;
- a word naming discord-bot's script or module, then a discord-bot post
  word;
- a word naming linear-app's script or module, then `post` or `edit`;

and otherwise the reader SHALL report that it sends no post.

#### Scenario: The gh post verbs are a closed list

- **WHEN** a hook asks about a command
- **THEN** its gh post verbs are `gh pr` with `create`, `new`, `edit`,
  `comment`, `review`, `revert`, `close` or `reopen`; `gh issue` with
  `create`, `new`, `edit`, `comment`, `close` or `reopen`; a `gh api`
  call that is not a read; a discord-bot `post`, `edit` or `thread`
  call; and a linear-app `post` or `edit` call, each skill's call a gh
  post verb though it holds no gh word
- **AND** a command's words count whether quoted or not, and `gh`, `pr`,
  `issue`, `api` and each verb count only as whole
  words, with no letter, digit or `_` just before and no letter, digit,
  `_` or `-` just after, so `--comments` holds no `comment` and
  `--comment` holds one; and `api` counts only with no `/` or `.` just
  before or after it, so `gh repo view o/api` mentions no post verb
- **AND** a word names discord-bot's script when it ends in
  `discord_bot.py`, and its module when, with any leading `-m` dropped, it
  is `discord_bot` or `discord_bot.__main__`, or ends in `.discord_bot` or
  `.discord_bot.__main__`, and names linear-app's script or module by the
  same rule with `linear_app` in place of `discord_bot`

#### Scenario: A line the reader can't split is judged by what it mentions

- **WHEN** a hook asks about the command `git commit -m "$(cat <<'EOF' …
  EOF)"`, whose heredoc holds the line `Teach the reader about gh pr
  comment`, and about ``echo `date`; gh api user``
- **THEN** the reader reports each as unreadable, though the first only
  mentions a post command and runs none
- **AND** it reports that `git commit -F msg.txt`, ``echo `date`; gh pr
  view 5`` and `gh pr merge 5 --body "$(cat c)"` send no post
