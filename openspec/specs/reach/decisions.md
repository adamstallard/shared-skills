# reach: constraints, rejected alternatives and rationale

## Rationale

- **Rationale: reach posts only where it is invited.**
  An agent that posts about a project wherever its audience gathers is sending unsolicited promotion by automated means, which GitHub's rules forbid on GitHub and which turns the goodwill reach is for into spam.
  Evidence: GitHub's Acceptable Use Policies forbid automated excessive bulk activity such as spamming, bulk distribution of promotions, and relaying unsolicited advertising or solicitation, https://docs.github.com/en/site-policy/acceptable-use-policies/github-acceptable-use-policies

- **Rationale: Evidence is public and dated.**
  A grade must be one anyone can recheck. GitHub's repository traffic counts, the obvious private source, can be read only by people with write access, and only for the last 14 days, so no outsider can recheck them and they vanish within weeks.
  Evidence: GitHub's traffic endpoints return clones and views for the last 14 days, for repositories the caller has write access to, https://docs.github.com/en/rest/metrics/traffic

- **Rationale: An attempt's grade counts the people who said they used the thing.**
  Public counts are cheap to inflate and do not count people, so a grade built on them would reward the wrong attempts; the grade counts people instead, and counts only break ties.
  Evidence: npm download counts include build servers, mirrors and robots, and are not the number of users, https://blog.npmjs.org/post/92574016600/numeric-precision-matters-how-npm-download-counts-work
  Evidence: a study found millions of suspected fake GitHub stars, rising sharply in 2024, https://arxiv.org/abs/2412.13459

- **Rationale: Runs are shared by grade, and new attempts keep a fifth.**
  Giving every run to the best attempt so far never learns whether an untried attempt would do better, the exploration–exploitation tradeoff of the multi-armed bandit problem. The epsilon-greedy strategy answers it by keeping a fixed share of trials for exploring; reach keeps its fixed share for new attempts, the ones it knows least about.
  Evidence: the epsilon-greedy strategy picks the best option for a proportion 1−ε of trials and a random one for the rest, https://en.wikipedia.org/wiki/Multi-armed_bandit
