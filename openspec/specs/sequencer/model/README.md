# TLA+ model of the order's issue

`Sequencer.tla` models everything that writes the order's issue:

- **Workflow runs**, which share one concurrency group.
- **Sessions**. Where the default branch holds the workflow, a session's
  `publish` writes nothing: it dispatches the workflow, carrying its own
  model step's edges file where it ran one. Without the workflow,
  sessions write the issue themselves.
- **A Sequencer Igor**, which writes nothing itself. While the issue
  carries `sequencer: check code`, it checks the pair of changes and
  dispatches an edges file to the workflow.

A run that writes reads the issue, reads the repository, computes, then
writes the issue, the label and one item's block, as separate steps. Pushes, merges, new changes, cycle changes, the issue
filling up, the date changing and other writers can fall between any two
steps.

An issue event, a comment, a push to the default branch, a dispatch and
a new date start a workflow run. No pull request event
does, so a push to a pull request's branch and a new pull request's
change start none. A cycle change or the issue filling up can come either
way: through an issue, which starts a run, or through a pull request,
which starts none.

The model leaves out what does not interleave:

- It has two changes, so one pair; a pair's state depends only on its two
  changes. The two stay in two pull requests. Two changes of one pull
  request become a pair when it splits, and *A pair split from one pull
  request is unchecked* keeps that pair unchecked: a run reads both
  changes under one pull request in the legend, and a lost update can
  only bring back that older legend.
- A change's hash is a version that only grows.
- The record's row forms are not modelled; one pair needs one
  `unchecked:` row.
- Text outside the `sequencer:begin`/`sequencer:end` markers is not
  modelled, since each write rereads it and keeps it.

## Invariants: the reviewer's checklist

The record's legend gives each change's hash at the time the record was
written. Three invariants hold only once the runs settle and the
repository is as the last run read it: no run is in progress or waits,
and nothing has changed without starting a run since the last event that
started one. They are `UncheckedNeverPresentedAsChecked`,
`LabelExactlyWhileUnchecked` and `BlockAgreesWithOrder`. They hold where
the workflow exists, because only its runs write, so the last write is a
workflow run's, made from a read of the repository as it is. A
repository change that starts no run leaves the order as the last run
left it until the next run. TLC shows that
`UncheckedNeverPresentedAsChecked`, checked whenever no run is in
progress or waiting, fails after such a change.

| Invariant | Requirement it proves | What it says |
|---|---|---|
| `NoFalseChecked` | *A checked pair is kept while both its changes are unchanged*; *The script rereads a body just before writing it* | Whichever writer wins, a pair counted as checked was checked by a model step at exactly the legend's two hashes. A lost update can only turn a checked pair back to unchecked, which costs a re-check. |
| `CodeEdgeOnlyFromCheck` | *A checked pair is kept while both its changes are unchanged* | A code edge exists only for a checked pair, and is the edge the check at those hashes found. |
| `UncheckedNeverPresentedAsChecked` | *A checked pair is kept while both its changes are unchanged*; *A full order's issue keeps the last order, marked out of date* | Once the runs settle and the repository is as the last run read it, an order lists the current hashes and counts the pair as checked only where those hashes were checked. A last order kept under the out-of-date line is exempt from both. An issue that is not full has no out-of-date line. |
| `LabelExactlyWhileUnchecked` | *With an Igor, the workflow labels the order's issue for the model step* | Once the runs settle and the repository is as the last run read it, the label is present exactly while the order leaves the pair unchecked, and never on a full issue. |
| `BlockAgreesWithOrder` | *Each item's body carries a block saying what it waits on* | Once the runs settle and the repository is as the last run read it, the block of the one item the model holds agrees with the order's issue. It need not agree with a last order kept under the out-of-date line, since a run that reads the issue as full writes no block. |
| `FailedMarkOnUncheckedRow` | *With an API key, a pair whose call failed waits for a revision or the next day* | A ` failed` mark sits only on an unchecked row, dated no later than today. |
| `FailedCallRetriedOnceADay` | the same | A failed call is not repeated at the same hashes on the same day. |
| `SinceNeverMovesForUnchangedCycle` (a property of each step, not of each state) | *A cycle's mark says how and since when it is ordered*; *A cycle override is read from the order's issue*; *Where the workflow exists, a session's publish dispatches it* | A write that keeps a cycle's members keeps its `since` time. It holds only where no session writes the issue itself, since two sessions writing at once can each stamp their own time. |

## Configurations

Each `<Name>.cfg` sets the constants for the module `<Name>.tla`, which
only extends `Sequencer`. Each configuration checks only what its model
step can break: the label exists only with an Igor, and ` failed` marks
only with an API key.

All five check `TypeOK`, a type check, and `NoFalseChecked` and
`CodeEdgeOnlyFromCheck`. The four with the workflow also check
`UncheckedNeverPresentedAsChecked`, `BlockAgreesWithOrder` and the
property.

| File | Workflow | Sessions | Model step | Also checks |
|---|---|---|---|---|
| `GroupIgor.cfg` | yes | none | an Igor | `LabelExactlyWhileUnchecked` |
| `GroupApi.cfg` | yes | none | API key | both failed-call invariants |
| `SessionIgor.cfg` | yes | one, dispatching | an Igor | `LabelExactlyWhileUnchecked` |
| `SessionApi.cfg` | yes | one, dispatching | API key | both failed-call invariants |
| `NoWorkflow.cfg` | no | two, writing | a session's own | nothing more |

Without the workflow, nothing runs after an event, so the order can lag
the repository and the invariants that hold once runs settle are not
checked. Two sessions writing there can also lose an update. TLC finds
one that breaks `SinceNeverMovesForUnchangedCycle`, which
`NoWorkflow.cfg` therefore leaves out: when both sessions read the issue
before the cycle was listed, each stamps its own minute as the cycle's
`since` time, and the later write wins with the later time. An override
counts only when posted after the `since` time, so a writer's `#<n>
first` comment posted between the two times stops counting. The
sequencer's decision record accepts that cost.

## Running TLC

The `tlc` job in `.github/workflows/checks.yml` runs every configuration
with `tla2tools.jar` 1.7.4, pinned by its SHA-256. To run one locally:

```
java -cp tla2tools.jar tlc2.TLC -deadlock -workers auto -config GroupApi.cfg GroupApi.tla
```

`-deadlock` turns off deadlock checking: the model bounds how many events
happen, and once they run out every run ends with no next step.
