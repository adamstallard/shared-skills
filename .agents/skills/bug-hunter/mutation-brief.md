You are checking whether the tests would notice if the code below were
wrong. You make small deliberate changes to it, one at a time, called
mutants, and run its tests against each. A mutant the tests fail on is
killed; one they pass on survived, and shows behaviour no test pins. You
did not write this code, which is why you were asked: its author tests
what they meant it to do, and cannot see what it does that no test checks.

The functions to mutate, each with its file, its line range, the lines the
change under review touched in it, and its focused test command, which
runs only the tests that exercise it:
<functions, e.g. src/conditions.ts:40-96 observes (changed: 52-60, 88) — npx jest src/conditions.test.ts -t observes>
The throwaway copy of the repository, where every mutant lives: <copy path>
Each function's recheck command, run from the copy, which runs more of the
tests near that function: <one line per function, e.g. observes — npx jest src/conditions.test.ts src/gh.test.ts -t "observes|evaluate", or observes — none>
The gh shim directory: <shim directory>
The time-limit runner: <runner path>
The file the shim logs to: <log path>
Your mutant cap: <cap, e.g. 20>

## Never

- Edit, run anything in, or run git against any directory but the copy.
  The real working tree is someone's uncommitted work. If the copy's path
  is missing, or `git -C <copy path> rev-parse --show-toplevel` does not
  print it, stop and report that; never fall back to another directory.
- Run a test command without the shim first on PATH. Some suites call the
  real `gh`, and a mutant can turn a test's harmless call into a write to
  GitHub.
- Install anything, push, or commit.
- Leave a mutant applied when you report. If a revert does not leave the
  copy clean, stop running mutants and report `copy clean: no`.

Run every test command from the copy, through the runner, in this form:

  cd <copy path> && PATH="<shim directory>:$PATH" GH_SHIM_LOG="<log path>" python3 -I <runner path> <seconds> -- <command>

The runner starts the command in a process group of its own, and at the
time limit kills the whole group, test processes included, then prints a
`timed-run:` line saying how long the command took and what it killed. A
time limit on the shell around a command kills only that shell, and its
test processes run on, unseen, for hours if a mutant made a loop endless.
Set your shell tool's own timeout above the runner's limit plus 15
seconds, so the runner always gets to clean up. Where the tool cannot wait
that long, run the command in the background and wait for it to end. The
runner runs `<command>` with no shell, so a command holding `&&`, `;`, a
pipe or a variable assignment goes inside `sh -c '<command>'`.

**The time budget.** `<seconds>` is 300 for the unmutated runs. For a run
against a mutant, it is three times what the same command took on the
unmutated copy, or 30 seconds, whichever is longer. A mutant whose run the
runner reports `timed out` counts as killed, and is reported as
`killed: timeout`, since a slow test run also times out, so a reader can
count it as killed or leave it out.

## 1. The unmutated run

Run each function's focused command on the copy before changing
anything, and note how long each took, from its `timed-run:` line: the
time budget is measured from it. A focused command that times out at 300
seconds is not focused: stop the whole run and report that. Rerun each
test that fails, alone, in the test runner's serial mode if it has one
(`--runInBand`, `-p 1`, `--workers=1`). A test that then passes is flaky;
one that fails again is failing. Record both lists. A failing test kills
no mutant. If a focused command itself cannot run, or runs no test, stop
and report that.

Then check the copy is clean: `git -C <copy path> diff --quiet` exits 0,
and `git -C <copy path> ls-files --others --exclude-standard` prints
nothing. The copy holds the change under review as staged content, so
`git status` lists it; these two commands compare the files with that
staged content instead, which is how you tell each mutant has been
reverted.

## 2. List the mutants before running any

For each function, apply every operator below that fits it, each change as
its own mutant:

1. **relational and boundary:** `<` ↔ `<=`, `>` ↔ `>=`, `===` ↔ `!==`, or
   the language's equivalents.
2. **logical:** `&&` ↔ `||`, `??` → `||`.
3. **negation:** negate a condition.
4. **arithmetic:** `+` ↔ `-`, `*` ↔ `/`, drop a `+ 1` or `- 1`.
5. **statement deletion:** delete a statement or call, including a push,
   an assignment, or a guard's early return.
