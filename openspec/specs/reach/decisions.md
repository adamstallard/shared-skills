# reach: constraints, rejected alternatives and rationale

## Rationale

- **Rationale: An approver's yes counts from their comment or their answer file.**
  A relay's `User says: ` comment shows only that a bot posted it, so the inquisitor counts the answer file the answer service pushes instead, taking the file at its word while the file is unchanged. reach counts a yes the same way, unchanged files and unedited comments only, so the two skills read one answer alike; it asks for no write access, since an approver may lack it.
  Evidence: the inquisitor spec's requirements *An agent logs a bot's comment only as input* and *A questions-branch decision counts only unchanged and by write access*, [inquisitor spec](../inquisitor/spec.md)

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
  A grade must be one anyone can recheck. GitHub's repository traffic counts, the obvious private source, can be read only by people with write access, and only for the last 14 days, so no outsider can recheck them and they vanish within weeks.
  Evidence: GitHub's traffic endpoints return clones and views for the last 14 days, for repositories the caller has write access to, https://docs.github.com/en/rest/metrics/traffic

- **Rationale: Harm is recorded whoever can see it.**
  A platform may suspend or terminate an account that breaks its rules, which ends every attempt that account runs, so the grade counts every sign of harm the account can see, not only the public ones.
  Evidence: GitHub may respond to a breach of its rules with account suspension, account termination or removal of content, https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies

- **Rationale: An attempt's grade is people reached minus harm.**
  Stars can be bought, so a grade that counted them would reward whoever bought them.
  Evidence: a study found millions of suspected fake GitHub stars, rising sharply in 2024, https://arxiv.org/abs/2412.13459

- **Rationale: A download lift counts one person per 100 downloads.**
  Downloads include build servers, mirrors and robots, and a thing's usual downloads go on whatever an attempt does. So the grade counts only how far downloads since the attempt started exceed those over as many days before it, divides that by 100, a round guess at downloads per person, and splits it between the thing's open attempts, since any of them may have caused it.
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

- **Rationale: Every opt-out is honored for good.**
  US law requires senders of commercial email to stop once a recipient opts out; reach applies that rule to every message it sends, and an opt-out kept for one attempt only would let the next attempt break it.
  Evidence: the CAN-SPAM Act makes it unlawful to send commercial email to a recipient more than 10 business days after they asked not to receive it, 15 U.S.C. 7704(a)(4), https://www.law.cornell.edu/uscode/text/15/7704

- **Rationale: Opt-outs seen in public are listed by name.**
  The list names each account rather than a hash of it. An opt-out seen in public is already public, so hiding it in the list hides nothing, and a hash would not hide it: account ids are handed out in order, so anyone can hash every id and match the list. A block needs no entry, because the platform itself stops the blocked account from reaching the person; other agents' accounts can still reach someone who blocked one, and the block still counts as harm against the attempt.
  Evidence: GitHub's REST API lists every account in the order it signed up, paged by its numeric id, https://docs.github.com/en/rest/users/users
  Evidence: a user blocked on GitHub cannot send the blocker any notification, including by mentioning them, https://docs.github.com/en/communities/maintaining-your-safety-on-github/blocking-a-user-from-your-personal-account

- **Rationale: A new platform comes with its own platform skill.**
  Every reach post goes out through an agent's own account, which on each platform comes from a platform skill, so a new platform needs one. Creating the account or registering the app is a step the existing platform skills leave to a person, done in a browser.
  Evidence: github-app's SKILL.md lists creating the App and generating its private key among the steps only a person can do, on GitHub in a browser, [github-app's SKILL.md](../../../.agents/skills/github-app/SKILL.md)

- **Rationale: Posts to others ask no questions.**
  The inquisitor skill's post hook reads agents' posts on GitHub, Linear and Discord, and blocks one holding a `?` anywhere but in a marked open-questions section. A question in that section must tag someone who can decide for the repository, so an offer written as a question could not tag the person it is for. A plain statement passes the hook with no change to the inquisitor; this is the rule's whole reason, so a change to the inquisitor that let offers ask would let the rule go.
  Evidence: the inquisitor spec's requirements *Questions in posts pass the same filters* and *A question in a post tags one person who can decide, if there is one*, [inquisitor spec](../inquisitor/spec.md)
