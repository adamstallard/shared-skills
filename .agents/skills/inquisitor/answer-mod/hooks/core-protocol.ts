/**
 * The JSON commands between the answer mod and the answer service's Python
 * core, mirroring scripts/service/protocol.py field for field. The mod
 * runs `python3 -I <skill>/scripts/inquisitor.py service` once per command:
 * it writes the command's Request to that process's standard input and
 * reads its Response from the process's standard output. scripts/fixtures/service/ holds an example of each Request and
 * Response type, which both sides' tests read. Change this file,
 * protocol.py and those fixtures together.
 *
 * Terms such as filter, miss, category, place, relay and the inquisitor's
 * first and second calls are defined in the inquisitor and answer-service
 * specs, under openspec/specs/.
 */

export type Surface = 'github' | 'linear' | 'discord'
export type Filter = 1 | 2 | 3 | 4
export type Visibility = 'private' | 'internal' | 'public'

export type LockInfo = {
  session_id: string
  session_name: string
  started: string
  refreshed: string
}

export type Notice = {
  kind:
    | 'check-failed'
    | 'channel-off'
    | 'rate-limit'
    | 'relay-warning'
    | 'kept-dropped'
    | 'no-miss'
    | 'push-failed'
    | 'login'
    | 'lock-lost'
  text: string
}

export type Reply = { author: string; text: string; at: string; url: string }

export type RecordedAnswer = { recorded_in: string; quote: string; unreadable?: string }

/** The model's suggestion when it judges an agent's question by filters 2 to 4: `filter` is the filter it judged the question fails; `why` is the model's reason. */
export type Suggestion = { filter: 2 | 3 | 4; why: string }

/** One answer a question offers: `label` is the answer's text as shown; `effect` is what choosing it would change, '' for a label-only option. */
export type Option = { label: string; effect: string }

/** A question rephrased after a discussion and accepted by the person: `text` is the rephrased question; `summary`, the discussion in one sentence; `options`, for a question with options, its options as rephrased. */
export type Revision = { text: string; summary: string; options?: Option[] }

/**
 * state: 'open', or absent, for an open question. 'set-aside': the person
 * set it aside for later, and the mod lists it after the open ones.
 * 'pending': the person confirmed an answer that is not yet posted in the
 * question's thread. relay: the bot account that posts the person's
 * answers on the question's surface; absent for a questions-branch
 * question, since nothing is posted for one. revision: the rephrasing
 * carried by the answer the person confirmed for this question, whether
 * posted or kept pending.
 */
export type QuestionView = {
  id: string
  surface: Surface
  asker: 'person' | 'agent' | 'item' | 'questions-branch'
  asked_by: string
  asked_at: string
  url: string
  text: string | null
  item?: number
  concerns?: string
  related?: string
  recorded?: RecordedAnswer
  replies: Reply[]
  has_category: boolean
  new: boolean
  state?: 'open' | 'set-aside' | 'pending'
  suggested?: Suggestion
  relay?: string
  revision?: Revision
  /** True when the core refuses any other place for the answer's record: a questions-branch file holds the question, or it is an item question. */
  place_fixed?: boolean
  /** The person's kept answer, and why it is not posted: for a pending question, and for one back in the queue with its kept answer. */
  kept?: { text: string; why: string }
}

export type PendingView = { question: string; text: string; why: string }

export type JudgeRequest = {
  message: string
  turn: 1 | 2
  text: string
  needs_place: boolean
  needs_place_sure: boolean
  places: string[]
  defaults: string[]
  hits?: Record<string, unknown>[]
  person_question: boolean
}

/** The fields of record_verdict, the tool the model calls to judge a message, as the model sent them; the core checks each. */
export type VerdictFields = {
  question?: string
  category?: string
  filter?: string
  hit?: number
  place?: string
  place_sure?: string
}

export type PreviewRecord = {
  place: string | null
  visibility: Visibility | null
  more_visible_than?: string
  /** The thread's or source files' repositories whose visibility the core could not read, and so counted as private. Present only with more_visible_than, and only when the visibilities the core did read would not have raised that warning by themselves. */
  unreadable_sources?: string[]
  not_recorded?: string
}

