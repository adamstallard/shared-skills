# reach: constraints, rejected alternatives and rationale

## Rationale

- **Rationale: An approver's yes counts from their comment, answer file or relay.**
  A relay's `User says: ` comment shows only that a bot posted it, so the inquisitor skill counts the answer file the answer service pushes instead, taking the file's `answered_by` at its word while the file is unchanged since the commit that added it. reach counts an answer file the same way. But the answer service pushes as the approver, which needs write access the approver may lack. So reach also counts a `User says: ` post by the approver's relay, a bot account that posts for that one approver, once the approver names it in their own comment on the list's issue and reach copies it into their list entry: the approver's own comment is what ties the bot to them.
  Evidence: the inquisitor spec's requirements *An agent logs a bot's comment only as input* and *A questions-branch decision counts only unchanged and by write access*, [inquisitor spec](../inquisitor/spec.md)
  Evidence: the answer-service spec's requirement *An owed push refused for good is not retried* drops an answer file whose push is refused for lack of access, [answer-service spec](../answer-service/spec.md)

- **Rationale: One open attempt per thing, kind and community.**
  Two agents running the same experiment on the same community at once would look like a coordinated campaign; GitHub's rules, for one, forbid coordinated inauthentic activity.
  Evidence: GitHub's Acceptable Use Policies forbid automated excessive bulk activity and coordinated inauthentic activity, https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies

- **Rationale: An agent claims an attempt before working it.**
  Agents run by different people share each attempt's issue, so without one writer at a time two runs could post to the same people at once and overwrite each other's edits to the body. A claim made by comment needs no store beyond the issue, and GitHub gives every agent the same order of comments, so all agree which claim came first.
  Evidence: GitHub's REST API lists an issue's comments ordered by ascending ID, https://docs.github.com/en/rest/issues/comments

- **Rationale: No write starts in a claim's last hour.**
  A post or edit checked just before the claim lapses can land after the lapse, when another agent may already hold the next claim. Each is abandoned unless sent within an hour of its check, so asking for more than an hour left keeps every one inside the claim.
  Evidence: TLC 2.19, from TLC's release v1.7.4, run 2026-12-12 on the claims model with the check asking only that the claim be live (`Margin = 0`, any time left at all), found two agents with writes in flight at once. Asking for more than an hour left (`Margin = 1`, as in the model's own configuration), it found no state with two writers (`OneWriter`) or a writer without the claim (`WriterHoldsClaim`) among 1,027,232 states, within the model's bounds of 2 agents, 9 hours and 4 comments; counting in half hours (Lease 12, Margin 2, MaxLatency 2, MaxTime 16, MaxComments 4), it found none among 17,955,651 states, [Claims.tla](model/Claims.tla)

- **Rationale: Attempts that spread through users start first.**
  Messaging strangers in bulk is what platforms ban: GitHub forbids spamming, bulk promotion and unsolicited solicitation, and may suspend or terminate an account that breaks its rules. Spreading through people who already use the thing sends nothing unasked. Rewards in money or prizes are not among the favored ways, because an expected outside reward can weaken people's own interest in an activity, the overjustification effect.
  Evidence: GitHub's Acceptable Use Policies forbid spamming, bulk distribution of promotions and relaying unsolicited advertising or solicitation, and list account suspension, account termination and removal of content as its responses, https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies
  Evidence: the overjustification effect, in which an expected external incentive such as money or prizes lowers a person's motivation for an activity they already find rewarding, https://en.wikipedia.org/wiki/Overjustification_effect

- **Rationale: Evidence of uptake is public and dated.**
  A grade must be one anyone can recheck. GitHub's repository traffic counts, the obvious source of uptake numbers that is not public, can be read only by people with write access, and only for the last 14 days, so no outsider can recheck them and they vanish within weeks. Discord messages can be read only by an account the server lets into the channel, which the server grants as it chooses, so not everyone can recheck them.
  Evidence: GitHub's traffic endpoints return clones and views for the last 14 days, for repositories the caller has write access to, https://docs.github.com/en/rest/metrics/traffic
  Evidence: Discord's API returns a server channel's messages only to a caller with permission to view that channel, https://docs.discord.com/developers/resources/message

- **Rationale: Harm is recorded whoever can see it.**
  A platform may suspend or terminate an account that breaks its rules, ending every attempt that account runs. A private sign of harm, such as a block, warns of suspension as much as a public one, so the grade subtracts every sign the account can see. A block, unsubscribe or complaint is also an opt-out: reach posts a comment on the `reach-opt-outs` issue naming the account that opted out, and GitHub shows that comment's exact time. A harm entry dated by day could be matched to that comment, showing who complained or blocked; dated by week, it matches every opt-out listed that week.
  Evidence: GitHub may respond to a breach of its rules with account suspension, account termination or removal of content, https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies
  Evidence: GitHub's REST API gives every issue comment a `created_at` time, https://docs.github.com/en/rest/issues/comments

- **Rationale: A week's harm is added in one edit after the week ends.**
  GitHub shows the exact time of each edit to an issue's body, as it does of each opt-out comment. A harm entry added to the attempt's issue minutes after the opt-out comment for the same block, unsubscribe or complaint could be matched to it, even dated by week. Added with the rest of its week after the week ends, it matches every opt-out listed that week.
  Evidence: GitHub's GraphQL API gives each edit to an issue's body as a `UserContentEdit`, with `editedAt`, the time of the edit, https://docs.github.com/en/graphql/reference/users
  Evidence: anyone with read access to a repository can view a comment's edit history, and reach runs only in public repositories, https://docs.github.com/en/communities/moderating-comments-and-conversations/tracking-changes-in-a-comment; a signed-out fetch of an issue in this public repository on 2026-12-12 gave `viewerCanReadUserContentEdits: true`, https://github.com/adamstallard/shared-skills/issues/112

- **Rationale: An attempt's grade is people reached minus harm.**
  Stars can be bought, so a grade that counted them would reward whoever bought them.
  Evidence: a study found millions of suspected fake GitHub stars, rising sharply in 2024, https://arxiv.org/abs/2412.13459

- **Rationale: A download lift counts one person per 100 downloads.**
  Downloads include build servers, mirrors and robots, and a thing's usual downloads continue whatever an attempt does. So the grade counts only how far downloads since the attempt started exceed those over as many days before it. It converts that to people at the requirement's 100 downloads each, and splits it evenly between the thing's attempts open on the day reach reads the counts, since any of them may have caused it.
  Evidence: npm download counts include build servers, mirrors and robots, and are not the number of users, https://blog.npmjs.org/post/92574016600/numeric-precision-matters-how-npm-download-counts-work

- **Rationale: Runs are shared by grade, and new attempts keep a fifth.**
  Giving every run to the best attempt so far never learns whether an untried attempt would do better, the exploration–exploitation tradeoff of the multi-armed bandit problem. The epsilon-greedy strategy answers it by keeping a fixed share of trials for exploring; reach keeps its fixed share for new attempts, the ones it knows least about.
  Evidence: the epsilon-greedy strategy picks the best option for a proportion 1−ε of trials and a random one for the rest, https://en.wikipedia.org/wiki/Multi-armed_bandit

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
