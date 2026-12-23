## Purpose

Before a commit or a post is signed, prose has a cold read done: an agent
that never saw the conversation reads the new text and reports each place
that stopped it. This spec covers which text a cold read of a doc, a spec
or a post judges. The skill's `SKILL.md` describes the rest of prose.

- **The signing call** is the call of prose's `check`, for a commit, or
  `sign`, for a post, that is given the pass token an earlier call printed.
- **The brief** is what the signing call gives the cold reader: numbered
  items, each one passage or post to judge, and the text around them.
- **The report** is what the reader returns: its findings, each quoting the
  words that stopped it, and one line per item saying what it understood.
- **The trailer** is the `Prose:` line that `check` prints for the commit
  message, which counts the findings.
- **Verbatim text** is text kept exactly as written, which prose does not
  judge. In a doc it is a block between a `prose:verbatim begin` and a
  `prose:verbatim end` marker line.
- **A deferred cold read** is one that `sign --defer-cold-read` puts off,
  for a pull request's body, until the pull request is handed to a
  reviewer.

In the scenarios, `audit` and `search` are two OpenSpec changes.

## ADDED Requirements

### Requirement: A cold read judges only text the change wrote

When a cold read covers a post, or a passage that a commit adds to a doc or
a spec, it SHALL judge all of that text except **carried text**: sentences
copied unchanged from a **source**. Only the requirements below name
sources. Carried text is left out because it can be fixed only in its
source.

#### Scenario: A commit that adds only carried text needs no cold read

- **WHEN** the only sentences a commit adds to docs and specs are carried
  text, and it changes no code comment
- **THEN** the signing call signs without asking for a cold read

#### Scenario: A sentence copied from a file that is no source is judged

- **WHEN** a commit adds to `README.md` a sentence that `docs/setup.md`
  already holds
- **THEN** the cold read judges that sentence

### Requirement: Text is compared with its source by whole sentences

prose SHALL count a sentence as carried only when its source holds the same
sentence, with each run of spaces and line breaks counted as one space. A
sentence ends at a `.`, `?` or `!`, and any closing quote, bracket or
markup, that whitespace follows. It also ends where its paragraph, list
item, heading, table row or line of code ends.

#### Scenario: A rewrapped sentence is carried

- **WHEN** a copy breaks a source's sentence across lines at other words
- **THEN** that sentence is carried text

#### Scenario: A sentence with one changed word is judged whole

- **WHEN** a source holds `The tool SHALL retry twice. It SHALL log each
  try.`, and the copy says `three times` in place of `twice`
- **THEN** the cold read judges the whole first sentence
- **AND** the second sentence is carried text

### Requirement: A changed requirement's source is the text it changes

In an open change's delta spec, the source of a requirement under
`## MODIFIED Requirements` SHALL be the requirement it modifies in the
**base specs**: the default branch's specs, with every change this one
builds on applied to them. What prose compares SHALL include the
requirement's title and its scenarios.

#### Scenario: Sentences of the requirement in force are carried

- **WHEN** a delta modifies a requirement by adding one sentence and one
  scenario to the text that the default branch holds
- **THEN** the cold read judges only that sentence and that scenario
- **AND** the default branch is the first of `origin/HEAD`, `origin/main`,
  `origin/master`, `main` and `master` that the clone has

#### Scenario: An added requirement is judged whole

- **WHEN** a delta adds a requirement that repeats a sentence of another
  requirement in force
- **THEN** the cold read judges the whole added requirement

### Requirement: A renamed or removed requirement is found by its old title

When a delta both renames and modifies a requirement, its source SHALL be
the requirement that has the old title in the base specs. The old title on
a `FROM:` line, and a title under `## REMOVED Requirements`, SHALL be
carried text when the base specs hold it.

#### Scenario: A renamed requirement is compared under its old title

- **WHEN** a delta renames *Retries stop* to *Retries stop after an hour*
  and modifies one sentence of it
- **THEN** the cold read judges the new title and that sentence
- **AND** the old title and the other sentences are carried text

#### Scenario: A removed requirement's title is carried

- **WHEN** a delta removes a requirement in force and gives a reason
- **THEN** the cold read judges the reason and not the title

### Requirement: A stacked change's base specs come from spec-check

When a change's `proposal.md` has a `Builds on:` line, prose SHALL take the
base specs that spec-check builds to check that change. spec-check reads
each change named there from its pull request, not from the author's copy,
which the author can edit. When spec-check cannot build them, the
default branch's specs SHALL be the base specs, and the call SHALL say so
and give spec-check's reason.

#### Scenario: Sentences of a change it builds on are carried

- **WHEN** `search` builds on `audit` and modifies a requirement that
  `audit`'s pull request adds
- **THEN** each sentence that `search` repeats from that requirement is
  carried text

#### Scenario: The author's copy of a change it builds on is not read

- **WHEN** the author's branch holds a copy of `audit` with a sentence that
  `audit`'s pull request lacks, and `search` repeats that sentence
- **THEN** the cold read judges the sentence in `search`

#### Scenario: Text of a change that cannot be read is judged

- **WHEN** `search` builds on `audit`, whose pull request GitHub does not
  return
- **THEN** the cold read judges the sentences `search` repeats from `audit`
- **AND** the call says that it compared with the default branch only, and
  why

### Requirement: Text that archiving copies is carried

When a commit moves a change into `openspec/changes/archive/`, the source of
the text that the commit adds to a spec in force SHALL be that change's
delta for the same capability, as the commit leaves it. The headings that `openspec
archive` writes itself SHALL be carried text too: a new spec's title and
section headings, and the new title of a requirement the delta renames.

