## 0. Before building

- [ ] 0.1 A TLA+ model of claims, beside the reach spec, with TLC run in
      CI: each invariant names the requirement it proves (reach spec: *An
      agent claims an attempt before working it*; enfold spec: *An agent
      claims a record before writing to it*)

## 1. reach

- [ ] 1.1 `.agents/skills/reach/`: SKILL.md and a script that opens and
      updates attempt issues, asks for approval of new kinds, checks
      evidence, records harm and referrals, grades, shares runs and
      rebuilds the summary issue (reach spec)
- [ ] 1.2 The posting checks: linked platform rules, the agent and reward
      disclosure, no unsolicited direct messages, and the `reach-opt-outs` issue
      (reach spec)
- [ ] 1.3 Tests for each reach scenario, tagged with `@scenario`

## 2. enfold

- [ ] 2.1 `.agents/skills/enfold/`: SKILL.md and a script that keeps
      enfold records, makes offers, gives platform setup instructions and
      records contributions (enfold spec)
- [ ] 2.2 Tests for each enfold scenario, tagged with `@scenario`
