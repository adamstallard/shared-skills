# reach: constraints, rejected alternatives and rationale

## Rationale

- **Rationale: An approver's yes counts only on GitHub.**
  A yes given elsewhere, such as in a Discord channel, can be read only by accounts that place lets in, so a later run may be unable to check it. A copy of it posted on GitHub would have to be trusted, and in a public repository anyone can comment. Every rule added to make such copies trustworthy opened new gaps in how a yes counts; spec-check's consistency reads, in which a fresh agent checks the spec against every other spec, found such gaps in five rounds. reach also posts nothing for approvers outside GitHub: an answer service posts the person's reply to a tagged message in that message's own thread, so a notice on Discord would get its reply on Discord, where a yes counts for nothing. Each question has an issue of its own, since a plain yes in an issue holding several questions could not be matched to one of them. On GitHub every run can read who wrote a comment and who last edited it. A comment counts only while its last editor is its author: an answer service corrects a relay post by editing it in place as the relay, so that correction still counts, while an edit by anyone else, such as an admin, disqualifies the comment. The only part of an answer file that says who answered is its `answered_by` field, which the inquisitor takes at its word. Any writer to the repository can set it, including writers who are not approvers, so reach counts no answer file. The inquisitor's filter 1 skips a question an earlier answer settles, so reach says that only a counting yes settles its approval question; otherwise an answer file could keep that question from being asked. A relay's `User says: ` comment shows only the bot as its author, not whose answer it relays, so reach counts it only once the approver, admin or not, names that relay in their own comment on the list's issue.
  Evidence: the consistency reads that found gaps in how a yes counts, each recorded in its commit's `Spec-check:` trailer and message: [4ae1c738](https://github.com/adamstallard/shared-skills/commit/4ae1c7387ddc2f9df3cdc5b49afdab49924d69d8), [b4b108b5](https://github.com/adamstallard/shared-skills/commit/b4b108b5428f5f3e5ce338969ea50cbb5c7beca7), [7b00fea0](https://github.com/adamstallard/shared-skills/commit/7b00fea0a3fa595c6f3b155cf57b42574ecf2cb5), [502d6911](https://github.com/adamstallard/shared-skills/commit/502d691181d21b3ba33979306a99cd59e05a65fd), [13a7a3fe](https://github.com/adamstallard/shared-skills/commit/13a7a3febc8c392a266d052aee04ecf2d0cac140)
  Evidence: the consistency read that found that any writer to the repository can push an answer file naming anyone, recorded in the message of [4ab232a0](https://github.com/adamstallard/shared-skills/commit/4ab232a0efe121f28f207e5f9ea0716e9588d1b3)
  Evidence: the answer-service spec's requirements *A question's thread is where a reply to it goes* and *A relay post can be edited where it was posted*, [answer-service spec](../answer-service/spec.md)
  Evidence: the inquisitor spec's requirements *Every question passes four filters before a person sees it*, *An agent logs a bot's comment only as input* and *A questions-branch decision counts only unchanged and by write access*, which counts an answer file only from someone with write access, [inquisitor spec](../inquisitor/spec.md)
  Evidence: Discord's API returns a server channel's messages only to a caller with permission to view that channel, https://docs.discord.com/developers/resources/message
  Evidence: GitHub's GraphQL API gives each issue comment its `author` and its `editor`, the actor who last edited it, https://docs.github.com/en/graphql/reference/issues
  Evidence: on a public repository, any account can comment, even one under 24 hours old, unless a maintainer turns on an interaction limit for a while, https://docs.github.com/en/communities/moderating-comments-and-conversations/limiting-interactions-in-your-repository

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
