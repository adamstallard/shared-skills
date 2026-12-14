# reach: constraints, rejected alternatives and rationale

## Rationale

- **Rationale: Approvers are collaborators with triage access or more.**
  Triage is the least access that can add a label, and GitHub keeps the list of who has it, so reach needs no approvers list of its own to keep trustworthy. GitHub records no one's past access, so reach checks the collaborators list each time it reads an approval, and an approval lapses once the person who added the label loses that access. A GitHub App's bot is not a collaborator, so a reach agent's App, which can label issues through its installation, cannot approve anything. An agent may also post as a `User` account, which an admin could make a collaborator, so reach excludes every account that opened one of its issues; otherwise an agent could approve the kinds it proposes.
  Evidence: GitHub's repository roles let triage, and every role above it, apply labels, while read cannot, https://docs.github.com/en/organizations/managing-user-access-to-your-organizations-repositories/managing-repository-roles/repository-roles-for-an-organization
  Evidence: a measurement on 2026-12-14: GitHub's collaborator permission endpoint answered `none` for the App bot `github-actions[bot]` on this repository, and the repository's collaborators list held only `User` accounts, https://docs.github.com/en/rest/collaborators/collaborators

- **Rationale: An approval is a label an approver adds to reach's question issue.**
  Counting a yes from comments needed rules for who wrote a comment, who last edited it, which issue held it, which bot posted it for whom, and when its giver became an approver. spec-check's consistency reads, in which a fresh agent checks the spec against every other spec, found new gaps in those rules round after round. A label needs none of them: GitHub records who added it and when as an issue event, only triage access or more can add it, and it holds no text to read. Each question has its own issue, so a label approves exactly one thing, and reach recognizes a kind by its issue, so once that issue is closed with a no, reach finds the kind refused and never asks about it again. The issue mentions no one: the collaborators list is not public, so mentioning every approver would publish who holds triage access, and it would also notify approvers who had opted out of hearing from reach. The issue holds no `?`, so the inquisitor's post hook finds no question in it to vet. A yes given anywhere else, such as on Discord, may be unreadable to a later run, so reach counts none.
  Evidence: the consistency reads that found gaps in counting a yes from comments, recorded in their commits' messages and `Spec-check:` trailers: [4ae1c738](https://github.com/adamstallard/shared-skills/commit/4ae1c7387ddc2f9df3cdc5b49afdab49924d69d8), [b4b108b5](https://github.com/adamstallard/shared-skills/commit/b4b108b5428f5f3e5ce338969ea50cbb5c7beca7), [7b00fea0](https://github.com/adamstallard/shared-skills/commit/7b00fea0a3fa595c6f3b155cf57b42574ecf2cb5), [502d6911](https://github.com/adamstallard/shared-skills/commit/502d691181d21b3ba33979306a99cd59e05a65fd), [13a7a3fe](https://github.com/adamstallard/shared-skills/commit/13a7a3febc8c392a266d052aee04ecf2d0cac140)
  Evidence: the later reads whose `Spec-check:` trailers record an unresolved finding about the design of how a yes counts: [7beb44c2](https://github.com/adamstallard/shared-skills/commit/7beb44c27fcdace3ea0975096148592b1c16b046), [aa6f4525](https://github.com/adamstallard/shared-skills/commit/aa6f45256e0c988899d61dadc23d23c71791f7df), [58fa64f3](https://github.com/adamstallard/shared-skills/commit/58fa64f333e5fb6428007c2613df18627e794ab4), [aaa5c9e7](https://github.com/adamstallard/shared-skills/commit/aaa5c9e7bfcf5bbde992a44b940b31f48655d815)
  Evidence: listing a repository's collaborators needs write, maintain or admin access, https://docs.github.com/en/rest/collaborators/collaborators
  Evidence: GitHub's issue events include a `labeled` event naming the actor who added the label and when, https://docs.github.com/en/rest/using-the-rest-api/issue-event-types
  Evidence: Discord's API returns a server channel's messages only to a caller with permission to view that channel, https://docs.discord.com/developers/resources/message

- **Rationale: One open attempt per thing, kind and community.**
  Two agents running the same experiment on the same community at once would look like a coordinated campaign; GitHub's rules, for one, forbid coordinated inauthentic activity.
  Evidence: GitHub's Acceptable Use Policies forbid automated excessive bulk activity and coordinated inauthentic activity, https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies

- **Rationale: Evidence of benefit is public and dated.**
  Evidence must be something anyone can recheck, since attempts are judged and learned from in public. GitHub's repository traffic counts can be read only by people with write access, and only for the last 14 days, so no outsider can recheck them and they vanish within weeks. Discord messages can be read only by an account the server lets into the channel, as the server chooses, so not everyone can recheck them.
  Evidence: GitHub's traffic endpoints return clones and views for the last 14 days, for repositories the caller has write access to, https://docs.github.com/en/rest/metrics/traffic
  Evidence: Discord's API returns a server channel's messages only to a caller with permission to view that channel, https://docs.discord.com/developers/resources/message

- **Rationale: Harm is recorded whoever can see it.**
  Harm counts toward closing an attempt (*Attempts with no net benefit are closed*). A platform may also suspend or terminate an account that breaks its rules, ending every attempt that account runs, and private harm such as blocks and reports is a warning of that. So reach records every sign of harm that an agent working the attempt sees through its account, private ones included. A harm entry names no one, because a block or complaint is also an opt-out, and naming the person would show how they opted out, which a private opt-out's entry on the opt-out list does not show. The hiding is partial: GitHub shows the exact time of reach's comment listing the opt-out and of the edit that adds the harm entry, so a reader can match the two.
  Evidence: GitHub may respond to a breach of its rules with account suspension, account termination or removal of content, https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies
  Evidence: GitHub's REST API gives every issue comment a `created_at` time, https://docs.github.com/en/rest/issues/comments
  Evidence: GitHub's GraphQL API gives each edit to an issue's body as a `UserContentEdit`, with `editedAt`, the time of the edit, https://docs.github.com/en/graphql/reference/issues and https://docs.github.com/en/graphql/reference/users

- **Rationale: Every post says it comes from an agent.**
  People must be told when they are dealing with an AI system, and a recommendation made for a reward must say so, since the reward changes how much readers should trust it.
  Evidence: the EU AI Act requires that people interacting with an AI system be told so, Article 50(1), https://artificialintelligenceact.eu/article/50/
  Evidence: the FTC's Endorsement Guides require a connection between endorser and seller that might affect the endorsement's credibility, including payment or free products, to be disclosed clearly and conspicuously, 16 CFR 255.5, https://www.law.cornell.edu/cfr/text/16/255.5

- **Rationale: reach sends no unsolicited direct messages.**
  A direct message nobody asked for is unsolicited solicitation, which GitHub's rules forbid.
  Evidence: GitHub's Acceptable Use Policies forbid relaying unsolicited advertising or solicitation, and using information from the service to send unsolicited emails to users, https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies

- **Rationale: Every opt-out and block is listed and honored for good.**
  US law requires senders of commercial email to stop within 10 business days of an opt-out; reach applies that rule to every message it sends, and to every agent, since an opt-out kept by one attempt or one agent would let the next one break it. The list names each account rather than a hash of it, since a hash would hide little: on GitHub, for one, account ids are handed out in order, so anyone can hash every id and match the list.
  Evidence: the CAN-SPAM Act makes it unlawful to send commercial email to a recipient more than 10 business days after they asked not to receive it, 15 U.S.C. 7704(a)(4), https://www.law.cornell.edu/uscode/text/15/7704
  Evidence: GitHub's REST API lists every account in the order it signed up, paged by its numeric id, https://docs.github.com/en/rest/users/users

- **Rationale: Anyone may join where reach watches.**
  An offer of work sent to someone who never asked for one is unsolicited solicitation, which GitHub's rules forbid, so reach offers ways to help only to those who said they want to help or asked how to.
  Evidence: GitHub's Acceptable Use Policies forbid relaying unsolicited advertising or solicitation, https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies
