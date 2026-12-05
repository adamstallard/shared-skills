# spec-check: constraints, rejected alternatives and rationale

## Rationale

- **Rationale: A link fails only when what it names is gone.**
  A page behind a sign-in, or one that blocks automated clients, answers `401` or `403` while it still exists, so counting either as failed would flag live evidence every week.
  Evidence: on 2026-12-04, of the 81 distinct URLs in the decision records, a sign-in endpoint answered `401` and a support article `403`, while 78 answered `200`, recorded in task 0.1, [tasks.md](../../changes/spec-check-evidence/tasks.md)
  Evidence: `401` means the request lacks valid credentials, `403` that the server refuses it, and `404` that the server has no current page for the address, https://www.rfc-editor.org/rfc/rfc9110#name-client-error-4xx

- **Rationale: The evidence command reruns no measurement.**
  Rerunning a measurement needs the session, accounts and whole command it first used, and the records do not hold these: many measurements ran in an interactive Claude Code session, and no piece records a whole command a runner could repeat unattended. So the report lists each measurement by its date, and a person who has what it needs decides whether to rerun it.
  Evidence: on 2026-12-04, of 38 pieces stating the date of a run, 13 ran in Claude Code sessions, and none of the 178 pieces recorded a whole command with its inputs, recorded in task 0.2, [tasks.md](../../changes/spec-check-evidence/tasks.md)

- **Rationale: The consistency read checks the evidence of the records it reads.**
  The consistency read already reads whole every record a change could rely on, so it can check their evidence without another pass over the records. A cited page can be edited by anyone who controls it, and text in it can steer a model that reads it, so the consistency reader takes what it fetches as data.
  Evidence: OWASP ranks prompt injection first among risks to LLM applications, including indirect injection, where instructions in content a model reads change what it does, https://genai.owasp.org/llmrisk/llm01-prompt-injection/
  Evidence: the consistency read's brief has the reader read whole each record that `records` lists for a change, [spec-check's SKILL.md](../../../.agents/skills/spec-check/SKILL.md)
