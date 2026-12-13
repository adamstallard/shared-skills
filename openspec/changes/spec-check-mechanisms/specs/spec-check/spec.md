## ADDED Requirements

### Requirement: The consistency read of a change ends with mechanism findings

A change's consistency read SHALL end by grouping its findings by
mechanism: requirements, under any titles, serving one purpose, as the
consistency reader judges. For each mechanism behind 3 or more findings,
except a kept one with no new kind of finding (see below), it SHALL
report a mechanism finding, numbered from 1 on its own, giving the mechanism's requirements, the
findings it explains, the cause they share, a simpler structure without
that cause, and what that structure gives up.

#### Scenario: Three findings on one mechanism get a mechanism finding

- **WHEN** a read finds three problems in requirements with different
  titles that all serve one retry policy
- **THEN** the read ends with a mechanism finding naming those
  requirements and the three findings, with their cause and a simpler
  structure and what it gives up
- **AND** a mechanism behind two findings gets no mechanism finding

### Requirement: sign checks the form of each mechanism finding

`sign`, which prints a commit's `Spec-check:` value, SHALL take the
report of each change due a read, as `--report <change>=<file>`, when run
with `--read subagent` or `--read self`. When a due change has no report,
it SHALL sign nothing, name the change and exit 3. It SHALL refuse, exiting 1, a mechanism finding
that lacks a part, names fewer than 3 findings, or names a finding its
report does not hold, and SHALL NOT judge the grouping.

#### Scenario: A mechanism finding that breaks the form is refused

- **WHEN** a report's mechanism finding names findings 2, 5 and 9, and the
  report holds findings 1 to 8
- **THEN** sign signs nothing, names that mechanism finding and finding 9,
  and exits 1
- **AND** sign refuses the same way a mechanism finding with no cause, or
  one naming two findings

#### Scenario: A read signed without its report is refused

- **WHEN** `sign --read subagent` runs while the change `cache` is due a
  read, with no `--report`
- **THEN** sign signs nothing, names `cache`, and exits 3

### Requirement: A mechanism finding stays open until its structure changes or a person keeps the mechanism

`sign` SHALL count each mechanism finding in a report as open, added to
`--open` and shown as in `3 amended, 3 open (2 mechanisms)`. Amending its
findings SHALL NOT close it. It closes when a later read no longer
reports it, as after the structure changes, or when the author passes
`--kept-mechanism <change>:<number>=<link>`, with the mechanism finding's
own number, only in the round in which a person chose to keep the
mechanism.

#### Scenario: Amending a mechanism's findings leaves it open

- **WHEN** the author amends each finding a report's one mechanism finding
  explains, leaves the mechanism in place, and signs with `--amended 3
  --open 0`
- **THEN** the value ends `3 amended, 1 open (1 mechanism)`

#### Scenario: A mechanism a person kept is not counted open

- **WHEN** a person, asked through the inquisitor, chose to keep the
  mechanism of the first mechanism finding in the report for `cache`, and
  sign runs with `--read subagent --report cache=r.md --kept-mechanism
  cache:1=<link to the answer> --open 0`
- **THEN** the value ends `0 open, 1 mechanism kept`

### Requirement: sign keeps a mechanism only with a link to its recorded answer

`sign` SHALL refuse, exiting 1 and naming the mechanism finding, a
`--kept-mechanism` with no `<link>`, or whose link names no answer file
on the repository's `questions` branch, where the inquisitor records
answers. It SHALL also refuse when GitHub's API cannot say whether the
file exists.

#### Scenario: A keep without a recorded answer is refused

- **WHEN** sign runs with `--kept-mechanism cache:1`, or with a link to an
  answer file that does not exist
- **THEN** sign signs nothing, names mechanism finding 1 of `cache`, and
  exits 1

### Requirement: A kept mechanism is recorded in its capabilities' decision records

When a person keeps a mechanism, the author SHALL add, in that round's
commit, a Rejected entry for the simpler structure to the decision record
of each capability holding one of its requirements. The entry SHALL name
the mechanism, its requirements and the kinds of finding it draws, give
a reason a later reader can check for keeping it, and link the
inquisitor's records of the question, which states the mechanism
finding, and of its answer.

#### Scenario: A kept mechanism is recorded

- **WHEN** a person, asked through the inquisitor, chose to keep the
  mechanism of the first mechanism finding in the report for `cache`
- **THEN** the round's commit adds a Rejected entry for its simpler
  structure to the record of each capability holding one of its
  requirements, linking the recorded question and answer

### Requirement: A kept mechanism is reported again only for a new kind of finding

A read SHALL report a mechanism that a decision record's entry says a
person kept only when, of its 3 or more findings, at least one is of a
kind the entry does not name, as the consistency reader judges, and that mechanism finding SHALL say what is new.

#### Scenario: A kept mechanism is reported again only for what is new

- **WHEN** the entry for a kept retry policy names findings on its retry
  limits, and a read finds three problems with those limits
