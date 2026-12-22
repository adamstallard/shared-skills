# gh-shell Specification

## Purpose
gh-shell is the shared library in `.agents/lib/gh-shell/` that reads an
agent's tool calls for spec-check's and prose's hooks. This spec covers how
it finds a hand-back, a call that puts a pull request before a reviewer:
which pull request the call names, and whether gh-shell judges the call,
which tells a hook it may trust what the call printed to name that pull request. gh-post's spec covers gh-shell's post reader.

## Requirements

### Requirement: spec-check's and prose's hooks find hand-backs through gh-shell

spec-check's and prose's hooks SHALL find hand-backs through gh-shell's
`handbacks.py`, so they never disagree about a call.

#### Scenario: Both skills read a hand-back alike

- **WHEN** spec-check and prose each read `gh pr ready 12 -R o/r`, each
  through its own hook
- **THEN** both find a hand-back of pull request 12 in `o/r`

### Requirement: A hand-back is a call that puts a pull request before a reviewer

gh-shell SHALL count only these calls as a **hand-back**: `gh pr create`
or `gh pr new`, unless it has `--dry-run`, or has `--draft` (`-d`) and no
`--reviewer` (`-r`); `gh pr ready`, unless it has `--undo`; `gh pr edit`
with a non-empty `--add-reviewer`; a GitHub MCP server's
`create_pull_request` tool, unless its `draft` is true and it lists no
`reviewers`; and that server's `update_pull_request` tool with `draft:
false` or a non-empty `reviewers`. A switch
given `=false`, `=0` or `=f` is off.

#### Scenario: A draft is a hand-back only when it requests a review

- **WHEN** an agent runs `gh pr create --draft`, then later `gh pr create
  --draft --reviewer octocat`
- **THEN** the first is not a hand-back and the second is

#### Scenario: A switch set to false is off

- **WHEN** an agent runs `gh pr create --draft=false -t x`
- **THEN** gh-shell finds a hand-back

#### Scenario: An undone ready and a plain edit are no hand-backs

- **WHEN** an agent runs `gh pr ready 7 --undo`, then `gh pr edit 7 --body
  x`
- **THEN** gh-shell finds no hand-back in either

### Requirement: A GitHub MCP tool is one whose server's name holds github

gh-shell SHALL read a tool as a GitHub MCP tool as gh-post's *An MCP
tool's server name tells GitHub's tools from Linear's* defines one (the
server's part of its name holds `github`, ignoring case), even when that
part also holds `linear`. On Cursor, which names a tool's
server apart from the tool, it SHALL read a tool as one when that
server's name holds `github`, ignoring case. gh-shell SHALL judge every
hand-back of a GitHub MCP tool, since an MCP call holds no shell command.

#### Scenario: A tool of a server named for GitHub is a GitHub MCP tool

- **WHEN** a hook reads `mcp__claude_ai_GitHub__update_pull_request` with
  `draft: false`, and `mcp__other__github_update_pull_request` with the
  same input
- **THEN** gh-shell finds a hand-back in the first, and judges it, and
  finds none in the second

#### Scenario: On Cursor, the server's own name tells a GitHub MCP tool

- **WHEN** a Cursor hook reads the tool `update_pull_request` with
  `draft: false`, from the MCP server `my-github`
- **THEN** gh-shell finds a hand-back

### Requirement: gh-shell passes over leading assignments and keywords to find gh

To find a simple command's program, gh-shell SHALL pass over its leading
assignments and the keywords `if`, `then`, `elif`, `else`, `do`,
`while`, `until`, `!`, `{` and `time`; a keyword is not a command
beside a hand-back. A closing `fi`, `done` or `}` alone is no command, as
gh-post's scenario *A command line splits into simple commands* says.

#### Scenario: gh after a keyword is found

- **WHEN** a hook reads `time gh pr ready 7`, `{ gh pr ready 7 -R o/r; }`
  and `if gh pr ready 7; then true; fi`
- **THEN** gh-shell finds a hand-back in each, and judges each

### Requirement: gh-shell reads a gh call run through github-app's script as that gh call

gh-shell SHALL read `python3 <path>/github_app.py gh <arguments>`, also
with `python` or with `--identity` options before `gh`, as the gh call it
runs, and the script's `run`, with or without `--`, followed by a
command, as that command. A variable assigned the script's path earlier
in the same command may name the script, tracked as gh-post's *The reader reads posts
sent through the github-app skill* says. The judging checks skip that
assignment and the script's own words, such as `$G`.

#### Scenario: A hand-back run as a GitHub App is judged

- **WHEN** an agent runs `G=/s/github_app.py; python3 $G gh pr create -t
  x -r adam`
- **THEN** gh-shell finds a `gh pr create` hand-back requesting a review
  from `adam`, and judges the command

### Requirement: A hand-back names its pull request by number or names none

A hand-back SHALL **name its pull request by number** when it gives the
pull request's number in ASCII digits, alone or after a `#` (gh reads
`#7` as pull request 7), or its URL, which holds the number: `<repository
URL>/pull/<number>`, with or without a page after it, such as `/files`.
An MCP `update_pull_request` names it by its `pullNumber`, or else its
`pull_number`. Any other selector, such as a branch, and no selector, as
in `gh pr create`, name none by number.

