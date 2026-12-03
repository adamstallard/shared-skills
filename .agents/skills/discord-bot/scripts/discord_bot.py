#!/usr/bin/env python3
"""Post to, read and manage Discord channels as a bot, one call at a time.

Each command makes its Discord API calls, prints one JSON object, and exits;
nothing keeps running between calls. Standard library only.
"""

import argparse
import getpass
import http.client
import json
import os
import re
import shutil
import subprocess
import sys
import time
import traceback
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
import warnings

API = "https://discord.com/api/v10"
AUTHORIZE = "https://discord.com/oauth2/authorize"
USER_AGENT = "DiscordBot (https://github.com/adamstallard/shared-skills, 1)"
KEYCHAIN_SERVICE = "discord-bot"
MAX_CONTENT = 2000
MAX_THREAD_NAME = 100
MAX_READ = 100
# Header parts for agent, session and project; edit keeps a first line starting with one.
HEADER_PREFIXES = ("👤 ", "🎯 ", "📦 ")
IDENTITY_RE = re.compile(r"^[A-Za-z0-9_.-]+$")

TEXT_CHANNEL_TYPES = {0, 5}  # text, announcement
THREAD_TYPES = {10, 11, 12}  # announcement thread, public thread, private thread
READABLE_MESSAGE_TYPES = {0, 19, 21}  # default, reply, thread starter
REPLY_MESSAGE_TYPE = 19
# The type of the empty placeholder Discord puts first in a thread. It stands
# for the message the thread was started from; that message stays in the
# parent channel.
THREAD_STARTER_MESSAGE_TYPE = 21
# Message flag: copied into this channel from an announcement channel it follows.
IS_CROSSPOST = 1 << 1
# Application flags meaning the Message Content intent is on: GATEWAY_MESSAGE_CONTENT
# (a bot in 100 or more servers) and GATEWAY_MESSAGE_CONTENT_LIMITED (under 100).
# Either one counts.
MESSAGE_CONTENT_FLAGS = (1 << 18) | (1 << 19)

PERMISSIONS = {
    "viewChannel": 1 << 10,
    "sendMessages": 1 << 11,
    "readMessageHistory": 1 << 16,
    "createPublicThreads": 1 << 35,
    "sendMessagesInThreads": 1 << 38,
}
CHANNEL_BITS = sum(PERMISSIONS.values())
ADMINISTRATOR = 1 << 3
ALL_PERMISSIONS = (1 << 64) - 1

# Discord error codes that mean the bot lacks access or a permission.
NO_ACCESS = {50001, 50013}

# User and channel mentions, matched in one pass so both lookbehinds see the
# original text: in "@adam#agents" the "#" follows "m", so it isn't a channel.
#
# "@name" is not a mention after:
# - an ASCII letter or digit, or one of them and then "._-": an email address
#   ("adam@x.com", "adam_@gmail.com"). is_email() checks other letters.
# - "/": a path ("youtube.com/@adam").
# - a backslash: an escape, as in Discord.
# So "_@adam_" (emphasis) and "请@adam" (Chinese and Japanese use no spaces)
# are mentions. The name takes word characters and combining accents, so
# "@José" is read whole however the accent is typed. It has no length cap, so
# a long word is never cut down to a shorter member's name.
#
# "#channel" must start a word, so "repo#47" is left alone.
MENTION_RE = re.compile(
    r"(?<![A-Za-z0-9@<\\/])(?<![A-Za-z0-9][._-])@(?P<user>[\w.\u0300-\u036f-]{2,})"
    r"|(?<![\w<#\\])#(?P<channel>[a-z0-9_-]{1,100})"
)
# After a name, "/" and a word character make it a package scope ("@types/node").
SCOPE_RE = re.compile(r"/\w")
# Trailing characters that may be punctuation or emphasis rather than part of a name.
NAME_TAIL = "._-"
# Scripts that space their words, so a letter of theirs right before "@" makes an email address.
# "EXTENDED ARABIC" covers the Persian and Urdu digits ("EXTENDED ARABIC-INDIC DIGIT ONE").
SPACED_SCRIPTS = ("LATIN", "GREEK", "CYRILLIC", "ARMENIAN", "GEORGIAN", "HEBREW", "ARABIC",
                  "EXTENDED ARABIC")
MAX_NAME = 32  # Discord's longest username or nickname
MEMBER_SEARCH_LIMIT = 100
NEVER_MENTION = {"everyone", "here"}
# Code and links, which mention conversion leaves untouched. Code follows
# CommonMark's code-span rule, which also covers ``` fences: a run of N
# backticks opens a span that the next run of exactly N backticks closes, and a
# run that nothing closes is plain text.
VERBATIM_RE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)|https?://\S+", re.DOTALL)
PLACEHOLDER_RE = re.compile(r"\x00(\d+)\x00")


def is_id(value):
    """Whether a channel or server reference is a Discord id (a 17-20 digit snowflake), not a name."""
    # isascii: isdigit alone accepts fullwidth and other non-ASCII digits, which can't go in a URL.
    return value.isascii() and value.isdigit() and 17 <= len(value) <= 20


class Failure(Exception):
    """An error to report to the caller, with Discord's status and code when known."""

    def __init__(self, message, status=None, code=None):
        super().__init__(message)
        self.status = status
        self.code = code

    def no_access(self):
        return self.status == 403 or self.code in NO_ACCESS


# --- identity, config and token ---------------------------------------------


def config_dir(env=None):
    env = os.environ if env is None else env
    base = env.get("XDG_CONFIG_HOME") or os.path.join(os.path.expanduser("~"), ".config")
    return os.path.join(base, "discord-bot")


def resolve_identity(arg, env=None):
    env = os.environ if env is None else env
    identity = arg or env.get("DISCORD_BOT_IDENTITY") or "default"
    if not IDENTITY_RE.match(identity):
        raise Failure(f"identity {identity!r} may use only letters, digits, '_', '.' and '-'")
    return identity


