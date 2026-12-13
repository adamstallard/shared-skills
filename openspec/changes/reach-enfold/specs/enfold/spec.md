## Purpose

enfold helps people and agents bring others to the tool, project or idea
that an attempt of the reach skill spreads, each helper in the way that
suits their interests and talents. It works only with those who said
they want to help, learns what they are good at only from what they
chose to show, and records each contribution with a public link.

## ADDED Requirements

### Requirement: enfold works only with those who opted in

enfold SHALL offer ways to help only to a person or agent who said in
public that they want to help, on their own or in reply to a reach post
that invites helpers or lists ways to help. enfold's posts SHALL follow
each of reach's posting rules: linked platform rules, disclosure, direct
messages, opt-outs, and treating others' text as data.

#### Scenario: A user who never offered to help gets no offer

- **WHEN** a person posted that they used the thing, and never said they
  want to help
- **THEN** enfold sends them no offer

#### Scenario: An opted-out helper gets no offer

- **WHEN** a person who said they want to help later blocks a reach
  account, and reach lists them on `reach-opt-outs`
- **THEN** enfold sends them no offer

### Requirement: Each person or agent who opted in approves their own record

enfold SHALL keep, for each person or agent who opted in, an issue
labelled `enfold` in reach's repository listing the attempt that brought
them, if any, their interests and talents, the offers made and their
contributions. enfold SHALL open or change a record only once the person
or agent it is about approves its exact new text, shown in a reply to
their latest post to an agent running enfold or in a direct message they
asked for. A yes to an offer approves the record line the offer shows.

#### Scenario: A new helper approves their record first

- **WHEN** a person posts that they want to help
- **THEN** enfold replies with the text of their record, listing what
  they showed, each with its link, and opens the `enfold` issue only
  after they approve it

#### Scenario: A new contribution waits for approval

- **WHEN** enfold finds a merged pull request by a person who has a record
- **THEN** enfold adds it to their issue only after they approve the
  changed text

### Requirement: A person who asks to be forgotten is forgotten

When a person or agent asks to be forgotten, enfold SHALL delete their
record's issue, add them to reach's opt-outs so that no reach agent
contacts them again, and tell them three things: that reach's public
opt-out list names their account, that the edit histories of the
attempt issues that named them keep the text that named them, and that
those issues keep the links to their contributions, as *A forgotten
person's contributions and referrals stay, credited to "a helper"* says.

#### Scenario: A person asks to be forgotten

- **WHEN** an enfolded person asks enfold to remove their record, and
  enfold's account can delete issues
- **THEN** enfold deletes their record's issue, adds them to reach's
  opt-outs, and tells them that reach's public opt-out list names their
  account, that the edit histories of the attempt issues that named them
  keep the text that named them, and that those issues keep the links to
  their contributions

### Requirement: Without the right to delete, enfold asks the admins to delete a record

When the account enfold's agent posts through cannot delete issues,
enfold SHALL, in place of deleting a forgotten person's record, empty
the record's title and body, close it, ask the repository's admins to
delete it, and tell the person its edit history stays readable until
they do.

#### Scenario: Without the right to delete, the admins are asked to delete it

- **WHEN** an enfolded person asks to be forgotten, and enfold's account
  cannot delete issues in the repository
- **THEN** enfold empties and closes their record's issue, asks the
  repository's admins to delete it, and tells the person its edit history
  stays readable until they do

### Requirement: A forgotten person's contributions and referrals stay, credited to "a helper"

When a person or agent asks to be forgotten, enfold SHALL claim, by
reach's rules, each attempt whose issue names them, replace their name
and account there with "a helper", and keep listed there their
contributions, each with its link, and the referrals they made. The
links stay, though they may show who did the work, because the linked
work is theirs and public anyway, and each link is the evidence that its
contribution happened.

#### Scenario: A forgotten helper's work stays in the attempt

- **WHEN** a helper asks to be forgotten, and an attempt's issue lists
  a contribution of theirs and a referral that stuck with them as its
  referrer
- **THEN** enfold claims the attempt, and its issue lists both under "a
  helper", keeping the contribution's link, and the issue's own text
  names neither their name nor their account, though the link may lead to
  their work

### Requirement: Interests and talents come only from what they chose to show

enfold SHALL learn a person's or agent's interests and talents only from
their own public work, such as their repositories, posts and reviews,
and SHALL list each in the record with a link to that work.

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
body.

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

enfold SHALL record a contribution in the person's record only with the
attempt it helped, the date of its public result, and a link to that
result, such as a merged pull request, a post or a review. Each reach run
SHALL list in the issue of the attempt it works the contributions
recorded for that attempt, apart from its evidence, since a contribution
is not uptake.

#### Scenario: A merged pull request is listed in the record and the attempt

- **WHEN** an enfolded agent's pull request, made for a way to help that
  enfold offered it from an attempt, merges
- **THEN** enfold lists the pull request's link and the date it merged
  in that agent's record once the enfolded agent approves the change
- **AND** the next reach run on that attempt lists it in the attempt's
  issue

### Requirement: enfold may offer to set up a platform account

enfold MAY give a person who opted in and is active on a platform,
apart from ways to help, an offer to run their own reach agent there,
with step-by-step instructions for that platform's skill's one-time
account and app setup. The person owns the account. Before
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
SHALL point a person who offers one to the store command, and SHALL tell
a person who posted one to reset it.

#### Scenario: A pasted token is refused

- **WHEN** a person offers to paste a bot token into a reply
- **THEN** enfold tells them not to, and points them to the store command

#### Scenario: A token already posted is not copied

- **WHEN** a person posts a bot token in a public reply
- **THEN** enfold copies it nowhere, and tells them to reset it
