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
report of each change due a read as `--report <change>=<file>` with
`--read subagent` or `--read self`, but none for a record due on its own,
whose read has no mechanism findings. Lacking a change's report, it
SHALL sign nothing, name the change and exit 3. It SHALL refuse, exiting
1, a mechanism finding that lacks a part, names fewer than 3 findings, or
names a finding its report does not hold, and SHALL NOT judge the
grouping.

#### Scenario: A mechanism finding that breaks the form is refused

- **WHEN** a report's mechanism finding names findings 2, 5 and 9, and the
  report holds findings 1 to 8
- **THEN** sign signs nothing, names that mechanism finding and finding 9,
  and exits 1
- **AND** sign refuses the same way a mechanism finding with no cause, or
  one naming two findings

#### Scenario: A read signed without its report is refused

- **WHEN** `sign --read subagent`, or `sign --read self`, runs while the
  change `cache` is due a read, with no `--report`
- **THEN** sign signs nothing, names `cache`, and exits 3

#### Scenario: A record read on its own needs no report

- **WHEN** `sign --read subagent` runs with no `--report` while only
  `openspec/specs/cache/decisions.md` is due
- **THEN** it signs, naming that record

### Requirement: sign refuses a report line outside the layout and says how to fix it

`sign` SHALL sign nothing and exit 1 when a report strays from
consistency-read.md's layout: a line in no finding, mechanism finding or
nothing-found line; a mechanism finding's heading or labelled part in
another form; or its `Findings:` part holding more than finding numbers.
For each such line it SHALL name the report's file and the line's
number, quote the line, say how to fix it, and show the whole layout.
The agent running `sign` fixes these lines, since doing so changes no
finding.

#### Scenario: sign refuses a bolded part label and says how to write the part

- **WHEN** a report's mechanism finding writes its `Cause:` part as
  `**Cause:** each kind of record has its own retry rule`
- **THEN** sign signs nothing, exits 1, names the report's file and that
  line's number, quotes the line, says to write each part as `<Label>:
  <text>`, and shows the whole layout

### Requirement: A mechanism finding stays open until a read no longer reports it

`sign` SHALL count each mechanism finding in a report as open, adding
them to the author's `--open`, the open questions in design.md, since
both still wait on a decision: `--open 1` with two
mechanism findings ends `3 open (2 mechanisms)`. Fixing its findings
SHALL NOT close a mechanism finding. Only a later read that no longer
reports it closes it: after the author restructures its requirements, or
after a person keeps it and a Constraint entry with evidence (below)
makes later reads skip it.

#### Scenario: Amending a mechanism's findings leaves it open

- **WHEN** the author amends each finding a report's one mechanism finding
  explains, leaves the mechanism in place, and signs with `--amended 3
  --open 0`
- **THEN** the value ends `3 amended, 1 open (1 mechanism)`
- **AND** when a later read reports nothing open, the value of that
  read's commit ends `0 open`

### Requirement: A value with no read of its own carries the last reads' open counts

A value with no read of its own, `read deferred to the round's end` or
`no read due`, SHALL carry the open count, mechanisms included, of the
last read of each change the branch touches, added together, counting a
read that names several of them once; a change with no last read, or a
total of 0, SHALL add nothing to the value. So an open mechanism stays
visible until a read no longer reports it.

#### Scenario: A read naming two changes adds its open count once

- **WHEN** the branch edits `cache` and `other`, one read of both was
  signed `cache, other; 0 amended, 1 open (1 mechanism)`, and the next
  commit edits `cache`, signed with `sign --read deferred`
- **THEN** that commit's value ends `read deferred to the round's end; 1
  open (1 mechanism)`

#### Scenario: A last read with nothing open adds no count

- **WHEN** the last read of `cache` signed `0 amended, 0 open`, and the
  next commit edits `cache`, signed with `sign --read deferred`
- **THEN** that commit's value ends `read deferred to the round's end`

#### Scenario: A later commit still shows the open mechanism

