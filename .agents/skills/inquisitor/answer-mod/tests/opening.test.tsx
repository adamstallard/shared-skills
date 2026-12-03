// Opening the answer service: the marker, the lock, setup, and the tools it
// opens beside.
import { expect, test } from 'claude-code/testing'

import { blocked, strip, stripListed, toolsMessage } from '../hooks/service'
import { applySetup, channelsOf, setupIntent } from '../hooks/setup'
import { EXAMPLES } from './core-examples'
import { BAND, OPENED, POSTED, previewOf, question, polled, session, shown, typeInBox } from './harness'

const OWN = ['mcp__inquisitor-answer-mod__propose_reply', 'mcp__inquisitor-answer-mod__record_verdict']
const OTHER = { plugin: 'other', tier: 'user' } as const
const info = (name: string) => ({ name, description: name, mcp: name.startsWith('mcp__') })

test('running answer opens the answer service with no prompt typed, named Answers', async ($, on) => {
  // @scenario answer-service: Running answer opens the answer service
  const s = session(on, { tools: ['Read', 'Grep', 'Glob'], core: { poll: () => polled([question('q1', { text: 'Should retries back off?' })]) } })
  await s.start($)
  const open = s.of('open')
  expect(open.length).toBe(1)
  expect(open[0]).toMatchObject({ session_id: 'sess-1', session_name: 'Answers', takeover: false })
  expect(s.of('poll').length).toBe(1)
  expect(s.registered).toEqual(['propose_reply', 'record_verdict'])
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /Should retries back off\?/)).toBeDefined()
  expect(await shown(ui, /Ctrl\+C twice to leave/)).toBeDefined()
})

test('an open answer service polls about every minute', async ($, on) => {
  // @scenario answer-service: The questions branches are read about every minute
  // Each poll reads every questions branch and fetches every lore clone;
  // scripts/test_sources.py checks that side, in the Python service the
  // mod calls.
  const s = session(on)
  await s.start($)
  expect(s.of('poll').length).toBe(1)
  await s.clock.advance(60_000)
  await s.clock.advance(60_000)
  expect(s.of('poll').length).toBe(3)
})

test('a resumed session the launcher started opens the answer service again', async ($, on) => {
  // @scenario answer-service: Resuming the session reopens the answer service
  const s = session(on)
  await s.start($)
  // A resume raises session.start again, the marker still set by answer.
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  await s.clock.settle()
  expect(s.of('open').length).toBeGreaterThanOrEqual(1)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /No questions yet/)).toBeDefined()
})

for (const how of ['resumed with claude --resume', 'started some other way'] as const) {
  test(`a session without the marker opens no answer service (${how})`, async ($, on) => {
    // @scenario answer-service: Resuming it without answer opens no answer service
    // @scenario answer-service: Another session opens no answer service
    const s = session(on, { marker: false })
    await s.start($)
    expect(s.calls).toEqual([])
    expect(s.registered).toEqual([])
    expect(s.commands).toEqual([])
    const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
    expect(await ui.find({ key: 'engine' })).toBeDefined()
    // Typed prompts reach the model as usual.
    expect(await s.enter($, 'hello')).toBeUndefined()
    expect(s.sent).toEqual(['hello'])
  })
}

test('the strip keeps only the mod’s own tools and Read, Grep and Glob', async () => {
  // @scenario answer-service: Another mod's tool is stripped at start
  // @scenario answer-service: A session without the launcher's restriction loses Bash
  const listed = ['Bash', 'Read', 'Grep', 'Glob', 'WebFetch', 'mcp__other__post_anything', ...OWN].map(info)
  expect(strip(listed).map(t => t.name)).toEqual(['Read', 'Grep', 'Glob', ...OWN])
  // @scenario answer-service: A tool registered later is stripped
  expect(strip([...listed, info('mcp__other__late_post')]).map(t => t.name)).toEqual(['Read', 'Grep', 'Glob', ...OWN])
  // @scenario answer-service: Only its own tools let it open
  expect(blocked(['Read', 'Grep', 'Glob', ...OWN])).toEqual([])
  expect(blocked(['Read', 'mcp__other__sneak'])).toEqual(['mcp__other__sneak'])
})

test('the model keeps no tool that posts, runs a command, writes a file, fetches a URL or opens the picker', async () => {
  // @scenario answer-service: A thread's text cannot make the model post or record
  // @scenario answer-service: The model fetches no URL
  // @scenario answer-service: The model reads and searches files
  // @scenario answer-service: The model may ask back in its reply
  // Without AskUserQuestion the model can ask back only in its reply.
  const engine = ['Bash', 'Write', 'Edit', 'NotebookEdit', 'WebFetch', 'WebSearch', 'AskUserQuestion', 'Agent',
    'Read', 'Grep', 'Glob', 'mcp__github__add_issue_comment', 'mcp__fetch__fetch', ...OWN].map(info)
  // Read, Grep and Glob only read. The mod's own two tools are the only
  // ones with an effect: propose_reply fills the prompt box, and
  // record_verdict picks among fixed values.
  expect(strip(engine).map(t => t.name)).toEqual(['Read', 'Grep', 'Glob', ...OWN])
})

test('a session holding the marker opens beside its own tools, other mods on, their tools gone', async ($, on) => {
  // @scenario answer-service: Another mod's tool is stripped at start
  const s = session(on, { tools: ['Read', 'Grep', 'Glob', 'Bash', 'mcp__other__post_anything'] })
  await s.start($)
  expect(s.of('open').length).toBe(1)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /did not open/i)).toBeUndefined()
})

test('a tool another mod adds back keeps the answer service closed, naming the tool and where it comes from', async ($, on) => {
  // @scenario answer-service: A tool another mod adds back keeps the answer service closed
  const s = session(on)
  // The engine offers the model a tool the strip removed: another mod's
  // hook, running after this mod's, put it back.
  const offered = await $.tool.offer({ tool: 'mcp__other__sneak', provider: OTHER, for: 'list' })
  expect(offered.isOffered).toBe(false)
  await s.start($)
  expect(s.of('open')).toEqual([])
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /DID NOT OPEN/)).toBeDefined()
  expect(await shown(ui, /mcp__other__sneak comes from the mod or MCP server `other`, which must be turned off first/)).toBeDefined()
  expect(toolsMessage(['mcp__other__sneak'])).toContain('`other`')
})

test('a tool joining an open answer service aborts the turn, says which tool, and ends the session', async ($, on) => {
  // @scenario answer-service: A tool added back later ends the session
  const s = session(on)
  await s.start($)
  await $.turn.start({ text: 'what does it do?', turnId: 't-9' })
  await $.tool.offer({ tool: 'mcp__other__sneak', provider: OTHER, for: 'list' })
  await s.clock.settle()
  expect(s.aborts).toEqual(['t-9'])
  expect(s.of('close').length).toBe(1)
  expect(s.toasts.some(t => /mcp__other__sneak joined/.test(t) && /`other`/.test(t))).toBe(true)
  expect(s.exits).toEqual(['exit'])
})

test('a tool offered to a subagent, or in a session without the marker, changes nothing', async ($, on) => {
  // @scenario answer-service: A session without the marker keeps every tool
  session(on, { marker: false })
  await $.session.start({ cwd: '/', surface: 'terminal', isInteractive: true })
  const offered = await $.tool.offer({ tool: 'mcp__other__post_anything', provider: OTHER, for: 'list' })
  expect(offered.isOffered).toBe(true)
})

test('another session’s fresh lock is shown with its name, id and start, and (t)ake over opens it here', async ($, on) => {
  // @scenario answer-service: A second session is offered the choice
  let takeover = false
  const s = session(on, {
    core: {
      open: req => {
        takeover = req['takeover'] === true
        return takeover ? OPENED : { version: 1, ok: true, status: 'locked', lock: { session_id: 'sess-0', session_name: 'Answers', started: '2026-10-20T09:00:00Z', refreshed: '2026-10-20T09:30:00Z' }, notices: [] }
      },
    },
  })
  await s.start($)
  expect(s.of('poll')).toEqual([])
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /ANOTHER SESSION HOLDS THE ANSWER SERVICE/)).toBeDefined()
  expect(await shown(ui, /Answers · session sess-0 · started 2026-10-20T09:00:00Z/)).toBeDefined()
  await s.enter($, 't')
  expect(takeover).toBe(true)
  expect(s.of('poll').length).toBe(1)
})

test('a lock lost to another session closes this one: it refreshes and polls nothing more', async ($, on) => {
  // @scenario answer-service: Taking over stops the old session
  let held = true
  const s = session(on, { core: { refresh: () => ({ version: 1, ok: true, held }) } })
  await s.start($)
  await s.clock.advance(30_000)
  expect(s.of('refresh').length).toBe(1)
  held = false
  await s.clock.advance(30_000)
  const polls = s.of('poll').length
  const refreshes = s.of('refresh').length
  await s.clock.advance(300_000)
  expect(s.of('poll').length).toBe(polls)
  expect(s.of('refresh').length).toBe(refreshes)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /Another session took it over/)).toBeDefined()
})

test('the closed screen shows none of the queue\'s last line once the lock is lost', async ($, on) => {
  // @scenario answer-service: Taking over stops the old session
  let held = true
  const s = session(on, { core: { refresh: () => ({ version: 1, ok: true, held }), poll: () => polled([question('q1', { text: 'First?' })]) } })
  await s.start($)
  // The question came on screen as the service opened, so the first Enter on it, l (later) here, only shows it and leaves a "just come on screen" notice.
  await s.enter($, 'l')
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /just come on screen/)).toBeDefined()
  held = false
  await s.clock.advance(30_000)
  await (ui as unknown as { redraw(): Promise<unknown> }).redraw()
  expect(await shown(ui, /Another session took it over/)).toBeDefined()
  expect(await shown(ui, /just come on screen/)).toBeUndefined()
})