#### Scenario: A number or a URL names the pull request, a branch does not

- **WHEN** a hook reads `gh pr ready 12`, `gh pr ready '#12'`, `gh pr
  ready https://github.com/o/r/pull/12/files` and `gh pr ready spec`
- **THEN** the first three name pull request 12 by number, and the last
  names none by number

### Requirement: A hand-back names its repository by its URL, -R, GH_REPO or its MCP owner

A hand-back SHALL **name its pull request with its repository** when it
gives the pull request's URL, or gives a number or branch and a
repository: from `-R` or `--repo`, before `pr`, between `pr` and its verb
or after the verb, the last one given counting; from `GH_REPO=<value>`
right before gh, when no `-R` or `--repo` is given; or from the MCP call's
`owner` and `repo`. A hook can find such a pull request before the call.

#### Scenario: GH_REPO names the repository and -R wins over it

- **WHEN** a hook reads `GH_REPO=o/r gh pr ready 7`, then `GH_REPO=o/r gh
  pr ready 7 -R x/y`, then `gh pr ready 7`
- **THEN** the first names pull request 7 in `o/r`, the second in `x/y`,
  and the third names no repository

### Requirement: A judged command holds one gh call, which is a hand-back

gh-shell SHALL **judge** a shell command exactly when: gh-post's shell
reader splits it, refusing no part; every word is literal; it holds one
gh call, a hand-back, whose gh is its simple command's program or is run
by github-app's script; it meets *A judged command sets no variable but
GH_REPO* and *A judged command hides no output*; and each other simple
command meets *Beside a hand-back stand only cd, true, sleep and git
push, add or commit*.

#### Scenario: A second gh call leaves a command unjudged

- **WHEN** a hook reads `gh pr view 7 && gh pr ready 7`
- **THEN** gh-shell finds the `gh pr ready` hand-back and does not judge
  the command

#### Scenario: A word that is not literal leaves a command unjudged

- **WHEN** a hook reads `cd ~/x && gh pr ready 7`, `gh pr create -t
  costs\*5`, and `gh pr
  create -t 'costs $5'`
- **THEN** gh-shell judges only the last

### Requirement: A judged command sets no variable but GH_REPO

gh-shell SHALL not judge a command that assigns a variable, except
`GH_REPO=<value>`, with a value, right before the gh call. `GH_REPO`
before another command, and an assignment with no command after it,
each leave the command unjudged.

#### Scenario: Only GH_REPO may be set, and only before gh

- **WHEN** a hook reads `FOO=1 gh pr ready 7`, `GH_REPO=o/r cd x && gh pr
  ready 7`, `X=1; gh pr ready 7` and `GH_REPO=o/r gh pr ready 7`
- **THEN** gh-shell judges only the last

### Requirement: A judged command hides no output