#### Scenario: An archive commit needs no cold read

- **WHEN** `audit` renames a requirement in force and adds a capability
  with a Purpose, and a commit holds only what `openspec archive` did to
  archive it
- **THEN** the signing call signs without asking for a cold read

#### Scenario: A sentence the archived delta lacks is judged

- **WHEN** a commit that archives `audit` also rewords one sentence of the
  spec in force
- **THEN** the cold read judges only that sentence

#### Scenario: A placeholder Purpose is judged

- **WHEN** `audit`'s delta for a new capability has no Purpose, and
  `openspec archive` writes a placeholder one
- **THEN** the archive commit's cold read judges the placeholder

#### Scenario: A sentence reworded in both places is judged once

- **WHEN** a commit that archives `audit` rewords a sentence the same way
  in `audit`'s delta and in the spec in force
- **THEN** the cold read judges it in the delta only

### Requirement: The brief marks carried text as context

When a brief shows carried text beside text to judge, it SHALL put each run
of it between `[carried <token>]` and `[/carried <token>]`, with the pass
token, so that no text can already hold the marks. It SHALL tell the reader
to read what is between them as context, to report nothing about it, and to
say what it understood of the other text only.

#### Scenario: A changed sentence is shown among carried ones

- **WHEN** the second of a modified requirement's three sentences is new
- **THEN** the brief shows all three in order, with the first and the third
  each between the marks

### Requirement: A finding about carried text needs no answer

The signing call SHALL refuse a report while the author has left a finding
unanswered, except a finding whose quoted words are in its item's carried
text and not in the text the item has to judge. The call SHALL drop such a
finding: it neither prints nor counts it, and ignores any answer to it.

#### Scenario: A finding about carried text does not block signing

- **WHEN** a report's finding 1 quotes a carried sentence, its finding 2
  quotes a new one, and the author answers finding 2 as fixed
- **THEN** the call signs, and the trailer counts one finding, fixed
- **AND** the call's output does not mention finding 1
- **AND** the same holds when the author answers finding 1 too

#### Scenario: A finding that also quotes new words needs an answer

- **WHEN** a finding's quote runs from a carried sentence into a new one,
  and it has no answer
- **THEN** the call refuses to sign and names the finding

### Requirement: The author is told to leave carried text unchanged

A signing call that prints a brief showing carried text SHALL tell the
author not to reword that text, since a reworded copy no longer matches its
source.

#### Scenario: The call that prints the brief says to leave carried text

- **WHEN** a signing call prints a brief that shows carried text
- **THEN** its instructions to the author say not to reword what is between
  the marks

### Requirement: An edited body is compared with the body it replaces

`sign --edits <URL>` SHALL name the issue or pull request whose body the
signed text replaces. The source is then the body that GitHub holds, which
`sign` reads itself. An author asks for a read of the whole body by leaving
`--edits` out.

#### Scenario: A section added to an issue is judged alone

- **WHEN** an agent adds a section to an issue's body, changes nothing
  else, and signs the new body with `--edits` and the issue's URL
- **THEN** the cold read judges only the added section

#### Scenario: An edit that only cuts needs no cold read

- **WHEN** the new body is the old one without one paragraph
- **THEN** `sign` signs it without asking for a cold read

#### Scenario: A body written afresh is judged whole

- **WHEN** an agent rewrites a pull request's body for a new reviewer,
  keeps two of its sentences, and signs it without `--edits`
- **THEN** the cold read judges the whole body, those two sentences included

### Requirement: The brief of an edited body shows only changed sections

For a text signed with `--edits`, the brief SHALL show each section that
holds text to judge, and no other. A section runs from a `#` heading
outside a code fence to the next heading of the same or a higher level.
Text to judge belongs only to the section of the nearest heading above it,
even inside a larger section. The text before the first heading is a
section too.

#### Scenario: Other sections are left out of the brief

- **WHEN** a body has the sections `## Problem`, `## Decision` and
  `## Open`, and an edit adds a sentence to `## Decision`
- **THEN** the brief shows the whole of `## Decision`, with its other
  sentences marked as carried
- **AND** it shows nothing of `## Problem` or `## Open`

### Requirement: A body with a deferred cold read is no source

When the body that GitHub holds ends in a footer saying that its cold read
is deferred, `sign --edits` SHALL count none of it as carried, since no
cold read has covered it.

#### Scenario: An edit of a deferred body is judged whole

- **WHEN** a pull request's body ends in `(cold read deferred to the
  hand-back)`, and an agent signs an edit of it with `--edits` and without
  `--defer-cold-read`
- **THEN** the cold read judges the whole new body

### Requirement: An edited body that cannot be read stops the signature

When `sign` cannot read the body that `--edits` names, it SHALL sign
nothing, keep the pass token, and say that signing without `--edits` has
the whole body judged.

#### Scenario: GitHub does not return the body

- **WHEN** `--edits` names an issue that GitHub does not return
- **THEN** `sign` exits 2 with that message, and the token still works

### Requirement: Verbatim markers are refused in a delta spec

`check` SHALL refuse a `prose:verbatim` marker line in an open change's
delta spec, since archiving the change would copy the line into the spec in
force. In any other doc, a marked block SHALL still be skipped as verbatim
text.

#### Scenario: A marker in a delta spec stops the check

- **WHEN** a staged delta spec holds the line `<!-- prose:verbatim begin
  -->` outside a code fence
- **THEN** `check` refuses, naming the file and the line

#### Scenario: A marked block in a guide is still skipped

- **WHEN** a commit adds a marked block to `docs/chat.md`
- **THEN** `check` asks for no cold read of the block, and the trailer
  counts it
