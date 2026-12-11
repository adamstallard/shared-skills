"""The JSON commands between the answer mod and the answer service's Python
core.

The mod (TypeScript) runs the UI, the timers and its tools, checks the
answer marker (`INQUISITOR_ANSWER`, which the `answer` launcher sets), and
strips other plugins' tools from the session. The core polls the
surfaces, keeps the state, and writes and pushes the records, reusing the
hash and file-format code of scripts/inquisitor.py. The mod runs
`python3 -I <skill>/scripts/inquisitor.py service` once per command: it
writes the command's Request to that process's standard input and reads its
Response from the process's standard output. The
core keeps no process between commands: everything it keeps is in the state
folder, which state.py describes.

answer-mod/hooks/core-protocol.ts mirrors these types; fixtures/service/
holds one example of each request and response, which both sides' tests
read. Change this file, core-protocol.ts and those fixtures together.

An Igor is an agent that igor, separate software, runs; an Igor's run is
its work on one issue or pull request.
Terms such as filter, miss, category, place, relay and the inquisitor's
first and second calls are defined in the inquisitor and answer-service
specs, under openspec/specs/.

Standard library only: the skill installs no packages.
"""

from typing import Literal, NotRequired, TypedDict

Surface = Literal["github", "linear", "discord"]
Filter = Literal[1, 2, 3, 4]


# -- shared shapes ---------------------------------------------------------------

class LockInfo(TypedDict):
    """The state folder's `lock`: the holding session's id, name and start
    (ISO 8601, UTC), and its last refresh."""

    session_id: str
    session_name: str
    started: str
    refreshed: str


class Notice(TypedDict):
    """Something the mod shows: a failed check, a channel turned off, the
    rate-limit wait, discord-bot's warnings, why no miss was logged. kind
    is a closed list the mod renders; text is shown as is."""

    kind: Literal["check-failed", "channel-off", "rate-limit", "relay-warning", "kept-dropped",
                  "no-miss", "push-failed", "login", "lock-lost"]
    text: str


class Reply(TypedDict):
    """A message in a question's thread after it."""

    author: str
    text: str
    at: str
    url: str


class RecordedAnswer(TypedDict):
    """Filter 1's recorded answer shown beside a question: where it is
    recorded, and the hit's quote. unreadable: set when the core did not
    post the answer by itself for one reason: it could not read this
    repository's visibility, so it treated the repository as private."""

    recorded_in: str
    quote: str
    unreadable: NotRequired[str]


class Suggestion(TypedDict):
    """The suggestion the model makes when it judges an agent's question
    by filters 2 to 4 (answer-service spec: *Filters 2 to 4 only suggest a
    verdict on other questions*). filter is the filter the model judged the
    question fails; why is the model's reason, in its words. The mod shows
    both."""

    filter: Literal[2, 3, 4]
    why: str


class Option(TypedDict):
    """One answer a question offers. label is the answer's text as shown;
    effect is what choosing it would change, "" for an option given as a
    label only."""

    label: str
    effect: str


class Revision(TypedDict):
    """A question as rephrased after a discussion and accepted by the
    person. text is the rephrased question; summary, the discussion in one
    sentence; options, for a question with options, its options as
    rephrased. An answer's post carries text and summary on its
    `Rephrased question: ` and `Discussion: ` lines."""

    text: str
    summary: str
    options: NotRequired[list[Option]]


class KeptView(TypedDict):
    text: str
    why: str


class QuestionView(TypedDict):
    """A question as the mod shows it. id is the core's own key for it,
    stable across polls. asker: "person" (also when a bot relayed
    the person's question), "agent", "item" (a question an
    Igor's handback lists) or
    "questions-branch". text is null only for a question with a category
    (has_category: a secret, personal or vulnerability question), whose
    text the core keeps only as a hash and so cannot show.
    item: its number in its message's open-questions section.
    concerns: the repository or organization it concerns. related: an
    earlier decision it names. recorded: an earlier answer found by
    filter 1, which searches for one. replies: its thread's messages
    after the question's message.
    new: found by the poll that returned it. state: absent or "open" for
    an open question; "set-aside": the person set it aside for later, and
    the mod lists it after the open ones. "pending": the person confirmed
    an answer that is not yet posted in its thread. suggested: the model's
    Suggestion of a filter 2 to 4 verdict, never on a person's question.
    relay: the bot account that posts the person's answers on the
    question's surface, such as `answers[bot]`; absent for a
    questions-branch question, since nothing is posted for one. revision:
    the rephrasing carried by the answer the person confirmed for this
    question, whether posted or kept pending. place_fixed: the
    person cannot change where the answer is recorded. It is true for a
    question a questions-branch file holds and for a review request or an
    assignment shown as a question, and false for every other. kept: the person's kept answer, and why it is not posted;
    present for every pending question, and for one back in the queue with
    its kept answer."""

    id: str
    surface: Surface
    asker: Literal["person", "agent", "item", "questions-branch"]
    asked_by: str
    asked_at: str
    url: str
    text: str | None
    item: NotRequired[int]
    concerns: NotRequired[str]
    related: NotRequired[str]
    recorded: NotRequired[RecordedAnswer]
    replies: list[Reply]
    has_category: bool
    new: bool
    state: NotRequired[Literal["open", "set-aside", "pending"]]
    suggested: NotRequired[Suggestion]
    relay: NotRequired[str]
    revision: NotRequired[Revision]
    place_fixed: NotRequired[bool]
    kept: NotRequired[KeptView]


