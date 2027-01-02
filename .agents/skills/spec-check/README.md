# spec-check

spec-check is a review aid for OpenSpec changes at the spec stage, before any
code exists. The slow part of reviewing a spec is holding every other spec in
mind. spec-check does that part, so you only judge whether the rules are the
right ones.

> Agent instructions: [SKILL.md](SKILL.md).

## What you get

When an agent works on anything under `openspec/`, it:

1. **Runs the mechanical checks** in `scripts/spec_check.py` before every
   commit:
   - a requirement with a SHALL or MUST and no scenario;
   - a scenario with no WHEN or THEN;
   - the same rule stated under two requirements;
   - a `path:line` citation whose line is on neither the base branch nor
     the change;
   - what `openspec archive` would refuse: an ADDED requirement whose name
     the specs already have, a RENAMED onto a taken name, a MODIFIED that
     drops a scenario. `check` archives the change into a scratch copy of
     your specs to find out;
   - a requirement written out under `## RENAMED Requirements`, whose text
     the archive drops;
   - a line recording how the change got to its shape, such as "amending
     decision 79" or "(Adam, 2026-10-21)". The agent removes it; when the
     line is not history, the agent asks you, and only your answer keeps
     it. A kept line is recorded in a `.spec-check-kept` file, in the
     change's folder or, for a decision record's line, beside the record,
     committed with it, which quotes the line's text. Anyone who
     runs `check` on the change sees the line as kept, not as an error;
   - a requirement holding more than its SHALL statement and one *because*
     sentence (a check, never a failure);
   - a requirement whose text passes 400 of the 500 characters OpenSpec
     allows, or a new requirement title past 60 characters (checks, so the
     agent splits the requirement or shortens the title before the limit
     forces it to cut words). With no change named, `check` reports these
     only for the changes the branch edits;
   - a decision record (below) that departs from its form, names a path
     that does not exist, or gives a Rationale entry for a requirement
     neither in force nor added by an open change, or for one an open
     change removes or renames away;
   - a delta for a capability whose only spec is in a referenced store. A
     store is another OpenSpec root, usually another repository, listed
     under `references:` in `openspec/config.yaml`. Modifying, renaming or
     removing a requirement of such a capability is an error, since a
     change here never reaches the store's spec. Adding one is a check,
     since it creates your repository's own spec of that name, which may
     be what you meant;
   - a referenced store it cannot read, such as one not registered on
     this machine (a check).

   It also runs `openspec validate --strict` and includes what it reports,
   such as a misspelt section title or a section the archive drops.

   A **stacked change**, one that applies on top of another open change, says
   so in its proposal with a line such as `Builds on: seat-files
   (adamstallard/igor#171)`. It names only the changes it builds on
   directly, and `check` follows those changes' own lines to find the rest.
   The checks then run against main plus all of these, its dependencies.
   `check` reads each from its pull request. It archives the open ones, each
   after the changes it builds on, into a scratch copy of your specs with
   `openspec archive`.

   A dependency your branch has already archived is not archived again, even
   while its pull request is open, and `check` says to remove your
   `Builds on:` line for it. When a dependency's pull request has merged but
   your branch has not archived it, `check` looks for its change under
   `openspec/changes/`. If the change is still open there, `check` archives
   it like any open one. If not, `check` names the branch to merge into yours
   to get it.

   The stacked change fails as `drift` when it edits a requirement its
   dependency has since renamed or removed, and as `archive` when `openspec
   archive` refuses any part of it on top of its dependencies, such as an
   ADDED of a name a dependency already adds. A sentence the stacked change kept
   after its dependency reworded it gets a `drift` check, which quotes both
   texts for you to judge. A dependency that cannot be read fails the check
   with a `stack` error. When a duplicate matches a main requirement that
   an open pull request removes or renames, the error suggests the
   `Builds on:` line to add.
2. **Has a fresh subagent read the change** against every spec, the
   decision records of the capabilities it touches, the records whose
   *Paths* name a file it changes, the specs and records of each store
   your repository references,
   every other open change, every open pull request touching the same
   specs, and your architecture docs. It reports a change that brings back
   an approach a record rejects, or breaks a constraint one records, and a
   record entry that repeats a requirement. Findings come with quotes from
   both sides. The read
   runs once per review round: the agent's work between two hand-backs to
   you for review. A push does not end a round. The read runs before the
   hand-back that ends it. When a pull request is handed back without
   the read, a hook, and in a repository with Actions a GitHub workflow,
   makes it a draft again and withdraws its review requests.
