## MODIFIED Requirements

### Requirement: An agent's post declares its questions in three regions

Every `?` in a post SHALL lie in one of three **regions**: an item of an
**open-questions section**, asked under a question label or deferred
under a deferral label; or text a `(not a question)` line covers. A `?`
in a code span or a URL (a non-space run starting `http://` or
`https://`) SHALL NOT count. The skill's first call and the post hook
SHALL take each item as one question: its list entry as GitHub renders
it, on Linear and Discord too, an indented code block or quote included.

#### Scenario: A question mark outside the regions is blocked

- **WHEN** a post asks `Should retries back off?` in its running text, or
  its only `?` is on a `>` line or in a fenced code block, with no
  `(not a question)` line below it
- **THEN** the post hook blocks the post, naming the text holding the `?`
- **AND** an agent asking a single question lists it as the only item
  under a question label such as "Open questions"

#### Scenario: An item holds the code block and quote indented under it

- **WHEN** an item of an open-questions section is followed by an
  indented fenced block holding `a ? b : c`, an indented `>` line, and
  then an indented line holding only `@alice`
- **THEN** the block's `?` lies in the item, and `@alice` is the item's
  tag line (*A tag line names the person a posted question tags*)

#### Scenario: A question mark in a URL needs no region

- **WHEN** a post's only `?` is in `https://x/?page=2`, bare or as a
  link's destination
- **THEN** the post hook lets it through with no region

#### Scenario: A question mark in a code span needs no region

- **WHEN** a post's running text says ``Set `a?b` or `&#63;` here.``,
  or ``Should we call `retry()?` ``, with no other `?` and no
  `(not a question)` line
- **THEN** the post hook lets it through with no region
- **AND** it blocks a post whose running text says ``Is `retry()`
  safe?``, the `?` lying outside the code span

#### Scenario: Signing after vetting keeps the post vetted

- **WHEN** a body's questions are vetted by the skill's two calls, and
  the body is then signed by prose, which appends its footer, such as
  `prose ✓ 3f2a91`, as its last line
- **THEN** the hook finds the questions vetted and lets the post through

#### Scenario: A question's text posted as a listed item is found with that text

- **WHEN** any question's text holding no `*`, `_`, `` ` ``, `~`, `[`,
  `<` or `\`, and not made only of `-` and spaces, is posted as the only
  item of an open-questions section
- **THEN** the post's one question is that item, with the same text and
  hash (*A question's text and hash are built one way*)

### Requirement: A not-a-question line covers the text above it

A line holding only `(not a question)` SHALL cover the lines above it
back to the previous such line, heading, bold label or section start, or
else the body's start, leaving out any item. A heading, bold label or
section start it stops at SHALL be covered too, and a section start
still begins its section. Such a line inside an item SHALL cover
nothing. A `?` in a code block, which can quote whole sentences, on a
`>` line or in an HTML comment SHALL need a region like any other.

#### Scenario: A not-a-question line covers back to the previous label

- **WHEN** a post's open-questions section holds one item, followed by a
  paragraph reading `Why not cache? We tried it.`, a fenced block holding
  `a ? b : c`, and a line holding only `(not a question)`
- **THEN** that line covers the paragraph and the block, which need no
  vetting, and the item stays a question
- **AND** a line holding only `(not a question)` right below the heading
  `## Why this change?` covers that heading

#### Scenario: A not-a-question line inside an item covers nothing

- **WHEN** a post holds the paragraph `Why cache?`, then an
  open-questions item whose next line, indented under it, is
  `(not a question)`
- **THEN** that line covers nothing, so the paragraph's `?` blocks the
  post

### Requirement: A title holding a question is refused

The post hook SHALL block a call any of whose titles, as the shared post
reader (the *gh-post* capability) returns them, holds a `?` outside a URL or code span (*An agent's post declares
its questions in three regions*), since the answer
service, which shows people the questions agents ask them, reads no title.
It SHALL tell the agent to ask in the body instead, or, for a Linear call,
in a comment on a Linear issue. A title with no
such `?` SHALL block nothing under this requirement.

#### Scenario: A question in a title is refused on GitHub, Linear and Discord

