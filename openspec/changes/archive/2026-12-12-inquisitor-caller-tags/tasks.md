## 1. Inquisitor

- [x] 1.1 `--person <login>`, repeatable, on the `tag` command, in
      `inquisitor.py` and `tagging.py`: its refusals (no requiring skill,
      a malformed login, an unreadable login for a plain post), and no tag
      line for the post's own login. A `TagResult` in `contracts.py` that carries
      several tag lines (inquisitor spec: *A skill that requires a
      question may name whom it tags*, *The post's own login is asked,
      not tagged*, *A plain post never tags a login that may be its
      own*)
- [x] 1.2 The inquisitor's SKILL.md, its *Tag* step: tag the people a requiring skill names,
      on GitHub through `--person`, on Discord or Linear by their accounts
      there (inquisitor spec: *Each person a requiring skill names gets a
      tag line*, *A Discord question tags each person its requiring skill
      names*)
- [x] 1.3 Tests for each scenario, tagged with `@scenario`, including the
      answer-service scenario *An item with two tag lines reaches both
      people*
