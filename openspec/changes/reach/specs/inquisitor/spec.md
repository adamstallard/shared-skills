## MODIFIED Requirements

### Requirement: A tag line names the person a posted question tags

Once the inquisitor's second call, which records verdicts, gives a
question the verdict `ask`, the agent SHALL add its
**tag lines** last, below any related-decision, person-required and
concerns lines (*A question in a post or message names what it concerns
on a line of its own*): in a GitHub post, each line the inquisitor
script prints when asked whom to tag: `@` and a login, or, when it tags
no one, the untagged tag line of *A question no candidate can decide
turns to the session's login*; on Discord or Linear, one
mention per line, for each person that *An agent picks whom a Linear or
Discord question tags* says to tag.

#### Scenario: Adding the tag line keeps the vetted hash

- **WHEN** the second call vets a list item `- Should retries back off?`,
  followed by `Related: https://github.com/o/r/pull/3`, and the
  inquisitor script, asked whom to tag, finds `alice`
- **THEN** the agent adds the line `@alice` after the related-decision
  line, and the post hook finds the item's text and hash unchanged, and
  lets it through without the inquisitor's two vetting calls running
  again
- **AND** so it does when the untagged tag line of *A question no candidate can
  decide turns to the session's login* takes the place of `@alice`

#### Scenario: Each person a requiring skill names gets a tag line

- **WHEN** a skill requires a question, so its item carries that
  skill's person-required line, and the inquisitor script, given
  `--person alice --person zed`, prints `@alice` and `@zed`
- **THEN** the agent adds both lines, in that order, below the
  person-required line, and the post hook finds the item's text and hash
  unchanged

#### Scenario: A question in a Discord or Linear message tags with a mention there

- **WHEN** an agent's bot account asks a question in a Discord message,
  tagging the user whose Discord id is `222`
- **THEN** the agent adds the line `<@222>` under the question, and the
  post hook finds its text and hash unchanged
- **AND** in a Linear comment the line is `@` and the user's Linear
  display name, or their Linear profile link

### Requirement: An agent picks whom a Linear or Discord question tags

An agent's Linear or Discord question whose requiring skill names
people SHALL tag each of them whose account there the agent knows, and
no one else. Any other such question SHALL tag the person the inquisitor
script finds by *A question in a post tags one person who can decide,
if there is one*, if the agent knows their account there; if it does
not, someone the thread shows answering similar questions. Picking no one, the agent SHALL add no tag line. Tags
are `<@id>` or `<@&id>` on Discord, `@` and a display name or profile
link on Linear.

#### Scenario: A Discord question tags the decider the agent knows there

- **WHEN** an agent asks a question in a Discord message, the inquisitor
  script finds `alice`, and the agent knows that her Discord user id is
  `222`
- **THEN** the question's tag line is `<@222>`
- **AND** when the agent does not know her account there, and the thread
  shows that the user `333` answered similar questions, the tag line is
  `<@333>`
- **AND** a question for which the agent can pick no one carries no tag
  line, not even the untagged tag line, and reaches only those that
  *Whom a message reaches is set by its mentions* gives a bot's untagged
  message

#### Scenario: A Discord question tags each person its requiring skill names

- **WHEN** an agent asks, in a Discord message, a question that a skill
  requires, and that skill names `alice` and `zed` and gives their
  Discord user ids, `222` and `444`
- **THEN** the question's tag lines are `<@222>` and `<@444>`, and no
  one the inquisitor script finds is tagged
- **AND** when the skill gives only `zed`'s id, the only tag line is
  `<@444>`

### Requirement: A skill that requires a question may name whom it tags

A skill that requires a question MAY name the people the question tags, with or
without write access. When the agent passes each named login to the inquisitor
script's `tag` command as `--person`, the script SHALL print a tag line
`@<login>` for each but the post's own login, in order, and no
other tag line. It SHALL
refuse `--person` when the question's `ask` verdict names no requiring
skill (*A question another skill requires skips filters 2 and 4*), or a
login breaks GitHub's login syntax.

#### Scenario: Each person a requiring skill names is tagged

- **WHEN** a skill requires a question, its `ask` verdict names that
  skill, and an agent asks the script whom to tag it with `--person
  alice --person zed`; `zed` has no write access to the repository; and
  the post goes out as a GitHub App, which is when the configured-login
  fallback below would otherwise apply
- **THEN** the script prints the tag lines `@alice` and `@zed`, in that
  order, checks no one's write access, and does not fall back to the
  configured login of *A question no candidate can decide turns to the
  session's login*
- **AND** the agent posts the question with both tag lines, and uses no
  picker

#### Scenario: A person is named only for a question a skill requires

- **WHEN** an agent asks the script whom to tag with `--person zed` for a
  question whose `ask` names no requiring skill, or with `--person ../x`
  for a required question
- **THEN** the script refuses, prints no tag line, and records nothing

#### Scenario: A tagged person's answer without write access stays input

- **WHEN** a required question tags `zed`, who has no write access to the
  repository, and an agent logs `zed`'s own comment answering it
- **THEN** the log file names `zed` as `answered_by`, with
  `authority: input`, and filter 1, the check for an answer already
  recorded, counts it as answering no question, this one included, so
  the question stays unanswered

### Requirement: The post's own login is asked, not tagged

A post's own login is the one it goes out as (*A post goes out as a
GitHub App only through github-app's commands*). When a login given as
`--person` is the post's own, the script SHALL print no tag line for it,
and the agent SHALL not post the question if no tag line is left. With a
person in the session, the agent SHALL also ask that person the question
through the picker; with no person in the session, the agent SHALL ask
no one in that login's place.

#### Scenario: The post's own login is asked, not tagged

- **WHEN**, with a person in the session, an agent asks the script whom
  to tag a required question with `--person alice --person zed`, and the
  post would go out as `alice`
- **THEN** the script prints only `@zed`, and the agent posts the
  question with that tag line and also asks the question through the
  picker
- **AND** with `--person alice` alone, the script prints no tag line, and
  the agent asks only through the picker, or, with no person in the
  session, asks no one

### Requirement: A plain post never tags a login that may be its own

When `gh api user` fails, the script cannot read gh's login, so any
login given as `--person` may be the post's own. The script SHALL then
refuse `--person` for a post that is not an App's. For an App's post, it
SHALL record the App identity the agent passed whenever a tag line names
gh's login or that login cannot be read, so the post hook blocks the
question posted with plain `gh`, which would go out as gh's login, as *A tag made for an App's post goes out only through github-app*
says.

#### Scenario: A plain post never tags a login that may be its own

- **WHEN** an agent asks the script whom to tag a required question with
  `--person alice --person zed`, and `gh api user` fails
- **THEN** the script refuses, prints no tag line, and records nothing
- **AND** when the agent also passes the identity `bot`, the script
  prints `@alice` and `@zed`, and the post hook blocks the question
  posted with a plain `gh pr comment`
- **AND** with the identity `bot`, the post hook also blocks the plain
  post when `gh api user` reads `alice`, but not when it reads `carol`
