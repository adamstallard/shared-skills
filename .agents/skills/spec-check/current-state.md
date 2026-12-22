# Current-state passes

When docs, or a pull request's title, may still describe an earlier state,
a hook prints `current-state pass due for: ...`, naming what to rewrite.
Rewrite each to the state as it now is without asking first. If a rewrite
would drop a decision or finding the text states, not just a plan or a
status, ask a person before dropping it; that is the only question to ask.

- **The implementation lands on a spec branch:** the commit hook prints it
  when a commit adds a file under a `src/` directory while the branch adds
  or edits an open change (on the base branch itself, every open change
  counts). In the same turn as you push that commit, update the pull
  request's title wherever it says "specification only", or uses "will"
  for something now built. This pass covers only the title; the docs get
  theirs when the pull request is handed back (below).
- **A change is archived:** the commit hook prints it for a commit that
  moves a change under `openspec/changes/archive/`. If the change's
  design.md holds anything but open questions, move each part that has
  evidence into the record of each capability that part concerns, under
  the rules in [SKILL.md](SKILL.md#decision-records)'s *Decision records*:
  reasoning about one requirement as a Rationale entry, a rule the code
  must keep that no test can check as a Constraint entry, and an
  alternative turned down that no test would catch if it came back as a
  Rejected entry.
  - A principle behind several requirements is a Constraint, since each
    requirement's test checks only that requirement, never the principle:
    one entry, not a Rationale under each requirement. A principle with no
    evidence of its own is not an entry. Where it explains a requirement
    that guards against what the principle rules out, add it as reasoning
    to that requirement's Rationale entry, beside the entry's Evidence;
    otherwise it stays in the archived design.md.
  - A limit or trade-off the design accepts is a Rejected entry for the fix
    not taken (for example "Rejected: preventing duplicate asks across
    machines", with "Instead: duplicates are accepted").

  Everything else stays in the archived design.md, including anything too
  slight for a later reader to act on. Then run `prose check` on each file
  you changed, and run `prose compact` on any it reports as due.
- **A pull request is handed back for review:** prose's hook prints it
  after the agent's hand-back, and the GitHub workflow as a notice when a
  hand-back leaves no change unread. Fix each doc the pull request changes,
  and its title, wherever it still describes work as unfinished or to come.