def load_config(identity, env=None):
    path = os.path.join(config_dir(env), identity + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            config = json.load(f)
    except FileNotFoundError:
        return {}, None
    except (OSError, ValueError) as e:
        raise Failure(f"cannot read {path}: {e}")
    if not isinstance(config, dict):
        raise Failure(f"{path} must hold a JSON object")
    return config, path


def keychain_entry(identity, config):
    entry = config.get("keychain") or {}
    return entry.get("service", KEYCHAIN_SERVICE), entry.get("account", identity)


def read_keychain(service, account, run=subprocess.run, which=shutil.which):
    """The stored token, or None when no keychain tool is available or nothing is stored."""
    if which("security"):
        cmd = ["security", "find-generic-password", "-s", service, "-a", account, "-w"]
    elif which("secret-tool"):
        cmd = ["secret-tool", "lookup", "service", service, "account", account]
    else:
        return None
    result = run(cmd, capture_output=True, text=True)
    token = result.stdout.strip() if result.returncode == 0 else ""
    return token or None


def env_identity(env):
    """The one identity that DISCORD_BOT_TOKEN or DISCORD_BOT_TOKEN_FILE belongs to.

    Another identity never borrows it: a process holding one bot's token would
    otherwise act as that bot whatever --identity says.
    """
    return env.get("DISCORD_BOT_IDENTITY") or "default"


def env_token_set(env):
    """The token variables set, not blank, in the environment."""
    return [k for k in ("DISCORD_BOT_TOKEN", "DISCORD_BOT_TOKEN_FILE") if env.get(k, "").strip()]


def env_token(env):
    """The environment's token, given inline or in a file; set exactly one of them."""
    token = env.get("DISCORD_BOT_TOKEN", "").strip()
    path = env.get("DISCORD_BOT_TOKEN_FILE", "").strip()
    if token and path:
        raise Failure("set DISCORD_BOT_TOKEN or DISCORD_BOT_TOKEN_FILE, not both")
    source = "DISCORD_BOT_TOKEN"
    if not token:
        source = f"DISCORD_BOT_TOKEN_FILE {path}"
        try:
            # utf-8-sig drops the byte order mark some editors write first.
            with open(path, encoding="utf-8-sig") as f:
                token = f.read().strip()
        except OSError as e:
            raise Failure(f"cannot read {source}: {e.strerror or e}")
        except UnicodeDecodeError:
            raise Failure(f"{source} is not a text file")
        if not token:
            raise Failure(f"{source} is empty")
    if not token_shaped(token):
        raise Failure(f"{source} must hold only the token: one line of printable ASCII, no spaces")
    return token


def token_shaped(token):
    """Whether `token` is printable ASCII with no spaces, as every Discord token is.

    Anything else would fail in the HTTP header with an error quoting the
    token, so callers refuse it first, without quoting it.
    """
    return re.fullmatch(r"[!-~]+", token) is not None


def token_advice(identity, env):
    """How to give `identity` a token in the environment, which belongs to DISCORD_BOT_IDENTITY's bot only."""
    name = "" if identity == env_identity(env) else f"DISCORD_BOT_IDENTITY={identity} with "
    return f"set {name}DISCORD_BOT_TOKEN or DISCORD_BOT_TOKEN_FILE"


def resolve_token(identity, config, env=None, read=read_keychain):
    """The environment's token if it belongs to `identity`, else the identity's keychain entry."""
    env = os.environ if env is None else env
    present = env_token_set(env)
    if present and identity == env_identity(env):
        return env_token(env)
    service, account = keychain_entry(identity, config)
    token = read(service, account)
    if token:
        return token
    reason = (f"{' and '.join(present)} in the environment belongs to identity {env_identity(env)!r} "
              "and is never lent to another; " if present else "")
    raise Failure(
        f"no bot token for identity {identity!r}: {reason}{token_advice(identity, env)}, or run "
        f"'discord_bot.py --identity {identity} store-token' to keep it in the keychain "
        f"(service {service!r}, account {account!r})"
    )


# --- Discord API ---------------------------------------------------------------


class Api:
    def __init__(self, token, opener=urllib.request.urlopen, sleep=time.sleep):
        self.token = token
        self.opener = opener
        self.sleep = sleep

    def request(self, method, path, body=None, query=None):
        url = API + path
        if query:
            url += "?" + urllib.parse.urlencode(query)
        data = None if body is None else json.dumps(body).encode()
        headers = {"Authorization": "Bot " + self.token, "User-Agent": USER_AGENT}
        if data is not None:
            headers["Content-Type"] = "application/json"
        # Discord answers 429 with how long to wait; retrying a few times
        # covers ordinary bursts without hiding a sustained rate limit.
        for _ in range(4):
            req = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                with self.opener(req, timeout=30) as resp:
                    raw = resp.read()
                    return json.loads(raw) if raw else None
            except urllib.error.HTTPError as e:
                try:
                    payload = _json_or_empty(e.read())
                except (OSError, http.client.HTTPException):
                    payload = {}  # the status alone still says what went wrong
                if e.code == 429:
                    self.sleep(min(float(payload.get("retry_after", 1)), 30))
                    continue
                raise Failure(payload.get("message") or e.reason, status=e.code, code=payload.get("code"))
            except urllib.error.URLError as e:
                raise Failure(f"cannot reach Discord: {e.reason}")
            except (OSError, http.client.HTTPException) as e:
                # urlopen wraps only connection errors; a timeout or a dropped
                # connection while waiting for or reading the answer arrives raw.
                raise Failure(f"lost the connection to Discord: {e!r}")
        raise Failure("rate limited by Discord; try again shortly", status=429)


def _json_or_empty(raw):
    try:
        value = json.loads(raw)
    except ValueError:
        return {}
    return value if isinstance(value, dict) else {}


# --- servers, channels and threads ----------------------------------------------


def invite_hint(identity):
    """The command that prints this bot's invite link.

    It names the identity, so following it prints this bot's link and not
    another's, and uses "=" so an identity starting with "-" still parses.
    """
    return f"run 'discord_bot.py --identity={identity} invite-url' for the link that adds it"


def servers(api, config, identity="default"):
    guilds = api.request("GET", "/users/@me/guilds")
    # Checked before the "server" filter: the filter's error tells the user to
    # fix a mistyped value, which misleads when the bot is in no server at all.
    if not guilds:
        raise Failure(f"the bot is not in any server; {invite_hint(identity)}")
    wanted = str(config.get("server") or "").strip()
    if wanted:
        matching = [g for g in guilds if wanted in (g["id"], g["name"])]
        if not matching:
            # The value is often a typo or differs in case, so the servers the bot is
            # in come first and the invite link last. JSON quoting, so a name can be
            # pasted into the config as shown.
            names = ", ".join(json.dumps(g["name"], ensure_ascii=False) for g in guilds)
            raise Failure(f"the bot is not in a server named or numbered {json.dumps(wanted, ensure_ascii=False)}; "
                          f"it is in {names}. "
                          f"Fix \"server\" in the identity's config, or {invite_hint(identity)}")
        guilds = matching
    return guilds


def find_channel(api, config, name, identity="default"):
    """The text channel called `name` (or with that id), and the id of its server."""
    name = str(name).lstrip("#")
    if is_id(name):
        channel = api.request("GET", f"/channels/{name}")
        return channel, channel.get("guild_id")
    matches = []
    for guild in servers(api, config, identity):
        for channel in api.request("GET", f"/guilds/{guild['id']}/channels"):
            if channel.get("type") in TEXT_CHANNEL_TYPES and channel.get("name") == name:
                matches.append((channel, guild["id"]))
    if not matches:
        raise Failure(f"no text channel #{name} that the bot can see")
    if len({guild_id for _, guild_id in matches}) > 1:
        raise Failure(f"#{name} exists in more than one server; set \"server\" in the identity's config")
    if len(matches) > 1:
        ids = ", ".join(channel["id"] for channel, _ in matches)
        raise Failure(f"one server has several channels named #{name} ({ids}); pass the channel id instead")
    return matches[0]


def find_thread(api, thread_id):
    try:
        thread = api.request("GET", f"/channels/{thread_id}")
    except Failure as e:
        if e.status in (400, 404):
            raise Failure(f"thread {thread_id} not found", status=404)
        raise
    if thread.get("type") not in THREAD_TYPES:
        raise Failure(f"{thread_id} is a channel, not a thread", status=404)
    return thread, thread.get("guild_id")


def target(api, config, args):
    """The channel or thread a command acts on, and its server's id."""
    if getattr(args, "thread", None):
        return find_thread(api, args.thread)
    name = str(args.channel or os.environ.get("DISCORD_BOT_CHANNEL") or config.get("defaultChannel") or "")
    if not name:
        raise Failure("no channel given: pass --channel, or set \"defaultChannel\" in the identity's config")
    return find_channel(api, config, name, args.identity)


# --- message text ------------------------------------------------------------------


def header(agent, session, project):
    """The line naming who posts, from which session, about what; empty if none given."""
    values = (agent, session, project)
    return "  ".join(prefix + v for prefix, v in zip(HEADER_PREFIXES, values) if v)


def folded(name):
    """A name as mentions compare it: accents composed (NFC), case ignored."""
    return unicodedata.normalize("NFC", name).lower()


def is_email(text, at):
    """Whether the "@" at `at` follows a letter or digit of a script that spaces its words ("josé@x.com").

    The regex already skips ASCII letters and digits; this catches the rest.
    Other scripts, such as Chinese, Japanese, Korean and Thai, use no spaces,
    so "请@adam", "ขอบคุณ@adam" and "質問１@adam" (a fullwidth digit) are
    still mentions.
    """
    i = at
    while i > 0 and unicodedata.category(text[i - 1]).startswith("M"):
        i -= 1  # a combining accent belongs to the letter before it
    if i == 0:
        return False
    c = text[i - 1]
    return (c.isalpha() or c.isdecimal()) and unicodedata.name(c, "").startswith(SPACED_SCRIPTS)


def member_names(member):
    user = member.get("user") or {}
    return [folded(n) for n in (user.get("username"), user.get("global_name"), member.get("nick")) if n]


def exact_members(handle, members):
    """Ids of the members whose username, global name or nickname is `handle`, ignoring case."""
    handle = folded(handle)
    ids = []
    for member in members:
        user_id = (member.get("user") or {}).get("id")
        if handle in member_names(member) and user_id not in ids:
            ids.append(user_id)
    return ids


def convert_mentions(api, guild_id, text, channels):
    """Turn @name and #channel into Discord mentions.

    Returns the text, the ids of users it mentions, and warnings for names that
    stayed as plain text.
    """
    warnings, warned, user_ids, found = [], set(), [], {}
    search_refused = False

    def note(key, warning):
        """Warn once per key, which is a name and ignores case."""
        if folded(key) not in warned:
            warned.add(folded(key))
            warnings.append(warning)

    def search(handle):
        """The members a search for `handle` returns; empty if search is refused."""
        nonlocal search_refused
        query, key = unicodedata.normalize("NFC", handle), folded(handle)
        # A name longer than Discord allows belongs to nobody, so it isn't searched.
        if key not in found and not search_refused and len(query) <= MAX_NAME:
            try:
                found[key] = api.request(
                    "GET", f"/guilds/{guild_id}/members/search",
                    query={"query": query, "limit": MEMBER_SEARCH_LIMIT},
                ) or []
            except Failure as e:
                if not e.no_access():
                    raise
                search_refused = True
                note("@", "Discord refused member search, so @names stay plain text; "
                          "see the README's 'Mentions' section")
        return found.get(key, [])

    def verdict(handle, rest):
        """The id of the one member `handle` can only mean, or None and a warning.

        `rest` is the text from the start of the name. Search returns members
        whose names start with `handle`, so it also shows when the text goes on
        to spell a longer name ("@Adam Smith", "@Jo'Anne"). That name stops the
        ping but is never picked: the writer may mean neither.
        """
        members = search(handle)
        if len(members) >= MEMBER_SEARCH_LIMIT:
            # The page is full, so another member with this exact name may be missing from it.
            return None, f"too many members' names start with @{handle} to be sure; left as plain text"
        ids = exact_members(handle, members)
        if len(ids) > 1:
            return None, f"several members are named @{handle}; left as plain text"
        # Both sides folded, since folding can change a name's length ("İ" lowercases to two).
        name, rest = folded(handle), folded(rest)
        longer = next((n for m in members for n in member_names(m)
                       if len(n) > len(name) and rest.startswith(n)), None)
        if ids and longer:
            return None, f"@{handle} could be the start of @{longer}; left as plain text"
        return (ids[0] if ids else None), None

    def user(match):
        name = match.group("user")
        if SCOPE_RE.match(match.string, match.end("user")):
            return match.group(0)  # a package scope, checked here because a lookahead would backtrack
        if is_email(match.string, match.start()):
            return match.group(0)
        if name.rstrip(NAME_TAIL).lower() in NEVER_MENTION:
            return match.group(0)  # "@everyone." and "_@here_" too, never a member named with the tail
        # The whole name first; then without a trailing "._-", which may be
        # punctuation ("Thanks @adam.") or emphasis ("_@adam_") and is put back.
        handles = [h for h in dict.fromkeys((name, name.rstrip(NAME_TAIL)))
                   if len(unicodedata.normalize("NFC", h)) >= 2]
        if not handles or not guild_id:
            return match.group(0)
        why = None  # the first handle's reason for not pinging, if it had one
        for handle in handles:
            user_id, reason = verdict(handle, match.string[match.start("user"):])
            if user_id:
                break
            why = why or (reason and (handle, reason))
        else:
            if not search_refused:
                note(*(why or (handles[-1], f"no member is named @{handles[-1]}; left as plain text")))
            return match.group(0)
        if user_id not in user_ids:
            user_ids.append(user_id)
        return f"<@{user_id}>{name[len(handle):]}"

    def mention(match):
        if match.group("user"):
            return user(match)
        channel_id = channels.get(match.group("channel"))
        return f"<#{channel_id}>" if channel_id else match.group(0)

    verbatim = []

    def hide(match):
        verbatim.append(match.group(0))
        return f"\x00{len(verbatim) - 1}\x00"

    text = VERBATIM_RE.sub(hide, text.replace("\x00", ""))  # no NUL can pose as a placeholder
    text = MENTION_RE.sub(mention, text)
    text = PLACEHOLDER_RE.sub(lambda m: verbatim[int(m.group(1))], text)
    return text, user_ids, warnings


def channel_ids(api, guild_id, text):
    """Channel names to ids, fetched only when the text could mention a channel."""
    if not guild_id or "#" not in text:
        return {}
    return {
        c["name"]: c["id"]
        for c in api.request("GET", f"/guilds/{guild_id}/channels")
        if c.get("type") in TEXT_CHANNEL_TYPES
    }


def fit(content):
    if len(content) > MAX_CONTENT:
        raise Failure(
            f"message is {len(content)} characters with its header; Discord's limit is {MAX_CONTENT}. "
            "Shorten it, or post it in parts."
        )
    return content


def reply_reference(api, where, message_id):
    """The message_reference for a reply, once the message is known to be in this channel or thread."""
    if not is_id(message_id):
        raise Failure(f"--reply-to takes a message id, not {message_id!r}")
    try:
        api.request("GET", f"/channels/{where['id']}/messages/{message_id}")
    except Failure as e:
        if e.status in (400, 404):
            raise Failure(f"message {message_id} is not in this channel or thread, or was deleted; "
                          "--reply-to takes a message from where you are posting", status=404, code=e.code)
        raise
    # Discord's default, made explicit: a reply to a missing message fails, never posts unthreaded.
    return {"message_id": message_id, "channel_id": where["id"], "fail_if_not_exists": True}


def message_text(args):
    """The text from --message, or from the file --message-file names; '-' in either reads standard input."""
    path = getattr(args, "message_file", None)
    if path is not None and path != "-":
        try:
            with open(path, encoding="utf-8") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError) as e:
            raise Failure(f"cannot read --message-file {path!r}: {e}")
    elif path == "-" or args.message == "-":
        text = sys.stdin.read()
    else:
        text = args.message
    if not text or not text.strip():
        raise Failure("the message is empty")
    return text


