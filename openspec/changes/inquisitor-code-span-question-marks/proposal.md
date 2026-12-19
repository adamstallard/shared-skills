# Inquisitor: no question mark inside a code span

## Why

The post hook counts a `?` inside an inline code span, such as
`` `a?b` ``, as a question mark. Every such mark must lie in an
open-questions item or in text a `(not a question)` line covers, so a
post that only quotes code holding one is blocked until the agent
rewords it.

## What Changes

- A `?` inside a code span counts as no question mark. The post hook
  needs no place for it, and it ends no sentence, so the answer service
  finds no question in it either.