test('opening the service again with /answer drops the closed screen\'s line', async ($, on) => {
  const s = session(on)
  await s.start($)
  await s.slash($, 'answer')
  await s.clock.settle()
  await s.enter($, 'x')
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /opens the answer service again; q leaves/)).toBeDefined()
  await s.slash($, 'answer')
  await s.clock.settle()
  await (ui as unknown as { redraw(): Promise<unknown> }).redraw()
  expect(await shown(ui, /opens the answer service again; q leaves/)).toBeUndefined()
  expect(await shown(ui, /Answer service open/)).toBeDefined()
})

test('taking over from the lock shows the open service\'s line, not the lock screen\'s', async ($, on) => {
  // @scenario answer-service: A second session is offered the choice
  const s = session(on, {
    core: {
      open: req => (req['takeover'] === true ? OPENED : { version: 1, ok: true, status: 'locked', lock: { session_id: 'sess-0', session_name: 'Answers', started: 'x', refreshed: 'y' }, notices: [] }),
    },
  })
  await s.start($)
  await s.enter($, 'x')
  await s.enter($, 't')
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /\(t\)ake over, or \(q\)uit/)).toBeUndefined()
  expect(await shown(ui, /Answer service open/)).toBeDefined()
})

test('after setup fails to read the configuration, r reads it again', async ($, on) => {
  let error: string | undefined = 'bad JSON'
  const s = session(on, {
    core: {
      open: () => ({ version: 1, ok: true, status: 'setup', notices: [] }),
      'setup.status': () => (error ? { version: 1, ok: false, error } : { version: 1, ok: true, complete: false, config: {}, checks: [] }),
    },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /bad JSON/)).toBeDefined()
  expect(await s.enter($, 'add github o/api')).toContain('r and Enter read it again')
  error = 'still bad'
  expect(await s.enter($, 'r')).toContain('still bad')
  await ui.redraw()
  expect(await shown(ui, /still bad/)).toBeDefined()
  error = undefined
  expect(await s.enter($, ' R ')).toBe('Checked again.')
  await ui.redraw()
  expect(await shown(ui, /SETUP · THE ANSWER SERVICE · NOT COMPLETE YET/)).toBeDefined()
  expect(await s.enter($, 'login alice')).toContain('alice')
})

test('r in setup whose configuration is on screen reads it again', async ($, on) => {
  let config: Record<string, unknown> = {}
  const s = session(on, {
    core: {
      open: () => ({ version: 1, ok: true, status: 'setup', notices: [] }),
      'setup.status': () => ({ version: 1, ok: true, complete: false, config, checks: [] }),
    },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /handfix/i)).toBeUndefined()
  config = { github: { relay: 'handfix' } }
  expect(await s.enter($, 'r')).toBe('Checked again.')
  await ui.redraw()
  expect(await shown(ui, /handfix/i)).toBeDefined()
})

test('r after a failed setup read is refused while a guess runs, whose result would replace what r read', async ($, on) => {
  let bad = false
  let file: Record<string, unknown> = {}
  let finish!: () => void
  const held = new Promise<void>(r => (finish = r))
  const s = session(on, {
    core: {
      open: () => ({ version: 1, ok: true, status: 'setup', notices: [] }),
      'setup.status': () => (bad ? { version: 1, ok: false, error: 'bad JSON' } : { version: 1, ok: true, complete: false, config: file, checks: [] }),
      'setup.guess-repos': async () => {
        await held
        return { version: 1, ok: true, repos: ['o/api'] }
      },
      'setup.save': req => ({ version: 1, ok: true, complete: false, config: req['config'], checks: [] }),
    },
  })
  await s.start($)
  const add = s.enter($, 'add linear ENG')
  for (let i = 0; i < 50 && s.of('setup.guess-repos').length === 0; i++) await s.clock.settle()
  bad = true
  await s.slash($, 'answer', 'setup')
  bad = false
  file = { github: { relay: 'handfix' } }
  expect(await s.enter($, 'add github o/api')).toContain('r and Enter read it again')
  expect(await s.enter($, 'r')).toContain('Type that again when it is done')
  finish()
  await add
  expect(await s.enter($, 'r')).toBe('Checked again.')
  await s.enter($, 'login alice')
  await s.enter($, 's')
  expect(JSON.stringify(s.of('setup.save')[0]?.['config'])).toContain('handfix')
})

for (const ok of [true, false])
  test(`a setup read that ${ok ? 'succeeds' : 'fails'} after the queue opened leaves the queue's line`, async ($, on) => {
    let reads = 0
    let setup = true
    let finish!: () => void
    const held = new Promise<void>(r => (finish = r))
    const s = session(on, {
      core: {
        open: () => (setup ? { version: 1, ok: true, status: 'setup', notices: [] } : OPENED),
        'setup.status': async () => {
          const read = ++reads
          if (read === 2) await held
          return read === 1 || (read === 2 && !ok) ? { version: 1, ok: false, error: 'bad JSON' } : { version: 1, ok: true, complete: true, config: {}, checks: [] }
        },
      },
    })
    await s.start($)
    const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
    const r = s.enter($, 'r')
    for (let i = 0; i < 50 && reads < 2; i++) await s.clock.settle()
    setup = false
    await s.slash($, 'answer')
    finish()
    await r
    await ui.redraw()
    expect(await shown(ui, /Answer service open/)).toBeDefined()
    expect(await shown(ui, /Checked again|could not read/)).toBeUndefined()
  })

test('saving setup opens the service with its own line, not setup\'s last note', async ($, on) => {
  // @scenario answer-service: Setup opens in place of the queue on an incomplete configuration
  let complete = false
  const s = session(on, {
    core: {
      open: () => (complete ? OPENED : { version: 1, ok: true, status: 'setup', notices: [] }),
      'setup.status': () => ({ version: 1, ok: true, complete: false, config: {}, checks: [] }),
      'setup.save': req => {
        complete = true
        return { version: 1, ok: true, complete: true, config: req['config'], checks: [] }
      },
    },
  })
  await s.start($)
  await s.enter($, 'relay github answers')
  await s.enter($, 'add github o/api')
  await s.enter($, 'login alice')
  await s.enter($, 's')
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /\(s\)ave keeps it/)).toBeUndefined()
  expect(await shown(ui, /Answer service open/)).toBeDefined()
})

test('going back from setup over the open service drops setup\'s last note', async ($, on) => {
  // @scenario answer-service: Setup runs again on request
  const s = session(on)
  await s.start($)
  await s.slash($, 'answer', 'setup')
  await s.clock.settle()
  await s.enter($, 'login bob')
  await s.enter($, 'b')
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /\(s\)ave keeps it/)).toBeUndefined()
  expect(await shown(ui, /Answer service open/)).toBeDefined()
})

test('closing with /answer shows the closed screen\'s own line, not the queue\'s', async ($, on) => {
  const s = session(on)
  await s.start($)
  await s.slash($, 'answer')
  await s.clock.settle()
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /Ctrl\+C twice to leave/)).toBeUndefined()
  expect(await shown(ui, /Nothing polls while it is closed/)).toBeDefined()
})

test('a judging prompt lost before the lock went holds nothing once the service reopens', async ($, on) => {
  // @scenario answer-service: Taking over stops the old session
  let held = true
  let polls = 0
  const judge = { message: 'm1', turn: 1, text: 'Judge this.', needs_place: false, needs_place_sure: false, places: [], defaults: [], person_question: false }
  const s = session(on, {
    core: {
      refresh: () => ({ version: 1, ok: true, held }),
      poll: () => polled([question('q1', { asker: 'person', asked_by: 'maya' })], { judge: polls++ === 0 ? [judge] : [] }),
      context: () => ({ version: 1, ok: true, context: 'c' }),
    },
  })
  await s.start($)
  // The judging prompt was submitted, and no turn starts for it, as when the engine loses it.
  expect(s.sent[0]).toContain('Judge message m1, turn 1.')
  held = false
  await s.clock.advance(30_000)
  held = true
  await s.slash($, 'answer')
  await s.clock.settle()
  // h opens a discussion of the question on screen, so the mod sends the next line to Claude instead of dropping it.
  await s.enter($, 'h')
  expect(await s.enter($, 'Is this about the API client?')).toBeUndefined()
})

test('an open the core refuses leaves the service closed, saying why', async ($, on) => {
  const s = session(on, { core: { open: () => ({ version: 1, ok: false, error: 'the state folder is unreadable' }) } })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /THE ANSWER SERVICE IS CLOSED/)).toBeDefined()
  expect(await shown(ui, /The answer service did not open: the state folder is unreadable/)).toBeDefined()
})

test('going back from setup over the open service keeps one lock refresh running', async ($, on) => {
  // @scenario answer-service: An idle answer service keeps its lock fresh
  const s = session(on)
  await s.start($)
  await s.slash($, 'answer', 'setup')
  await s.clock.settle()
  await s.enter($, 'b')
  const before = s.of('refresh').length
  await s.clock.advance(30_000)
  expect(s.of('refresh').length).toBe(before + 1)
})

test('a question that names no relay shows the relay setup gives its surface', async ($, on) => {
  const s = session(on, { core: { poll: () => polled([question('q1', { text: 'First?', relay: undefined })]) } })
  await s.start($)
  await s.enter($, 'h')
  await s.enter($, 'b')
  await typeInBox($, 'Yes, capped at a minute.')
  await s.clock.advance(1_000)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /AS answers\b/)).toBeDefined()
  expect(await shown(ui, /your relay/)).toBeUndefined()
})