# --- permissions -----------------------------------------------------------------


def compute_permissions(guild, member_role_ids, user_id, overwrites):
    """The bot's effective permissions in a channel, following Discord's documented order."""
    if guild.get("owner_id") == user_id:
        return ALL_PERMISSIONS
    roles = {r["id"]: int(r["permissions"]) for r in guild.get("roles", [])}
    perms = roles.get(guild["id"], 0)
    for role_id in member_role_ids:
        perms |= roles.get(role_id, 0)
    if perms & ADMINISTRATOR:
        return ALL_PERMISSIONS
    by_id = {o["id"]: o for o in overwrites or []}
    everyone = by_id.get(guild["id"])
    if everyone:
        perms = (perms & ~int(everyone["deny"])) | int(everyone["allow"])
    allow = deny = 0
    for role_id in member_role_ids:
        o = by_id.get(role_id)
        if o:
            allow |= int(o["allow"])
            deny |= int(o["deny"])
    perms = (perms & ~deny) | allow
    own = by_id.get(user_id)
    if own and own.get("type") == 1:
        perms = (perms & ~int(own["deny"])) | int(own["allow"])
    # Without View Channel, Discord denies every other permission in the channel.
    if not perms & PERMISSIONS["viewChannel"]:
        perms &= ~CHANNEL_BITS
    return perms


