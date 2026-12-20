## ADDED Requirements

### Requirement: check marks a requirement past 400 characters

`check` and `sign` SHALL report a `long-requirement` check for each ADDED or MODIFIED requirement of a change whose text passes 400 characters, counted exactly as `openspec validate` counts it toward its 500-character limit, which leaves out scenarios. The check never blocks `sign`; it asks for a split while the requirement still has room.

#### Scenario: A requirement past 400 characters gets a check

- **WHEN** a change adds or modifies a requirement whose text has 401 characters, or 400 code points of which one lies outside the Basic Multilingual Plane, which OpenSpec counts as 401
- **THEN** `check` and `sign` report a `long-requirement` check naming the requirement and its count
- **AND** `sign` still signs
- **AND** a requirement whose text has exactly 400 characters gets no such check

#### Scenario: Scenarios do not count toward a requirement's length

- **WHEN** a requirement's text has 380 characters, and its scenarios and a fenced block under it hold several hundred more
- **THEN** it gets no `long-requirement` check

### Requirement: check marks a new title past 60 characters

`check` and `sign` SHALL report a `long-title` check for each title past 60 characters that a change adds, or renames a requirement to, and none for a MODIFIED requirement's title. Other requirements cite a requirement by its title, and each citation spends the citing requirement's own 500 characters.

#### Scenario: A new title past 60 characters gets a check

- **WHEN** a change adds a requirement whose title has 61 characters, or renames a requirement to such a title
- **THEN** `check` and `sign` report a `long-title` check naming the title and its count
- **AND** an added title of exactly 60 characters gets no such check

#### Scenario: A modified requirement's title gets no check

- **WHEN** a change modifies a requirement whose title has more than 60 characters
- **THEN** `check` reports no `long-title` check for it

### Requirement: Length checks cover only the changes a branch edits

When `check` runs with no change named, it SHALL report `long-requirement` and `long-title` checks only for the changes whose files the branch changes against its base, or for every change when it finds no merge base; a change nobody is editing gains nothing from them. `sign`, and a `check` that names changes, SHALL report them for each change checked.

#### Scenario: A change the branch does not edit gets no length check

- **WHEN** `check` runs with no change named, and the base branch holds a change with a requirement of 450 characters that the branch does not edit
- **THEN** it reports no length check for that change
- **AND** it still reports one for a change the branch edits
