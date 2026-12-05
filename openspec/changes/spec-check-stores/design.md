## Open Questions

- **What does an author do when a store's decision record stands against
  their change?** The consistency reader can now find a store's Rejected
  or Constraint entry that turns down the change's approach. spec-check's
  rules (its SKILL.md's *Decision records*, and the proposal rules in
  `openspec/config.yaml`) say to narrow or delete such an entry in the
  pull request that carries the change. But a pull request on the
  referencing repository cannot edit the store's files. Recommended: the
  author narrows the entry in a pull request on the store, and the change
  waits for it to merge, or the author changes the approach.
- **May a public repository's consistency read quote a private store?**
  The reader's findings quote store text, and an author may copy a
  finding into a public spec or comment. Recommended: allow it. OpenSpec
  already shows the store's specs to the agent writing the change, in the
  index its instructions carry, so the read exposes nothing new, and
  spec-check itself posts nothing.
- **Should spec-check also check the Rationale titles in a referenced
  store's decision records?** Shared-skills issue #71 lists this check. It
  would report a store's Rationale entry whose title names none of the
  store's requirements. Only a change on the store can cause or fix such
  an entry, so the error could never be fixed in the referencing pull
  request that hits it. A store that runs spec-check already reports it
  there. Recommended: leave it out.