// -- requests ------------------------------------------------------------------

export type OpenRequest = {
  command: 'open'
  session_id: string
  session_name: string
  takeover: boolean
}
export type SessionRequest = {
  command: 'refresh' | 'close' | 'poll' | 'pending.list' | 'setup.status'
  session_id: string
}
export type SetupSaveRequest = {
  command: 'setup.save'
  session_id: string
  login?: string
  config: Record<string, unknown>
}
export type SetupGuessRequest = {
  command: 'setup.guess-repos'
  session_id: string
  surface: 'linear' | 'discord'
  channel: string
  config: Record<string, unknown>
}
export type SetupCreateLoreRequest = {
  command: 'setup.create-lore'
  session_id: string
  repository: string
  path: string
  serves: string[]
}
export type VerdictRequest = {
  command: 'judge.verdict'
  session_id: string
  message: string
  turn: 1 | 2
  fields: VerdictFields
  agent_id?: string
}
/** The mod sends this request when the model's reply in a judging turn ends; the core then acts on the turn's accepted record_verdict fields (records the verdict, searches, posts). It refuses a turn-end naming no message awaiting that turn, such as one for a turn already ended, so no turn is acted on twice. The mod sends no turn-end for a prompt that never started a turn; the core keeps listing that JudgeRequest in each poll. */
export type TurnEndRequest = {
  command: 'judge.turn-end'
  session_id: string
  message: string
  turn: 1 | 2
}
export type DiscussionRequest = {
  command: 'discussion.append'
  session_id: string
  question: string
  role: 'person' | 'model'
  text: string
}
/** The mod sends this request when the person sets a question aside for later. The core keeps the question set aside, and each later poll's QuestionView gives it the state 'set-aside', until a post request answering or declining it is sent, whether the post goes out or is kept pending. Nothing else, a reopen included, ends the set-aside. */
export type SetAsideRequest = { command: 'set-aside'; session_id: string; question: string }
/** The person drops a pending answer from its question view. The core posts nothing, closes the question in this answer service for good, and pushes a handled file for each of the question's questions-branch files that no answer file names. */
export type PendingDropRequest = { command: 'pending.drop'; session_id: string; question: string }
export type ContextRequest = { command: 'context'; session_id: string; question: string }
export type ScreenRequest = { command: 'screen.set'; session_id: string; question: string | null }
export type PreviewRequest = {
  command: 'preview'
  session_id: string
  question: string
  action: 'answer' | 'ask' | 'decline' | 'agree' | 'edit'
  text?: string
  place?: string
  reason?: 1 | 2
  filter?: Filter
  recorded_in?: string
  note?: string
  /** With reason 2 and filter 3: "the agent shouldn't have asked"; the core posts nothing and logs a filter 3 miss against the asking agent, and refuses it with any other reason or filter. */
  unasked?: boolean
  /** The rephrasing the person accepted, with action 'answer' only; the core refuses it with any other action. The post carries its `Rephrased question: ` and `Discussion: ` lines. The core keeps the revision, with the answer, only once a post request names this preview, whether the post goes out then or is kept pending; the rephrasing reaches the core no other way. */
  revision?: Revision
}
export type PostRequest = { command: 'post'; session_id: string; preview: string }
export type ReopenRequest = { command: 'reopen'; session_id: string; question: string }

export type Request =
  | OpenRequest
  | SessionRequest
  | SetupSaveRequest
  | SetupGuessRequest
  | SetupCreateLoreRequest
  | VerdictRequest
  | TurnEndRequest
  | DiscussionRequest
  | SetAsideRequest
  | PendingDropRequest
  | ContextRequest
  | ScreenRequest
  | PreviewRequest
  | PostRequest
  | ReopenRequest

// -- responses -----------------------------------------------------------------

export type ErrorResponse = { version: number; ok: false; error: string; lock_lost?: boolean }
type Ok = { version: number; ok: true }

