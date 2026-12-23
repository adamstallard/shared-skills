# prose: constraints, rejected alternatives and rationale

## Rationale

- **Rationale: A cold read judges only text the change wrote.**
  A modified requirement repeats the sentences it keeps, so most of a delta can be text its author must not touch. A finding there has no good answer: rewording the copy makes it differ from its source, and leaving it as it is needs a person's agreement each time, since prose refuses a finding that is neither fixed nor kept by a person.
  Evidence: in this repository's changes, 137 of the 214 sentences of modified requirements equal a sentence of the requirement they replace, measured on 2026-12-23 and recorded in task 0.1, [tasks.md](../../changes/prose-carried-text/tasks.md)
  Evidence: a commit to adamstallard/igor, a repository that uses prose, copied requirements in force in order to modify them, and then also reworded copied sentences because the cold read had findings about them, https://github.com/adamstallard/igor/commit/c0e3a6bb3d007457811843ba1194608c9668ab71
  Evidence: five cold reads in a row for adamstallard/igor#228, whose delta repeats requirements in force, gave 12 to 16 findings each. prose refused to sign a commit for adamstallard/igor#150 over 10 findings, 9 of them about text copied from adamstallard/igor#143. Both were counted on 2026-12-23 and recorded in task 0.4, [tasks.md](../../changes/prose-carried-text/tasks.md)

- **Rationale: An edited body is compared with the body it replaces.**
  Reading the whole body for an edit of one section makes the agent answer for text a person or another agent wrote, and rewrite it to get the signature.
  Evidence: agents moved a list into the bodies of 28 igor issues, and for 16 of them prose would not sign the new body, because of 5 to 23 findings in text already there, as the agents reported on 2026-12-23 and recorded in task 0.4, [tasks.md](../../changes/prose-carried-text/tasks.md)

- **Rationale: Text that archiving copies is carried.**
  The text had its cold read while the change was open. A second one on the archive commit costs the author another round of fixes, and a fix made only in the spec in force makes it differ from the delta that was reviewed. The headings that `openspec archive` writes itself count too, since otherwise every archive that creates a spec would need a cold read of them.
  Evidence: the eleven commits that archived a change in this repository had 271 cold-read findings, 266 of them fixed, and in each the author had reworded text copied from the delta, measured on 2026-12-23 and recorded in task 0.5, [tasks.md](../../changes/prose-carried-text/tasks.md)
  Evidence: `openspec archive` of OpenSpec 2.0.0 wrote a title and section headings of its own into a new spec, run on 2026-12-23 and recorded in task 0.6, [tasks.md](../../changes/prose-carried-text/tasks.md)

- **Rationale: Verbatim markers are refused in a delta spec.**
  Markers around a delta's carried sentences would become part of the spec in force.
  Evidence: `openspec archive` of OpenSpec 2.0.0 wrote both marker lines into the spec, run on 2026-12-23 and recorded in task 0.2, [tasks.md](../../changes/prose-carried-text/tasks.md)