3. **Fixes the spec itself.** A question only you can answer goes into
   design.md's *Open Questions*, not into a pull request comment.

A decision goes in a requirement and its scenario. One no test can check
goes in a capability's decision record, described in the next section,
when it has evidence, and is not written down when it has none. design.md
holds only open questions, each deleted once answered: questions for you,
and facts waiting on a measurement task in tasks.md. proposal.md is a stub
whose *Why* and *What Changes* are written once and never kept current, so
no agent builds from it. `check` gives an error for a line recording how a
decision was amended.

### Decision records

Each capability can have a **decision record**, by default
`openspec/specs/<capability>/decisions.md` beside its spec. It holds what no
test can express: the evidence for why a rule exists, or why an alternative
lost. Its entries are constraints no test can check, such as a cost policy
or a choice of tool; rejected alternatives no test can catch; and, in a
*Rationale* entry named after a requirement, the reason for that
requirement. Every entry needs evidence: a failure (the incident itself,
linked), a measurement or an outside fact, and a Rationale entry without it
is an error. A short evidenced reason is still a Rationale entry; a
requirement's one *because* sentence only orients. Whatever a test can
express, including a rejection a test can check, is written as a
requirement with a scenario instead, and a record never repeats what a requirement or its
scenario already states. Each entry has a fixed form, with the files or
areas a constraint or rejection governs under *Paths*; SKILL.md, *Decision
records*, gives it.

**Checking the evidence.** A cited page can vanish, and cited code can
change, while the decision it supports stands.
`spec_check.py evidence` checks each piece of evidence as the record
format separates them: each *Evidence* line of a Rationale entry, each
*Lost because* line of a Rejected entry, and each part of a Constraint's
single *Evidence* line between semicolons. It reports each piece in
one of four groups:

- **failed**: a link names something gone, such as a page that answers
  `404`, or a file link whose file no longer exists;
- **needs a read**: the piece cites code at a commit, by a GitHub URL or
  by a file link right after `at <commit>`, and the file differs from
  today's: in this repository's checked tree, or on the other repository's
  default branch. A GitHub URL whose file is gone today also needs a read,
  since the URL still shows the cited version. A person or a consistency
  read must reread the piece;
- **not checked**, with why: a page refused the request, such as with
  `403`, or the piece holds no link it reads. It reads only bare `http(s)`
  URLs and Markdown links `[text](target)`;
- **holding**: every link resolved and no cited code changed. These are
  counted only; whether each source still says what its entry claims is
  for the consistency read, which reads the sources.

Besides its group, each piece holding a date written `YYYY-MM-DD`, such as
when a measurement ran or a page was read, also goes on a recheck list,
oldest first: the command reruns nothing, so what the piece measured or
read may no longer hold. A consistency read reports the piece as worth
rechecking when its cited page or code, or a tool its measurement ran, has
changed since that date. `--capability` checks one record, and `--entry` one
entry. With `--publish` it writes the report to one GitHub issue in the
repository, the evidence issue, which it finds by a marker or creates, and
comments there when a piece newly fails or newly needs a read. The GitHub
workflow (see *The GitHub workflow*, below) runs `--publish` once a week.

A pull request edits the record directly, beside its change, so you
review the real diff. `check` reads the lines it changes as it reads a
change, and the fresh subagent reads the edit with the change touching that
capability, or on its own when none does. OpenSpec never touches the file,
so `openspec archive` works as usual.