- **WHEN** the round's read of `cache` signed `3 amended, 1 open (1
  mechanism)`, and the next round's first commit edits `cache`, signed
  with `sign --read deferred`
- **THEN** that commit's value ends `read deferred to the round's end; 1
  open (1 mechanism)`

### Requirement: Only a person keeps a mechanism

The agent running spec-check SHALL NOT decide on its own that a
mechanism stays. It SHALL ask a person whether to keep it, through the
inquisitor (the skill that asks a person and records the answer), naming
spec-check in the question's `requires` field, which leaves the decision
to a person.

#### Scenario: The agent asks a person before keeping a mechanism

- **WHEN** a read reports the retry policy mechanism of the change
  `cache`, and the agent would leave it in place
- **THEN** the agent asks a person through the inquisitor, naming
  spec-check in `requires`, and writes no Constraint entry unless the
  person keeps it

### Requirement: A kept mechanism is recorded in its capabilities' decision records

When a person keeps a mechanism and evidence supports the reason (see
below), the agent SHALL add a Constraint entry, a record entry for a rule
no test checks, in spec-check's SKILL.md form, to the decision record
of each capability whose spec or delta spec holds one of the mechanism's
requirements.
Its title SHALL name the mechanism, its requirements and the kinds of
finding it draws; its *Because* SHALL say why it stays; its *Holds
while* SHALL be `no read finds a new kind of finding in it`.

#### Scenario: A kept mechanism is recorded

- **WHEN** a person, asked through the inquisitor (the skill that asks a
  person and records the answer), keeps the retry policy mechanism of
  the change `cache`, and a measurement supports the reason for keeping
  it
- **THEN** the agent adds a Constraint entry naming the retry policy and
  its requirements to the record of each capability holding one of them,
  linking the measurement

### Requirement: A kept mechanism's entry needs evidence beyond the person's answer

The entry's *Evidence* SHALL be a failure (a linked incident or bug), a
measurement or an outside fact
supporting *Because*, not the person's answer alone; without it, no
entry SHALL be written.

#### Scenario: A keep with only the person's answer is not recorded

- **WHEN** a person keeps the retry policy mechanism, and nothing but
  their answer supports the reason
- **THEN** the agent adds no entry and tells the person why, and the next
  read reports the retry policy again

### Requirement: A kept mechanism is reported again only for a new kind of finding

A read SHALL NOT report a mechanism kept by a decision record's
Constraint entry (an entry whose *Holds while* is `no read finds a new
kind of finding in it`), unless at least one of its 3 or more findings
is of a kind the entry does not name, as the consistency reader judges
by what the findings are about. Then it SHALL report it, saying what is
new.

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
push SHALL NOT end one. The agent SHALL sign with `sign --read deferred`
each commit of a round but the last that stages files under `openspec/`,
and the last, the one it hands back, with `sign --read subagent` (or
`--read self` when its host cannot start a subagent), which names each
due change even when the commit changes none of them.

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

With nothing staged and a change due, `sign --read subagent`, given each
due change's report, SHALL sign, and the shared commit script
(`.agents/lib/commit-trailer/`) SHALL commit the value with
`--allow-empty`. With nothing due, `sign` SHALL sign a commit
staging files under `openspec/` with `no read due`. It SHALL sign a commit
staging nothing there only to record a read, with `--read subagent` or
`self` while a change or record is due, and otherwise SHALL say so on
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

spec-check's session hook, which sees the agent's tool calls, SHALL treat
these calls as hand-backs: `gh pr create` or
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
it SHALL only fail the check. On a fork's pull request, where the
workflow's token is read-only, it SHALL only fail the check, with a
warning annotation that the hand-back could not be taken back.

#### Scenario: A fork's pull request only fails the check

- **WHEN** a fork's pull request is marked ready while `cache` is due at
  its head, and the workflow's token cannot change it
- **THEN** the check fails, with a warning that the hand-back could not be
  taken back

#### Scenario: A ready pull request with an unread change becomes a draft

- **WHEN** a pull request is marked ready while `cache` is due at its head
- **THEN** the check fails and the pull request is a draft again

#### Scenario: A push with an unread change only fails the check

- **WHEN** a commit that defers the read of `cache` is pushed to a ready
  pull request
- **THEN** the check fails and the pull request stays ready

### Requirement: The shared reader tells how a hand-back names its pull request

spec-check's and prose's hooks SHALL find hand-backs through one shared
module, `.agents/lib/gh-shell/`, so they never disagree about a command.
It SHALL count a hand-back as naming its pull request by number when it
gives the number or URL, as `gh pr ready 12` does, and with its
repository when it gives the URL, a number or a branch with `-R` or
`GH_REPO`, or the MCP's owner, repository and number. A branch alone, or
nothing, as in `gh pr create`, names none by number.

#### Scenario: Both skills read a hand-back alike

- **WHEN** spec-check and prose each read `gh pr ready 12 -R o/r`, each
  through its own hook
- **THEN** both find a hand-back of pull request 12 in `o/r`

### Requirement: A judged command holds one hand-back and only the commands listed here beside it

A judged command SHALL be an MCP hand-back or a shell command whose one
gh call is the hand-back, setting no variable except `GH_REPO`, with no
word gh-shell's `expands` flags except `~/` paths. Beside a hand-back
naming its pull request by number stand only `git`, `cd`, `true`,
`sleep`, and `echo` or `printf` holding no pull request URL or `Pull
request o/r#n`; beside one naming none by number, only `cd`, `true`,
`sleep`, and `git push`, `add` or `commit` with only options
`GIT_OPTIONS` lists.