class PendingView(TypedDict):
    """An answer the person gave that is not yet posted in its thread, and
    why."""

    question: str
    text: str
    why: str


class JudgeRequest(TypedDict):
    """A message the code puts before the model for record_verdict. turn 1
    asks for question, category, and place or place_sure when the message
    needs them; turn 2 for filter and hit, with search's hits. places: the
    places turn 1 may give (each subscribed and lore repository). defaults:
    those of places the channel's `repos` names."""

    message: str
    turn: Literal[1, 2]
    text: str
    needs_place: bool
    needs_place_sure: bool
    places: list[str]
    defaults: list[str]
    hits: NotRequired[list[dict[str, object]]]
    person_question: bool


class VerdictFields(TypedDict, total=False):
    """record_verdict's fields, a closed list (answer-service spec:
    *record_verdict's fields are a closed list*). Values arrive as the
    model sent them; the core refuses one outside its set."""

    question: str
    category: str
    filter: str
    hit: int
    place: str
    place_sure: str


class PreviewRecord(TypedDict):
    """Where an answer will be recorded. place and visibility: the
    repository whose questions branch holds the record, and its visibility.
    more_visible_than: present when the record is more visible than the
    question's thread or source files, naming the thread's URL or the
    files' paths. unreadable_sources: the thread's or source files'
    repositories whose visibility could not be read, and so counted as
    private; present only with more_visible_than, and only when the
    visibilities that were read would not have raised that warning by
    themselves."""

    place: str | None
    visibility: Literal["private", "internal", "public"] | None
    more_visible_than: NotRequired[str]
    unreadable_sources: NotRequired[list[str]]
    not_recorded: NotRequired[str]


# -- requests ----------------------------------------------------------------------

class OpenRequest(TypedDict):
    command: Literal["open"]
    session_id: str
    session_name: str
    takeover: bool


class SessionRequest(TypedDict):
    """refresh, close, poll, pending.list and setup.status take only the
    session's id, which the core checks against the lock first."""

    command: Literal["refresh", "close", "poll", "pending.list", "setup.status"]
    session_id: str


class SetupSaveRequest(TypedDict):
    """Save setup's answers. config is inquisitor.json's answer_service
    section; login, the person's GitHub login, goes to inquisitor.json's
    top-level `login`. When the linear object's `user` is an email, the save
    replaces it with the id of the Linear workspace user who has that email;
    when no user has it or the lookup fails, a saved user id stays and the
    response's `unsaved` says why."""

    command: Literal["setup.save"]
    session_id: str
    login: NotRequired[str]
    config: dict[str, object]


class SetupGuessRequest(TypedDict):
    """Guess a channel's repositories. config is the answer_service section
    on screen, saved or not; config's linear object's `user` is a Linear user
    id or an email."""

    command: Literal["setup.guess-repos"]
    session_id: str
    surface: Literal["linear", "discord"]
    channel: str
    config: dict[str, object]


class SetupCreateLoreRequest(TypedDict):
    command: Literal["setup.create-lore"]
    session_id: str
    repository: str
    path: str
    serves: list[str]


class VerdictRequest(TypedDict):
    """A record_verdict call. agent_id: the call's agentId, if any; the
    core refuses a call that carries one, since only the main conversation
    may judge."""

    command: Literal["judge.verdict"]
    session_id: str
    message: str
    turn: Literal[1, 2]
    fields: VerdictFields
    agent_id: NotRequired[str]


class TurnEndRequest(TypedDict):
    """The mod sends this request when the model's reply in a judging turn
    ends; the core then acts on the turn's accepted record_verdict fields
    (records the verdict, searches, posts). It refuses a turn-end naming
    no message awaiting that turn, such as one for a turn already ended,
    so no turn is acted on twice. The mod sends no turn-end for a prompt that never
    started a turn; the core keeps listing that JudgeRequest in each
    poll."""

    command: Literal["judge.turn-end"]
    session_id: str
    message: str
    turn: Literal[1, 2]


class DiscussionRequest(TypedDict):
    """Append to a question's discussion record (nothing for a question with
    a category)."""

    command: Literal["discussion.append"]
    session_id: str
    question: str
    role: Literal["person", "model"]
    text: str