Each commit that changes `openspec/` carries a `Spec-check:` trailer, such as
`Spec-check: ✓ 4d593e935186 0 errors, 2 checks; validate passed; read by a
fresh subagent: keep-action-log; 3 amended, 2 open (1 mechanism)`. The hash is the tree the
checks ran on, so staging anything afterwards breaks it. The end names the
changes, and any record read on its own, that the round's read covered at
that tree; a change is read again only
once it differs from that tree. The open count adds the open questions in
the changes' design.md files to the read's mechanism findings. A mechanism
is a set of requirements serving one purpose, reported when the read finds
it behind 3 or more of its findings. Later reads report it again until the
change is simplified or a decision record entry gives evidence for keeping
the mechanism. A person's choice to keep it is not evidence. A commit inside a round ends `read deferred to the round's end`
instead, followed by the open counts of the last reads of the changes the
branch touches, added together, such as `; 2 open (1 mechanism)`, when
they are not 0. "read by its author, no subagent" means no fresh reader was
available. When a person kept a flagged line (one recording how the change
got to its shape) as written, the value adds a count after the checks, such
as "1 evolution kept", on any commit, inside a round or at its end.

**What it proves.** The trailer proves the mechanical checks passed on exactly
what was committed. It does not prove a fresh subagent did the read: it
records who the agent says did. Likewise, an "evolution kept" count
records that the agent says a person approved each kept line; it does not
prove it.

## Setup

Install it by asking your agent: "Install the spec-check skill". Installing
turns on its hooks (see below).

spec-check reads the requirements of every spec and change through the
OpenSpec CLI only, so it needs OpenSpec 1.16.1 or later on `PATH` (`npm
install -g @fission-ai/openspec`). With no `openspec` on `PATH`, or one
older than 1.16.1, the checks on requirements are reported as not run.

If `openspec/config.yaml` lists stores under `references:`, register each
one on your machine with `openspec store register <path> --id <id>`, where
`<path>` is your copy of the store and `<id>` is its name under
`references:`, so spec-check can read it. It reads the store's files as they are on disk and
never fetches them.

Nothing else needs setting up per repository. To keep decision records somewhere
other than beside each spec, write `openspec/spec-check.yaml` with one line:

```yaml
decision-records: openspec/decisions/<capability>/decisions.md
```

The path must be under `openspec/` but not under `openspec/changes/`, hold
`<capability>` as a folder of its own, and end in a fixed `.md` file name.
spec-check reads every file the path matches as a record, with
`<capability>` matching any name. These rules keep ordinary docs out: a
path that breaks them, such as `openspec/docs/<capability>.md`, would
match every doc in `openspec/docs/`, and `check` would report `record`
errors in each one.

If your agents write changes through OpenSpec's workflow skills, you or your
agent can merge the `rules:` block of [openspec-rules.yaml](openspec-rules.yaml)
into `openspec/config.yaml`, as the file's header comment says. OpenSpec then
shows those agents spec-check's rules for decision records while they write
each proposal, spec and design. The block changes with spec-check, so merge it
again after updating spec-check.

## Examples of what to say

> "Check this spec before you commit."
> "Cross-check the scope-check change against the other open changes."
> "Review spec PR 212."

Or run the checks yourself:

```bash
python3 ~/.agents/skills/spec-check/scripts/spec_check.py check              # every open change
python3 ~/.agents/skills/spec-check/scripts/spec_check.py check my-change
python3 ~/.agents/skills/spec-check/scripts/spec_check.py check --ref origin/spec/my-change my-change
```

`--ref` reads a branch without checking it out. Citations are checked
against `origin/HEAD` (then `origin/main`, then `main`); `--base` changes it.

## The hooks

spec-check has two hooks, and a GitHub workflow for repositories that use
Actions.

- **The commit hook.** After each shell command, it looks for new commits
  that change `openspec/` and reports any without a valid `Spec-check:`
  trailer. A commit that changes nothing under `openspec/` is never
  reported. Only `openspec/` at the repository root counts. It never
  blocks. It also asks for a current-state pass, which updates docs that
  still describe an earlier state, by printing `current-state pass due
  for: ...`. It prints this for any commit that archives a change, and for
  a commit that adds a file under a `src/` directory, at any depth, on a
  branch that adds or edits an open change. current-state.md says what to
  do then.
- **The hand-back hook.** A hand-back is `gh pr create`, `gh pr ready`,
  `gh pr edit --add-reviewer`, or the GitHub MCP server's calls that do
  the same; a draft created without a review request is not one. Before
  a shell command holding a hand-back runs, the hook blocks it unless the
  command is in the plain form: one gh call, every word literal (no
  variable, substitution or glob), no output redirected to a file or
  `/dev/null` (`2>&1` is fine), and in the same command line nothing but
  `cd`, `true`, `sleep`, or `git push`, `git add` or `git commit` with
  options that print no diff. The hook learns which pull request was
  handed back from the pull request URL the command prints, and those
  commands print no line it would take for one. The block names the
  reason and the plain form. An MCP call is always in the plain form.
  The hook then checks the pull request at its head on GitHub for a
  change edited after its last consistency read (an unread change). A
  call that names both its pull request and its repository, by the pull
  request's URL, or by its number or branch with `-R` or `GH_REPO`, is checked
  before it runs, and blocked if a change is unread. Any other call can
  only be checked after it runs, through the pull request its output
  prints: if a change is unread there, the hook makes the pull request a
  draft again, withdraws the review requests the call made, and tells the
  agent to do the read. If the output prints no pull request, nothing is
  checked. A hand-back in conversation, with no such call, is not seen,
  so a head commit signed with the read deferred keeps its `read deferred
  to the round's end` trailer, showing the read never ran. The hook keeps fetched commits in `~/.cache/spec-check/pulls/`,
  without file contents.