def channel_permissions(api, guild_id, channel, bot_id):
    guild = api.request("GET", f"/guilds/{guild_id}")
    member = api.request("GET", f"/guilds/{guild_id}/members/{bot_id}")
    perms = compute_permissions(guild, member.get("roles", []), bot_id, channel.get("permission_overwrites"))
    return {name: bool(perms & bit) for name, bit in PERMISSIONS.items()}


# --- message content intent ---------------------------------------------------------


def message_content_enabled(application):
    """Whether either Message Content bit is set in the application's flags.

    Raises Failure when the flags are missing or not an integer, so check
    reports null instead of a wrong false.
    """
    flags = application.get("flags")
    # isinstance(True, int) holds in Python. Without the bool test, a true
    # flags value would pass as the number 1.
    if not isinstance(flags, int) or isinstance(flags, bool):
        raise Failure(f"Discord's application object had no usable flags: {flags!r}")
    return bool(flags & MESSAGE_CONTENT_FLAGS)


# --- commands ---------------------------------------------------------------------


def cmd_post(api, config, args):
    where, guild_id = target(api, config, args)
    text = message_text(args)
    body, user_ids, warnings = convert_mentions(api, guild_id, text, channel_ids(api, guild_id, text))
    top = header(args.agent, args.session, args.project)
    content = fit(f"{top}\n{body}" if top else body)
    payload = {"content": content, "allowed_mentions": {"parse": [], "users": user_ids}}
    reply_to = getattr(args, "reply_to", None)
    if reply_to is not None:
        payload["message_reference"] = reply_reference(api, where, reply_to)
        # The author is pinged only through an @name in the text, like anyone else.
        payload["allowed_mentions"]["replied_user"] = False
    try:
        sent = api.request("POST", f"/channels/{where['id']}/messages", body=payload)
    except Failure as e:
        if reply_to is not None and e.code == 50035:
            raise Failure(f"Discord refused the reply to message {reply_to}, which may have just been "
                          f"deleted: {e}", status=e.status, code=e.code)
        raise
    result = {"messageId": sent["id"], "channelId": where["id"], "url": message_url(guild_id, where["id"], sent["id"])}
    if reply_to is not None:
        result["replyTo"] = reply_to
    if args.thread:
        result["threadId"] = where["id"]
    if warnings:
        result["warnings"] = warnings
    return result


