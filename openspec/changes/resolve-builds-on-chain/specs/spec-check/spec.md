## ADDED Requirements

### Requirement: spec-check follows Builds on lines to their end

`check` and `sign` SHALL check a change on top of its **dependencies**: the
changes that the `Builds on:` lines in its `proposal.md` name, then those
that the lines of these changes name, and so on, except through one that
counts as merged (*A merged dependency's lines are not followed*). A `stack`
finding is about these lines or changes, and a `duplicate` one about a
repeated sentence.

#### Scenario: A change names only what it builds on directly

- **WHEN** `search`'s one `Builds on:` line names `audit`, `audit`'s one
  line names `seats`, both are open, `audit` modifies a requirement `seats`
  adds, and `search` modifies one `audit` adds
- **THEN** `check` archives `seats`, then `audit`, then `search`, and
  reports no `stack` finding
- **AND** a sentence of `search` that repeats one `seats` adds gets a
  `duplicate` error

### Requirement: An unreadable or repeated Builds on line is an error

spec-check SHALL report a `stack` error for a line that starts with `Builds
on:`, in any letter case and with or without markup such as `**`, but is not
written `Builds on: <change> (<owner>/<repo>#<number>)`. It checks the
`proposal.md` of the checked change and of each dependency whose lines it
follows. It SHALL also report one for a line of the checked change that names
the same change as an earlier line.

#### Scenario: A dependency's own line cannot be read

- **WHEN** `search`'s line names `audit`, and `audit`'s `proposal.md` holds
  the line `**Builds on:** seats`
- **THEN** `check search` reports a `stack` error at `search`'s line for
  `audit` that names `audit` and quotes the line it could not read

#### Scenario: A proposal names one change twice

- **WHEN** two of `search`'s lines name `seats`
- **THEN** `check search` exits 1 with a `stack` error at the second

### Requirement: A dependency is read from its pull request

spec-check SHALL read a dependency's `Builds on:` lines and deltas from the
head commit of the pull request that the line naming it gives.

#### Scenario: The checked tree's copy of a dependency is not read

- **WHEN** `search`'s line names `audit`, the checked tree holds an older
  copy of `audit` with no `Builds on:` line, and the copy at the head of
  `audit`'s open pull request has a line for `seats`
- **THEN** `check search` archives `seats`, then the pull request's copy of
  `audit`, then `search`

### Requirement: A merged dependency's lines are not followed

spec-check SHALL NOT archive a dependency that **counts as merged**, or
follow its `Builds on:` lines. A dependency counts as merged when the checked
tree has archived it. It also does when its pull request has merged, unless
the tree still holds the change open: under `openspec/changes/`, outside
`archive/`, with the deltas its pull request has.

#### Scenario: A merged dependency's own dependency is not read

- **WHEN** `search`'s line names `audit`, which has merged and whose result
  the checked tree holds, and `audit`'s line names `seats`
- **THEN** `check` does not read `seats`'s pull request
- **AND** it reports one `stack` finding, of severity `check`, that says to
  remove `search`'s line for `audit`

#### Scenario: A merged change still open in the tree is followed

- **WHEN** `search`'s line names `audit`, which has merged but is still in
  the checked tree's `openspec/changes/audit/` with the same deltas, and
  `audit`'s line names `seats`, which is open
- **THEN** `check` archives `seats`, then `audit`, then `search`

### Requirement: A dependency the tree has archived counts as merged

Whatever its pull request's state, the checked tree SHALL count as having
archived a dependency when its `openspec/changes/archive/` holds that change
with the pull request's deltas. The archive's date must be no more than a day
before the author date of the last commit that created one of those deltas'
files, since an earlier archive is an older change's.

#### Scenario: An open dependency the tree has archived is not archived again

- **WHEN** `search`'s line names `audit`, which is open and whose line names
  `seats`, and the checked tree has archived `audit` with the same deltas
- **THEN** `check` archives neither `seats` nor `audit`, and does not read
  `seats`'s pull request
- **AND** its one `stack` check says to remove `search`'s line for `audit`

#### Scenario: An older change's archive does not count

- **WHEN** `search`'s line names `seats`, whose open pull request's deltas
  were written on 2026-12-20, and the checked tree's archive holds an older
  change with the same deltas, `2026-12-18-seats`, which a later change undid
- **THEN** `check` archives `seats`, then `search`
- **AND** if the directory were `2026-12-19-seats`, `seats` would count as
  merged

### Requirement: The checked tree holds a dependency's result

The checked tree SHALL count as holding the result of a dependency that
counts as merged when it has archived the change, or when its specs have, by
name and with any text, each requirement that archiving it would add, modify
or rename to, and none that it would remove or rename away.

#### Scenario: A merged requirement was reworded

- **WHEN** `search`'s line names `seats`, which has merged, and the specs
  have the requirement `seats` adds, with another text
- **THEN** `check` reports no error, and says to remove the line

### Requirement: A later merged dependency excuses the names it changes

As an exception to *The checked tree holds a dependency's result*, a name
may be missing when a later dependency that counts as merged removes it or
renames it away, and may be there when a later one adds it or renames onto
it. The later of two SHALL be the one that builds on the other or, when no
line that spec-check reads shows that either does, the one that comes second
in the order of *A dependency is archived after what it builds on*.

#### Scenario: A later dependency removes what a merged one added

- **WHEN** `search`'s lines name `seats` and `audit`, `audit`'s line names
  `seats`, both have merged, `audit` removes the requirement that `seats`
  adds, and the checked tree's specs lack it
- **THEN** `check` reports no error, and says to remove both lines
- **AND** it does the same when `seats` removes a requirement, `audit` adds
  it again, and the specs have it

### Requirement: A dependency is archived after what it builds on

spec-check SHALL go through a change's `Builds on:` lines in the order
written. For each line, it SHALL first take what the named change's own
lines name, by this same rule, and then the named change. It SHALL take each
change, known by its directory name, once. In that order, it SHALL archive
those that do not count as merged.

#### Scenario: Lines out of order are archived in the right one

- **WHEN** `search`'s lines name `audit` and then `seats`, and `audit`'s
  line names `seats`
- **THEN** `check` archives `seats` before `audit`, and reports no `stack`
  finding

#### Scenario: Line order decides between unrelated dependencies

- **WHEN** `slots` and `budget`, neither of which builds on the other, both
  modify one requirement, `slots` leaves out a scenario that `budget` adds, and
  `search`'s lines name `slots` and then `budget`
- **THEN** `check` archives `slots`, then `budget`, with no `stack` error
- **AND** if `search`'s lines named `budget` first, there would be a `stack`
  error quoting the refusal of `openspec archive` to drop the scenario

### Requirement: A dependency's replaced text gets a check

When archiving one dependency replaces or removes text that an earlier one
put in the specs, and the later one does not build on the earlier, directly
or through others, spec-check SHALL report a `stack` finding about the later
one, at the severity `check`, which does not block. It gives both changes and
each requirement whose text from the earlier one is gone.

#### Scenario: Unrelated dependencies change one requirement

- **WHEN** `slots` and `budget`, neither of which builds on the other, both
  modify one requirement, and `budget` is archived after `slots`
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

### Requirement: An inherited dependency's finding gives its path

spec-check reports a finding about a dependency at the line in the checked
change's `proposal.md` that names it. For an **inherited** dependency, one
that no such line names, the finding SHALL sit at the line from which spec-check
first reached it. It SHALL name each change on the way from that line to the
dependency, with its pull request.

#### Scenario: A change three levels down cannot be read

- **WHEN** `search`'s line names `audit`, whose line names `seats`, whose
  line names `rooms`, and `rooms`'s pull request cannot be read
- **THEN** `check` reports a `stack` error at `search`'s line for `audit`
  that names `audit`, `seats` and `rooms` in that order, each with its pull
  request, and says why `rooms` could not be read

### Requirement: An inherited dependency the tree holds gets no finding

When the checked tree holds the result of a dependency that the checked
change names, or its specs already show every delta of an open one, with the
same text, spec-check SHALL report a `check` that says to remove its line. It
SHALL report nothing about an inherited one in either state, since there is
no line to remove.

#### Scenario: An inherited dependency merges before the direct one

- **WHEN** `search`'s line names `audit`, still open, whose line names
  `seats`, which has merged into the default branch, and `search`'s branch
  lacks `seats`'s result
- **THEN** `check` reports a `stack` error naming what is missing and saying
  to merge the default branch
- **AND** once `search`'s branch holds that result, `check` reports nothing
  about `seats`

#### Scenario: The specs already show an open dependency's deltas

- **WHEN** `search`'s line names `seats`, still open, and the specs already
  have the requirement it adds, with the same text
- **THEN** `check` reports one `stack` check, which says to remove the line
- **AND** it reports nothing about `seats` when `search`'s line names
  `audit` instead, whose line names `seats`

### Requirement: The error for a missing result says what to merge

When a dependency counts as merged but the checked tree does not hold its
result (*The checked tree holds a dependency's result*), spec-check SHALL
report a `stack` error that gives what is missing and says to merge the
branch that the dependency's pull request merged into. When GitHub gives
another branch as the default one, the error SHALL also say that merging
that one will do once the first has merged into it.

#### Scenario: A dependency merged into another pull request's branch

- **WHEN** `search`'s line names `audit`, whose pull request merged into the
  branch of `seats`'s open pull request, and `search`'s branch lacks
  `audit`'s result
- **THEN** `check` reports a `stack` error that names `seats`'s branch as the
  one to merge, or the default branch once `seats`'s branch has merged into
  it
