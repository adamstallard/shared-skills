# prose: constraints, rejected alternatives and rationale

## Rationale

- **Rationale: A cold read judges only text the change wrote.**
  A modified requirement repeats the sentences it keeps, so most of a delta can be text its author must not touch. A finding there has no good answer: rewording the copy makes it differ from its source, and leaving it as it is needs a person's agreement each time, since prose refuses a finding that is neither fixed nor kept by a person.
  Evidence: in the five changes on this repository's main that modify requirements, 137 of the 214 sentences of modified requirements equal a sentence of the requirement they replace, measured on 2026-12-23 and recorded in task 0.1, [tasks.md](../../changes/archive/2026-12-25-prose-carried-text/tasks.md)
  Evidence: a commit to adamstallard/igor, a repository that uses prose, copied requirements in force in order to modify them, and then also reworded copied sentences because the cold read had findings about them, https://github.com/adamstallard/igor/commit/c0e3a6bb3d007457811843ba1194608c9668ab71
  Evidence: prose refused to sign a commit on pull request adamstallard/igor#150 because of 10 findings, 9 of them about text that the commit did not write but copied from pull request adamstallard/igor#143. That was counted on 2026-12-23 and recorded in task 0.4, [tasks.md](../../changes/archive/2026-12-25-prose-carried-text/tasks.md)

- **Rationale: An edited body is compared with the body it replaces.**
  Reading the whole body for an edit of one section makes the agent answer for text a person or another agent wrote.
  Evidence: agents added text to the body of each of 28 adamstallard/igor issues, and for 16 of those issues prose would not sign the new body, because of 5 to 23 findings per body in text already there, as the agents reported and task 0.4 records, [tasks.md](../../changes/archive/2026-12-25-prose-carried-text/tasks.md)

- **Rationale: Text that archiving copies is carried.**
  The text had its cold read while the change was open. A second one on the archive commit costs the author another round of fixes, and a fix made only in the spec in force makes it differ from the delta that was reviewed. The headings that `openspec archive` writes itself count too, since otherwise every archive that creates a spec would need a cold read of them.
  Evidence: in each of the eleven commits that archived a change in this repository, the author had reworded text copied from the delta. The cold reads of those commits had 271 findings in all, 266 of them fixed. That count covers every doc the commits changed, so the copied text drew at most that many. The rewording and the count were measured on 2026-12-23 and recorded in task 0.5, [tasks.md](../../changes/archive/2026-12-25-prose-carried-text/tasks.md)
  Evidence: `openspec archive` of OpenSpec 2.0.0 wrote a title and section headings of its own into a new spec, run on 2026-12-23 and recorded in task 0.6, [tasks.md](../../changes/archive/2026-12-25-prose-carried-text/tasks.md)

- **Rationale: Verbatim markers are refused in a delta spec.**
  Markers around a delta's carried sentences would become part of the spec in force.
  Evidence: `openspec archive` of OpenSpec 2.0.0 wrote both verbatim marker lines of a delta, `<!-- prose:verbatim begin -->` and `<!-- prose:verbatim end -->`, into the spec in force, run on 2026-12-23 and recorded in task 0.2, [tasks.md](../../changes/archive/2026-12-25-prose-carried-text/tasks.md)
