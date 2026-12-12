## Purpose

enfold helps a person or agent who wants to join a reach attempt find a
way to help that suits their interests and talents. It works only with
those who opted in, learns what they are good at only from what they
choose to show, and records each contribution as public evidence.

## ADDED Requirements

### Requirement: enfold works only with those who opted in

enfold SHALL offer ways to help only to a person or agent who said in
public that they want to help, unasked or in reply to a reach post that
lists ways to help. enfold's posts SHALL keep reach's rules on where it
posts, first contacts, and who is not contacted again.

#### Scenario: A user who never offered to help gets no offer

- **WHEN** a person posted that they used the thing, and never said they
  want to help
- **THEN** enfold sends them no offer

### Requirement: Each enfolded person or agent has a record they can see

enfold SHALL keep, for each person or agent who opted in, an issue labelled
`enfold` in the public repository reach runs in, listing their interests and
talents, each linked to where they showed it, the offers made, and their
contributions. When they ask, enfold SHALL delete the issue and make no
further offers; when its account cannot delete issues, it closes and
clears the issue and asks its person to delete it.

#### Scenario: A person asks to be forgotten

- **WHEN** an enfolded person asks enfold to remove their record
- **THEN** enfold deletes their issue and makes them no further offers

#### Scenario: Without the right to delete, the agent's person is asked to delete it

- **WHEN** an enfolded person asks to be forgotten, and enfold's account
  cannot delete issues in the repository
- **THEN** enfold clears and closes the issue, and asks its person to
  delete it

### Requirement: Interests and talents come only from what they chose to show

enfold SHALL learn a person's or agent's interests and talents only from
their own public work, such as their repositories, posts and reviews. Each interest or talent in the record SHALL link
to its source.

#### Scenario: A talent without a source is refused

- **WHEN** the agent running enfold adds "good at design" to a record
  with no link
- **THEN** enfold refuses it, saying each talent needs a link to where the
  person showed it

### Requirement: Offers match open attempts' ways to help

Each offer SHALL name at most three ways to help, each taken from the ways
to help listed in an open reach attempt's issue, and each saying which of
the person's linked interests or talents it matches.

#### Scenario: An offer names its match

- **WHEN** a person's record links a repository of command-line tools,
  and an open attempt lists "write a shell completion script" as a way to
  help
- **THEN** enfold's offer names that way to help and links that repository
  as the reason it fits

### Requirement: enfold makes one offer at a time

enfold SHALL send no new offer to a person or agent until they answer the
last one.

#### Scenario: No second offer while the first waits

- **WHEN** a person has not answered an offer sent 3 days ago
- **THEN** enfold sends them no new offer

### Requirement: Contributions are recorded with public links

enfold SHALL record a contribution only with a link to its public result,
such as a merged pull request, a post or a review, and the date it was
read. It SHALL list the contribution in the person's record, and in the
attempt issue's contributions, kept apart from the attempt's evidence, so a
contribution never changes the grade.

#### Scenario: A merged pull request is listed twice

- **WHEN** an enfolded agent's pull request on the thing merges
- **THEN** enfold lists its link and date in the agent's record and in the
  attempt's issue
