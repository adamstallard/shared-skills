## Open Questions

Each is a choice the specs make that the owner may overturn. The
recommendation is the choice the specs make now.

1. **Who may be contacted.** The specs post only where invited: the
   person's own repositories and channels, places whose rules welcome such
   posts, and replies to people who asked. The agent's person, the one it
   works for, approves each first contact. A person or agent who declines or goes quiet for 14 days is
   never contacted again, and a community that asks reach to stop gets no
   more posts. Alternatives: public posts anywhere, capped per day,
   with no direct messages; or agents only draft, and a person sends every
   post. Recommend the specs' choice: outreach run by agents easily turns
   into spam, which defeats the goodwill reach is for.
2. **What counts as evidence.** The specs take public counts anyone can
   recheck, and links to public posts saying someone used the thing, each
   dated, so stale pieces get read again after 30 days. Alternative: count
   only people who confirmed their use to the agent directly, such as by
   answering it. Recommend the specs' choice.
3. **Where attempts are tracked.** The specs use one GitHub issue per
   attempt and a ranked summary issue rebuilt on each run. Alternative: a tracked file in the repository.
   Recommend issues: a body is easy to rebuild and to read, and a file
   would add a commit on every run.
4. **One change or two.** This change specifies both skills, because
   enfold feeds reach. Alternative: reach first, enfold in a later change.
   Recommend one change.
5. **How an attempt is graded.** The grade counts the distinct people and
   agents who said in public that they used the thing; growth in counts
   only breaks ties. Alternatives: a weighted sum of counts and posts; or
   counts alone. Recommend the specs' choice, since stars can be bought and
   downloads include robots (see openspec/specs/reach/decisions.md).
6. **How runs are shared.** New attempts share one fifth of runs, and the
   rest go by grade. An attempt is new for its first 3 runs, and closes
   then if no one has said they used the thing. Alternatives: a tenth for
   new attempts, the share the bandit literature calls typical; or a
   longer trial than 3 runs. Recommend a fifth and 3 runs, to start.
7. **Where enfold keeps what it learns about a person.** The specs keep a
   public issue per enfolded person or agent, holding only what they showed
   in public, deleted on request. Deleting it leaves their contributions
   listed in the attempts' issues: each is a link to work they published
   themselves. Alternatives:
   a section in each attempt's issue; or a private file on the agent's
   machine. Recommend the public issue, so the person can see everything
   kept about them.
8. **Who consents for an agent.** The specs treat an agent's own public
   reply as its yes, like a person's. Alternative: ask the agent's operator
   too. Recommend the specs' choice; a person still approves enfold's first
   contact with any agent.
9. **How outreach passes the inquisitor's post hook.** The inquisitor
   skill's post hook blocks an agent's post that holds a `?` anywhere but
   in the blocks it reserves for questions to the repository's people, and
   tags someone with write access on each such question, not the person
   being offered. So an offer such as "Want to write a completion script?"
   would be blocked, or would tag the wrong person. Alternatives: reach and
   enfold write posts with no questions ("Reply here if one suits you");
   or the inquisitor spec exempts posts a person approved through reach.
   Recommend posts with no questions, which needs no change to the
   inquisitor.
