---
name: spec-check
description: >-
  Check an OpenSpec change for correctness and consistency before a person
  reviews it, so the reviewer judges only whether the rules are the right
  ones. Use when drafting or reviewing an OpenSpec change, before committing
  or opening a pull request that adds or changes anything under
  openspec/changes/ or openspec/specs/, when reviewing a spec pull request,
  or when asked to "check this spec", "cross-check the change" or "is this
  spec consistent". Runs mechanical checks with a script on every commit,
  has a fresh subagent read the change against every other spec, change and
  open pull request once per review round, and fixes findings in the spec
  itself. Commits that change openspec/ carry a Spec-check: trailer. It
  ships a GitHub workflow that runs the same checks in CI; also use it when
  asked to add that workflow to a repository, or to update the commit of
  this skill's repository that the workflow downloads the checker from.
---

# spec-check

**A spec reviewer should spend their time on whether the rules are right, not
on holding every other spec in mind.** This skill does the holding: a script
checks what is mechanical on every commit, and once per review round a fresh
subagent reads the change against everything it must agree with.
Readability is the `prose` skill's job; linking tests to scenarios after
implementation is a separate step.

- `$SC` below is this skill's `scripts/` directory, as an absolute path.

## The two-phase workflow

An OpenSpec change follows the two-phase pull request workflow. **Phase
one, spec creation and review,** ends when a person approves the spec, in
a review of its pull request or by saying so. **Phase two, implementation
and review,** follows, by default before the spec's pull request merges,
with the code on that pull request or in pull requests stacked on it, as
the implementer chooses. The
change is archived (`openspec archive`) in the pull request that completes
the implementation, so the base branch never holds an archived change
whose code is only partly merged, nor implemented code whose change is
still open. Merging the spec's pull request before its code is
allowed as an exception to that default, though the base branch then holds
a spec its code does not meet; the archive still goes in the pull request
that completes the code. Either
phase may take several review rounds, and the checks run the same in both.

In phase two, amend the spec on the branch that carries the code when the
code must do something the spec doesn't say, or when a measurement answers
one of the change's open questions in design.md (see [Fixing](#3-fixing)).
The amended spec gets the mechanical checks and consistency read of any
spec commit, and the person reviews it with the code, not in a review round
of its own.

## When

- **The mechanical checks:** before any commit that changes a path under
  `openspec/changes/` or `openspec/specs/`.
