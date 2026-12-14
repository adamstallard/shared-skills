## MODIFIED Requirements

### Requirement: An agent picks whom a Linear or Discord question tags

An agent's Linear or Discord question whose requiring skill names
people SHALL tag each of them whose account there the agent knows, and
no one else. Any other such question SHALL tag the person the
inquisitor script picks by *A question in a post tags one person who
can decide, if there is one*, if the agent knows their account there;
else someone the thread shows answering similar questions. Picking no one, the agent SHALL add no tag line. Tags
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
  line, so it reaches only those a bot's untagged message reaches

#### Scenario: A Discord question tags each person its requiring skill names

- **WHEN** an agent asks, in a Discord message, a question that a
  skill requires, and that skill names `alice` and `zed` and gives
  their Discord user ids, `222` and `444`
- **THEN** the question's tag lines are `<@222>` and `<@444>`, and no
  one the inquisitor script finds is tagged
- **AND** when the skill gives only `zed`'s id, the only tag line is
  `<@444>`
