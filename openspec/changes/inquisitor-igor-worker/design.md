## Open Questions

### Facts igor's host and accounts decide

Each bullet's task measures its fact before anything resting on it is
built, and the bullet says what the software does if the fact does not hold.

- **Does igor set `IGOR_RUN`, the variable by which the script tells an
  Igor's run from any other session, as igor PR #216 specifies?** (task
  0.2) Task 0.2 checks it once igor builds it. If igor does not set it,
  the script counts an Igor's run as outside any run: it searches the
  configured lore clones and may push to a questions branch, which in a
  run only the Igor does.
- **Does an Igor's host have Python and this skill for the Igor's own
  process?** (task 0.4) If not, the Igor's `branch-search` call for its
  worker fails, and the worker's search names the questions branches as not
  searched.
- **Does an Igor's handback URL equal the URL the answer service builds?**
  (task 0.3) If not, the Igor's recorded handback URL and the answer
  service use one canonical form.
- **Which GitHub App or Linear app user is an Igor's?** (task 0.5) If
  nothing the person can read tells an Igor's identity from any other App
  or app user, the answer service treats no comment as a handback, and the
  README says so.

### Values an igor change sets

Each rule resting on one of these values states what holds once igor's
change lands, with no fallback before it. The inquisitor decision record's
Constraint on rules that depend on igor says why. Each value's task records
it before its rule is built.

- **What form does igor's handback marker take, and which igor change
  defines it?** (task 0.1) igor issue #211 names the marker, but no igor
  pull request, #216 included, defines it; this repository's owner decides
  which igor change will. The answer service's *A handback is an Igor's
  comment holding igor's marker* is built from that form, and not before.
- **Does an Igor worker pass the question to `igor lore-search` on
  standard input?** (task 0.6) igor PR #216's decision 23 sets standard
  input, and the scenario *The question reaches igor lore-search on
  standard input* is written for that form. Task 0.6 records the form
  once #216 merges.
- **At what path does igor's scribe write its decision records?** (task
  4.1) igor PR #202 sets the path once it merges. Filter 1 searches the
  scribe's records in the question's repository and in the lore
  repository, so it is built for that path, and this change archives only
  once igor has set it.

### Answer-service cases not yet decided

The answer service's spec leaves this to the owner.

- When a question's handback was already passed over and a questions-branch
  file then answers the question, is it shown as passed over or as answered?
