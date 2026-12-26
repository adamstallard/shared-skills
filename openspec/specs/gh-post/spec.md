# gh-post Specification

## Purpose
The shared post reader tells a hook what a command or tool call would
post: the body it sends on a GitHub issue or pull request, in a Discord
message through the discord-bot skill, or on Linear through the Linear
MCP or the linear-app skill, and each title or name it sets. prose's
posting hook and the inquisitor's post hook judge the bodies it returns,
the inquisitor's post hook judges the titles too, and each blocks a call
the reader reports as unreadable.

## Requirements

### Requirement: The shared post reader reads a post's body from an allow-list

The shared post reader, `.agents/lib/gh-shell/`, SHALL tell a hook, for a
tool call, its post, that it sends no post, or that it is unreadable. For
a post, the reader returns the body the call sends.
prose's posting hook and the inquisitor's post hook SHALL read posts only
through it.

#### Scenario: Both post hooks read a post through the shared reader

- **WHEN** both hooks check `gh pr comment 5 --body-file c.md`, where
  `c.md` exists
- **THEN** each takes the post the reader returns, with `c.md`'s text as
  its body, and neither reads the command itself

### Requirement: A line is unreadable only when a command in it clearly posts

For a line it splits that is no canonical form, the reader SHALL report
the line as unreadable only when one of its simple commands clearly
posts (*A command clearly posts only in a closed list of forms*), and
otherwise that it sends no post. A line holding neither `gh` nor a skill script's post word, a subcommand that posts, SHALL send no post; such a word counts only where *A command mentions a gh
post verb by one of a closed list of word sequences* or a requirement of
this spec says.

#### Scenario: A gh command off the list passes unread

- **WHEN** a hook asks about `gh release create v1.2 --notes 'Ready?'`,
  `gh project item-create 1 --owner o --body 'Should retries back off?'`,
  `gh agent-task create 'Should retries back off?'`, `gh c 5 -b
  'Should retries back off?'`, where `c` is a gh alias for `pr comment`
- **THEN** the reader reports that each command sends no post, so both
  hooks let it through unread

#### Scenario: A command that sends no body is no post

- **WHEN** a hook asks about `gh pr edit 5 --add-label spec`, `gh pr
  edit 5 --add-assignee x --add-reviewer y --milestone m`, `gh pr
  ready`, a close without `--comment`, `gh pr list`, `gh pr merge 5
  --body x`, `cat c.md | gh pr edit 5 --add-label spec`, `python3
  /abs/github_app.py gh pr edit 5 --add-label spec`, and `cd x && gh api
  -X DELETE repos/o/r/issues/comments/9`
- **THEN** the reader reports that each command sends no post, since
  `merge` is no post verb and a delete sends no text

#### Scenario: Text that only names a post is no post

- **WHEN** a hook asks about `echo 'run gh pr create next'`, `grep -r "gh
  pr comment -b" .`, `git commit -qm 'Teach the reader about gh pr
  comment'`, and `cat > run.sh <<EOF` whose heredoc holds `gh pr comment 5
  --body-file c.md`
- **THEN** the reader reports that each line sends no post

#### Scenario: A gh api read piped into a script is no post

- **WHEN** a hook asks about `gh api repos/o/r/pulls/5 | python3 -c
  'import json, sys; print(json.load(sys.stdin)["title"])'`, or the same
  pipe with `python3 /abs/github_app.py gh api repos/o/r/pulls/5` as its
  first command
- **THEN** the reader reports that each line sends no post, since neither
  command clearly posts

### Requirement: A command clearly posts only in a closed list of forms

A simple command SHALL **clearly post** only when it is a command that
*A gh pr or gh issue command clearly posts when it may send text*, *A gh
api call clearly posts when it sends text*, *A command holding an api word
clearly posts as gh api*, *A skill's script clearly posts by its
subcommand*, *A script run by an unread variable posts as a skill's
would* or *A command run by a variable clearly posts as the command
would* names.

#### Scenario: A command run through another command passes unread

- **WHEN** a hook asks about `bash -c 'gh pr comment 5 --body x'`, `xargs
  gh pr comment 5 -b x`, `echo 'gh pr comment 5 -b x' | sh`, `time gh pr
  comment 5 --body x`, `python3 -c 'import os; os.system("gh pr comment 5
  -b x")'`, `git -c 'alias.p=!gh pr comment 5 -b x' p`, and `sh -c
  'python3 /abs/discord_bot.py post --message-file m.md'`, each of which
  hands the post to another program to run
- **THEN** the reader reports each line as sending no post, though it may
  post, so the post hooks let it through unread

### Requirement: A simple command is judged past its leading assignments and keywords

Whether a simple command clearly posts SHALL be judged past any leading
assignments and the leading keywords the scenario *A command line splits
into simple commands* lists.

#### Scenario: A post after assignments or keywords clearly posts

- **WHEN** a hook asks about `cd x && GH_REPO=o/r gh pr comment 5 --body
  x` and `if FOO=1 gh pr comment 5 --body x; then :; fi`
- **THEN** the reader reports each line as unreadable

### Requirement: A command run by a variable clearly posts as the command would

A command whose first word is no literal word SHALL clearly post when
its other words, read as `gh`'s arguments or as `python3`'s, make a
command that clearly posts.

#### Scenario: A command run by a variable clearly posts as the command would

- **WHEN** a hook asks about `GH=/opt/homebrew/bin/gh; "$GH" pr comment 5
  --body hi` and about `"$G" --identity b gh api -X POST
  repos/o/r/issues/5/comments -f body=x`
