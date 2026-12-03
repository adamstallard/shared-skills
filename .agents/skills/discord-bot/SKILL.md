---
name: discord-bot
description: >-
  Post to, read, edit and delete messages in Discord channels and threads as a
  bot account, and start threads. Use when the user asks to post or reply on
  Discord, check what was said in a Discord channel, tell the team something
  on Discord, or follow up in a Discord thread; and when a Discord message you
  read needs an answer; and when the user wants to add the bot to a server or
  asks for its invite link. Not for Discord direct messages or voice.
---

# Discord as a bot

`scripts/discord_bot.py` acts on Discord as one bot account. Each run makes its
API calls, prints one JSON object, and exits. `"ok": true` means it worked;
`"ok": false` carries an `error` to read and act on.

```bash
D=~/.agents/skills/discord-bot/scripts/discord_bot.py   # or ~/.claude/skills/...
```

## Start with `check`

Run it once per session, before posting:

```bash
python3 $D check
```

It reports the bot's name and user id, its servers, its default channel and what the bot may
do there, whether `@name` mentions work, whether it can read what other people
write (`messageContent`), and two things from the bot's configuration that you
need:

- **`channels`**: what each channel is for. Post where it says, not where it is convenient.
- **`people`**: who is who, by Discord handle. Use these to tag people.

`"messageContent": false` means the bot lacks Discord's Message Content intent,
so Discord removes the text from other people's messages and `read` leaves
them out; tell the user, and point them at the README's setup step 1.3, which
turns the intent on. `null` means
`check` couldn't read the setting from Discord; `messageContentError` says why.

`check` can succeed while `servers` or `defaultChannel` holds
`{"ok": false, "error": ...}`. Give the user that error: it names the fix, such
as the `invite-url` command to run or the config value to correct. When
`defaultChannel` holds it, the bot can't post to its default channel yet.

If it fails with "no bot token", the bot has no token on this machine. Give the
user the command that stores one, with their identity in place of `<name>` and
the path `$D` holds in place of the example's:

```
python3 ~/.claude/skills/discord-bot/scripts/discord_bot.py --identity <name> store-token
```

Tell them to run it in a separate terminal window, not with Claude Code's `!`
prefix: a command run through `!` has no terminal to read hidden input from,
so `store-token` refuses to run there. The command prompts for the token without
echoing it and checks it with Discord. Once they say it's done, run `check`.
Never ask for the token, read it or type it yourself. If the user says they
haven't created the bot yet, point them at the README's setup instead.

## Which bot

`--identity <name>`, else `$DISCORD_BOT_IDENTITY`, else `default`. A machine with
several bots, one per project or team, sets `DISCORD_BOT_IDENTITY` per project.
Use the identity you are given; never switch to another one to get around a
refusal. A token in the environment belongs only to `$DISCORD_BOT_IDENTITY`'s
bot, or `default`'s when that is unset; any other identity uses its own
keychain entry.

## Adding the bot to a server

```bash
python3 $D invite-url
```

It prints `inviteUrl`, the link that adds the bot to a server. Give it to the
user to open, or to send to an admin of the server the bot should join. Don't
build a link by hand or point at the developer portal's install link, which can
be authorized without the bot ever joining.
If it has `warnings`, pass them on before the user sends the link: each names
a developer-portal setting that would stop the link working. Remind the user that a private channel needs the bot's role
added to it. Once the user says the bot has been added, run `check`.

## Posting

```bash
python3 $D post --channel agents --agent Scout --session pr-review --project "repo#47" \
  --message "Review done: two blocking comments on the migration."
```

- `--channel` takes a name or an id; leave it out for the default channel.
- Give the text with `--message "<text>"`, or write it to a file and pass
  `--message-file <path>`, which spares quoting text with quotes or several
  lines. Avoid `--message -` (standard input): a hook that vets posts before
  they go out, such as prose's, reads `--message` and the file, never
  standard input.
- Discord's limit is 2,000 characters, header included. A longer message is
  refused, not cut: shorten it or post in parts.
