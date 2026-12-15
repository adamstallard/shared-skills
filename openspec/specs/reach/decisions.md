# reach: constraints, rejected alternatives and rationale

## Rationale

- **Rationale: Each new kind of attempt is approved by merging its pull request.**
  An earlier design counted an approver's "yes" in a comment, which needed rules for who wrote the comment, who last edited it, which issue held it, which bot posted it for whom, and when the person who gave it became an approver. spec-check's consistency reads, in which a fresh agent checks the spec against every other spec, found new gaps in those rules round after round. The next design, an approver adding a `reach-approved` label to an issue reach opened to ask each question, removed those rules, but one editable issue was then the proposal, the kind and the decision at once, and each read of it still left a finding about that design open. A merged pull request leaves all of that to GitHub: the approved text is the kind file as merged, it changes only by another merge, and GitHub's rules for who may merge, with any branch protection the repository adds, decide who approves, so reach keeps no approvers of its own. The proposed attempt waits in the pull request's body, since only the kind needs approval. A refused kind may be proposed again, since refusing it for good would need reach to match each new approach against closed pull requests.
  Evidence: the consistency reads that found gaps in counting a yes from comments, recorded in their commits' messages and `Spec-check:` trailers: [4ae1c738](https://github.com/adamstallard/shared-skills/commit/4ae1c7387ddc2f9df3cdc5b49afdab49924d69d8), [b4b108b5](https://github.com/adamstallard/shared-skills/commit/b4b108b5428f5f3e5ce338969ea50cbb5c7beca7), [7b00fea0](https://github.com/adamstallard/shared-skills/commit/7b00fea0a3fa595c6f3b155cf57b42574ecf2cb5), [502d6911](https://github.com/adamstallard/shared-skills/commit/502d691181d21b3ba33979306a99cd59e05a65fd), [13a7a3fe](https://github.com/adamstallard/shared-skills/commit/13a7a3febc8c392a266d052aee04ecf2d0cac140), [7beb44c2](https://github.com/adamstallard/shared-skills/commit/7beb44c27fcdace3ea0975096148592b1c16b046), [aa6f4525](https://github.com/adamstallard/shared-skills/commit/aa6f45256e0c988899d61dadc23d23c71791f7df), [58fa64f3](https://github.com/adamstallard/shared-skills/commit/58fa64f333e5fb6428007c2613df18627e794ab4), [aaa5c9e7](https://github.com/adamstallard/shared-skills/commit/aaa5c9e7bfcf5bbde992a44b940b31f48655d815)
  Evidence: the consistency reads of the label model, whose `Spec-check:` trailers each record a mechanism finding left open: [859d05ce](https://github.com/adamstallard/shared-skills/commit/859d05cebf694fd8ac4ddf277b6e7b3ff0ccf6dc), [867c8147](https://github.com/adamstallard/shared-skills/commit/867c8147c23889aefd8bc1013368dfa11eedc8dd), [93e6fe8f](https://github.com/adamstallard/shared-skills/commit/93e6fe8ffdc65a94f2459ef53683781b66a85984)
  Evidence: GitHub lets a repository require a number of approving reviews before a pull request merges, https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-protected-branches/about-protected-branches

- **Rationale: reach never pushes to the default branch or merges.**
  Pushing a pull request's branch and merging the pull request both need the Contents permission at write, so an agent able to propose a kind could merge it unless reach forbids it.
  Evidence: GitHub's permissions for Apps and fine-grained tokens put both `POST /repos/{owner}/{repo}/git/refs` and `PUT /repos/{owner}/{repo}/pulls/{pull_number}/merge` under Contents at write, https://docs.github.com/en/rest/authentication/permissions-required-for-github-apps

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
  An offer of work sent to someone who never asked for one is unsolicited solicitation, which GitHub's rules forbid, so reach offers ways to help only to those who said they want to help or asked how to. The join issue is linked from the README rather than pinned, since a repository can pin only three issues, and other work may need those three.
  Evidence: GitHub's Acceptable Use Policies forbid relaying unsolicited advertising or solicitation, https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies
  Evidence: GitHub lets a repository pin up to three issues above its issues list, https://docs.github.com/en/issues/tracking-your-work-with-issues/administering-issues/pinning-an-issue-to-your-repository
