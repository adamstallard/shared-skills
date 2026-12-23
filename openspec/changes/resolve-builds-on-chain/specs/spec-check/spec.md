## ADDED Requirements

### Requirement: spec-check follows Builds on lines to their end

`check` and `sign` SHALL check a change on top of its **dependencies**. A
dependency is a change that a `Builds on:` line in the checked change's
`proposal.md` names, or one that such a line in another dependency's names, as far as *A merged
dependency's lines are not followed* allows.

#### Scenario: A change names only what it builds on directly

- **WHEN** `search`'s one `Builds on:` line names `audit`, `audit`'s one
  line names `seats`, both are in open pull requests, `audit` modifies a
  requirement `seats` adds, and `search` modifies one `audit` adds
- **THEN** `check` archives `seats`, then `audit`, then `search`, and
  reports no `stack` finding
- **AND** a sentence of `search` that repeats one `seats` adds gets a
  `duplicate` error

#### Scenario: A proposal that lists the whole chain still passes

- **WHEN** `search`'s lines name `seats` and then `audit`, and `audit`'s
  line names `seats`
- **THEN** `check` archives the same changes in the same order, and reports
  no finding on the line for `seats`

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

When a dependency's pull request has merged, spec-check SHALL look for its
result in the checked tree's specs, and SHALL NOT archive it or follow its
`Builds on:` lines. When the tree still holds that change under
`openspec/changes/`, outside `archive/`, with the deltas its pull request
has, spec-check SHALL treat it as an open one instead.

#### Scenario: A merged dependency's own dependency is not read

- **WHEN** `search`'s line names `audit`, which has merged and whose result
  the checked tree holds, and `audit`'s line names `seats`
- **THEN** `check` does not read `seats`'s pull request
- **AND** it reports one `stack` finding, at the non-blocking severity
  `check`, which says to remove `search`'s line for `audit`

#### Scenario: A merged change still open in the tree is followed

- **WHEN** `search`'s line names `audit`, which has merged but is still in
  the checked tree's `openspec/changes/audit/` with the same deltas, and
  `audit`'s line names `seats`, which is in an open pull request
- **THEN** `check` archives `seats`, then `audit`, then `search`

### Requirement: A dependency the tree has archived counts as merged

When the checked tree has archived a dependency's change, with the deltas
its pull request has, spec-check SHALL take its result to be in the tree
without looking for it, whether the pull request is open or merged. It SHALL
NOT archive the dependency or follow its lines. An archive dated more than a
day before those deltas were written is an older change's and does not count.

#### Scenario: An open dependency the tree has archived is not archived again

- **WHEN** `search`'s line names `audit`, which is in an open pull request
  and whose line names `seats`, and the checked tree has archived `audit`
  with the same deltas
- **THEN** `check` archives neither `seats` nor `audit`, and does not read
  `seats`'s pull request
- **AND** it reports one `stack` check, which says to remove `search`'s line
  for `audit`

#### Scenario: An older change's archive does not count

- **WHEN** `search`'s line names `seats`, which is in an open pull request,
  and the checked tree's archive holds an older change named `seats` with the
  same deltas, which a later change undid
- **THEN** `check` archives `seats`, then `search`

### Requirement: A dependency is archived after what it builds on

spec-check SHALL go through a change's `Builds on:` lines in the order
written. For each line, it SHALL first take what the named change's own
lines name, by this same rule, and then the named change. It SHALL take
each change, known by its directory name, once, and archive in that order. So the order of the lines
decides only between dependencies neither of which builds on the other.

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
one, at the non-blocking severity `check`. It gives both changes and each
requirement whose text from the earlier one is gone.

#### Scenario: Unrelated dependencies change one requirement

- **WHEN** `slots` and `budget`, neither of which builds on the other, both
  modify one requirement, and `budget` is archived after `slots`
- **THEN** `check` reports a `stack` check naming `slots`, `budget` and the
  requirement, and `sign` still signs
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
that no such line names, the finding SHALL sit at the line from which spec-check
first reached it. It SHALL name each change on the way from that line to the
dependency, with its pull request.

#### Scenario: A change three levels down cannot be read

- **WHEN** `search`'s line names `audit`, whose line names `seats`, whose
  line names `rooms`, and `rooms`'s pull request cannot be read
- **THEN** `check` reports a `stack` error at `search`'s line for `audit`
  that names `audit`, `seats` and `rooms` in that order, each with its pull
  request, and says why `rooms` could not be read

#### Scenario: A change three levels down is refused

- **WHEN** the same `rooms` can be read, but `openspec archive` refuses its
  deltas
- **THEN** the `stack` error sits at the same line, names the same path and
  quotes the refusal

#### Scenario: A dependency's own line cannot be read

- **WHEN** `search`'s line names `audit`, and `audit`'s `proposal.md` holds
  the line `**Builds on:** seats`
- **THEN** `check search` reports a `stack` error at `search`'s line for
  `audit` that names `audit` and quotes the line it could not read

### Requirement: An inherited dependency the tree holds gets no finding

When the checked tree already holds the result of a dependency the checked
change names, spec-check SHALL report a `check` that says to remove its line.
It SHALL report nothing about an inherited one, since there is no line to
remove.

#### Scenario: An inherited dependency merges before the direct one

- **WHEN** `search`'s line names `audit`, still open, whose line names
  `seats`, which has merged into the default branch, and `search`'s branch
  lacks `seats`'s result
- **THEN** `check` reports a `stack` error naming what is missing and saying
  to merge the default branch
- **AND** once `search`'s branch holds that result, `check` reports nothing
  about `seats`

### Requirement: The error for a missing result says what to merge

When a dependency has merged and the checked tree lacks its result,
spec-check SHALL report a `stack` error that says which branch to merge into
the checked one: the branch that the dependency's pull request merged into.
When GitHub gives another branch as the default one, the error SHALL also
say that merging the default branch will do once the first branch has merged
into it.

#### Scenario: A dependency merged into another pull request's branch

- **WHEN** `search`'s line names `audit`, whose pull request merged into the
  branch of `seats`'s open pull request, and `search`'s branch lacks
  `audit`'s result
- **THEN** `check` reports a `stack` error that names `seats`'s branch as the
  one to merge, or the default branch once `seats`'s branch has merged into
  it
