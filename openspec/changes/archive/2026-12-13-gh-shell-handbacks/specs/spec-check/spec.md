## MODIFIED Requirements

### Requirement: The consistency read runs once per review round

A review round SHALL be the agent's work between two ends of a round: a
hand-back, as gh-shell's *A hand-back is a call that puts a pull request
before a reviewer* defines it, or the agent telling a person the work is
ready. A push SHALL NOT end one. The agent SHALL sign with `sign --read deferred`
each commit of a round that stages files under `openspec/`, except the
last, the commit just before the agent ends the round. It SHALL sign that
one with `sign --read subagent` (or `--read self` when its host cannot
start a subagent), whose value names each due change even when the
commit changes none of them.

#### Scenario: A pushed commit inside a round needs no read

- **WHEN** the agent edits the change `cache`, signs with `sign --read
  deferred`, commits and pushes
- **THEN** the `Spec-check:` value ends `read deferred to the round's end`, and sign
  gives no warning about the push

#### Scenario: The read lands on a code-only commit

- **WHEN** `cache` is due and the round's last commit changes only code
- **THEN** `sign --read subagent --report cache=r.md --amended 2 --open
  0` signs it, ending `read by a fresh subagent: cache; 2 amended, 0
  open`

### Requirement: The session hook blocks a hand-back that names a pull request with an unread change

Before the call, the hook SHALL block each hand-back gh-shell finds in it
(gh-shell's *gh-shell finds a hand-back only where gh is the command*)
that names its pull request with its repository (gh-shell's *A hand-back
names its repository by its URL, -R, GH_REPO or its MCP owner*), judged
or not, while a change is due (see *A change is due when it differs from
its last read*) at that pull request's head on GitHub, whatever is
checked out locally.

#### Scenario: A named hand-back is judged on GitHub

- **WHEN** an agent runs `cd elsewhere && gh pr ready 12 -R o/r` while
  `cache` is due at pull request 12's head
- **THEN** the hook blocks the call

### Requirement: After a judged command, the hook takes back a hand-back with an unread change

After a command gh-shell judges (gh-shell's *A judged command holds one gh
call, which is a hand-back*), even a failed one, the hook SHALL take back
its hand-back when the pull request the command printed has a change due
at its head: make that pull request a draft, remove the reviewers the call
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

### Requirement: A hand-back outside a judged command gets a note, never a take-back

When gh-shell gives a reason it does not judge a command's hand-back
(gh-shell's *gh-shell gives the reason it does not judge a hand-back*),
the hook SHALL take nothing back after the call, whether or not a change
is due, and SHALL tell the agent that reason and to run the gh call
alone. The block before the call still applies. When gh-shell gives no
reason, the hook SHALL add no note.

#### Scenario: A wrapped hand-back gets a note

- **WHEN** an agent runs `timeout 60 gh pr ready 12`
- **THEN** the call goes through, and the note names `timeout` and says
  to run `gh pr ...` alone

#### Scenario: An ordinary command gets no note

- **WHEN** an agent runs `timeout 60 gh pr view 12`
- **THEN** the hook adds nothing

## ADDED Requirements

### Requirement: The hook takes back only the one pull request the hand-back printed

The hook SHALL read as a pull request only a line that is a pull
request's URL alone,
gh's `Pull request owner/repo#N is` line, or an MCP result's `html_url`.
It SHALL take back a pull request only when all three hold: it is the
only distinct pull request the command printed; it is the one named, when
the hand-back names its pull request by number (gh-shell's *A hand-back
names its pull request by number or names none*); and gh did not name it
as already existing.

#### Scenario: An existing pull request is not taken back

- **WHEN** `gh pr create` fails, printing that a pull request already
  exists for the branch, with its URL
- **THEN** the hook takes nothing back

#### Scenario: Another pull request printed beside a named one is not taken back

- **WHEN** `git log -1 && gh pr ready 12` prints the URL of pull request 13
- **THEN** the hook takes nothing back

## REMOVED Requirements

### Requirement: A hand-back is a call that puts a pull request before a reviewer

**Reason**: gh-shell's spec defines a hand-back, under the same title.

**Migration**: Cite gh-shell's requirement.

### Requirement: The shared reader tells how a hand-back names its pull request

**Reason**: gh-shell's spec states it, in *spec-check's and prose's hooks
find hand-backs through gh-shell*, *A hand-back names its pull request by
number or names none* and *A hand-back names its repository by its URL,
-R, GH_REPO or its MCP owner*.

**Migration**: Cite gh-shell's requirements.

### Requirement: A judged command holds one hand-back and only the commands listed here beside it

**Reason**: gh-shell's spec defines a judged command, starting from *A
judged command holds one gh call, which is a hand-back*.

**Migration**: Cite gh-shell's requirements.

### Requirement: The hook sees through github-app's script

**Reason**: gh-shell's spec states it, in *gh-shell reads a gh call run
through github-app's script as that gh call*.

**Migration**: Cite gh-shell's requirement.

### Requirement: The hook takes back only the pull request the hand-back printed

**Reason**: Its scenario *Another pull request printed beside a named one
is not judged* said "judged" of a pull request, while judging is
gh-shell's term for a command. A MODIFIED requirement cannot rename a
scenario, and spec-check refuses a change that removes a requirement and
adds one under the same title. So the requirement is restated, with that
scenario renamed to *…is not taken back*, under the title *The hook takes
back only the one pull request the hand-back printed*, which adds "the
one".

**Migration**: Cite the new title.