If your install still wires a `proposal-hook.sh` from an earlier
spec-check, the next `install` or `enable-hook` removes it, and until then
`skills.py doctor` lists it as `STRAY`. To turn both hooks off:

```bash
python3 ~/.agents/skills/manage-skills/scripts/skills.py disable-hook spec-check
```

### The GitHub workflow

Where a repository uses GitHub Actions, the workflow is the check that
holds: it sees every hand-back, whoever or whatever made it, including a
person on the web page or an Igor (an agent run by igor). When a pull
request is opened ready,
reopened, marked ready, or sent for review with a change unread at its head,
the `spec-check` check fails, the pull request becomes a draft again, and
the review request is withdrawn. A push with a change unread only fails the
check.

```bash
python3 ~/.agents/skills/spec-check/scripts/spec_check.py setup-ci
```

writes `.github/workflows/spec-check.yml`. Each run of that workflow
downloads `spec_check.py` from GitHub at the commit the file pins.
setup-ci finds the newest commit on shared-skills' main that changed
`spec_check.py` and the newest that changed the workflow template,
`ci/spec-check.yml`, which setup-ci copies into the file. The pin must
hold both changes, because setup-ci copies the template as it stands at
the pin, and the workflow's steps must match the script each run
downloads. When one of the two commits is in the other's history, the
later one holds both and is the pin. Otherwise the two commits came from
branches merged separately, and neither holds the other's change. The
pin is then the first commit on main's first-parent line whose history
holds both commits, usually the second merge. setup-ci reads the pin and the template from GitHub with gh, so it
needs gh installed and signed in, but no clone of shared-skills.
`--sha <commit>` pins another commit on main instead, and `--force`
replaces an existing workflow. Commit it, then make `spec-check` a
required check in the base branch's protection rules, so a pull request
with an unread change cannot merge. The workflow needs `pull-requests:
write`, which it declares; a fork's pull request gets a read-only token, so
there it fails the check without making a draft.

The workflow also has a weekly job, on the default branch, that runs
`evidence --publish` and keeps the evidence issue current. It needs
`issues: write`, which it declares. It fails only when it cannot write
the issue, never because pieces of evidence failed, and it calls no
model. GitHub disables a scheduled workflow after 60 days with no commit
or other activity in the repository; the weekly job then stops until
someone re-enables it on the repository's Actions tab.

**To update the pin** after shared-skills changes the script or the
template, run `setup-ci --force` and commit the result. `--force` replaces
the whole file, discarding any local edit.

## JSON for programs

A program that runs spec-check reads `sign --json` and `records --json`,
never the text, which is written for people and may change its wording at any
time. Both print one JSON object on stdout; text for people goes to stderr.

```sh
python3 spec_check.py --json-version                      # prints 1
python3 spec_check.py sign --json --read subagent [--report <name>=<file>]...
python3 spec_check.py records --json <change>
```

**Check the version first.** A spec_check.py without this JSON exits 2 for
`--json-version`. The number, also in each object's `version`, goes up when a
field is removed or changes meaning, or when a field with a fixed set of
values, such as `outcome`, gains one. Ignore fields you don't know: a new
field doesn't raise it.

**An empty stdout means there is no answer:** the exit code is 2, and stderr
says why. The command line could not be parsed, or `records` could not run.

### sign --json

```json
{
  "version": 1,
  "outcome": "reads-due",
  "message": null,
  "trailer": null,
  "value": null,
  "reads": [
    {"kind": "change", "name": "cache", "path": "openspec/changes/cache", "deleted": false},
    {"kind": "change", "name": "other", "path": "openspec/changes/other", "deleted": false}
  ],
  "reports": [
    {
      "name": "cache",
      "file": "/tmp/read-cache.txt",
      "status": "accepted",
      "problems": [],
      "findings": [
        {"kind": "finding", "number": 1, "item": "4", "text": "Finding 1 [4] openspec/changes/cache/specs/cache/spec.md:9\n  Change: «…»"}
      ],
      "unanswered": [17, 18]
    }
  ],
  "errors": [
    {"path": "openspec/changes/other/specs/other/spec.md", "line": 3, "severity": "error", "kind": "no-scenario", "message": "…"}
  ]
}
```

