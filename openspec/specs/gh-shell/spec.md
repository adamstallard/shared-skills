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
server's name holds `github`, ignoring case.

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

### Requirement: gh-shell finds a hand-back only where gh is the command

gh-shell SHALL find a hand-back in a shell command only when its shell
reader splits the whole command (gh-post's *The reader splits a command
line into simple commands*), and at least one simple command in it is a
hand-back whose program is gh or github-app's script, found as *gh-shell
passes over leading assignments and keywords to find gh* says, and that
simple command holds no word that expands (*No word of a judged command
expands*). Other simple commands' words don't stop it.

#### Scenario: A gh call another program runs is not found

- **WHEN** a hook reads `timeout 60 gh pr ready 7 -R o/r`
- **THEN** gh-shell finds no hand-back in it

#### Scenario: A command the reader cannot split holds no hand-back

- **WHEN** a hook reads `gh pr ready 7 -R o/r # it's done`, whose comment
  holds a quote
- **THEN** gh-shell finds no hand-back in it

#### Scenario: A gh call with a word that expands holds no hand-back

- **WHEN** a hook reads `gh pr edit 7 -R o/r --add-reviewer "$WHO"`
- **THEN** gh-shell finds no hand-back in it, and gives no reason
  (*gh-shell gives the reason it does not judge a hand-back*), because
  even read with `"$WHO"` as empty text the call is no hand-back: its
  `--add-reviewer` is empty

### Requirement: gh-shell passes over leading assignments and keywords to find gh

To find a simple command's program, gh-shell SHALL pass over its leading
assignments and the keywords `if`, `then`, `elif`, `else`, `do`,
`while`, `until`, `!`, `{` and `time`, checking none of the keywords
against *No word of a judged command expands*. A closing `}` is not on
the list, so it is checked, and expands. This is gh-shell's own list:
gh-post's reader takes `time` as a program, so it reads `time gh pr
comment …` as a post another program sends.

#### Scenario: gh after a keyword is found

- **WHEN** a hook reads `time gh pr ready 7` and `{ gh pr ready 7 -R
  o/r; }`
- **THEN** gh-shell finds a hand-back in each, and judges the first but
  not the second, whose closing `}` expands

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
pull request's number in ASCII digits, or its URL, which holds the
number: `<repository URL>/pull/<number>`, with or without a page after
it, such as `/files`.
An MCP `update_pull_request` names it by its `pullNumber`, or else its
`pull_number`. Any other selector, such as a branch or `#7`, and no
selector, as in `gh pr create`, name none by number.

#### Scenario: A number or a URL names the pull request, a branch does not

- **WHEN** a hook reads `gh pr ready 12`, `gh pr ready
  https://github.com/o/r/pull/12/files`, `gh pr ready spec` and `gh pr
  ready '#12'`
- **THEN** the first two name pull request 12 by number, and the last two
  name none by number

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

gh-shell SHALL **judge** a shell command, so that a hook may take what it
printed as its hand-back's pull request, only when the command holds a
hand-back gh-shell finds, runs no other gh call, and meets *No word of a judged command expands*, *A judged command sets no
variable but GH_REPO* and the list of commands allowed beside its
hand-back. gh-shell SHALL judge every MCP hand-back.

#### Scenario: A second gh call leaves a command unjudged

- **WHEN** a hook reads `gh pr view 7 && gh pr ready 7`
- **THEN** gh-shell finds the `gh pr ready` hand-back and does not judge
  the command

### Requirement: No word of a judged command expands

gh-shell SHALL not judge a command holding a word the shell would expand:
one with `$` or a backtick outside single quotes, counted as expanding
even when escaped inside double quotes; or, outside quotes and unescaped, `{`, `}`, `*`, `?`, `[`,
a carriage return, `=` starting a word, or a `~` with no `/` right after
it, starting a word or after `=` or `:`. Only `~/`, as a body file under
the home folder uses, is allowed: whatever it expands to, it names only
a file.

#### Scenario: A body file under the home folder leaves a command judged

- **WHEN** an agent runs `gh pr create --title x --body-file ~/pr.md`
- **THEN** gh-shell judges the command

#### Scenario: An escaped dollar and a ~user path expand, an escaped glob does not

- **WHEN** a hook reads `gh pr create -t "costs \$5"`, `gh pr create
  --body-file ~root/pr.md` and `gh pr create -t costs\*5`
- **THEN** gh-shell judges only the last

### Requirement: A judged command sets no variable but GH_REPO

gh-shell SHALL not judge a command that assigns a variable, except
`GH_REPO=<value>`, with a value, right before the gh call. `GH_REPO`
before another command, an assignment with no command after it, and
`printf -v`, which assigns one, each leave the command unjudged. An
assignment naming github-app's script counts as no assignment.

#### Scenario: Only GH_REPO may be set, and only before gh