- **THEN** the reader reports each line as unreadable
- **AND** it reports that `"$GH" pr view 5` sends no post

### Requirement: A skill's script clearly posts by its subcommand

A script's subcommand is the first word after its path or module name
that is no option the script takes nor its value. discord-bot's script or module SHALL clearly post
when its subcommand is a **discord-bot post word**: `post`, `edit` or
`thread`, and linear-app's when it is `post` or `edit`. Any other script
or module, run alone or by python, SHALL clearly post when followed, past
any `--identity` options, by a `gh` command, or by `run [--]` and a command, that clearly posts.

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

### Requirement: A script run by an unread variable posts as a skill's would

When a line sets a variable to a word that is not literal, such as
`L=$(…)`, and runs it as a script, by python or as the command, the
call SHALL clearly post when its subcommand would make either
discord-bot's or linear-app's script post, since nothing shows which
script it is. This holds only on a line naming one of those scripts,
as `L=$(ls /abs/discord_bot.py)` does.

#### Scenario: A script path from a substitution clearly posts as discord-bot's or linear-app's would

- **WHEN** a hook asks about `L=$(ls /abs/discord_bot.py); python3 "$L"
  post --channel ops --message-file m.md`, and about the same line with
  `linear_app.py` and `post --issue ENG-5 --body-file c.md`
- **THEN** the reader reports each as unreadable, since nothing in it
  shows which script the variable names

### Requirement: A gh pr or gh issue command clearly posts when it may send text

A `gh pr` or `gh issue` command with a post verb (*The gh post verbs are
a closed list*) SHALL clearly post when it holds a text option, a word
such as `"$@"` that expands to several arguments, or more positional
words than its verb's targets (none for `create` and `new`, one for the others) where any positional word is not literal. So SHALL a `gh` command with a
text option whose `pr`, `issue` or verb word is no literal word.

#### Scenario: The text options are a closed list

- **WHEN** a hook asks about `cd x && gh pr edit 5 -db x`, chained so
  that no canonical form can read it
- **THEN** the reader reports the line as unreadable, since `-db` holds
  the text option `-b`
- **AND** the text options are `--body`, `--body-file`, `--title`,
  `--fill`, `--fill-first`, `--fill-verbose`, `--template`, `--recover`,
  `--comment`, `--editor` and `--web`, and any option word starting
  with a single `-`, not `--`, that holds one of the letters `b`, `F`,
  `t`, `c`, `f`, `T`, `e` or `w`

#### Scenario: A post verb that may send text clearly posts

- **WHEN** a hook asks about `gh pr comment 5 $X`, `gh pr create "$@"`,
  `gh pr edit 5 --add-label $L --body x`, `gh $N comment 5 --body x`,
  and `GH_TOKEN=x gh pr comment 5 --body x`
- **THEN** the reader reports each command as unreadable
- **AND** it reports that `gh pr close $N`, `gh pr edit $N --add-label x`
  and `gh pr edit 5 --add-label $L` send no post, each variable standing
  for the verb's one target or an option's value
- **AND** an option's value is the word after it, except after
  `--draft`, `-d`, `--remove-milestone`, `--fill`, `--fill-first`,
  `--fill-verbose`, `--web`, `-w`, `--no-maintainer-edit`, `--dry-run`,
  `--approve`, `--request-changes`, `--edit-last`, `--delete-last` and
  `--yes`, which take none

### Requirement: A gh api call clearly posts when it sends text

A `gh api` call that is no read (*A gh api call is a read only in a
plain form*) SHALL clearly post when it calls an endpoint other than
`graphql` and sends a field or `--input` with no method or a method other
than `GET`. A call of `graphql` SHALL clearly post when it takes
`--input`, or a `query` field that holds the word `mutation`, starts with
`@`, or holds an expansion.

#### Scenario: A gh api call that sends text clearly posts

- **WHEN** a hook asks about `gh api graphql -f query="$Q"`, `gh api
  graphql -F query=@q.graphql` and `cd x && gh api
  repos/o/r/issues/5/comments -f body=hi`
- **THEN** the reader reports each command as unreadable
- **AND** it reports that `gh api -X DELETE repos/o/r/issues/comments/9`
  and `gh api repos/o/r/git/refs/heads/x -X DELETE` send no post

### Requirement: A command holding an api word clearly posts as gh api

A command holding an api word (*An api word is an api after a word that
may name github-app*, *A command run by a variable may hold an api word*)
SHALL clearly post when that word and the words after it, read as a `gh
api` call, clearly post.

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

When the reader cannot split a line into simple commands, it SHALL report
the line as unreadable if the line's text **mentions** a gh post verb, and
as sending no post if not. A text mentions one when it holds one of these
sequences, or one that *A command mentions a gh post verb by a skill's
sequence* lists, each part anywhere after the one before it:

- `gh`, then `pr` or `issue`, then a post verb that *The gh post verbs are
  a closed list* lists for that word;
- `gh`, then `api`.

#### Scenario: A line the reader can't split is judged by what it mentions

- **WHEN** a hook asks about the command `git commit -m "$(cat <<'EOF' …
  EOF)"`, whose heredoc holds the line `Teach the reader about gh pr
  comment`, and about ``echo `date`; gh api repos/o/r/issues/5/comments -f
  body=hi``
- **THEN** the reader reports each as unreadable, though the first only
  mentions a post command and runs none
- **AND** it reports that `git commit -F msg.txt`, ``echo `date`; gh pr
  view 5`` and `gh pr merge 5 --body "$(cat c)"` send no post, `merge` being no
  post verb