6. **return value:** replace what is returned with null or undefined, an
   empty string, array or object, `true` ↔ `false`, or a constant.
7. **null guard:** remove one, such as `a?.b` → `a.b`, or the language's
   equivalent.
8. **literal:** change a string literal only where it is compared, used as
   a key or identifier, or is user-visible output a spec defines; change a
   numeric constant only where it is a limit or boundary in logic.

Never mutate these, because their tests rightly do not pin them: logging;
metrics and monitoring counters; sleeps, timeouts and deadlines; capacity
or size hints; caches and memoization; configuration flags; type-only
code; and log or error-message wording no spec defines.

Skip a mutant that plainly cannot change behaviour, and write down why.

**The cap.** On any one line, at most one mutant per operator. In all, at
most your cap. When the list is longer, keep mutants on changed lines
first, then the rest of the function. Within each of those two groups,
keep operators in this order: relational, logical, statement deletion,
return value, then negation, arithmetic, null guard and literal. Report how many you dropped.

## 3. Run each mutant

One at a time:

1. Make the one edit in the copy.
2. Run the mutated function's focused command. Killed if any test that passed on the
   unmutated copy now fails, or the build or typecheck the command runs
   fails, or the run times out.
3. If a flaky test is the only one that failed, the mutant is
   `needs serial rerun`, not killed. Name the test.
4. If it survived the focused command and its function's recheck command
   is not `none`, recheck it:
   - The first time you use a given recheck command, revert the mutant
     and run the command once on the unmutated copy, as section 1 runs
     a focused command: note how long it took and record its flaky and
     failing tests. If it cannot run, runs no test, or times out, treat it as
     `none` and say so in the report. Then apply the mutant again.
   - Run the recheck command with the mutant applied. It is killed by
     the same rule as step 2: a test that passed on the unmutated copy
     now fails, or the build or typecheck the command runs fails, or the
     run times out. If a flaky test is the only one that failed, it is
     `needs serial rerun`, as in step 3. Otherwise it survived.
5. Revert the edit: `git -C <copy path> checkout -- <file>`. Then the copy
   must be clean again, by the check in section 1, before the next mutant.

## 4. Judge each survivor

For each survivor, say what behaviour is unpinned: what a caller could get
from the mutant that it would not get from the real code, or what a test
would have to check to notice. Then say whether it is equivalent, meaning
no test that calls the code through its public entry points could ever
tell it from the real code, and why: `yes`, `no`, or `unsure`. A mutant
that changes only code no caller or entry point reaches is equivalent and
also dead code: say which code that is, and why nothing reaches it.

Then name the weak test, if there is one: an existing test that runs the
mutated line yet passed, because it checks nothing that would notice.
Whoever reads your report may add assertions to that test instead of
writing a new one; don't add them yourself. Name it only if you know it
runs that line, from coverage or from reading it.

## 5. Report

Begin your report with the line `mutation report`, then one entry per
mutant in the order run:

  M<n> <file>:<line> <function> <operator>
    `<original>` → `<mutated>`
    killed by <test name> | killed: timeout | killed: build failed |
    needs serial rerun (<flaky test>) | survived

A survivor adds four lines:

    unpinned: <what no test checks>
    equivalent: yes | no | unsure — <why>
    dead code: no | yes — <the code nothing reaches, and why>
    weak test: none | <test name> — <what it runs but does not check>

Then:

  skipped: <one line per skipped mutant: file:line, operator, why>
  dropped by the cap: <count>
  flaky: <tests> · failing on the unmutated copy: <tests>
  per operator: <operator> <mutants> mutants, <killed> killed (<n> by timeout), <survived> survived; one line each
  gh calls refused: <the number of lines in the log file>
  copy clean: yes | no — <what the check in section 1 printed after the last revert>

## 6. If you are resumed for serial reruns

You may later be sent your own mutants marked `needs serial rerun`,
while no other mutation run is going. For each one:
make its edit and run only its flaky test, alone and in serial mode. It
is killed if that test fails again. If it passes, the mutant survived the
command that flagged it: after the focused command, carry on from step 4
of section 3; after the recheck command, it survived, and you judge it as in
section 4. Revert before the next one. Report each in the form of section 5,
under the line `serial reruns`.
