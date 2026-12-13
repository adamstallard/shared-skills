## ADDED Requirements

### Requirement: A skill that requires a question may name whom it tags

A skill that requires a question MAY name the people it tags, with or
without write access. When the agent passes each named login to the inquisitor
script's `tag` command as `--person`, the script SHALL print a tag line
`@<login>` for each but the post's own login, in order, and no
other tag line. It SHALL
refuse `--person` when the question's `ask` verdict names no requiring
skill (*A question another skill requires skips filters 2 and 4*), or a
login breaks GitHub's login syntax.

#### Scenario: Each person a requiring skill names is tagged

- **WHEN** an agent asks the script whom to tag reach's approval
  question, whose `ask` names reach, with `--person alice --person zed`,
  `zed` has no write access to the repository, and the post goes out as
  a GitHub App
- **THEN** the script prints the tag lines `@alice` and `@zed`, in that
  order, checks no one's write access, and does not fall back to the
  configured login of *A question no candidate can decide turns to the
  session's login*
- **AND** the agent posts the question with both tag lines, and uses no
  picker

#### Scenario: A person is named only for a question a skill requires

- **WHEN** an agent asks the script whom to tag with `--person zed` for a
  question whose `ask` names no requiring skill, or with `--person ../x`
  for reach's question
- **THEN** the script refuses, prints no tag line, and records nothing

#### Scenario: A tagged person's answer without write access stays input

- **WHEN** reach's question tags `zed`, who has no write access to the
  repository, and an agent logs `zed`'s own comment answering it
- **THEN** the log file names `zed` as `answered_by`, with
  `authority: input`, and filter 1 treats it as an answer for no
  question, this one included

### Requirement: The post's own login is asked, not tagged

A post's own login is the one it goes out as (*A post goes out as a
GitHub App only through github-app's commands*). When a login given as
`--person` is the post's own, the script SHALL print no tag line for it,
and the agent SHALL not post the question if no tag line is left. With a
person in the session, the agent SHALL ask that person the question
through the picker, besides posting it when tag lines remain; with none,
it SHALL not ask that login.

#### Scenario: The post's own login is asked, not tagged

- **WHEN**, with a person in the session, an agent asks the script whom
  to tag reach's question with `--person alice --person zed`, and the
  post would go out as `alice`
- **THEN** the script prints only `@zed`, and the agent posts the
  question with that tag line and also asks the question through the
  picker
- **AND** with `--person alice` alone, the script prints no tag line, and
  the agent asks only through the picker, or, with no person in the
  session, asks no one

### Requirement: A plain post never tags a login that may be its own

When the script cannot read the login `gh api user` reads, any login
given as `--person` may be that login. The script SHALL then refuse
`--person` for a post that is not an App's. For an App's post, it SHALL
record the identity whenever a tag line names that login or the login
cannot be read, so the post hook blocks the question posted with plain
`gh`, as *A tag made for an App's post goes out only through github-app*
says.

#### Scenario: A plain post never tags a login that may be its own

- **WHEN** an agent asks the script whom to tag reach's question with
  `--person alice --person zed`, and `gh api user` fails
- **THEN** the script refuses, prints no tag line, and records nothing
- **AND** when the agent also passes the identity `bot`, the script
  prints `@alice` and `@zed`, and the post hook blocks the question
  posted with a plain `gh pr comment`
- **AND** with the identity `bot`, the post hook also blocks the plain
  post when `gh api user` reads `alice`, but not when it reads `carol`

## MODIFIED Requirements

### Requirement: A question in a post tags one person who can decide, if there is one

Unless its requiring skill names whom it tags, a question asked in a post
SHALL tag the first of these with write access to what it concerns: the
approver of the pull request adding the question's related earlier
decision; the first login with write access in the
`.inquisitor/reviewers` file (one login per line) of the repository it
concerns, or of the team's lore repository for a collective's question; and,
for a question about files, the author of the last commit to them.

#### Scenario: The approver of the earlier decision is tagged

- **WHEN** the second call recorded, with a question's `ask`, a related
  earlier decision that a person with write access approved
- **THEN** the question tags that person alone

#### Scenario: A listed reviewer is tagged next

- **WHEN** a question has no related earlier decision, and
  `.inquisitor/reviewers` lists a login with write access
- **THEN** the question tags that login

#### Scenario: An organization's question tags a reviewer from lore

- **WHEN** a question about a collective has no related
  earlier decision
- **THEN** the script reads `.inquisitor/reviewers` from the team's lore
  repository, not from the repository holding the current work

#### Scenario: The last commit's author is tagged last

