## MODIFIED Requirements

### Requirement: Each item of a bot's message reaches the person its tag line mentions

In a bot account's message (*Whom a message reaches is set by its
mentions*), an item of an open-questions section whose tag lines mention someone
SHALL reach only the people those lines mention. Tag lines are as the
inquisitor's *A tag line names the person a posted question tags* sets.

#### Scenario: Each item of a bot's post reaches the person its tag line names

- **WHEN** an agent's bot account posts two questions in one
  open-questions section of an `o/web` issue, item 1 with the tag line
  `@maya` and item 2 with the tag line naming the person whose answer
  service this is
- **THEN** the person's answer service shows item 2 and not item 1, and
  Maya's shows item 1, if she subscribes to `o/web`
- **AND** a third item, with no tag line or only the fixed line that says no
  one could be tagged, reaches each subscriber with write access to what it
  concerns
- **AND** on Discord an item with the tag line `<@222>` reaches only the
  person whose Discord user id is `222`, and in a Linear comment an item
  whose tag line is Maya's profile link, or `@maya` where `maya` is her
  Linear display name, reaches only Maya

#### Scenario: An item with two tag lines reaches both people

- **WHEN** an agent's bot account asks a question in an `o/web` issue,
  with the tag lines `@maya` and `@zed`, where `zed` has no write access
  to `o/web`, and the person, Maya and Zed all subscribe to `o/web`
- **THEN** Maya's and Zed's answer services show it, and the person's
  does not