def thread_starter(api, placeholder):
    """The message a thread was started from, which its placeholder references.

    None when that message was deleted, or the placeholder names no message.
    """
    reference = placeholder.get("message_reference") or {}
    channel_id, message_id = reference.get("channel_id"), reference.get("message_id")
    if not all(isinstance(v, str) and is_id(v) for v in (channel_id, message_id)):
        return None
    try:
        return api.request("GET", f"/channels/{channel_id}/messages/{message_id}")
    except Failure as e:
        if e.status == 404:  # the starting message was deleted
            return None
        raise


def read_item(m):
    """One message as read returns it; None for a type read skips, or a message with no text and no attachments."""
    if m.get("type") not in READABLE_MESSAGE_TYPES:
        return None
    attachments = [a["url"] for a in m.get("attachments", [])]
    if not (m.get("content") or "").strip() and not attachments:
        return None
    author = m.get("author") or {}
    flags = m.get("flags")
    item = {
        "messageId": m["id"],
        "timestamp": m["timestamp"],
        "author": author.get("username", "unknown"),
        "authorId": author.get("id"),
        # Discord marks a webhook's message by its webhook_id, not always by author.bot.
        "bot": author.get("bot") is True or bool(m.get("webhook_id")),
        "crosspost": isinstance(flags, int) and not isinstance(flags, bool) and bool(flags & IS_CROSSPOST),
        "content": m.get("content", ""),
    }
    reference = m.get("message_reference") or {}
    # A forward also has a message_reference but answers nothing, so the type,
    # not the reference, marks a reply.
    if m.get("type") == REPLY_MESSAGE_TYPE and reference.get("message_id"):
        item["replyTo"] = reference["message_id"]
    if attachments:
        item["attachments"] = attachments
    if m.get("thread"):
        item["threadId"] = m["thread"]["id"]
    return item


def cmd_read(api, config, args):
    where, _ = target(api, config, args)
    if not 1 <= args.limit <= MAX_READ:
        raise Failure(f"--limit must be between 1 and {MAX_READ}")
    query = {"limit": args.limit}
    if args.before:
        query["before"] = args.before
    messages = []
    raw = api.request("GET", f"/channels/{where['id']}/messages", query=query)
    for m in raw:
        if m.get("type") == THREAD_STARTER_MESSAGE_TYPE:
            m = thread_starter(api, m)
            if m is None:
                continue
        item = read_item(m)
        if item is not None:
            messages.append(item)
    result = {"channel": "#" + where.get("name", ""), "messages": messages}
    # Both ids count the messages left out above, such as a "joined" notice,
    # so a full page never looks like the last.
    if raw:
        result["newest"] = max((m["id"] for m in raw), key=int)
    if len(raw) == args.limit:
        result["nextBefore"] = min((m["id"] for m in raw), key=int)
    if args.thread:
        result["threadId"] = where["id"]
    return result


def cmd_edit(api, config, args):
    where, guild_id = target(api, config, args)
    old = api.request("GET", f"/channels/{where['id']}/messages/{args.message_id}")
    text = message_text(args)
    body, user_ids, warnings = convert_mentions(api, guild_id, text, channel_ids(api, guild_id, text))
    first = (old.get("content") or "").split("\n", 1)[0]
    content = fit(f"{first}\n{body}" if first.startswith(HEADER_PREFIXES) else body)
    api.request(
        "PATCH",
        f"/channels/{where['id']}/messages/{args.message_id}",
        body={"content": content, "allowed_mentions": {"parse": [], "users": user_ids}},
    )
    result = {"messageId": args.message_id, "edited": True}
    if warnings:
        result["warnings"] = warnings
    return result


