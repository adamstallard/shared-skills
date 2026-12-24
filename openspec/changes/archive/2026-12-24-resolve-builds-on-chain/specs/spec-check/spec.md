## ADDED Requirements

### Requirement: spec-check follows Builds on lines to their end

`check` and `sign` SHALL check a change on top of its **dependencies**: the
changes that the `Builds on:` lines in its `proposal.md` name, then those
that the lines of these changes name, and so on. They SHALL NOT follow the
lines of a dependency that is held or missing (*A dependency is archived
unless it is held or missing*). The **checked tree** is the one a command
reads: the staged tree for `sign`, and the working tree or `--ref`'s commit
for every other command.

#### Scenario: A change names only what it builds on directly

- **WHEN** `search`'s one `Builds on:` line names `audit`, `audit`'s one
  line names `seats`, both are open, `audit` modifies a requirement `seats`
  adds, and `search` modifies one `audit` adds
- **THEN** `check` archives `seats`, then `audit`, then `search`, and
  reports no `stack` finding
- **AND** a sentence of `search` that repeats one `seats` adds gets a
  `duplicate` error

### Requirement: An unreadable or repeated Builds on line is an error

In each proposal whose lines it follows, spec-check SHALL report a `stack`
error for a line that starts with `Builds on:`, in any letter case and with
or without markup such as `**`, but is not written `Builds on: <change>
(<owner>/<repo>#<number>)`. It SHALL also report one for a line of the
checked change that names the same change as an earlier line.

#### Scenario: A Builds on line cannot be read

- **WHEN** `search`'s line names `audit`, and `audit`'s `proposal.md` holds
  the line `**Builds on:** seats`
- **THEN** `check search` reports a `stack` error at `search`'s line for
  `audit` that names `audit` and quotes the line it could not read
- **AND** it reports one at a line `builds on: seats` of `search` itself

#### Scenario: A proposal names one change twice

- **WHEN** two of `search`'s lines name `seats`
- **THEN** `check search` exits 1 with a `stack` error at the second

### Requirement: A dependency is read from its pull request

spec-check SHALL read a dependency's `Builds on:` lines and deltas from the
head commit of its pull request, whose number is in the `Builds on:` line
that names the dependency. When several lines name it, the checked change's own line decides or, without one, the
line that spec-check reaches first in the order that *A dependency is
archived after what it builds on* sets.

#### Scenario: The checked tree's copy of a dependency is not read

- **WHEN** `search`'s line names `audit`, the checked tree holds an older
  copy of `audit` with no `Builds on:` line, and the copy at the head of
  `audit`'s open pull request has a line for `seats`
- **THEN** `check search` archives `seats`, then the pull request's copy of
  `audit`, then `search`
- **AND** if `search` had a line giving another pull request for `seats`,
  `check` would read `seats` from that one

#### Scenario: Two dependencies give one change different pull requests

- **WHEN** `search`'s lines name `rooms` and then `audit`, and the line for
  `seats` in each of their proposals gives a different pull request
- **THEN** `check` reads `seats` from the pull request in `rooms`'s line

### Requirement: A dependency is archived unless it is held or missing

spec-check SHALL archive a dependency into a temporary copy of the checked
tree's specs, without the deltas that the copy already shows, unless it is
**held** (*A dependency that the checked tree has archived is held*) or
**missing**. A dependency SHALL count as missing when it is not held, its
pull request has merged, and the tree does not have it open under
`openspec/changes/`.

#### Scenario: A merged change still open in the tree is followed

- **WHEN** `search`'s line names `audit`, merged but still open in the
  checked tree with the same deltas, and `audit`'s line names open `seats`
- **THEN** `check` archives `seats`, `audit` and `search`, in that order

#### Scenario: The specs already show some of a dependency's deltas

- **WHEN** `search`'s line names `seats`, still open, which adds two
  requirements, and the specs already have one of them with the same text
- **THEN** `check` adds the other to its copy of the specs, and exits 0

### Requirement: A dependency that the checked tree has archived is held

A dependency SHALL count as held when the checked tree's
`openspec/changes/archive/` has the change in a directory dated at most a day
before the pull request's deltas were written, or later. The day allows for
time zones. The deltas count as written at the latest author date of a commit
that added one of their files; later edits do not count. Unless the pull request has
merged, the archived deltas must also have the same text as its own.

