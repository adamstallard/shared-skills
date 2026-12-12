---------------------------- MODULE Claims ----------------------------
(***************************************************************************)
(* Claims on one reach attempt's issue. enfold claims each record issue,   *)
(* the record of a person or agent who opted in, with the same             *)
(* `reach-claim` and `reach-release` comments, so the model covers both.   *)
(*                                                                         *)
(* Agents append `reach-claim` and `reach-release` comments to the issue.  *)
(* GitHub orders the comments, and every agent reads the same order. A     *)
(* claim is held by the earliest `reach-claim` after the previous claim    *)
(* ended, and ends at the holder's `reach-release` or Lease hours after    *)
(* its comment. A write is anything the holder sends for the attempt: a    *)
(* post, or an edit of the issue's body. An agent starts one only while it *)
(* holds the claim with more than Margin hours left, and abandons one it   *)
(* cannot send within MaxLatency hours, so each write is sent or abandoned *)
(* within MaxLatency hours of its start; Land stands for either. Time      *)
(* moves in whole steps, and every agent reads one clock: the times GitHub *)
(* gives its comments. Claims.cfg counts in hours; counting in half hours, *)
(* with Lease 12, Margin 2, MaxLatency 2, MaxTime 16 and MaxComments 4,    *)
(* TLC finds no failure either.                                            *)
(*                                                                         *)
(* TLC checks the invariants only within the bounds Claims.cfg sets.       *)
(***************************************************************************)
EXTENDS Naturals, Sequences, FiniteSets

CONSTANTS Agents,      \* the agents sharing the issue
          Lease,       \* hours a claim lasts unless released
          Margin,      \* a write starts only with more than this left
          MaxLatency,  \* the most hours from a write's start to its landing
          MaxTime,     \* the last hour TLC explores
          MaxComments  \* the most comments TLC explores

VARIABLES now,       \* the current hour
          comments,  \* the issue's comments, in GitHub's order
          writing,   \* writing[a]: a has a write in flight
          landBy     \* landBy[a]: the hour a's write in flight lands by

vars == <<now, comments, writing, landBy>>

Comment == [kind : {"claim", "release"}, agent : Agents, at : 0..MaxTime]

\* The holder after reading comments 1..i, as a record: who holds the
\* claim ("none" for no one) and the hour it lapses.
RECURSIVE HolderAfter(_, _)
HolderAfter(cs, i) ==
  IF i = 0 THEN [who |-> "none", until |-> 0]
  ELSE
    LET prev == HolderAfter(cs, i - 1)
        c    == cs[i]
        \* A claim whose lapse hour has come by this comment has ended.
        cur  == IF prev.who # "none" /\ c.at >= prev.until
                  THEN [who |-> "none", until |-> 0]
                  ELSE prev
    IN  CASE c.kind = "claim" /\ cur.who = "none"
               -> [who |-> c.agent, until |-> c.at + Lease]
          [] c.kind = "release" /\ cur.who = c.agent
               -> [who |-> "none", until |-> 0]
          [] OTHER -> cur

\* The holder now: the claim the comments give, if it has not lapsed.
Holder ==
  LET h == HolderAfter(comments, Len(comments))
  IN  IF h.who # "none" /\ now < h.until THEN h
      ELSE [who |-> "none", until |-> 0]

TypeOK ==
  /\ now \in 0..MaxTime
  /\ comments \in Seq(Comment)
  /\ writing \in [Agents -> BOOLEAN]
  /\ landBy \in [Agents -> 0..(MaxTime + MaxLatency)]

Init ==
  /\ now = 0
  /\ comments = << >>
  /\ writing = [a \in Agents |-> FALSE]
  /\ landBy = [a \in Agents |-> 0]

\* Any agent may comment `reach-claim` at any time; whether it holds the
\* claim is read from the comments.
Claim(a) ==
  /\ Len(comments) < MaxComments
  /\ comments' = Append(comments, [kind |-> "claim", agent |-> a, at |-> now])
  /\ UNCHANGED <<now, writing, landBy>>

\* The holder may release, but only with no write of its own in flight.
Release(a) ==
  /\ Holder.who = a
  /\ ~writing[a]
  /\ Len(comments) < MaxComments
  /\ comments' = Append(comments, [kind |-> "release", agent |-> a, at |-> now])
  /\ UNCHANGED <<now, writing, landBy>>

\* The check before each write: the agent holds the claim, with more than
\* Margin hours left.
StartWrite(a) ==
  /\ Holder.who = a
  /\ Holder.until - now > Margin
  /\ ~writing[a]
  /\ writing' = [writing EXCEPT ![a] = TRUE]
  /\ landBy' = [landBy EXCEPT ![a] = now + MaxLatency]
  /\ UNCHANGED <<now, comments>>

Land(a) ==
  /\ writing[a]
  /\ writing' = [writing EXCEPT ![a] = FALSE]
  /\ UNCHANGED <<now, comments, landBy>>

\* An hour passes, but never past the hour a write in flight lands by.
Tick ==
  /\ now < MaxTime
  /\ \A a \in Agents : writing[a] => landBy[a] > now
  /\ now' = now + 1
  /\ UNCHANGED <<comments, writing, landBy>>

Next ==
  \/ Tick
  \/ \E a \in Agents : Claim(a) \/ Release(a) \/ StartWrite(a) \/ Land(a)

Spec == Init /\ [][Next]_vars

(***************************************************************************)
(* Checks reach's requirement "An agent claims an attempt before working   *)
(* it", and the claiming rule in enfold's "An agent claims a record before *)
(* writing to it": no two agents have a write in flight for one attempt or *)
(* record at once. The model does not track whether an offer is pending,   *)
(* so it does not check enfold's look for one once it holds the claim.     *)
(***************************************************************************)
OneWriter == Cardinality({a \in Agents : writing[a]}) <= 1

(***************************************************************************)
(* Checks reach's requirement "No write starts in a claim's last hour",    *)
(* which enfold's record claims follow too: a write in flight belongs to   *)
(* the agent holding the claim. Holder is no one once a claim lapses, so   *)
(* this means every write ends before its claim lapses, which is what that *)
(* requirement is for.                                                     *)
(***************************************************************************)
WriterHoldsClaim == \A a \in Agents : writing[a] => Holder.who = a

=============================================================================