def cmd_delete(api, config, args):
    where, _ = target(api, config, args)
    api.request("DELETE", f"/channels/{where['id']}/messages/{args.message_id}")
    return {"messageId": args.message_id, "deleted": True}


def cmd_thread(api, config, args):
    where, _ = target(api, config, args)
    name = args.name.strip()
    if not name:
        raise Failure("the thread name is empty")
    try:
        thread = api.request(
            "POST",
            f"/channels/{where['id']}/messages/{args.message_id}/threads",
            body={"name": name[:MAX_THREAD_NAME]},
        )
    except Failure as e:
        if e.code == 160004:
            raise Failure("that message already has a thread", status=409, code=e.code)
        raise
    return {"threadId": thread["id"], "threadName": thread["name"], "messageId": args.message_id, "channelId": where["id"]}


def cmd_threads(api, config, args):
    """The channel's unarchived threads that the bot can see."""
    where, guild_id = target(api, config, args)
    active = api.request("GET", f"/guilds/{guild_id}/threads/active")
    return {
        "channel": "#" + where.get("name", ""),
        "threads": [
            {"threadId": t["id"], "threadName": t.get("name", "")}
            for t in active.get("threads", [])
            if t.get("parent_id") == where["id"]
        ],
    }


def invite_url(application_id):
    """The link that adds the bot to a server with exactly the permissions in PERMISSIONS.

    CHANNEL_BITS is the sum of their bits.

    scope=bot makes it a server install whatever the application's default
    install settings say.
    """
    query = {"client_id": application_id, "scope": "bot", "permissions": CHANNEL_BITS}
    return f"{AUTHORIZE}?{urllib.parse.urlencode(query)}"


def cmd_roles(api, config, args):
    """The role ids a server member holds, in the server of the channel or thread."""
    if not is_id(args.user):
        raise Failure("--user must be a user id")
    _, guild_id = target(api, config, args)
    if not guild_id:
        raise Failure("the channel is in no server")
    try:
        member = api.request("GET", f"/guilds/{guild_id}/members/{args.user}")
    except Failure as e:
        # Discord answers 404 for a user outside this server or for no user
        # at all; either way the user holds none of its roles.
        if e.status == 404:
            return {"user": args.user, "roles": [], "member": False}
        raise
    return {"user": args.user, "roles": [str(r) for r in member.get("roles", [])], "member": True}


def cmd_invite_url(api, config, args):
    """The link that adds the bot to a server, and a warning for each setting that would stop it working.

    Needs no server, so it works before the bot has joined one.
    """
    application = api.request("GET", "/applications/@me")
    application_id = str(application.get("id") or "")
    if not is_id(application_id):
        raise Failure(f"Discord's application object had no usable id: {application.get('id')!r}")
    public = application.get("bot_public")
    public = public if isinstance(public, bool) else None
    result = {
        "bot": (application.get("bot") or {}).get("username") or application.get("name"),
        "inviteUrl": invite_url(application_id),
        "permissions": list(PERMISSIONS),
        "publicBot": public,
    }
    # Each setting that stops the link working gets its own warning; several can apply at once.
    warnings = []
    if public is False:
        warnings.append("Public Bot is off, so only the bot's owner can use this link; before sending "
                        "it to a server admin, turn on Public Bot (Developer Portal, Bot tab)")
    elif public is None:
        warnings.append("could not tell whether Public Bot is on; if a server admin's attempt fails, "
                        "turn it on (Developer Portal, Bot tab)")
    if application.get("bot_require_code_grant") is True:
        warnings.append("Requires OAuth2 Code Grant is on, so this link cannot add the bot; turn it off "
                        "(Developer Portal, Bot tab)")
    # Only a non-empty set of contexts that leaves out Guild Install ("0") warns. A
    # missing, null or empty value doesn't show Guild Install is off, and a wrong
    # warning would send the user to change a setting that is already right.
    contexts = application.get("integration_types_config")
    if isinstance(contexts, dict) and contexts and "0" not in contexts:
        warnings.append("Guild Install is off, so this link cannot add the bot to a server; turn it on "
                        "(Developer Portal, Installation tab, Installation Contexts)")
    if warnings:
        result["warnings"] = warnings
    return result


def cmd_check(api, config, args):
    """Report who the bot is, where it can post, and what it may do there."""
    me = api.request("GET", "/users/@me")
    result = {"identity": args.identity, "bot": me.get("username"), "userId": me.get("id")}
    # A failed server lookup, whether the bot is in no server or not in the
    # configured one, goes under "servers", and check goes on with the rest of
    # the report.
    try:
        result["servers"] = [g["name"] for g in servers(api, config, args.identity)]
    except Failure as e:
        result["servers"] = {"ok": False, "error": str(e)}
    for key in ("channels", "people"):
        if config.get(key):
            result[key] = config[key]
    # Whether the Message Content intent is on, from the application's flags.
    # It needs no channel, so it runs before target(): when target() can't
    # find the default channel, check returns early, and a lookup placed
    # after that return would leave messageContent out of the report.
    try:
        result["messageContent"] = message_content_enabled(api.request("GET", "/applications/@me"))
    except Failure as e:
        result["messageContent"] = None
        result["messageContentError"] = str(e)
    try:
        channel, guild_id = target(api, config, args)
    except Failure as e:
        result["defaultChannel"] = {"ok": False, "error": str(e)}
        return result
    entry = {"name": "#" + channel.get("name", ""), "id": channel["id"]}
    try:
        entry["permissions"] = channel_permissions(api, guild_id, channel, me["id"])
    except Failure as e:
        entry["permissions"] = {"ok": False, "error": str(e)}
    result["defaultChannel"] = entry
    # Discord can accept a search and still return nobody; a search for the bot's
    # own name always has a match, so an empty answer means search is not working.
    try:
        found = api.request(
            "GET", f"/guilds/{guild_id}/members/search",
            query={"query": me["username"], "limit": MEMBER_SEARCH_LIMIT},
        )
        result["memberSearch"] = bool(found)
    except Failure as e:
        if e.no_access():
            result["memberSearch"] = False
        else:
            result["memberSearch"] = None
            result["memberSearchError"] = str(e)
    return result