- **WHEN** an agent runs `gh pr create --title 'Retry with backoff?'
  --body-file body.md`, where `body.md` holds no question, calls
  `mcp__linear__save_project` with `name` `Retries?`, or runs discord-bot
  `thread` with `--name 'Ship it?'`
- **THEN** the post hook blocks each call and tells the agent to ask the
  question in the body, or for the Linear call in a comment on an issue,
  even when the inquisitor's second call recorded the verdict `ask`
  for the question
- **AND** it lets through both `gh pr create --title 'Retry with
  backoff' --body-file body.md` and a title whose only `?` is in a code
  span, such as ``Parse `a?b` ``

### Requirement: A question in Linear summary text is refused

The post hook SHALL block a call whose Linear summary text (gh-post spec: *A
Linear write tool's titles and descriptions are read*) holds either of
these, whatever the verdict:

- an item under a question or deferral label, with or without a `?`
- a `?` outside a URL, a code span and text a `(not a question)` line
  covers

It SHALL tell the agent to ask in a comment on a Linear issue. For a deferred
item it SHALL instead tell it to list the item, under a deferral label, in
such a comment.

#### Scenario: A question in a Linear project's summary is refused

- **WHEN** an agent calls `mcp__linear__save_project` with `summary`
  `Should retries back off?`, even after the inquisitor's second call
  recorded that question as `ask`
- **THEN** the post hook blocks the call and tells the agent to ask it
  in a comment on an issue
- **AND** it lets the call through when the summary's only `?` is in a
  fenced code block a `(not a question)` line follows, or in a code span
- **AND** of the other post-hook rules, only the reserved-prefix block
  applies to a summary: one starting `User says: ` is blocked

#### Scenario: A question in a Linear issue's description is refused

- **WHEN** an agent calls `mcp__linear__save_issue` with a `description`,
  which is Linear summary text, holding an item under "Open questions",
  ending in `?` or not, even after the inquisitor's second call recorded
  its question as `ask`
- **THEN** the post hook blocks the call and tells the agent to ask it in
  a comment on an issue
- **AND** for an item under the deferral label "Not in this change", it
  blocks the call and tells the agent to list it in a comment on an
  issue, under a deferral label, and never to ask it
- **AND** it lets the call through when the description's only `?` is in
  a URL, or in a fenced code block a `(not a question)` line follows

### Requirement: A sentence and a question's terms are defined

A **sentence** SHALL run from its paragraph's start, or the end of the
sentence before it, to its first end: a `?` whose next character is not
a letter, digit or `_`, or a `.` or `!` followed by whitespace or the
paragraph's end. Any character reference that decodes to `?` SHALL
count as `?`, and a `?` in a code span SHALL end no sentence. A
question's **terms** SHALL be the words of its text, split at every
character that is neither a Unicode letter nor a digit, lowercased, each
counted once.

#### Scenario: A question's sentence ends at its question mark

- **WHEN** a paragraph of a message reads `We cap at v1.2 today. Should
  retries back off? I think so.`
- **THEN** its question's sentence is `Should retries back off?`, the `.`
  in `v1.2` ending no sentence
- **AND** `Should retries back off?)` ends after its `?`, the `)`
  starting the next sentence, and `Is a?b set` holds no sentence end

#### Scenario: A quote left open stays in the question

- **WHEN** a paragraph reads `He asked "should retries back off?" twice.`
- **THEN** its question's sentence is `He asked "should retries back
  off?`, the open quote staying in its text

#### Scenario: A question's terms are its lowercased words

- **WHEN** a question's text is `Should Retries back-off on 503, or retry?`
- **THEN** its terms are `should`, `retries`, `back`, `off`, `on`, `503`,
  `or` and `retry`

#### Scenario: A question mark in a code span ends no sentence

- **WHEN** a paragraph of a message reads ``Set `a?b` or `&#63;` here.
  Is `retry()` safe?``
- **THEN** its only question is the second sentence, whose text, its
  code span reduced, is `Is retry() safe?`; the first sentence asks
  nothing
- **AND** ``Should we call `retry()?` `` holds no question
