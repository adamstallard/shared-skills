## ADDED Requirements

### Requirement: The session hook blocks a named hand-back of a pull request with an unread change

The hook SHALL block a call before it runs when the call holds a
hand-back gh-shell finds (gh-shell's *gh-shell finds a hand-back in
every gh call*) that names both a pull request, by number, branch or
URL, and that pull request's repository (gh-shell's *A hand-back names
its repository by its URL, -R, GH_REPO or its MCP owner*), and an
OpenSpec change is due at the pull request's head on GitHub (see *A
change is due when it differs from its last read*), whatever is checked
out locally.

#### Scenario: A named hand-back is checked on GitHub

- **WHEN** an agent runs `cd elsewhere && gh pr ready 12 -R o/r` while
  `cache` is due at pull request 12's head
- **THEN** the hook blocks the call

### Requirement: The session hook blocks a hand-back gh-shell does not judge

When gh-shell gives a reason it does not judge a command's hand-back
(gh-shell's *gh-shell gives the reason it does not judge a hand-back*),
the hook SHALL block the call before it runs, whether or not a change is
due, and tell the agent that reason and to run the gh call alone with
every word literal, because after the call it could not trust the
output to name the pull request to make a draft again. This requirement
blocks no call in which gh-shell finds no hand-back.

#### Scenario: A hand-back gh-shell does not judge is blocked

- **WHEN** an agent runs `timeout 60 gh pr ready 12` and `echo done && gh
  pr ready 7`, with no change due
- **THEN** the hook blocks each, naming `timeout` and `echo done`, and
  tells the agent to run the gh call alone with every word literal

#### Scenario: A call in which gh-shell finds no hand-back goes through

- **WHEN** an agent runs `timeout 60 gh pr view 12`, and `bash ship.sh`,
  whose script runs `gh pr ready 12`
- **THEN** the hook blocks neither and gives the agent no message

## MODIFIED Requirements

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

### Requirement: A hand-back outside a judged command gets a note, never a take-back

**Reason**: The session hook blocks such a hand-back before the call.

**Migration**: Cite *The session hook blocks a hand-back gh-shell does
not judge*.