- **The consistency read:** once per review round, before the round's last
  commit, the one you hand back. A review round is your work between two
  hand-backs to a person: a pull request opened or marked ready, a review
  requested, or telling a person the work is ready. A push does not end a
  round, and a draft pull request that requests no review is not a
  hand-back. Commits inside a round record the read as deferred and may be
  pushed (see [Commit](#commit)).
- When reviewing a spec pull request, yours or someone else's, or when asked
  to check a spec: both.

## 1. Mechanical checks

```sh
python3 "$SC/spec_check.py" check <change-name>        # one change, working tree
python3 "$SC/spec_check.py" check                      # every open change
python3 "$SC/spec_check.py" check specs                # openspec/specs
python3 "$SC/spec_check.py" check --ref origin/<branch> <change-name>   # a PR branch, no checkout
```

It reports `file:line: error|check [kind] message`, then the results of
`openspec archive` and `openspec validate --strict`, which it runs for you.
Exit 0: no errors. Exit 1: errors to fix. Exit 2: it could not run, and says
why. Citations are checked against the base branch: by default the first of
`origin/HEAD`, `origin/main`, `origin/master`, `main` and `master` that
exists, else `HEAD`; pass `--base` for another.

**spec_check.py needs OpenSpec 1.16.1 or later on PATH** (`npm install -g
@fission-ai/openspec`), and reads specs and deltas only through it:
`openspec show --json` for requirements, `openspec validate --strict --json`
for what a delta drops or misfiles, `openspec archive --json` for whether a
change applies. Without it, each check that needs a requirement reports
`not run: install OpenSpec 1.16.1 or later` and why, such as `(this one is
1.14.3)`; citations, the check that each `Builds on:` line can be read, and
the `renamed-block` scan still run.

Checking a change also checks the [decision records](#decision-records) it
bears on, as `sign` ([Commit](#commit)) does for each change a commit stages,
so `check` finds every record error that would make `sign` refuse. A change
bears on:

- the record of each capability it touches;
- each record whose *Paths* line names a file the branch has changed since
  it left the base branch;
- each record the branch edits, or whose `.spec-check-kept` file beside it
  the branch edits (see
  [Keeping a line the evolution check flags](#keeping-a-line-the-evolution-check-flags)).

A commit that stages a record makes `sign` check every record, as `check
specs` does, so run `check specs` before such a commit. In a shallow clone
that does not reach where the branch left the base branch, nothing can tell
which lines of a record the branch changed, so `check` and `sign` skip the
`evolution` check on each such record and report a `check` finding saying
so; `git fetch --unshallow` fixes it.

| Kind | Severity | What it means |
| --- | --- | --- |
| `no-scenario` | error | A requirement states a SHALL or MUST and has no scenario |
| `renamed-block` | error | A `###` heading under `## RENAMED Requirements` holds more than FROM and TO lines, and `openspec archive` drops the rest silently. Restate the requirement under `## MODIFIED Requirements` with its new name |
| `title-reuse` | error | Within one change, the same exact title both leaves (removed or renamed away) and arrives (added or renamed onto), as in a swap, a chain, or a rename plus a new requirement under the old title. spec-check doesn't support it: choose another title, or split the change in two, the second building on the first (both may share a pull request). A near-duplicate differing only in case or spacing is an `archive` error instead |
| `scenario-incomplete` | error | A scenario has no WHEN or no THEN |
| `duplicate` | error | A sentence of the rule also appears under another requirement, here or in another spec or change. Two requirements with one name may share sentences only when one is a MODIFIED requirement in the other's capability |
| `archive` | error | `openspec archive` refuses the change: an ADDED requirement whose name is already there, a RENAMED onto a name already taken, a MODIFIED that drops a scenario, or a requirement modified, removed or renamed that is not there. The error quotes the CLI. See [Archive refusals](#archive-refusals) |
| `no-spec` | error | A delta removes a requirement from a capability with no spec in main, which `openspec archive` would only warn about and skip. Fix the capability's name, or drop the removal. In a stacked change this is a `drift` error |
| `purpose` | error, or check | Error: a delta creates a capability whose Purpose, as `openspec archive` would write it, fails `openspec validate --strict`: a missing, empty or unreadable `## Purpose` becomes "TBD - created by archiving change ...", which nobody replaces, and a `TBD` or `TODO` placeholder or a Purpose under 50 characters is copied as written. Write what the capability is for under `## Purpose` in the delta. Check: a delta's `## Purpose` for an existing capability differs from the spec's; archive ignores the delta's and keeps the spec's |
| `citation` | error, or check | Error: a `path:line` with a `/` whose line is in neither the base branch nor the change. Check: any other citation finding, such as a bare name (`config.py:50`) or a line only the change adds. Text in a code fence, and addresses such as `0.0.0.0:8080`, are skipped |
| `openspec-validate` | error, or check | An issue `openspec validate --strict` reported, at its line and in its words, such as text above the first `##` that the archive drops, or a requirement under a misspelt section. An ERROR is an error; an INFO note, a check; a WARNING, an error if validation failed overall and a check if it passed. For a `###` delta heading that is not a requirement header, the finding also says which section the rule belongs under: MODIFIED when the specs have its title, else ADDED |
| `openspec-show` | error, or check | `openspec show` cannot read a change's deltas or a main spec, so no requirement check read it. A main spec is a check when only changes are checked |
| `stack` | error, or check | A `Builds on:` line or its dependency is wrong or stale. See [Stacked changes](#stacked-changes) |
| `drift` | error, or check | A stacked change disagrees with what its dependencies now say. See [Stacked changes](#stacked-changes) |
| `evolution` | error | A line records history, not what holds now (see [Decisions and open questions](#decisions-and-open-questions)). It quotes the line |
| `kept` | error, or check | A `.spec-check-kept` entry is malformed, unasked or stale, or the file cannot be read (see [Keeping a line the evolution check flags](#keeping-a-line-the-evolution-check-flags)) |
| `long-requirement` | check | An ADDED or MODIFIED requirement's text, without its scenarios, passes 400 characters, counted as `openspec validate --strict` counts toward its 500-character limit (see [Splitting a long requirement](#splitting-a-long-requirement)). With no change named, `check` gives this and `long-title` only for the changes the branch edits |
| `long-title` | check | A title a change adds, or renames a requirement to, passes 60 characters. A MODIFIED requirement's title gets none |
| `rationale` | check | A requirement in a change holds more than its SHALL statement and one *because* sentence. Move reasoning with evidence to a Rationale entry in the capability's decision record, and cut the rest |
| `record` | error, or check | Error: a decision record departs from the form in [Decision records](#decision-records) (a Rationale title that names no requirement the rules there allow is reported at the change's delta line too), or a change holds its own `decisions.md`. A *Paths* entry the tree lacks is an error, or a check while an open change touches the capability, since its implementation may add it. Check: *Because* or *Lost because* runs past one sentence, or *Evidence* or *Lost because* links nothing |
| `config` | error | A malformed `openspec/spec-check.yaml`: a line not `key: value`, a key other than `decision-records`, a second `decision-records` line (the first stays in force), or a record path that breaks the rules in *Where*, under [Decision records](#decision-records). The rest of the file is still read; with no usable line, records are at the default path |
| `name` | error | Only from `sign --read subagent` or `self`: a change or record due a read whose name, for a record its path, holds anything but the letters `a` to `z` and `A` to `Z`, digits, `-`, `_`, `.` and `/`. A name with another character might not be found by a later `sign`, which looks for it in the `Spec-check:` value. Rename the change, or the record's folder or file |
| `store` | error, or check | A delta for a capability whose spec is in a referenced store, or a store spec-check cannot read. See [Referenced stores](#referenced-stores) |

A **check** is a heuristic: judge it, and fix it or leave it. An `openspec
archive` or `openspec validate` result of "not run" never means it passed;
say so in your report.

`--no-validate` skips `openspec validate --strict`: its result reads
`not run (--no-validate)` and no `openspec-validate` finding appears, not
even about sections the archive drops. Every other check still runs,
including the archive.

### Archive refusals

`check` copies the tree's specs into a temporary directory and archives the
checked change into the copy with the real `openspec archive`; the tree
itself is never touched. No other open change is archived with it, except
that a stacked change goes on top of its dependencies (see
[Stacked changes](#stacked-changes)). Each refusal is an `archive` error at
the requirement it is about, or at line 0 of the delta file when it is about
the file as a whole. OpenSpec stops at its first refusal, so fix it and run
`check` again to see the next. Without OpenSpec 1.16.1 or later, an
unstacked change gets `openspec archive (<change>): not run` and why; a
stacked one, a `stack` error.

### Referenced stores

A store is a standalone OpenSpec root, usually another repository, that
`openspec/config.yaml` lists under `references:`. spec-check asks
`openspec doctor --json` where each store's root is on this machine, then
reads the files there as they stand. It fetches nothing.

- `records <change>` lists, by absolute path, every spec in each store and
  each record at the store's `openspec/specs/<capability>/decisions.md`,
  for the consistency read. Records a store keeps elsewhere, through its
  own `spec-check.yaml`, are left out, so the read does not see them.
- spec-check never checks a store's records, neither their form nor their
  evidence; the consistency read still judges a change against them. Only
  spec-check run in the store's repository checks them.
- A delta for a capability with no spec here but one in a store gets a
  `store` finding at the requirement's line, or a rename's FROM line, and
  replaces any `archive` refusal at that line, since it says more. It is an error for a
  MODIFIED, RENAMED or REMOVED requirement, which never reaches the store's
  spec, and a check for an ADDED one, which creates this repository's own
  spec of that name, perhaps as meant. To change the store's spec, make the
  change in the store with `openspec new change <name> --store <store>`.
- A store spec-check cannot read, such as one not registered on this
  machine, is a `store` check quoting OpenSpec's reason and suggested
  command, such as `openspec store register`; the run still passes. A CI
  machine usually registers no store, so CI gets this check for each.

## Stacked changes

A change is **stacked** when it applies on top of another open change, not on
main alone. It needs a `Builds on:` line for another open change in two
cases, unless a change it already names builds on that one, directly or
through others:

- It modifies, removes or renames a requirement that the other change adds,
  renames or rewrites. When each change edits what the other does, only the
  one to be archived second needs the line, since two lines naming each
  other are a loop. A change that only cites the requirement needs no line.
- A `duplicate` error suggests the line, because the change repeats a
  sentence of a requirement that the other change removes or renames (see
  *The hint*, below).

Write the lines in `proposal.md`, right after its `#` title and before
`## Why`:

```markdown
# Lore search

Builds on: seat-files (adamstallard/igor#171)

## Why
...
```

The syntax is exactly `Builds on: <change> (<owner>/<repo>#<number>)`, alone
on its line with no markup: the change's directory name under
`openspec/changes/`, then its pull request in the same repository. Name only
the changes this one builds on directly, not the ones beneath them: `check`
finds those by following each named change's own lines to their end. You may
delete a line once your branch holds the result of the change it names. To
get the result, wait for that change's pull request to merge, then merge its
base branch into yours.

The change's **dependencies** are all the changes found this way. `check` and
`sign` read each one's `Builds on:` lines and deltas from its pull request's
head commit (`gh pr view` and `git fetch`; nothing is checked out), so
stacked changes need `gh`, the network and OpenSpec 1.16.1 or later.

**The order.** `check` takes your lines in the order written. Before it
takes a change, it takes the ones named by that change's own lines. It
takes each change once. So the order of your lines matters only between two
dependencies neither of which builds on the other. To choose the order of
two such changes beneath the ones you name, list both, the one exception to
naming only the changes yours builds on directly.

What `check` does with a dependency depends on its pull request's state and
on where your tree holds its change:

- **Already archived in your tree**, whatever its pull request's state.
  `check` does not archive it again or follow its lines. The change counts
  as archived when `openspec/changes/archive/` has it in a directory dated
  no more than a day before the pull request's deltas were written. An
  earlier directory holds an older change of the same name. While the pull
  request has not merged, the archived deltas must also be the same as its
  own. Your tree can hold an unmerged change's archive when your branch was
  cut from a pull request that archives its own change.
- **Open, or closed without merging.** `check` archives it into a
  temporary copy of your tree's specs with the real `openspec
  archive`. First it drops the deltas the copy already shows: an addition or
  modification with the same text, and a removal already absent. It drops a
  delta's renames together, and only when every one of them, read in order,
  is done. An addition
  already in your tree with another text keeps your tree's text, with a
  `drift` check.
- **Merged, and still open in your tree** under `openspec/changes/`. `check`
  handles it as an open one: it archives the pull request's copy and
  follows its lines. When your tree's copy has other deltas, a `stack`
  check says so.
- **Merged, and neither archived nor open in your tree.** This is a `stack`
  error, even when your specs have the requirements it adds, since another
  change may have added requirements of those names.

The change itself is archived last, and every check runs against the
result. An archive refusal on a line where a `drift` error sits is not reported,
since the `drift` error covers it.

**The specs a change applies to.** `spec_check.py base-specs <change>` prints
them as a JSON object that maps each capability to the text of its spec.
These are the specs `sign` checks the change against: the staged tree's, with
the change's dependencies archived into them, but not the change itself. When
a `stack` error (below) stops spec-check from building them, the command
prints that error on stderr and no specs, and exits 1.

**`stack` errors.** Each is an error, never a check skipped as not run,
so `check` exits 1 and `sign` refuses:
- a `Builds on:` line that cannot be read, in your proposal or in an open
  dependency's, or two lines of yours that name one change;
- lines that lead from a change back to itself, where the error names the
  changes of the loop in order;
- the OpenSpec CLI missing from PATH, or older than 1.16.1;
- a dependency that cannot be read, or a delta in it where `openspec show`
  reads nothing;
- a pull request that holds no change of the name on the line;
- deltas `openspec archive` refuses, where the error quotes the CLI and
  names the dependency;
- a merged dependency that your tree holds neither archived nor open. Merge
  the branch the error names into yours. When the dependency's pull
  request merged into another pull request's branch, the error names that
  branch, and gives a second choice: once that branch has merged into the
  default branch, you can merge the default branch instead. If the change
  was folded into another or removed without being archived, delete the
  `Builds on:` line that the error quotes instead, from the proposal it
  names.

After any `stack` error, the `duplicate` and `drift` checks skip the
change, and the error says so. The `store` findings on deltas skip it too,
since what the dependencies create is unknown. The other checks still run.

**`stack` checks:**
- a dependency you name that your tree has archived, or whose deltas are
  all in the specs it is applied to: remove your line for it. If the check
  lists that dependency's own `Builds on:` lines, put any that your change
  needs in its place. A dependency you don't name never gets this check,
  since you have no line to remove;
- a merged dependency still open in your tree with other deltas than its
  pull request's. `check` used the pull request's. If your branch is behind
  the default branch, merge that. If a later pull request edited the change,
  name that one in your line;
- an open or closed dependency only partly there, naming which deltas were
  there and which were archived;
- a dependency that replaces or removes requirement text from an earlier
  one, without building on it: make sure the
  later text includes what your change needs;
- a pull request closed without merging, since its change may never land.

A finding about a dependency is at your line that names it. When none does,
it is at your line that first led `check` to the dependency, and it names
each change on the way: `seat-audit (…#172), which builds on seat-files
(…#171): …`.

**`drift`.** An error when your change modifies, removes or renames a
requirement that main plus its dependencies no longer define. A check,
quoting both texts, when a requirement a dependency adds is already in your
tree with another text, or when your change keeps a sentence from an earlier
text of the dependency's requirement: restate the requirement from the
dependency's current text, or leave a sentence you kept on purpose.

**The hint.** A `duplicate` error against a main requirement that an open
pull request removes or renames ends with the line to add, for example:
``add `Builds on: seat-files (adamstallard/igor#171)` to its proposal.md``.
Only that line clears the error. Add it if your change really applies on
top of that pull request; if not, the duplicate is real: state the rule
once.

## 2. The consistency read, by a fresh subagent

Once per round, at its end, each **due** change gets a read of the whole
change. A change is due when the branch adds or edits it, or edits the
decision record of a capability it touches, and it differs from its **last
read**: the newest commit in the branch's history whose `Spec-check:`
trailer records a read that names it (see [Commit](#commit)). A decision
record the branch edits, for a capability no open change touches, is due on
its own the same way, named by its path.

To see what is due, run `sign --read subagent` on the staged tree with no
`--report`. Exit 3 is no error: it lists each due change and each record
due on its own. When no change is due it signs instead and prints a value,
naming only records due on their own or saying `no read due`; throw that
value away, since no read has run yet. A program reads the answer with
`--json` instead (README.md, *JSON for programs*).
After the read, sign again with the reports and counts (see
[Commit](#commit)).

For each due change, start a general-purpose subagent (not Explore) that
did not write the change. Don't read [consistency-read.md](consistency-read.md)
yourself: a main loop that has read it tends to paste it, condensed, into the
prompt, and the subagent then works from your copy. Tell the subagent to
read that file, by its absolute path, as its brief and to follow it exactly,
and give the values of its five placeholders:

- the change's directory;
- where to read it from (the working tree, or the pull request's branch);
- its base branch;
- every file under the change's directory (`git ls-files
  openspec/changes/<change>`, or `git ls-tree -r --name-only <ref>
  openspec/changes/<change>`);
- the decision records it must agree with, as `python3 "$SC/spec_check.py"
  records <change>` prints them (add `--ref <ref>` for a branch): each
  touched capability's main record, each record whose *Paths* match a
  file the branch changes, and each referenced store's specs and records;
  a record the branch edits is read with its diff against the merge base.

For a record due on its own, name the brief's *A record read on its own*
section and give its three values instead: the record's path, where to read
it from, and its base branch. The brief tells the subagent to read each
listed file whole, so add nothing else to the prompt: no pasted
files, and no summary of the change. A summary is your own reading, and the
subagent is there to read the change without yours.

The subagent reads the change against every spec on the base branch (for a
stacked change, main plus its dependencies), the listed records, every open
change, every open pull request touching the same specs, and the
repository's architecture docs, quoting both sides of each finding. Its
findings include a rejected approach brought back and a recorded constraint
broken.

If no subagent can be started in this environment, do the read yourself from
the same brief, and say in your report and in the trailer (`--read self`)
that the author did it.

Save each change's report, as its reader wrote it, to a file outside the
repository, such as `$TMPDIR/read-<change>.txt`, for `sign` to read: a
report may quote a private store's text, so it must never be committed.
`sign` reads reports for their mechanism findings, and a record read on its
own has none, so `sign` needs no report for it; act on its findings
as on any other.

## 3. Fixing

- **Amend the spec itself.** Never answer a finding in a pull request comment:
  `gh pr view` shows the body without comments, and an implementer builds from
  the spec. Comment to think out loud; amend to decide.
- **Cut before adding.** A gap may be closed by removing the rule that
  creates it. Remove a cut candidate (item 12 of consistency-read.md's
  checklist) when its finding's *Who decides* line names the author.
- **A finding whose *Who decides* is a person** goes to the inquisitor
  skill as a question, through all four of its filters. Only a question
  the filters leave open goes to a person and into design.md's *Open
  Questions*.
- **A mechanism finding** names requirements, under any titles, that
  serve one purpose, and the findings those requirements cause. Amending
  those findings leaves it open: `sign` counts it as open until a later
  read no longer reports it. Close it by building the finding's simpler
  structure, or keep the mechanism with a Constraint entry when evidence
  supports it (see [Keeping a mechanism](#keeping-a-mechanism)); neither
  needs a question. Anyone may merge the pull request with the finding
  still open; an agent that does tracks the mechanism in an issue (see
  [Merging past an open mechanism](#merging-past-an-open-mechanism)).
- **A conflict with another change or pull request** is reported, not edited:
  name it, quote both sides, and leave the other change alone.
- **A fact about the platform nobody has measured** is measured while you
  write the spec when a quick experiment settles it; write the requirement
  from the result, with no task or Open Question.
- **A fact whose fallback is a redesign, a stop or a decision for the
  owner** is measured before the spec goes for review, even when costly:
  that fallback, what the software would do if the fact does not hold,
  would change the design under review.
- **A fact with any other fallback, whose measurement is costly or needs
  the implementation,** is deferred: a task in tasks.md, done once before
  building, and an entry in design.md's *Open Questions* naming the task
  and the fallback, including how the software would tell its user what it
  could not do. No requirement rests on the fact until the task is checked
  off; then write the requirement from its result and delete the question.
- **A condition that varies after launch**, by repository, token,
  installation or caller, is a requirement: the software checks it and,
  when it does not hold, falls back and says what it could not do.
- **No requirement or scenario mentions a task, a measurement or its
  outcome:** a spec describes the software as built.

Run the mechanical checks again after amending.

### Keeping a mechanism

When evidence supports keeping a mechanism rather than simplifying it (a
failure, a measurement or an outside fact, as in
[Decision records](#decision-records)), keep it without asking anyone: add
one Constraint entry to the decision record of every capability whose spec,
or whose delta spec in the change, holds one of the mechanism's
requirements:

- the title names the mechanism, its requirements, and the kinds of
  finding it draws, by what the findings are about;
- *Because* says why it stays;
- *Evidence* holds that evidence, never the person's answer or anyone's
  decision, since an entry records no one's decision (item 17 of consistency-read.md's checklist);
- *Holds while* is `no read finds a new kind of finding in it`;
- *Paths* names each such capability's `openspec/specs/<capability>/spec.md`.

Later reads skip the mechanism unless it draws a kind of finding the
entry does not name. Without such evidence, add no entry: the next read
reports the mechanism again.

### Merging past an open mechanism

After an agent merges a pull request whose last consistency read left
a mechanism finding open, it tracks the mechanism in a GitHub issue
labelled `spec-mechanism` (creating the label if the repository lacks
it). The agent's final report names the mechanism and the issue. The
issue is a note for people: filing it does not stop later reads from
reporting the mechanism.

1. Search once for each capability holding one of the mechanism's
   requirements: `gh issue list --label spec-mechanism --state all
   --search "<capability>" --json number,title,state,body`. An issue
   matches when it names the same requirements; you judge the match.
2. An open match: reuse it. When the last read found a kind of finding
   the issue does not name, add the kind to the issue's body, not in a
   comment.
3. No open match: file an issue titled `<capabilities>: <mechanism
   name>`. Its body names the requirements, the kinds of finding they
   cause, and the pull request just merged. It names no requirement
   of a referenced store (another repository's specs, which may be
   private), since the issue may be public. Link a closed match from the new
   issue: a closed one means the mechanism was fixed once.

An agent writing a pull request that restructures a tracked mechanism
puts a `Closes #<n>` line in its body, so the merge closes the issue.

## Decision records

**A record holds only what a test can't express: a rule no test can check,
and the evidence for why a rule exists or why an alternative lost.**
Whatever a test can express is a requirement with a scenario. To turn down
an approach a test could catch, add a scenario that fails if the approach is
used, under the requirement that approach would break. The reasoning for
turning it down goes, when it has evidence, in that requirement's Rationale
entry with the evidence, created if there is none. Later changes and their consistency reads read
the record.

**Every entry needs evidence, never invented:** a failure (the bug or
incident itself, linked; a link to its regression test may follow), a
measurement (an experiment someone ran) or an outside fact. A test alone,
the requirement's own included, is never Evidence: it shows the rule is
enforced, not why it is needed. Every *Evidence* and *Lost because* line
holds a link for each piece of evidence it names, and ends in a link: a URL,
an issue or pull request, a commit, or a markdown link to a file.
Reasoning without evidence, however sound, is not an entry, and no file of
the change holds it beyond a requirement's one *because* sentence, which only
helps a reader. Such reasoning protects no decision, since whoever later
reverses the decision finds no evidence to rebut. For
the same reason, removing a requirement or scenario without evidence needs
no entry; its commit message gives a one-line reason.

Each entry is stated as it stands now, with no history:

- **Constraint:** a rule the code or the specs must keep that no test can
  check, such as a cost policy, a choice of tool or keeping a mechanism
  unsimplified. *Because*, required, gives the reason in one sentence;
  *Holds while* names the condition that keeps it in force.
- **Rationale:** a reason for a requirement, in the record of that
  requirement's capability: what goes wrong without it, including why an
  alternative its scenario guards against was turned down. A reason with
  evidence is a Rationale entry however short.
- **Rejected:** an alternative no requirement guards against because no
  test could catch it; a broad class is fine ("Rejected: network calls of
  any kind"). *Lost because* is a reason a later reader can check, never a
  person or a preference.

A requirement's optional *because* sentence, one plain line inside or right
after its SHALL statement, helps a reader. With no place for Evidence, it
never stands in for a Rationale entry, and may sit beside one.

**A record never repeats a requirement.** Cut a Constraint or Rejected
entry whose rule a requirement or scenario already states (any evidence it
has belongs in that requirement's Rationale entry); a Rationale entry names
its requirement and never restates the rule. Item 16 of consistency-read.md's
checklist flags a repeat.

**Noise is cut:** reasoning that names who decided, states a preference, or
is a generic principle (keep it simple, and the like). Before cutting it,
the agent writing the change may ask whoever decided for evidence that would
make it a proper entry; item 17 of the checklist flags noise in the round
it appears, while that person can still be asked.

**When evidence fails,** as when its link names something gone ([Checking
the evidence](#checking-the-evidence)) or a consistency read finds its
source no longer says what the entry claims, the pull request that finds it
removes that piece. Delete an entry when no sound evidence is left, or when
it no longer holds: its *Holds while* condition has ended, its *Lost
because* no longer applies, or its requirement is gone. Give the reason for
each removal or deletion in the commit message, never in the record. A
rewording is not a deletion: it needs no reason and keeps the evidence.

```markdown
# <capability>: constraints, rejected alternatives and rationale

## Constraints
- **Constraint: <the rule, in the words a proposal would use>.**
  Because: <one sentence>.
  Evidence: <a failure, a measurement (value, how, date) or an outside fact>, <link>
  Holds while: <the condition under which it still holds>.
  Paths: <files or areas it governs>

## Rejected
- **Rejected: <the approach, named as someone would propose it>.**
  Facing: <the problem it tried to solve>.
  Lost because: <one sentence>, <one or more links to the failure, measurement or outside fact>.
  Instead: <what was chosen>.
  Paths: <files or areas it governs>

## Rationale
- **Rationale: <the title of the requirement it explains>.**
  <the reasoning, on the lines after the bold line>
  Evidence: <a failure (the bug or incident itself, linked; its regression test may follow as a pointer), a measurement (an experiment someone ran) or an outside fact>, <link>
```

A Rationale entry's bold title is a requirement's exact title followed by a
period of its own, so a title that already ends in a period gets two. The
title must be one of these:

- the title of a requirement in force (in `openspec/specs/`) that no open
  change removes or renames;
- the title of a requirement an open change adds or modifies;
- the new title an open change renames a requirement to.

An open change is any change folder under `openspec/changes/` in the
checked branch's tree, merged or not, until it is archived. `check` reports
any other title as an error, suggesting the exact title when one matches
ignoring case, spacing, backticks and a closing period. So a change that
removes a requirement deletes its entry, and one that renames it retitles
the entry, in that change's own pull request. A Rationale entry needs at
least one *Evidence* line. Its Evidence lines come last, after the
reasoning, and no blank line separates the reasoning's lines. In every
kind of entry, a labelled part (*Because*, *Evidence*, *Paths* and the
rest) may wrap onto indented lines, with no blank line before a
continuation.

- **Paths**, required in Constraint and Rejected entries and absent from
  Rationale entries, is a comma-separated list of files, directories
  (`src/store/`) or globs (`src/**/*.go`) where a change could break the
  rule or bring back the rejected approach. A branch that changes any of
  them includes the entry in its `check` and consistency read; without
  Paths, an entry silently guards nothing. A Rationale entry needs none
  because every change with a delta spec for its capability includes that
  capability's whole record.

- **Where.** By default a record is `openspec/specs/<capability>/decisions.md`.
  A line in `openspec/spec-check.yaml` such as `decision-records:
  openspec/decisions/<capability>/decisions.md` moves it. The path must be
  under `openspec/` and outside `openspec/changes/`; `<capability>` must
  fill a whole folder name, and directly inside that folder comes a fixed
  file name. Every file the pattern matches is a record. spec-check refuses
  any symlink under `openspec/`, because it reads records from git trees,
  where a symlink holds only its target's name. Write a Constraint or
  Rejected entry out in full in the record of each capability it concerns,
  never linked, because a later change reads only the records of the
  capabilities it touches.

- **A store's record.** When a Rejected or Constraint entry in a
  referenced store's record stands against your change, narrow the entry
  in a pull request on the store so your change falls outside it, or
  delete it there if it no longer holds, and wait for that to merge; a
  pull request here cannot edit the store's files. If you can do neither,
  change the approach.

- **Edit it in the pull request.** A pull request that adds or changes a
  record makes each open change with a delta spec for that capability due
  for a consistency read (section 2), or, with none, the record itself.
  `openspec archive` never touches a decisions.md, so archive the change as
  usual; the record stays beside the spec. `check` refuses a `decisions.md` inside a change. For a
  capability with no record, create one at the path in *Where*.

### Checking the evidence

```sh
python3 "$SC/spec_check.py" evidence                                # every record, working tree
python3 "$SC/spec_check.py" evidence --capability <capability>      # one record
python3 "$SC/spec_check.py" evidence --entry "Rationale: <title>."  # one entry, by its bold title
python3 "$SC/spec_check.py" evidence --ref origin/<branch>          # a branch, no checkout
```

It checks each piece of evidence: each *Evidence* line of a Rationale
entry, each part of a Constraint's *Evidence* line between semicolons, and
each *Lost because* line. It follows bare `http(s)` URLs and Markdown links
`[text](target)` outside code spans, and runs nothing a record or a page
names. Each piece goes in the first group that fits:

- **Failed:** a link names something gone: a URL answers `404` or `410` or
  has no hostname (such as `https:///x`), or a linked file is missing from
  the tree checked.
- **Needs a read:** the piece cites a file at a commit, and that file has
  changed since. It cites one by a GitHub URL holding a full or short
  commit hash, or by a file link right after the text `at <commit>` (only a
  comma and spaces between). A file a GitHub URL cites that is gone today
  needs a read too. A file of this repository (a
  file link, or a GitHub URL naming the `origin` remote's repository) is
  compared with the tree checked; another repository's, with its default
  branch.
- **Not checked,** with why: a link failed another way, such as `403` from
  a page that refuses automated clients; a link in another form, such as a
  Markdown target with spaces or a URL with a non-ASCII character; a link
  to the repository's root, a submodule, or a file whose name holds a
  quote, backslash, tab or newline or ends in a space; or no link at all.
  `#211` and a bare commit hash are not links.
- **Holding:** counted, not listed. Their links hold, but only a
  consistency read (section 2) judges whether their sources still say what
  the entries claim.

A piece holding a date written `YYYY-MM-DD`, such as when a measurement ran
or a page was read, also goes on the **recheck list**, oldest first, since
the command reruns nothing. The [consistency
read](#2-the-consistency-read-by-a-fresh-subagent) reports such a piece as
worth rechecking when it can see that the cited page or code, or a tool the
measurement ran, has changed since that date. The command exits 0 once it
has checked, whatever it found, and 2 when it cannot: a `--ref` that does
not resolve, or an unknown capability or entry.

`--publish` writes the report to the **evidence issue**: the oldest open
issue in this repository opened by the account gh is signed in as, whose
body starts with `<!-- spec-check:evidence -->`, created if there is none.
(GitHub's GraphQL API gives a bot's login as `name` and its REST API as
`name[bot]`, so both count as one account.) The body becomes that marker
line, the run's date and the report, with each `#N` and `@name` from a
piece written as inline code, so GitHub neither links it nor notifies
anyone. On an issue that already existed, it also comments, naming each
piece newly failed or newly needing a read since the previous body; the
recheck list is never announced. It exits 1 when it cannot write the issue,
and refuses `--capability` and `--entry` (exit 2), since the issue covers
every record. The workflow that `setup-ci` writes runs it weekly (see
*Setting up a repository*, under [Commit](#commit)).

## Decisions and open questions

A decision is a testable requirement and scenario, or failing that a
[decision record](#decision-records) entry when evidence supports it, or
not written down.

**design.md holds only open questions:** the questions about findings
that the inquisitor's filters leave for a person, and the facts waiting on
a measurement task (see *Fixing*). Create it, with OpenSpec's *Open
Questions* section, when the first one arises, and delete it when the last
is answered, writing each answer as a requirement, a record entry or
nothing. A need this change has of another open change, such as an
interface the other must provide, goes in the body of the GitHub issue that tracks
the other change, opened if it has none: the other change reads its issue body before its work
starts, and never reads this change's design.md.

**proposal.md is a stub:** a *Why* of at least 50 characters, a *What
Changes* of one bullet, and any `Builds on:` lines. The *Why* and *What
Changes* are the least that keeps `openspec show`, `status` and `archive`
from warning, and are written once and never regenerated.

**No agent builds a spec or code from proposal.md, from anything in
design.md but its open questions, or from a pull request body,** since
nobody keeps them current. Build from the specs, decision records, code and
tasks.md, and point a subagent's brief at those. A finding in a review
comment is still input: amend it into the spec.

**The `evolution` check errors on history:** any line of a change's files,
or line a branch changes in a decision record, that names an amendment
("amending decision 79"), a credit ("(Adam, 2026-10-21)", "Adam decided"),
an earlier draft, or a review round ("this push", "since review"). Text in
a code fence, backticks or double quotes is skipped. In a decision record
the credit rules are skipped, since its Evidence names products, standards
and dated runs that would read as credits, and the consistency read judges
credits there (item 17). The other rules still apply there, so "amended by
Adam" errors through the amendment rule.
Restate the line as what holds now, or delete it. When you believe `check`
flags a line wrongly, don't reword it to get past the check: ask a person,
as [Keeping a line the evolution check
flags](#keeping-a-line-the-evolution-check-flags) describes.

## Splitting a long requirement

`openspec validate --strict` fails a requirement whose text, scenarios
aside, passes 500 characters. **Split a requirement that grows near the
limit; never cut words to fit.** A requirement kept under the limit by
cutting words tends to stay near the limit, with no room for a later fix
unless more words are cut, and each cut leaves the requirement's reader
more to guess.

- **Split early:** once a requirement passes about 400 characters, while
  you write it. `check` and `sign` report a `long-requirement` check
  then. Each requirement split off states one behaviour and takes the
  scenarios that test it.
- **Edge cases and exceptions go by whose rule they limit.** An edge
  case of the requirement's own rule, such as a clause starting "save
  where", "unless" or "except", goes in a scenario. Scenarios don't
  count toward the limit, and each is checked by a test that names it.
  An exception to a different requirement's rule is a requirement of its
  own, naming that rule ("an exception to *X*").
- **A list has one owner.** When several requirements would each repeat
  one list, such as the values a field accepts, one requirement holds
  the list and the others cite it.
- **Titles stay short,** about 60 characters at most (the `long-title`
  check): each requirement citing a title spends its own characters on it.
- **Combinations that would pass the limit go in a model.** When a
  requirement's states or paths would crowd it past the limit, split it
  into one requirement per path, and write one TLA+ model that they all
  share, covering every combination of states and paths. [When to write a TLA+ model](#when-to-write-a-tla-model) gives
  the other cases that need one.

## When to write a TLA+ model

Write one when a requirement is about concurrency, ordering, a crash between
two writes, or a protocol between processes, or when its states or paths
would crowd it past the length limit. Other requirements do not get one.
This skill does not write models for you.

- **Where:** next to the spec, as
  `openspec/specs/<capability>/model/<Name>.tla` with `<Name>.cfg` for TLC.
- **Mapping:** each invariant's comment names the requirement it proves,
  by its exact `### Requirement:` title. A requirement the model cannot
  express says so in the spec.
- **CI:** run TLC on every model in the repository's CI. The snippet
  downloads the jar from the tlaplus tools release v1.7.4, which holds
  TLC 2.19, and fails unless the jar's sha256 matches the snippet's. Don't
  move it to v1.8.0: that prerelease's jar is replaced with new builds of
  TLC's main branch, so no fixed hash would keep matching. To change the
  version, download the new release's jar and put its sha256 in the
  snippet.

  ```yaml
  - run: |
      curl -fsSLO https://github.com/tlaplus/tlaplus/releases/download/v1.7.4/tla2tools.jar
      echo "936a262061c914694dfd669a543be24573c45d5aa0ff20a8b96b23d01e050e88  tla2tools.jar" | sha256sum -c -
  - run: |
      for cfg in openspec/specs/*/model/*.cfg; do
        java -cp tla2tools.jar tlc2.TLC -workers auto -config "$cfg" "${cfg%.cfg}.tla" || exit 1
      done
  ```

## Commit

After the last fix and the final `git add`:

```sh
python3 "$SC/spec_check.py" sign --read deferred         # inside a round
python3 "$SC/spec_check.py" sign --read subagent --report <change>=<file> \
    --amended <n> --open <n>                                 # the round's last commit
# one --report for each due change; a record due on its own needs none
```

It runs the mechanical checks on the staged tree and refuses when any error
remains. Otherwise it prints `Spec-check: ✓ <tree> ...`, a value bound to the
staged tree, ending with what it records of the consistency read:

- `read deferred to the round's end`, from `--read deferred`, on a commit
  inside a round;
- `read by a fresh subagent: <change>, <change>; 3 amended, 2 open (1
  mechanism)`, from `--read subagent`, on the commit that ends the round.
  It names every due change and the path of every record due on its own,
  and records that the read covered each at this tree. `--amended` is the
  number of amendments the read led to. `--open` is the number of open
  questions the due changes' design.md files now list, added together;
  `sign` adds each mechanism finding in the reports to it. Without a due change's
  report it signs nothing and exits 3, naming the change. `--read self`
  takes the same reports and writes `read by its author, no subagent: ...`;
- `no read due`, whichever `--read` is given, when no change is due.

`sign` refuses (exit 1) a report with a line that is not part of a
finding, a mechanism finding or a nothing-found line, in the layout
consistency-read.md gives: rewrite or delete each, as its message says, without
changing what any finding says, and sign again. It also refuses a mechanism
finding that lacks a part, names fewer than 3 findings or names one the
report lacks: give the message to the subagent that wrote the report, or
redo the read when it cannot be resumed or you did it yourself.

A value with no read of its own, deferred or `no read due`, ends with the
open counts of the last read of each change the branch adds or edits, added
together, counting a read that named several changes once: as in `read
deferred to the round's end; 1 open (1 mechanism)`, or with nothing when
they come to 0. Some existing commits carry `read by a fresh subagent; ...`
with no change names; since such a value cannot say which changes it
covered, it counts as a last read of every change its commit touched. Every value counts the `evolution`
errors a person chose to keep
([below](#keeping-a-line-the-evolution-check-flags)).

Stage the read's amendments with the rest of the round's last commit,
which may be a code commit: while a change is due, `sign --read subagent`
signs a commit that changes nothing under `openspec/` and records the read
there. If the round's last commit is made but not pushed, undo it with `git reset
--soft HEAD~1`, do the read, and commit again. Never rewrite a pushed
commit: commit the read's amendments as a new commit signed with `--read
subagent`, or, if it amends nothing, record it on an empty commit signed
with nothing staged, as below.

**The hand-back checks.** A hand-back is `gh pr create` (not a draft, unless
it requests a review), `gh pr ready`, `gh pr edit --add-reviewer`, or the
GitHub MCP's equivalents. The hook checks it for a change unread at the
pull request's head on GitHub, so push the read before you hand back:
- Before a shell command holding a hand-back runs, the hook blocks it,
  with the reason, unless the command is in the plain form, the only one
  after which it can tell which pull request was handed back. That form
  is exactly one gh call, the hand-back, not run by another program such
  as `bash -c`, with every word literal: no `$`, backtick or backslash
  outside single quotes, and no `*`, `?`, `[`, `{` or `~` outside quotes.
  Pass a long body with `--body-file`, with a path that has no `~`. The
  command may set no variable (`NAME=value`) except `GH_REPO`, as in
  `GH_REPO=o/r gh pr ready 7`, and may redirect neither standard output
  nor standard error to a file, `/dev/null` or a closed descriptor: gh
  prints the pull request on one or the other, and the hook reads both.
  `2>&1` and `>&2` are fine. Beside the hand-back may stand only `cd`,
  `true`, `sleep`, and `git push`, `git add` or `git commit` with no
  option that prints a diff or runs a command. gh may print no pull
  request, as when it fails, and the hook would then take a pull request
  URL another command printed for the hand-back's. These commands print
  no line the hook reads as one; a diff, or any other command, could. An
  MCP call is always in the plain form.
- Before the call, the hook also blocks a hand-back that names its pull
  request with its repository (its URL, `gh pr ready 7 -R o/r` or
  `GH_REPO=o/r gh pr ready 7`) while a change there is unread.
- After the call, if a change is unread in the one pull request the
  command printed, the hook makes it a draft again, withdraws the review
  requests the call made, and tells you. If the command printed no pull
  request, nothing is checked.
- Where the repository has spec-check's GitHub workflow, it takes back
  every hand-back with a change unread, however it was made: its check
  fails, and the pull request is a draft again.

Either way: do the read, commit with `--read subagent`, push, and hand back
again. Neither the hook nor the workflow sees a hand-back in conversation, so before telling a person
the work is ready, run `sign --read subagent` with nothing staged, to
learn whether a read is due. The result you want is exit 1 with `nothing
waits for its consistency read` on stderr: no read is due. Exit 3 means a
change's read is due, and a signed value means a record's read on its own
is due; either way, throw any value away and do the read first.

**Setting up a repository.** When it has `.github/workflows/`, offer to add
spec-check's workflow with `python3 $SC/spec_check.py setup-ci`, which
writes `.github/workflows/spec-check.yml`. It pins the commit on
shared-skills' main that holds the newest change to both this script and
its template (`ci/spec-check.yml`), so the workflow's steps match the
script each run downloads. setup-ci finds the newest commit that changed
the script and the newest that changed the template. When one has the
other in its history, the pin is that later one. Otherwise, as when the
two came from branches merged separately, the pin is the first commit on
main's first-parent line whose history holds both, usually the merge of
the branch that landed second. setup-ci reads the pin and
template from GitHub, so gh must be installed and signed in. Commit the
workflow file, and
suggest making the `spec-check` check required in the base branch's
protection rules. The workflow's weekly job on the default branch runs
`evidence --publish` (see [Checking the evidence](#checking-the-evidence))
with the `issues: write` permission; it fails only when it cannot write the
evidence issue, and calls no model.

When the repository has `openspec/config.yaml` and its agents write changes
through OpenSpec's workflow skills, offer to merge the `rules:` block of
[openspec-rules.yaml](openspec-rules.yaml) into that file's `rules:`. No
script does it: you edit config.yaml, as the block's header comment says.
OpenSpec shows the rules to the agent writing each artifact, even one that
never loads this skill; they advise, and the checks and the read enforce.
The block changes with spec-check, so whenever you set up a repository whose
config.yaml already holds it, or rerun setup-ci there, compare its rules
with this file's. Where they differ, replace the rules merged last time:
the merge appends them, so they are the last entries of each of
config.yaml's lists.

Without OpenSpec 1.16.1 or later, `sign` still signs an unstacked change,
and the value says `show, validate and archive not run (install OpenSpec
1.16.1 or later)`; it refuses a stacked one. For work in progress, skip
`sign` and write the value yourself: `skipped (<reason>)`. A skip note
records no read.

Commit once, carrying the trailer of every installed skill that asks for
one, such as Prose, Bug-hunter and Spec-check, each as a `--verified-value`
family: the script that verifies it, its key, and its value (for
spec-check, the text after `Spec-check: `). The example uses bug-hunter's
commit script, `$BH`, and prose's scripts directory, `$S`, which their
SKILL.md files locate; after the `--` come bug-hunter's own arguments: the
message file, its `Bug-hunter:` value, and the co-author.

```sh
"$BH" --verified-value "$S/verify-staged.sh" Prose "✓ 4d593e935186:9138830a72a2" \
      --verified-value "$SC/verify-staged.sh" Spec-check "✓ 4d593e935186 0 errors, 1 checks; validate passed; read by a fresh subagent: keep-action-log; 3 amended, 1 open" -- \
  -F msg.txt "skipped at triage (spec only, no code)" "<co-author>"
```

For the empty commit, pass `--allow-empty` first: `"$BH" --allow-empty
--verified-value ... -- -F msg.txt "skipped at triage (no change)"
"<co-author>"`.

Without bug-hunter, call the library directly with the same families (and
`--allow-empty` among its options for an empty commit):
`$SC/../../../lib/commit-trailer/commit-with-trailers.sh <families>
--co-authored-by "<co-author>" --message-file msg.txt --`.

Sign after prose's rewrite is staged: staging anything after signing changes
the tree, and the commit script refuses the stale value.

The commit hook reports a commit that changes `openspec/` without a valid
`Spec-check:` trailer, and never one that changes nothing under `openspec/`.

### Keeping a line the evolution check flags

The same words can describe behaviour ("Each new vote amends the
decision.", in a spec for a voting system), so an `evolution` error can be
wrong. When you believe one is, don't reword the line; a person decides.

1. Ask a person one question per line through your host's interactive
   picker (in Claude Code, the `AskUserQuestion` tool): show the line, the
   error, and why you think it is not history, with two options. "Fix it":
   restate the line as what holds now and restage. "Keep as is": the line
   stays as written.
2. Add an entry for each kept line to the kept file, and stage it: the
   change's `openspec/changes/<name>/.spec-check-kept`, or for a line in a
   decision record, `.spec-check-kept` beside the record, whether or not an
   open change touches the capability. Committed with your branch, it shows
   a reviewer who runs `check` the line as kept, not as an error. An entry
   names the file, relative to the kept file's folder, and quotes the
   flagged line between `«` and `»`:

   ```text
   design.md: «The spec narrows the decision.» kept (asked): compares the spec with a decision, not history
   ```

   The quote is the whole line without its indent, copied from the file,
   since the error cuts long lines short; runs of spaces or tabs count as
   one space. The entry keeps every `evolution` error in that file whose
   line has that text, so it lapses only when the line changes. Blank lines
   in the kept file are skipped. `(asked)` is your statement that a person
   answered; the script cannot check it.
3. Sign. The kept errors no longer fail the run, and the value counts them:
   `Spec-check: ✓ <tree> 0 errors, 1 checks, 1 evolution kept; ...`, so
   the override shows in git.

A `kept` error is an entry not in that form, with no reason, or quoting
the same line as an earlier entry; one that matches an `evolution` error but
lacks `(asked)` (see *When you cannot ask*, below); or an unreadable kept
file. An entry whose line changed or is gone keeps nothing and is a `kept`
check, with or without `(asked)`: remove it, and if the new text is still
flagged, ask about it. `openspec archive` moves a change's kept file into
`openspec/changes/archive/` with the change, where spec-check does not read
it. Editing a kept file makes the same read due as editing the change or
record beside it.

**When you cannot ask** (you are a subagent or a background job, or your
host has no picker), don't commit. Write each entry you would keep without
`(asked)`, as `<file>: «<line text>» kept: <reason>`, stage it, and run
`sign`: its refusal names each such entry with the errors it matches and
your reason. Leave the change staged and put that refusal, whole, in your
result. Whoever receives it asks the person, adds `(asked)` to each entry
kept, fixes the other lines and deletes their entries, and signs again.

## Current-state passes

When a hook prints `current-state pass due for: ...`, read
[current-state.md](current-state.md) and follow it.

## Report

Say, in this order: the mechanical result (errors fixed, checks judged, the
`openspec archive` and `openspec validate` results), who did the consistency
read and which changes it covered, or that it is deferred to the round's
end, the findings and what each became (amended, open question, reported to
another change), each mechanism finding and whether the change simplified
the mechanism, kept it on evidence, or left it open (naming the issue
for one you merged past), and anything not checked.
