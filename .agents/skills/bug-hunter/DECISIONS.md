# bug-hunter — decisions

**Read this before changing anything in this skill** — `scripts/`, or the rules
in `SKILL.md`. Not because it explains how either works; the code and the rules
do that. Because most of what looks like an obvious improvement here has already
been tried, and the reason it was reverted is not visible from the line you would
be editing.

Every entry is a decision, why it was made, and what was tried and rejected. The
rejected column is the load-bearing one: twice in this file's history a solved
problem was re-solved differently a few lines away, because the record of the
first solution lived at the first site only.

**The hook and mint mechanics are shared** with other skills, and their
decisions live with them, in
[`.agents/lib/commit-trailer/DECISIONS.md`](../../lib/commit-trailer/DECISIONS.md):
reading git state rather than commands, the reflog cursor, the submodule walk,
and why the trailer is minted from the tree. What stays here is bug-hunter's
own: two decisions about its hook's behaviour, then the skill's rules.

---

## A skip is a value for the trailer, not an exemption from it

**Decision.** Two texts reach an agent that never invokes this skill: the
frontmatter `description`, before it decides, and the hook's report, after the
commit lands. The description states that a skip is a trailer value. The
report says a commit landed without a `Bug-hunter:` trailer, with no condition
on the commit containing code, and sends the agent to *If you are an agent
about to commit*, which says a skipped commit carries the trailer too. Neither
text states the trailer requirement in a form conditional on the commit
containing code.

**Why.** On 2026-09-11 one session made three doc-only commits to a backend repo
— an OpenSpec proposal, its design and spec, and a prose correction, zero code —
each with a bare `git commit -m`, no trailer. The hook fired after each. The
agent read it, reasoned correctly that a doc-only commit has nothing to hunt,
and moved on. Three times, the third after two reports saying so.

Every doc in this skill already had the right answer. `SKILL.md` said a skip
commits through the script "as in Step 9"; the triage table gave the amend; Step
9 carried a worked `"$BH" "DOCS(Readme): fix typo" "" "skipped at triage (docs
only, no executable code)"`. **The agent read none of it, and that is not a
reading failure.** A doc-only commit never invokes this skill, so `SKILL.md` was
never in its context — the only two texts that were are the ones above.

The `description` said `Skips docs, specs, tests, and work-in-progress commits`.
That is the whole basis on which an agent decides whether this skill applies to
the commit it is about to make, and read at that moment it says: not this one.

The report then closed with *Every commit containing code should go through the
bug-hunter skill, and record what happened in a Bug-hunter: trailer.* The
trailer clause is subordinate to "containing code", so a doc-only commit
falsifies the antecedent and the sentence exempts the trailer along with the
hunt. The agent's no-op was that sentence read correctly. Restating the rule
louder somewhere it was already stated would have changed nothing; both edits
are to text that was actually in front of it.

**What this cost, and why it is not a documentation nit.** A trailer that says
`skipped at triage (docs only)` and no trailer at all are the same commit to
everyone except the audit — `git log --invert-grep --grep='Bug-hunter:'` cannot
tell "considered, nothing to review" from "never checked", so a repo that
accumulates the first stops being able to see the second.

**Rejected: having the hook classify the diff** and print `3 of these changed
only documentation`, or amend the trailer itself. Beyond *The report states facts
and stops* above — the command-constructing half produced 28 findings across
eight iterations, and a post-commit hook cannot know the named sha is the
reader's HEAD — a classifier in the hook is a second copy of `reference.md`'s
skip-category table, living in a file that cannot import it. Two copies of that
table drift, which is what this file's opening is about. Listing the categories
in the sentence and letting the reader place its own commit costs no machinery
and cannot disagree with the table, only go stale against it.

**Rejected: lower-friction skip path in the script.** There is nothing to
lower — a skip is three arguments, mints nothing, stages nothing. *The commit is
assembled by a script, not by hand* already built that path for this exact
habit, the "trivial docs commit" arriving with `-m` composed. This incident is
upstream of it: the agent had no reason to think the script applied at all.

