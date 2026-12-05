## Open Questions

- **Which model, if any, reads evidence outside a consistency read?** The
  weekly job, as specified, runs no model: it checks links and cited code,
  and no claim is read until a change touches the record's capability and
  that change's consistency read reads the record. Two other choices would have a model read
  every claim each week, at a token cost nobody has measured:
  - a model call paid for with the repository's own API key, offering the
    model no tools, so text in a fetched page cannot make it act;
  - an Igor, an AI teammate from adamstallard/igor, which would spend its
    own usage instead of the repository's key.

  This is a question for the repository's owner.
