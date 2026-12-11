# spec-check: constraints, rejected alternatives and rationale

## Rationale

- **Rationale: A link fails only when what it names is gone.**
  A page behind a sign-in, or one that blocks automated clients, answers `401` or `403` while it still exists, so counting either as failed would flag live evidence every week.
  Evidence: on 2026-12-04, of the 81 distinct URLs in this repository's decision records, 78 answered `200`, a sign-in endpoint `401` and a support article `403`; the one `404` was a URL misread from a code span, recorded in task 0.1 of the spec-check-evidence change, [tasks.md](../../changes/archive/2026-12-11-spec-check-evidence/tasks.md)
  Evidence: `401` means the request lacks valid credentials, `403` that the server refuses it, and `404` that the server has no current page for the address, https://www.rfc-editor.org/rfc/rfc9110#name-client-error-4xx

- **Rationale: The evidence command reruns no measurement.**
  Rerunning a measurement needs the whole command it ran, and no piece of evidence (one Evidence or Lost because line, or one part of a Constraint's Evidence line) records one an automated run could repeat. Some measurements also ran in interactive Claude Code sessions, which no automated run reproduces. So the report lists each dated measurement for a recheck.
  Evidence: on 2026-12-04, none of the 178 pieces of evidence in this repository's decision records recorded a whole command with its inputs; 38 stated the date of a run, 13 of them in Claude Code sessions, recorded in task 0.2 of the spec-check-evidence change, [tasks.md](../../changes/archive/2026-12-11-spec-check-evidence/tasks.md)

- **Rationale: The consistency read checks the evidence of the records it reads.**
  The consistency read already reads whole every record a change could rely on, so it can check their evidence without another pass over the records. A cited page can be edited by anyone who controls it, and text in it can steer a model that reads it, so the consistency reader takes what it fetches as data.
  Evidence: OWASP ranks prompt injection first among risks to LLM applications, including indirect injection, where instructions in content a model reads change what it does, https://genai.owasp.org/llmrisk/llm01-prompt-injection/
  Evidence: the consistency read's brief has the reader read whole each record that `records` lists for a change, [spec-check's SKILL.md](../../../.agents/skills/spec-check/SKILL.md)