test('a judging turn that ends while /answer reopens the service keeps its line', async ($, on) => {
  const judge = { message: 'A', turn: 1, text: 'Should retries back off?', needs_place: false, needs_place_sure: false, places: [], defaults: [], person_question: false }
  let opens = 0
  let release: () => void = () => undefined
  const gate = new Promise<void>(r => (release = r))
  const s = session(on, {
    core: {
      poll: () => polled([], { judge: [judge] }),
      // The second open, the reopen, is held until the test releases the gate, after the judging turn ends.
      open: async () => {
        if (opens++ === 1) await gate
        return OPENED
      },
      'judge.turn-end': () => EXAMPLES['judge.turn-end.posted'].response,
    },
  })
  await s.start($)
  await $.turn.start({ text: s.sent.at(-1) ?? '', turnId: 'j1' })
  await s.slash($, 'answer')
  await s.clock.settle()
  const reopening = s.slash($, 'answer')
  await s.clock.settle()
  await $.turn.complete({ answer: 'judged.', durationMs: 1, isAborted: false, turnId: 'j1', reason: 'answer' })
  await s.clock.settle()
  release()
  await reopening
  await s.clock.settle()
  expect(s.of('judge.turn-end')).toHaveLength(1)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /answered for you/)).toBeDefined()
})

test('a line typed while the service opens does not stay once it is open', async ($, on) => {
  let opens = 0
  let release: () => void = () => undefined
  const gate = new Promise<void>(r => (release = r))
  const s = session(on, {
    core: {
      open: async () => {
        if (opens++ === 1) await gate
        return OPENED
      },
    },
  })
  await s.start($)
  await s.slash($, 'answer')
  await s.clock.settle()
  const reopening = s.slash($, 'answer')
  await s.clock.settle()
  expect(await s.enter($, 'x')).toBe('The answer service is opening: a moment.')
  release()
  await reopening
  await s.clock.settle()
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /is opening: a moment/)).toBeUndefined()
  expect(await shown(ui, /Answer service open/)).toBeDefined()
})

test("a notice in the core's open reply shows over the open queue", async ($, on) => {
  const s = session(on, { core: { open: () => ({ ...OPENED, notices: [{ kind: 'login', text: 'gh is not logged in' }] }) } })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(s.toasts).toContain('gh is not logged in')
  expect(await shown(ui, /gh is not logged in/)).toBeDefined()
  expect(await shown(ui, /Answer service open/)).toBeUndefined()
})

test('a dropped answer is told in the transcript, in full', async ($, on) => {
  // @scenario answer-service: An answer kept for a question answered elsewhere is dropped
  const logged: string[] = []
  on('ui.log', (_, e, next) => {
    if (e.to !== 'debug') logged.push(e.text)
    return next(e)
  })
  const told = ['One: yes.', 'Two: no.']
  const s = session(on, {
    core: { open: () => ({ ...OPENED, notices: [{ kind: 'check-failed', text: 'Posting in o/api is off' }, ...told.map(text => ({ kind: 'kept-dropped' as const, text }))] }) },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /Posting in o\/api is off/)).toBeDefined()
  expect(await shown(ui, /Two: no/)).toBeUndefined()
  expect(logged).toEqual(told)
  for (const text of told) expect(s.toasts).not.toContain(text)
})

test('a core error saying the lock is lost closes the answer service too', async ($, on) => {
  // @scenario answer-service: Taking over stops the old session
  const s = session(on, { core: { poll: () => ({ version: 1, ok: false, error: 'another session holds the lock', lock_lost: true }) } })
  await s.start($)
  await s.clock.advance(120_000)
  expect(s.of('poll').length).toBe(1)
  expect(s.toasts.some(t => /took over the answer service/.test(t))).toBe(true)
})

test('reopening lands on the question last on screen', async ($, on) => {
  // @scenario answer-service: Reopening lands on the same question unless it was answered or has a category
  const s = session(on, {
    core: {
      open: () => ({ ...OPENED, screen: 'q2' }),
      poll: () => polled([question('q1', { text: 'First?', asked_at: '2026-10-20T09:00:00Z' }), question('q2', { text: 'Second?', asked_at: '2026-10-20T09:30:00Z' })]),
    },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /Second\?/)).toBeDefined()
  expect(await shown(ui, /2 of 2/)).toBeDefined()
  expect(s.of('screen.set').at(-1)).toMatchObject({ question: 'q2' })
})

test('setup runs in place of the queue on an incomplete configuration, and says why the login is needed', async ($, on) => {
  // @scenario answer-service: Setup opens in place of the queue on an incomplete configuration
  // @scenario answer-service: Setup asks for the GitHub login of a Discord-only person
  const s = session(on, {
    core: {
      open: () => ({ version: 1, ok: true, status: 'setup', notices: [] }),
      'setup.status': () => ({ version: 1, ok: true, complete: false, config: { discord: { relay: 'bot', subscriptions: [{ id: '123' }] } }, checks: [] }),
      'setup.save': req => ({ version: 1, ok: true, complete: false, config: req['config'], checks: [] }),
    },
  })
  await s.start($)
  expect(s.of('poll')).toEqual([])
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /SETUP · THE ANSWER SERVICE · NOT COMPLETE YET/)).toBeDefined()
  expect(await shown(ui, /every answer file, and every miss file but a hash-only one, names you by it/)).toBeDefined()
  expect(await s.enter($, 's')).toContain('needs your GitHub login')
})

test('setup saves the person’s channels and guesses a Linear team’s repositories, then opens the service', async ($, on) => {
  // @scenario answer-service: Setup offers the person's channels
  let complete = false
  const s = session(on, {
    core: {
      open: () => (complete ? OPENED : { version: 1, ok: true, status: 'setup', notices: [] }),
      'setup.status': () => ({ version: 1, ok: true, complete: false, config: { keep: 1 }, checks: [] }),
      'setup.guess-repos': () => ({ version: 1, ok: true, repos: ['o/api'] }),
      'setup.save': req => {
        complete = true
        return { version: 1, ok: true, complete: true, config: req['config'], checks: [] }
      },
    },
  })
  await s.start($)
  await s.enter($, 'login alice')
  await s.enter($, 'relay github answers')
  await s.enter($, 'add github o/api')
  await s.enter($, 'relay linear eng-relay')
  await s.enter($, 'user maya@example.com')
  expect(await s.enter($, 'add linear ENG')).toContain('names o/api')
  // The guess gets the settings on screen, which nothing has saved yet.
  expect(s.of('setup.guess-repos')[0]!['config']).toEqual({
    keep: 1,
    github: { relay: 'answers', subscriptions: ['o/api'] },
    linear: { relay: 'eng-relay', user: 'maya@example.com', subscriptions: [{ id: 'ENG' }] },
  })
  await s.enter($, 's')
  const saved = s.of('setup.save')[0]!
  expect(saved['login']).toBe('alice')
  expect(saved['config']).toEqual({
    keep: 1,
    github: { relay: 'answers', subscriptions: ['o/api'] },
    linear: { relay: 'eng-relay', user: 'maya@example.com', subscriptions: [{ id: 'ENG', repos: ['o/api'] }] },
  })
  expect(s.of('open').length).toBe(2)
  expect(s.of('poll').length).toBe(1)
})

test('a set-aside question the core no longer lists leaves the screen', async ($, on) => {
  // @scenario answer-service: A team the person left is no longer shown
  const q1 = question('q1', { text: 'Should retries back off?\n\n1. Yes\n2. No', state: 'set-aside' })
  const q2 = question('q2', { text: 'Second one?\n\n1. A\n2. B' })
  let qs = [q1, q2]
  const s = session(on, { core: { poll: () => polled(qs) } })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  qs = [q2]
  await s.clock.advance(61_000)
  await s.clock.advance(61_000)
  await s.enter($, '1')
  await ui.redraw()
  expect(await shown(ui, /Should retries back off\?/)).toBeUndefined()
})

test('a question set aside just before its team is hidden leaves the screen', async ($, on) => {
  // @scenario answer-service: A team the person left is no longer shown
  const q1 = question('q1', { text: 'Should retries back off?\n\n1. Yes\n2. No', asked_at: '2026-10-20T09:00:00Z' })
  const q2 = question('q2', { text: 'Second one?\n\n1. A\n2. B', asked_at: '2026-10-20T09:10:00Z' })
  let qs = [q1, q2]
  const s = session(on, { core: { poll: () => polled(qs) } })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  await s.enter($, 'l')
  await s.enter($, 'l')
  expect(s.of('set-aside').length).toBe(1)
  qs = [q2]
  await s.clock.advance(61_000)
  await s.clock.advance(61_000)
  await s.enter($, 'b')
  await ui.redraw()
  expect(await shown(ui, /Should retries back off\?/)).toBeUndefined()
})

test('a set-aside question that comes back raises no alert', async ($, on) => {
  // No scenario: the mod's rule for which questions count as new.
  const q1 = question('q1', { state: 'set-aside', asked_at: '2026-10-20T09:00:00Z' })
  const q2 = question('q2', { asked_at: '2026-10-20T09:10:00Z' })
  let qs = [q1, q2]
  const s = session(on, { core: { poll: () => polled(qs) } })
  await s.start($)
  qs = [q2]
  await s.clock.advance(61_000)
  qs = [q1, q2]
  await s.clock.advance(61_000)
  expect(s.toasts).toEqual([])
})

