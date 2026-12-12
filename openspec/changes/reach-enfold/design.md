## Open Questions

Each is a choice the specs make that the owner may overturn. The
recommendation is the choice the specs make now.

7. **Where opt-outs are kept.** Every reach agent must see every opt-out,
   so the specs keep them as comments on one public issue, each holding
   only a hash of the platform and account. Anyone who guesses an account
   can still check whether it opted out. Alternative: a private
   repository every reach agent's account can read, holding the accounts
   in plain text. Recommend the public hashes: a private repository needs
   every new agent's person added to it.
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