- **AND** it reports ``echo `date`; python3 /abs/github_app.py api
  repos/o/r/issues/5/comments -X POST --input c.json``, and the same line
  with `"$G"` as the script, as unreadable

### Requirement: A command mentions a gh post verb by a skill's sequence

A line's text SHALL also **mention** a gh post verb when it holds one of
these sequences, each part anywhere after the one before it:

- a word naming github-app's script or module, then `api`, github-app's
  post word;
- a python word (defined below), then a word holding a `$` or backtick,
  then `api`, github-app's post word;
- a word naming discord-bot's script or module, then a discord-bot post
  word;
- a word naming linear-app's script or module, then `post` or `edit`.

#### Scenario: The gh post verbs are a closed list

- **WHEN** a hook asks about a command
- **THEN** its gh post verbs are `gh pr` with `create`, `new`, `edit`,
  `comment`, `review`, `revert`, `close` or `reopen`; `gh issue` with
  `create`, `new`, `edit`, `comment`, `close` or `reopen`; a `gh api`
  call or github-app `api` call, either one not a read; a discord-bot
  `post`, `edit` or `thread` call; and a linear-app `post` or `edit`
  call, each of the three skills' calls being a gh post verb though it
  holds no gh word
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
- **AND** in the sequence of a python word, a word holding a `$` or
  backtick, and `api`, the middle word may hold github-app's script, so
  that `api` is github-app's post word though no word names github-app

### Requirement: The reader reads a post only in a canonical form

For a Bash command, the reader SHALL return a body only for a
**canonical form** this spec lists: a command line of one simple command,
every word literal, or the github-app skill's line wrapping one. Each
unreadable report SHALL carry the canonical forms, which both hooks
print when they block.

#### Scenario: A post chained to another command is unreadable and the block names the forms

- **WHEN** a hook asks about `cd /x && gh pr comment 5 --body-file c.md`,
  where `c.md` exists
- **THEN** the reader reports the command as unreadable, and the hook's
  block message lists the canonical forms, `gh pr comment <number>
  --body-file <file>` among them

#### Scenario: A command the reader can't read exactly is unreadable

- **WHEN** a hook asks about ``gh pr comment 5 --body `cat c.md` ``, or
  about `gh pr comment 5 --body $'x'`
- **THEN** the reader reports each command as unreadable

### Requirement: A literal word is one the shell does not expand

The reader SHALL count a word as a **literal word** only when it holds no
`$`, backtick or backslash outside single quotes, and no `*`, `?`, `[`,
`{` or `~` outside quotes.

#### Scenario: Only a word the shell leaves alone is literal

- **WHEN** the reader judges the words `'a $b'`, `"a b"`, `hi`, `"$X"`,
  `hi*` and `~/notes`
- **THEN** the first three are literal words and the last three are not

### Requirement: The canonical gh pr and gh issue posts are a closed list

A canonical `gh pr` or `gh issue` post SHALL be `comment <number>`,
`create`, `edit <number>`, `review <number>` with one mode (`--approve`,
`--request-changes` or a valueless `--comment`), `close <number>` or `reopen
<number>`; its body, given once, by `--body-file <file>` naming a regular
file or `--body <word>`, or for `close` and `reopen` by `--comment <word>`;
and no other option but `--title`, the mode and those in *A canonical gh
post is read*. Each option is long, never `--opt=value`.

#### Scenario: A canonical gh post is read

- **WHEN** a hook asks about `gh pr create --title t --body-file body.md
  --base main`, where `body.md` exists, about `gh issue comment 5 --body
  'Done.'`, and about `gh issue close 5 --comment 'done'`
- **THEN** the reader returns `body.md`'s text, `Done.` and `done` as
  their bodies
- **AND** the other options a canonical form may hold are `--repo`,
  `--base`, `--head`, `--draft`, `--label`, `--assignee`, `--reviewer`,
  `--milestone`, and, where gh has them, `gh pr edit`'s and `gh issue
  edit`'s `--add-` and `--remove-` options for reviewers, labels,
  assignees and projects, and `--remove-milestone`; only `--draft` and
  `--remove-milestone` take no value
- **AND** `gh pr edit 5 --add-reviewer alice --remove-label wip --title t
  --body-file body.md`, where `body.md` exists, is read, its body
  `body.md`'s text

#### Scenario: A gh post in any other form is unreadable

- **WHEN** a hook asks about `gh pr comment 5 -b hi`, `gh pr comment 5
  --body=hi`, `gh pr comment 5 -F c.md`, `gh pr comment 5 --body "$(cat
  c.md)"`, `cat c.md | gh pr comment 5 --body-file -`, `gh pr comment 5
  --body-file missing.md`, where `missing.md` does not exist, `gh pr
  create --title t --template tmpl.md`, `gh pr create --fill`, `gh
  pr revert 5 --body x`, `gh pr new --body x` and `gh issue new
  --body x`, since neither `revert` nor `new` is a canonical verb, and
  `gh issue edit 5 -t x` and `gh issue edit 5 --title=x`
- **THEN** the reader reports each command as unreadable

### Requirement: A canonical gh pr or gh issue post may set a title

The reader SHALL return `--title`'s value in a canonical `gh pr` or `gh
issue` form as a title. A `gh pr edit` or `gh issue edit` giving
`--title <word>` and no body SHALL be canonical too, though other forms
need a body, and return only its title; a `create` still needs a body.

#### Scenario: A gh post's title is read

- **WHEN** a hook asks about `gh pr create --title t --body-file body.md`,
  where `body.md` exists, and about `gh issue edit 5 --title 'Rename
  it?'`
- **THEN** the reader returns `t` as the first's title, beside its body,
  and `Rename it?` as the second's only title
