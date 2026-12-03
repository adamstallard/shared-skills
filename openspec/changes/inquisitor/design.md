## Open Questions

Each is about *A question whose Linear issue moved to another team leaves the
queue* in the answer-service spec.

- **When the new team is subscribed, should a question answered or handled
  before the move show again?** As the code stands it does: a relay post names its question by
  a URL with the issue's old identifier, so it does not match the question
  under the new one. An automatic reply can then be posted again, and a log
  file naming the old URL stays open when the new question is answered.
- **What happens when an issue moves away and back?** If Linear gives it its
  old identifier again, which is not measured, its closed questions are not
  shown again.
- **Should the notice show the text of a pending answer a poll drops?** It
  names only the issue. A post that drops a pending answer shows its text.
