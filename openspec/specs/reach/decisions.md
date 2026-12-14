# reach: constraints, rejected alternatives and rationale

## Rationale

- **Rationale: An approver's yes counts from their comment, answer file or relay.**
  A relay's `User says: ` comment shows only that a bot posted it, so the inquisitor skill counts the answer file the answer service pushes instead, taking the file's `answered_by` at its word while the file is unchanged since the commit that added it. reach counts an answer file the same way. But the answer service pushes as the approver, which needs write access the approver may lack. So reach also counts a `User says: ` post by the approver's relay, a bot account that posts for that one approver, once the approver names it in their own comment on the list's issue and reach copies it into their list entry: the approver's own comment is what ties the bot to them.
  Evidence: the inquisitor spec's requirements *An agent logs a bot's comment only as input* and *A questions-branch decision counts only unchanged and by write access*, [inquisitor spec](../inquisitor/spec.md)
  Evidence: the answer-service spec's requirement *An owed push refused for good is not retried* drops an answer file whose push is refused for lack of access, [answer-service spec](../answer-service/spec.md)

- **Rationale: One open attempt per thing, kind and community.**
  Two agents running the same experiment on the same community at once would look like a coordinated campaign; GitHub's rules, for one, forbid coordinated inauthentic activity.
  Evidence: GitHub's Acceptable Use Policies forbid automated excessive bulk activity and coordinated inauthentic activity, https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies

- **Rationale: Evidence of uptake is public and dated.**
  Evidence must be something anyone can recheck. GitHub's repository traffic counts, the obvious non-public source of uptake numbers, can be read only by people with write access, and only for the last 14 days, so no outsider can recheck them and they vanish within weeks. Discord messages can be read only by an account the server lets into the channel, which the server grants as it chooses, so not everyone can recheck them.
  Evidence: GitHub's traffic endpoints return clones and views for the last 14 days, for repositories the caller has write access to, https://docs.github.com/en/rest/metrics/traffic
  Evidence: Discord's API returns a server channel's messages only to a caller with permission to view that channel, https://docs.discord.com/developers/resources/message

- **Rationale: Harm is recorded whoever can see it.**
  Harm counts toward closing an attempt (*Attempts with no net uptake are closed*), and a platform may suspend or terminate an account that breaks its rules, ending every attempt that account runs; so reach records every sign of harm its account can see, private ones included. A harm entry names no one, to hide how a person opted out: a block or complaint is also an opt-out, and the opt-out list names the account but not how it opted out. The hiding is partial: GitHub shows the exact time of the opt-out comment and of the edit that adds the harm entry, so a reader can match the two.
  Evidence: GitHub may respond to a breach of its rules with account suspension, account termination or removal of content, https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies
  Evidence: GitHub's REST API gives every issue comment a `created_at` time, https://docs.github.com/en/rest/issues/comments
  Evidence: GitHub's GraphQL API gives each edit to an issue's body as a `UserContentEdit`, with `editedAt`, the time of the edit, https://docs.github.com/en/graphql/reference/users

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