class SetAsideRequest(TypedDict):
    """The mod sends this request when the person sets a question aside for
    later. The core keeps the question set aside in its state folder,
    which state.py writes, and each later poll's QuestionView gives it the
    state "set-aside", until a post request answering or declining it is
    sent, whether the post goes out or is kept pending. Nothing else, a
    reopen included, ends the set-aside."""

    command: Literal["set-aside"]
    session_id: str
    question: str


class PendingDropRequest(TypedDict):
    """The person drops a pending answer from its question view. The core
    posts nothing, closes the question in this answer service for good,
    and pushes a handled file for each of the question's questions-branch
    files that no answer file names."""

    command: Literal["pending.drop"]
    session_id: str
    question: str


class ContextRequest(TypedDict):
    """The quoted-data context for a discussion message."""

    command: Literal["context"]
    session_id: str
    question: str


class ScreenRequest(TypedDict):
    command: Literal["screen.set"]
    session_id: str
    question: str | None


class PreviewRequest(TypedDict):
    """Build the exact post and the questions-branch record before anything
    goes out. action is one of five:
    - "answer": a `User says: ` post;
    - "ask": a `User asks: ` post;
    - "decline": the person declines to answer (answer-service spec, *The
      person can decline to answer*). Reason 1 means they won't answer.
      Reason 2 means the inquisitor's filters should have stopped the
      question, and filter names the filter that should have;
    - "agree": the person agrees with the recorded answer shown beside
      the question;
    - "edit": a relay post's new text.
    text: the answer, the question asked back or the edited post's text,
    for "answer", "ask" and "edit". place: the person's pick of a place
    other than the one the question concerns, for the question's record.
    recorded_in: for a reason 2 decline by filter 1, the URL of the record
    that the decline's post links to. note: the person's note for the miss a reason 2 decline logs.
    unasked: with reason 2 and filter 3 on an agent's question, filter 3's
    "the agent shouldn't have asked": the core posts nothing and logs a
    filter 3 miss against the asking agent; it refuses unasked with any
    other reason or filter. revision: the rephrasing the person accepted,
    with action "answer" only; the core refuses it with any other action.
    The post carries its `Rephrased question: ` and `Discussion: ` lines.
    The core keeps the revision, with the answer, only once a post request
    names this preview, whether the post goes out then or is kept pending.
    The rephrasing reaches the core no other way."""

    command: Literal["preview"]
    session_id: str
    question: str
    action: Literal["answer", "ask", "decline", "agree", "edit"]
    text: NotRequired[str]
    place: NotRequired[str]
    reason: NotRequired[Literal[1, 2]]
    filter: NotRequired[Filter]
    recorded_in: NotRequired[str]
    note: NotRequired[str]
    unasked: NotRequired[bool]
    revision: NotRequired[Revision]


class PostRequest(TypedDict):
    """Send what a preview showed, unchanged: preview is PreviewResponse's
    id."""

    command: Literal["post"]
    session_id: str
    preview: str


class ReopenRequest(TypedDict):
    command: Literal["reopen"]
    session_id: str
    question: str


Request = (OpenRequest | SessionRequest | SetupSaveRequest | SetupGuessRequest
           | SetupCreateLoreRequest | VerdictRequest | TurnEndRequest | DiscussionRequest
           | SetAsideRequest | PendingDropRequest | ContextRequest | ScreenRequest | PreviewRequest | PostRequest
           | ReopenRequest)


# -- responses ---------------------------------------------------------------------

class ErrorResponse(TypedDict):
    """Any command the core refuses or fails: lock_lost means the lock names
    another session, and the mod closes the answer service."""

    version: int
    ok: Literal[False]
    error: str
    lock_lost: NotRequired[bool]


class OpenResponse(TypedDict):
    """status "opened": the lock is held; "locked": another session holds a
    fresh lock, named in lock; "setup": the configuration is incomplete, so
    setup opens. screen: the question last on screen, if it still shows."""

    version: int
    ok: Literal[True]
    status: Literal["opened", "locked", "setup"]
    lock: NotRequired[LockInfo]
    screen: NotRequired[str | None]
    notices: list[Notice]


class RefreshResponse(TypedDict):
    version: int
    ok: Literal[True]
    held: bool


class PollResponse(TypedDict):
    """judge: every message awaiting judgement, oldest first, each with
    the turn it awaits. It includes any turn 2 request that
    TurnEndResponse.next has given. A request stays in every poll's list
    until the mod sends a judge.turn-end for its message and turn, so one
    whose prompt was dropped or lost comes back (answer-service spec: *A
    message awaits judgement until its turn ends*). The mod keeps no
    queue of its own: once every judging prompt it sent has ended its turn
    or was dropped or lost, it puts the first listed request before the
    model.

    rate_limited_until concerns GitHub alone: while GitHub refuses
    requests for its rate limit, the field holds the reset time GitHub gave
    (ISO 8601, UTC), else null. The core sends GitHub no request until then
    and keeps polling Linear and Discord, and the core adds a "rate-limit" notice to
    the first poll of each such wait only, so the person is told once per
    wait."""

    version: int
    ok: Literal[True]
    questions: list[QuestionView]
    judge: list[JudgeRequest]
    notices: list[Notice]
    rate_limited_until: str | None


