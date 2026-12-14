## ADDED Requirements

### Requirement: The session hook blocks a named hand-back of a pull request with an unread change

The hook SHALL block a call, before the call runs, when it holds a hand-back gh-shell finds
(gh-shell's *gh-shell finds a hand-back in every gh call*)
that names its pull request, by number, branch or URL, together with its
repository (gh-shell's *A hand-back names its repository by its URL, -R, GH_REPO or its MCP owner*), judged
or not, while a change is due (see *A change is due when it differs from
its last read*) at that pull request's head on GitHub, whatever is
checked out locally.

#### Scenario: A named hand-back is checked on GitHub

- **WHEN** an agent runs `cd elsewhere && gh pr ready 12 -R o/r` while
  `cache` is due at pull request 12's head
- **THEN** the hook blocks the call

#### Scenario: A named hand-back another program runs is blocked

- **WHEN** an agent runs `timeout 60 gh pr ready 12 -R o/r` while `cache`
  is due at pull request 12's head
- **THEN** the hook blocks the call

## MODIFIED Requirements

### Requirement: A hand-back outside a judged command gets a note, never a take-back

When gh-shell gives a reason it does not judge a command's hand-back
(gh-shell's *gh-shell gives the reason it does not judge a hand-back*),
the hook SHALL take nothing back after the call (make no pull request a
draft and withdraw no review request), whether or not a change is due, and SHALL tell the agent that reason and to run the gh call
alone. Its block before the call still applies.
When gh-shell gives no
reason, the hook SHALL add no note.

#### Scenario: A wrapped hand-back gets a note

- **WHEN** an agent runs `timeout 60 gh pr ready 12`
- **THEN** the call goes through, and the note names `timeout` and says
  to run `gh pr ...` alone

#### Scenario: An ordinary command gets no note

- **WHEN** an agent runs `timeout 60 gh pr view 12`
- **THEN** the hook adds nothing

### Requirement: The hook takes back only the one pull request the hand-back's command printed

The hook SHALL read as a pull request only a line that is a pull
request's URL alone,
gh's `Pull request owner/repo#N is` line, or an MCP result's `html_url`.
It SHALL take back a pull request only when all three hold: it is the
only distinct pull request the command printed; its number is the one
the hand-back names, when the hand-back names one by number (gh-shell's *A hand-back
names its pull request by number or names none*); and gh did not name it
as already existing.

#### Scenario: An existing pull request is not taken back

- **WHEN** `gh pr create` fails, printing that a pull request already
  exists for the branch, with its URL
- **THEN** the hook takes nothing back

#### Scenario: Another pull request printed beside a named one is not taken back

- **WHEN** `gh pr ready '#12'` prints the URL of pull request 13
- **THEN** the hook takes nothing back

## REMOVED Requirements

### Requirement: The session hook blocks a hand-back that names a pull request with an unread change

**Reason**: Restated, with gh-shell's new finder, as *The session hook
blocks a named hand-back of a pull request with an unread change*.

**Migration**: Cite the new title.
