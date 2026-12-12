## Open Questions

Each is a choice the specs make that the owner may overturn. The
recommendation is the choice the specs make now.

1. **What counts as evidence of uptake.** The specs take public counts
   anyone can recheck, and links to public posts saying someone used the
   thing, each dated, so stale pieces get read again after 30 days. A
   post counts for an attempt only when it replies to the attempt's post
   or holds a link tagged for the attempt. Alternative: count only people
   who confirmed their use to the agent directly, such as by answering the
   agent's question. Recommend the
   specs' choice.
2. **Where attempts are tracked.** The specs use one GitHub issue per
   attempt and a ranked summary issue rebuilt on each run. Alternative: a
   tracked file in the repository. Recommend issues: a body is easy to
   rebuild and to read, and a file would add a commit on every run.
3. **One change or two.** This change specifies both skills, because
   enfold feeds reach: the people enfold brings in are the ones who
   spread reach's attempts. Alternative: reach first, enfold in a later change.
   Recommend one change.
4. **How much harm weighs.** The grade is the people reached minus the
   harm events, so one block cancels one person reached. Alternatives:
   harm counts double, or more, against uptake; or one report closes an
   attempt. Recommend one for one, to start: a heavier weight would close
   attempts on a single bad day.
5. **How runs are shared.** New attempts share one fifth of runs, and the
   rest go by grade. An attempt stays new until it has had 3 runs
   and is 30 days old, and closes then if its grade is 0. Alternatives: a tenth for new
   attempts, the share the bandit literature calls typical; or a longer
   trial. Recommend a fifth, 3 runs and 30 days, to start.
6. **When a referral sticks.** The specs count a referral once the
   referred person's statement of use is dated at least 30 days after the
   referral. Alternatives: any statement of use at all; or 90 days.
   Recommend 30 days.
7. **Where opt-outs are kept.** Every reach agent must see every opt-out,
   so the specs keep them as comments on one public issue, each holding
   only a hash of the platform and account. Anyone who guesses an account
   can still check whether it opted out. Alternative: a private
   repository every reach agent's account can read, holding the accounts
   in plain text. Recommend the public hashes: a private repository needs
   every new agent's person added to it.
8. **Where enfold keeps what it learns about a person.** The specs keep a
   public issue per enfolded person or agent, holding only what they showed
   in public, deleted on request. Deleting it leaves their contributions
   listed in the attempts' issues: each is a link to work they published
   themselves. Alternatives: a section in each attempt's issue; or a
   private file on the agent's machine. Recommend the public issue, so the
   person can see everything kept about them.
9. **Who consents for an agent.** The specs treat an agent's own public
   reply as its yes, like a person's. Alternative: ask the agent's
   operator too. Recommend the specs' choice.
10. **How outreach passes the inquisitor's post hook.** The inquisitor
    skill's post hook reads GitHub, Linear and Discord posts. It blocks an
    agent's post that holds a `?` outside the blocks it keeps for
    questions to the repository's people, and a question in those blocks
    must tag someone with write access, not the person the offer is for.
    So an offer such as "Want to write a completion script?" there would
    be blocked, or would tag the wrong person. The specs say nothing on
    this. Options: write offers with no questions ("Reply here if one
    suits you"); put a `(not a question)` line under each offer, which the
    hook already accepts; or have the inquisitor spec exempt reach's
    posts. Recommend offers with no questions, which needs no change to
    the inquisitor.
11. **How long a claim lasts.** A claim lapses 6 hours after its comment
    unless released first. Alternatives: 1 hour, renewed by a new comment;
    or 24 hours. Recommend 6 hours, long enough for one run.
12. **A TLA+ model for claims.** Several agents claim, write and release
    attempts, and a claim can lapse while its holder is still writing. A
    model would show whether "check the claim before each write" keeps two
    agents from writing one attempt at once. Task 0.1 writes it. If it
    finds a sequence of steps where two agents write at once, the claim rule changes, for
    example to stop writing an hour before the claim lapses. Recommend
    writing it before implementation.
13. **Who approves a new kind.** Approved kinds serve every agent, so the
    specs ask through the inquisitor skill, which asks someone with write
    access to reach's repository. Alternative: each agent's own person
    approves kinds for that agent only. Recommend the specs' choice, since
    one reviewed list keeps every agent to the same standard.
