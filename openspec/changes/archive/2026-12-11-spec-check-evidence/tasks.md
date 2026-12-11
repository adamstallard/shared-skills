## 0. Measurements

- [x] 0.1 Fetched each of the 81 distinct URLs in the decision records on
      spec/inquisitor, the branch this change builds on, at 0f6a930, with
      a plain Python client, on 2026-12-04. 78 answered `200`. `https://mcp.linear.app/mcp`, which
      takes a sign-in, answered `401`. A Discord support article answered
      `403`. The one `404` was `https://api.linear.app/graphql` with a
      trailing backtick: the regular expression this measurement used to
      find URLs took it from a code span (spec-check spec: *A link fails only when what it names is gone*)
- [x] 0.2 Read the 178 pieces of evidence in the same records, on
      2026-12-04. 38 state the date of a run as "on <date>" or "measured
      <date>", and 13 of those runs were inside Claude Code sessions. None
      of the 178 pieces records a whole command, with its inputs, that a
      runner could repeat unattended (spec-check spec: *The evidence command reruns no measurement*)

## 1. The evidence command

- [x] 1.1 `evidence` with `--capability` and `--entry`, its report and
      exit code (spec-check spec: *The evidence command reports what held,
      what failed and what it did not check*)
- [x] 1.2 Checking links, and `--ref` (spec-check spec: *A link fails
      only when what it names is gone*)
- [x] 1.3 Comparing code cited at a commit (spec-check spec: *Code cited at
      a commit needs a read once it has changed*)
- [x] 1.4 Listing dated pieces for a recheck (spec-check spec: *The evidence
      command reruns no measurement*)
- [x] 1.5 `--publish`, the evidence issue, and the comment naming newly
      listed pieces (spec-check spec: *The evidence command publishes its
      report to one issue*; *A publish fails when it cannot write the issue
      or covers part of the records*)

## 2. Workflow and consistency read

- [x] 2.1 The weekly job in the workflow template `ci/spec-check.yml`,
      from which `setup-ci` writes a repository's workflow, with
      `issues: write`
      (spec-check spec: *spec-check's workflow publishes the evidence report
      weekly*)
- [x] 2.2 consistency-read.md: run `evidence` for each decision record
      the read is given; open the links of each piece needing a read and
      each holding piece; and report as worth rechecking each dated piece
      whose cited page or code, or a tool its measurement ran, has changed
      since its date (spec-check spec: *The consistency read checks the
      evidence of the records it reads*; *The consistency read flags dated
      evidence worth rechecking*)
- [x] 2.3 spec-check's SKILL.md and README: the `evidence` command, the
      evidence issue and the weekly job

## 3. Tests

- [x] 3.1 Each test names the scenario it checks with an
      `@scenario spec-check: <Scenario name>` tag (spec-trace skill)

## 4. Archive

- [x] 4.1 Archive with `openspec archive`, which writes the requirements
      into openspec/specs/spec-check/spec.md. Point the Evidence links in
      openspec/specs/spec-check/decisions.md that lead to this file at its
      path under openspec/changes/archive/
