// Setup, in the band in place of the queue: the configuration as the core
// reads it, changed by lines typed in the prompt box, saved by the core.
import { atom, update } from 'claude-code'
import type { EngineInterface } from 'claude-code'

import type { SetupCheck, SetupStatusResponse, Surface } from './core-protocol'
import { ask } from './service-core'
import { INITIAL } from './state'

const flashAtom = atom({ plugin: 'inquisitor-answer-mod', key: 'flash' } as const, INITIAL.flash)
const serviceAtom = atom({ plugin: 'inquisitor-answer-mod', key: 'service' } as const, INITIAL.service)

export const SURFACES: readonly Surface[] = ['github', 'linear', 'discord']

/** One subscription, numbered across the surfaces as setup lists them. */
export type Channel = { surface: Surface; id: string; repos?: string[] }

const isRecord = (v: unknown): v is Record<string, unknown> => typeof v === 'object' && v !== null && !Array.isArray(v)

/** A surface's object in the answer_service section, or an empty one. */
export function surfaceOf(config: Record<string, unknown>, surface: Surface): Record<string, unknown> {
  const entry = config[surface]
  return isRecord(entry) ? entry : {}
}

/** Every subscription in the configuration, in setup's order. */
export function channelsOf(config: Record<string, unknown>): Channel[] {
  return SURFACES.flatMap(surface => {
    const subs = surfaceOf(config, surface)['subscriptions']
    if (!Array.isArray(subs)) return []
    return subs.flatMap((s): Channel[] => {
      if (typeof s === 'string') return [{ surface, id: s }]
      if (isRecord(s) && typeof s['id'] === 'string') {
        const repos = Array.isArray(s['repos']) ? s['repos'].filter((r): r is string => typeof r === 'string') : undefined
        return [{ surface, id: s['id'], ...(repos ? { repos } : {}) }]
      }
      return []
    })
  })
}

/** The configuration with one surface's object changed by `fn`, every other key kept. */
function withSurface(config: Record<string, unknown>, surface: Surface, fn: (entry: Record<string, unknown>) => Record<string, unknown>): Record<string, unknown> {
  return { ...config, [surface]: fn(surfaceOf(config, surface)) }
}

function subsOf(entry: Record<string, unknown>): unknown[] {
  return Array.isArray(entry['subscriptions']) ? entry['subscriptions'] : []
}

/** The check setup shows beside a channel, if any. */
export const checkOf = (checks: readonly SetupCheck[], c: Channel) => checks.find(k => k.surface === c.surface && k.channel === c.id)

/** What a line typed in setup does. */
export type SetupIntent =
  | { kind: 'login'; login: string }
  | { kind: 'relay'; surface: Surface; name: string }
  | { kind: 'add'; surface: Surface; id: string }
  | { kind: 'remove'; index: number }
  | { kind: 'repos'; id: string; repos: string[] }
  | { kind: 'user'; surface: 'linear' | 'discord'; id: string }
  | { kind: 'lore'; repository: string; path: string; serves: string[] }
  | { kind: 'save' }
  | { kind: 'recheck' }
  | { kind: 'back' }
  | { kind: 'quit' }
  | { kind: 'refused'; why: string }
  | { kind: 'none' }

const REPO = /^[A-Za-z0-9][\w.-]*(\/[\w.-]+)?$/

export const SETUP_HELP =
  'Type a line, then ⏎: login <your GitHub login> · relay github|linear|discord <identity> · add github <owner or owner/repo> · add linear <team key> · add discord <channel id> · user <your Discord user id or Linear email> · repos <team or channel> <owner/repo …|none> · lore <owner/repo> <clone path> <owner …> · a number removes that channel.'

