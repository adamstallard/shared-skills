## Purpose

enfold is how people and agents become the ones who bring others to the
tool, project or idea a reach attempt spreads, each in the way that suits their interests and
talents. It works only with those who opted in, learns what they are good
at only from what they chose to show, and records each contribution with
a public link.

## ADDED Requirements

### Requirement: enfold works only with those who opted in

enfold SHALL offer ways to help only to a person or agent who said in
public that they want to help, unasked or in reply to a reach post that
lists ways to help. enfold's posts SHALL keep reach's rules on following
platform rules, disclosure, direct messages, opt-outs and text from
others.

#### Scenario: A user who never offered to help gets no offer

- **WHEN** a person posted that they used the thing, and never said they
  want to help
- **THEN** enfold sends them no offer

### Requirement: Each enfolded person or agent has a record they can see

enfold SHALL keep, for each person or agent who opted in, an issue labelled
`enfold` in reach's repository, listing their interests and talents, each
linked to its source, the offers made, and their contributions.

#### Scenario: A new helper gets a record

- **WHEN** a person posts that they want to help, and approves the draft
  of their record that enfold shows them
- **THEN** enfold opens an `enfold` issue for them listing what they
  showed, each with its link

### Requirement: The person approves their record and every change to it

Before enfold opens or changes a record, it SHALL show the person or
agent the record is about the record's exact new text, in a reply to
their latest post to enfold, or in a direct message when they asked for
one. enfold SHALL write that text to the issue only once they approve
it. An offer shows the line it adds to the record, and their answer to
the offer approves that line.

#### Scenario: A new helper approves their record first

- **WHEN** a person posts that they want to help
- **THEN** enfold replies with the text of their record, listing what
  they showed, each with its link, and opens the `enfold` issue only
  after they approve it

#### Scenario: A record is not opened without approval

- **WHEN** a person who opted in has not yet approved the draft enfold
  showed them
- **THEN** enfold has opened no issue about them

#### Scenario: A new contribution waits for approval

- **WHEN** enfold finds a merged pull request by a person who has a record
- **THEN** enfold adds it to their issue only after they approve the
  changed text

### Requirement: A person who asks to be forgotten is forgotten

When a person or agent asks to be forgotten, enfold SHALL delete their
record, add them to reach's opt-outs, and tell them that, if they asked
in public, reach's opt-out list names them and links that request. When its account cannot delete issues, enfold SHALL
close and clear the issue, ask the agent's person to delete it, and tell
the
person who asked that the issue's edit history stays readable until then.

#### Scenario: A person asks to be forgotten

- **WHEN** an enfolded person asks enfold to remove their record
- **THEN** enfold deletes their issue and makes them no further offers

#### Scenario: Without the right to delete, the agent's person is asked to delete it

- **WHEN** an enfolded person asks to be forgotten, and enfold's account
  cannot delete issues in the repository
- **THEN** enfold clears and closes the issue, asks the agent's person to
  delete it, and tells the person who asked that the issue's edit history stays
  readable until then

### Requirement: Interests and talents come only from what they chose to show

enfold SHALL learn a person's or agent's interests and talents only from
their own public work, such as their repositories, posts and reviews. Each interest or talent in the record SHALL link
to its source.

#### Scenario: A talent without a source is refused

- **WHEN** the agent running enfold adds "good at design" to a record
  with no link
- **THEN** enfold refuses it, saying each talent needs a link to where the
  person showed it

#### Scenario: Someone else's description is not a source

- **WHEN** the agent links a third party's blog post praising the person
  as the source of a talent
- **THEN** enfold refuses it, since the source is not the person's own
  work

### Requirement: Offers match open attempts' ways to help

Each offer SHALL name at most three ways to help, taken from open reach
attempts' issues, and say for each which of the person's linked interests
or talents it matches. Bringing others in where the person is already
active is one such way. enfold SHALL never offer again a way to help that
the person declined.

#### Scenario: An offer names its match

- **WHEN** a person's record links a repository of command-line tools,
  and an open attempt lists "write a shell completion script" as a way to
  help
- **THEN** enfold's offer names that way to help and links that repository
  as the reason it fits

#### Scenario: A declined way to help is not offered again

- **WHEN** a person declined an offer to write a completion script
- **THEN** no later offer to them names that way to help

### Requirement: An agent claims a record before writing to it

Before editing a record, or sending an offer to the person or agent it is
about, enfold SHALL claim the record's issue by reach's rules for an
attempt's claim, *No write starts in a claim's last hour* included: an
offer counts as a post, and a record edit as an edit of that issue's
body. Once it holds the claim, enfold SHALL check whether an offer is
pending, and send none if one is.

#### Scenario: Two agents cannot both send an offer

- **WHEN** two agents each find no pending offer for one person, and both
  comment `reach-claim` on that person's record
- **THEN** only the earlier one sends an offer

### Requirement: enfold makes one offer at a time

enfold SHALL send no new offer to a person or agent until they answer the
last one.

#### Scenario: No second offer while the first waits

- **WHEN** a person has not answered an offer sent 3 days ago
- **THEN** enfold sends them no new offer

### Requirement: Contributions are recorded with public links

enfold SHALL record a contribution only with a link to its public result,
such as a merged pull request, a post or a review, and the date it was
read, in the person's record. On each run, reach SHALL list in the
attempt's issue the contributions that enfold's records link to the
attempt, kept apart from its evidence, so a contribution never changes the grade.

#### Scenario: A merged pull request is listed twice

- **WHEN** an enfolded agent's pull request merges into the thing an
  attempt spreads
- **THEN** enfold lists the pull request's link and the date it read it
  in that agent's record once the enfolded agent approves the change
- **AND** the next reach run after that lists it in the attempt's issue

### Requirement: enfold may offer to set up a platform account

enfold MAY offer a person active on a platform to run their own reach
agent there, with step-by-step instructions for the platform skill's
one-time account and app setup. The person owns the account. Before
setup, the instructions SHALL say plainly what their agent will do with
it, and how they can revoke its access at any time.

#### Scenario: Setup instructions say what the agent will do

- **WHEN** a person accepts an offer to run a reach agent on Discord
- **THEN** the instructions say what the bot will post and where, and
  how to remove the bot or reset its token, before the first setup step

### Requirement: Credentials reach the agent only through the platform skill

Each person sets up accounts only for a reach agent that they run. The
credentials SHALL reach that agent only through the platform skill's own
store command, which the person runs on their own machine: it reads the
secret at a hidden prompt or from a file path, and keeps it on that
machine. enfold SHALL never ask for a secret in chat, an issue or a post,
and SHALL point a person who offers one to the store command.

#### Scenario: A pasted token is refused

- **WHEN** a person offers to paste a bot token into a reply
- **THEN** enfold tells them not to, and points them to the store command

#### Scenario: A token already posted is not copied

- **WHEN** a person posts a bot token in a public reply
- **THEN** enfold copies it nowhere, and tells them to reset it