- **WHEN** a hook reads `FOO=1 gh pr ready 7`, `GH_REPO=o/r cd x && gh pr
  ready 7`, `X=1; gh pr ready 7`, `printf -v x y && gh pr ready 7` and
  `GH_REPO=o/r gh pr ready 7`
- **THEN** gh-shell judges only the last

### Requirement: Beside a hand-back named by number stand only git, cd, echo, printf, true and sleep

When a hand-back names its pull request by number, gh-shell SHALL judge
its command only when each other command in it is `git`, with any
subcommand, `cd`, `true`, `sleep`, `echo` or `printf`. An `echo` or
`printf` whose words hold `/pull/` followed by a digit, or `Pull request
<owner>/<repo>#` followed by a digit, leaves the command unjudged,
because the hook could take what it prints for gh's output. The check
reads the words as written, not what they print.

#### Scenario: An echo printing a pull request URL leaves the command unjudged

- **WHEN** an agent runs `echo https://github.com/o/r/pull/13 && gh pr
  ready 7`
- **THEN** gh-shell does not judge the command

#### Scenario: A printf that builds a URL from its arguments is judged

- **WHEN** an agent runs `printf "%s/pull/%s" https://github.com/o/r 13 &&
  gh pr ready 7`
- **THEN** gh-shell judges the command

### Requirement: Beside a hand-back that names none by number stand only cd, true, sleep and git push, add or commit

When a hand-back names no pull request by number, gh-shell SHALL judge
its command only when each other command in it is `cd`, `true`, `sleep`,
or `git push`, `git add` or `git commit` with only the options the next
two requirements list, because gh may print no pull request, and the hook
would take another command's printed pull request for the hand-back's.

#### Scenario: A hand-back with no pull request number allows only the short list beside it

- **WHEN** an agent runs `git log && gh pr create --fill`
- **THEN** gh-shell does not judge the command, and its reason says the
  list beside a hand-back that names no pull request by number was broken

### Requirement: git add and git push beside a hand-back that names none take only listed options

Beside a hand-back that names no pull request by number, `git add` SHALL
take only `-A`, `--all`, `-u`, `--update` and
`--`, and `git push` only `-u`, `--set-upstream`, `-q`, `--quiet`, `-f`,
`--force`, `--force-with-lease` or `--force-with-lease=<value>`, `--tags`,
`--follow-tags`, `--no-verify` and `--`, besides words not starting with
`-`. Short options may be grouped, as in `-Au`. Nothing after `--` is
checked.

#### Scenario: git push takes only the listed options

- **WHEN** a hook reads `git push -u origin HEAD && gh pr create -t x` and
  `git push --dry-run && gh pr create -t x`
- **THEN** gh-shell judges the first and not the second

### Requirement: git commit beside a hand-back that names none takes only listed options

Beside a hand-back that names no pull request by number, `git commit`
SHALL take only `-a`, `--all`, `-q`, `--quiet`, `-s`,
`--signoff`, `--amend`, `--no-edit`, `--allow-empty`, `-n` and
`--no-verify`, and `-m`, `--message`, `-F` or `--file` with a value,
besides words not starting with `-`. Short options may be grouped, as in
`-am msg`: an `m` or `F` takes the rest of its group as its value, or the
next word when it ends the group. A `--` leaves the command unjudged.

#### Scenario: git commit takes only the listed options

- **WHEN** a hook reads `git commit -am msg && gh pr create -t x`, `git
  commit -v -m x && gh pr create -t x` and `git commit -- f && gh pr
  create -t x`
- **THEN** gh-shell judges only the first

### Requirement: gh-shell gives the reason it does not judge a hand-back

When gh-shell does not judge a command holding a hand-back, it SHALL give
a judging condition the command breaks, and whether that was the list
beside a hand-back that names none. It SHALL also give one for a
hand-back it does not find: inside another program's words, or a shell's
`-c` word, up to two deep; in a gh call whose expanding
words, read as empty text, leave a hand-back; or in a command its reader
cannot split, whose words split plainly hold one. Otherwise it SHALL give none.

#### Scenario: A gh call another program runs gets a reason

- **WHEN** a hook reads `timeout 60 gh pr ready 12`
- **THEN** gh-shell finds no hand-back, and its reason names `timeout`
- **AND** it gives no reason for `timeout 60 gh pr view 12`

#### Scenario: A gh call inside a shell's -c word gets a reason

- **WHEN** a hook reads `bash -c 'gh pr ready 7'` and `bash -c "sh -c 'gh
  pr ready 7'"`
- **THEN** gh-shell finds no hand-back in either, and gives a reason for
  each

#### Scenario: A gh call with a word that expands gets a reason

- **WHEN** a hook reads `gh pr ready 7 -R "$REPO"`
- **THEN** gh-shell finds no hand-back, and its reason names `"$REPO"`,
  since read with `"$REPO"` as empty text the call is still a `gh pr
  ready` hand-back