#### Scenario: An echo printing a pull request URL stops the take-back

- **WHEN** an agent runs `echo https://github.com/o/r/pull/13 && gh pr
  ready 7`, while `cache` is due at pull request 7's head
- **THEN** the hook leaves pull request 7 as it is

#### Scenario: A hand-back that names nothing gets the narrower list

- **WHEN** an agent runs `git log && gh pr create --fill`
- **THEN** the hook takes nothing back, and the note it gives the agent
  lists the commands allowed beside a hand-back naming no pull request by
  number

#### Scenario: A hand-back with a body file under the home folder is made a draft

- **WHEN** an agent runs `gh pr create --title x --body-file ~/pr.md`,
  while `cache` is due at the head of the pull request it creates
- **THEN** the hook makes that pull request a draft

### Requirement: The hook sees through github-app's script

The hook SHALL read a command run through github-app's script, which
runs a command as a GitHub App, as the command it wraps.

#### Scenario: A hand-back run as a GitHub App is judged

- **WHEN** an agent runs `python3 github_app.py gh pr ready 7` while a
  change is due at pull request 7's head
- **THEN** the hook makes pull request 7 a draft again

### Requirement: The session hook blocks a hand-back that names a pull request with an unread change

Before the call, the hook SHALL block a hand-back that names its pull
request with its repository, in any command, judged or not, while a
change is due (see *A change is due when it differs from its last read*)
at that pull request's head on GitHub, whatever is checked out locally.

#### Scenario: A named hand-back is judged on GitHub

- **WHEN** an agent runs `cd elsewhere && gh pr ready 12 -R o/r` while
  `cache` is due at pull request 12's head
- **THEN** the hook blocks the call

### Requirement: After a judged command, the hook takes back a hand-back with an unread change

After a judged command, even a failed one, the hook SHALL take back its
hand-back when the pull request the command printed has a change due at
its head: make that pull request a draft, remove the reviewers the call
requested, and tell the agent to read, sign, push and hand back again.
When the command printed no pull request, it SHALL take nothing back.

#### Scenario: A hand-back whose command fails is still made a draft

- **WHEN** `git push && gh pr create` exits non-zero after printing the
  new pull request's URL, while `cache` is due at its head
- **THEN** the hook makes it a draft

#### Scenario: A created pull request with an unread change is taken back

- **WHEN** `git push && gh pr create --fill` prints a new pull request
  while `cache` is due at its head
- **THEN** the hook makes it a draft, removes the reviewers the call
  requested, and tells the agent to read, sign, push and hand back again

### Requirement: The hook takes back only the pull request the hand-back printed

The hook SHALL read as a pull request only a line that is a URL alone,
gh's `Pull request owner/repo#N is` line, or an MCP result's `html_url`.
It SHALL take back a pull request only when that pull request is the
only one the command printed and, for a hand-back that names its pull request by number, the one
named, and never the pull request gh names as already existing.

#### Scenario: An existing pull request is not taken back

- **WHEN** `gh pr create` fails, printing that a pull request already
  exists for the branch, with its URL
- **THEN** the hook takes nothing back

#### Scenario: Another pull request printed beside a named one is not judged

- **WHEN** `gh pr ready 12` prints the URL of pull request 13
- **THEN** the hook takes nothing back

### Requirement: A hand-back outside a judged command gets a note, never a take-back

For a command that holds a hand-back but is not a judged command, the
hook SHALL take nothing back after the call, whether or not a change is
due, and SHALL tell the agent which condition of a judged command it
breaks and to run the gh call alone. The block before the call still
applies. A command holding no hand-back SHALL get no note.

#### Scenario: A wrapped hand-back gets a note

- **WHEN** an agent runs `timeout 60 gh pr ready 12`
- **THEN** the call goes through, and the note names `timeout` and says
  to run `gh pr ...` alone

#### Scenario: An ordinary command gets no note

- **WHEN** an agent runs `timeout 60 gh pr view 12`
- **THEN** the hook adds nothing