export function setupIntent(draft: string, channels: readonly Channel[], back: boolean): SetupIntent {
  const text = draft.trim()
  if (!text) return { kind: 'none' }
  const lower = text.toLowerCase()
  if (lower === 's') return { kind: 'save' }
  if (lower === 'r') return { kind: 'recheck' }
  if (lower === 'q') return { kind: 'quit' }
  if (lower === 'b' && back) return { kind: 'back' }
  if (/^\d+$/.test(text)) {
    const index = Number(text) - 1
    return channels[index] ? { kind: 'remove', index } : { kind: 'refused', why: `There is no channel ${text}.` }
  }
  const [word = '', ...rest] = text.split(/\s+/)
  const surface = (s: string | undefined): Surface | undefined => SURFACES.find(x => x === s?.toLowerCase())
  switch (word.toLowerCase()) {
    case 'login':
      return rest.length === 1 && /^[A-Za-z0-9-]+$/.test(rest[0]!) ? { kind: 'login', login: rest[0]! } : { kind: 'refused', why: 'login takes your GitHub login, one word.' }
    case 'relay': {
      const s = surface(rest[0])
      return s && rest.length === 2 ? { kind: 'relay', surface: s, name: rest[1]! } : { kind: 'refused', why: 'relay takes a surface, github, linear or discord, and the identity its skill posts as.' }
    }
    case 'add': {
      const s = surface(rest[0])
      const id = rest[1]
      if (!s || rest.length !== 2 || !id) return { kind: 'refused', why: 'add takes a surface and one channel: add github o/api, add linear ENG, add discord 1234.' }
      if (s === 'github' && !REPO.test(id)) return { kind: 'refused', why: 'A GitHub channel is an owner, or owner/repo.' }
      if (channels.some(c => c.surface === s && c.id === id)) return { kind: 'refused', why: `${id} is already a channel.` }
      return { kind: 'add', surface: s, id }
    }
    case 'repos': {
      const [id, ...repos] = rest
      if (!id || !repos.length) return { kind: 'refused', why: 'repos takes a team or channel, then its repositories, or none.' }
      if (!channels.some(c => c.surface !== 'github' && c.id === id)) return { kind: 'refused', why: `${id} is not a Linear team or Discord channel here.` }
      if (repos.length === 1 && repos[0]!.toLowerCase() === 'none') return { kind: 'repos', id, repos: [] }
      return repos.every(r => /^[\w.-]+\/[\w.-]+$/.test(r)) ? { kind: 'repos', id, repos } : { kind: 'refused', why: 'Each repository is owner/repo.' }
    }
    case 'user':
      if (rest.length === 1 && /^\d+$/.test(rest[0]!)) return { kind: 'user', surface: 'discord', id: rest[0]! }
      if (rest.length === 1 && /^[^@\s]+@[^@\s]+$/.test(rest[0]!)) return { kind: 'user', surface: 'linear', id: rest[0]! }
      return { kind: 'refused', why: 'user takes your Discord user id, a number, or your Linear email, which setup turns into your Linear user id when it saves.' }
    case 'lore': {
      const [repository, path, ...serves] = rest
      if (!repository || !/^[\w.-]+\/[\w.-]+$/.test(repository) || !path || !serves.length) return { kind: 'refused', why: 'lore takes the repository to create, owner/repo, its clone path, and the owners or repositories it serves.' }
      return { kind: 'lore', repository, path, serves }
    }
  }
  return { kind: 'refused', why: `${word} is not a setup line: ${SETUP_HELP}` }
}

/** The configuration a setup line leaves. */
export function applySetup(config: Record<string, unknown>, it: SetupIntent, channels: readonly Channel[]): Record<string, unknown> {
  switch (it.kind) {
    case 'relay':
      return withSurface(config, it.surface, e => ({ ...e, relay: it.name }))
    case 'add':
      return withSurface(config, it.surface, e => ({ ...e, subscriptions: [...subsOf(e), it.surface === 'github' ? it.id : { id: it.id }] }))
    case 'remove': {
      const c = channels[it.index]
      if (!c) return config
      return withSurface(config, c.surface, e => ({
        ...e,
        subscriptions: subsOf(e).filter(s => (typeof s === 'string' ? s : isRecord(s) ? s['id'] : undefined) !== c.id),
      }))
    }
    case 'repos': {
      const c = channels.find(x => x.surface !== 'github' && x.id === it.id)
      if (!c) return config
      return withSurface(config, c.surface, e => ({
        ...e,
        subscriptions: subsOf(e).map(s => (isRecord(s) && s['id'] === it.id ? { ...s, repos: it.repos } : s)),
      }))
    }
    case 'user':
      return withSurface(config, it.surface, e => ({ ...e, user: it.id }))
  }
  return config
}

/** The setup on screen, or undefined. */
async function current($: EngineInterface): Promise<{ setup: SetupStatusResponse; back: boolean; login?: string } | undefined> {
  // Once a call has read the setup, its later reads give that same value; an update gives the latest.
  const s = await update($, serviceAtom, v => v)
  return s.status === 'setup' && s.setup ? { setup: s.setup, back: s.back, ...(s.login ? { login: s.login } : {}) } : undefined
}

async function put($: EngineInterface, setup: SetupStatusResponse, extra: { login?: string } = {}): Promise<void> {
  await update($, serviceAtom, s => (s.status === 'setup' ? { ...s, setup, ...extra } : s))
}

