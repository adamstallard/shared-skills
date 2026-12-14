## ADDED Requirements

### Requirement: gh-shell finds a hand-back in every gh call

A **gh call** SHALL be a word `gh`, or a path ending in `/gh`, with the
words after it in its simple command, or the gh call that github-app's
script runs. gh-shell SHALL find a hand-back in every gh call, whatever
stands before it, even one only passed as an argument, because the hook
blocks it only while its pull request has an unread change, which would
block its real hand-back too. It SHALL also read a shell's `-c` word as
a command line, and a `-c` word inside that one, but no deeper.

#### Scenario: A gh call another program runs is found

- **WHEN** a hook reads `timeout 60 gh pr ready 7 -R o/r`
- **THEN** gh-shell finds a hand-back of pull request 7 in `o/r`

#### Scenario: A gh call only passed as an argument is found

- **WHEN** a hook reads `echo gh pr ready 7 -R o/r`
- **THEN** gh-shell finds a hand-back of pull request 7 in `o/r`

#### Scenario: A gh call inside a shell's -c word is found

- **WHEN** a hook reads `bash -c "sh -c 'gh pr ready 7 -R o/r'"`
- **THEN** gh-shell finds a hand-back of pull request 7 in `o/r`

### Requirement: A word that is not literal is unknown

gh-shell SHALL read a word that is not literal (gh-post's *A literal word
is one the shell does not expand*) as **unknown**: it matches no `pr`,
verb or flag name, and names no pull request, repository or reviewer. A
flag whose value is unknown still counts as given, with a value that is
not empty.

#### Scenario: A word that expands is unknown, not empty

- **WHEN** a hook reads `gh pr edit 7 -R o/r --add-reviewer "$WHO"`, `gh
  pr ready "$N" -R o/r` and `gh pr "$V" 7`
- **THEN** gh-shell finds a hand-back in the first two, and none in the
  third
- **AND** the first names pull request 7 in `o/r` and no reviewer, and the
  second names no pull request

### Requirement: gh-shell splits plainly a line its reader cannot split

When the reader gh-shell shares with gh-post cannot split a line
(*The reader splits a command line into simple commands*), gh-shell
SHALL split it plainly: into words at blanks, removing quotes, and into
simple commands at `;`, `&`, `|`, `(`, `)` and line breaks outside
quotes, dropping comments.
Where a quote does not close, it SHALL split at blanks and line breaks
only, and a hand-back found there SHALL name no pull request or
repository, since an open quote may have moved any word's bounds.

#### Scenario: A line the reader cannot split is split plainly

- **WHEN** a hook reads `gh pr ready 7 -R o/r # it's done`, whose comment
  holds a quote, and `gh pr ready 7 -R o/r && echo "$(date)"`, whose
  `$(…)` sits inside double quotes
- **THEN** gh-shell finds in each a hand-back of pull request 7 in `o/r`

#### Scenario: A hand-back beside a quote that does not close names nothing

- **WHEN** a hook reads `gh pr ready 7 -R o/r; echo it's`
- **THEN** gh-shell finds a hand-back that names no pull request or
  repository, and gives a reason

### Requirement: Beside a hand-back stand only cd, true, sleep and git push, add or commit

gh-shell SHALL judge a command holding a hand-back only when each other
simple command in it is `cd`, `true`, `sleep`, or `git push`, `git add`
or `git commit` with only the options the next two requirements list,
because gh may print no pull request, as when it fails. spec-check's
hook would then take a pull request another command printed for the
hand-back's, even one with the hand-back's number, which may be another
repository's.

#### Scenario: Only the short list stands beside a hand-back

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

## MODIFIED Requirements

### Requirement: gh-shell passes over leading assignments and keywords to find gh

To find a simple command's program, gh-shell SHALL pass over its leading
assignments and the keywords `if`, `then`, `elif`, `else`, `do`,
`while`, `until`, `!`, `{` and `time`; no judging condition checks
those keywords. A closing `fi`, `done` or `}` alone is no command, as
gh-post's scenario *A command line splits into simple commands* says.

