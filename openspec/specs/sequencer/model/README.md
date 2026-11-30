# TLA+ model of the order's issue

`Sequencer.tla` models everything that writes the order's issue:

- **Workflow runs**, which share one concurrency group.
- **Sessions**, which publish outside that group.
- **A Sequencer Igor**, which writes nothing itself. While the issue
  carries `sequencer: check code`, it checks the pair of changes and
  dispatches an edges file to the workflow.

A workflow run or a session's run reads the issue, reads the repository,
computes, then writes the issue, the label and one item's block, as
separate steps. Pushes, merges, new changes, cycle changes, the issue
filling up, the date changing and other writers can fall between any two
steps.

The model leaves out what does not interleave:

- It has two changes, so one pair; a pair's state depends only on its two
  changes.
- A change's hash is a version that only grows.
- The record's row forms are not modelled; one pair needs one
  `unchecked:` row.
- Text outside the `sequencer:begin`/`sequencer:end` markers is not
  modelled, since each write rereads it and keeps it.

## Invariants: the reviewer's checklist

The record's legend gives each change's hash at the time the record was
written. Three invariants hold only once the runs settle, meaning no run is
in progress and none waits: `UncheckedNeverPresentedAsChecked`,
`LabelExactlyWhileUnchecked` and `BlockAgreesWithOrder`. They hold because
a session's edit to a body starts a workflow run, so the last write is
always a workflow run's, made from a fresh read.

| Invariant | Requirement it proves | What it says |
|---|---|---|
| `NoFalseChecked` | *A checked pair is kept while both its changes are unchanged*; *The script rereads a body just before writing it* | Whichever writer wins, a pair counted as checked was checked by a model step at exactly the legend's two hashes. A lost update can only turn a checked pair back to unchecked, which costs a re-check. |
| `CodeEdgeOnlyFromCheck` | *A checked pair is kept while both its changes are unchanged* | A code edge exists only for a checked pair, and is the edge the check at those hashes found. |
| `UncheckedNeverPresentedAsChecked` | *The order says plainly what it did not check*; *A full order's issue keeps the last order, marked out of date* | Once the runs settle, an order lists the current hashes and counts the pair as checked only where those hashes were checked, unless it is a last order kept under the out-of-date line. An issue that is not full has no out-of-date line. |
| `LabelExactlyWhileUnchecked` | *With an Igor, the workflow labels the order's issue for the model step* | Once the runs settle, the label is present exactly while the order leaves the pair unchecked, and never on a full issue. |
| `BlockAgreesWithOrder` | *Each item's body carries a block giving its place* | Once the runs settle, the item's block agrees with the order's issue, unless the issue holds a last order kept under the out-of-date line. |
| `FailedMarkOnUncheckedRow` | *With an API key, a pair whose call failed waits for a revision or the next day* | A ` failed` mark sits only on an unchecked row, dated no later than today. |
| `FailedCallRetriedOnceADay` | the same | A failed call is not repeated at the same hashes on the same day. |
| `SinceNeverMovesForUnchangedCycle` (property) | *A cycle's members are ordered by rule*; *A cycle override is read from the order's issue* | A write that keeps a cycle's members keeps its `since` time. |

## Configurations

Each `<Name>.cfg` sets the constants for the module `<Name>.tla`, which
only extends `Sequencer`. Each configuration checks only what its model
step can break: the label exists only with an Igor, and ` failed` marks
only with an API key.

All four check `TypeOK`, a type check, and `NoFalseChecked`,
`CodeEdgeOnlyFromCheck`, `UncheckedNeverPresentedAsChecked` and
`BlockAgreesWithOrder`.

| File | Who writes | Model step | Also checks |
|---|---|---|---|
| `GroupIgor.cfg` | workflow runs only | an Igor | `LabelExactlyWhileUnchecked`, the property |
| `GroupApi.cfg` | workflow runs only | API key | both failed-call invariants, the property |
| `SessionIgor.cfg` | workflow runs and one session | an Igor | `LabelExactlyWhileUnchecked` |
| `SessionApi.cfg` | workflow runs and one session | API key | `FailedMarkOnUncheckedRow` |

With a session writing, TLC finds a lost update that breaks
`SinceNeverMovesForUnchangedCycle` and `FailedCallRetriedOnceADay`, so the
session configurations leave them out:

- A cycle's `since` time is stamped by the first run that publishes it,
  from its own clock. When a session and a workflow run both read the issue
  before the cycle was listed, each stamps its own minute, and the later
  write wins with the later time. An override counts only when posted after
  the `since` time, so a writer's `#<n> first` comment posted between the
  two times stops counting.
- A lost ` failed` mark lets one more call run that day.

## Running TLC

The `tlc` job in `.github/workflows/checks.yml` runs every configuration
with `tla2tools.jar` 1.7.4, pinned by its SHA-256. To run one locally:

```
java -cp tla2tools.jar tlc2.TLC -deadlock -workers auto -config GroupApi.cfg GroupApi.tla
```

`-deadlock` turns off deadlock checking: the model bounds how many events
happen, and once they run out every run ends with no next step.