**Where this stops applying.** This does not license remedies in the hook's
report. What this decision puts in the report is one line: the report's
first, which says the commit has no trailer and carries no condition. The skip
categories and the skip value are left to the SKILL.md section the report
names (the library's
[*Each report names its skill's section*](../../lib/commit-trailer/DECISIONS.md#each-report-names-its-skills-section)).
The remedy for a commit that already landed stays
in `SKILL.md`'s triage table, which runs in the reader's own frame. Nor is it a
general rule that every doc gets the same sentence: the two edited here are the
only ones read by an agent that has not invoked the skill.

---

## The hook is never told that a run is in progress

**Decision.** Nothing marks "a bug-hunter run is in flight". A commit that lands
mid-run is reported exactly like any other commit without a trailer.

**Why.** The marker would be a file the *agent* writes to tell the hook not to report the
agent. Every other thing this hook trusts is asked of git, which records what
happened rather than what someone intended; the marker would be the single input
supplied by the party being checked, and the failure mode is not a bug but a
habit — a flag that suppresses a report is a flag that gets set early, and the
skill's whole history here is of exceptions being widened until the rule is gone.

**Rejected: a marker file, or the `Bug-hunter: run in progress, N iterations
so far` trailer.** An invented exception like the trailer gives a documented
reason to do the thing the rule forbids, which is how every other rule here
has been walked around. The marker file is that same exception
moved from the message into a dotfile, where it is less visible rather than
more.

**What it would have bought, honestly.** Nothing. `SKILL.md` already says the
commit waits for the run, so a commit landing mid-run is a rule being broken and
reporting it is correct, not a false alarm. The distinction the marker would
draw — *mid-run* versus *skipped entirely* — is one the reader does not need,
because the response to both is the same.

**Where this stops applying.** If a run were ever attested by something the agent
cannot write at will — a signature, or a record git itself keeps — the objection
is about forgeability, not about the feature, and it would not apply.

---
# The skill's rules

Everything above is about `scripts/`. What follows is about `SKILL.md`: why its
rules say what they say. The wording is load-bearing in a way the rule alone does
not show, and each of these answers a failure that was observed.

## Every anti-evasion rule was added after it was walked through

**Decision.** `SKILL.md` states the evasion rules under one heading, with the
evidence for each compressed to a clause. The evidence is here.

**What was walked through.**
- *Enumerating the moments a run is owed.* An agent finished a loop, committed,
  and asked whether to start the next one — not on the list, functionally
  identical, and asked exactly when the user was most likely to say no. The rule
  is a property of the code instead: if code has been written since the last
  pass that came back clean, a pass is owed.
- *Announcing in the future tense.* "That's running next unless you want to stop
  here" · "I'll kick that off if you're happy with it". Each ends the turn with
  the check not running, which hands the decision back as plainly as asking.
- *Interim reports.* A report between iterations made an unfinished run look
  finished and invited stopping early.
- *Deferring the report*, or asking whether one was wanted. The answer to a
  question nobody wanted asked is usually no.
- *Prose instead of the format.* Reads fine; not scannable, countable, or
  comparable to the last run.
- *Committing mid-run.* Sixteen times, with no rule against it.

**Rejected.** Stating the rules separately, one per situation. An agent looking
for a way out of a check reliably finds the seam between separately-stated rules;
they are one heading because the evasions were one behaviour.

**Where this stops applying.** These are rules about the agent's own conduct, not
about the user. A user asking for a commit is an instruction and needs no licence
from this skill.

## An iteration that fixed something is never the last one

**Decision.** A run stops after a pass that finds nothing — never after one that
finds and fixes.

**Why, measured here.** Iteration 1 found 8 and fixed 6; iteration 2 found 7
more, two of them created by iteration 1's own fixes. Separately, a state where
all 32 tests passed still held 11 bugs, one of them silent on the most common way
an agent commits. A fix is new code, written minutes ago under time pressure by
someone who was just thinking about a different problem, so stopping straight
after writing one stops where the change is least reviewed.

**Rejected.** Treating "I fixed four bugs" as an ending. It is a different claim
from "this code is clean", and only the second was ever wanted.

**Where this stops applying.** The three-iteration cap overrides it, and that
collision is deliberate rather than an oversight: a run whose third iteration
fixed something ends anyway, on an iteration this rule says can never be the
last. The pass it owes is not cancelled, it is handed to the user as a root
cause with a new run behind option 1 — see *There is no fourth iteration; the
abort reports root causes*.

## The commit waits for the run, and the iteration counter resets

**Decision.** One commit at the end of a run, never one per iteration. A *run* is
up to three iterations; whatever the user asks for next starts a new run at
iteration 1.

**Why.** Three commits were made mid-run claiming "1 iteration, 5 bugs fixed" and
"2 iterations, 11 bugs fixed", and the very next iteration found four bugs in
those fixes each time. A commit says "this is done"; mid-run, it is not. The
reset exists because without it the count climbed to "7 iterations, 45 found",
which reads as though the cap had been ignored and hides that each run got its
own clean decision point.

**Rejected: the `Bug-hunter: run in progress` trailer** — the same exception in another form as the marker file, and refused for the same
reason. See *The hook is never told that a run is in progress*.

**The real distinction, which is not an escape.** The rule is about the change
under review. A commit touching any file the run is reviewing waits; a genuinely
separate change — different files, its own triage, its own trailer — is its own
commit. That test is checkable; "it felt unrelated" is not.

## There is no fourth iteration; the abort reports root causes

**Decision.** Three iterations is the whole budget. When the third ends with
something still unresolved, the run ends in the Step 9 report with one numbered
root cause per unresolved thing and the same three choices on each — a new run at
iteration 1 scoped to that cause, write it down as a known gap, or skip. Never a
fourth iteration, and never an offer of one.

**Why.** An open "want another pass?" at the cap is the future-tense announcement this file already records
under *Every anti-evasion rule was added after it was walked through*, arriving
at the moment the user is most likely to say no, and it makes a fixed budget
read as an opening offer. The three choices are the same information with the
decision made answerable: each is an action, the user picks one per cause, and
nothing evaporates because nobody was asked.

**The remainder is a root cause of a different kind, and the report says which.**
Step 6's root cause is about *place* — the real cause sits outside the change
under review, so fixing it there would exceed the scope. The abort's remainder is
about *budget* — the cause sits squarely inside the change under review and the
pass that would have found it does not exist. They are not the same thing and the
report labels each (`kind: scope` / `kind: budget`), because the user is weighing
a different question in each: whether to spend a larger change on something
outside the diff, versus whether to keep looking inside it. What they share is
only the shape of the answer, which is why one set of choices covers both.

**Rejected.**
- **A fourth iteration when the third fixed something.** The argument is
  identical at four, and at five: a run that ends on a fix always leaves an
  unreviewed remainder, so every cap has this edge and moving the cap only moves
  the edge. What actually closes it is a *new run* — cold finder, fresh budget,
  scoped to the remainder — which the reset above already makes the correct
  shape.
- **Reporting the remainder and moving on.** That is choice 3 taken on the
  user's behalf, which `SKILL.md`'s own closing line already names as the same
  failure as never running the skill at all. An accurate description of
  something nobody was asked to decide is not a report, it is a shrug with
  detail.
- **Calling the new run a "4th pass"** in the report, the reply, or the trailer.
  It is iteration 1 of a new run. Counting it onward from three is exactly what
  the reset exists to stop — the count that once climbed to "7 iterations, 45
  found" started as one honest continuation.
- **Exempting the remainder from the pass-is-owed rule** instead of re-homing
  it. "No pass is owed here, the budget ran out" is an invented exception, and
  this file's record is that an invented exception is a documented reason to do
  the thing the rule forbids. The pass is owed; what ran out is the budget for
  taking it inside this run.

**Where this stops applying.** This bounds the *agent's* budget, not the user's.
A user who asks for another pass gets one without argument — that is an
instruction, and it starts a new run at iteration 1 like any other new work.

## A question is asked when the user sees it, not when an agent writes it

**Decision.** The user's decisions — the user's list in `SKILL.md`'s *Whose
decision it is* — count as asked only when they are in a reply the user
reads or a picker the user answers. An agent that receives a report from an
agent it spawned has received Step 9's input, not discharged Step 9: it asks
every open decision in its next reply, before anything else, through its own
picker. The report carries this itself — a headline count of open decisions
and, on any text-form report, a footer addressed to whoever holds it — and the
Step 3 rule for a pass run in the background (*Run this pass in the background
and keep working*) says what happens when the pass comes back.

**Why.** The skill is written in one voice, to "you", and every rule about the
report assumes your reply is the user's screen: *in the reply the user can
see*, *a run that ends with an unasked question has not ended*, *use the host's
picker*. Delegate the run to a sub-agent and each of those is satisfied one hop
short. The sub-agent writes the report in its reply — to the coordinator. It
would use the picker, but a sub-agent's picker does not reach the user, so it
falls back to text, and the text looks exactly like a question that has been
asked. The coordinator receives a finished-looking report and does what a
finished report invites: it summarises. Two shapes of this, both with a capable
coordinator that had read `SKILL.md` and run the hunt correctly:

- an abort relayed as a status line — *the run aborted* — with the numbered
  causes and their three options nowhere in the reply, so the user had to ask
  what they were meant to decide;
- a capped run's root causes arriving from a backgrounded pass while the
  coordinator was mid-way through other work, and sitting in its context across
  turns until the user found them.

Neither is a reading failure, and neither is evasion. The text saying otherwise
was in `SKILL.md`, read thousands of tokens earlier, and nothing in front of the
coordinator at the moment it decided what to do with the report said the
decision was still open. That is the same shape as *A skip is a value for the
trailer, not an exemption from it*: the fix goes in the text that is provably in
front of the agent when it fails, which here is the report itself. Hence the
footer — the report tells its holder that printing it has asked nobody — and
the headline count, which makes "it aborted" a visibly incomplete summary of a
line that says `3 to decide`.

The picker is why this is more than prose. It is the one mechanism in the skill
that is structural — a turn with a picker open cannot end until the user
answers — and it was already mandated. It failed to fire because it sat with
the wrong agent: the one running the skill had no picker to the user, and the
one with the picker did not know the question was still its to ask. The rule
moves the picker to the hop that has one; it does not add a mechanism.

**Rejected.**
- **A host hook that blocks the turn while a decision is owed** — a `Stop`
  hook scanning for the footer, or similar. It is the genuinely structural
  version, and it is the one thing here that depends on a particular harness.
  Other people's agents run this skill, and the reasoning in *The trailer is
  minted from the tree* about hooks that cannot be tested from the session
  that wires them applies unchanged.
- **A file of owed decisions** the run writes into the tree. The user is not a
  reader of the working tree, so it reaches nobody; and it is the agent writing
  a marker to itself, which *The hook is never told that a run is in progress*
  already declines.
- **Forbidding delegation of the run.** The architecture belongs to whoever
  invokes the skill, and the skill delegates its own steps; a rule against
  running it inside an agent would be ignored by exactly the setups it was
  written for.
- **Stating the rule more loudly in `SKILL.md` alone.** It was already there
  three times, and the agent that failed had read all three. Restating a rule
  where it was already stated changed nothing the last time either (*A skip is
  a value for the trailer*). What `SKILL.md` carries instead is the distinction
  — reached an agent versus reached the user — and a line in its *Workflow
  checklist*, which is the one part of `SKILL.md` an agent carries forward as its own
  artifact.
- **Letting the runner pick a default** — write every open cause down (choice
  2) when nobody can be asked. That is a choice made on the user's behalf, and
  *There is no fourth iteration* records why an accurate record of something
  nobody decided is not a report.
- **Asking about more.** Pulling the agent's own decisions — whether to run,
  iterate, commit a clean run — into the picker would make the picker
  something the user learns to click through, and the decisions that matter
  would be skimmed along with the ones that do not. The two lists exist so the
  boundary is checkable rather than felt.

**Where this stops applying.** Only to the user's list. It does not license
asking whether to run, whether to iterate, or whether to commit a run that
ended clean with nothing open — the anti-evasion rules stand. The footer is for
the text form: a report whose questions went through the user's picker in the
same reply drops it. And nothing here verifies anything — an agent that reads
the footer and summarises anyway has no hook behind it, and the deferred
delegation-verification mechanism would not catch it either, since it would
attest that a pass ran, not that its output reached anyone.

## The full suite is a gate on the run, not on the iteration

**Decision.** The full suite runs twice a run: at Step 2 for the baseline, and
once more immediately before the Step 9 report. An intermediate iteration's Step 7
runs the new regression tests plus whatever existing tests cover the files the fix
touched.

**Why.** Contract item 4 is a claim about what gets reported and committed —
nothing leaves the run without the closing full run, so it is checked before
anyone is told the code is clean. Only the checks on the way there are cut. A
three-iteration run pays for two full suites, where a full suite per iteration
costs four: the last iteration's would be the closing gate anyway, and the two
before it would gate work nobody outside the run can see yet. On a project whose
suite takes minutes, those two are the largest fixed cost in the loop. The signal an intermediate
iteration actually needs is narrow: a fix breaking something is nearly always a
fix breaking something near itself, minutes after it was written.

**Rejected.** The full suite every iteration. It pays
for breadth at the moment the breadth is least likely to fire, and the run pays
again at the end regardless. Also rejected: dropping the intermediate run to the
*new tests alone*. Then a fix that breaks a neighbour survives to the closing
gate, where three iterations of fixes sit in the tree at once and nothing says
which one did it — the targeted run is bought precisely to keep that attribution
cheap.

**Consequence, accepted.** When a fix breaks a test in a file no iteration
touched, the break shows at the closing gate rather than in the iteration whose
fix caused it.
The response is unchanged (fix the fix, or revert it and report it unresolved),
and the run does not end until it holds.

**Where this stops applying.** It assumes the closing gate really runs before the
report, which is the whole of its safety — a run that reports without it has
dropped contract item 4, not economised on it. It also assumes the project can
select a subset cheaply. Where it cannot — no selection, or a suite whose only
meaningful signal is end-to-end — the targeted run *is* the full run and nothing
here changes.

## A refuter judges findings, not proposals

**Decision.** Findings go to the refuter; design decisions go to the user.

**Why.** A refuter is told to default to skepticism, which is correct for "is
this bug real" and wrong for anything else — pointed at a proposed design change,
that disposition defends whatever exists today. It cost eight iterations here: a
proposal to stop emitting git commands was refuted on a plausible argument, and
the machinery it defended went on to produce 28 findings before the proposal was
adopted anyway.

**Where this stops applying.** One question about fixes is factual rather than
evaluative — *do any of these fight each other?* — and does belong with the
refuter, because a conflict found there costs a sentence and found afterwards
costs both fixes.

## Documentation written in the same session is not evidence of intent

**Decision.** A refuter's brief says which spec, design or task text predates the
change under review, and the refuter checks provenance — `git log -S "<phrase>" --
<file>`, `git diff`, `git blame` — before treating any passage as a deliberate
decision. Text that exists in no commit refutes nothing.

**Why.** Iteration 1 of a run fixed three findings; one added an in-pass circuit
breaker to a scheduled backfill job, bounding the blast radius of a systemic
failure. The implementer then documented that fix in the project's OpenSpec
`design.md` and `tasks.md` — same session, uncommitted. Iteration 2's find pass
found a real gap in the new breaker: it counted only *thrown* transport failures,
so the same failure class escaped it whenever it arrived shaped as an HTTP 200 with
an empty result, and an alternating-failure outage never accumulated enough
*consecutive* throws to trip it. Both were reproduced, with tests observed red.

The refuter assigned to that finding quoted the implementer's own fresh
`design.md` sentence — "reset the moment any call is answered … a no-result is
equally good proof the upstream is alive" — plus the matching `tasks.md` line, and
ruled it REFUTED as "a deliberate, documented design choice … the code correctly
implements what was specified, including the specific reasoning the finder is now
second-guessing." Nothing in that verdict's wording or confidence distinguishes it
from a refutation on the merits, which is what makes it expensive: a proven finding
was dropped for the one reason that cannot be checked by reading the code. It was
caught by asking git instead — `git log -1 --format=%h -S "equally good proof" --
<design.md>` returned nothing, because the sentence existed in no commit, only as
an unstaged `+` line written minutes earlier. With the "intentional" leg void, the
finding stood, and was fixed.

A second, generalizable error rode along in the same verdict: it quoted a spec rule
governing a *different decision* than the finding was about — what to write for a
row that was attempted, versus whether to keep attempting further rows — and
treated it as dispositive. Hence the second rule in `reference.md`: a passage
refutes a finding only when it governs the same decision.

**Rejected.** Keeping spec and design docs out of the refuter's brief altogether.
That gives up the refutation this step is most valuable for — a finding that
asserts something the code never promised, killed by the contract saying so — to
fix a dating problem. Also rejected: telling the refuter to discount documentation
generally, which is the same loss by degrees. What the refuter lacked was not
skepticism, it was the timestamp, and supplying that is cheaper than blinding it.

**Not a claim that refuters can no longer be fooled.** This closes one failure
mode — circular intent, where the change under review is quoted back as its own
justification. A refuter can still be wrong about reachability, about what a caller
guarantees, or about what a genuinely committed spec means.

**Where this stops applying.** Only to doc text authored in the same session as the
code, or otherwise uncommitted and in flight. Refuting a finding against genuinely
pre-existing, committed spec is exactly what a refuter is for, and nothing here is
a licence to discount it: a committed contract saying the behavior is intended is a
real refutation, and provenance checked once and found to predate the change settles
the question rather than reopening it.

## Step 6's fixer is a choice; the refuters and the next find pass stay cold

**Decision.** Step 6's fix may be written by the orchestrating agent itself,
by this iteration's Step 3 finder resumed via `SendMessage`, or by a fresh agent
on the strongest available model. Resuming the finder is an option for when it
saves tokens, not a rule. Whoever writes it gets the same inputs: the surviving
findings, the refuter verdicts, and Step 5's fix-conflict notes.

**Why.** Resuming the finder is a token optimisation: it has already read
every changed file, traced each candidate's reachability and run the
candidates, which a cold fixer spends its first tokens rebuilding. There is no
independence to protect in who fixes: the fixer is handed the surviving
findings as facts, and the refuters have already done the checking.

**Consequence, accepted.** A finder or orchestrator fixing findings it framed
may defend that framing rather than notice a simpler fix. Two things bound
that: Step 6's prevention question ("is there a better approach?") is asked
whoever fixes, and Step 8 gives the fixes a fresh pair of eyes: the next
iteration's finder is cold, and when the cap ends a run on an iteration that
fixed something, those fixes become a `budget` cause offering a new run.

**Rejected.**
- **Requiring the resumed finder.** As a rule it went unfollowed, since the
  orchestrator often holds the findings and the code already and writes the
  fix faster itself, and an unfollowed rule teaches agents to break rules
  quietly. A choice stated as a choice is followed.
- **Requiring a fresh strongest-model fixer every time.** It re-bills the
  finder's whole investigation for no independence gain.
- **Retiring the byte-stable prompt prefix rule** shared between Steps 3 and 6.
  It still governs a fresh fixer and the Step 3 spawns, which repeat every
  iteration.

**Where this stops applying.** The choice is about who writes the fix only. The
independence safeguards stay fixed:

- **Step 5's refuters** are always fresh. Their whole value is that they have
  not seen the finder's reasoning (see *A refuter judges findings, not
  proposals*). Resuming the finder as a refuter, or letting one refuter see
  another's reasoning, destroys the step to save its cost.
- **Each iteration's Step 3 finder** is fresh. Step 6 rewrites the files, so a
  resumed finder's context describes code that no longer exists, and the record
  in *An iteration that fixed something is never the last one* is that
  iteration 2 finds bugs iteration 1's fixes created, which only a fresh read
  of the fixed code catches. For the same reason, a resumed fixer is only ever
  this iteration's finder.

## Triage applies to the hook's own reports

**Decision.** A hook report is an input to triage, not an instruction to run the
whole skill.

**Why.** It sets the price of a false alarm. A hook that fires wrongly and costs
a thirty-minute run is one people uninstall; one that costs ten seconds of triage
plus an amended trailer is one people tolerate while it gets fixed.

**Not a licence.** It does not make a wrong report harmless — repeated misfires
are a bug in the hook to be fixed, not a cost to absorb. It stops one wrong
report from costing a working session, and nothing more.

## The trailer rule is stated inline, not only pointed at

**Decision.** `SKILL.md` states at the commit step that the trailer is passed as
`--trailer` and never typed into the message. `reference.md` keeps the
explanation, the shapes table and the worked examples.

**Why.** Two commits in one week landed with a hand-written `Bug-hunter:` line
and no trailer git could see, and the hook reported both. One was the main
agent, one an independently-run subagent on an unrelated fix; both were repaired
after the fact with `git commit --amend --trailer`. `reference.md` already said
all of this, correctly — neither agent had opened it, because `SKILL.md`'s
commit step only pointed at it, and a pointer gets followed after the mistake
rather than before. By the time an agent reaches the commit it has the whole
message composed in its head and runs `git commit -m` with the line already in
it. Nothing in the main flow said that step had a sharp edge, so nothing
interrupted that.

**Rejected.** Copying the trailer-placement section into `SKILL.md`. What failed
was not a missing explanation but a rule that was absent from the flow, and two
copies of a table drift apart — the failure this file's opening is about. What
is inline is the rule, the verify command, and the repair; the *why* stays
here in one place.

**Measured, because the usual account is wrong.** "A blank line before it
makes it a new paragraph" is not the failure — a `Bug-hunter:` line alone in the
last paragraph parses fine, blank line and all. The shapes that actually lose it
are anything landing after it in a later paragraph (the mandated
`Co-Authored-By` footer is the common one), a prose line beside it in the same
paragraph, and an unindented wrap. `reference.md` gives the measured shapes.
Run the shapes against a scratch repo before writing
this kind of claim down.

**Where this stops applying.** Only to rules an agent *executes* at a named step,
where getting one wrong produces a wrong artifact. Procedure — how to drive a
test red, how to shape a report — stays in `reference.md`. Inlining that class
too is how `SKILL.md` becomes the document nobody finishes.

## Scripts are found from the skill's base directory

**Decision.** Every instruction that names one of this skill's scripts builds
its path from the skill's base directory: the directory holding `SKILL.md`,
which Claude Code prints on a "Base directory for this skill:" line ahead of
the skill's text. The agent writes that path out in full.

**Why.** The skill is not always loaded from a home directory. Igor loads its
workers' skills from a pinned directory with `claude -p --bare --plugin-dir`,
where `~/.agents/skills` and `~/.claude/skills` are missing, or hold a
different, unpinned copy that would run in place of the pinned one. A
permission granted by path into the pinned directory also denies a command
that names a home-directory path. The base-directory line names the directory
the skill was actually loaded from, in every case measured (Claude Code
2.1.296, 2026-10-11):

- installed in `~/.claude/skills` as a link into the clone: the line gave the
  link, `~/.claude/skills/prose`, not the clone;
- loaded with `--plugin-dir` from a plugin whose `skills/<name>` is a link: the
  line gave `<plugin>/skills/<name>`, the link again. The skill's name gained
  the plugin's prefix (`<plugin>:<name>`).

The scripts resolve anything further, such as the shared library, from their
own resolved location, so a path through a link works.

**Rejected.**
- Home-directory paths, tried in turn (`~/.agents/skills/...`, then
  `~/.claude/skills/...` when the first is not executable). They cover the
  installs `manage-skills` makes and nothing else, and on a server they can
  silently pick the wrong copy.
- `${CLAUDE_SKILL_DIR}` in `SKILL.md`. Claude Code replaces it with the same
  path, but only in the text of the skill it loads: an agent that reads the
  skills another way, and `reference.md` read with a file tool, would see the
  placeholder itself.
- Searching the filesystem for `bug-hunter/scripts/`. It is slower and vaguer
  than a path the agent has already been given.

**Where this stops applying.** This is only about *locating* the scripts. The
minting mechanism — `git write-tree` over the staged index, run after the last
`git add`, output passed as `--trailer` — does not depend on it. Only the
path to the script is absolute; the git commands the script runs act on the
repository the agent is in. The
hook is wired by `manage-skills` with the script's resolved path. Its report
names no script; it names a SKILL.md section.

## The commit is assembled by a script, not by hand

**Decision.** `SKILL.md`'s commit step names one command —
`scripts/commit-with-trailer.sh -F msg.txt <Bug-hunter value>
[<Co-Authored-By value>]`, or with the message as `<subject> <body>` in place
of `-F msg.txt` — for every commit this skill makes, skips included.
The hook's report shows no `git commit … --trailer …` example and names no
script. `--trailer` and `mint-trailer.sh` are
the mechanism; `reference.md` documents them as what the script does, not
as what the agent types.

**Why.** The two entries above each answer the same failure — a `Bug-hunter:`
line typed into the message body — and each is correct: the rule is inline, in
bold, with the exact command shown twice, and the mint step has a path that
resolves. With both in place, agents still typed the trailer into `-m`,
several times in one evening, in a session with `SKILL.md` loaded. So the
failure is not ignorance of the rule. It is assembly under time pressure: a
"trivial docs commit" arrives with the message already composed, `-m` is the
habit, and the trailer goes where the `Co-Authored-By` footer goes — the body.
A rule that says "assemble it differently" competes with that habit at the
moment the habit is strongest and attention is lowest, and it loses some
fraction of the time no matter how it is worded.

A script removes the assembly. The trailer value is an argument, and the only
way to supply it is the right way; the skip-or-mint decision is read off that
value rather than remembered; the `Co-Authored-By` — the footer that actually
pushes a hand-written trailer out of the block — is an argument too; and the
script's path is worked out once, for the wrapper, because it finds
`mint-trailer.sh` next to itself. What is left to get wrong is the one thing
that was never the problem: where the skill is.

The hook's report is the one text an agent provably reads at the moment of
failure — every one of the repaired commits was repaired because the report
said so. When the report carried a hand-built `git commit -m … --trailer …`
example, an agent acting on it re-did by hand the assembly step that had just
gone wrong. So the report shows no command: it names *If you are an agent
about to commit*, whose first rule shows the commit script, so the agent reads
the whole commit step rather than a copy of part of it.

**Rejected.**
- Stronger prose, or a third example. Two bold statements and two examples had
  already failed on the same agent in the same session; this file's opening is
  about not re-solving a solved problem the same way a few lines away.
- Having the script stage as well as commit. What to stage is a judgement
  (*Committing*: never `git add -A`), and folding it in would make a
  correctness tool decide scope.
- Having the hook print the exact repair for the reported commit. That is the
  remedy machinery *The report states facts and stops* rejects: the hook
  cannot see the reader's HEAD.
- Keeping the hand-typed `git commit … --trailer` form in `SKILL.md` beside
  the script "for when the script is not installed". A second documented way
  is the one that gets used under pressure, and wherever the skill is, its
  `scripts/` directory carries the script.

**The script's guards.** Running this skill over the script found each of
these as a reproduced bug; each is a rule the script enforces rather than a
one-off patch:

- **A `$(...)` inside another command's argument list is not covered by
  `set -e`.** `set -- "$@" --trailer "$("$mint")"` carried on when the mint
  failed, because `set` itself returned 0, and handed `git commit` an empty
  `--trailer ""` — which git 2.54 refuses and every earlier git with `--trailer`
  (Apple's 2.50.1 on this machine included) accepted, landing the commit with
  its binding missing or its block split. Capture to a variable with `|| exit`
  first; never let a failing-capable substitution ride inside `set --`.
- **The values are validated before anything with a side effect runs.** An
  empty or whitespace-only value became `Bug-hunter:` with nothing after it,
  which git reads as no trailer. A line break inside argument 3 *or* 4 landed
  an unindented continuation that ended the trailer block for everything after
  it — the freshly minted binding included — with the wrapper exiting 0 and the
  hook then advising "use the wrapper". Both are refused with exit 2; trailing
  whitespace is trimmed rather than refused (the shared library trims
  surrounding whitespace from every trailer value), because a heredoc-built value ends
  in a newline and git trims it anyway. *Rejected:* indenting the continuation
  so git reads one folded trailer — a legitimate shape the hook already
  `unfold`s, but a more generous contract with more surface, and a two-line
  reason belongs in the report, not the trailer.
- **The commit pins `trailer.ifexists`, `trailer.ifmissing` and
  `trailer.separators` for that one command.** git matches trailer tokens by
  prefix, so `Bug-hunter-Tree` "already exists" whenever `Bug-hunter` does: a
  user's `ifexists=replace` made the mint overwrite the `Bug-hunter` trailer,
  `doNothing` dropped the mint, `ifmissing=doNothing` dropped all three. The
  write side of the same principle the hook's `g()` applies with
  `log.showSignature=false`: git means git, not git plus the user's config.
- **Not guarded, on purpose:** a skip value with a leading space
  (`" skipped …"`) would miss the `[Ss]kipped*` test and get minted. Cosmetic — the binding is a
  true statement about the landed tree, the hook and the audit ignore it, and
  the input is a typo. The trim above removes it incidentally; no code exists
  for it on purpose.

Two more guards of the same kind as the first three, each for a value the
script would otherwise trust without looking at it:

- **The subject is checked for emptiness too.** `git commit -m ""` is refused
  by git; `git commit -m "" --trailer "Bug-hunter: …"` is not, because the
  trailer makes the message non-empty — and then the trailer *is* the title
  paragraph, so git reads no trailer at all. Unchecked, the wrapper would turn
  a refusal git would have made into a landed, unchecked commit. Refused with
  exit 2; the
  trim is used for the test only, and the subject reaches `-m` as given.
- **The value the script mints is held to the same standard as the two it is
  handed.** A `mint-trailer.sh` that captured `git write-tree 2>&1` put
  anything git said on stderr while succeeding — `GIT_TRACE=1`, a
  `core.fsmonitor` hook path from another machine — ahead of the hash, and
  the wrapper passed that two-line value straight to `--trailer`. The wrapper
  requires exactly one line of `Bug-hunter-Tree: <hex>` and exits 1 otherwise,
  naming what it got, and `mint-trailer.sh` keeps stderr apart (below).

**Not guarded: a `#`-first subject under a user's `commit.cleanup=strip`,**
which git deletes after the wrapper accepts it. Plain `git commit -m "#123 …"`
is refused by git under that setting, so a user with that setting already
writes subjects git accepts. A `-c commit.cleanup=whitespace` pin would be the shape if a guard is
ever wanted, since `core.commentChar` makes any textual check a guess.

**Where this stops applying.** The script creates a commit; it does not amend
one. Adding a trailer to a commit that already landed — the triage table, a
hook report on a local commit — is `git commit --amend --no-edit --trailer
"…"`, because amend is exactly the case where "which commit is HEAD for the
reader" matters and that judgement belongs to the reader. Nor does the script
change what the binding attests to: an agent that calls the script with counts it
invented still passes, as *The trailer is minted from the tree* already says.
And the `commit` skill's own path when bug-hunter is not installed has no
script to call and keeps `--trailer`.

**The mint and the hook are guarded too.** `mint-trailer.sh` captures
`git write-tree`'s stdout and stderr separately — a temp file for stderr, read
back only for the failure message — so a successful write-tree cannot leak
anything onto the same line as the hash, whatever `GIT_TRACE` or a stale
`core.fsmonitor` path does. The hook's `g()` pins `trailer.separators=:`
alongside `log.showSignature=false`, the read-side half of the trailer-config
problem the write-side pin above covers: without it, a repo configured without
`:` in that set blinds the hook to a real, correctly-bound trailer. Both are
exercised by their own tests (`test_mint_trailer_does_not_leak_stderr_into_a_successful_binding`,
`test_a_nondefault_trailer_separators_config_does_not_blind_it`), not just
described here.

## A run writes to the code under review, never to this skill's own files

**Decision.** What a run learns — an approach reverted, a finding refuted, a gap
the user chose to accept — is knowledge about the codebase under review, and it
is recorded there. This skill's `DECISIONS.md` is about this skill's design; a
run touches it, or any other file of the skill's, only when the skill is itself
the code under review. Stated in `SKILL.md`'s *Never* list, at Step 9's
write-down, and in `SKILL.md`'s header, which sends Step 6 to the codebase's own record
before a fix.
Where in the codebase: its stated convention (`AGENTS.md`, `CLAUDE.md`,
`CONTRIBUTING.md`) first, then a home it already has, then a comment at the
site for a rejection about one site, and a new file only when none of those
exist — `DECISIONS.md` beside a `SKILL.md`, `docs/decisions.md` elsewhere. Step
5's refuter brief and Step 6's pre-fix read name the same record.

**Why.** Wording such as "add it to the skill's `DECISIONS.md` (create one if
there is none)", or a header sending Step 6 to this file "before writing a
fix", reads correctly only while this skill reviews itself, where the code
under review and the skill are one directory and "the skill's `DECISIONS.md`"
and "the codebase's record" name the same file. Pointed at anything else, the
two meanings split, and such sentences resolve to the wrong one: with that
wording, a run over an ordinary TypeScript project reverted two approaches,
and the agent following Step 9 proposed creating a `DECISIONS.md` for it — a note about
that project's behaviour, headed for a file about how bug-hunter works, where
nobody debugging that project would read it. The project's own `AGENTS.md`
already said rejected alternatives belong in an OpenSpec change's `design.md`,
and its source recorded one-site rejections as comments in a settled idiom.
Neither passage led there; the user had to ask what the agent meant.

A fallback chain alone does not fix this. Step 9's option 2, writing an
accepted gap down, places it by a chain — a spec's Open Questions, an existing
change, `docs/`, the closest README — and that chain is fine for gaps. Both
kinds of record start instead at the codebase's stated convention, and a
rejected implementation approach goes in a comment at the site, which is where
it is read: by the person about to make the opposite choice, standing at that
line.

**Rejected.**
- Reading it as a gap and adding a chain under "the skill's `DECISIONS.md`, or
  the codebase's equivalent". The phrase presumes a referent most subjects lack,
  and it keeps the wrong default; the addendum is what gets skipped under
  pressure.
- One chain for both kinds of record. They differ in reader: a rejection is read
  by someone about to make the opposite choice, which is why it can live at the
  site; a gap is read by whoever picks it up later, who is standing nowhere in
  particular. One lookup, two lists of homes.
- A root `DECISIONS.md` as the fallback for any codebase. That imports this
  repository's convention into someone else's; `docs/decisions.md` sits beside
  the `docs/open-questions.md` option 2 already creates.
- Moving the chain to `reference.md` and pointing at it. Placement is a rule an
  agent executes at a named step, and getting it wrong produced a wrong
  artifact; per *The trailer rule is stated inline, not only pointed at*, the
  rule is inline and `reference.md` keeps the shapes.

**Where this stops applying.** When the subject under review is this skill, it
is the codebase, and every rule above lands here: a run over `scripts/` or
`SKILL.md` writes its reverts to this file. Nothing
here changes what an entry contains — the decision, why, what was tried and
rejected, and where it stops applying — only where it goes.

---

## A caller that commits gets the result, not the commit

**Decision.** A brief that says "caller commits" runs the whole skill and stops
at Step 9 before the commit. The run leaves the change staged, prints the
report, and ends with a fixed result block that `scripts/caller-result.sh`
mints and prints: the `Bug-hunter:` and `Bug-hunter-Tree:` lines, then the open
decisions with a count. The caller commits, passing the two lines through as trailers.

**Why.** Some callers build commits themselves — Igor
(adamstallard/igor#139) creates them through GitHub's API after an LLM step and
never runs `git commit` locally. The skill already had the pieces: Step 9's
"commit or leave it for review", and the hand-off footer for a run inside
another agent. What it lacked was a contract a program can rely on: a trigger,
a place to stop, and output in a shape a parser reads.

The mint moves with the commit, not ahead of it. A skill signs the snapshot it
worked on, and whatever creates the commit makes its tree equal that snapshot —
the same rule the commit script follows, where minting and committing happen
at the same moment. Here they are two moments, so the caller carries the
obligation the commit script discharges on the ordinary path.

Open decisions go into the block because a headless run has no picker that
reaches anyone. *A question is asked when the user sees it* already says a
report that reached an agent has asked nobody; the block makes that hand-off
explicit and parseable.

**A script prints the block; the agent never types it.** `scripts/caller-result.sh`
takes the `Bug-hunter:` value and the open decisions, runs the mint itself
(none for a skip), and prints the block through the shared library's
`result-block.sh`, the format's one definition. An agent writing the block by
hand, copying the mint's output into it, is the assembly *The commit is
assembled by a script, not by hand* removes: hand-typed trailers went wrong
under pressure however the rule was worded, and a block a program parses fails
the same way — a line retyped, a count off by one, a tree line from an earlier
mint. This holds for every skill that ends this way, which is why the format
lives in the library.

**Rejected.**
- **A prompt-only convention in the caller** — "run bug-hunter, but don't
  commit, and print the trailer". It drifts: each caller words it differently,
  and nothing in this skill says where to stop, when to mint, or what to print.
  It also fights Step 9, whose commit step is written to be hard to skip; a
  caller's sentence against that text loses some of the time, the same way
  prose lost to the habit in *The commit is assembled by a script*.
- **Reusing report-only mode.** It leaves the change for a person to review
  and prints nothing a program can take. It mints nothing, so the caller would
  have to mint itself — recalling the step the binding exists to make
  unrecallable.
- **Answering open decisions by default when nobody can be asked.** A choice
  made on the user's behalf; *A question is asked when the user sees it*
  rejects it for the same reason.
- **The block written by hand from a documented format,** for the reasons in
  the paragraph above.

**Where this stops applying.** Only when the brief says so. A run inside
another agent with no such phrase commits as usual — the `commit` skill relies
on that. The mode moves the commit and nothing else: triage, the loop, the
full-suite gate and the report are unchanged, and a caller cannot use it to
skip them. The binding attests to the tree at the mint; it says nothing about
a commit whose tree differs, which the hook reports as it would any other.
The script ends at its own output: the agent still relays that output into
its reply, and a caller parsing the reply gets whatever the relay kept. SKILL.md
says to end with it whole and unedited; nothing enforces it.

---

## Other skills' trailers ride on this skill's commit

**Decision.** Step 9 commits once with every installed
trailer skill's value, under the shared library's rule
([Every installed skill's trailer, on one commit](../../lib/commit-trailer/DECISIONS.md#every-installed-skills-trailer-on-one-commit)).
When prose is installed, Step 9 runs its two `check` calls and passes the
`Prose:` value to `commit-with-trailer.sh`.

**The script's argument rule.** Leading `--verified-value <verifier> <Key>
<value>` families, any number, passed to the library unchanged, which
validates them; then `--`, required after a family; then the four positional
arguments. Why each part:
- **Only `--verified-value`.** The script adds the Bug-hunter family and
  `Co-Authored-By` itself. A `--minted` or `--minted-by` family would be a
  second mint path the script does not vouch for, and `--co-authored-by` a
  second way to pass the fourth argument. Any other word in front is read as
  the subject, so the library's option names are refused there, exit 2.
- **`--` required after a family.** Each family takes three words, so an empty
  unquoted variable inside one, or a forgotten `--`, shifts the subject, body
  and value one place. Requiring `--` refuses that, as the library does for
  its own options.
- **`--` allowed with no family,** so the separator means the same in both
  forms; a subject of exactly `--` is refused.

**Rejected.** The library's other options passed through as well: nothing
needs them, and each is a way to land a family this skill did not mint.

---

## Triage reads the diff, not a label

**Decision.** Triage classifies a change by what its diff touches —
formatting only, a pure rename or move, only docs, tests or specs, git's own
revert or merge — and reviews everything else. Nothing in this skill asks for
a commit message first or reads a subject prefix.

**Why.** The public skills impose no commit convention, and reading a label
would build one in: agents would write the message first with an honest label
(`WIP:`, `STYLE:`, `CHORE(move):`, `DOCS:` and so on) for triage to use as a
skip signal. The label can never be decisive. A label skips only if the diff
agrees with it, so the diff makes every call, and the label is a hint that
costs a convention in every repository that runs the skill.

**The exception: work in progress.** It is the one intent a diff can't show —
half-finished logic looks exactly like finished logic. So a checkpoint is
skipped only when the user asked for one in the conversation, never because a
subject says so. It still defers rather than exempts: the code is reviewed when
it lands in a commit that is not a checkpoint.

**Rejected.**
- **Labels as an optional hint.** Any label triage reads is a convention agents
  learn to write, and a repository with a different one gets wrong skips or
  reviews it can't explain. The hint added nothing the diff didn't already
  decide.

---

## Commands run in the main loop; small diffs are triaged there too

**Decision.** The run itself runs the test suite (Steps 2 and 7) and triages a
diff of up to about 300 changed lines (Step 1). Neither is handed to a
sub-agent; a larger diff is still triaged by a small, cheap model.

**Why.** Every sub-agent costs about 23k tokens before it does any work, so a
"cheap" agent that only runs `python3 -m unittest` cost about 24k tokens, where
reading the command's output in the main loop costs well under 1k. A benchmark
of 7 staged changes, each run once with this design and once with a version
that handed both to sub-agents (14 runs, with skill-creator's benchmark
harness), measured it:

- **Tokens:** 4.64M to 3.02M across the 14 runs, 35% fewer; 24 to 44% per
  change. A clean change spawns one sub-agent, the finder, not four.
- **Time:** about 15% shorter.
- **Effectiveness:** unchanged. Every seeded bug was found, proven red and
  fixed in both versions, clean changes were left alone, and docs-only changes
  skipped at triage.

**Where it stops applying.** The test set had nothing that either version
missed, so it shows this decision costs no effectiveness, not that a riskier
one would cost none. Running a command and reading a diff are the same work
wherever they happen, which is why this decision needed no harder cases.

**Rejected.**
- **Handing the test suite and small-diff triage to cheap sub-agents,** for
  the cost above.
- **Skipping the refuter when the red test matches the finder's prediction.**
  It would save about 15%, but in the benchmark the refuter killed real false
  positives (a rounding display, an extra-key crash outside the documented
  record shape). Not without a test set that can show the loss.

---

## A property finds the candidate; an example proves it

**Decision.** Step 3's finder may search for a counterexample with a property
where the code under review maintains an invariant that a spec, a comment or a
name states. The regression Step 4 commits is the shrunk counterexample,
written as an ordinary deterministic test, never the property. The search uses
the project's own property library or a seeded loop in an unstaged scratch
file, installs nothing, stops after a few hundred runs or a few seconds per
property, and runs only where an invariant is stated. Keeping the property as a permanent test is a Step 9
recommendation.

**Why.**
- **The committed test is the example.** Step 4's contract is a red observed
  for the predicted reason. A property checks many inputs, so even with a fixed
  seed its red can come from a different counterexample than the one predicted,
  and the inputs a seed produces change when the library or the generator
  changes. The shrunk input is the predicted bug and nothing else, and fails
  the same way every time.
- **No dependency is installed.** Adding one changes the user's project
  (its lockfile, its supply chain, its build) as a side effect of a check, and
  committing a property usually needs one. Whether to take that on is a design
  decision, which is why keeping the property goes to the user in Step 9 with
  its cost named, never in quietly.
- **Only stated invariants, and only within a bound.** This skill runs before
  every commit. An unbounded search, or one over invariants the finder made up,
  would add its cost to every commit and report the finder's guesses about
  intent as bugs. A stated invariant is a promise the code already makes. Step
  3's finder runs in the background while the run goes on, and the bound keeps
  the search from outlasting it.
- **Reachability is still traced.** A generator reaches states no caller can
  build, and a shrinker minimises toward them: the smallest failing input is
  often one the constructor or a mutex rules out. A shrunk failure is observed,
  which satisfies Step 3's rule to run a candidate before reporting it; it is
  not reachable until a real entry point is named.

**Rejected.**
- **Committing the property as the regression.** Not deterministic, so not a
  red in Step 4's sense, and it usually brings a dependency with it.
- **Installing a property library for the search and removing it afterwards.**
  The project is changed while the run is in flight, and the lockfile churn has
  to be undone exactly; a seeded loop in a scratch file finds the same bugs on
  the invariants this is for.
- **Property search on every change.** A cost on every commit, for changes
  that state no invariant to check.

**Where this stops applying.**
- **The bound** is set by bug-hunter running before every commit. A run the
  user asks for outside a commit, to hunt one module deeply, may search longer.
- **The no-install rule** stops applying once the user has chosen a property
  library for the project, through Step 9 or otherwise.
- **The example-only commit** does not stop applying: it is Step 4's contract.
  A property the user chooses to keep is a guard added beside the regression,
  never in place of it.

---

## Mutants are made by agents, in a throwaway copy

**Decision ([shared-skills#39](https://github.com/adamstallard/shared-skills/issues/39)).**
Where the changed functions have tests, Step 3 checks that the tests pin
them by mutating them. Fresh mutation subagents do it, never the code's
author and never an external tool, each from
[mutation-brief.md](mutation-brief.md) handed over verbatim:

- **Scope:** once per run, within one cap. Iteration 1 mutates the
  functions the staged change touches that have tests; a later iteration
  mutates only the functions the last iteration's fixes touched that have
  tests, within what the cap has left.
- **Where:** every mutant lives in a throwaway copy of the repository, never
  the real tree, and every test run has a `gh` shim first on `PATH` that logs
  and refuses each call. `SKILL.md`'s *Never* list includes "mutate source
  in the real tree".
- **When:** in Step 3, in the background, beside the finder and each other,
  and never holding up Steps 4–7
  ([below](#mutants-never-hold-up-the-hunt)).
- **A survivor is a lead, never a finding.** It goes to the Step 3 finder,
  which reports a candidate only once it has observed a real wrong outcome;
  that candidate then goes through Steps 4–7 like any other.
- **A survivor with no bug behind it gets a behavioural test**, written by
  the Step 4 prover in the commit being checked, observed red on the mutant
  and green on the real code. No test that reaches into internals. A
  refuter then reviews it; code judged dead goes to a refuter too. See
  [the next entry](#the-refuter-checks-survivor-tests-and-dead-code).
- **An equivalent survivor**, one no behavioural test can kill, is ignored
  and counted.
- **The operators** are the brief's eight. Arid code is excluded: Google's
  term for code whose tests rightly don't pin it, such as logging, metrics
  and timeouts, which the brief lists. The cap is one mutant per line per
  operator and 40 a run, kept in the priority order the brief gives.

**Defaults set by the implementation, not by the decision in #39:**
- At most three mutation subagents run at once.
- A mutant killed only by a known-flaky test is rerun serially before it
  counts.
- The mutation subagents run on a capable model.
- A mutant that exceeds its time budget counts as killed, and is reported
  as a timeout so the count can be read either way.

A mutant that survives the focused tests is rerun against the tests near
its function before it counts as a survivor, as
[its own entry](#a-survivor-is-rechecked-against-the-tests-near-its-function) says.

**Why: a trial on igor (TypeScript) at `75a2fb5`, whole modules, against
[mutator](https://github.com/unclebob/mutator).**

| module | mutator | agents |
|---|---|---|
| `conditions.ts` | 113 mutants, 24 survivors, 97 s | 234 mutants, 36 survivors (27 real gaps, about 9 equivalent), about 47 min |
| `gh.ts` | 20 mutants, 6 survivors, 61 s | 85 mutants, 29 survivors (28 real gaps), about 24 min |

- **The agents took about 30 times as long, and that is accepted.** They
  found the gaps that mattered most, which mutator missed. They run in the
  background beside the finder, and on one commit's functions rather than
  the whole modules the trial timed.
- **The gaps mutator missed:** return-value replacement in `observes`, a
  function in `conditions.ts`; request bodies that never
  reached `gh`; `ghGraphql` never executed by any test. A judge agent wrote
  behavioural tests for the 8 survivors, from the agents' runs, most likely to hide a bug: all 8
  passed on the real code and failed on the mutant, so all were real test
  gaps, and none was a bug.
- **About a third of mutator's survivors were equivalent**, and it labels
  none, so each costs a reader's judgement.
- **mutator found one class the agents' checklist in the trial lacked:**
  removing `?.`. It is the brief's item 7.
- **The copy and the shim come from two incidents in the same trial.** An
  improvised mutant ran `git config` in a real working tree, and igor's
  suite called the real `gh` about 184 times.
- **Parallel test runs made igor's timing tests flaky**, which is why
  concurrency is capped and flaky kills are rerun serially.

**Why these operators, from the research.** The brief's eight keep AOR,
LCR and ROR, take statement deletion from Google, and add return-value
replacement and null-guard removal, which the trial found productive. They
drop ABS, as Google did, and UOI, which Google found among its least
productive.
- Offutt et al.'s selective mutation: five operator classes come close to
  the effectiveness of the full operator set of Mothra, an early
  mutation-testing system. They are absolute-value insertion (ABS),
  arithmetic operator replacement (AOR), logical connector replacement
  (LCR), relational operator replacement (ROR) and unary operator insertion
  (UOI).
- Google's [Practical Mutation Testing at Scale](https://arxiv.org/html/2102.11378v2)
  uses AOR, LCR, ROR, UOI and statement-block removal, and dropped ABS as
  unproductive. It skips arid code, allows one mutant per changed line, and
  caps at 7 times the number of files. ROR was its most productive operator,
  which is why relational changes come first in the cap's priority order.
  Suppressing unproductive mutants by developer feedback raised its share of
  productive mutants from 80% to 89%, which is why the report records
  per-operator counts.
- Just et al., [FSE 2014](https://homes.cs.washington.edu/~rjust/publ/mutants_real_faults_fse_2014.pdf):
  the common operators' mutants couple with 73% of real faults.

**Rejected.**
- **An external tool** (mutator, trialled above). It is blind to the
  judgement the agents bring, missed the most consequential gaps, and labels
  no equivalents.
- **The full operator set.** More noise, more equivalent mutants, more
  cost, for little Offutt's five classes miss.
- **`git worktree add` for the copy.** A worktree shares the real
  repository's config, hooks and refs, so a mutant's `git config` lands in
  the real one. A plain `cp -R` has the same flaw when the real tree is
  itself a worktree, whose `.git` is a file pointing at the shared
  repository. The copy is a local clone with its working tree laid over it;
  [mutation.md](mutation.md#running-the-mutants) has the commands.

**Open.**
- How bug-hunter finds a function's focused test command, where the runner
  offers no obvious selection. The run chooses by hand and names it.
- Whether the shim extends to other networked CLIs.
- Keeping the operator list good over time: the report records
  per-operator productivity for review, and replaying past bug-fix commits
  would show which operators find real faults.

**Where this stops applying.** Mutation is evidence about the tests, not
the code, so nothing it finds is reported until the finder has observed a
real wrong outcome. It runs only where tests cover the changed functions.
The operators and the arid list were tuned on one TypeScript trial; in a
language with other idioms, the brief's "or the language's equivalent" is
doing work no measurement here has checked.

## The refuter checks survivor tests and dead code

**Decision ([shared-skills#39](https://github.com/adamstallard/shared-skills/issues/39)).**

- **A fresh refuter reviews every survivor test**, against the spec and
  the code's callers: does it assert what the code should do? One it
  rejects is deleted, and its survivor goes back to the finder as a lead.
- **A survivor test may strengthen an existing test** by adding assertions,
  with the same proof: green on the real code, red on the mutant. So
  `SKILL.md`'s rule for existing tests is: never weaken, delete or skip an
  existing test, or change its assertions; adding assertions under that
  proof is the one change allowed. Deleting stays forbidden even for a
  test that asserts nothing, since it still catches a crash. The refuter
  reviews a strengthened test like a new one, and rejecting it removes
  only the added assertions.
- **Dead code goes by how sure the claim is.** Provably dead code is
  removed by the fixer without a refuter: unreachable by construction, an
  unexported function with no reference in the repository, or a value never
  read. Code judged dead on any other ground goes to a fresh refuter, who
  tries to show it live by a four-item checklist
  ([mutation.md](mutation.md#step-5--survivor-tests-and-dead-code)); with no live
  path found, the fixer removes it, and with one, the survivor becomes a
  gap and gets a test. Trust-boundary checks and exported code are handled
  as the [next entry](#a-boundary-check-gets-a-test-exported-code-gets-a-search)
  says. A removal that turns any test red is reverted;
  one that keeps them green ships in the commit being checked, and is
  reported.

**Why.**
- **A test green on the real code pins what the code does, right or
  wrong.** If the finder took a bug for a gap, its test pins the bug, and
  a later fix then looks like a regression. A reader without the finder's
  reasoning catches that, as Step 5 already does for findings.
- **A weak existing test is usually the right place for the assertion.**
  It already sets up the case the survivor needs, so a new test would
  repeat that setup beside it. Only adding is allowed, under the mutant's
  proof, so the change can only make the test stricter.
- **Removing code is a change, so the claim that it is dead needs
  checking.** Where the claim is a fact of construction, a refuter adds
  nothing. Otherwise the checklist names the ways code that looks dead
  turned out live: real error paths, boundary checks, exported API and
  dynamic use.

**Why this fits the refuter.** A refuter judges findings, not proposals
([above](#a-refuter-judges-findings-not-proposals)), because its skeptical
default defends whatever exists when pointed at a design change. "This test
asserts intended behaviour" and "this code is never reached" are factual
claims about the code, true or false, with a skeptic's job to break them.

**Rejected.**
- **Keeping every survivor test without review.** It trusts the finder's
  classification of gap against bug, which is the one judgement mutation
  cannot check.
- **Dead code always as a Step 9 recommendation.** It hands the user a
  decision the evidence usually settles.

**Where this stops applying.**
- **Refuter review of a test** covers only tests written for a mutation
  survivor. A regression test for a proven bug is checked by its red, and
  Step 5 judges the finding it proves.
- **Removing dead code** covers only code a survivor exposed, inside the
  functions the change touches. Code that only looks unused elsewhere is
  outside the change, and Step 6's scope rule applies.
- **Adding assertions to an existing test** is allowed only for a mutation
  survivor, proven by its mutant. Anywhere else, an existing test's
  assertions are never changed.

## A boundary check gets a test; exported code gets a search

**Decision ([shared-skills#39](https://github.com/adamstallard/shared-skills/issues/39)).**

- **A survivor in a check at a trust boundary, where outside data enters,
  is a gap, never dead code.** Step 4 writes a behavioural test that sends
  in the bad input the check guards against, observed green on the real
  code and red on the mutant, and a fresh refuter reviews it like any
  survivor test. The check is never removed, and the user is never asked.
- **Exported or public code with no caller in the repository is searched
  for before anyone is asked**: the other repositories the agent can
  reach, by `gh search code` in each organisation it can see, and the
  repository's own configuration. A caller found makes the code live: it
  is a gap, and gets a refuter-reviewed test of its public contract, with
  no question. Only when the search finds nothing does it become a Step 9
  recommendation, asking what only the user may know: whether anything
  outside the repository uses it. It has three options: remove it, keep it and add a test of its contract, or
  skip. Keeping it is the safe default; removal needs the user's yes.

**Why.**
- **A boundary check exists to reject data the repository does not
  control**, so a survivor there means no test sends it that bad input.
  Nothing in the repository can show the check is never needed, and a
  removal there is invisible to the tests, which never send the input it
  rejects. A test with the bad input is cheap, and proves the check works.
- **The search answers most exported-code cases from evidence.** The
  inquisitor, a skill that vets agents' questions before a person sees
  them ([igor#211](https://github.com/adamstallard/igor/issues/211)),
  applies the same filter first: a question the evidence already answers
  is not put to a person. Only the fact no search can
  reach, whether a private or unknown caller exists, goes to the user.
- **Removing is the one costly choice, and invisible if wrong.** If a
  caller in another repository exists, the removal breaks it only when
  that repository next takes this code's new version. That happens long
  after the run and somewhere else, so nobody would link the breakage to
  the removal. Keeping the code and testing its contract costs one test, so it is
  the default, and removal waits for a yes.

**Rejected.**
- **Every exported or boundary survivor as a Step 9 recommendation.** It
  asks the user questions the evidence answers: a boundary check stays by
  rule, and a search finds most callers.
- **Removing exported code when the search finds nothing.** The search
  cannot rule out a private caller it cannot reach, or one nobody knows
  of.

**Where this stops applying.**
- **Only survivors of the mutation step.** Code that merely looks unused,
  with no survivor in it, is outside the change, and Step 6's scope rule
  applies.
- **The search covers only what `gh` can reach.** The question names what
  was searched, so the user can weigh a caller the search could not see.

## A survivor is rechecked against the tests near its function

**Decision.** A mutant that
survives its focused tests is rerun against the tests near its function,
never the full suite. Two searches find them:
- **The test files that name its source file**, by a `git grep` of the
  test files for the file's name and the path the language imports it by.
- **Within those files, the tests that mention the function, or a function
  in the same source file that calls it.** The callers are found by
  searching the source file, one level only. The runner's own selection
  (`-k`, `-run`, `-t`) runs them.

The recheck runs the whole named test files only when that selection runs
no test, or when the runner cannot select within them. A function has no
recheck when the searches find no test file, or only tests its focused
command already runs. The per-mutant time budget applies to the recheck as to the focused
command. [mutation.md](mutation.md#running-the-mutants) has the commands.
Only the mutation recheck is narrowed: the full suite still runs once a
run, on the code under review, immediately before the Step 9 report
([above](#the-full-suite-is-a-gate-on-the-run-not-on-the-iteration)).

**Why: the recheck cost most of the mutation time.**
- With the full suite as the recheck, it took 32 of the 47 minutes
  `conditions.ts` took in the igor trial.
- In shared-skills the full suite, then 1,716 tests in 11 files, many of
  them starting git subprocesses, took more than 4.5 minutes. Every mutant
  that survived the focused tests paid that again.
- One source file's tests can be most of that suite. At that measurement,
  the tests that run `prose.py` by path were 617 of those tests, and about
  4 of those minutes. Rechecking every test in the files that name
  `prose.py` reruns all of them for every survivor, however they are split
  into files: prose's are in five files by area, besides
  `test_comment_scan.py`, and each of the five names `prose.py`. A
  narrower focused command kills fewer mutants, so more of them survive to
  the recheck, and that whole rerun happens more often.

**What it can miss, accepted.** The recheck leaves out a test that reaches
the function without the searches finding it: through a deeper caller,
through a subprocess or a dynamic import, or from a test file that never
names the source file. A mutant only that test would kill is reported as a
survivor. A survivor is a lead, never a finding: the finder, the agent
every survivor is sent to, looks at it and reports a candidate only once
it has observed a real wrong outcome. A missed kill can cost the finder a
look, and a new test that repeats the one the recheck left out, but never
a wrong result.

**Rejected.**
- **The full suite**, for its cost above.
- **Every test in the files that name the source file**, which costs a
  one-file suite such as prose's the whole suite again per survivor.
- **Callers more than one level up.** Each level widens the selection
  back toward the whole file. The kills it would add are ones whose loss
  costs only the finder a look, which is not worth that time.

## Mutants never hold up the hunt

**Decision.** Mutants run in the background while the finder's own
candidates go through Steps 4–7; only the commit and the Step 9 report wait
for every survivor to be answered.

- **A survivor that arrives late is judged against the current tree.** The
  finder of the iteration in progress answers it by reading the code as it
  is now. A candidate is proven red on the current code, so one a fix
  already covered does not go red and is dropped. A gap's test is proven by
  applying the mutant to the current code, in a proof copy refreshed from
  the real tree; if the mutant's original text no longer exists there, the
  survivor is stale and dropped.
- **An iteration is not clean while a survivor sent to it is unanswered.**
  A late survivor proven a bug is fixed in the iteration it is proven in,
  and counts as that iteration having found something, so another
  iteration is owed. Before its fix, a fresh agent asks Step 5's
  fix-conflict question for it on its own.
- **At the cap, leftovers are `budget` causes**: survivors unanswered, and
  those answered as candidates but unproven, are root-causes entries. Never
  a fourth iteration, never dropped silently.
- **Mutants are cheap.** Each function gets a focused command that selects
  the tests exercising it, through the runner's own selection, not a whole
  test file. Each run against a mutant has a time budget of three times the
  unmutated run of the same command, or 30 seconds, whichever is longer; a
  mutant over it counts as killed by timeout and is reported as such.
- **Mutation runs once per run, within one cap**: iteration 1 on the
  functions the change touches, a later iteration only on the functions
  the last iteration's fixes touched, and only those with tests. Stated as
  one rule, because a sentence buried at the end of a paragraph was missed.

**Why.** The point of mutation testing here is that mutants run while the
finder hunts ordinary bugs. If Step 4 waits for every survivor, the slowest
mutant holds up every fix. In one session that did, each mutant reran all 617 of
prose's tests, about four minutes, and the wait led agents to break
rules: one started Step 4 early, so its mutants tested stale code, and
another replaced the finder with mutants of its own. Judging late
survivors against the current tree is what makes not waiting safe: a fix
that already covered a survivor shows up as no red, and a fix that
rewrote the mutated code shows up as a missing original. Dropping a stale
survivor loses nothing: the next iteration mutates the functions the fixes
touched, and in iteration 3 those fixes are already a `budget` cause.

**Rejected.**
- **Step 4 waiting for every survivor**, for the cost above.
- **Starting Step 4 early and judging survivors against the code they were
  made on.** A survivor of code a fix has since rewritten says nothing about
  the code being committed.
- **Restarting the mutants after each fix.** It repeats the work the next
  iteration already does on the functions the fixes touched.
- **A mutation tool in place of the agents, to make mutants cheap.** The
  cost was the test command each mutant ran, not who made the mutant, so
  narrowing that command fixes it. The agents found the gaps that mattered
  most in the trial, which the tool missed
  ([above](#mutants-are-made-by-agents-in-a-throwaway-copy)).
- **A fourth iteration for survivors left at the cap**, for the reasons in
  *There is no fourth iteration; the abort reports root causes*.

**Where this stops applying.** Only Steps 4–7 stop waiting. The commit and
the report still wait for the whole run, as *The commit waits for the run,
and the iteration counter resets* requires, and the full suite still gates
the report.

## Every test run goes through a runner that kills its process group

**Decision.** Every test command the skill runs, mutants' runs above all,
goes through `scripts/timed-run.py`. It starts the command in a new session
and, at the time limit, sends SIGTERM to the whole process group, then
SIGKILL after a grace period. It clears the group the same way when the
command finishes in time, and prints what it killed. A timed-out mutant
still counts as killed by timeout.

**Why: an incident on 2026-11-30.** Two mutants, `page -= 1` and
`page = 0`, made a pagination loop endless under
`python -B -m unittest test_setup_ci -k TrustedApps`. The shell tool's time
limit killed only the shell that had started each run. Both unittest
processes were orphaned with parent PID 1, and ran for 1h48m, growing to
104 GB and 32 GB of memory, until the owner noticed.

**Rejected.**
- **The shell tool's timeout, or `timeout(1)`.** Both signal one process,
  not the processes it started.
- **A memory cap with `ulimit -v`.** macOS does not enforce it.

**Where this stops applying.** A process that starts a session of its own
leaves the group, and the runner cannot see it. A SIGKILL sent to the
runner itself leaves it no time to clean up, so the runner's limit is set
at least 15 seconds below the shell tool's own timeout.

## The mutation procedure lives in mutation.md

**Decision.** The mutation procedure, from choosing the focused tests to
the leftovers at the cap, is in [mutation.md](mutation.md). `SKILL.md`
keeps a short paragraph: when mutation runs, who runs it and where, that a
survivor is a lead, that mutants never hold up the hunt, and that mutation
is never improvised. Every signal that sends an agent to the procedure names
the file. [mutation-brief.md](mutation-brief.md) stays the subagents' brief.

**Why.** `SKILL.md` loads on every run, and most runs mutate nothing or
little, so a page of mutation procedure there is paid for on every load.
Agents keep short rules and lose long ones: with several paragraphs of
mutation text in `SKILL.md`, the rule about when Step 4 starts, at the end
of one of them, was missed. Prose keeps its compaction steps in
`compaction.md` for the same reason.

**This fits *The trailer rule is stated inline, not only pointed at*.** That entry keeps inline the rules an agent executes at a step where a
wrong one produces a wrong artifact, because a pointer is followed after the
mistake. The mutation rules of that kind stay in `SKILL.md`: never mutate
source in the real tree, never improvise, don't hold Steps 4–7 for mutants.
The procedure is read before it is needed, not after a mistake: the
paragraph every run reads at Step 3 says to read mutation.md before
starting any mutant, and the rules whose breach does harm before then are
the inline ones.

**Rejected.** Moving it to `reference.md`, which already carries the report
and Steps 4–7 and is read before every report; mutation is read only when
mutants run.

**Where this stops applying.** Only the mutation procedure lives there.
Rules every run needs stay in `SKILL.md`.

## The agent that wrote the change runs bug-hunter itself

**Decision.** The agent that wrote the change runs this skill in its own
session. It does not hand the whole run to a subagent that then starts
finders, refuters and mutation agents of its own. Delegating the single
passes stays as the steps describe.

**Why.** The run needs an orchestrator that stays alive to collect
survivors and resume agents. A nested delegate keeps ending its turn while
its children run, so their results arrive at an agent that has already
reported, or at none.

**Rejected.** A dedicated bug-hunter subagent per commit. It saves the
author's context, at the cost of a run that cannot wait for its own passes.

**Where this stops applying.** An agent briefed to write a change and
commit it, by another agent, is the author: it runs the skill itself, and
its report goes to the agent that briefed it, as *A question is asked when
the user sees it, not when an agent writes it* says.