#### Scenario: gh after a keyword is found

- **WHEN** a hook reads `time gh pr ready 7`, `{ gh pr ready 7 -R o/r; }`
  and `if gh pr ready 7; then true; fi`
- **THEN** gh-shell finds a hand-back in each, and judges each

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

### Requirement: A judged command holds one gh call, which is a hand-back

gh-shell SHALL **judge** a shell command only when all of these hold:
its reader splits it whole; every word is literal (gh-post's *A literal
word is one the shell does not expand*), except github-app's script's
own words; it holds one gh call, a hand-back, which is its simple
command's program or is run by the script;
it meets *A judged command sets no variable but GH_REPO*; and each other
simple command is on the list beside a hand-back. It SHALL judge every
MCP hand-back.

#### Scenario: A second gh call leaves a command unjudged

- **WHEN** a hook reads `gh pr view 7 && gh pr ready 7`
- **THEN** gh-shell finds the `gh pr ready` hand-back and does not judge
  the command

#### Scenario: A word that is not literal leaves a command unjudged

- **WHEN** a hook reads `cd ~/x && gh pr ready 7`, `gh pr create -t
  costs\*5`, whose backslash gh-post counts as not literal, and `gh pr
  create -t 'costs $5'`
- **THEN** gh-shell judges only the last

### Requirement: A judged command sets no variable but GH_REPO

gh-shell SHALL not judge a command that assigns a variable, except
`GH_REPO=<value>`, with a value, right before the gh call. `GH_REPO`
before another command, and an assignment with no command after it,
each leave the command unjudged. An assignment of github-app's script's
path, as in `G=/s/github_app.py`, counts as no assignment.

#### Scenario: Only GH_REPO may be set, and only before gh

- **WHEN** a hook reads `FOO=1 gh pr ready 7`, `GH_REPO=o/r cd x && gh pr
  ready 7`, `X=1; gh pr ready 7` and `GH_REPO=o/r gh pr ready 7`
- **THEN** gh-shell judges only the last

### Requirement: gh-shell gives the reason it does not judge a hand-back

When gh-shell finds a hand-back and does not judge its command, it SHALL
give the reason: the first condition, in the order *A judged command
holds one gh call, which is a hand-back* lists them, that the command
breaks, naming the word or simple command that breaks it. When it finds no hand-back,
it SHALL give none.

#### Scenario: A gh call another program runs gets a reason

- **WHEN** a hook reads `timeout 60 gh pr ready 12`
- **THEN** gh-shell finds a hand-back of pull request 12, does not judge
  the command, and its reason names `timeout`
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

## REMOVED Requirements

### Requirement: gh-shell finds a hand-back only where gh is the command

**Reason**: gh-shell finds a hand-back in every gh call.

**Migration**: Cite *gh-shell finds a hand-back in every gh call*.

### Requirement: No word of a judged command expands

**Reason**: A judged command's words are literal as gh-post defines a
literal word.

**Migration**: Cite *A judged command holds one gh call, which is a
hand-back*.

### Requirement: Beside a hand-back named by number stand only git, cd, echo, printf, true and sleep

**Reason**: One list stands beside every hand-back.

**Migration**: Cite *Beside a hand-back stand only cd, true, sleep and git
push, add or commit*.

### Requirement: Beside a hand-back that names none by number stand only cd, true, sleep and git push, add or commit

**Reason**: Its list stands beside every hand-back.

**Migration**: Cite *Beside a hand-back stand only cd, true, sleep and git
push, add or commit*.

### Requirement: git add and git push beside a hand-back that names none take only listed options

**Reason**: Its options hold beside every hand-back.

**Migration**: Cite *git add and git push beside a hand-back take only
listed options*.

### Requirement: git commit beside a hand-back that names none takes only listed options

**Reason**: Its options hold beside every hand-back.

**Migration**: Cite *git commit beside a hand-back takes only listed
options*.
