---------------------------- MODULE Sequencer ----------------------------
(***************************************************************************)
(* The order's issue as state that several writers share.                  *)
(*                                                                         *)
(* Where the repository has the workflow, only its runs write. They share  *)
(* one concurrency group: at most one runs and one waits. An issue event,  *)
(* a comment, a push to the default branch, a dispatch or a new date      *)
(* starts a run; no pull request event does. A newer run                   *)
(* cancels the waiting run; when that run is a dispatch, its edges file is *)
(* lost. A session's publish dispatches the workflow, carrying the edges   *)
(* file of its own model step when it ran one. A Sequencer Igor writes     *)
(* nothing itself either: while the issue carries the label                *)
(* `sequencer: check code`, it checks the pair of changes and dispatches   *)
(* an edges file to the workflow.                                          *)
(* Where the repository has no workflow, sessions write the issue directly *)
(* and nothing else writes.                                                *)
(*                                                                         *)
(* A run that writes reads the issue, reads the repository, computes, then *)
(* writes the issue, the label and one item's block, as separate steps.    *)
(* Other writers and repository events can fall between any two steps.     *)
(*                                                                         *)
(* Abstracted:                                                             *)
(* - Two changes, so one pair. A pair's state depends only on its two      *)
(*   changes, so more pairs add no interleaving.                           *)
(* - A change's hash is a version that only grows.                         *)
(* - The record's row forms: one pair needs one `unchecked:` row.          *)
(* - A cycle is only its set of members, numbered.                         *)
(* - Whether the issue is full is one flag.                                *)
(* - Text outside the markers: each write rereads the body and keeps it,   *)
(*   so no writer ever overwrites another's text there.                    *)
(***************************************************************************)
EXTENDS Integers, FiniteSets

CONSTANTS
    Workflow,       \* TRUE where the default branch holds the workflow
    Sessions,       \* the sessions that publish, e.g. {"s1"}; {} for none
    MODE,           \* "igor", "api" or "none": how the workflow runs the
                    \* model step
    MaxVer,         \* how many hashes a change can have
    MaxTime,        \* the last minute modelled
    MinutesPerDay,  \* minutes in a day, so a few minutes cross a date
    MaxEnv,         \* how many repository events can happen
    MaxSessionRuns, \* how many times each session publishes
    MaxIgorChecks   \* how many model steps the Igor runs

ASSUME MODE \in {"igor", "api", "none"} /\ (~Workflow => MODE = "none")

NONE == -1
C == {"c1", "c2"}
WF == "wf"
\* Whoever takes the steps of a run. A session in a workflow repository
\* writes nothing: after its model step it only dispatches.
Writers == (IF Workflow THEN {WF} ELSE {}) \cup Sessions
Ver == 1..MaxVer
Cyc == 0..2          \* 0: no cycle; 1 and 2: cycles with different members
Day(t) == t \div MinutesPerDay

\* What a model step finds for the pair at hashes v1, v2: any fixed function.
EdgeOf(v1, v2) == (v1 + v2) % 2 = 1

\* The text between the order's issue's markers:
\* has: it holds an order; ood: the out-of-date line is present;
\* leg[c]: c's hash in the record's legend, 0 when c is not listed;
\* unchk: an `unchecked:` row covers the pair; edge: `code edges:` has a row;
\* failed: the date of the row's ` failed` mark, NONE without one;
\* cyc, since: the cycle listed (0 for none) and its since time.
EmptyBody == [has |-> FALSE, ood |-> FALSE, leg |-> [c \in C |-> 0],
              unchk |-> FALSE, edge |-> FALSE, failed |-> NONE,
              cyc |-> 0, since |-> NONE]

VARIABLES
    ver, present, cyc, full,  \* the repository
    now, envLeft,
    body,       \* the block between the markers of the order's issue
    label,      \* the issue carries `sequencer: check code`
    block,      \* one item's block: what it says about the order
    pending,    \* the waiting workflow run: k = "no" when none waits,
                \* "run" for a plain run, "edges" for a dispatch whose
                \* edges file checks the hashes e
    results,    \* history: each <<v1, v2>> a model step really checked
    failures,   \* history: each <<v1, v2, day>> of a failed API call
    retried,    \* history: an API call repeated a failed one the same day
    pc,         \* each writer's step
    loc,        \* each writer's reads: rec, the issue; rv, rc and rfull,
                \* the hashes, cycle and fullness; edges, the dispatch the
                \* workflow's run took, or the edges file a session's
                \* dispatch carries; and new, the record it computed
    sessLeft, igorLeft,
    stale       \* history: the repository changed without starting a run
                \* after the last event that started one

vars == <<ver, present, cyc, full, now, envLeft, body, label, block, pending,
          results, failures, retried, pc, loc, sessLeft, igorLeft, stale>>

Pair(leg) == <<leg["c1"], leg["c2"]>>
PairIn(b) == \A c \in C : b.leg[c] > 0
Checked(b) == b.has /\ PairIn(b) /\ ~b.unchk
CurLeg == [c \in C |-> IF present[c] THEN ver[c] ELSE 0]
NoRun == [k |-> "no", e |-> <<0, 0>>]
PlainRun == [k |-> "run", e |-> <<0, 0>>]
Dispatch(p) == p.k = "edges"
Derived(b) == [has |-> TRUE, edge |-> b.edge, cyc |-> b.cyc]

\* An event that starts a run queues a workflow run, cancelling a waiting
\* one; a waiting dispatch's edges file is lost with it. Without the
\* workflow, nothing runs.
Trigger == /\ pending' = IF Workflow THEN PlainRun ELSE NoRun
           /\ stale' = FALSE

-----------------------------------------------------------------------------
(* What a run computes from the issue it read (r) and the repository it    *)
(* read (rv, rc): *A checked pair is kept while both its changes are       *)
(* unchanged*.                                                             *)

Updated(r, rv, rc) ==
    LET pairNow == \A c \in C : rv[c] > 0
        revised == r.leg # rv \/ ~r.has
    IN [has |-> TRUE, ood |-> FALSE, leg |-> rv,
        unchk |-> pairNow /\ (revised \/ r.unchk),
        edge |-> pairNow /\ ~revised /\ r.edge,
        \* A revision drops the mark, as *With an API key, a pair whose
        \* call failed waits for a revision or the next day* says.
        failed |-> IF pairNow /\ ~revised /\ r.unchk THEN r.failed ELSE NONE,
        cyc |-> rc,
        since |-> NONE]   \* stamped when written

\* `publish` takes the pair an edges file e checks when both its hashes
\* match the legend.
Take(b, e) ==
    IF Dispatch(e) /\ PairIn(b) /\ e.e = Pair(b.leg)
    THEN [b EXCEPT !.unchk = FALSE, !.edge = EdgeOf(e.e[1], e.e[2]),
                   !.failed = NONE]
    ELSE b

Excluded(b) == b.failed = Day(now)

-----------------------------------------------------------------------------
Init ==
    /\ ver = [c \in C |-> 1]
    /\ present = [c \in C |-> TRUE]
    /\ cyc = 0
    /\ full = FALSE
    /\ now = 0
    /\ envLeft = MaxEnv
    /\ body = EmptyBody
    /\ label = FALSE
    /\ block = [has |-> FALSE, edge |-> FALSE, cyc |-> 0]
    /\ pending = IF Workflow THEN PlainRun ELSE NoRun
    /\ results = {}
    /\ failures = {}
    /\ retried = FALSE
    /\ pc = [w \in Writers |-> "idle"]
    /\ loc = [w \in Writers |-> [rec |-> EmptyBody, rv |-> [c \in C |-> 0],
                                 rc |-> 0, rfull |-> FALSE, edges |-> NoRun,
                                 new |-> EmptyBody]]
    /\ sessLeft = [s \in Sessions |-> MaxSessionRuns]
    /\ igorLeft = MaxIgorChecks
    /\ stale = FALSE

\* A run starts and reads the order's issue. The workflow's run takes the
\* waiting run's place, with its edges file if it is a dispatch.
Start(w) ==
    /\ pc[w] = "idle"
    /\ IF w = WF
       THEN /\ pending # NoRun
            /\ pending' = NoRun
            /\ loc' = [loc EXCEPT ![w].rec = body, ![w].edges = pending]
            /\ UNCHANGED sessLeft
       ELSE /\ sessLeft[w] > 0
            /\ sessLeft' = [sessLeft EXCEPT ![w] = @ - 1]
            /\ loc' = [loc EXCEPT ![w].rec = body, ![w].edges = NoRun]
            /\ UNCHANGED pending
    /\ pc' = [pc EXCEPT ![w] = "repo"]
    /\ UNCHANGED <<ver, present, cyc, full, now, envLeft, body, label, block,
                   results, failures, retried, igorLeft, stale>>

\* The run reads the repository: hashes, the cycle, whether the issue is full.
ReadRepo(w) ==
    /\ pc[w] = "repo"
    /\ loc' = [loc EXCEPT ![w].rv = CurLeg, ![w].rc = cyc, ![w].rfull = full]
    /\ pc' = [pc EXCEPT ![w] = "model"]
    /\ UNCHANGED <<ver, present, cyc, full, now, envLeft, body, label, block,
                   pending, results, failures, retried, sessLeft, igorLeft, stale>>

\* The run computes its record. With an API key, the workflow's run calls
\* the model over a pair still unchecked, unless a call failed today. A
\* session, in either mode, may run its own model step or none. When the
\* issue was full, no model step runs.
Model(w) ==
    /\ pc[w] = "model"
    /\ LET l == loc[w]
           u == Take(Updated(l.rec, l.rv, l.rc), l.edges)
           v == Pair(u.leg)
           canCall == ~l.rfull /\ PairIn(u) /\ u.unchk
       IN \/ /\ w = WF /\ MODE = "api" /\ canCall /\ ~Excluded(u)
             /\ \/ /\ results' = results \cup {v}           \* the call works
                   /\ loc' = [loc EXCEPT ![w].new =
                                 Take(u, [k |-> "edges", e |-> v])]
                   /\ UNCHANGED <<failures, retried>>
                \/ /\ loc' = [loc EXCEPT ![w].new =        \* the call fails
                                 [u EXCEPT !.failed = Day(now)]]
                   /\ failures' = failures \cup {<<v[1], v[2], Day(now)>>}
                   /\ UNCHANGED results
                   /\ retried' = (retried \/
                                  <<v[1], v[2], Day(now)>> \in failures)
          \/ /\ w \in Sessions /\ canCall                   \* a session checks
             /\ results' = results \cup {v}
             /\ loc' = [loc EXCEPT ![w].new =
                           Take(u, [k |-> "edges", e |-> v]),
                                 ![w].edges = [k |-> "edges", e |-> v]]
             /\ UNCHANGED <<failures, retried>>
          \/ /\ ~(w = WF /\ MODE = "api" /\ canCall /\ ~Excluded(u))
             /\ loc' = [loc EXCEPT ![w].new = u]            \* no model step
             /\ UNCHANGED <<results, failures, retried>>
    /\ pc' = [pc EXCEPT ![w] = IF w \in Sessions /\ Workflow THEN "dispatch"
                                ELSE "write"]
    /\ UNCHANGED <<ver, present, cyc, full, now, envLeft, body, label, block,
                   pending, sessLeft, igorLeft, stale>>

\* Where the repository has the workflow, a session's publish writes
\* nothing: it dispatches the workflow, with its edges file when it ran a
\* model step. The dispatch cancels a waiting run, as any newer run does.
SessionDispatch(w) ==
    /\ pc[w] = "dispatch"
    /\ pending' = IF Dispatch(loc[w].edges) THEN loc[w].edges ELSE PlainRun
    /\ stale' = FALSE
    /\ pc' = [pc EXCEPT ![w] = "idle"]
    /\ UNCHANGED <<ver, present, cyc, full, now, envLeft, body, label, block,
                   results, failures, retried, loc, sessLeft, igorLeft>>

\* The run rereads the order's issue and writes the text between its
\* markers. On a full issue it keeps the reread order and marks it out of
\* date, or leaves the issue as it is when it holds no order. A cycle keeps
\* the since time from the issue as the run read it at its start.
WriteBody(w) ==
    /\ pc[w] = "write"
    /\ LET l == loc[w]
           since == IF l.rc = 0 THEN NONE
                    ELSE IF l.rec.has /\ l.rec.cyc = l.rc THEN l.rec.since
                    ELSE now
           nb == IF l.rfull
                 THEN IF body.has THEN [body EXCEPT !.ood = TRUE] ELSE body
                 ELSE [l.new EXCEPT !.since = since]
       IN body' = nb
    /\ pc' = [pc EXCEPT ![w] = "label"]
    /\ UNCHANGED <<ver, present, cyc, full, now, envLeft, label, block,
                   pending, results, failures, retried, loc, sessLeft,
                   igorLeft, stale>>

\* The workflow, where the repository chose an Igor, adds or removes the
\* label.
WriteLabel(w) ==
    /\ pc[w] = "label"
    /\ IF w = WF /\ MODE = "igor"
       THEN label' = (~loc[w].rfull /\ PairIn(loc[w].new) /\ loc[w].new.unchk)
       ELSE UNCHANGED label
    /\ pc' = [pc EXCEPT ![w] = "item"]
    /\ UNCHANGED <<ver, present, cyc, full, now, envLeft, body, block,
                   pending, results, failures, retried, loc, sessLeft,
                   igorLeft, stale>>

\* The run rereads the item's body and writes the item's block, unless the
\* order's issue was full when the run read it.
WriteItem(w) ==
    /\ pc[w] = "item"
    /\ IF loc[w].rfull
       THEN UNCHANGED <<block, pending>>
       ELSE /\ block' = Derived(loc[w].new)
            /\ UNCHANGED pending
    /\ pc' = [pc EXCEPT ![w] = "idle"]
    /\ UNCHANGED <<ver, present, cyc, full, now, envLeft, body, label,
                   results, failures, retried, loc, sessLeft, igorLeft, stale>>

\* The Igor, seeing the label, while both changes are open and no dispatch
\* waits, checks the pair at the changes' current hashes and dispatches the
\* edges file, which waits as the workflow's next run.
IgorCheck ==
    /\ MODE = "igor" /\ label /\ igorLeft > 0
    /\ ~Dispatch(pending)
    /\ \A c \in C : present[c]
    /\ results' = results \cup {Pair(CurLeg)}
    /\ pending' = [k |-> "edges", e |-> Pair(CurLeg)]
    /\ stale' = FALSE
    /\ igorLeft' = igorLeft - 1
    /\ UNCHANGED <<ver, present, cyc, full, now, envLeft, body, label, block,
                   failures, retried, pc, loc, sessLeft>>

\* The repository changes between any two steps. An issue event, a comment
\* or a merge's push to the default branch starts a run. A push to a pull
\* request's branch, a new pull request and an edit to a pull request's
\* body start none, so the order lags them until the next run. A cycle or
\* the issue's fullness can change either way: through an issue, or
\* through a pull request.
Revise ==
    \E c \in C : present[c] /\ ver[c] < MaxVer              \* a push revises
                 /\ ver' = [ver EXCEPT ![c] = @ + 1]
                 /\ UNCHANGED <<present, cyc, full>>
Merge ==
    /\ present["c2"]                                         \* c2's PR merges
    /\ present' = [present EXCEPT !["c2"] = FALSE]
    /\ UNCHANGED <<ver, cyc, full>>
NewChange ==
    /\ ~present["c2"] /\ ver["c2"] < MaxVer                  \* a new change
    /\ present' = [present EXCEPT !["c2"] = TRUE]
    /\ ver' = [ver EXCEPT !["c2"] = @ + 1]
    /\ UNCHANGED <<cyc, full>>
CycleChange ==
    /\ cyc' \in Cyc \ {cyc}
    /\ UNCHANGED <<ver, present, full>>
FullChange ==
    /\ full' = ~full
    /\ UNCHANGED <<ver, present, cyc>>

Env ==
    /\ envLeft > 0
    /\ envLeft' = envLeft - 1
    /\ \/ /\ \/ Merge \/ CycleChange \/ FullChange          \* starts a run
             \/ UNCHANGED <<ver, present, cyc, full>>       \* any comment
          /\ Trigger
       \/ /\ Revise \/ NewChange \/ CycleChange \/ FullChange  \* starts none
          /\ stale' = TRUE
          /\ UNCHANGED pending
    /\ UNCHANGED <<now, body, label, block, results, failures, retried, pc,
                   loc, sessLeft, igorLeft>>

\* A minute passes; a new date starts the daily run.
Tick ==
    /\ now < MaxTime
    /\ now' = now + 1
    /\ IF Day(now + 1) # Day(now) THEN Trigger ELSE UNCHANGED <<pending, stale>>
    /\ UNCHANGED <<ver, present, cyc, full, envLeft, body, label, block,
                   results, failures, retried, pc, loc, sessLeft, igorLeft>>

Next ==
    \/ \E w \in Writers : Start(w) \/ ReadRepo(w) \/ Model(w) \/ WriteBody(w)
                          \/ WriteLabel(w) \/ WriteItem(w)
                          \/ SessionDispatch(w)
    \/ IgorCheck \/ Env \/ Tick

Spec == Init /\ [][Next]_vars

-----------------------------------------------------------------------------
(* Invariants. Each but TypeOK names the requirement it proves.            *)

\* No writer is mid-run and no workflow run waits.
Quiescent == (\A w \in Writers : pc[w] = "idle") /\ pending = NoRun

\* The runs have settled since the last event that started one, and the
\* repository has not changed since without starting a run: the last run
\* read the repository as it is now.
Settled == Quiescent /\ ~stale

TypeOK ==
    /\ body.since \in {NONE} \cup (0..MaxTime)
    /\ body.failed \in {NONE} \cup (0..Day(MaxTime))
    /\ pc \in [Writers -> {"idle", "repo", "model", "dispatch", "write",
                              "label", "item"}]

\* *A checked pair is kept while both its changes are unchanged*, and
\* *The script rereads a body just before writing it* with the lost update
\* it accepts: whatever writer wins, a pair the issue counts as checked was
\* checked by a model step at exactly the legend's two hashes. A lost update
\* can turn a checked pair back to unchecked (a re-check), never the reverse.
NoFalseChecked ==
    Checked(body) => Pair(body.leg) \in results

\* *A checked pair is kept while both its changes are unchanged*: a code
\* edge exists only for a pair whose two hashes match a checked result, and
\* is the edge that check found.
CodeEdgeOnlyFromCheck ==
    /\ body.edge => Checked(body)
    /\ Checked(body) => (body.edge = EdgeOf(body.leg["c1"], body.leg["c2"]))

\* *A checked pair is kept while both its changes are unchanged*: once the runs settle
\* and the repository is as the last run read it, an order that is not a
\* kept out-of-date order lists the changes' current hashes, and counts the
\* pair as checked only where a model step checked those hashes. *A full order's issue keeps the last order, marked out of
\* date*: an issue that is not full holds no out-of-date order.
UncheckedNeverPresentedAsChecked ==
    Settled /\ body.has =>
        /\ ~full => ~body.ood
        /\ ~body.ood => /\ body.leg = CurLeg
                        /\ Checked(body) => Pair(CurLeg) \in results

\* *With an Igor, the workflow labels the order's issue for the model step*:
\* once the runs settle and the repository is as the last run read it, the
\* label is present exactly while the order leaves
\* the pair unchecked, and absent on a full issue.
LabelExactlyWhileUnchecked ==
    MODE = "igor" /\ Settled =>
        (label <=> (~full /\ body.has /\ PairIn(body) /\ body.unchk))

\* *Each item's body carries a block saying what it waits on*: once the runs settle
\* and the repository is as the last run read it, the item's block agrees with the order's issue, unless that order is a
\* kept out-of-date one.
BlockAgreesWithOrder ==
    Settled /\ body.has /\ ~body.ood => block = Derived(body)

\* *With an API key, a pair whose call failed waits for a revision or the
\* next day*: a ` failed` mark sits only on an unchecked row, dated no later
\* than today.
FailedMarkOnUncheckedRow ==
    body.failed # NONE => (body.unchk /\ body.failed <= Day(now))

\* *With an API key, a pair whose call failed waits for a revision or the
\* next day*: a call that keeps failing is retried at most once a day at the
\* same hashes. Holds because, where the workflow exists, only its runs
\* write the issue, and only they make the API calls that write a mark.
FailedCallRetriedOnceADay == ~retried

\* *A cycle's mark says how and since when it is ordered*: the since time
\* is when the cycle was first published, so a write that keeps the cycle's
\* members keeps its since time. *A cycle override is read from the order's issue* counts a
\* comment as an override only when posted after that time. It holds by
\* *Where the workflow exists, a session's publish dispatches it*: only the
\* workflow's runs write, one at a time.
SinceNeverMovesForUnchangedCycle ==
    [][(body.has /\ body'.has /\ body.cyc # 0 /\ body'.cyc = body.cyc)
        => body'.since = body.since]_vars
=============================================================================