| `outcome` | Exit | Meaning |
| --- | --- | --- |
| `could-not-run` | 2 | `message` says why |
| `no-trailer-needed` | 1 | Nothing is staged under `openspec/`, and either no read is due or the call has `--read deferred` |
| `reads-due` | 3 | With `--read subagent` or `self`, a change due a read has no report |
| `report-refused` | 1 | `sign` refuses a report; its `problems` say why |
| `errors` | 1 | A check found an error |
| `signed` | 0 | `trailer` is the line for the commit message, and `value` the part after `Spec-check: ` |

When several things stop `sign`, `outcome` is the first of them in the
table's order. The lists show them all:

- **`reads`**: every change and decision record due a read, with the `kind`
  `change` or `decision-record`. A record is listed only when no open change
  touches its capability. It needs no report, so `sign` can answer `signed`
  while `reads` still lists that record. `name` is what `--report` takes: a
  change's name, or a record's path. `path` is the change's folder or the
  record's file, from the repository's root. `deleted` is true for a record
  the branch deletes.
- **`errors`**: every error, as `check --json` gives it. `severity` is always
  `error`.
- **`reports`**: each `--report`, with its `status`: `accepted`, `refused`, or
  `not-due` when nothing of its name is due a read, and then `sign` does not
  read its file. Each of `problems` has a `message` and a `kind`: `layout`, for
  a line that whoever runs `sign` corrects in the report; `form`, for a
  mechanism finding, an entry headed `Mechanism <n>`, that only the subagent
  that wrote the report can correct; `file`, for a file that is empty or
  cannot be read.
- **`findings`** of a report: its findings, with the `kind` `finding`, and its
  mechanism findings, with the `kind` `mechanism`, in the report's order.
  `number` is the one in the heading. `item` is the checklist number in the
  heading, or `evidence`, as a string; it is null for a mechanism finding.
  `text` is all the finding's lines, unchanged.
- **`unanswered`** of a report: the numbered checklist items it says nothing
  about. `sign` accepts such a report, though its read may have stopped half
  way, so check that this list is empty. It leaves out the evidence step, the
  part of a consistency read that checks the links in decision records, since
  that step has no checklist number.

`findings` and `unanswered` are null for a report whose file was not read.

With `could-not-run`, `reads`, `reports` and `errors` are empty, even when a
read is due.

`sign --json` goes on after a missing or refused report to find every error.
When it then finds that it cannot run, as with a `--base` that does not exist,
it exits 2, where the same call without `--json` has already stopped at the
report and exited 3 or 1.

### records --json

```json
{"version": 1, "records": [{"path": "openspec/specs/cache/decisions.md", "why": "the change touches cache", "store": null}], "incomplete": []}
```

`records` lists the files the change's consistency read is given. `why` is the
reason each is listed, and `store` the id of the referenced store that holds
it, or null for a file of this repository. A store's file has an absolute
`path`.

`incomplete` has a message for people about each thing that left files out of
`records`:

- a referenced store that cannot be read;
- with a store referenced, an OpenSpec that is missing or too old, or whose
  `openspec doctor` fails, so that no store was read;
- no merge base with the base branch, so that no record was matched by its
  *Paths* line.

### Names

Each `name` and `path` is exactly the name git holds, never the escaped form
git prints for some names. Without `--json`, `check`, `sign`, `records` and
`ci` print a control character in a name as an escape, such as `\n` for a
line break.

With `--read subagent` or `self`, `sign` gives a `name` error for a change or
record due a read whose name holds anything but the letters `a` to `z` and
`A` to `Z`, the digits `0` to `9`, `-`, `_`, `.` and `/`. Renaming it
clears the error.

## Troubleshooting

- **`not run: install OpenSpec 1.16.1 or later`.** The `openspec` CLI is
  not on `PATH`, or is older than 1.16.1. The requirement checks, validation
  and the archive did not run; citations and the `renamed-block` scan did.
  A stacked change also gets a `stack` error, since its dependencies are read
  and archived with the same CLI. Install or update OpenSpec (`npm install -g
  @fission-ai/openspec`) and run it again.
- **An `archive` error quotes `openspec archive`.** The change would not
  archive onto the specs it is checked against. OpenSpec reports one
  refusal at a time, so fix it and run `check` again.
- **A citation is reported missing, but the file exists.** The check reads
  the base branch (`origin/HEAD`, then `origin/main`, then `main`) and the
  change's own copy of the file (the working tree, the branch named with
  `--ref`, or the staged files when signing), and the file is in neither at
  that line. If the change
  targets another branch, pass `--base`.
