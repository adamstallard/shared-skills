## Open Questions

- **Who may write an answer file that counts as an approver's yes?**
  reach counts an answer file that names an approver as `answered_by`,
  as the inquisitor does, and the inquisitor takes the file at its word
  for who answered. In the inquisitor every writer to the repository may
  answer, but reach's approvers are fewer than the repository's writers.
  Anyone with write access to the repository's contents, such as a
  collaborator or a reach agent's App, can push a file that names an
  approver and says yes. The options:
  1. Count an answer file only when the commit that added it carries a
     signature GitHub verifies as the approver's.
  2. Stop counting answer files, so a yes counts only as the approver's
     comment or their relay's post.
  3. Accept that a writer who is not an approver could forge an
     approver's yes, since writers are already trusted with the
     repository's contents.