gh-shell SHALL not judge a command with a redirection that sends
standard output or standard error away from the hook, as `> f`,
`2>/dev/null` and `>&-` do, because spec-check's hook finds the pull
request handed back in what the call printed, and gh may print it on
either. `2>&1` and `>&2` only join the two, so a command holding them may
still be judged.

#### Scenario: Output sent elsewhere leaves a command unjudged

- **WHEN** a hook reads `gh pr create -t x > out`, `gh pr ready 7
  2>/dev/null` and `gh pr ready 7 2>&1`
- **THEN** gh-shell judges only the last

### Requirement: gh-shell gives the reason it does not judge a hand-back

When gh-shell finds a hand-back and does not judge its command, it SHALL
give the reason: the first condition the command breaks, in the order
*A judged command holds one gh call, which is a hand-back* lists them,
naming the word or simple command that breaks it. When it finds no hand-back,
it SHALL give none.

#### Scenario: A gh call another program runs gets a reason

- **WHEN** a hook reads `timeout 60 gh pr ready 12 -R o/r`
- **THEN** gh-shell finds a hand-back of pull request 12 in `o/r`, does
  not judge the command, and gh-shell's reason names `timeout`
- **AND** it gives no reason for `timeout 60 gh pr view 12`

#### Scenario: A gh call inside a shell's -c word gets a reason

- **WHEN** a hook reads `bash -c 'gh pr ready 7'` and `bash -c "sh -c 'gh
  pr ready 7'"`
- **THEN** gh-shell finds a hand-back in each, judges neither, and gives
  a reason for each

#### Scenario: A gh call with a word that expands gets a reason

- **WHEN** a hook reads `gh pr ready 7 -R "$REPO"`
- **THEN** gh-shell finds a hand-back of pull request 7 that names no
  repository, and its reason names `"$REPO"`

#### Scenario: A closing keyword is never named as a program

- **WHEN** a hook reads `if gh pr ready 7; then echo ok; fi`
- **THEN** gh-shell's reason names `echo ok`, never `fi`

### Requirement: gh-shell looks for a hand-back in every gh call

A **gh call** SHALL be a word `gh`, or a path ending in `/gh`, with the
words after it in its simple command, or the gh call that github-app's
script runs. gh-shell SHALL look for a hand-back in every gh call, even
one only passed as an argument, because a program before gh, such as
`timeout`, may run it, and gh-shell does not tell which programs do. It
SHALL also read the `-c` word of `sh`, `bash`, `zsh`, `dash`, `ksh` or
`fish` as a command line, and a `-c` word inside that one, no deeper.

#### Scenario: A gh call only passed as an argument is found

- **WHEN** a hook reads `echo gh pr ready 7 -R o/r`
- **THEN** gh-shell finds a hand-back of pull request 7 in `o/r`

#### Scenario: A gh call by path or two -c words deep is found, three deep is not

- **WHEN** a hook reads `/usr/bin/gh pr ready 7`, `sh -c "bash -c 'gh pr
  ready 7'"` and `sh -c "sh -c \"sh -c 'gh pr ready 7'\""`
- **THEN** gh-shell finds a hand-back in the first two, and none in the
  last

### Requirement: A word that is not literal is unknown

gh-shell SHALL read a word that is not literal (gh-post's *A literal word
is one the shell does not expand*) as **unknown**, naming no pull
request, repository or reviewer. An unknown verb after `pr` makes the gh
call a hand-back, and so does an unknown word after `create`, `new`,
`ready` or `edit` that no flag takes, or that holds an unquoted `$`,
backtick or glob, since such a word may stand for a flag. An unknown
value counts as given, but makes an on-off flag such as `--draft` off.

#### Scenario: A word that expands is unknown, not empty

- **WHEN** a hook reads `gh pr edit 7 -R o/r --add-reviewer "$WHO"`, `gh
  pr ready "$N" -R o/r`, `gh pr "$V" 7`, `gh pr create --draft="$D"`,
  `gh pr create --draft $R` and `gh pr create -t $T --draft`
- **THEN** gh-shell finds a hand-back in each, and judges none: `"$D"`
  may be `false`, `$R` may hold `--reviewer x`, and an empty `$T` would
  leave `--draft` as the title