#### Scenario: A merged change was edited before it was archived

- **WHEN** `search`'s line names `audit`, which has merged and whose line
  names `seats`, and the checked tree's archive of `audit` holds other
  deltas than the pull request
- **THEN** `check` archives neither, and does not read `seats`'s pull request
- **AND** its one `stack` check says to remove `search`'s line for `audit`

#### Scenario: An open dependency the tree has archived is not archived again

- **WHEN** `search`'s line names `audit`, which is open and whose line names
  `seats`, and the checked tree has archived `audit` with the same deltas
- **THEN** `check` archives neither `seats` nor `audit`, and does not read
  `seats`'s pull request
- **AND** its one `stack` check says to remove `search`'s line for `audit`

#### Scenario: An older change's archive does not count

- **WHEN** `search`'s line names `seats`, whose open pull request's deltas
  were written on 2026-12-20, and the checked tree's archive has
  `2026-12-18-seats`, an older change with the same deltas, whose
  requirements were later taken out of the specs
- **THEN** `check` archives `seats`, then `search`
- **AND** were it `2026-12-19-seats`, `seats` would be held, unless the
  archived deltas differed from the pull request's

### Requirement: A merged change still open with other deltas gets a check

When spec-check archives a merged change that the checked tree has open with
other deltas than the pull request's, it SHALL report a `stack` check that
they differ and that it used the pull request's. The check says to merge the
default branch if the checked change's branch is behind it, and to name the
later pull request in the line if one edited the change.

#### Scenario: The tree's copy of a merged change differs

- **WHEN** `search`'s line gives #171 for `seats`, #171 has merged, and #175,
  merged later, has reworded `openspec/changes/seats/` in the checked tree
- **THEN** `check` archives #171's copy and reports that `stack` check
- **AND** once the line gives #175 instead, there is no such check

### Requirement: A dependency is archived after what it builds on

spec-check SHALL go through a change's `Builds on:` lines in the order
written. For each line, it SHALL first take what the named change's own
lines name, by this same rule, and then the named change. It SHALL take each
change, known by its directory name, once. It SHALL archive in that order.

#### Scenario: Lines out of order are archived in the right one

- **WHEN** `search`'s lines name `audit` and then `seats`, and `audit`'s
  line names `seats`
- **THEN** `check` archives `seats` before `audit`, with no `stack` finding

#### Scenario: Line order decides between unrelated dependencies

- **WHEN** `slots` and `budget`, neither of which builds on the other, both
  modify one requirement, `slots` leaves out a scenario that `budget` adds, and
  `search`'s lines name `slots` and then `budget`
- **THEN** `check` archives `slots`, then `budget`, with no `stack` error
- **AND** if `search`'s lines named `budget` first, there would be a `stack`
  error quoting the refusal of `openspec archive` to drop the scenario

### Requirement: A dependency's replaced text gets a check

When spec-check archives one dependency and then a second that does not build
on the first, directly or through others, and the second replaces or removes
text that the first put in the specs, spec-check SHALL report a `stack` check
about the second. The check, which does not stop `sign`, names both changes
and each requirement whose text from the first is gone.

#### Scenario: Unrelated dependencies change one requirement

- **WHEN** `slots` and `budget`, neither of which builds on the other, both
  modify the same requirement, and `check` archives `budget` after `slots`
- **THEN** `check` reports a `stack` check naming `slots`, `budget` and the
  requirement, and `sign` still signs
- **AND** the check is the same when `budget` removes the requirement
- **AND** once `budget` has a `Builds on:` line for `slots`, there is no
  such check

### Requirement: A loop in Builds on lines is an error

When following `Builds on:` lines leads from a change back to the same
change, spec-check SHALL report a `stack` error that names the changes of
the loop in order, starting and ending with that change. The error sits at
the line in the checked change's `proposal.md` from which spec-check reached
the loop.

#### Scenario: Two dependencies build on each other

- **WHEN** `search`'s line names `audit`, `audit`'s names `seats`, and
  `seats`'s names `audit`
- **THEN** `check search` exits 1 with a `stack` error at the line for
  `audit`, naming the loop `audit`, `seats`, `audit`

#### Scenario: A dependency builds on the checked change

