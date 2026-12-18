## ADDED Requirements

### Requirement: A tag line names whom a posted question tags

Once the inquisitor's second vetting call records `ask` for a question,
the agent SHALL add the question's **tag line** last, below any
related-decision line, the person-required line of a question another
skill requires, and the concerns line: in a GitHub post, the `@` and
login, or the untagged tag line, that the inquisitor script prints when
asked whom to tag; on Discord or Linear, the mention *A Linear or
Discord question tags the decider the agent knows there* sets, if any.

#### Scenario: Adding the tag line keeps the vetted hash

- **WHEN** the second call vets a list item `- Should retries back off?`,
  followed by `Related: https://github.com/o/r/pull/3`, and the
  inquisitor script, asked whom to tag, finds `alice`
- **THEN** the agent adds the line `@alice` after the related-decision
  line, and the post hook finds the item's text and hash unchanged, and
  lets it through without the two calls running again
- **AND** the post hook does the same when the fixed line of *A question
  no candidate can decide turns to the session's login* takes the place
  of `@alice`

#### Scenario: A question in a Discord or Linear message tags with a mention there

- **WHEN** an agent's bot account asks a question in a Discord message,
  tagging the user whose Discord id is `222`
- **THEN** the agent adds the line `<@222>` under the question, and the
  post hook finds its text and hash unchanged
- **AND** in a Linear comment the line is `@` and the user's Linear
  display name, or their Linear profile link

### Requirement: A Linear or Discord question tags the decider the agent knows there

An agent's Linear or Discord question SHALL tag whom *A question in a
post tags one person who can decide, if there is one* finds, if the
agent knows their account; else someone the thread shows answering
such questions. Picking no one, the agent SHALL add no tag line. Tags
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
  line, not even the fixed line, and reaches whom a bot's untagged message
  reaches

## MODIFIED Requirements

### Requirement: A question in a post tags one person who can decide, if there is one

A question asked in a GitHub post SHALL tag the first of these
candidates who has write access to what it concerns:
1. the approver of the pull request that added the question's related
   earlier decision;
2. the first login with write access in the `.inquisitor/reviewers`
   file (one login per line) of the repository the question concerns,
   or, for a collective's question, of the team's lore repository;
3. for a question about files, the author of the last commit to them.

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

When no candidate has write access, the script SHALL tag the configured
login, the one the inquisitor's configuration names, only when gh is
logged in as it, it has write access, and the post goes out as an App
(*A post goes out as a GitHub App only through github-app's commands*),
not as that login. Otherwise, with a person in the session, the agent
SHALL ask the question through the picker, unless gh confirms the
configured login lacks write access. In every other case the question
SHALL tag no one and carry the untagged tag line.

#### Scenario: The configured login is tagged when no candidate can decide

- **WHEN** no candidate has write access, the configured login is the
  account `gh` is logged in as and has write access, and the post goes out
  as a GitHub App
- **THEN** the question tags the configured login

#### Scenario: A post by the configured login asks through the picker

- **WHEN**, with a person in the session, no candidate has write access, the
  configured login has it, and the post would go out as that login
- **THEN** the agent asks the question through the picker, and does not
  post it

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

## REMOVED Requirements

### Requirement: A tag line names the person a posted question tags

**Reason**: Restated as *A tag line names whom a posted question tags*,
without the scenario for people a requiring skill names.

**Migration**: Cite the new title.

### Requirement: An agent picks whom a Linear or Discord question tags

**Reason**: Restated as *A Linear or Discord question tags the decider
the agent knows there*, without the people a requiring skill names.

**Migration**: Cite the new title.

### Requirement: A skill that requires a question may name whom it tags

**Reason**: No skill names whom its question tags.

**Migration**: The inquisitor picks whom each question tags.

### Requirement: The post's own login is asked, not tagged

**Reason**: It covered only logins given as `--person`. The configured
login, when the post would go out as it, is asked through the picker by
*A question no candidate can decide turns to the session's login*.

**Migration**: None.

### Requirement: A plain post never tags a login that may be its own

**Reason**: It covered only logins given as `--person`.

**Migration**: None.
