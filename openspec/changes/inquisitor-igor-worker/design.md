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

### Values an igor change sets

Each rule resting on one of these values states what holds once igor's
change lands, with no fallback before it. The inquisitor decision record's
Constraint on rules that depend on igor says why. Each value's task records
it before its rule is built.

- **Does an Igor worker pass the question to `igor lore-search` on
  standard input?** (task 0.6) igor PR #216's *An Igor runs its worker's
  lore searches* sets standard input, and the scenario *The question
  reaches igor lore-search on standard input* is written for that form.
  #216 is not merged, so task 0.6 confirms the form once it merges.
- **At what path does igor's scribe write its decision records?** (task
  4.1) igor PR #202 sets the path once it merges. Filter 1 searches the
  scribe's records in the question's repository and in the lore
  repository, so it is built for that path, and this change archives only
  once igor has set it.

### Answer-service cases not yet decided

The answer service's spec leaves these to the owner of this repository,
shared-skills.

- When a question's handback was already passed over and a questions-branch
  file then answers the question, is it shown as passed over or as answered?
- The answer service's preview, shown before the person confirms an
  answer, adds a line saying the answer also reaches an Igor's run. The
  line is for an answer to a log file with two traits: it has no
  `asked_in`, and its `asked_from` is more visible than the repository
  whose questions branch holds the file. Should every such file get the
  line, or only one an Igor pushed?
  *The preview says when an answer also reaches a more visible item's run*
  names only an Igor's file, but nothing tells the service who pushed a
  file, and the code adds the line for any such file. The spec or the
  code must change to match the other.

### Questions igor PR #216 and igor issue #247 raise

- **Whom does a worker's question tag when it concerns a repository more
  private than the worker's item, and that rule finds no one to tag?**
  *A worker's question on a more private repository tags someone who can
  answer it* then has its log file tag no one. That file sits on the
  private repository's questions branch with no `asked_in`, so only a tag
  would bring it to an answer service. The handback on the more visible
  item may not hold the question, so it says only that the work waits,
  and is ignored as holding no question. So no one is ever asked. igor issue #247
  expects the item's assignee to be tagged.
- **Does `internal` rank between private and public, or count as
  private?** *Nothing about a repository goes somewhere more visible*
  ranks it between them. igor PR #216's lore-firing spec counts it as
  private, and igor issue #247 asks this change to match.
- **Does filter 1 cap lore hits alone at 20 in an Igor's run, or all hits
  together?** *Filter 1 matches terms as plain text and caps its hits*
  caps all together. igor PR #216 caps lore hits alone, and igor issue
  #247 asks this change to match.
- **Can a worker log a miss at all while `branch-search` hits lack
  `asked` and `repository`?** *An Igor's worker writes a miss file only for
  a question a hit holds* needs both, which no hit gives. Adding them
  changes the JSON `branch-search` prints, which igor reads, so task 1.4
  says it needs igor's agreement.