export type OpenResponse = Ok & {
  status: 'opened' | 'locked' | 'setup'
  lock?: LockInfo
  screen?: string | null
  notices: Notice[]
}
export type RefreshResponse = Ok & { held: boolean }
/**
 * judge: every message awaiting judgement, oldest first, each with the turn
 * it awaits. It includes any turn 2 request that TurnEndResponse.next has
 * given. A request stays in every poll's list until the mod sends a
 * judge.turn-end for its message and turn, so one whose prompt was dropped
 * or lost comes back. The mod keeps no queue of its own: once every judging
 * prompt it sent has ended its turn or was dropped or lost, it puts the
 * first listed request before the model.
 *
 * rate_limited_until concerns GitHub alone: while GitHub refuses requests
 * for its rate limit, the field holds GitHub's reset time (ISO 8601, UTC), else
 * null. The core skips GitHub until then, keeps polling Linear and Discord,
 * and adds a 'rate-limit' notice to the first poll of each such wait only.
 */
export type PollResponse = Ok & {
  questions: QuestionView[]
  judge: JudgeRequest[]
  notices: Notice[]
  rate_limited_until: string | null
}
export type SetupCheck = {
  surface: Surface | 'login' | 'lore'
  channel?: string
  name: string
  ok: boolean | null
  fix?: string
}
/** A channel that setup offers: `id` is the value inquisitor.json's answer_service section lists under `subscriptions` once subscribed; `name` is shown beside it; `subscribed` says whether it is listed already. */
export type Candidate = { surface: Surface; id: string; name: string; subscribed: boolean }
export type SetupStatusResponse = Ok & {
  complete: boolean
  config: Record<string, unknown>
  checks: SetupCheck[]
  candidates?: Candidate[]
  /** After a save whose Linear email was matched to no user: why not. */
  unsaved?: string
}
export type GuessResponse = Ok & { repos: string[] }
export type VerdictResponse = Ok & { accepted: boolean; why?: string }
/** An automatic post the core made: `question` is the id of the question it answers; `url`, the post's URL; `text`, its exact text; `kind`, 'recorded' for a `Recorded answer: ` post or 'inquisitor' for an `Inquisitor: ` post. */
export type PostedItem = { question: string; url: string; text: string; kind: 'recorded' | 'inquisitor' }
/** next: after turn 1, the turn 2 request, or null when the message needs no turn 2; after turn 2, null. next heads the poll's list once turn 1 ends, since its message was the oldest listed, so the mod may put it before the model at once instead of waiting for the next poll. posted: the automatic posts the core made in acting on this turn. */
export type TurnEndResponse = Ok & {
  next: JudgeRequest | null
  posted: PostedItem[]
  notices: Notice[]
}
export type ContextResponse = Ok & { context: string }
export type PreviewResponse = Ok & {
  id: string
  post: string | null
  record: PreviewRecord
  warnings: string[]
  reaches_run?: string
  reword?: string
}
export type PostResponse = Ok & {
  status: 'posted' | 'pending' | 'held' | 'failed'
  url?: string
  warnings: string[]
  why?: string
  /** The message to show the person once, holding the text of the kept answer the core removed because its question was already settled or left the queue. Not set when the question has a category. */
  dropped?: string
  /** With 'pending': what puts the kept answer back in the person's queue of questions to answer. 'check': its channel's posting check passing; 'poll': a later poll reading its channel without error; 'never': no event. With 'never' it stays pending until the person drops it, or edits it and posts it again. */
  returns?: 'check' | 'poll' | 'never'
}
export type PendingResponse = Ok & { answers: PendingView[] }
export type DoneResponse = Ok

/** The response the core sends for each command, besides ErrorResponse. */
export type ResponseFor = {
  open: OpenResponse
  refresh: RefreshResponse
  close: DoneResponse
  poll: PollResponse
  'pending.list': PendingResponse
  'setup.status': SetupStatusResponse
  'setup.save': SetupStatusResponse
  'setup.guess-repos': GuessResponse
  'setup.create-lore': DoneResponse
  'judge.verdict': VerdictResponse
  'judge.turn-end': TurnEndResponse
  'discussion.append': DoneResponse
  'set-aside': DoneResponse
  'pending.drop': DoneResponse
  context: ContextResponse
  'screen.set': DoneResponse
  preview: PreviewResponse
  post: PostResponse
  reopen: DoneResponse
}