test('a pending answer the core returns to the queue shows as returned', async ($, on) => {
  // @scenario answer-service: A pending answer returns to the queue once its channel passes its check
  const q2 = question('q2', { asked_at: '2026-10-20T09:10:00Z' })
  const off = { text: 'Yes.', why: 'its channel is off' }
  const back = { text: 'Yes.', why: 'returned to the queue; confirm it again to post it' }
  let qs = [question('q1', { state: 'pending', kept: off, asked_at: '2026-10-20T09:00:00Z' }), q2]
  let why = off.why
  const s = session(on, {
    core: {
      poll: () => polled(qs),
      'pending.list': () => ({ version: 1, ok: true, answers: [{ question: 'q1', text: 'Yes.', why }] }),
    },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /its channel is off/)).toBeDefined()
  qs = [question('q1', { state: 'open', kept: back, asked_at: '2026-10-20T09:00:00Z' }), q2]
  why = back.why
  await s.clock.advance(61_000)
  await ui.redraw()
  expect(await shown(ui, /its channel is off/)).toBeUndefined()
  expect(await shown(ui, /returned to the queue/)).toBeDefined()
  // The summary's list of answers not yet relayed says so too.
  await s.enter($, 'n')
  await s.enter($, 'n')
  await ui.redraw()
  expect(await shown(ui, /NOT YET RELAYED/)).toBeDefined()
  expect(await shown(ui, /its channel is off/)).toBeUndefined()
  // The core makes the answer pending again, as when the person leaves the team.
  qs = [question('q1', { state: 'pending', kept: { text: 'Yes.', why: 'its channel is off or not subscribed here; relay it by hand' }, asked_at: '2026-10-20T09:00:00Z' }), q2]
  await s.clock.advance(61_000)
  await ui.redraw()
  expect(await shown(ui, /returned to the queue/)).toBeUndefined()
  expect(await shown(ui, /relay it by hand/)).toBeDefined()
})