- **A change is due for a read, though it was read before.** The read is
  found from `Spec-check:` trailers in the branch's history. A rebase or
  squash that drops the commit carrying it, a trailer typed by hand whose
  tree is not its commit's, or a read more than 1,000 commits back leaves
  none, and the change is due again.
- **The hand-back hook blocks, and nothing is left to commit.** The read
  is recorded on a commit. When the read amended nothing and every edit is
  already pushed, the agent makes an empty commit carrying the trailer,
  passing `--allow-empty` first to bug-hunter's commit script (SKILL.md,
  *Commit*).
- **The hand-back hook blocks after the read.** It judges the pull
  request's head on GitHub, not your local branch: push the commit carrying
  the read, then hand back.
- **The agent cannot make the trailer.** `spec_check.py sign`, which prints
  the `Spec-check:` line, refuses while errors remain, and prints them. For
  work in progress, the agent commits with `Spec-check: skipped (<reason>)`.
- **A `stack` error quotes `openspec archive` refusing a dependency's
  deltas.** The dependency does not fit your specs, even after the dependencies
  before it are added to them: a requirement it modifies or renames is not there, a
  name it renames to is taken, or it leaves out a scenario another
  dependency added. Usually its own proposal lacks a `Builds on:` line, or
  your branch is behind main. Two dependencies, neither building on the
  other, may also fit in only one order: list both in your proposal, in that
  order.
- **A `stack` error says a dependency cannot be read.** `check` reads each
  dependency's pull request with `gh` and fetches it with `git`, so it needs
  both, signed in, and the network. Fix that and run it again. When your
  proposal does not name the dependency, the error names the changes whose
  lines led to it; fix a wrong line in the proposal that holds it. Until a
  run can read every dependency, it does not check the change for duplicates
  or drift.
- **`check` says every delta a dependency holds is already in the specs it
  is applied to, or that your tree has already archived the dependency.**
  Those specs are your branch's, plus the dependencies before this one.
  This does not fail the run. Delete the line in your proposal that names
  the dependency. If the message lists `Builds on:` lines from the
  dependency's own proposal, add to yours each one that leads, directly or
  through other changes, to a requirement yours modifies, removes or renames:
  without the deleted line, `check` may no longer find it.
- **`check` says some of a dependency's deltas are already in the specs it
  is applied to.** `check` skipped those and applied the others; the
  message lists both. This does not fail the run. Usually there is nothing
  to do: another change has made part of the same edit.
- **A `stack` error says that following `Builds on:` lines leads back to a
  change.** The changes it names build on each other in a loop, so no order
  fits them. One of them must drop its line for the next.
- **A `stack` error says a dependency has merged, but this branch does not
  hold its result.** Your branch has the dependency's change neither under
  `openspec/changes/` nor in its archive. Usually it is behind: merge the
  branch the error names into yours. That is the default branch, unless the
  dependency's pull request merged into another pull request's branch. In
  that case, merge the other pull request's branch, or wait until it has
  merged into the default branch and then merge the default branch. If the
  change was folded into another one or removed without being archived,
  merging brings nothing: delete the `Builds on:` line the error names. When
  that line is in another change's proposal, the error says which one, and
  what to do if that change's pull request is no longer open.
- **`check` says a merged dependency's deltas here differ from its pull
  request's.** This is a check, and does not fail the run. Your branch has
  the change open with other text, and the run used the pull request's. If
  your branch is behind the default branch, merge that. If a later pull
  request edited the change, name that one in your `Builds on:` line.
- **`check` says a dependency replaces or removes requirement text from an
  earlier one, without building on it.** The earlier dependency's version of
  that requirement is left out. Check that the later one's text includes what
  your change needs, or ask its author to stack it on the earlier one.
- **`check` says a pull request holds no change of that name.** The
  `Builds on:` line names the wrong change or the wrong pull request.
- **A `record` error says a path in *Paths* matches nothing.** The
  file or directory moved or is gone. Fix the path, or delete the entry
  if it no longer governs anything. While an open change touches the
  capability it is only a check, since the change's implementation may add
  the file.
- **`check` says it cannot read a pull request's full file list.** `gh`
  lists only the first 100 files, and reading the rest from GitHub failed.
  Check that `gh` is signed in and run it again.

## Benchmark

[bench/](bench/README.md) measures what a run costs and what it catches. Rerun it before and after changing SKILL.md or consistency-read.md.