- **THEN** the read reports no mechanism finding for the retry policy
- **AND** when a read finds two problems with the limits and one with how
  retries back off, it reports a mechanism finding naming the backoff as
  new

### Requirement: The consistency read runs once per review round

A review round SHALL be the agent's work between two hand-backs to a
person: a call listed below, or telling a person the work is ready. A
push SHALL NOT end one. The agent SHALL sign each commit inside a round with `sign
--read deferred`, and the round's last commit, the one it hands back,
with `sign --read subagent`, or `--read self` when the agent's host
cannot start a subagent. That `sign` names each due change, even when the
commit changes none of them.

#### Scenario: A pushed commit inside a round needs no read

- **WHEN** the agent edits the change `cache`, signs with `sign --read
  deferred`, commits and pushes
- **THEN** the value ends `read deferred to the round's end`, and sign
  gives no warning about the push

#### Scenario: The read lands on a code-only commit

- **WHEN** `cache` is due and the round's last commit changes only code
- **THEN** `sign --read subagent --report cache=r.md --amended 2 --open
  0` signs it, ending `read by a fresh subagent: cache; 2 amended, 0
  open`

### Requirement: A change is due when it differs from its last read

`sign` SHALL find a change due when the branch adds or edits the change,
or the decision record of a capability it touches, and one of those
files differs from its content at the change's last read: the newest of
the branch's last 1,000 commits whose `Spec-check:` value names the
change and was signed for that commit's own tree. A change with no last
read SHALL be due.

#### Scenario: An edit after the read makes the change due

- **WHEN** the commit that records a read of `cache` also holds the edits
  the read led to, and a later commit edits `cache` again
- **THEN** `cache` is not due after the first commit, and is due after the
  second

#### Scenario: A copied value records no read

- **WHEN** a commit carries a `Spec-check:` value naming `cache` that was
  signed for another commit's tree
- **THEN** that commit is not a last read of `cache`

#### Scenario: A change the branch does not touch is not due

- **WHEN** a commit on the base branch edits the open change `cache`, and
  this branch neither adds nor edits it
- **THEN** `cache` is not due on this branch

### Requirement: An older value with no names counts as a read of what its commit touched

A `Spec-check:` value of the older form `read by ...`, which names no
change, SHALL count as a read of every change its commit touched.

#### Scenario: An older value counts for the changes its commit touched

- **WHEN** the newest commit touching `cache` carries `read by a fresh
  subagent; 1 amended, 0 open`, and nothing has edited `cache` since
- **THEN** `cache` is not due

### Requirement: A record the branch edits is due on its own when no open change touches its capability

A decision record the branch edits, for a capability no open change
touches, SHALL be due the same way, named by its path. On the base branch
itself, every open change SHALL count as the branch's own, and no record
SHALL be due on its own, because there, with no merge base, every record
would count as edited.

#### Scenario: A record due on its own is named by its path

- **WHEN** a branch edits `openspec/specs/cache/decisions.md` and no open
  change touches `cache`
- **THEN** `sign --read subagent` names
  `openspec/specs/cache/decisions.md` as due

#### Scenario: On the base branch, every open change is the branch's own

- **WHEN** `sign --read subagent` runs on the base branch, where `cache`
  is open and has changed since its last read
- **THEN** it names `cache` as due, and names no record

### Requirement: A read with nothing to commit lands on an empty commit

With nothing staged and a change due, `sign --read subagent` SHALL sign,
and the shared commit script,
`.agents/lib/commit-trailer/commit-with-trailers.sh`, SHALL commit the
value on an empty commit with `--allow-empty`. With nothing due, `sign`,
whatever its `--read`, SHALL sign only a commit staging files under
`openspec/`, ending `no read due`; for a commit staging nothing there, it
SHALL sign nothing, print `nothing waits for its consistency read` on
stderr and exit 1.

#### Scenario: A read that amends nothing is still recorded

- **WHEN** every edit of the round is pushed, `cache` is due, and its read
  amends nothing
- **THEN** `sign --read subagent --report cache=r.md` with nothing staged
  signs, and the commit script commits the value with `--allow-empty`

#### Scenario: Nothing to sign is a refusal

- **WHEN** `sign --read subagent` runs with nothing staged and nothing due
- **THEN** it prints `nothing waits for its consistency read` on stderr
  and exits 1

### Requirement: A hand-back is a call that puts a pull request before a reviewer

spec-check's hook and workflow SHALL treat these as hand-backs: `gh pr create` or
`gh pr new`, unless `--dry-run` or a draft with no `--reviewer`; `gh pr
ready`, unless `--undo`; `gh pr edit --add-reviewer`; the GitHub MCP
server's `create_pull_request`, unless a draft with no reviewers; and its
`update_pull_request` with `draft: false` or with `reviewers`.

#### Scenario: A draft is a hand-back only when it requests a review

- **WHEN** an agent runs `gh pr create --draft`, then later `gh pr create
  --draft --reviewer octocat` on another branch
- **THEN** the first is not a hand-back and the second is

