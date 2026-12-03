## Open Questions

### Answer-service cases not yet decided

The answer service's spec leaves each of these to the owner.

- What happens to a Linear question whose issue moves to another team? The
  poll of its old team no longer reads it, but the question stays in the
  queue under the old team and the old issue name, even when the person is
  not a member of the new team. Moving an issue changes its update time, so
  if the new team is subscribed too, its poll finds the question again as a
  new one. The question could move to the new team, close
  with a notice, or stay.