- **WHEN** `search`'s line names `audit`, and `audit`'s names `search`
- **THEN** `check search` exits 1 with a `stack` error at the line for
  `audit`, naming the loop `search`, `audit`, `search`

### Requirement: An inherited dependency's finding gives its path

spec-check reports a finding about a dependency at the line in the checked
change's `proposal.md` that names it. For an **inherited** dependency, one
that no such line names, the finding SHALL sit at the checked change's line
that first led to it. It SHALL name each change on the way from that line to
the dependency, with its pull request.

#### Scenario: A change three levels down cannot be read

- **WHEN** `search`'s line names `audit`, whose line names `seats`, whose
  line names `rooms`, and `rooms`'s pull request cannot be read
- **THEN** `check` reports a `stack` error at `search`'s line for `audit`
  that names `audit`, `seats` and `rooms` in that order, each with its pull
  request, and says why `rooms` could not be read

### Requirement: An unreadable or refused dependency is an error

spec-check SHALL report a `stack` error for a dependency that it cannot read,
and for one whose deltas `openspec archive` refuses.

#### Scenario: A change three levels down is refused

- **WHEN** `search`'s line leads through `audit` and `seats` to `rooms`, and
  `openspec archive` refuses `rooms`'s deltas
- **THEN** the `stack` error at `search`'s line for `audit` names `audit`,
  `seats` and `rooms` in that order and quotes the refusal

### Requirement: A line that is no longer needed gets a check

When a line of the checked change names a dependency that is held, or whose
deltas spec-check's copy of the specs all shows before it archives that
dependency, spec-check SHALL report a `stack` check that says to remove that
line. It SHALL report none for an inherited dependency.

#### Scenario: An inherited dependency merges before the direct one

- **WHEN** `search`'s line names `audit`, still open, whose line names
  `seats`, merged into the default branch but not in the checked tree
- **THEN** `check` reports a `stack` error saying to merge the default branch
- **AND** once `seats` is held, `check` reports nothing about it

#### Scenario: The specs already show an open dependency's deltas

- **WHEN** `search`'s line names `seats`, still open, and the specs already
  have the requirement it adds, with the same text
- **THEN** `check` reports one `stack` check, which says to remove the line
- **AND** it reports nothing about `seats` when `search`'s line names
  `audit` instead, whose line names `seats`

### Requirement: A line to remove may lead to a change still needed

When spec-check says to remove a line whose dependency is not held, the same
check SHALL list that dependency's own `Builds on:` lines, except for changes
that are held or that the checked change names itself. It SHALL say to put those that the
checked change needs in the removed line's place, since without that line
spec-check may no longer find the changes they name.

#### Scenario: Removing a line would lose a change still needed

- **WHEN** `search`'s line names `audit`, whose line names `seats`, each of
  the two only adds one requirement, the same in both, and `search` modifies it
- **THEN** `check`, which archives `seats` first and then finds nothing left
  to archive from `audit`, reports one `stack` check, which says to remove `search`'s
  line for `audit` and gives `audit`'s line for `seats` to put in its place

### Requirement: The error for a missing result says what to do

When a dependency is missing, spec-check SHALL report a `stack` error. The
error SHALL say to merge the branch that the pull request merged into or,
once that branch has merged into GitHub's default branch, the default branch.
It SHALL also say what to do if the change was folded into another or removed
without being archived: delete the line that names the change or, when that
line's own pull request is no longer open, name a pull request that deletes it.

#### Scenario: A dependency merged into another pull request's branch

- **WHEN** `search`'s line names `audit`, whose pull request merged into the
  branch of `seats`'s open pull request, and which is missing
- **THEN** `check` reports a `stack` error that names `seats`'s branch as the
  one to merge, or GitHub's default branch once `seats`'s has merged into it

#### Scenario: A merged change was folded into another

- **WHEN** `search`'s line names `seats`, which is missing although the
  checked tree's specs have the requirement it adds
- **THEN** `check` reports a `stack` error that says to merge the default
  branch, or to delete the line for `seats` if it was folded into another
- **AND** when the line for `seats` is instead in the proposal of `audit`,
  which has merged but is still open in the tree, it says that `search`'s line
  for `audit` should give the pull request that deletes the line for `seats`