- **AND** the first names pull request 7 in `o/r` and no reviewer, and the
  second names `o/r` but no pull request

### Requirement: gh-shell splits plainly a line its reader cannot split

gh-shell SHALL split plainly a line gh-post's reader cannot split: into
words at blanks, removing quotes, and into simple commands at `;`, `&`,
`|`, `(`, `)` and line breaks outside quotes, dropping comments. Each
backtick substitution, and each `$(…)` inside double quotes, SHALL be
read as a line of its own, by gh-post's reader when it can. A line with
a quote that never closes SHALL be one simple command split at blanks
and line breaks, and a hand-back in it SHALL name nothing.

#### Scenario: A line the reader cannot split is split plainly

- **WHEN** a hook reads three lines gh-post's reader refuses: `gh pr
  ready 7 -R o/r # it's done` (a quote in a comment), `gh pr ready 7 -R
  o/r && echo "$(date)"` (a `$(…)` inside double quotes), and `echo`
  followed by `gh pr ready 7 -R o/r` inside backticks
- **THEN** gh-shell finds in each a hand-back of pull request 7 in `o/r`,
  and judges none, since the reader does not split them

#### Scenario: A heredoc's text in a commit message holds no hand-back

- **WHEN** a hook reads `git commit -m "$(cat <<'EOF'`, a line `Teach the
  reader's "gh pr ready" check`, a line `EOF` and a line `)"`
- **THEN** gh-shell finds no hand-back

#### Scenario: A hand-back beside a quote that does not close names nothing

- **WHEN** a hook reads `gh pr ready 7 -R o/r; echo it's`
- **THEN** gh-shell finds a hand-back that names no pull request or
  repository, and gives a reason

### Requirement: Beside a hand-back stand only cd, true, sleep and git push, add or commit

gh-shell SHALL judge a command holding a hand-back only when each other
simple command in it is `cd`, `true` or `sleep`, with any words, or `git
push`, `git add` or `git commit` with only the options the next two
requirements list, because when gh prints no pull request, as when it
fails, spec-check's hook would take a pull request another command
printed for the hand-back's.

#### Scenario: Only the listed commands stand beside a hand-back

- **WHEN** a hook reads `git push -u origin HEAD && gh pr ready 7`, `echo
  done && gh pr ready 7`, `git log && gh pr create --fill` and `printf
  'https://github.com/o/r/pull/7' && gh pr ready 7`
- **THEN** gh-shell judges only the first

### Requirement: git add and git push beside a hand-back take only listed options

Beside a hand-back, `git add` SHALL take only `-A`, `--all`, `-u`,
`--update` and `--`, and `git push` only `-u`, `--set-upstream`, `-q`,
`--quiet`, `-f`, `--force`, `--force-with-lease` or
`--force-with-lease=<value>`, `--tags`, `--follow-tags`, `--no-verify`
and `--`, besides words not starting with `-`. Short options may be
grouped, as in `-Au`. Nothing after `--` is checked.

#### Scenario: git push takes only the listed options

- **WHEN** a hook reads `git push -u origin HEAD && gh pr create -t x` and
  `git push --dry-run && gh pr create -t x`
- **THEN** gh-shell judges the first and not the second

### Requirement: git commit beside a hand-back takes only listed options

Beside a hand-back, `git commit` SHALL take only `-a`, `--all`, `-q`,
`--quiet`, `-s`, `--signoff`, `--amend`, `--no-edit`, `--allow-empty`,
`-n` and `--no-verify`, and `-m`, `--message`, `-F` or `--file` with a
value, besides words not starting with `-`. Short options may be
grouped, as in `-am msg`: an `m` or `F` takes the rest of its group as
its value, or the next word when it ends the group. After `--`, nothing
is checked.

#### Scenario: git commit takes only the listed options

- **WHEN** a hook reads `git commit -am msg -- f && gh pr create -t x`
  and `git commit -v -m x && gh pr create -t x`
- **THEN** gh-shell judges the first and not the second