SECURITY_PROMPTS = re.compile(r"(?:password data|retype password) for new item: ")


def store_in_macos_keychain(service, account, token, run=subprocess.run):
    """Store `token` with `security`, never on its command line, and check that it reads back.

    Given `-w` last with no value, `security` asks for the password twice.
    It reads the answers from standard input only when it has no terminal,
    so it runs in a new session. Given one copy instead of two, it stores an
    empty password and still exits 0, so the entry is read back to check it.
    """
    where = f"(service {service!r}, account {account!r})"
    cmd = ["security", "add-generic-password", "-U", "-s", service, "-a", account, "-w"]
    result = run(cmd, input=f"{token}\n{token}\n", capture_output=True, text=True, start_new_session=True)
    if result.returncode != 0:
        raise Failure(f"storing the token failed: {SECURITY_PROMPTS.sub('', result.stderr).strip()}")
    cmd = ["security", "find-generic-password", "-s", service, "-a", account, "-w"]
    result = run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise Failure(f"could not read back the keychain entry {where} to check it: {result.stderr.strip()}")
    # Stripped as read_keychain strips the token it reads, so this passes only
    # when later commands would get this token. A wrong entry is left in place,
    # because it may be another keychain's: `security` searches every keychain
    # in the search list.
    if result.stdout.strip() != token:
        raise Failure(f"the keychain entry {where} does not hold the token entered; "
                      "run store-token again, or add the entry with Keychain Access")


def bot_for_token(token, make_api=Api):
    """The username of the bot `token` belongs to, asked of Discord.

    Raises, so nothing gets stored, when the token is malformed, Discord
    rejects it or can't be reached, or Discord's answer names no bot.

    Checking first stops a wrong value, such as the Client Secret, from being
    stored and failing later in some other command.
    """
    if not token_shaped(token):
        raise Failure("the token entered is not a bot token: it must be one line of printable ASCII, "
                      "no spaces; nothing was stored")
    try:
        me = make_api(token).request("GET", "/users/@me")
    except Failure as e:
        if e.status == 401:
            raise Failure("Discord rejected the token entered (401 Unauthorized), so nothing was stored. "
                          "Copy the token from the developer portal's Bot tab (Reset Token); the Client "
                          "Secret and Public Key on other tabs are not the bot token", status=401)
        raise Failure(f"could not check the token with Discord, so nothing was stored: {e}",
                      status=e.status, code=e.code)
    name = me.get("username") if isinstance(me, dict) else None
    if not isinstance(name, str) or not name:
        raise Failure("Discord accepted the token entered but named no bot, so nothing was stored")
    return name


def read_hidden_token(identity):
    """Prompt on the terminal for a token without echoing it.

    Without a terminal, getpass warns and falls back to reading standard input
    with echo on, which would show the token, so refuse instead.
    """
    if sys.stdin is None or not sys.stdin.isatty():
        raise Failure("store-token needs a terminal to read the token without showing it: run it in a "
                      "terminal window, not through a tool or Claude Code's '!' prefix")
    try:
        with warnings.catch_warnings():
            # Turn getpass's echoing fallback into an error before it reads anything.
            warnings.simplefilter("error", getpass.GetPassWarning)
            token = getpass.getpass(f"Bot token for {identity!r} (input hidden): ").strip()
    except getpass.GetPassWarning:
        raise Failure("store-token could not hide the input on this terminal, so it read nothing: "
                      "run it in a terminal window") from None
    except EOFError:
        raise Failure("no token entered") from None
    if not token:
        raise Failure("no token entered")
    return token


def cmd_store_token(args, env=None, run=subprocess.run, which=shutil.which, make_api=Api):
    env = os.environ if env is None else env
    config, _ = load_config(args.identity, env)
    service, account = keychain_entry(args.identity, config)
    token = read_hidden_token(args.identity)
    bot = bot_for_token(token, make_api)
    if which("security"):
        store_in_macos_keychain(service, account, token, run)
    elif which("secret-tool"):
        cmd = ["secret-tool", "store", "--label", f"Discord bot token ({account})", "service", service, "account", account]
        result = run(cmd, input=token, capture_output=True, text=True)
        if result.returncode != 0:
            raise Failure(f"storing the token failed: {result.stderr.strip()}")
    else:
        raise Failure("no keychain tool found (macOS 'security' or Linux 'secret-tool'); "
                      f"{token_advice(args.identity, env)} instead")
    stored = {"identity": args.identity, "bot": bot, "stored": True, "service": service, "account": account}
    present = env_token_set(env)
    if present and args.identity == env_identity(env):
        stored["warnings"] = [
            f"{' and '.join(present)} in the environment overrides the stored token for this identity; "
            "unset it for the stored token to take effect"
        ]
    return stored


# `security` exits 44 when no entry matches (measured with
# `security delete-generic-password` on a missing entry).
SECURITY_NOT_FOUND = 44


def delete_keychain_entry(service, account, run, which):
    """Delete the identity's keychain entry: True if one was deleted, False if none was stored."""
    if which("security"):
        cmd = ["security", "delete-generic-password", "-s", service, "-a", account]
        result = run(cmd, capture_output=True, text=True)
        if result.returncode == SECURITY_NOT_FOUND:
            return False
        if result.returncode != 0:
            raise Failure(f"deleting the token failed: {result.stderr.strip()}")
        return True
    if which("secret-tool"):
        # `secret-tool clear` exits 0 whether or not anything matched, so look first.
        found = run(["secret-tool", "lookup", "service", service, "account", account],
                    capture_output=True, text=True)
        if found.returncode != 0:
            if found.stderr.strip():
                raise Failure(f"looking up the token failed: {found.stderr.strip()}")
            return False
        result = run(["secret-tool", "clear", "service", service, "account", account],
                     capture_output=True, text=True)
        if result.returncode != 0:
            raise Failure(f"deleting the token failed: {result.stderr.strip()}")
        return True
    raise Failure("no keychain tool found (macOS 'security' or Linux 'secret-tool'), so no token is stored")