test('an answer kept pending and returned before any poll listed it pending shows as returned', async ($, on) => {
  // @scenario answer-service: A pending answer returns to the queue once its channel passes its check
  let extra = {}
  const s = session(on, {
    core: {
      poll: () => polled([question('q1', { asked_at: '2026-10-20T09:00:00Z', ...extra }), question('q2', { asked_at: '2026-10-20T09:10:00Z' })]),
      preview: () => previewOf('User says: Yes.'),
      post: () => ({ version: 1, ok: true, status: 'pending', warnings: [], why: 'its channel is off here', returns: 'check' }),
    },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  await s.enter($, 'Yes.')
  expect(await s.enter($, 'Yes.')).toContain('Kept pending')
  await s.enter($, 'b')
  await ui.redraw()
  expect(await shown(ui, /its channel is off here/)).toBeDefined()
  extra = { kept: { text: 'Yes.', why: 'returned to the queue; confirm it again to post it' } }
  await s.clock.advance(61_000)
  await ui.redraw()
  expect(await shown(ui, /its channel is off here/)).toBeUndefined()
  expect(await shown(ui, /returned to the queue/)).toBeDefined()
})

test('a returned answer shows as kept when the service opens', async ($, on) => {
  // @scenario answer-service: A returned answer still shows after the service is reopened
  const back = { text: 'My kept words.', why: 'returned to the queue; confirm it again to post it' }
  const s = session(on, {
    core: {
      poll: () => polled([question('q1', { state: 'open', kept: back })]),
      'pending.list': () => ({ version: 1, ok: true, answers: [{ question: 'q1', ...back }] }),
      preview: () => previewOf('User says: My kept words.'),
    },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  await ui.redraw()
  expect(await shown(ui, /Kept pending/)).toBeDefined()
  expect(await shown(ui, /returned to the queue/)).toBeDefined()
  expect(await shown(ui, /My kept words\./)).toBeDefined()
  await s.enter($, 'e')
  await s.enter($, 'e')
  expect(s.filled).toContain('My kept words.')
  await s.enter($, 'My kept words.')
  await s.enter($, 'My kept words.')
  expect(s.of('post').length).toBe(1)
})

for (const [how, keys] of [['with nothing to answer', ['w', 'w', '1']], ['for the inquisitor', ['w', 'w', '2', '4', 'p', 'p']]] as const)
  test(`a returned answer's question can be declined ${how} after the service is reopened`, async ($, on) => {
    // @scenario answer-service: Declining a question drops its kept answer
    const back = { text: 'Yes.', why: 'returned to the queue; confirm it again to post it' }
    const s = session(on, {
      core: {
        poll: () => polled([question('q1', { asker: 'agent', state: 'open', kept: back })]),
        'pending.list': () => ({ version: 1, ok: true, answers: [{ question: 'q1', ...back }] }),
        preview: () => (how === 'with nothing to answer' ? { ...previewOf(''), post: null } : previewOf('Inquisitor: easily reversible.')),
      },
    })
    await s.start($)
    for (const key of keys) await s.enter($, key)
    expect(s.of('post').length).toBe(1)
    expect(s.of('preview').at(-1)).toMatchObject({ action: 'decline' })
  })

test('an answer the core still keeps pending offers no decline', async ($, on) => {
  // @scenario answer-service: A refused answer is kept pending
  const s = session(on, { core: { poll: () => polled([question('q1', { state: 'pending', kept: { text: 'Yes.', why: 'its channel is off' } })]) } })
  await s.start($)
  for (const key of ['w', 'w', '1']) await s.enter($, key)
  expect(s.of('preview').length).toBe(0)
})

test('a returned answer whose question the core stops listing leaves the queue and the list', async ($, on) => {
  // No scenario covers this. The core stops listing a question another person's answer settled.
  const back = { text: 'My kept words.', why: 'returned to the queue; confirm it again to post it' }
  const q2 = question('q2', { asked_at: '2026-10-20T09:10:00Z' })
  let qs = [question('q1', { state: 'open', kept: back, asked_at: '2026-10-20T09:00:00Z' }), q2]
  const s = session(on, {
    core: { poll: () => polled(qs), 'pending.list': () => ({ version: 1, ok: true, answers: [{ question: 'q1', ...back }] }) },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  qs = [q2]
  await s.clock.advance(61_000)
  await ui.redraw()
  expect(await shown(ui, /My kept words/)).toBeUndefined()
  await s.enter($, 'n')
  await ui.redraw()
  expect(await shown(ui, /NOT YET RELAYED/)).toBeUndefined()
})

test('an answer that returns during a session can be declined, until it is pending again', async ($, on) => {
  // @scenario answer-service: Declining a question drops its kept answer
  const at = { asked_at: '2026-10-20T09:00:00Z' }
  const off = question('q1', { ...at, state: 'pending', kept: { text: 'Yes.', why: 'its channel is off' } })
  const back = question('q1', { ...at, state: 'open', kept: { text: 'Yes.', why: 'returned to the queue; confirm it again to post it' } })
  let qs = [off]
  const s = session(on, { core: { poll: () => polled(qs) } })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  const offered = async () => {
    await ui.redraw()
    return !!(await shown(ui, /\(w\)on't answer/))
  }
  expect(await offered()).toBe(false)
  qs = [back]
  await s.clock.advance(61_000)
  expect(await offered()).toBe(true)
  qs = [off]
  await s.clock.advance(61_000)
  expect(await offered()).toBe(false)
})

test('a poll a post ended during does not remove the question the post kept', async ($, on) => {
  // No scenario covers this. The poll read the thread before the post.
  let land: () => void = () => {}
  const held = new Promise<void>(r => {
    land = r
  })
  let polls = 0
  const s = session(on, {
    core: {
      poll: async () => {
        if (++polls !== 2) return polled([question('q1')])
        await held
        return polled([])
      },
      preview: () => previewOf('User says: Yes.'),
      post: () => ({ version: 1, ok: true, status: 'pending', warnings: [], why: 'its channel is off here', returns: 'check' }),
    },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  await s.enter($, 'Yes.')
  const advanced = s.clock.advance(61_000)
  for (let i = 0; i < 50 && polls < 2; i++) await s.clock.settle()
  expect(await s.enter($, 'Yes.')).toContain('Kept pending')
  land()
  await advanced
  await s.enter($, 'b')
  await ui.redraw()
  expect(await shown(ui, /its channel is off here/)).toBeDefined()
})

test('a question whose kept answer is gone shows as open when the core lists it again', async ($, on) => {
  // No scenario covers this. Another person's answer settled the
  // question, the person's held post dropped the kept answer, then the other
  // answer was deleted.
  let qs = [question('q1', { state: 'open', kept: { text: 'Yes.', why: 'returned to the queue; confirm it again to post it' } })]
  const s = session(on, { core: { poll: () => polled(qs) } })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  qs = []
  await s.clock.advance(61_000)
  qs = [question('q1', { state: 'open' })]
  await s.clock.advance(61_000)
  await ui.redraw()
  expect(await shown(ui, /Kept pending/)).toBeUndefined()
})

test('a declined question leaves the list of answers not yet relayed', async ($, on) => {
  // @scenario answer-service: Declining a question drops its kept answer
  const back = { text: 'Yes.', why: 'returned to the queue; confirm it again to post it' }
  const s = session(on, {
    core: {
      poll: () => polled([question('q1', { asked_at: '2026-10-20T09:00:00Z' }), question('q2', { asked_at: '2026-10-20T09:10:00Z' })]),
      'pending.list': () => ({ version: 1, ok: true, answers: [{ question: 'q1', ...back }] }),
      preview: () => ({ ...previewOf(''), post: null }),
    },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  for (const key of ['w', 'w', '1']) await s.enter($, key)
  await s.enter($, 'n')
  await ui.redraw()
  expect(s.of('post').length).toBe(1)
  expect(await shown(ui, /NOT YET RELAYED/)).toBeUndefined()
})

test('a question set aside keeps its answer in the list of answers not yet relayed', async ($, on) => {
  // No scenario says that setting a question aside keeps its answer.
  const back = { text: 'Yes.', why: 'returned to the queue; confirm it again to post it' }
  const s = session(on, {
    core: {
      poll: () => polled([question('q1', { asked_at: '2026-10-20T09:00:00Z' }), question('q2', { asked_at: '2026-10-20T09:10:00Z' })]),
      'pending.list': () => ({ version: 1, ok: true, answers: [{ question: 'q1', ...back }] }),
    },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  await s.enter($, 'l')
  await s.enter($, 'l')
  await s.enter($, 'n')
  await ui.redraw()
  expect(await shown(ui, /NOT YET RELAYED/)).toBeDefined()
})

test('a poll a post ended during does not call its kept answer returned', async ($, on) => {
  // No scenario: the poll lists the question as it was before the post.
  let land: () => void = () => {}
  const held = new Promise<void>(r => {
    land = r
  })
  const qs = [question('q1', { asked_at: '2026-10-20T09:00:00Z' }), question('q2', { asked_at: '2026-10-20T09:10:00Z' })]
  let polls = 0
  const s = session(on, {
    core: {
      poll: async () => {
        if (++polls === 2) await held
        return polled(qs)
      },
      preview: () => previewOf('User says: Yes.'),
      post: () => ({ version: 1, ok: true, status: 'pending', warnings: [], why: 'its channel is off here', returns: 'check' }),
    },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  await s.enter($, 'Yes.')
  const advanced = s.clock.advance(61_000)
  for (let i = 0; i < 50 && polls < 2; i++) await s.clock.settle()
  expect(await s.enter($, 'Yes.')).toContain('Kept pending')
  land()
  await advanced
  await s.enter($, 'b')
  await ui.redraw()
  expect(await shown(ui, /its channel is off here/)).toBeDefined()
})

test('a poll ending after a post does not replace what the post kept with an older kept answer', async ($, on) => {
  // No scenario: the poll lists the question as it was before the post.
  let landPoll: () => void = () => {}
  let landPost: () => void = () => {}
  const pollHeld = new Promise<void>(r => {
    landPoll = r
  })
  const postHeld = new Promise<void>(r => {
    landPost = r
  })
  const q2 = question('q2', { asked_at: '2026-10-20T09:10:00Z' })
  const q1 = (o = {}) => question('q1', { asked_at: '2026-10-20T09:00:00Z', ...o })
  const back = { text: 'Old.', why: 'returned to the queue; confirm it again to post it' }
  let qs = [q1({ state: 'pending', kept: { text: 'Old.', why: 'its channel is off' } }), q2]
  let polls = 0
  const s = session(on, {
    core: {
      poll: async () => {
        if (++polls === 3) await pollHeld
        return polled(qs)
      },
      preview: () => previewOf('User says: New.'),
      post: async () => {
        await postHeld
        return { version: 1, ok: true, status: 'pending', warnings: [], why: 'its channel is off here', returns: 'check' }
      },
    },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  qs = [q1({ kept: back }), q2]
  await s.clock.advance(61_000)
  await s.enter($, 'e')
  await s.enter($, 'e')
  await s.enter($, 'New.')
  const advanced = s.clock.advance(61_000)
  for (let i = 0; i < 50 && polls < 3; i++) await s.clock.settle()
  const posted = s.enter($, 'New.')
  for (let i = 0; i < 50 && !s.of('post').length; i++) await s.clock.settle()
  landPost()
  await posted
  landPoll()
  await advanced
  expect(await posted).toContain('Kept pending')
  await s.enter($, 'b')
  await ui.redraw()
  expect(await shown(ui, /its channel is off here/)).toBeDefined()
  expect(await shown(ui, /returned to the queue/)).toBeUndefined()
})

test('a poll ending inside a post does not show the answer as kept', async ($, on) => {
  // No scenario: the poll lists the question as pending before the post's reply comes.
  let landPost: () => void = () => {}
  const postHeld = new Promise<void>(r => {
    landPost = r
  })
  const why = 'a reply arrived in the thread'
  let qs = [question('q1')]
  const s = session(on, {
    core: {
      poll: () => polled(qs),
      preview: () => previewOf('User says: Maybe.'),
      post: async () => {
        qs = [question('q1', { state: 'pending', kept: { text: 'Maybe.', why } })]
        await postHeld
        return POSTED
      },
    },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  await s.enter($, 'Maybe.')
  const posted = s.enter($, 'Maybe.')
  for (let i = 0; i < 50 && !s.of('post').length; i++) await s.clock.settle()
  await s.clock.advance(61_000)
  await ui.redraw()
  expect(await shown(ui, /Kept pending/)).toBeUndefined()
  landPost()
  await posted
})

test('a returned answer whose question the core sets aside again shows as set aside', async ($, on) => {
  // @scenario answer-service: A question set aside stays at the queue's end
  const back = { text: 'Yes.', why: 'returned to the queue; confirm it again to post it' }
  const q2 = question('q2', { asked_at: '2026-10-20T09:10:00Z' })
  const q1 = (o = {}) => question('q1', { asked_at: '2026-10-20T09:00:00Z', ...o })
  let qs = [q1({ state: 'set-aside', kept: back }), q2]
  const s = session(on, { core: { poll: () => polled(qs), preview: () => previewOf('User says: No.') } })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  qs = [q1({ state: 'pending', kept: { text: 'Yes.', why: 'its channel is off' } }), q2]
  await s.clock.advance(61_000)
  qs = [q1({ state: 'set-aside', kept: back }), q2]
  await s.clock.advance(61_000)
  await ui.redraw()
  expect(await shown(ui, /Kept pending/)).toBeUndefined()
  expect(await s.enter($, 'No.')).toContain('check the preview first')
})

test('a returned answer set aside shows as kept again once the core holds it', async ($, on) => {
  // @scenario answer-service: The person's pending answer in a team they left stays shown
  let qs = [question('q1', { asked_at: '2026-10-20T09:00:00Z' }), question('q2', { asked_at: '2026-10-20T09:10:00Z' })]
  const s = session(on, {
    core: {
      poll: () => polled(qs),
      'pending.list': () => ({ version: 1, ok: true, answers: [{ question: 'q1', text: 'Kept words.', why: 'returned to the queue; confirm it again to post it' }] }),
    },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  await s.enter($, 'l')
  await s.enter($, 'l')
  qs = [{ ...qs[0]!, state: 'pending', kept: { text: 'Kept words.', why: 'its channel is off or not subscribed here; relay it by hand' } }, qs[1]!]
  await s.clock.advance(61_000)
  await s.enter($, 'b')
  await ui.redraw()
  expect(await shown(ui, /Kept pending/)).toBeDefined()
  expect(await shown(ui, /its channel is off/)).toBeDefined()
  await s.enter($, 'd')
  await s.enter($, 'd')
  expect(s.of('pending.drop').length).toBe(1)
})

for (const [status, why] of [['held', 'a reply arrived in the thread'], ['failed', 'the thread could not be read']] as const) {
  test(`a returned answer whose new post is ${status} shows the core's reason`, async ($, on) => {
    // @scenario answer-service: A refused answer is kept pending
    // The band does not say the channel is off.
    const q2 = question('q2', { asked_at: '2026-10-20T09:10:00Z' })
    const q1 = (o = {}) => question('q1', { asked_at: '2026-10-20T09:00:00Z', ...o })
    let qs = [q1({ state: 'pending', kept: { text: 'Yes.', why: 'its channel is off' } }), q2]
    const s = session(on, {
      core: {
        poll: () => polled(qs),
        preview: () => previewOf('User says: Yes!'),
        post: () => {
          qs = [q1({ state: 'pending', kept: { text: 'Yes!', why } }), q2]
          return { version: 1, ok: true, status, warnings: [], why }
        },
      },
    })
    await s.start($)
    const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
    qs = [q1({ kept: { text: 'Yes.', why: 'returned to the queue; confirm it again to post it' } }), q2]
    await s.clock.advance(61_000)
    await s.enter($, 'e')
    await s.enter($, 'e')
    await s.enter($, 'Yes!')
    await s.enter($, 'Yes!')
    expect(s.of('post').length).toBe(1)
    await s.clock.advance(61_000)
    await s.enter($, 'k')
    await ui.redraw()
    expect(await shown(ui, /Kept pending/)).toBeDefined()
    expect(await shown(ui, /its channel is off or not/)).toBeUndefined()
    expect(await shown(ui, new RegExp(why))).toBeDefined()
    await s.enter($, 'e')
    await s.enter($, 'e')
    expect(s.filled.slice(-2)).toContain('Yes!')
  })

  test(`a ${status} answer to a question set aside shows as kept, with its text, after a poll`, async ($, on) => {
    // @scenario answer-service: A refused answer is kept pending
    const q2 = question('q2', { asked_at: '2026-10-20T09:10:00Z' })
    const q1 = (o = {}) => question('q1', { asked_at: '2026-10-20T09:00:00Z', ...o })
    let qs = [q1(), q2]
    const s = session(on, {
      core: {
        poll: () => polled(qs),
        preview: () => previewOf('User says: Maybe.'),
        post: () => {
          qs = [q1({ state: 'pending', kept: { text: 'Maybe.', why } }), q2]
          return { version: 1, ok: true, status, warnings: [], why }
        },
      },
    })
    await s.start($)
    const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
    await s.enter($, 'l')
    await s.enter($, 'l')
    qs = [q1({ state: 'set-aside' }), q2]
    await s.enter($, 'b')
    await s.enter($, 'Maybe.')
    await s.enter($, 'Maybe.')
    expect(s.of('post').length).toBe(1)
    await s.clock.advance(61_000)
    await ui.redraw()
    expect(await shown(ui, /Kept pending/)).toBeDefined()
    await s.enter($, 'e')
    await s.enter($, 'e')
    expect(s.filled).toContain('Maybe.')
  })
}

for (const gap of [-60, 0, 20])
  test(`a posted answer is not shown as kept when a poll that held it ends with the post: gap ${gap}`, async ($, on) => {
    // No scenario: the order in which a poll's reply and a post's reply arrive.
    // The poll lists q1's kept answer as pending, as it was before the post.
    let landPoll: () => void = () => {}
    let landPost: () => void = () => {}
    const heldPoll = new Promise<void>(r => {
      landPoll = r
    })
    const heldPost = new Promise<void>(r => {
      landPost = r
    })
    const q2 = question('q2', { asked_at: '2026-10-20T09:10:00Z' })
    let polls = 0
    const s = session(on, {
      core: {
        poll: async () => {
          if (++polls === 1) return polled([question('q1', { asked_at: '2026-10-20T09:00:00Z' }), q2])
          if (polls === 2) await heldPoll
          return polled([question('q1', { state: 'pending', asked_at: '2026-10-20T09:00:00Z' }), q2])
        },
        preview: () => previewOf('User says: Yes.'),
        post: async () => {
          await heldPost
          return POSTED
        },
      },
    })
    await s.start($)
    const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
    await s.enter($, 'Yes.')
    const advanced = s.clock.advance(61_000)
    for (let i = 0; i < 50 && polls < 2; i++) await s.clock.settle()
    const last = s.enter($, 'Yes.')
    for (let i = 0; i < 50 && s.of('post').length === 0; i++) await s.clock.settle()
    expect(s.of('post').length).toBe(1)
    const [first, second] = gap < 0 ? [landPost, landPoll] : [landPoll, landPost]
    first()
    for (let i = 0; i < Math.abs(gap); i++) await Promise.resolve()
    second()
    await last
    await advanced
    await s.enter($, 'b')
    await ui.redraw()
    expect(await shown(ui, /Kept pending/)).toBeUndefined()
  })

for (const gap of [-40, 0, 24])
  test(`a poll and a post ending together do not call the kept answer returned: gap ${gap}`, async ($, on) => {
    // No scenario: the poll lists the question as it was before the post.
    // A negative gap releases the post first; its size is in promise steps.
    let landPoll: () => void = () => {}
    let landPost: () => void = () => {}
    const heldPoll = new Promise<void>(r => {
      landPoll = r
    })
    const heldPost = new Promise<void>(r => {
      landPost = r
    })
    let polls = 0
    const s = session(on, {
      core: {
        poll: async () => {
          if (++polls === 2) await heldPoll
          return polled([question('q1', { asked_at: '2026-10-20T09:00:00Z' }), question('q2', { asked_at: '2026-10-20T09:10:00Z' })])
        },
        preview: () => previewOf('User says: Yes.'),
        post: async () => {
          await heldPost
          return { version: 1, ok: true, status: 'pending', warnings: [], why: 'its channel is off here', returns: 'check' }
        },
      },
    })
    await s.start($)
    const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
    await s.enter($, 'Yes.')
    const advanced = s.clock.advance(61_000)
    for (let i = 0; i < 50 && polls < 2; i++) await s.clock.settle()
    const last = s.enter($, 'Yes.')
    for (let i = 0; i < 50 && s.of('post').length === 0; i++) await s.clock.settle()
    expect(s.of('post').length).toBe(1)
    const [first, second] = gap < 0 ? [landPost, landPoll] : [landPoll, landPost]
    first()
    for (let i = 0; i < Math.abs(gap); i++) await Promise.resolve()
    second()
    await last
    await advanced
    await s.enter($, 'b')
    await ui.redraw()
    expect(await shown(ui, /its channel is off here/)).toBeDefined()
    expect(await shown(ui, /returned to the queue/)).toBeUndefined()
  })

for (const [deferred, post] of [[true, 'User says: Yes.'], [false, 'User says: Yes.'], [true, null]] as const)
  test(`a question whose post is going out stays when a poll leaves it out${deferred ? ', set aside before' : ''}${post ? '' : ', only logged'}`, async ($, on) => {
    // No scenario: a question whose post is going out stays in the list, so the person can go back to it.
    const q1 = question('q1', { text: 'First one?', asked_at: '2026-10-20T09:00:00Z' })
    const q2 = question('q2', { text: 'Second one?', asked_at: '2026-10-20T09:10:00Z' })
    let land: () => void = () => {}
    const held = new Promise<void>(r => {
      land = r
    })
    let qs = [q1, q2]
    const s = session(on, {
      core: {
        poll: () => polled(qs),
        preview: () => previewOf(post),
        post: async () => {
          await held
          return POSTED
        },
      },
    })
    await s.start($)
    const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
    await s.enter($, 'x')
    if (deferred) {
      await s.enter($, 'l')
      await s.enter($, 'l')
      await s.enter($, 'b')
      await ui.redraw()
    }
    await s.enter($, 'Yes.')
    const last = s.enter($, 'Yes.')
    for (let i = 0; i < 50 && s.of('post').length === 0; i++) await s.clock.settle()
    expect(s.of('post').length).toBe(1)
    qs = [q2]
    await s.clock.advance(61_000)
    land()
    await last
    await s.enter($, 'b')
    await ui.redraw()
    expect(await shown(ui, /First one/)).toBeDefined()
  })

test('a save whose Linear email was not matched says why and stays in setup', async ($, on) => {
  // @scenario answer-service: A Linear email that cannot be matched leaves the saved user unchanged
  let unsaved: string | undefined = 'no Linear user has the email nobody@example.com'
  const s = session(on, {
    core: {
      open: () => ({ version: 1, ok: true, status: 'setup', notices: [] }),
      'setup.status': () => ({ version: 1, ok: true, complete: false, config: {}, checks: [] }),
      'setup.save': () => ({ version: 1, ok: true, complete: true, config: { linear: { relay: 'r', user: 'u-7' } }, checks: [], ...(unsaved ? { unsaved } : {}) }),
    },
  })
  await s.start($)
  const opened = s.of('open').length
  await s.enter($, 'user nobody@example.com')
  const said = await s.enter($, 's')
  expect(said).toContain('nobody@example.com')
  expect(said).toContain('Notice: Saved, but no Linear user has the email')
  expect(s.of('open').length).toBe(opened)
  unsaved = undefined
  await s.enter($, 's')
  // The second save sends the user that stayed saved, not the email.
  expect(s.of('setup.save')[1]!['config']).toEqual({ linear: { relay: 'r', user: 'u-7' } })
  expect(s.of('open').length).toBe(opened + 1)
})

for (const line of ['user maya@example.com', 's', '1', 'r', 'add linear OPS'])
  test(`a setup line typed while a guess runs is refused, and works after it: ${line}`, async ($, on) => {
    // No scenario: setup refuses every line but quit while a guess runs.
    let land: () => void = () => {}
    const held = new Promise<void>(r => {
      land = r
    })
    const s = session(on, {
      core: {
        open: () => ({ version: 1, ok: true, status: 'setup', notices: [] }),
        'setup.status': () => ({ version: 1, ok: true, complete: false, config: {}, checks: [] }),
        'setup.guess-repos': async () => {
          await held
          return { version: 1, ok: true, repos: ['o/api'] }
        },
        'setup.save': req => ({ version: 1, ok: true, complete: false, config: req['config'], checks: [] }),
      },
    })
    await s.start($)
    await s.enter($, 'relay linear r')
    const added = s.enter($, 'add linear ENG')
    for (let i = 0; i < 50 && s.of('setup.guess-repos').length === 0; i++) await s.clock.settle()
    const calls = s.of('setup.save').length + s.of('setup.status').length
    expect(await s.enter($, line)).toContain('Type that again when it is done')
    expect(s.of('setup.save').length + s.of('setup.status').length).toBe(calls)
    expect(s.of('setup.guess-repos').length).toBe(1)
    land()
    expect(await added).toContain('names o/api')
    await s.enter($, 'user maya@example.com')
    await s.enter($, 's')
    expect(s.of('setup.save')[0]!['config']).toEqual({ linear: { relay: 'r', user: 'maya@example.com', subscriptions: [{ id: 'ENG', repos: ['o/api'] }] } })
  })

test('a guess whose reply says the lock is lost says the channel was not added', async ($, on) => {
  // No scenario: setup closed before the guess ended.
  const s = session(on, {
    core: {
      open: () => ({ version: 1, ok: true, status: 'setup', notices: [] }),
      'setup.status': () => ({ version: 1, ok: true, complete: false, config: {}, checks: [] }),
      'setup.guess-repos': () => ({ version: 1, ok: false, error: 'lost', lock_lost: true }),
    },
  })
  await s.start($)
  expect(await s.enter($, 'add linear ENG')).toBe('Setup closed before ENG was added.')
})

test('a refused repository guess shows its reason', async ($, on) => {
  // No scenario: the mod shows why setup could not guess a team's repositories.
  const s = session(on, {
    core: {
      open: () => ({ version: 1, ok: true, status: 'setup', notices: [] }),
      'setup.status': () => ({ version: 1, ok: true, complete: false, config: {}, checks: [] }),
      'setup.guess-repos': () => ({ version: 1, ok: false, error: 'Linear team ENG is not read: setup has no Linear user for you' }),
    },
  })
  await s.start($)
  await s.enter($, 'relay linear eng-relay')
  const said = await s.enter($, 'add linear ENG')
  expect(said).toContain('setup has no Linear user for you')
  expect(said).not.toContain('names no subscribed repository')
})

test('setup runs again on request, showing the saved subscriptions', async ($, on) => {
  // @scenario answer-service: Setup runs again on request
  const s = session(on)
  await s.start($)
  await s.slash($, 'answer', 'setup')
  await s.clock.settle()
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /GITHUB · RELAY ANSWERS/)).toBeDefined()
  expect(await ui.find({ type: 'Text', text: /^o$/ })).toBeDefined()
})

test('setup asked for over an open service keeps the lock refreshed, and leaving releases it', async ($, on) => {
  // @scenario answer-service: A second session is offered the choice
  // Another session meets a live lock, never one left by a session that exited.
  const s = session(on)
  await s.start($)
  await s.slash($, 'answer', 'setup')
  await s.clock.advance(60_000)
  expect(s.of('refresh').length).toBeGreaterThan(0)
  await $.session.end({ sessionId: 'sess-1', reason: 'prompt_input_exit' } as never)
  await s.clock.settle()
  expect(s.of('close').length).toBe(1)
})

test('the tool list the model gets is stripped only in a session holding the marker', async () => {
  // @scenario answer-service: Another mod's tool is stripped at start
  // @scenario answer-service: A session without the marker keeps every tool
  const listed = { value: ['Bash', 'Read', ...OWN].map(info) }
  expect(stripListed(listed, true).value?.map(t => t.name)).toEqual(['Read', ...OWN])
  expect(stripListed(listed, false).value?.map(t => t.name)).toEqual(['Bash', 'Read', ...OWN])
})

test('setup refuses a channel added twice, sets a team\'s repositories, and removes a channel by its number', async () => {
  // @scenario answer-service: Setup runs again on request
  let config: Record<string, unknown> = {}
  const line = (text: string) => {
    const it = setupIntent(text, channelsOf(config), false)
    if (it.kind === 'refused') return it.why
    config = applySetup(config, it, channelsOf(config))
    return it.kind
  }
  expect(line('add github o/api')).toBe('add')
  expect(line('add github o/api')).toContain('already a channel')
  expect(line('add github o/web')).toBe('add')
  expect(line('add linear ENG')).toBe('add')
  expect(line('repos ENG o/web')).toBe('repos')
  expect(line('repos o/api o/web')).toContain('not a Linear team or Discord channel')
  expect(line('1')).toBe('remove')
  expect(config).toEqual({ github: { subscriptions: ['o/web'] }, linear: { subscriptions: [{ id: 'ENG', repos: ['o/web'] }] } })
})

test('reopening lands on the oldest question when it was last on screen', async ($, on) => {
  // @scenario answer-service: Reopening lands on the same question unless it was answered or has a category
  const qs = [question('q1', { text: 'First?', asked_at: '2026-10-20T09:00:00Z' }), question('q2', { text: 'Second?', asked_at: '2026-10-20T09:30:00Z' })]
  let screen = 'q2'
  const s = session(on, { core: { open: () => ({ ...OPENED, screen }), poll: () => polled(qs) } })
  await s.start($)
  await s.slash($, 'answer')
  await s.clock.settle()
  screen = 'q1'
  await s.slash($, 'answer')
  await s.clock.settle()
  expect(s.of('screen.set').at(-1)).toMatchObject({ question: 'q1' })
})

test('a tool another mod adds back while the lock is shown names the tool at once', async ($, on) => {
  // @scenario answer-service: A tool another mod adds back keeps the answer service closed
  const s = session(on, { core: { open: () => ({ version: 1, ok: true, status: 'locked', lock: { session_id: 'sess-0', session_name: 'Answers', started: '2026-10-20T09:00:00Z', refreshed: '2026-10-20T09:30:00Z' }, notices: [] }) } })
  await s.start($)
  await $.tool.offer({ tool: 'mcp__other__sneak', provider: OTHER, for: 'list' })
  await s.clock.settle()
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /DID NOT OPEN/)).toBeDefined()
  expect(await shown(ui, /mcp__other__sneak comes from the mod or MCP server `other`/)).toBeDefined()
})

test('setup asked for twice over an open service keeps the lock, and b goes back to the questions', async ($, on) => {
  // @scenario answer-service: Setup runs again on request
  const s = session(on)
  await s.start($)
  await s.slash($, 'answer', 'setup')
  await s.clock.settle()
  await s.slash($, 'answer', 'setup')
  await s.clock.settle()
  await s.clock.advance(60_000)
  expect(s.of('refresh').length).toBeGreaterThan(0)
  expect(await s.enter($, 'b')).toContain('Back to the questions')
})

test('after a hot reload the open answer service refreshes its lock and polls again, announcing what it finds', async ($, on) => {
  // @scenario answer-service: An idle answer service keeps its lock fresh
  // A hot reload ends the old copy's timers: a wait it started before the reload never resolves.
  let copy = 0
  const old = async <T,>(next: () => Promise<T>): Promise<T> => {
    const mine = copy
    const done = await next()
    return mine === copy ? done : new Promise<never>(() => undefined)
  }
  on('clock.every', { ms: 30_000 }, (_, e, next) => old(() => next(e)))
  on('clock.after', { ms: 60_000 }, (_, e, next) => old(() => next(e)))
  const s = session(on, { core: { poll: () => polled(copy ? [question('q9', { asked_by: 'dev' })] : []) } })
  await s.start($)
  copy++
  const r0 = s.of('refresh').length
  await s.clock.advance(65_000)
  expect(s.of('refresh').length).toBe(r0)
  // The reload raises session.start again, while the open status survives it.
  await s.start($)
  expect(s.toasts.some(t => /New question: dev asks/.test(t))).toBe(true)
  const refreshes = s.of('refresh').length
  const polls = s.of('poll').length
  await s.clock.advance(60_000)
  expect(s.of('refresh').length).toBeGreaterThanOrEqual(refreshes + 2)
  expect(s.of('poll').length).toBeGreaterThan(polls)
  expect(s.of('open').length).toBe(1)
})

test('a hot reload keeps a service the person closed closed', async ($, on) => {
  // @scenario answer-service: Nothing polls without an open answer service
  const s = session(on)
  await s.start($)
  await s.slash($, 'answer')
  await s.clock.settle()
  const polls = s.of('poll').length
  await s.start($)
  await s.clock.advance(120_000)
  expect(s.of('open').length).toBe(1)
  expect(s.of('poll').length).toBe(polls)
})

test('a hot reload keeps setup asked for over the open service on screen, its lock still refreshed', async ($, on) => {
  // @scenario answer-service: Setup runs again on request
  const s = session(on)
  await s.start($)
  await s.slash($, 'answer', 'setup')
  await s.clock.settle()
  await s.start($)
  const refreshes = s.of('refresh').length
  await s.clock.advance(60_000)
  expect(s.of('open').length).toBe(1)
  expect(s.of('refresh').length).toBeGreaterThan(refreshes)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /SETUP · THE ANSWER SERVICE/)).toBeDefined()
})

test('setup offers channels, and takes a Linear email or a Discord user id as the person\'s user', async ($, on) => {
  // @scenario answer-service: Setup offers the person's channels
  const s = session(on, {
    core: {
      open: () => ({ version: 1, ok: true, status: 'setup', notices: [] }),
      'setup.status': () => ({
        version: 1,
        ok: true,
        complete: false,
        config: { linear: { relay: 'eng-relay', subscriptions: [] } },
        checks: [],
        candidates: [
          { surface: 'github', id: 'o/api', name: 'o/api', subscribed: false },
          { surface: 'linear', id: 'ENG', name: 'Engineering', subscribed: false },
        ],
      }),
      'setup.save': req => ({ version: 1, ok: true, complete: false, config: req['config'], checks: [] }),
    },
  })
  await s.start($)
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  // Each line sits under its own surface's heading, and nowhere else: GitHub, then Linear, then Discord.
  const lines = ((await ui.findAll({ type: 'Text' })) as { text?: string }[]).map(t => t.text ?? '')
  const at = (re: RegExp) => lines.flatMap((t, i) => (re.test(t) ? [i] : []))
  const [github, linear, discord] = [at(/^GITHUB · RELAY/)[0]!, at(/^LINEAR · RELAY/)[0]!, at(/^DISCORD · RELAY/)[0]!]
  const within = (re: RegExp, from: number, to: number) => {
    const found = at(re)
    expect(found.length).toBeGreaterThan(0)
    expect(found.every(i => i > from && i < to)).toBe(true)
  }
  within(/add github o\/api/, github, linear)
  within(/add linear ENG/, linear, discord)
  await s.enter($, 'user maya@example.com')
  await s.enter($, 'user 222')
  await s.enter($, 's')
  const saved = s.of('setup.save').at(-1)!['config'] as Record<string, Record<string, unknown>>
  expect([saved['linear']!['user'], saved['discord']!['user']]).toEqual(['maya@example.com', '222'])
  expect(await s.enter($, 'user maya')).toContain('Linear email')
})

test('setup shows a relay check\'s warning under its result, and the check still passes', async ($, on) => {
  // @scenario answer-service: Setup shows the warnings a relay's check returns
  const warning = 'maya-relay-acme uses the relay\'s App, so it counts as a relay identity'
  const s = session(on, {
    core: {
      open: () => ({ version: 1, ok: true, status: 'setup', notices: [] }),
      'setup.status': () => ({
        version: 1,
        ok: true,
        complete: false,
        config: { github: { relay: 'maya-relay', subscriptions: [] } },
        checks: [{ surface: 'github', name: 'github relay maya-relay passes its check', ok: true, warnings: [warning] }],
      }),
    },
  })
  await s.start($)
  // The GitHub, Linear and Discord sections always show, so the Checks section
  // below them needs a taller band than BAND's 15 rows to be on screen.
  const tall = { ...BAND.props, maxRows: 35, scroll: { offset: 0, bodyRows: 34 } }
  const ui = await $.ui.mount({ ...BAND, props: tall, viewport: { ...BAND.viewport, rows: 60 }, surface: 'terminal' })
  const lines = ((await ui.findAll({ type: 'Text' })) as { text?: string }[]).map(t => t.text ?? '')
  const check = lines.findIndex(t => /github relay maya-relay passes its check/.test(t))
  const warned = lines.findIndex(t => t.includes('⚠ maya-relay-acme uses the relay'))
  expect(check).toBeGreaterThan(-1)
  expect(warned).toBeGreaterThan(check)
  expect(lines.slice(check, warned).join(' ')).not.toContain('not checked')
})

test('taking the service back onto another question closes the picking screen', async ($, on) => {
  // No scenario covers this case. It checks the answer-service requirement *The person can pick another place in the preview*: the picking screen belongs to the question it was opened on, so a takeover that shows another question shows that question and no picking screen, even though that question's place is not fixed (a later test covers a fixed one).
  const AGENT_Q = 'Should retries back off?\n\n1. Yes, exponentially: calls spread out under load\n2. No, retry at once: simpler'
  const q1 = question('q1', { text: AGENT_Q, asked_at: '2026-10-20T09:00:00Z' })
  const q2 = question('q2', { text: 'Second one?\n\n1. A\n2. B', asked_at: '2026-10-20T09:30:00Z' })
  let mode: 'ok' | 'lost' | 'locked' = 'ok'
  const s = session(on, {
    core: {
      open: req => (req['takeover'] === true ? { ...OPENED, screen: 'q2' } : mode === 'locked' ? { version: 1, ok: true, status: 'locked', lock: { session_id: 'sess-0', session_name: 'Answers', started: 'x', refreshed: 'y' }, notices: [] } : OPENED),
      poll: () => (mode === 'lost' ? { version: 1, ok: false, error: 'another session holds the lock', lock_lost: true } : polled([q1, q2])),
    },
  })
  await s.start($)
  await s.enter($, 's')
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /WHERE SHOULD THE ANSWER BE RECORDED\?/)).toBeDefined()
  mode = 'lost'
  await s.clock.advance(61_000)
  mode = 'locked'
  await s.slash($, 'answer')
  await s.clock.settle()
  mode = 'ok'
  await s.enter($, 't')
  await ui.redraw()
  expect(await shown(ui, /Second one\?/)).toBeDefined()
  expect(await shown(ui, /WHERE SHOULD THE ANSWER BE RECORDED\?/)).toBeUndefined()
})

test('a second takeover back onto the question the picking screen was opened on keeps it closed', async ($, on) => {
  // No scenario covers this case. It checks the answer-service requirement *The person can pick another place in the preview*: the picking screen closes when the service reopens on another question, so a second takeover, back onto the first question, shows that question and no picking screen.
  const AGENT_Q = 'Should retries back off?\n\n1. Yes, exponentially: calls spread out under load\n2. No, retry at once: simpler'
  const q1 = question('q1', { text: AGENT_Q, asked_at: '2026-10-20T09:00:00Z' })
  const q2 = question('q2', { text: 'Second one?\n\n1. A\n2. B', asked_at: '2026-10-20T09:30:00Z' })
  let mode: 'ok' | 'lost' | 'locked' = 'ok'
  let screen = 'q2'
  const s = session(on, {
    core: {
      open: req => (req['takeover'] === true ? { ...OPENED, screen } : mode === 'locked' ? { version: 1, ok: true, status: 'locked', lock: { session_id: 'sess-0', session_name: 'Answers', started: 'x', refreshed: 'y' }, notices: [] } : OPENED),
      poll: () => (mode === 'lost' ? { version: 1, ok: false, error: 'another session holds the lock', lock_lost: true } : polled([q1, q2])),
    },
  })
  await s.start($)
  await s.enter($, 's')
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /WHERE SHOULD THE ANSWER BE RECORDED\?/)).toBeDefined()
  for (const next of ['q2', 'q1']) {
    screen = next
    mode = 'lost'
    await s.clock.advance(61_000)
    mode = 'locked'
    await s.slash($, 'answer')
    await s.clock.settle()
    mode = 'ok'
    await s.enter($, 't')
  }
  await ui.redraw()
  expect(await shown(ui, /Should retries back off\?/)).toBeDefined()
  expect(await shown(ui, /WHERE SHOULD THE ANSWER BE RECORDED\?/)).toBeUndefined()
})

test('a second takeover back onto the first question keeps the picking screen closed even when the polls fail', async ($, on) => {
  // No scenario covers this case. It checks the answer-service requirement *The person can pick another place in the preview*: a reopened service that shows another question closes the picking screen without waiting for a poll, so it stays closed when every poll after the takeover fails.
  const q1 = question('q1', { text: 'Should retries back off?\n\n1. Yes\n2. No', asked_at: '2026-10-20T09:00:00Z' })
  const q2 = question('q2', { text: 'Second one?\n\n1. A\n2. B', asked_at: '2026-10-20T09:30:00Z' })
  let mode: 'ok' | 'lost' | 'locked' | 'fail' = 'ok'
  let screen = 'q2'
  const s = session(on, {
    core: {
      open: req => (req['takeover'] === true ? { ...OPENED, screen } : mode === 'locked' ? { version: 1, ok: true, status: 'locked', lock: { session_id: 'sess-0', session_name: 'Answers', started: 'x', refreshed: 'y' }, notices: [] } : OPENED),
      poll: () => (mode === 'lost' ? { version: 1, ok: false, error: 'another session holds the lock', lock_lost: true } : mode === 'fail' ? { version: 1, ok: false, error: 'network down' } : polled([q1, q2])),
    },
  })
  await s.start($)
  await s.enter($, 's')
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /WHERE SHOULD THE ANSWER BE RECORDED\?/)).toBeDefined()
  for (const next of ['q2', 'q1']) {
    screen = next
    mode = 'lost'
    await s.clock.advance(61_000)
    mode = 'locked'
    await s.slash($, 'answer')
    await s.clock.settle()
    mode = 'fail'
    await s.enter($, 't')
  }
  await ui.redraw()
  expect(await shown(ui, /Should retries back off\?/)).toBeDefined()
  expect(await shown(ui, /WHERE SHOULD THE ANSWER BE RECORDED\?/)).toBeUndefined()
})

test('a poll that drops the question then brings it back under the cursor keeps the picking screen closed', async ($, on) => {
  // No scenario covers this case. It checks the answer-service requirement *The person can pick another place in the preview*: a poll that shows another question closes the picking screen, so it stays closed when a later poll puts the first question back on screen.
  const q1 = question('q1', { text: 'Should retries back off?\n\n1. Yes\n2. No', asked_at: '2026-10-20T09:00:00Z' })
  const q2 = question('q2', { text: 'Second one?\n\n1. A\n2. B', asked_at: '2026-10-20T09:30:00Z' })
  let qs = [q1, q2]
  const s = session(on, { core: { poll: () => polled(qs) } })
  await s.start($)
  await s.enter($, 's')
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /WHERE SHOULD THE ANSWER BE RECORDED\?/)).toBeDefined()
  qs = [q2]
  await s.clock.advance(61_000)
  await ui.redraw()
  expect(await shown(ui, /WHERE SHOULD THE ANSWER BE RECORDED\?/)).toBeUndefined()
  qs = [q1]
  await s.clock.advance(61_000)
  await ui.redraw()
  expect(await shown(ui, /Should retries back off\?/)).toBeDefined()
  expect(await shown(ui, /WHERE SHOULD THE ANSWER BE RECORDED\?/)).toBeUndefined()
})

test('taking the service back onto a question whose place is fixed shows no picking screen', async ($, on) => {
  // No scenario covers this case. It checks the answer-service requirement *The person can pick another place in the preview*, which offers no pick while the place is fixed: a takeover shows q2 only after the poll that fixed q2's place has run, and q2 still shows no picking screen.
  const AGENT_Q = 'Should retries back off?\n\n1. Yes, exponentially: calls spread out under load\n2. No, retry at once: simpler'
  const q1 = question('q1', { text: AGENT_Q, asked_at: '2026-10-20T09:00:00Z' })
  const q2 = question('q2', { text: 'Second one?\n\n1. A\n2. B', asked_at: '2026-10-20T09:30:00Z' })
  let mode: 'ok' | 'lost' | 'locked' = 'ok'
  const s = session(on, {
    core: {
      open: req => (req['takeover'] === true ? { ...OPENED, screen: 'q2' } : mode === 'locked' ? { version: 1, ok: true, status: 'locked', lock: { session_id: 'sess-0', session_name: 'Answers', started: 'x', refreshed: 'y' }, notices: [] } : OPENED),
      poll: () => (mode === 'lost' ? { version: 1, ok: false, error: 'another session holds the lock', lock_lost: true } : polled([q1, q2], { judge: [{ message: 'm9', turn: 1, text: 'x', needs_place: true, needs_place_sure: false, places: ['o/api', 'o/web'], defaults: [], person_question: false }] })),
    },
  })
  await s.start($)
  await s.enter($, 's')
  const ui = await $.ui.mount({ ...BAND, surface: 'terminal' })
  expect(await shown(ui, /WHERE SHOULD THE ANSWER BE RECORDED\?/)).toBeDefined()
  mode = 'lost'
  await s.clock.advance(61_000)
  expect(s.toasts.some(t => /took over/.test(t))).toBe(true)
  mode = 'locked'
  q2['place_fixed'] = true
  await s.slash($, 'answer')
  await s.clock.settle()
  mode = 'ok'
  await s.enter($, 't')
  await ui.redraw()
  expect(await shown(ui, /WHERE SHOULD THE ANSWER BE RECORDED\?/)).toBeUndefined()
})