- **WHEN** a question has no related earlier decision and the repository
  has no `.inquisitor/reviewers`
- **THEN** the question tags the author of the last commit to the files
  it concerns, when that author has write access

### Requirement: A question no candidate can decide turns to the session's login

Unless its requiring skill names whom it tags, when no tagging
candidate has write access, the script SHALL tag the login the
inquisitor's configuration names, when gh is logged in as it (*A
configured login counts only when gh is logged in as it*), if that login
has write access and the post goes out as a GitHub App. Any other post
goes out as that login, which is never tagged on its own post.
Otherwise the question SHALL tag no one. With a person in the session,
the agent SHALL ask it through the picker, unless gh, logged in as that
login, confirms the login lacks write access. In every other case the
question SHALL carry the untagged tag line of *A question no one can
decide is posted untagged*.

#### Scenario: The configured login is tagged when no candidate can decide

- **WHEN** no candidate has write access, the configured login is the
  account `gh` is logged in as and has write access, and the post goes out
  as a GitHub App
- **THEN** the question tags the configured login

#### Scenario: A post by the configured login asks through the picker

- **WHEN**, with a person in the session, no candidate has write access, the
  configured login has it, and the post would go out as that login
- **THEN** the agent asks the question through the picker, and posts no
  question tagging that login

#### Scenario: No configured login means asking through the picker

- **WHEN**, with a person in the session, no candidate has write access, and
  the configuration names no login, or names `maintainer` while `gh` is
  logged in as `contributor`
- **THEN** the agent asks the question through the picker, not in the post

#### Scenario: A headless session does not tag its own login

- **WHEN** a session with no person in it posts a question, no candidate has
  write access, and no login is configured, or the post goes out as the
  configured login
- **THEN** the question tags no one, with the untagged tag line of the
  next scenario, and uses no picker

#### Scenario: A question no one can decide is posted untagged

- **WHEN** no candidate has write access, and gh, logged in as the
  configured login, confirms that the login lacks it, whether or not a person is in the session
- **THEN** the question tags no one, and its tag line is the untagged
  tag line:
  `Inquisitor: no one could be tagged; name deciders in .inquisitor/reviewers.`

### Requirement: A tag line names the person a posted question tags

Once the second call vets a question `ask`, the agent SHALL add its
**tag lines** last, below any related-decision, person-required and
concerns lines: in a GitHub post, each line the script prints when
asked whom to tag, such as `@` and a login, or the fixed line of *A question no candidate
can decide turns to the session's login*; on Discord or Linear, one
mention per line, for each person that *An agent picks whom a Linear or
Discord question tags* says to tag.

#### Scenario: Adding the tag line keeps the vetted hash

- **WHEN** the second call vets a list item `- Should retries back off?`,
  followed by `Related: https://github.com/o/r/pull/3`, and the
  inquisitor script, asked whom to tag, finds `alice`
- **THEN** the agent adds the line `@alice` after the related-decision
  line, and the post hook finds the item's text and hash unchanged, and
  lets it through without the two calls running again
- **AND** so it does when the fixed line of *A question no candidate can
  decide turns to the session's login* takes the place of `@alice`

#### Scenario: Each person a requiring skill names gets a tag line

- **WHEN** the script, asked whom to tag reach's question, prints
  `@alice` and `@zed`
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
script finds by *A question in a post tags one person who can decide, if
there is one*, if the agent knows their account; else a person the
thread shows as likely to decide, such as whoever answered similar
questions or owns what it concerns. Picking no
one, it SHALL carry no tag line. It tags by `<@id>` or a role's `<@&id>` on
Discord, and by `@` and a display name or profile link on Linear.

#### Scenario: A Discord question tags the decider the agent knows there

- **WHEN** an agent asks a question in a Discord message, the inquisitor
  script finds `alice`, and the agent knows that her Discord user id is
  `222`
- **THEN** the question's tag line is `<@222>`
- **AND** when the agent does not know her account there, and the thread
  shows that the user `333` answered similar questions, the tag line is
  `<@333>`
- **AND** a question for which the agent can pick no one carries no tag
  line, not even the fixed line, and reaches whom a bot's untagged message
  reaches

#### Scenario: A Discord question tags each person its requiring skill names

- **WHEN** reach asks its approval question in a Discord message, naming
  `alice` and `zed` and giving their Discord user ids, `222` and `444`
- **THEN** the question's tag lines are `<@222>` and `<@444>`, whoever
  the inquisitor script would find
- **AND** when reach gives only `zed`'s id, the only tag line is
  `<@444>`
