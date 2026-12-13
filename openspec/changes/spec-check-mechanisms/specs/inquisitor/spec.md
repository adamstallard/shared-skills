## MODIFIED Requirements

### Requirement: A question round ends at a hand-back or at the end of the agent's turn

A **question round**, which a question that blocks no step waits out,
SHALL end at a hand-back to a person: a pull request opened or marked
ready, or another call listed by spec-check's requirement *A hand-back is
a call that puts a pull request before a reviewer*, or telling a person
the work is ready. With a person in the session, the round SHALL also
end at every end of the agent's turn, even on work with a pull request
and nothing handed back; with no person in the session, it SHALL end
when the agent's run ends. A
subagent's turn or run ends no round.

#### Scenario: Opening a pull request for review ends the round

- **WHEN** an agent holding two questions that blocked no step opens a
  pull request that is not a draft
- **THEN** that ends the round, and the agent asks both questions then

#### Scenario: A push ends no round

- **WHEN** an agent pushes a commit to a pull request that is still a
  draft, requests no review, and goes on working without ending its turn
- **THEN** the round goes on, and the agent asks none of the questions it
  holds

#### Scenario: Ending its turn ends the round on work with a pull request

- **WHEN** an agent working on a draft pull request, with a person in the
  session, holds a question that blocked no step and is about to end its
  turn
- **THEN** that ends the round, and it asks the question through the
  picker, the host's interactive question prompt, before its final
  reply, though it handed nothing back

#### Scenario: A headless run's end ends its round

- **WHEN** an agent running with no person in the session holds a
  question that blocked no step, and its run ends
- **THEN** that ends the round, and the question goes into a post or
  nowhere, as *A session with no person in it asks in a post or nowhere*
  decides

#### Scenario: A subagent's result ends no round

- **WHEN** a subagent ends its run and hands its result to the agent that
  started it
- **THEN** that ends no round, since no person receives the result