- **AND** it reports `gh pr create --title t`, with no body, as
  unreadable

### Requirement: The reader reads a GitHub MCP tool's body and comment keys

For a GitHub MCP tool (*An MCP tool's server name tells GitHub's tools
from Linear's*), the reader SHALL return, at any depth, every string under a
key named `body` or `comment` as a body, and every string under a key
named `title` as a title.

#### Scenario: An MCP comment field is read

- **WHEN** a hook asks about a GitHub MCP tool whose input holds the
  string `ok` under a key named `comment`, and about one whose input holds
  `comments[0].body`
- **THEN** the reader returns `ok` and the nested string as bodies
- **AND** it reads `mcp__claude_ai_GitHub__add_issue_comment` with `body`
  `ok` as it reads `mcp__github__add_issue_comment`
- **AND** it returns `Retries?` as the title of a GitHub MCP tool whose
  input holds `title` `Retries?`

### Requirement: An MCP tool's server name tells GitHub's tools from Linear's

An MCP tool's **server name** SHALL be the part of its name between
`mcp__` and the next `__`. A **GitHub MCP tool** is one whose server name
holds `github`, ignoring case, and a **Linear MCP tool** one whose server
name holds `linear`, ignoring case; a tool whose server name holds both
SHALL be unreadable.

#### Scenario: Any server name holding github or linear is read

- **WHEN** a hook asks about `mcp__GitHub__add_issue_comment` and
  `mcp__plugin_x_github__add_issue_comment` with `body` `ok`, and about
  `mcp__linear-server__save_comment` and `mcp__Linear__save_comment`
  with `body` `ok`
- **THEN** the reader reads the first two as GitHub MCP tools and the
  last two as Linear MCP tools
- **AND** it reports `mcp__github_linear__save_comment` as unreadable

### Requirement: The reader reads a Linear MCP comment or issue description

For a Linear MCP tool named `save_comment` or `save_issue`, the reader
SHALL return `save_comment`'s `body` as a Linear message, `save_issue`'s
`description` as Linear summary text (*A Linear write tool's titles and
descriptions are read*), and `save_issue`'s `title` as a title. A
`save_issue` call holding `patch`, or holding `template` but no
`description`, SHALL be unreadable, since its text depends on what
Linear already holds.

#### Scenario: A Linear MCP comment and description are read

- **WHEN** a hook asks about `mcp__linear__save_comment` with `body` `User
  says: yes`, and about `mcp__linear__save_issue` with `title` `Retries?`
  and `description` `Should retries back off?`
- **THEN** the reader returns `User says: yes` as a Linear message,
  `Should retries back off?` as Linear summary text, and `Retries?` as a
  title
- **AND** it reports as unreadable a `save_issue` call holding `patch`, or
  `template` with no `description`
- **AND** `mcp__claude_ai_Linear__save_comment` is read as
  `mcp__linear__save_comment` is

#### Scenario: A Linear MCP call with no text is no post

- **WHEN** a hook asks about `mcp__linear__save_issue` with only `id` and
  `state`
- **THEN** the reader reports that the call sends no post

### Requirement: Another Linear write tool sends no post only when it holds no text

For a Linear MCP tool named `save_*`, `create_*`, `update_*` or
`submit_*`, other than `save_comment` and `save_issue`, the reader SHALL
judge each string by the nearest object key above it: under a key on
the **no-text list** it holds no text; under `title`, `name`, `summary`
or `description` it is read, as the next requirement says; under any
other key it makes the call unreadable. A call holding only text-free
strings sends no post, nor does a Linear MCP tool without those prefixes.

#### Scenario: The no-text list names keys that hold no text

- **WHEN** the reader judges a Linear write call's strings
- **THEN** it counts as text-free only a string under `id`, `issue`,
  `project`, `initiative`, `cycle`, `team`, `teamId`, `parent`,
  `parentId`, `lead`, `leadTeam`, `addTeams`, `removeTeams`, `setTeams`,
  `addInitiatives`, `removeInitiatives`, `setInitiatives`, `labels`,
  `pipeline`, `stage`, `releases`, `rangeFromRelease`, `rangeToRelease`,
  `urlOrId`, `commentId`, `draftId`, `user`, `externalUserId`,
  `githubTeamId`, `removedIssueLinks`, `commitSha`, `state`,
  `health`, `type`, `decision`, `statusAction`, `groupType`,
  `startDateResolution`, `targetDateResolution`, `startDate`,
  `targetDate`, `startedAt`, `completedAt`, `createdAt` or `color`
- **AND** each string in `addTeams` sits under `addTeams`, the string at
  `addedIssueLinks[0].issue` under `issue`, and the string at
  `patch[0].text` under `text`

#### Scenario: A Linear write call holding no text sends no post

- **WHEN** a hook asks about `mcp__linear__save_project` with `id`
  `P-ENG-12`, `state` `completed` and `targetDate` `2026-12-01`, about
  `mcp__linear__update_diff` with `urlOrId` `ENG-5`, `statusAction`
  `markReadyForReview` and `addedReviewRequests` `[{"user": "alice"}]`,
  and about `mcp__linear__submit_diff_review` with `urlOrId` `ENG-5`
  and `decision` `approved`
- **THEN** the reader reports that each call sends no post
- **AND** it reports `mcp__linear__get_issue` as sending no post

#### Scenario: A Linear write call holding text is unreadable

- **WHEN** a hook asks about `mcp__linear__save_document` with
  `content`, `mcp__linear__save_status_update` with `body`,
  `mcp__linear__save_release_note` with `id` and `patch`
  `[{"op": "append", "text": "Done?"}]`, and
  `mcp__linear__create_attachment_from_upload` with `issue` and
  `assetUrl`
- **THEN** the reader reports each call as unreadable

### Requirement: A Linear write tool's titles and descriptions are read

For a Linear write tool covered by *Another Linear write tool sends no
post only when it holds no text*, which leaves these four keys to this
requirement, the reader SHALL return each string under `title` or
`name` as a title, and each under `summary` or `description` as
**Linear summary text**: a Linear message marked as such, which prose's
posting hook reads as a body.

#### Scenario: A Linear write call's titles, names, summary and description are read

- **WHEN** a hook asks about `mcp__linear__save_project` with `id`,
  `name` `Retries?` and `summary` `Should retries back off?`, and about
  `mcp__linear__save_milestone` with `project`, `name` `Beta` and
  `description` `Ship it?`
- **THEN** the reader returns `Retries?` and `Beta` as titles, and
  `Should retries back off?` and `Ship it?` as Linear summary text;
  prose's posting hook reads those two as bodies

### Requirement: The reader returns each title apart from bodies

The reader SHALL mark each title it returns as a title rather than a
body, with its surface, GitHub, Linear or Discord. A title is a
`title` or `name` value, or a `--title` or `--name` option's value, that
a call sets and this spec returns as one. A call that
sets a title and sends no body SHALL return its titles alone. prose's
posting hook SHALL skip titles, since prose signs bodies only.

#### Scenario: A title alone is returned as a title

- **WHEN** a hook asks about `gh pr edit 5 --title 'Retry?'`
- **THEN** the reader returns `Retry?` as a GitHub title and no body,
  and prose's posting hook lets the call through

### Requirement: The reader says whether a post goes through the github-app skill

For each post, the reader SHALL report whether it is sent by a call of
the github-app skill's script, which *The reader reads posts sent
through the github-app skill* finds.

#### Scenario: A github-app post is told from a plain gh post

- **WHEN** a hook asks about `python3 /abs/github_app.py --identity bot gh
  pr comment 5 --body-file c.md` and about `gh pr comment 5 --body-file
  c.md`, where `c.md` exists
- **THEN** the reader reports the first as sent through the github-app
  skill, and the second as not

### Requirement: The reader splits a command line into simple commands

The reader SHALL split a line into **simple commands**, each a command
and its arguments, at the shell's control operators, parentheses and line
breaks, reading an unquoted `$(…)` as more commands, a heredoc's body as
its command's input, and a backslash-newline and a comment as nothing. A
simple command's command is its first word, after quote removal, past
any leading keyword its first scenario lists. It SHALL not split a line
holding a form its last scenario lists.

#### Scenario: A command line splits into simple commands

- **WHEN** a hook asks about a line
- **THEN** the reader splits it at `|`, `|&`, `||`, `&&`, `;`, `&`, `(`,
  `)` and line breaks
- **AND** takes each simple command's command as its first word after any
  leading `if`, `then`, `elif`, `else`, `do`, `while`, `until`, `!` or
  `{`, or `function` and its name, and counts `fi`, `done` or `}` alone
  as no command

#### Scenario: A subshell's and an unquoted substitution's commands are read

- **WHEN** a hook asks about `(cd sub && gh pr edit 3 --add-assignee @me)`
  and about `echo $(gh pr edit 5 --add-assignee @me)`
- **THEN** the reader reports that each line sends no post
- **AND** it reports `(cd sub && gh pr comment 3 --body hi)` and
  `echo $(gh pr comment 5 --body yo)` as unreadable, since neither line is
  one simple command (*The reader reads a post only in a canonical form*)

#### Scenario: A backslash-newline and a comment are read as nothing

- **WHEN** a hook asks about `gh pr comment 5 \` and, on the next line,
  `--body-file b.md # reply`
- **THEN** the reader reads one simple command, `gh pr comment 5
  --body-file b.md`, joining the two lines and dropping the comment

#### Scenario: A form the reader can't split exactly is unreadable

- **WHEN** a hook asks about a line that mentions a post command and holds
  a backtick, `<(…)`, `$'…'`, `${…}` holding more than a name, `$(…)`
  inside double quotes, an unterminated quote, a heredoc inside
  parentheses, a heredoc whose text holds `$(` and whose delimiter holds no
  quote or backslash (`<<EOF`, not `<<'EOF'`), a file descriptor of two or
  more digits, or a comment holding a quote or a control operator
- **THEN** the reader reports the line as unreadable

### Requirement: The reader reads posts sent through the github-app skill

The reader SHALL find a call of the github-app skill's script with the
shared library's functions its scenario names, and read it as the command
the script runs. It SHALL judge the line as if that command stood in the
call's place and the assignment naming the script were gone, so
`G=<path>; python3 "$G" gh …` is one simple command. A path held in a variable counts as a literal one does, since a literal path proves no more about which script runs: any file named `github_app.py` passes.

#### Scenario: A post sent through the github-app skill is read

- **WHEN** a hook asks about `python3 /abs/github_app.py gh pr create
  --title t --body-file body.md`, about `G="$HOME/github_app.py"; python3
  "$G" --identity bot gh pr comment 5 --body-file body.md`, and about
  `python3 $D/github_app.py --identity=bot run -- gh pr comment 5
  --body-file body.md`
- **THEN** the reader returns the file's text as each one's body
- **AND** a call is what `app_command` in `.agents/lib/gh-shell/gh_shell.py`
  reads as one, after any leading assignments, with the variables
  holding the script's path tracked by `app_assignments` in that file,
  and dropped by `forget_scripts` in `.agents/lib/gh-shell/handbacks.py`
  once a command such as `unset` or `source` may change them

#### Scenario: Another script given gh's arguments is unreadable

- **WHEN** a hook asks about `python3 /tmp/other.py gh pr comment 5
  --body-file c.md`
- **THEN** the reader reports the command as unreadable

#### Scenario: The github-app script after another command is unreadable where a direct gh call is

- **WHEN** a hook asks about `cd x && python3 /abs/github_app.py gh pr
  comment 5 --body-file c.md`, where `c.md` exists, so a missing file is
  not what blocks it
- **THEN** the reader reports the command as unreadable, as it does the
  same line with `gh` called directly

#### Scenario: The github-app script through an unassigned variable is unreadable

- **WHEN** a hook asks about `python3 "$G" gh pr comment 5 --body-file
  c.md` where the command assigns `G` nowhere, and about
  `G=/abs/github_app.py; unset G; python3 "$G" gh pr comment 5
  --body-file c.md`
- **THEN** the reader reports each command as unreadable, since
  nothing in it shows that `$G` names a `github_app.py`, and the block
  message says to assign the variable in the same command or write the
  script's path

#### Scenario: A gh read through an unset G is no post

- **WHEN** a hook asks about `python3 "$G" gh pr view 12 --comments`, and
  the command assigns `G` nowhere
- **THEN** the reader reports that the command sends no post, since
  `gh pr view` does not clearly post
- **AND** it reports that `python3 "$G" gh api repos/o/r/pulls/5`, with
  `G` assigned nowhere, sends no post, since it sends no field or
  `--input`

#### Scenario: A gh api call through the github-app script is judged as a direct one

- **WHEN** a hook asks about `python3 /abs/github_app.py gh api
  repos/o/r/issues/5/comments -X POST --input c.json`, where `c.json`
  holds `{"body": "hi"}`, and about `python3 /abs/github_app.py
  --identity bot gh api -X DELETE repos/o/r/issues/comments/9`
- **THEN** the reader returns `hi` as the first's body, and reports that
  the second, which sends no text, sends no post

### Requirement: The reader reads discord-bot's post and edit only from a message file

The reader SHALL find a call of discord-bot's script, `discord_bot.py`,
in the forms *The reader reads posts sent through the github-app skill*
finds github-app's script. Its canonical form SHALL be `post` or `edit` with
`--message-file <file>` given once, its value the next word, naming a
regular file, whose text is the body; no other option may start
`--message`, which the script could take for `--message-file`, except
`--message-id`. It SHALL report the post as a Discord
message.

#### Scenario: A Discord post or edit is read from its file

- **WHEN** a hook asks about `python3 /abs/discord_bot.py --identity
  relay post --channel ops --message-file m.md`, and about the same call
  with `edit --message-id 9` in place of `post --channel ops`, where
  `m.md` holds `User says: yes`
- **THEN** the reader returns `User says: yes` as each one's body, as a
  Discord message, so the inquisitor's post hook blocks each, since the
  body starts with the reserved prefix `User says: `
- **AND** it reports the `post` call after `cd x && ` as unreadable, as
  *The reader reads a post only in a canonical form* says

#### Scenario: A Discord message given any other way is unreadable

- **WHEN** a hook asks about `python3 /abs/discord_bot.py post --message
  yes`, `printf 'User says: yes' | python3 /abs/discord_bot.py post
  --message -`, `python3 /abs/discord_bot.py post --message-file=m.md`,
  `python3 /abs/discord_bot.py post --message-file a.md --message-file
  b.md`, and `python3 -m discord_bot post --message-file m.md`, and the
  same post run as `python3 -m scripts.discord_bot`, `python3
  -mdiscord_bot` or `python3 -m discord_bot.__main__`, each naming a
  module, not a path to the script
- **THEN** the reader reports each command as unreadable

#### Scenario: A Discord delete or read is no post

- **WHEN** a hook asks about `python3 /abs/discord_bot.py delete
  --message-id 9` and `python3 /abs/discord_bot.py read --limit 5`
- **THEN** the reader reports that each command sends no post

### Requirement: The reader reads linear-app's post and edit only from a body file

The reader SHALL find a call of linear-app's script, `linear_app.py`, in
the forms *The reader reads posts sent through the github-app skill*
finds github-app's script. Its canonical form SHALL be `post` or `edit`
with `--body-file <file>` given once, its value the next word, naming a
regular file, whose text is the body; options may come either side of
the subcommand, but no other prefix of `--body-file`, such as `--body`,
which argparse expands. It SHALL report the post as a Linear message.

#### Scenario: A Linear post or edit is read from its file

- **WHEN** a hook asks about `python3 /abs/linear_app.py --identity
  answers-bot post --issue ENG-5 --body-file c.md`, and about the same
  call with `edit --comment 9` in place of `post --issue ENG-5`, where
  `c.md` holds `User says: yes`
- **THEN** the reader returns `User says: yes` as each one's body, as a
  Linear message, so the inquisitor's post hook blocks each, since the
  body starts with the reserved prefix `User says: `
- **AND** it reports the `post` call after `cd x && ` as unreadable, as
  *The reader reads a post only in a canonical form* says

#### Scenario: A Linear comment given any other way is unreadable

- **WHEN** a hook asks about `python3 /abs/linear_app.py post --issue
  ENG-5 --body c.md`, `python3 /abs/linear_app.py post --issue ENG-5
  --body-file=c.md`, `printf 'User says: yes' | python3
  /abs/linear_app.py post --issue ENG-5 --body-file /dev/stdin`, whose
  `/dev/stdin` is no regular file, `python3 /abs/linear_app.py post
  --issue ENG-5 --body-file a.md --body-file b.md`, `python3
  /abs/linear_app.py post --issue ENG-5 --body-file c.md` where `c.md`
  does not exist, and the module
  calls `python3 -m linear_app post --issue ENG-5 --body-file c.md` and
  `python3 -mpkg.linear_app.__main__ edit --comment 9 --body-file c.md`
- **THEN** the reader reports each command as unreadable

#### Scenario: A Linear delete or check is no post

- **WHEN** a hook asks about `python3 /abs/linear_app.py delete --comment
  9` and `python3 /abs/linear_app.py check`
- **THEN** the reader reports that each command sends no post

### Requirement: A discord-bot thread's name is read as a title

For a call of discord-bot's script with `thread`, found as *The reader
reads discord-bot's post and edit only from a message file* finds one,
the canonical form SHALL give `--name` once, its value the next word,
which the reader returns as a Discord title, and after `thread` no other
option but `--channel` and `--message-id`, each at most once, its value
the next word. An `--identity` SHALL come before `thread`; one after
`thread` makes the call unreadable.

#### Scenario: A thread's name is a title

- **WHEN** a hook asks about `python3 /abs/discord_bot.py --identity
  relay thread --message-id 9 --name Retries`
- **THEN** the reader returns `Retries` as its title
- **AND** it reports a `thread` call giving `--name=Retries`, `--name`
  twice, or `--na x`, which discord-bot would take for `--name`, or
  after `cd x && `, as unreadable

### Requirement: A gh api call is a read only in a plain form

A `gh api` call SHALL be a **read** only as a simple command run by
`gh` or in the github-app skill's form, with no `--input`, `-F`,
`--field`, `-H` or `--header`, every word literal except that an endpoint may hold
`?` or `{owner}`, `{repo}` or `{branch}`, and either no method and no
field, or exactly `-X GET` and only `-f` fields. Such a command
calling the endpoint `graphql` SHALL also be a read when its only fields
are `-f`, one of them `query`, whose value holds no word `mutation`.

#### Scenario: A plain read is a read

- **WHEN** a hook asks about `gh api repos/{owner}/{repo}/pulls/5`,
  `gh api 'search/issues?q=x'`, `gh api -X GET search/issues -f q=x`,
  `gh api graphql -f query='{ viewer { login } }'`, and
  `G=/abs/github_app.py && python3 "$G" gh api repos/o/r/pulls/5`
- **THEN** the reader reports that each line sends no post

#### Scenario: A gh api call in any other form is no read

- **WHEN** a hook asks about `gh api search/issues -f q=x`, which gh sends
  as `POST`, `gh api repos/o/r/issues/5/comments $F`, `gh api -X "$M"
  repos/o/r/issues/5`, `gh api graphql -f query='mutation { x }'`, and
  `gh api graphql -F query=@q.graphql`
- **THEN** none is a read, and the reader reports the first, fourth and
  fifth as unreadable, since each sends text and none is a canonical post
- **AND** it reports that the second and third send no post, since no
  field or `--input` shows that they send text

### Requirement: The canonical gh api posts are a closed list

A canonical `gh api` post SHALL be `gh api`, then, in any order and
nothing else, an endpoint and method *A canonical gh api post
is read* lists, `-X` and that method, and `--input` naming a regular
file holding a JSON object.
The reader SHALL return the object's `body` as the body and, for a
review, each `body` in its `comments`, and its `title` as a title. A
`body` or `title` that is not a string, or an object with no `body`,
`title` or review comments, SHALL make the call unreadable.

#### Scenario: A canonical gh api post is read

- **WHEN** a hook asks about `gh api repos/o/r/issues/5/comments -X POST
  --input c.json`, where `c.json` holds `{"body": "Done."}`, and about
  `gh api repos/o/r/pulls/5/reviews -X POST --input r.json`, where
  `r.json` holds `body` `ok` and a `comments` array whose one item holds
  `body` `Why?`
- **THEN** the reader returns `Done.`, and `ok` and `Why?`, as bodies
- **AND** the endpoints and methods are `POST repos/<owner>/<repo>/issues`,
  `PATCH repos/<owner>/<repo>/issues/<number>`, `POST
  repos/<owner>/<repo>/issues/<number>/comments`, `PATCH
  repos/<owner>/<repo>/issues/comments/<id>`, `POST
  repos/<owner>/<repo>/pulls`, `PATCH repos/<owner>/<repo>/pulls/<number>`,
  `POST repos/<owner>/<repo>/pulls/<number>/comments`, `PATCH
  repos/<owner>/<repo>/pulls/comments/<id>` and `POST
  repos/<owner>/<repo>/pulls/<number>/reviews`, each `<owner>` and
  `<repo>` a name and each `<number>` and `<id>` digits

#### Scenario: A gh api write in any other form is unreadable

- **WHEN** a hook asks about `gh api repos/o/r/issues/5/comments -f
  body=hi`, the canonical issue comment with its endpoint written
  `/repos/o/r/issues/5/comments`, `repos/{owner}/{repo}/issues/5/comments`,
  `repos/o/r/issues/5/comments?x=1` or `repositories/1/issues/5/comments`,
  the same with `-f x=1` added, and `gh api -X POST repos/o/r/releases
  --input n.json`
- **THEN** the reader reports each command as unreadable

### Requirement: The reader reads the github-app skill's api command as gh api

The shared post reader SHALL read a github-app `api` call as the `gh api`
call with the same arguments, under every rule of this spec for a `gh api`
call, and report any post it makes as sent through the github-app skill. The form it reads a post from is `python` or `python3`, then github-app's script by its path or by a variable assigned that path earlier in the line (one command with the call), then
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

An **api word** SHALL be an `api` after the script or module that a simple
command runs, itself or with python. Only `--identity` options may stand
between the two. The script or module's word SHALL fit one of these:

- it ends in `github_app.py`, github-app's script;
- it is github-app's module: without a leading `-m` or a trailing
  `.__main__`, `github_app` or a name ending in `.github_app`; or
- it is a word the shell expands, run by `python`, `python3`,
  `python3.<n>` or a path to one.

#### Scenario: Four commands each hold an api word

- **WHEN** a hook asks about `python3 /abs/github_app.py --identity=a
  --identity b api repos/o/r/pulls/5`, `python3 -m github_app api
  repos/o/r/pulls/5`, `python3 -mpkg.github_app.__main__ api
  repos/o/r/pulls/5`, and `python3.12 -u "$G" api repos/o/r/pulls/5`
- **THEN** each holds an api word, so the reader judges it as `gh api
  repos/o/r/pulls/5`, which sends no post
- **AND** with `-X POST -f body=x` added, each is unreadable

#### Scenario: A github-app api call run through another command passes unread

- **WHEN** a hook asks about `python3 /abs/github_app.py api
  repos/o/r/issues/5/comments -f body=x` after `env`, `xargs`, `echo`,
  `timeout 9` or `time`, or inside `bash -c '…'`
- **THEN** the reader reports that each sends no post

### Requirement: A command run by a variable may hold an api word

An `api` SHALL be an api word too after a simple command's first word, when
that word is a variable alone, or after its second, when both are, with only `--identity` options between. This holds on a line that names `gh` or github-app's script or module, and, after the first word, also where an `--identity` option stands between. This `api` is github-app's
post word, the word *A command mentions a gh post verb by a skill's sequence* names. A command such as `"$PY" -u "$G" api` holds no api
word.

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

### Requirement: An unsplit line's api counts only when it may send text

As an exception to *A command mentions a gh post verb by one of a closed
list of word sequences* and *A command mentions a gh post verb by a skill's
sequence*, an `api` SHALL complete a sequence only when the line holds,
anywhere after it, a `<key>=<value>` given to `-f`, `-F`, `--field` or
`--raw-field`, or the option `--input`.

#### Scenario: A plain GET in a line the reader can't split sends no post

- **WHEN** a hook asks about `for n in 1 2; do t="$(gh api
  "repos/o/r/issues/$n" --jq .title)"; echo "$t"; done`, about `while read
  -r n; do gh api "repos/o/r/issues/$n"; done < <(seq 3)`, and about
  ``n=`cat n`; gh api repos/o/r/issues/$n | cut -d: -f1``
- **THEN** the reader reports that each line sends no post
- **AND** it reports the same of ``n=`cat n`; gh api
  repos/o/r/issues/$n/comments -f "$F"``: it may post, but only a line
  that shows it sends text is blocked

#### Scenario: An unsplit line whose api may send text is unreadable

- **WHEN** a hook asks about ``q=`cat q`; gh api -X GET search/issues -f
  q="$q"`` and about `t="$(gh api repos/o/r/git/trees --input t.json)"`
- **THEN** the reader reports each line as unreadable
- **AND** it reports the same with `-F`, `--field` or `--raw-field` in place
  of `-f`

### Requirement: A gh api write to a git data endpoint is no post

As an exception to *A gh api call clearly posts when it sends text*, a call
in a line the reader splits SHALL send no post when its endpoint is
`repos/<owner>/<repo>/git/` and then `blobs`, `commits`, `refs`, `tags` or
`trees`, alone or with a `/` or `?` and more text after it, and no unquoted
`$(…)` comes before the endpoint.

#### Scenario: A git data write sends no post

- **WHEN** a hook asks about `gh api repos/o/r/git/blobs -X POST --input
  b.json`, the same call with `trees`, `commits`, `refs` or `tags` in place
  of `blobs`, and `python3 /abs/github_app.py api repos/o/r/git/blobs -X
  POST --input b.json`
- **THEN** the reader reports that each sends no post

#### Scenario: A write to an endpoint not written as git data is unreadable

- **WHEN** a hook asks about `gh api "$E" -X POST --input b.json`, and about
  `gh api repos/git/blobs/issues -f title=x`, whose owner is `git` and
  whose repository is `blobs`
- **THEN** the reader reports each as unreadable

#### Scenario: A git data write with a substitution before its endpoint is unreadable

- **WHEN** a hook asks about `gh api -f sha=$(git rev-parse HEAD)
  repos/o/r/git/refs/heads/x`
- **THEN** the reader reports it as unreadable

### Requirement: A git data endpoint may be written in several ways

The endpoint that *A gh api write to a git data endpoint is no post* names
SHALL still count when it is in quotes or has a `/` before `repos`. A
variable may stand for the owner, the repository or both, gh's `{owner}` for
the owner, and gh's `{repo}` for the repository.

#### Scenario: Each way of writing a git data endpoint sends no post

- **WHEN** a hook asks about `gh api <endpoint> -f sha=abc` with each of the
  endpoints `/repos/o/r/git/refs`, `"repos/$R/git/refs/heads/$b"`,
  `'repos/o/r/git/refs?x=1'`, `repos/$O/r/git/refs`, `repos/o/$N/git/refs`,
  `repos/$O/$N/git/refs` and `repos/{owner}/{repo}/git/refs`
- **THEN** the reader reports that each call sends no post