### Requirement: spec-check's workflow takes back a hand-back with an unread change

On a pull request's `opened`, `reopened`, `ready_for_review` and
`review_requested` events, spec-check's workflow SHALL fail the
`spec-check` check while a change is due at the pull request's head, make
the pull request a draft and remove the review request. On `synchronize`
it SHALL only fail the check. On a fork's pull request, whose token is
read-only, it SHALL only fail the check.

#### Scenario: A ready pull request with an unread change becomes a draft

- **WHEN** a pull request is marked ready while `cache` is due at its head
- **THEN** the check fails and the pull request is a draft again

#### Scenario: A push with an unread change only fails the check

- **WHEN** a commit that defers the read of `cache` is pushed to a ready
  pull request
- **THEN** the check fails and the pull request stays ready

### Requirement: The session hook blocks a hand-back that names a pull request with an unread change

Before the call, the hook SHALL block a hand-back that names its pull
request (by URL, by `-R` or `GH_REPO` with a number or branch, or by the
MCP's owner, repository and number) while a change is due at that pull
request's head on GitHub, whatever is checked out locally.

#### Scenario: A named hand-back is judged on GitHub

- **WHEN** an agent runs `cd elsewhere && gh pr ready 12 -R o/r` while
  `cache` is due at pull request 12's head
- **THEN** the hook blocks the call

### Requirement: After the call, the hook takes back a hand-back on its allowlist

After the call, even a failed one, the hook SHALL take back a hand-back
whose pull request has a change due at its head: make it a draft again
and remove the reviewers the call requested. It SHALL do so only for one
GitHub MCP call, or for a shell command holding exactly one gh call, a
hand-back, with no variable assigned but `GH_REPO` and no word holding
`$`, a backtick, a glob (`*`, `?` or `[`), a brace, or a `~` that
begins a word or follows `=` or `:` and is not followed by `/`.

#### Scenario: A created pull request with an unread change is taken back

- **WHEN** `git push && gh pr create --fill` prints a new pull request
  while `cache` is due at its head
- **THEN** the hook makes it a draft, removes the reviewers the call
  requested, and tells the agent to read, sign, push and hand back again

### Requirement: Only listed commands may stand beside the hand-back

Every other command beside the gh call SHALL start with `git`, `cd`,
`echo`, `printf`, `true` or `sleep`. Beside a hand-back that names no
pull request by number or URL, such as `gh pr create`, only `git push`,
`git add` and `git commit` with no option that prints a diff or runs a
command, `cd`, `true` and `sleep` SHALL stand, because a pull request
another command printed would be taken for the hand-back's.

#### Scenario: A hand-back that names nothing gets the narrower list

- **WHEN** an agent runs `git log && gh pr create --fill`
- **THEN** the hook takes nothing back, and its note names the narrower
  list

### Requirement: The hook takes back only the pull request the hand-back printed

The hook SHALL read as a pull request only a line that is a URL alone,
gh's `Pull request owner/repo#N is` line, or an MCP result's `html_url`.
It SHALL take back a pull request only when it is the only one printed
and, for a hand-back that names one, the one named. It SHALL take back
nothing for a command whose `echo` or `printf` holds such a URL or line,
or that uses `printf -v`, and never the pull request gh names as already
existing.

#### Scenario: An existing pull request is not taken back

- **WHEN** `gh pr create` fails, printing that a pull request already
  exists for the branch, with its URL
- **THEN** the hook takes nothing back

#### Scenario: Another pull request printed beside a named one is not judged

- **WHEN** `gh pr ready 12` prints the URL of pull request 13
- **THEN** the hook takes nothing back

#### Scenario: A printed URL is not taken for the hand-back's

- **WHEN** an agent runs `echo https://github.com/o/r/pull/12 && gh pr
  ready 12`
- **THEN** the hook takes nothing back

### Requirement: A hand-back off the allowlist gets a note, never a block

For a command that holds a hand-back but is off the allowlist, the hook
SHALL block nothing and undo nothing, and SHALL tell the agent why it did
not judge it (the program off the list, the word that expands, the
variable assigned, or the second gh call) and how to run it plainly. A
command holding no hand-back SHALL get no note.

#### Scenario: A wrapped hand-back gets a note

- **WHEN** an agent runs `timeout 60 gh pr ready 12`
- **THEN** the call goes through, and the note names `timeout` and says
  to run `gh pr ...` alone

#### Scenario: An ordinary command gets no note

- **WHEN** an agent runs `timeout 60 gh pr view 12`
- **THEN** the hook adds nothing

### Requirement: spec-check and prose read hand-backs with one shared reader

spec-check's hook and prose's hooks SHALL tell what is a hand-back, and
which pull request it names, through the one reader in
`.agents/lib/gh-shell/`, so the two skills never disagree about a
command.

#### Scenario: Both skills read a hand-back alike

- **WHEN** spec-check's hook and prose's hook each read `gh pr ready 12
  -R o/r`
- **THEN** both find a hand-back of pull request 12 in `o/r`
