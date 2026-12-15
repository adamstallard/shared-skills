# spec-check: person findings go through the inquisitor's filters

## Why

spec-check's consistency read says who decides each finding: the author
or a person. spec-check sent every finding for a person, and every
decision to keep a mechanism (requirements whose shared cause keeps
drawing findings), straight to a person. That skipped the inquisitor
skill's filters, which stop a question that an earlier answer, evidence
or a cheap choice already settles.

## What Changes

- A finding for a person goes through the inquisitor's filters first. A
  mechanism is kept only on evidence, which the agent records without
  asking; a person is asked only before a merge with a mechanism still
  open.