/** The channel whose repositories are being guessed, or undefined when no guess is running. */
let guessing: string | undefined

/** Asks the core for the configuration and its check results again; on success, shows them. */
async function recheck($: EngineInterface): Promise<string> {
  const res = await ask($, { command: 'setup.status', session_id: await $.session.id() })
  const note = res.ok ? 'Checked again.' : `Setup could not read the configuration: ${res.error}`
  if (res.ok) await put($, res)
  // If the person has opened the queue meanwhile, this note would replace the queue's own line. put does nothing then.
  if ((await update($, serviceAtom, v => v)).status === 'setup') await update($, flashAtom, () => note)
  return note
}

/** Does a setup line; returns what it did. `reopen` opens the service once setup is complete. */
export async function enterSetup($: EngineInterface, draft: string, reopen: () => Promise<void>, quit: () => Promise<string>): Promise<string> {
  const now = await current($)
  const channels = now ? channelsOf(now.setup.config) : []
  const it = setupIntent(draft, channels, now?.back ?? false)
  if (!now && it.kind !== 'recheck') return 'Setup could not read the configuration: r and Enter read it again.'
  const say = async (note: string) => {
    await update($, flashAtom, () => note)
    return note
  }
  // A finished guess puts the settings it started from, with its result, back on
  // screen, which would lose a change made meanwhile. For simplicity every line
  // but quit is refused, even one that changes nothing.
  if (guessing && it.kind !== 'quit') return say(`Reading the history of ${guessing} to guess its repositories. Type that again when it is done.`)
  if (it.kind === 'recheck' || !now) return recheck($)
  switch (it.kind) {
    case 'none':
      return say(SETUP_HELP)
    case 'refused':
      return say(it.why)
    case 'quit':
      return quit()
    case 'back':
      await reopen()
      return 'Back to the questions'
    case 'login':
      await put($, now.setup, { login: it.login })
      return say(`Your GitHub login: ${it.login}. (s)ave keeps it.`)
    case 'lore': {
      const res = await ask($, { command: 'setup.create-lore', session_id: await $.session.id(), repository: it.repository, path: it.path, serves: it.serves })
      return say(res.ok ? `Created ${it.repository}, cloned it to ${it.path}, and added it to your lore repositories.` : `Not created: ${res.error}`)
    }
    case 'save': {
      const res = await ask($, {
        command: 'setup.save',
        session_id: await $.session.id(),
        config: now.setup.config,
        ...(now.login ? { login: now.login } : {}),
      })
      if (!res.ok) return say(`Not saved: ${res.error}`)
      const { unsaved, ...saved } = res
      await put($, saved)
      // Stays in setup, where the person can read why and give the email again.
      if (unsaved) return say(`Notice: Saved, but ${unsaved}`)
      if (!res.complete) return say('Saved. Setup is not complete yet: it needs your GitHub login and a surface with both a relay and a channel.')
      await reopen()
      return 'Saved. The answer service opens.'
    }
    case 'add': {
      let config = applySetup(now.setup.config, it, channels)
      let note = `Added ${it.id} on ${it.surface}. (s)ave keeps it.`
      if (it.surface !== 'github') {
        const session_id = await $.session.id()
        guessing = it.id
        const guess = await ask($, { command: 'setup.guess-repos', session_id, surface: it.surface, channel: it.id, config }).finally(() => {
          guessing = undefined
        })
        if (!(await current($))) return say(`Setup closed before ${it.id} was added.`)
        if (!guess.ok) {
          note = `Added ${it.id}, but its repositories could not be guessed: ${guess.error}. Type repos ${it.id} owner/repo …, or repos ${it.id} none.`
        } else if (guess.repos.length) {
          config = applySetup(config, { kind: 'repos', id: it.id, repos: guess.repos }, channelsOf(config))
          note = `Added ${it.id}: its history names ${guess.repos.join(', ')}, so its questions are placed there. (s)ave keeps it.`
        } else {
          note = `Added ${it.id}: its history names no subscribed repository. Which does it concern? Type repos ${it.id} owner/repo …, or repos ${it.id} none.`
        }
      }
      await put($, { ...now.setup, config })
      return say(note)
    }
    case 'remove':
    case 'relay':
    case 'repos':
    case 'user': {
      await put($, { ...now.setup, config: applySetup(now.setup.config, it, channels) })
      return say('Changed. (s)ave keeps it.')
    }
  }
}