class SetupCheck(TypedDict):
    surface: Surface | Literal["login", "lore"]
    channel: NotRequired[str]
    name: str
    ok: bool | None
    fix: NotRequired[str]
    # The warnings the relay skill's check returned, on a relay identity's
    # check only (github-app's check, say); a warning fails no check.
    warnings: NotRequired[list[str]]


class Candidate(TypedDict):
    """A channel that setup offers: a GitHub owner or repository, a Linear
    team or a Discord channel that the relay (the bot account that posts
    the person's answers) or the person can read. id is the value that
    inquisitor.json's answer_service section lists under `subscriptions`
    once the person subscribes; name is shown beside it; subscribed says
    whether it is listed there already."""

    surface: Surface
    id: str
    name: str
    subscribed: bool


class SetupStatusResponse(TypedDict):
    """candidates: the channels setup offers. unsaved: after a save
    whose Linear email was matched to no user, why not."""

    version: int
    ok: Literal[True]
    complete: bool
    config: dict[str, object]
    checks: list[SetupCheck]
    candidates: NotRequired[list[Candidate]]
    unsaved: NotRequired[str]


class GuessResponse(TypedDict):
    version: int
    ok: Literal[True]
    repos: list[str]


class VerdictResponse(TypedDict):
    version: int
    ok: Literal[True]
    accepted: bool
    why: NotRequired[str]


class PostedItem(TypedDict):
    """An automatic post the core made (answer-service spec: *An automatic
    post's text is fixed by the answer service*). question is the id of
    the question it answers; url, the post's URL; text, its exact text; and
    kind, "recorded" for a `Recorded answer: ` post or "inquisitor" for an
    `Inquisitor: ` post."""

    question: str
    url: str
    text: str
    kind: Literal["recorded", "inquisitor"]


class TurnEndResponse(TypedDict):
    """next: after turn 1, the turn 2 request, or null when the message
    needs no turn 2; after turn 2, null. next heads the poll's list once
    turn 1 ends, since its message was the oldest listed, so the mod may
    put it before the model at once instead of waiting for the next
    poll. posted: the automatic posts the core made in acting on
    this turn."""

    version: int
    ok: Literal[True]
    next: JudgeRequest | None
    posted: list[PostedItem]
    notices: list[Notice]


class ContextResponse(TypedDict):
    version: int
    ok: Literal[True]
    context: str


class PreviewResponse(TypedDict):
    """post is the exact text, or null when nothing is posted (a decline,
    when the question has no thread or has a category). reaches_run:
    the line saying the answer also reaches an Igor's run on an item more
    visible than the place the answer is recorded. reword: why the text
    must be reworded (an answer whose last line starts `Re: `)."""

    version: int
    ok: Literal[True]
    id: str
    post: str | None
    record: PreviewRecord
    warnings: list[str]
    reaches_run: NotRequired[str]
    reword: NotRequired[str]


class PostResponse(TypedDict):
    """status "posted", "pending" (not posted, and kept as a pending
    answer), "held" (not posted, because a reply arrived since the
    preview, or the question was already settled or left the queue) or "failed".
    dropped: the message to show the person once, which holds the text of
    the kept answer the core removed because its question was already
    settled or left the queue. Not set when the question has a category.
    returns, with "pending": what puts the answer back in the person's
    queue: "check" (its channel's posting check passing), "poll" (a later
    poll reading its channel without error) or "never" (nothing does, so it
    stays pending until the person drops it, or edits it and posts it
    again)."""

    version: int
    ok: Literal[True]
    status: Literal["posted", "pending", "held", "failed"]
    url: NotRequired[str]
    warnings: list[str]
    why: NotRequired[str]
    dropped: NotRequired[str]
    returns: NotRequired[Literal["check", "poll", "never"]]


class PendingResponse(TypedDict):
    version: int
    ok: Literal[True]
    answers: list[PendingView]


class DoneResponse(TypedDict):
    """The response to the commands close (a SessionRequest),
    discussion.append, set-aside, screen.set, reopen
    and setup.create-lore."""

    version: int
    ok: Literal[True]


Response = (ErrorResponse | OpenResponse | RefreshResponse | PollResponse | SetupStatusResponse
            | GuessResponse | VerdictResponse | TurnEndResponse | ContextResponse
            | PreviewResponse | PostResponse | PendingResponse | DoneResponse)