def cmd_forget_token(args, env=None, run=subprocess.run, which=shutil.which):
    """Delete the identity's stored token.

    The output never holds the token: no keychain tool's stdout is copied into it.
    """
    env = os.environ if env is None else env
    config, _ = load_config(args.identity, env)
    service, account = keychain_entry(args.identity, config)
    removed = delete_keychain_entry(service, account, run, which)
    result = {"identity": args.identity, "removed": removed, "service": service, "account": account}
    warnings = []
    if not removed:
        warnings.append(f"no token was stored for identity {args.identity!r} "
                        f"(service {service!r}, account {account!r}); nothing was deleted")
    elif read_keychain(service, account, run, which):
        # On macOS, `security` deletes the first match only, so another keychain
        # can still hold one. On Linux, `secret-tool clear` removes every match,
        # so this finds nothing.
        warnings.append("another keychain entry with the same service and account still holds a token; "
                        "run forget-token again to delete it")
    present = env_token_set(env)
    if present and args.identity == env_identity(env):
        warnings.append(f"{' and '.join(present)} in the environment still supplies a token for this "
                        "identity; unset it to stop the bot using it")
    if warnings:
        result["warnings"] = warnings
    return result


def message_url(guild_id, channel_id, message_id):
    return f"https://discord.com/channels/{guild_id or '@me'}/{channel_id}/{message_id}"


# --- command line -----------------------------------------------------------------


def message_options(cmd, what):
    text = cmd.add_mutually_exclusive_group(required=True)
    text.add_argument("--message", help=f"{what}, or '-' to read it from standard input")
    text.add_argument("--message-file", help=f"a file holding {what}")


def parser():
    p = argparse.ArgumentParser(prog="discord_bot.py", description="Use Discord as a bot, one call at a time.")
    p.add_argument("--identity", help="which bot to act as (default: $DISCORD_BOT_IDENTITY, else 'default')")
    sub = p.add_subparsers(dest="command", required=True)

    def where(cmd, threads=True):
        cmd.add_argument("--channel", help="channel name or id (default: the identity's defaultChannel)")
        if threads:
            cmd.add_argument("--thread", help="thread id; takes precedence over --channel")

    # post and edit take no shortened options. A hook that vets a post before it
    # goes out reads only --message and --message-file spelled out, so
    # "--message-f m.md" would post text the hook never saw.
    c = sub.add_parser("post", help="post a message", allow_abbrev=False)
    where(c)
    message_options(c, "the text")
    c.add_argument("--agent", help="header: who is posting")
    c.add_argument("--session", help="header: which session the post comes from")
    c.add_argument("--project", help="header: what the work is about")
    c.add_argument("--reply-to", help="post as a reply to this message id, in the same channel or thread")

    c = sub.add_parser("read", help="read recent messages, newest first")
    where(c)
    c.add_argument("--limit", type=int, default=20, help=f"how many, 1 to {MAX_READ} (default 20)")
    c.add_argument("--before", help="only messages older than this message id, to page back")

    c = sub.add_parser("edit", help="replace a message's text, keeping its header", allow_abbrev=False)
    where(c)
    c.add_argument("--message-id", required=True)
    message_options(c, "the new text")

    c = sub.add_parser("delete", help="delete a message")
    where(c)
    c.add_argument("--message-id", required=True)

    c = sub.add_parser("thread", help="start a thread on a message")
    where(c, threads=False)
    c.add_argument("--message-id", required=True)
    c.add_argument("--name", required=True, help=f"thread title, cut to {MAX_THREAD_NAME} characters")

    c = sub.add_parser("threads", help="list the channel's active threads")
    where(c, threads=False)

    c = sub.add_parser("roles", help="list the role ids a member holds in the channel's server")
    where(c)
    c.add_argument("--user", required=True, help="the member's user id")

    c = sub.add_parser("check", help="show who the bot is and what it may do")
    where(c, threads=False)

    sub.add_parser("invite-url", help="print the link that adds the bot to a server")

    sub.add_parser("store-token", help="check this identity's bot token with Discord and save it in the keychain")
    sub.add_parser("forget-token", help="delete this identity's bot token from the keychain")
    return p


COMMANDS = {
    "post": cmd_post,
    "read": cmd_read,
    "edit": cmd_edit,
    "delete": cmd_delete,
    "thread": cmd_thread,
    "check": cmd_check,
    "threads": cmd_threads,
    "roles": cmd_roles,
    "invite-url": cmd_invite_url,
}


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        args.identity = resolve_identity(args.identity)
        if args.command == "store-token":
            result = cmd_store_token(args)
        elif args.command == "forget-token":
            result = cmd_forget_token(args)
        else:
            config, _ = load_config(args.identity)
            api = Api(resolve_token(args.identity, config))
            result = COMMANDS[args.command](api, config, args)
    except Failure as e:
        error = {"ok": False, "error": str(e)}
        if e.status:
            error["status"] = e.status
        if e.code:
            error["code"] = e.code
        print(json.dumps(error))
        return 1
    except Exception as e:
        # Callers parse stdout, so even a bug answers in JSON; the traceback goes to stderr.
        traceback.print_exc()
        print(json.dumps({"ok": False, "error": f"unexpected error: {e!r}"}))
        return 1
    # ASCII-only JSON, so any stdout encoding (a Windows pipe, say) can print it.
    print(json.dumps({"ok": True, **result}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