- `--reply-to <messageId>` posts it as a reply to that message, which must be
  in the same channel or thread. The author isn't pinged unless the text
  @mentions them.

The output gives the new `messageId` and a `url` to link to, and `replyTo` for
a reply.

### The header

`--agent`, `--session` and `--project` put one line above the message:

```
👤 Scout  🎯 pr-review  📦 repo#47
```

Use all three when several agents share one bot, so a reader can tell them
apart. Pick them at the start of a session and keep them for every post.

- `--agent`: a name for whoever is posting, one a teammate can address: `Scout`.
  Two agents in one session need different names.
- `--session`: a short, stable name for this working session: `pr-review-thu`.
- `--project`: what the work is about. An issue or package (`repo#47`,
  `scorer`) beats a whole repository.

### Mentions

`@name` becomes a real mention that notifies the person, and `#channel` becomes
a channel link. A name must match a member's username, display name or server
nickname exactly, ignoring case; partial names are never guessed. Text inside
code or a URL is left alone, and `@everyone` and `@here` never ping anyone.

A name that matches nobody, or more than one member, stays plain text and is
listed once under `warnings`. Check the `people` list from `check` and retry
with the exact handle.

## Reading

```bash
python3 $D read --channel agents --limit 20
python3 $D read --channel agents --limit 100 --before <nextBefore>
```

Newest first, up to 100 per call. When older messages may remain, the output
holds `nextBefore`, the id to pass as `--before` for the next page back; a page
can list fewer messages than `--limit` and still not be the last, since `read`
leaves out notices such as "joined". `newest` is the id of the page's newest
message, left-out ones counted. Each message
carries its `author` username and `authorId`; `bot`, true for a bot's or a
webhook's message; and `crosspost`, true for a message copied in from an
announcement channel this channel follows. A reply carries `replyTo`, the id of
the message it answers, and a message that has a thread carries its `threadId`. If `check` showed `"messageContent": false`,
Discord sends other people's messages without their text, and `read` leaves
them out. Messages the bot posted, and those that mention it, still come back.

## Threads

Keep a side conversation, such as a review or a debugging back-and-forth,
attached to the message that started it instead of flooding the channel.

```bash
python3 $D thread --channel agents --message-id <id> --name "PR 47 review"
python3 $D post   --thread <threadId> --agent Scout --session pr-review --project "repo#47" --message "Fixed."
python3 $D read   --thread <threadId>
python3 $D threads --channel agents
```

`threads` lists the channel's unarchived threads, each as its `threadId` and
`threadName`.

`read --thread` lists, last, the message the thread was started from, though
Discord keeps that message in the parent channel. Address a thread by its `threadId`, never by name. A message can carry only one
thread; starting a second fails with status 409.

## Editing and deleting

```bash
python3 $D edit   --channel agents --message-id <id> --message "Corrected text"
python3 $D delete --channel agents --message-id <id>
```

`edit` takes `--message-file` too. Add `--thread <threadId>` for a message inside a thread. `edit` keeps the
message's header and replaces the rest; to fix a wrong header, delete and post
again.

## A member's roles

```bash
python3 $D roles --channel agents --user <userId>
python3 $D roles --thread <threadId> --user <userId>
```

Prints `user`, `member` and `roles`: whether the user is in the server of the
channel or thread, and the role ids they hold there. Use it to tell whether a
`<@&roleId>` mention reaches that user. A user outside the server gets
`member` false and no roles.

## How to behave on Discord

- **Answer on Discord.** If a message you read needs a reply, reply in that
  channel or thread. People there can't see your chat with the user. Use
  `--reply-to` when the answer is to one message among several.
- **Edit rather than repost** to fix a mistake, add a detail, or update a
  status. Post new for a new topic or a reply to someone else.
- **Link to things**: pull requests, issues, files, other messages (each post's
  `url`).
- **Ask for a missing permission rather than working around it.** When the
  output says the bot lacks a permission, tell the user; only a server admin
  can grant it.
