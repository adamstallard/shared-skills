#!/usr/bin/env python3
"""Tests for discord_bot.py. Standard library only; no network, no keychain.

Run from the clone's root:  python3 .agents/skills/discord-bot/scripts/test_discord_bot.py
"""

import io
import json
import os
import sys
import tempfile
import types
import unittest
import urllib.error
import urllib.parse
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import discord_bot as d  # noqa: E402

GUILD = "100"
BOT = "900"
OTHER = "901"


class FakeApi:
    """Answers Discord API paths from a table and records every call."""

    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def request(self, method, path, body=None, query=None):
        self.calls.append((method, path, body, query))
        answer = self.routes.get((method, path))
        if answer is None:
            raise AssertionError(f"unexpected call {method} {path}")
        if isinstance(answer, d.Failure):
            raise answer
        return answer(body, query) if callable(answer) else answer


def channel(cid, name, ctype=0, overwrites=None):
    return {"id": cid, "name": name, "type": ctype, "guild_id": GUILD, "permission_overwrites": overwrites or []}


def member(uid, username, nick=None, global_name=None):
    return {"user": {"id": uid, "username": username, "global_name": global_name}, "nick": nick}


def guild_routes(members=None, search=None):
    routes = {
        ("GET", "/users/@me/guilds"): [{"id": GUILD, "name": "Team"}],
        ("GET", f"/guilds/{GUILD}/channels"): [
            channel("1", "general"),
            channel("2", "agents"),
            channel("3", "voice", ctype=2),
        ],
        ("GET", f"/guilds/{GUILD}/members/search"): search
        if search is not None
        else (lambda body, query: [m for m in members or [] if m["user"]["username"].startswith(query["query"].lower())]),
    }
    return routes


def args(**kw):
    base = dict(identity="default", channel=None, thread=None, agent=None, session=None, project=None,
                message=None, message_file=None, limit=20, before=None, message_id=None, name=None, reply_to=None)
    base.update(kw)
    return types.SimpleNamespace(**base)


class Header(unittest.TestCase):
    def test_all_three_parts_in_order(self):
        self.assertEqual(d.header("Scout", "pr-review", "repo#47"), "👤 Scout  🎯 pr-review  📦 repo#47")

    def test_no_parts_means_no_header(self):
        self.assertEqual(d.header(None, None, None), "")

    def test_missing_parts_are_skipped(self):
        self.assertEqual(d.header("Scout", None, "repo"), "👤 Scout  📦 repo")


class Mentions(unittest.TestCase):
    def setUp(self):
        self.api = FakeApi(guild_routes(members=[member("7", "adamstallard"), member("8", "adam")]))
        self.channels = {"agents": "2"}

    def convert(self, text):
        return d.convert_mentions(self.api, GUILD, text, self.channels)

    def test_shortest_matching_name_wins(self):
        text, ids, warnings = self.convert("ping @adam please")
        self.assertEqual(text, "ping <@8> please")
        self.assertEqual(ids, ["8"])
        self.assertEqual(warnings, [])

    def test_trailing_punctuation_is_not_part_of_the_name(self):
        text, _, _ = self.convert("thanks @adamstallard, done")
        self.assertEqual(text, "thanks <@7>, done")

    def test_email_address_is_left_alone(self):
        text, ids, _ = self.convert("mail adam@example.com")
        self.assertEqual(text, "mail adam@example.com")
        self.assertEqual(ids, [])

    def test_everyone_and_here_are_never_converted(self):
        text, ids, _ = self.convert("@everyone and @here")
        self.assertEqual(text, "@everyone and @here")
        self.assertEqual(ids, [])
        self.assertFalse(any("members/search" in c[1] for c in self.api.calls))

    def test_unknown_name_stays_text_with_a_warning(self):
        text, ids, warnings = self.convert("hi @nobody")
        self.assertEqual(text, "hi @nobody")
        self.assertEqual(ids, [])
        self.assertEqual(len(warnings), 1)
        self.assertIn("@nobody", warnings[0])

    def test_a_name_is_searched_once(self):
        self.convert("@adam and @adam again")
        searches = [c for c in self.api.calls if c[1].endswith("members/search")]
        self.assertEqual(len(searches), 1)

    def test_refused_search_warns_once_and_keeps_text(self):
        api = FakeApi(guild_routes(search=d.Failure("Missing Access", status=403, code=50001)))
        text, ids, warnings = d.convert_mentions(api, GUILD, "@a1 and @b2", {})
        self.assertEqual(text, "@a1 and @b2")
        self.assertEqual(ids, [])
        self.assertEqual(len(warnings), 1)
        searches = [c for c in api.calls if c[1].endswith("members/search")]
        self.assertEqual(len(searches), 1)

    def test_other_search_failures_are_raised(self):
        api = FakeApi(guild_routes(search=d.Failure("server error", status=500)))
        with self.assertRaises(d.Failure):
            d.convert_mentions(api, GUILD, "@someone", {})

    def test_channel_name_becomes_a_link(self):
        text, _, _ = self.convert("see #agents")
        self.assertEqual(text, "see <#2>")

    def test_issue_reference_is_not_a_channel(self):
        text, _, _ = self.convert("fixed in repo#agents and #47")
        self.assertEqual(text, "fixed in repo#agents and #47")


class Channels(unittest.TestCase):
    def test_finds_text_channel_by_name(self):
        api = FakeApi(guild_routes())
        found, guild_id = d.find_channel(api, {}, "#agents")
        self.assertEqual((found["id"], guild_id), ("2", GUILD))

    def test_non_text_channel_is_not_found(self):
        api = FakeApi(guild_routes())
        with self.assertRaisesRegex(d.Failure, "no text channel #voice"):
            d.find_channel(api, {}, "voice")

    def test_numeric_name_is_fetched_as_an_id(self):
        cid = "123456789012345678"
        api = FakeApi({("GET", f"/channels/{cid}"): channel(cid, "x")})
        found, guild_id = d.find_channel(api, {}, cid)
        self.assertEqual((found["id"], guild_id), (cid, GUILD))

    def test_same_name_in_two_servers_is_ambiguous(self):
        api = FakeApi({
            ("GET", "/users/@me/guilds"): [{"id": "100", "name": "A"}, {"id": "200", "name": "B"}],
            ("GET", "/guilds/100/channels"): [channel("1", "general")],
            ("GET", "/guilds/200/channels"): [channel("5", "general")],
        })
        with self.assertRaisesRegex(d.Failure, "more than one server"):
            d.find_channel(api, {}, "general")
        found, _ = d.find_channel(api, {"server": "B"}, "general")
        self.assertEqual(found["id"], "5")

    def test_unknown_server_in_config_is_reported(self):
        api = FakeApi(guild_routes())
        with self.assertRaisesRegex(d.Failure, "not in a server"):
            d.find_channel(api, {"server": "Elsewhere"}, "general")

    def test_thread_must_be_a_thread(self):
        api = FakeApi({("GET", "/channels/2"): channel("2", "agents")})
        with self.assertRaisesRegex(d.Failure, "not a thread"):
            d.find_thread(api, "2")

    def test_missing_thread_is_not_found(self):
        api = FakeApi({("GET", "/channels/9"): d.Failure("Unknown Channel", status=404, code=10003)})
        with self.assertRaisesRegex(d.Failure, "thread 9 not found"):
            d.find_thread(api, "9")

    def test_no_channel_anywhere_is_an_error(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaisesRegex(d.Failure, "no channel given"):
                d.target(FakeApi({}), {}, args())

    def test_default_channel_comes_from_config(self):
        api = FakeApi(guild_routes())
        with mock.patch.dict(os.environ, {}, clear=True):
            found, _ = d.target(api, {"defaultChannel": "general"}, args())
        self.assertEqual(found["id"], "1")


class Post(unittest.TestCase):
    def routes(self, sent):
        routes = guild_routes(members=[member("7", "adam")])
        routes[("POST", "/channels/2/messages")] = lambda body, query: sent.append(body) or {"id": "55"}
        return routes

    def test_posts_header_and_converted_text(self):
        sent = []
        api = FakeApi(self.routes(sent))
        result = d.cmd_post(api, {}, args(channel="agents", message="hi @adam", agent="Scout", session="s", project="p"))
        self.assertEqual(sent[0]["content"], "👤 Scout  🎯 s  📦 p\nhi <@7>")
        self.assertEqual(sent[0]["allowed_mentions"], {"parse": [], "users": ["7"]})
        self.assertEqual(result["messageId"], "55")
        self.assertEqual(result["url"], f"https://discord.com/channels/{GUILD}/2/55")

    def test_without_header_fields_posts_the_text_alone(self):
        sent = []
        d.cmd_post(FakeApi(self.routes(sent)), {}, args(channel="agents", message="plain"))
        self.assertEqual(sent[0]["content"], "plain")

    def test_channel_list_is_fetched_only_for_a_hash(self):
        api = FakeApi(self.routes([]))
        d.cmd_post(api, {}, args(channel="agents", message="no channels here"))
        lookups = [c for c in api.calls if c[1].endswith("/channels")]
        self.assertEqual(len(lookups), 1)  # finding --channel itself
        d.cmd_post(api, {}, args(channel="agents", message="see #general"))
        lookups = [c for c in api.calls if c[1].endswith("/channels")]
        self.assertEqual(len(lookups), 3)

    def test_too_long_is_refused_not_truncated(self):
        sent = []
        with self.assertRaisesRegex(d.Failure, "limit is 2000"):
            d.cmd_post(FakeApi(self.routes(sent)), {}, args(channel="agents", message="x" * 2001))
        self.assertEqual(sent, [])

    def test_empty_message_is_refused(self):
        with self.assertRaisesRegex(d.Failure, "empty"):
            d.cmd_post(FakeApi(self.routes([])), {}, args(channel="agents", message="   "))

    def test_message_dash_reads_standard_input(self):
        sent = []
        with mock.patch.object(sys, "stdin", io.StringIO("from stdin\nline two")):
            d.cmd_post(FakeApi(self.routes(sent)), {}, args(channel="agents", message="-"))
        self.assertEqual(sent[0]["content"], "from stdin\nline two")


    # Exactly the file's text is posted, as a hook reading the file assumes.
    # @scenario gh-post: A Discord post or edit is read from its file
    def test_message_file_posts_the_files_text(self):
        sent = []
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "m.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("User says: yes\nsecond line ✓")
            d.cmd_post(FakeApi(self.routes(sent)), {}, args(channel="agents", message_file=path))
        self.assertEqual(sent[0]["content"], "User says: yes\nsecond line ✓")

    def test_message_file_dash_reads_standard_input_as_gh_body_file_does(self):
        sent = []
        with mock.patch.object(sys, "stdin", io.StringIO("piped")):
            d.cmd_post(FakeApi(self.routes(sent)), {}, args(channel="agents", message_file="-"))
        self.assertEqual(sent[0]["content"], "piped")

    def test_a_missing_or_empty_message_file_is_refused(self):
        sent = []
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(d.Failure, "cannot read --message-file"):
                d.cmd_post(FakeApi(self.routes(sent)), {}, args(channel="agents", message_file=os.path.join(tmp, "no")))
            path = os.path.join(tmp, "blank")
            with open(path, "w", encoding="utf-8") as f:
                f.write(" \n")
            with self.assertRaisesRegex(d.Failure, "empty"):
                d.cmd_post(FakeApi(self.routes(sent)), {}, args(channel="agents", message_file=path))
            path = os.path.join(tmp, "binary")
            with open(path, "wb") as f:
                f.write(b"\xff\xfe")
            with self.assertRaisesRegex(d.Failure, "cannot read --message-file"):
                d.cmd_post(FakeApi(self.routes(sent)), {}, args(channel="agents", message_file=path))
        self.assertEqual(sent, [])

    def test_post_and_edit_take_one_of_message_and_message_file(self):
        p = d.parser()
        self.assertEqual(p.parse_args(["post", "--message-file", "m.md"]).message_file, "m.md")
        self.assertEqual(p.parse_args(["edit", "--message-id", "5", "--message-file", "m.md"]).message_file, "m.md")
        for argv in (["post"], ["post", "--message", "x", "--message-file", "m.md"],
                     ["edit", "--message-id", "5"], ["edit", "--message-id", "5", "--message", "x", "--message-file", "m"]):
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                p.parse_args(argv)


    # A hook reads only the spellings --message and --message-file, so a shortened
    # option would post text the hook never saw.
    # @scenario gh-post: A Discord post or edit is read from its file
    def test_post_and_edit_refuse_a_shortened_message_option(self):
        p = d.parser()
        for argv in (["post", "--message-fil", "m.md"], ["post", "--message-f=m.md"],
                     ["edit", "--message-id", "5", "--message-fi", "m.md"]):
            with self.assertRaises(SystemExit), redirect_stderr(io.StringIO()):
                p.parse_args(argv)


class ReplyTo(unittest.TestCase):
    MSG = "123456789012345678"

    def routes(self, sent, target=None):
        routes = guild_routes(members=[member("7", "adam")])
        routes[("GET", f"/channels/2/messages/{self.MSG}")] = target if target is not None else {"id": self.MSG}
        routes[("POST", "/channels/2/messages")] = lambda body, query: sent.append(body) or {"id": "55"}
        return routes

    def test_reply_references_the_message_in_this_channel(self):
        sent = []
        result = d.cmd_post(FakeApi(self.routes(sent)), {}, args(channel="agents", message="agreed", reply_to=self.MSG))
        self.assertEqual(sent[0]["message_reference"],
                         {"message_id": self.MSG, "channel_id": "2", "fail_if_not_exists": True})
        self.assertEqual(result["replyTo"], self.MSG)

    def test_reply_does_not_ping_the_author_unless_mentioned(self):
        sent = []
        d.cmd_post(FakeApi(self.routes(sent)), {}, args(channel="agents", message="agreed", reply_to=self.MSG))
        self.assertEqual(sent[0]["allowed_mentions"], {"parse": [], "users": [], "replied_user": False})
        d.cmd_post(FakeApi(self.routes(sent)), {}, args(channel="agents", message="@adam agreed", reply_to=self.MSG))
        self.assertEqual(sent[1]["allowed_mentions"], {"parse": [], "users": ["7"], "replied_user": False})
        self.assertEqual(sent[1]["content"], "<@7> agreed")

    def test_a_message_elsewhere_or_deleted_fails_before_posting(self):
        sent = []
        missing = d.Failure("Unknown Message", status=404, code=10008)
        with self.assertRaisesRegex(d.Failure, "not in this channel or thread, or was deleted") as e:
            d.cmd_post(FakeApi(self.routes(sent, missing)), {}, args(channel="agents", message="hi", reply_to=self.MSG))
        self.assertEqual(sent, [])
        self.assertEqual(e.exception.status, 404)

    def test_other_lookup_failures_are_raised_as_they_are(self):
        outage = d.Failure("Internal", status=500)
        with self.assertRaisesRegex(d.Failure, "^Internal$"):
            d.cmd_post(FakeApi(self.routes([], outage)), {}, args(channel="agents", message="hi", reply_to=self.MSG))

    def test_reply_to_must_be_a_message_id(self):
        sent = []
        with self.assertRaisesRegex(d.Failure, "message id"):
            d.cmd_post(FakeApi(self.routes(sent)), {}, args(channel="agents", message="hi", reply_to="../55"))
        self.assertEqual(sent, [])

    def test_reply_to_in_non_ascii_digits_is_not_a_message_id(self):
        for digits in ("\uff11" * 18, "\u0661" * 18):
            with self.assertRaisesRegex(d.Failure, "message id"):
                d.cmd_post(FakeApi(self.routes([])), {}, args(channel="agents", message="hi", reply_to=digits))

    def test_a_reply_refused_at_posting_says_so(self):
        routes = self.routes([])
        routes[("POST", "/channels/2/messages")] = d.Failure("Invalid Form Body", status=400, code=50035)
        with self.assertRaisesRegex(d.Failure, "refused the reply"):
            d.cmd_post(FakeApi(routes), {}, args(channel="agents", message="hi", reply_to=self.MSG))

    def test_a_reply_in_a_thread_references_the_thread(self):
        sent = []
        routes = {("GET", "/channels/77"): channel("77", "notes", ctype=11),
                  ("GET", f"/channels/77/messages/{self.MSG}"): {"id": self.MSG},
                  ("POST", "/channels/77/messages"): lambda body, query: sent.append(body) or {"id": "56"}}
        d.cmd_post(FakeApi(routes), {}, args(thread="77", message="done", reply_to=self.MSG))
        self.assertEqual(sent[0]["message_reference"]["channel_id"], "77")

    def test_without_reply_to_nothing_changes(self):
        sent = []
        result = d.cmd_post(FakeApi(self.routes(sent)), {}, args(channel="agents", message="hi"))
        self.assertNotIn("message_reference", sent[0])
        self.assertEqual(sent[0]["allowed_mentions"], {"parse": [], "users": []})
        self.assertNotIn("replyTo", result)

    def test_the_command_line_takes_reply_to(self):
        self.assertEqual(d.parser().parse_args(["post", "--message", "x", "--reply-to", self.MSG]).reply_to, self.MSG)


class Edit(unittest.TestCase):
    def run_edit(self, old_content):
        sent = []
        routes = guild_routes()
        routes[("GET", "/channels/2/messages/55")] = {"id": "55", "content": old_content}
        routes[("PATCH", "/channels/2/messages/55")] = lambda body, query: sent.append(body) or {}
        d.cmd_edit(FakeApi(routes), {}, args(channel="agents", message_id="55", message="new text"))
        return sent[0]["content"]

    def test_keeps_the_original_header(self):
        self.assertEqual(self.run_edit("👤 Scout  🎯 s  📦 p\nold text"), "👤 Scout  🎯 s  📦 p\nnew text")

    # @scenario gh-post: A Discord post or edit is read from its file
    def test_message_file_replaces_the_text_keeping_the_header(self):
        sent = []
        routes = guild_routes()
        routes[("GET", "/channels/2/messages/55")] = {"id": "55", "content": "👤 Scout\nold text"}
        routes[("PATCH", "/channels/2/messages/55")] = lambda body, query: sent.append(body) or {}
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "m.md")
            with open(path, "w", encoding="utf-8") as f:
                f.write("User says: yes")
            d.cmd_edit(FakeApi(routes), {}, args(channel="agents", message_id="55", message_file=path))
        self.assertEqual(sent[0]["content"], "👤 Scout\nUser says: yes")

    def test_without_a_header_replaces_everything(self):
        self.assertEqual(self.run_edit("old text"), "new text")


class Read(unittest.TestCase):
    def test_keeps_readable_messages_and_their_threads(self):
        routes = guild_routes()
        routes[("GET", "/channels/2/messages")] = [
            {"id": "3", "type": 0, "timestamp": "t3", "author": {"username": "a"}, "content": "hi", "thread": {"id": "77"}},
            {"id": "2", "type": 7, "timestamp": "t2", "author": {"username": "b"}, "content": "joined"},
            {"id": "1", "type": 0, "timestamp": "t1", "author": {"username": "c"}, "content": "",
             "attachments": [{"url": "https://cdn/x.png"}]},
            {"id": "0", "type": 0, "timestamp": "t0", "author": {"username": "d"}, "content": " "},
        ]
        api = FakeApi(routes)
        result = d.cmd_read(api, {}, args(channel="agents", limit=10, before="9"))
        self.assertEqual([m["messageId"] for m in result["messages"]], ["3", "1"])
        self.assertEqual(result["messages"][0]["threadId"], "77")
        self.assertEqual(result["messages"][1]["attachments"], ["https://cdn/x.png"])
        self.assertEqual(api.calls[-1][3], {"limit": 10, "before": "9"})

    def test_a_full_page_names_where_the_next_starts_whatever_it_leaves_out(self):
        # @scenario answer-service: A Discord page with unreadable items is not the last
        routes = guild_routes()
        routes[("GET", "/channels/2/messages")] = [
            {"id": "100", "type": 0, "timestamp": "t2", "author": {"username": "a"}, "content": "hi"},
            {"id": "99", "type": 7, "timestamp": "t1", "author": {"username": "b"}, "content": ""},
        ]
        result = d.cmd_read(FakeApi(routes), {}, args(channel="agents", limit=2))
        self.assertEqual(([m["messageId"] for m in result["messages"]], result["nextBefore"]), (["100"], "99"))
        self.assertEqual(result["newest"], "100")
        self.assertNotIn("nextBefore", d.cmd_read(FakeApi(routes), {}, args(channel="agents", limit=3)))

    # Hand-written in the form of Discord's API messages, newest first: a
    # person's reply to post 12 by the relay (this script's bot, BOT), a
    # webhook's (author.bot absent), another bot's, a forward, the relay's own,
    # a person's plain message, and a malformed one.
    MESSAGES = [
        {"id": "16", "type": 19, "timestamp": "t16", "content": "<@500> which branch?",
         "author": {"id": "501", "username": "maya"},
         "message_reference": {"type": 0, "message_id": "12", "channel_id": "2", "guild_id": GUILD}},
        {"id": "15", "type": 0, "timestamp": "t15", "content": "deploy done", "webhook_id": "700",
         "author": {"id": "700", "username": "Deploys"}},
        {"id": "14", "type": 0, "timestamp": "t14", "content": "<@500> ship it?",
         "author": {"id": "902", "username": "igor-worker", "bot": True}},
        {"id": "13", "type": 0, "timestamp": "t13", "content": "fwd",
         "author": {"id": "501", "username": "maya"},
         "message_reference": {"type": 1, "message_id": "4", "channel_id": "1", "guild_id": GUILD}},
        {"id": "12", "type": 0, "timestamp": "t12", "content": "User says: main",
         "author": {"id": BOT, "username": "relay", "bot": True}},
        {"id": "9", "type": 0, "timestamp": "t9", "content": "plain", "author": {"id": "501", "username": "maya", "bot": False}},
        # Malformed: no author, and a reply type with no message_reference.
        {"id": "8", "type": 19, "timestamp": "t8", "content": "orphan"},
    ]

    def read_recorded(self):
        routes = guild_routes()
        routes[("GET", "/channels/2/messages")] = self.MESSAGES
        return {m["messageId"]: m for m in d.cmd_read(FakeApi(routes), {}, args(channel="agents"))["messages"]}

    # The answer service takes a message with the bot flag as an agent's, and finds the posts
    # of its own relay, the bot it posts as, by authorId.
    def test_tells_a_bots_or_webhooks_message_from_a_persons(self):
        got = self.read_recorded()
        self.assertEqual({i: m["bot"] for i, m in got.items()},
                         {"16": False, "15": True, "14": True, "13": False, "12": True, "9": False, "8": False})
        self.assertEqual((got["14"]["author"], got["14"]["authorId"]), ("igor-worker", "902"))
        self.assertEqual((got["12"]["author"], got["12"]["authorId"]), ("relay", BOT))
        self.assertEqual((got["8"]["author"], got["8"]["authorId"]), ("unknown", None))

    # On Discord, the answer service finds a reply to its relay's post by replyTo.
    # @scenario answer-service: Replies to the relay on each surface are questions
    def test_a_reply_names_the_message_it_answers(self):
        got = self.read_recorded()
        self.assertEqual(got["16"]["replyTo"], "12")
        self.assertEqual([i for i, m in got.items() if "replyTo" in m], ["16"])

    # In the form of Discord's API messages: flags bit 1 is IS_CROSSPOST, bit 0
    # CROSSPOSTED (a message in an announcement channel that was published).
    # @scenario answer-service: A Discord crosspost is a person's question
    def test_flags_a_crosspost(self):
        routes = guild_routes()
        routes[("GET", "/channels/2/messages")] = [
            {"id": "22", "type": 0, "timestamp": "t22", "content": "<@500> freeze tonight?", "webhook_id": "701",
             "flags": 2, "author": {"id": "701", "username": "Announcements #releases", "bot": True},
             "message_reference": {"type": 0, "message_id": "40", "channel_id": "41", "guild_id": "42"}},
            {"id": "21", "type": 0, "timestamp": "t21", "content": "<@500> freeze tonight?", "webhook_id": "700",
             "flags": 0, "author": {"id": "700", "username": "Deploys", "bot": True}},
            {"id": "20", "type": 0, "timestamp": "t20", "content": "published", "flags": 1,
             "author": {"id": "501", "username": "maya"}},
            {"id": "19", "type": 0, "timestamp": "t19", "content": "no flags", "author": {"id": "501", "username": "maya"}},
            {"id": "18", "type": 0, "timestamp": "t18", "content": "odd flags", "flags": True,
             "author": {"id": "501", "username": "maya"}},
        ]
        got = {m["messageId"]: m for m in d.cmd_read(FakeApi(routes), {}, args(channel="agents"))["messages"]}
        self.assertEqual({i: (m["bot"], m["crosspost"]) for i, m in got.items()},
                         {"22": (True, True), "21": (True, False), "20": (False, False),
                          "19": (False, False), "18": (False, False)})
        self.assertNotIn("replyTo", got["22"])

    def test_limit_out_of_range_is_refused(self):
        with self.assertRaisesRegex(d.Failure, "between 1 and 100"):
            d.cmd_read(FakeApi(guild_routes()), {}, args(channel="agents", limit=101))


class Roles(unittest.TestCase):
    USER = "123456789012345678"

    def test_lists_a_members_role_ids_in_the_channels_server(self):
        routes = guild_routes()
        routes[("GET", f"/guilds/{GUILD}/members/{self.USER}")] = {"user": {"id": self.USER}, "roles": ["7", 8]}
        result = d.cmd_roles(FakeApi(routes), {}, args(channel="agents", user=self.USER))
        self.assertEqual(result, {"user": self.USER, "roles": ["7", "8"], "member": True})

    def test_a_user_outside_the_server_holds_no_role(self):
        routes = guild_routes()
        routes[("GET", f"/guilds/{GUILD}/members/{self.USER}")] = d.Failure("Unknown Member", status=404)
        result = d.cmd_roles(FakeApi(routes), {}, args(channel="agents", user=self.USER))
        self.assertEqual(result, {"user": self.USER, "roles": [], "member": False})

    def test_refuses_a_user_that_is_no_id(self):
        with self.assertRaises(d.Failure):
            d.cmd_roles(FakeApi({}), {}, args(channel="agents", user="maya"))

    def test_parses_its_options(self):
        parsed = d.parser().parse_args(["roles", "--channel", "agents", "--user", self.USER])
        self.assertEqual((parsed.command, parsed.channel, parsed.user), ("roles", "agents", self.USER))


class Threads(unittest.TestCase):
    def test_lists_the_channels_active_threads(self):
        routes = guild_routes()
        routes[("GET", f"/guilds/{GUILD}/threads/active")] = {"threads": [
            {"id": "55", "name": "PR 47", "parent_id": "2"},
            {"id": "56", "name": "elsewhere", "parent_id": "3"},
        ], "members": []}
        result = d.cmd_threads(FakeApi(routes), {}, args(channel="agents"))
        self.assertEqual(result, {"channel": "#agents", "threads": [{"threadId": "55", "threadName": "PR 47"}]})

    def test_the_command_line_takes_a_channel(self):
        parsed = d.parser().parse_args(["threads", "--channel", "agents"])
        self.assertEqual((parsed.command, parsed.channel), ("threads", "agents"))
        self.assertIs(d.COMMANDS["threads"], d.cmd_threads)


class ReadThread(unittest.TestCase):
    """Reading a thread, in the form of Discord's API messages.

    The thread was started on message THREAD in channel PARENT; Discord gives
    such a thread its starting message's id. Discord puts a placeholder
    (type 21, no text) first in the thread to stand for that message."""

    THREAD = "770000000000000001"
    PARENT = "200000000000000002"
    PLACEHOLDER = {"id": "770000000000000002", "type": 21, "timestamp": "t1", "content": "",
                   "author": {"id": "501", "username": "maya"},
                   "message_reference": {"message_id": THREAD, "channel_id": PARENT, "guild_id": GUILD}}
    STARTER = {"id": THREAD, "type": 0, "timestamp": "t0", "content": "<@500> retry or fail fast?",
               "author": {"id": "501", "username": "maya"},
               "thread": {"id": THREAD, "name": "retries", "type": 11}}

    def read(self, starter):
        routes = {
            ("GET", f"/channels/{self.THREAD}"): channel(self.THREAD, "retries", ctype=11),
            ("GET", f"/channels/{self.THREAD}/messages"): [
                {"id": "770000000000000004", "type": 0, "timestamp": "t3", "content": "",
                 "author": {"id": "902", "username": "igor-worker", "bot": True},
                 "embeds": [{"title": "CI passed"}]},
                {"id": "770000000000000003", "type": 0, "timestamp": "t2", "content": "fail fast",
                 "author": {"id": "503", "username": "ana"}},
                self.PLACEHOLDER,
            ],
            ("GET", f"/channels/{self.PARENT}/messages/{self.THREAD}"): starter,
        }
        api = FakeApi(routes)
        return d.cmd_read(api, {}, args(thread=self.THREAD)), api

    # @scenario answer-service: A thread's first message is read through its placeholder
    def test_the_first_message_is_read_through_its_placeholder(self):
        result, _ = self.read(self.STARTER)
        messages = result["messages"]
        self.assertEqual([m["messageId"] for m in messages], ["770000000000000003", self.THREAD])
        first = messages[-1]
        self.assertEqual((first["content"], first["author"], first["bot"]), ("<@500> retry or fail fast?", "maya", False))
        self.assertNotIn("replyTo", first)

    def test_a_deleted_first_message_is_left_out(self):
        result, _ = self.read(d.Failure("Unknown Message", status=404, code=10008))
        self.assertEqual([m["messageId"] for m in result["messages"]], ["770000000000000003"])

    def test_other_failures_reading_the_first_message_are_raised(self):
        with self.assertRaisesRegex(d.Failure, "Missing Access"):
            self.read(d.Failure("Missing Access", status=403, code=50001))

    def test_a_placeholder_without_a_usable_reference_is_left_out(self):
        for reference in (None, {}, {"message_id": self.THREAD}, {"message_id": "../x", "channel_id": self.PARENT},
                          {"message_id": 7, "channel_id": self.PARENT}):
            placeholder = dict(self.PLACEHOLDER)
            if reference is None:
                del placeholder["message_reference"]
            else:
                placeholder["message_reference"] = reference
            with mock.patch.object(self, "PLACEHOLDER", placeholder):
                result, api = self.read(self.STARTER)
            self.assertEqual([m["messageId"] for m in result["messages"]], ["770000000000000003"])
            self.assertFalse([c for c in api.calls if c[1].startswith(f"/channels/{self.PARENT}")])

    def test_an_empty_first_message_is_left_out(self):
        result, _ = self.read(dict(self.STARTER, content="", embeds=[{"title": "x"}]))
        self.assertEqual([m["messageId"] for m in result["messages"]], ["770000000000000003"])


class Thread(unittest.TestCase):
    def test_existing_thread_is_a_conflict(self):
        routes = guild_routes()
        routes[("POST", "/channels/2/messages/55/threads")] = d.Failure("exists", status=400, code=160004)
        with self.assertRaises(d.Failure) as e:
            d.cmd_thread(FakeApi(routes), {}, args(channel="agents", message_id="55", name="notes"))
        self.assertEqual(e.exception.status, 409)

    def test_long_name_is_cut_to_the_limit(self):
        sent = []
        routes = guild_routes()
        routes[("POST", "/channels/2/messages/55/threads")] = lambda body, query: sent.append(body) or {"id": "77", "name": body["name"]}
        d.cmd_thread(FakeApi(routes), {}, args(channel="agents", message_id="55", name="n" * 150))
        self.assertEqual(len(sent[0]["name"]), 100)


class Permissions(unittest.TestCase):
    SEND = str(d.PERMISSIONS["sendMessages"])
    VIEW = d.PERMISSIONS["viewChannel"]

    def guild(self, everyone=0, bot_role=0, owner="1"):
        return {"id": GUILD, "owner_id": owner, "roles": [
            {"id": GUILD, "permissions": str(everyone)},
            {"id": "r1", "permissions": str(bot_role)},
        ]}

    def test_roles_add_up(self):
        perms = d.compute_permissions(self.guild(everyone=self.VIEW, bot_role=int(self.SEND)), ["r1"], BOT, [])
        self.assertTrue(perms & self.VIEW and perms & int(self.SEND))

    def test_role_overwrite_denies(self):
        overwrites = [{"id": "r1", "type": 0, "allow": "0", "deny": self.SEND}]
        perms = d.compute_permissions(self.guild(bot_role=int(self.SEND)), ["r1"], BOT, overwrites)
        self.assertFalse(perms & int(self.SEND))

    def test_member_overwrite_beats_role_overwrite(self):
        overwrites = [
            {"id": "r1", "type": 0, "allow": "0", "deny": self.SEND},
            {"id": BOT, "type": 1, "allow": self.SEND, "deny": "0"},
        ]
        perms = d.compute_permissions(self.guild(everyone=self.VIEW, bot_role=int(self.SEND)), ["r1"], BOT, overwrites)
        self.assertTrue(perms & int(self.SEND))

    def test_administrator_ignores_overwrites(self):
        overwrites = [{"id": GUILD, "type": 0, "allow": "0", "deny": self.SEND}]
        perms = d.compute_permissions(self.guild(bot_role=d.ADMINISTRATOR), ["r1"], BOT, overwrites)
        self.assertEqual(perms, d.ALL_PERMISSIONS)


class Identity(unittest.TestCase):
    def test_argument_then_environment_then_default(self):
        self.assertEqual(d.resolve_identity("reviewer", {"DISCORD_BOT_IDENTITY": "x"}), "reviewer")
        self.assertEqual(d.resolve_identity(None, {"DISCORD_BOT_IDENTITY": "x"}), "x")
        self.assertEqual(d.resolve_identity(None, {}), "default")

    def test_identity_cannot_reach_outside_the_config_folder(self):
        with self.assertRaises(d.Failure):
            d.resolve_identity("../secrets", {})

    def test_config_is_read_from_xdg_config_home(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "discord-bot"))
            with open(os.path.join(tmp, "discord-bot", "reviewer.json"), "w") as f:
                json.dump({"defaultChannel": "agents"}, f)
            config, path = d.load_config("reviewer", {"XDG_CONFIG_HOME": tmp})
        self.assertEqual(config, {"defaultChannel": "agents"})
        self.assertTrue(path.endswith("reviewer.json"))

    def test_missing_config_is_empty(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertEqual(d.load_config("nobody", {"XDG_CONFIG_HOME": tmp}), ({}, None))

    def test_config_that_is_not_an_object_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            os.makedirs(os.path.join(tmp, "discord-bot"))
            with open(os.path.join(tmp, "discord-bot", "x.json"), "w") as f:
                f.write("[]")
            with self.assertRaisesRegex(d.Failure, "JSON object"):
                d.load_config("x", {"XDG_CONFIG_HOME": tmp})


class Token(unittest.TestCase):
    def test_environment_wins_over_keychain(self):
        read = mock.Mock(return_value="from-keychain")
        self.assertEqual(d.resolve_token("default", {}, {"DISCORD_BOT_TOKEN": "from-env"}, read), "from-env")
        read.assert_not_called()

    def test_keychain_entry_defaults_to_the_identity(self):
        read = mock.Mock(return_value="tok")
        d.resolve_token("reviewer", {}, {}, read)
        read.assert_called_once_with("discord-bot", "reviewer")

    def test_config_can_name_an_existing_keychain_entry(self):
        read = mock.Mock(return_value="tok")
        d.resolve_token("me", {"keychain": {"service": "old-bridge", "account": "bot"}}, {}, read)
        read.assert_called_once_with("old-bridge", "bot")

    def test_no_token_says_how_to_provide_one(self):
        with self.assertRaisesRegex(d.Failure, "DISCORD_BOT_TOKEN"):
            d.resolve_token("x", {}, {}, lambda s, a: None)

    def test_macos_keychain_is_preferred_and_failures_are_none(self):
        run = mock.Mock(return_value=types.SimpleNamespace(returncode=44, stdout=""))
        self.assertIsNone(d.read_keychain("s", "a", run=run, which=lambda t: t == "security"))
        self.assertEqual(run.call_args[0][0][:2], ["security", "find-generic-password"])

    def test_linux_secret_tool_is_used_without_security(self):
        run = mock.Mock(return_value=types.SimpleNamespace(returncode=0, stdout="tok\n"))
        self.assertEqual(d.read_keychain("s", "a", run=run, which=lambda t: t == "secret-tool"), "tok")

    def test_no_keychain_tool_means_none(self):
        self.assertIsNone(d.read_keychain("s", "a", run=None, which=lambda t: None))


class EnvironmentToken(unittest.TestCase):
    """The environment's token belongs to DISCORD_BOT_IDENTITY's bot only."""

    def token_file(self, content):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, "token")
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)
        return path

    def test_another_identity_ignores_the_environment_token(self):
        read = mock.Mock(return_value="reviewer-token")
        env = {"DISCORD_BOT_TOKEN": "acme-token", "DISCORD_BOT_IDENTITY": "acme"}
        self.assertEqual(d.resolve_token("reviewer", {}, env, read), "reviewer-token")
        read.assert_called_once_with("discord-bot", "reviewer")

    def test_another_identity_ignores_the_default_identitys_token(self):
        read = mock.Mock(return_value="reviewer-token")
        self.assertEqual(d.resolve_token("reviewer", {}, {"DISCORD_BOT_TOKEN": "default-token"}, read),
                         "reviewer-token")

    def test_the_environment_token_applies_to_discord_bot_identity(self):
        read = mock.Mock(return_value="from-keychain")
        env = {"DISCORD_BOT_TOKEN": "acme-token", "DISCORD_BOT_IDENTITY": "acme"}
        self.assertEqual(d.resolve_token("acme", {}, env, read), "acme-token")
        read.assert_not_called()

    def test_the_environment_token_applies_to_default_when_no_identity_is_named(self):
        read = mock.Mock(return_value="from-keychain")
        self.assertEqual(d.resolve_token("default", {}, {"DISCORD_BOT_TOKEN": "t"}, read), "t")
        read.assert_not_called()

    def test_a_borrowed_token_is_refused_with_the_reason(self):
        env = {"DISCORD_BOT_TOKEN": "acme-token", "DISCORD_BOT_IDENTITY": "acme"}
        with self.assertRaisesRegex(d.Failure, "belongs to identity 'acme'.*never lent"):
            d.resolve_token("reviewer", {}, env, lambda s, a: None)

    def test_the_advice_puts_identity_before_the_command(self):
        with self.assertRaisesRegex(d.Failure, "--identity x store-token"):
            d.resolve_token("x", {}, {}, lambda s, a: None)
        self.assertEqual(d.parser().parse_args(["--identity", "x", "store-token"]).command, "store-token")

    def test_token_file_is_read_and_stripped(self):
        path = self.token_file("  file-token\n\n")
        read = mock.Mock()
        self.assertEqual(d.resolve_token("default", {}, {"DISCORD_BOT_TOKEN_FILE": path}, read), "file-token")
        read.assert_not_called()

    def test_token_file_belongs_to_one_identity_too(self):
        path = self.token_file("acme-token\n")
        read = mock.Mock(return_value="reviewer-token")
        env = {"DISCORD_BOT_TOKEN_FILE": path, "DISCORD_BOT_IDENTITY": "acme"}
        self.assertEqual(d.resolve_token("acme", {}, env, read), "acme-token")
        self.assertEqual(d.resolve_token("reviewer", {}, env, read), "reviewer-token")

    def test_a_missing_token_file_fails_without_falling_back(self):
        read = mock.Mock(return_value="from-keychain")
        env = {"DISCORD_BOT_TOKEN_FILE": os.path.join(tempfile.gettempdir(), "no-such-discord-token")}
        with self.assertRaisesRegex(d.Failure, "cannot read DISCORD_BOT_TOKEN_FILE"):
            d.resolve_token("default", {}, env, read)
        read.assert_not_called()

    def test_an_unreadable_token_file_fails(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaisesRegex(d.Failure, "cannot read DISCORD_BOT_TOKEN_FILE"):
                d.resolve_token("default", {}, {"DISCORD_BOT_TOKEN_FILE": tmp}, lambda s, a: "k")

    def test_an_empty_token_file_fails(self):
        with self.assertRaisesRegex(d.Failure, "is empty"):
            d.resolve_token("default", {}, {"DISCORD_BOT_TOKEN_FILE": self.token_file(" \n")}, lambda s, a: "k")

    def test_a_token_file_with_more_than_the_token_fails(self):
        path = self.token_file("DISCORD_BOT_TOKEN=a\nother=b\n")
        with self.assertRaisesRegex(d.Failure, "only the token"):
            d.resolve_token("default", {}, {"DISCORD_BOT_TOKEN_FILE": path}, lambda s, a: "k")

    def test_a_binary_token_file_fails(self):
        path = self.token_file("")
        with open(path, "wb") as f:
            f.write(b"\xff\xfe")
        with self.assertRaisesRegex(d.Failure, "not a text file"):
            d.resolve_token("default", {}, {"DISCORD_BOT_TOKEN_FILE": path}, lambda s, a: "k")

    def test_both_token_variables_are_refused(self):
        env = {"DISCORD_BOT_TOKEN": "a", "DISCORD_BOT_TOKEN_FILE": self.token_file("b")}
        with self.assertRaisesRegex(d.Failure, "not both"):
            d.resolve_token("default", {}, env, lambda s, a: "k")

    def test_blank_variables_count_as_unset(self):
        env = {"DISCORD_BOT_TOKEN": "  ", "DISCORD_BOT_TOKEN_FILE": ""}
        self.assertEqual(d.resolve_token("default", {}, env, lambda s, a: "k"), "k")


    def test_a_byte_order_mark_is_not_part_of_the_token(self):
        path = self.token_file("\ufeffabc.def\n")
        self.assertEqual(d.resolve_token("default", {}, {"DISCORD_BOT_TOKEN_FILE": path}, lambda s, a: "k"), "abc.def")

    def test_a_non_ascii_token_fails_without_echoing_it(self):
        path = self.token_file("abc\u200bsecret\n")
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tempfile.gettempdir(),
                                          "DISCORD_BOT_TOKEN_FILE": path}, clear=True), \
                mock.patch.object(d, "read_keychain", return_value=None), \
                mock.patch.object(sys, "stderr", io.StringIO()), redirect_stdout(out):
            code = d.main(["read", "--channel", "x"])
        self.assertEqual(code, 1)
        self.assertNotIn("secret", out.getvalue())
        self.assertNotIn("unexpected", out.getvalue())

    def test_an_inline_token_with_a_line_break_fails_without_echoing_it(self):
        with self.assertRaises(d.Failure) as e:
            d.resolve_token("default", {}, {"DISCORD_BOT_TOKEN": "abc\nsecret"}, lambda s, a: "k")
        self.assertNotIn("secret", str(e.exception))

    def test_advice_for_another_identity_names_discord_bot_identity(self):
        with self.assertRaisesRegex(d.Failure, "DISCORD_BOT_IDENTITY=reviewer"):
            d.resolve_token("reviewer", {}, {}, lambda s, a: None)

TERMINAL = types.SimpleNamespace(isatty=lambda: True)
NO_TERMINAL = types.SimpleNamespace(isatty=lambda: False)


class StoreToken(unittest.TestCase):
    def setUp(self):
        # The tests run with or without a terminal; store-token needs one.
        patcher = mock.patch.object(d.sys, "stdin", TERMINAL)
        patcher.start()
        self.addCleanup(patcher.stop)

    def prompt(self, getpass_effect, stdin=TERMINAL):
        """Run store-token with a fake getpass; returns the Failure, the getpass mock and the keychain calls."""
        run = mock.Mock(return_value=types.SimpleNamespace(returncode=0, stdout="", stderr=""))
        args = types.SimpleNamespace(identity="acme")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(d.sys, "stdin", stdin), \
                mock.patch.object(d.getpass, "getpass", side_effect=getpass_effect) as fake, \
                self.assertRaises(d.Failure) as e:
            d.cmd_store_token(args, {"XDG_CONFIG_HOME": tmp}, run=run,
                              which=lambda t: t == "secret-tool", make_api=accepting_api)
        return e.exception, fake, run.call_args_list

    def test_without_a_terminal_it_refuses_before_prompting(self):
        failure, fake, calls = self.prompt(lambda prompt: "tok", stdin=NO_TERMINAL)
        self.assertIn("terminal window", str(failure))
        self.assertIn("'!' prefix", str(failure))
        fake.assert_not_called()
        self.assertEqual(calls, [])

    def test_without_a_terminal_main_prints_a_clean_error(self):
        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(d.sys, "stdin", NO_TERMINAL), \
                mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tmp}), \
                mock.patch.object(d.getpass, "getpass") as fake, \
                redirect_stdout(out), mock.patch.object(sys, "stderr", err):
            code = d.main(["--identity", "acme", "store-token"])
        self.assertEqual(code, 1)
        self.assertIn("terminal window", json.loads(out.getvalue())["error"])
        self.assertEqual(err.getvalue(), "")
        fake.assert_not_called()

    def test_no_stdin_at_all_refuses(self):
        failure, fake, _ = self.prompt(lambda prompt: "tok", stdin=None)
        self.assertIn("terminal window", str(failure))
        fake.assert_not_called()

    def test_end_of_input_at_the_prompt_is_no_token_entered(self):
        failure, _, calls = self.prompt(EOFError())
        self.assertEqual(str(failure), "no token entered")
        self.assertEqual(calls, [])

    def test_the_prompt_names_the_identity(self):
        _, fake, _ = self.prompt(EOFError())
        self.assertIn("'acme'", fake.call_args.args[0])

    def test_getpass_falling_back_to_an_echoing_read_is_refused(self):
        read = mock.Mock(return_value="s3cret")

        def getpass_that_falls_back(prompt):
            # What getpass does when it can't turn echo off: issue a GetPassWarning
            # (a warning, not an exception), then read with echo on.
            d.warnings.warn("Can not control echo on the terminal.", d.getpass.GetPassWarning, stacklevel=2)
            return read()
        failure, _, calls = self.prompt(getpass_that_falls_back)
        self.assertIn("could not hide the input", str(failure))
        read.assert_not_called()
        self.assertEqual(calls, [])

    def store(self, identity, env):
        run = mock.Mock(return_value=types.SimpleNamespace(returncode=0, stderr=""))
        args = types.SimpleNamespace(identity=identity)
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(d.getpass, "getpass", return_value="tok"):
            result = d.cmd_store_token(args, {"XDG_CONFIG_HOME": tmp, **env}, run=run,
                                       which=lambda t: t == "secret-tool", make_api=accepting_api)
        self.assertEqual(run.call_args[0][0][:2], ["secret-tool", "store"])
        return result

    def test_warns_when_the_environment_token_overrides_this_identity(self):
        result = self.store("acme", {"DISCORD_BOT_TOKEN": "t", "DISCORD_BOT_IDENTITY": "acme"})
        self.assertIn("overrides the stored token", result["warnings"][0])
        self.assertIn("DISCORD_BOT_TOKEN", result["warnings"][0])

    def test_warns_for_default_and_a_token_file(self):
        result = self.store("default", {"DISCORD_BOT_TOKEN_FILE": "/x"})
        self.assertIn("DISCORD_BOT_TOKEN_FILE", result["warnings"][0])

    def test_no_warning_for_another_identity(self):
        result = self.store("reviewer", {"DISCORD_BOT_TOKEN": "t", "DISCORD_BOT_IDENTITY": "acme"})
        self.assertNotIn("warnings", result)

    def test_no_warning_without_an_environment_token(self):
        self.assertNotIn("warnings", self.store("acme", {}))

    def store_with_security(self, readback="s3cret\n", add_rc=0, find_rc=0, add_stderr=""):
        def run(cmd, **kwargs):
            if cmd[1] == "add-generic-password":
                return types.SimpleNamespace(returncode=add_rc, stdout="", stderr=add_stderr)
            return types.SimpleNamespace(returncode=find_rc, stdout=readback, stderr="not found")
        run = mock.Mock(side_effect=run)
        args = types.SimpleNamespace(identity="acme")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(d.getpass, "getpass", return_value=" s3cret\n"):
            try:
                result = d.cmd_store_token(args, {"XDG_CONFIG_HOME": tmp}, run=run, which=lambda t: t == "security",
                                           make_api=accepting_api)
            except d.Failure as e:
                result = e
        return result, run.call_args_list

    def test_security_gets_the_token_twice_on_standard_input_never_as_an_argument(self):
        result, calls = self.store_with_security()
        self.assertEqual(result["stored"], True)
        add = calls[0]
        self.assertEqual(add.args[0], ["security", "add-generic-password", "-U", "-s", "discord-bot", "-a", "acme", "-w"])
        self.assertEqual(add.kwargs["input"], "s3cret\ns3cret\n")
        for call in calls:
            self.assertNotIn("s3cret", " ".join(call.args[0]))

    def test_security_runs_with_no_terminal_to_prompt_on(self):
        # With a controlling terminal, `security` prompts there and ignores standard input.
        _, calls = self.store_with_security()
        self.assertIs(calls[0].kwargs.get("start_new_session"), True)

    def test_the_stored_token_is_read_back(self):
        _, calls = self.store_with_security()
        self.assertEqual(len(calls), 2)
        self.assertEqual(calls[1].args[0], ["security", "find-generic-password", "-s", "discord-bot", "-a", "acme", "-w"])

    def test_an_empty_read_back_fails(self):
        # `security` exits 0 after storing an empty password when the second copy is missing.
        result, _ = self.store_with_security(readback="\n")
        self.assertIsInstance(result, d.Failure)
        self.assertIn("does not hold the token entered", str(result))

    def test_a_different_read_back_fails_without_echoing_either_token(self):
        result, _ = self.store_with_security(readback="other-secret\n")
        self.assertIsInstance(result, d.Failure)
        self.assertNotIn("s3cret", str(result))
        self.assertNotIn("other-secret", str(result))

    def test_a_failed_read_back_fails(self):
        result, _ = self.store_with_security(find_rc=44)
        self.assertIsInstance(result, d.Failure)
        self.assertIn("could not read back", str(result))

    def test_a_failed_store_skips_the_read_back_and_drops_the_prompts(self):
        result, calls = self.store_with_security(
            add_rc=1, add_stderr="password data for new item: retype password for new item: security: denied\n")
        self.assertIsInstance(result, d.Failure)
        self.assertEqual(str(result), "storing the token failed: security: denied")
        self.assertEqual(len(calls), 1)

    def test_no_keychain_tool_advice_names_the_identity(self):
        args = types.SimpleNamespace(identity="reviewer")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(d.getpass, "getpass", return_value="tok"), \
                self.assertRaisesRegex(d.Failure, "DISCORD_BOT_IDENTITY=reviewer"):
            d.cmd_store_token(args, {"XDG_CONFIG_HOME": tmp}, run=None, which=lambda t: None, make_api=accepting_api)

    def store_checked(self, answer, token="s3cret"):
        """Store `token` with Discord answering /users/@me with `answer`.

        Returns the result or Failure, the calls made to the fake keychain tool
        (empty when nothing was stored), and the tokens sent to Discord.
        """
        run = mock.Mock(return_value=types.SimpleNamespace(returncode=0, stdout="", stderr=""))
        checked = []

        def make_api(tok):
            checked.append(tok)
            return FakeApi({("GET", "/users/@me"): answer})
        args = types.SimpleNamespace(identity="acme")
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(d.getpass, "getpass", return_value=token):
            try:
                result = d.cmd_store_token(args, {"XDG_CONFIG_HOME": tmp}, run=run,
                                           which=lambda t: t == "secret-tool", make_api=make_api)
            except d.Failure as e:
                result = e
        return result, run.call_args_list, checked

    def test_the_token_is_checked_with_discord_and_the_bot_named(self):
        result, calls, checked = self.store_checked({"id": BOT, "username": "acme-agent"})
        self.assertEqual(checked, ["s3cret"])
        self.assertEqual(result["bot"], "acme-agent")
        self.assertEqual(len(calls), 1)

    def test_a_rejected_token_is_not_stored_and_not_echoed(self):
        result, calls, _ = self.store_checked(d.Failure("401: Unauthorized", status=401))
        self.assertIsInstance(result, d.Failure)
        self.assertEqual(calls, [])
        self.assertIn("Client Secret", str(result))
        self.assertIn("Public Key", str(result))
        self.assertNotIn("s3cret", str(result))

    def test_a_network_failure_refuses_to_store(self):
        result, calls, _ = self.store_checked(d.Failure("cannot reach Discord: timed out"))
        self.assertIsInstance(result, d.Failure)
        self.assertEqual(calls, [])
        self.assertIn("could not check the token", str(result))
        self.assertIn("timed out", str(result))

    def test_an_answer_without_a_username_refuses_to_store(self):
        result, calls, _ = self.store_checked({"id": BOT})
        self.assertIsInstance(result, d.Failure)
        self.assertEqual(calls, [])

    def test_an_empty_or_non_string_username_refuses_to_store(self):
        for username in ("", 5):
            with self.subTest(username=username):
                result, calls, _ = self.store_checked({"id": BOT, "username": username})
                self.assertIsInstance(result, d.Failure)
                self.assertIn("named no bot", str(result))
                self.assertEqual(calls, [])

    def test_a_discord_error_keeps_its_status_and_code(self):
        result, _, _ = self.store_checked(d.Failure("Service unavailable", status=503, code=0))
        self.assertEqual((result.status, result.code), (503, 0))
        result, _, _ = self.store_checked(d.Failure("Missing Access", status=403, code=50001))
        self.assertEqual((result.status, result.code), (403, 50001))

    def test_empty_input_says_no_token_was_entered_and_asks_nobody(self):
        result, calls, checked = self.store_checked({"username": "x"}, token="  \n")
        self.assertEqual(str(result), "no token entered")
        self.assertEqual((calls, checked), ([], []))

    def test_a_token_with_a_space_is_refused_before_any_request_without_echoing_it(self):
        # Python's HTTP library would reject the header with an error quoting the token.
        result, calls, checked = self.store_checked({"username": "x"}, token="Bot s3cret")
        self.assertIsInstance(result, d.Failure)
        self.assertEqual((calls, checked), ([], []))
        self.assertNotIn("s3cret", str(result))


def accepting_api(token):
    return FakeApi({("GET", "/users/@me"): {"id": BOT, "username": "acme-agent"}})


class ForgetToken(unittest.TestCase):
    def forget(self, tool, answers, env=None, config=None):
        """Run forget-token with only `tool` installed.

        `answers` maps a command's first two words to (returncode, stdout, stderr);
        a command not listed gets (0, "", ""), a success.
        """
        def run(cmd, **kwargs):
            rc, out, err = answers.get(tuple(cmd[:2]), (0, "", ""))
            return types.SimpleNamespace(returncode=rc, stdout=out, stderr=err)
        run = mock.Mock(side_effect=run)
        args = types.SimpleNamespace(identity="acme")
        with tempfile.TemporaryDirectory() as tmp:
            if config is not None:
                os.makedirs(os.path.join(tmp, "discord-bot"))
                with open(os.path.join(tmp, "discord-bot", "acme.json"), "w") as f:
                    json.dump(config, f)
            try:
                result = d.cmd_forget_token(args, {"XDG_CONFIG_HOME": tmp, **(env or {})}, run=run,
                                            which=lambda t: t == tool)
            except d.Failure as e:
                result = e
        return result, [c.args[0] for c in run.call_args_list]

    GONE = ("security", "find-generic-password")

    def test_macos_deletes_the_entry(self):
        result, cmds = self.forget("security", {self.GONE: (44, "", "not found")})
        self.assertEqual(cmds[0], ["security", "delete-generic-password", "-s", "discord-bot", "-a", "acme"])
        self.assertIs(result["removed"], True)
        self.assertNotIn("warnings", result)

    def test_macos_reports_when_nothing_was_stored(self):
        result, cmds = self.forget("security", {("security", "delete-generic-password"): (44, "", "not found")})
        self.assertIs(result["removed"], False)
        self.assertIn("no token was stored", result["warnings"][0])
        self.assertEqual(len(cmds), 1)

    def test_macos_failure_is_an_error(self):
        result, _ = self.forget("security", {("security", "delete-generic-password"): (1, "", "denied")})
        self.assertIsInstance(result, d.Failure)
        self.assertIn("denied", str(result))

    def test_macos_warns_when_another_entry_still_holds_a_token(self):
        result, _ = self.forget("security", {self.GONE: (0, "older\n", "")})
        self.assertIn("still holds a token", result["warnings"][0])
        self.assertNotIn("older", json.dumps(result))

    def test_the_config_keychain_override_is_honoured(self):
        _, cmds = self.forget("security", {self.GONE: (44, "", "")},
                              config={"keychain": {"service": "svc", "account": "acct"}})
        self.assertEqual(cmds[0], ["security", "delete-generic-password", "-s", "svc", "-a", "acct"])

    def test_linux_looks_up_then_clears(self):
        answers = {("secret-tool", "lookup"): (0, "tok", "")}
        calls = []

        def run(cmd, **kwargs):
            calls.append(cmd)
            # After the clear, the lookup finds nothing.
            cleared = any(c[1] == "clear" for c in calls)
            rc, out, err = (1, "", "") if cleared and cmd[1] == "lookup" else answers.get(tuple(cmd[:2]), (0, "", ""))
            return types.SimpleNamespace(returncode=rc, stdout=out, stderr=err)
        with tempfile.TemporaryDirectory() as tmp:
            result = d.cmd_forget_token(types.SimpleNamespace(identity="acme"), {"XDG_CONFIG_HOME": tmp},
                                        run=run, which=lambda t: t == "secret-tool")
        self.assertIn(["secret-tool", "clear", "service", "discord-bot", "account", "acme"], calls)
        self.assertIs(result["removed"], True)
        self.assertNotIn("warnings", result)

    def test_linux_reports_when_nothing_was_stored_without_clearing(self):
        result, cmds = self.forget("secret-tool", {("secret-tool", "lookup"): (1, "", "")})
        self.assertIs(result["removed"], False)
        self.assertEqual([c[1] for c in cmds], ["lookup"])

    def test_linux_lookup_error_is_an_error(self):
        result, _ = self.forget("secret-tool", {("secret-tool", "lookup"): (1, "", "no secret service")})
        self.assertIsInstance(result, d.Failure)

    def test_warns_that_the_environment_still_supplies_a_token(self):
        result, _ = self.forget("security", {self.GONE: (44, "", "")},
                                env={"DISCORD_BOT_TOKEN_FILE": "/x", "DISCORD_BOT_IDENTITY": "acme"})
        self.assertIn("DISCORD_BOT_TOKEN_FILE", result["warnings"][-1])
        self.assertIn("still supplies", result["warnings"][-1])

    def test_no_environment_warning_for_another_identity(self):
        result, _ = self.forget("security", {self.GONE: (44, "", "")}, env={"DISCORD_BOT_TOKEN": "t"})
        self.assertNotIn("warnings", result)

    def test_no_keychain_tool_is_an_error(self):
        result, _ = self.forget(None, {})
        self.assertIsInstance(result, d.Failure)

    def test_main_runs_it_without_a_token(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tempfile.gettempdir()}, clear=True), \
                mock.patch.object(d, "cmd_forget_token", return_value={"removed": False}) as forget, \
                redirect_stdout(out):
            code = d.main(["--identity", "nobody-here", "forget-token"])
        self.assertEqual(code, 0)
        self.assertEqual(forget.call_args.args[0].identity, "nobody-here")


class Http(unittest.TestCase):
    def response(self, payload):
        resp = mock.MagicMock()
        resp.read.return_value = json.dumps(payload).encode()
        resp.__enter__.return_value = resp
        return resp

    def http_error(self, code, payload):
        return urllib.error.HTTPError("u", code, "reason", {}, io.BytesIO(json.dumps(payload).encode()))

    def test_rate_limit_waits_and_retries(self):
        sleeps = []
        opener = mock.Mock(side_effect=[self.http_error(429, {"retry_after": 0.5}), self.response({"ok": 1})])
        api = d.Api("t", opener=opener, sleep=sleeps.append)
        self.assertEqual(api.request("GET", "/x"), {"ok": 1})
        self.assertEqual(sleeps, [0.5])

    def test_persistent_rate_limit_gives_up(self):
        opener = mock.Mock(side_effect=lambda *a, **k: (_ for _ in ()).throw(self.http_error(429, {"retry_after": 0})))
        with self.assertRaisesRegex(d.Failure, "rate limited"):
            d.Api("t", opener=opener, sleep=lambda s: None).request("GET", "/x")

    def test_discord_error_carries_status_and_code(self):
        opener = mock.Mock(side_effect=self.http_error(403, {"message": "Missing Access", "code": 50001}))
        with self.assertRaises(d.Failure) as e:
            d.Api("t", opener=opener).request("GET", "/x")
        self.assertEqual((e.exception.status, e.exception.code), (403, 50001))
        self.assertTrue(e.exception.no_access())

    def test_token_and_body_are_sent(self):
        opener = mock.Mock(return_value=self.response({}))
        d.Api("secret", opener=opener).request("POST", "/m", body={"a": 1}, query={"limit": 2})
        req = opener.call_args[0][0]
        self.assertEqual(req.get_header("Authorization"), "Bot secret")
        self.assertEqual(req.full_url, d.API + "/m?limit=2")
        self.assertEqual(json.loads(req.data), {"a": 1})


class Main(unittest.TestCase):
    def test_failure_prints_json_and_exits_1(self):
        out = io.StringIO()
        with mock.patch.dict(os.environ, {"XDG_CONFIG_HOME": tempfile.gettempdir()}, clear=True), \
                mock.patch.object(d, "read_keychain", return_value=None), redirect_stdout(out):
            code = d.main(["--identity", "nobody-here", "read", "--channel", "x"])
        self.assertEqual(code, 1)
        result = json.loads(out.getvalue())
        self.assertFalse(result["ok"])
        self.assertIn("no bot token", result["error"])


class Regressions(unittest.TestCase):
    """Bugs found by bug-hunter; each test failed before its fix."""

    def mentions(self, text, members):
        api = FakeApi(guild_routes(members=members))
        return d.convert_mentions(api, GUILD, text, {"agents": "2"}), api

    def test_network_error_after_connect_is_reported_as_json(self):
        for exc in (TimeoutError("The read operation timed out"), ConnectionResetError(54, "reset")):
            out = io.StringIO()
            api = d.Api("t", opener=mock.Mock(side_effect=exc))
            with mock.patch.object(d, "load_config", return_value=({}, None)), \
                    mock.patch.object(d, "resolve_token", return_value="t"), \
                    mock.patch.object(d, "Api", return_value=api), redirect_stdout(out):
                code = d.main(["read", "--channel", "123"])
            self.assertEqual(code, 1)
            self.assertFalse(json.loads(out.getvalue())["ok"])

    def test_numeric_server_in_config_is_treated_as_an_id(self):
        api = FakeApi(guild_routes())
        found, _ = d.find_channel(api, {"server": int(GUILD)}, "agents")
        self.assertEqual(found["id"], "2")

    def test_numeric_default_channel_in_config_is_treated_as_an_id(self):
        cid = 123456789012345678
        api = FakeApi({("GET", f"/channels/{cid}"): channel(str(cid), "x")})
        with mock.patch.dict(os.environ, {}, clear=True):
            found, _ = d.target(api, {"defaultChannel": cid}, args())
        self.assertEqual(found["id"], str(cid))

    def test_hyphenated_handle_is_matched_whole(self):
        (text, ids, _), api = self.mentions("ping @acme-reviewer please",
                                            [member("9", "acme"), member("10", "acme-reviewer")])
        self.assertEqual(text, "ping <@10> please")
        self.assertEqual(ids, ["10"])

    def test_sentence_ending_period_is_not_part_of_the_handle(self):
        (text, ids, warnings), _ = self.mentions("Thanks @adam.", [member("8", "adam")])
        self.assertEqual(text, "Thanks <@8>.")
        self.assertEqual(warnings, [])

    def test_code_and_urls_are_left_alone(self):
        text_in = "see https://medium.com/@adam/post and `git log --author=@adam #agents`\n```\n@adam #agents\n```"
        (text, ids, _), _ = self.mentions(text_in, [member("8", "adam")])
        self.assertEqual(text, text_in)
        self.assertEqual(ids, [])

    def test_edit_keeps_a_header_without_an_agent(self):
        sent = []
        routes = guild_routes()
        routes[("GET", "/channels/2/messages/55")] = {"id": "55", "content": "🎯 pr-review  📦 repo#47\nold text"}
        routes[("PATCH", "/channels/2/messages/55")] = lambda body, query: sent.append(body) or {}
        d.cmd_edit(FakeApi(routes), {}, args(channel="agents", message_id="55", message="new text"))
        self.assertEqual(sent[0]["content"], "🎯 pr-review  📦 repo#47\nnew text")

    def test_no_view_channel_means_no_other_channel_permission(self):
        view, send = d.PERMISSIONS["viewChannel"], d.PERMISSIONS["sendMessages"]
        guild = {"id": GUILD, "owner_id": "1", "roles": [{"id": GUILD, "permissions": str(view | send)}]}
        overwrites = [{"id": GUILD, "type": 0, "allow": "0", "deny": str(view)}]
        self.assertEqual(d.compute_permissions(guild, [], BOT, overwrites), 0)

    def test_channel_named_with_digits_is_found_by_name(self):
        routes = guild_routes()
        routes[("GET", f"/guilds/{GUILD}/channels")] = [channel("1", "general"), channel("7", "2024")]
        found, _ = d.find_channel(FakeApi(routes), {}, "2024")
        self.assertEqual(found["id"], "7")


    def test_double_backtick_code_is_left_alone(self):
        (text, ids, _), _ = self.mentions("see ``@adam`` here", [member("8", "adam")])
        self.assertEqual(text, "see ``@adam`` here")
        self.assertEqual(ids, [])

    def test_an_unmatched_backtick_does_not_hide_later_mentions(self):
        for text_in, expected in (
            ("Press the ` key, then @adam please review", "Press the ` key, then <@8> please review"),
            ("Use `` ` `` to quote; @adam please review", "Use `` ` `` to quote; <@8> please review"),
        ):
            (text, ids, _), _ = self.mentions(text_in, [member("8", "adam")])
            self.assertEqual(text, expected)
            self.assertEqual(ids, ["8"])

    def test_same_channel_name_twice_in_one_server_says_to_use_the_id(self):
        routes = guild_routes()
        routes[("GET", f"/guilds/{GUILD}/channels")] = [channel("1", "agents"), channel("2", "agents")]
        with self.assertRaisesRegex(d.Failure, "channel id"):
            d.find_channel(FakeApi(routes), {"server": GUILD}, "agents")

    def test_mention_in_underscore_emphasis_is_converted(self):
        for text_in, expected in (("_@adam_ please look", "_<@8>_ please look"),
                                  ("__@adam__ please look", "__<@8>__ please look")):
            (text, ids, _), _ = self.mentions(text_in, [member("8", "adam")])
            self.assertEqual(text, expected)
            self.assertEqual(ids, ["8"])

    def test_http_error_with_unreadable_body_keeps_its_status(self):
        fp = mock.Mock()
        fp.read.side_effect = ConnectionResetError(54, "reset")
        err = urllib.error.HTTPError("u", 503, "Service Unavailable", {}, fp)
        with self.assertRaises(d.Failure) as e:
            d.Api("t", opener=mock.Mock(side_effect=err)).request("GET", "/x")
        self.assertEqual(e.exception.status, 503)


    def test_non_ascii_name_never_pings_a_prefix_match(self):
        (text, ids, warnings), _ = self.mentions("thanks @José for the review",
                                                 [member("1", "josh"), member("2", "jose")])
        self.assertEqual(ids, [])
        self.assertEqual(text, "thanks @José for the review")
        self.assertEqual(len(warnings), 1)

    def test_underscore_emphasis_prefers_the_exact_name(self):
        (text, ids, _), _ = self.mentions("_@adam_ please look",
                                          [member("8", "adam"), member("9", "adam_smith")])
        self.assertEqual(text, "_<@8>_ please look")
        self.assertEqual(ids, ["8"])

    def test_output_is_ascii_so_any_stdout_encoding_can_print_it(self):
        routes = guild_routes()
        routes[("GET", "/channels/2/messages")] = [
            {"id": "3", "type": 0, "timestamp": "t", "author": {"username": "a"}, "content": "ship it 🚀"}]
        out = io.StringIO()
        with mock.patch.object(d, "load_config", return_value=({}, None)), \
                mock.patch.object(d, "resolve_token", return_value="t"), \
                mock.patch.object(d, "Api", return_value=FakeApi(routes)), redirect_stdout(out):
            code = d.main(["read", "--channel", "agents"])
        self.assertEqual(code, 0)
        self.assertTrue(out.getvalue().isascii())
        self.assertEqual(json.loads(out.getvalue())["messages"][0]["content"], "ship it 🚀")

    def test_mention_after_cjk_text_is_not_silently_skipped(self):
        (text, ids, warnings), _ = self.mentions("请@adam 看看", [member("8", "adam")])
        self.assertEqual(text, "请<@8> 看看")
        self.assertEqual(ids, ["8"])

    def test_an_unknown_name_is_warned_about_once(self):
        (_, _, warnings), _ = self.mentions("@nobody and @nobody", [])
        self.assertEqual(len(warnings), 1)


    def test_a_name_shared_by_two_members_pings_neither(self):
        members = [member("8", "adam"), member("9", "bob", nick="Adam")]
        api = FakeApi(guild_routes(search=members))
        text, ids, warnings = d.convert_mentions(api, GUILD, "hi @adam", {})
        self.assertEqual(text, "hi @adam")
        self.assertEqual(ids, [])
        self.assertEqual(len(warnings), 1)


    def by_any_name(self, members):
        """A member search that, like Discord's, matches the start of any of a member's names."""
        def search(body, query):
            q = query["query"].lower()
            return [m for m in members if any(n and n.lower().startswith(q) for n in
                                              (m["user"]["username"], m["user"]["global_name"], m["nick"]))]
        return FakeApi(guild_routes(search=search))

    def test_decomposed_accent_does_not_cut_the_name(self):
        api = self.by_any_name([member("1", "jose"), member("2", "x", nick="Jos\u00e9")])
        text, ids, warnings = d.convert_mentions(api, GUILD, "@Jose\u0301 hi", {})
        self.assertEqual(ids, ["2"])

    def test_a_longer_name_the_text_spells_out_is_not_cut_short(self):
        for text_in, longer in (("@Adam Smith please review", member("2", "x", global_name="Adam Smith")),
                                ("@Jo'Anne hi", member("2", "x", nick="Jo'Anne")),
                                ("@Jo\U0001f3b8 hi", member("2", "x", nick="Jo\U0001f3b8"))):
            short = member("1", text_in[1:3].lower() if text_in.startswith("@Jo") else "adam")
            api = self.by_any_name([short, longer])
            text, ids, warnings = d.convert_mentions(api, GUILD, text_in, {})
            self.assertEqual(ids, [], text_in)
            self.assertEqual(text, text_in)
            self.assertEqual(len(warnings), 1)

    def test_a_possessive_still_pings(self):
        (text, ids, _), _ = self.mentions("@adam's review", [member("8", "adam")])
        self.assertEqual(text, "<@8>'s review")

    def test_a_name_longer_than_discord_allows_is_not_cut_to_a_member(self):
        name = "a" * 16 + "b" * 16
        (text, ids, warnings), _ = self.mentions(f"@{name}cdefghij is a token", [member("1", name)])
        self.assertEqual(ids, [])
        self.assertEqual(len(warnings), 1)

    def test_a_full_page_of_search_results_pings_nobody(self):
        crowd = [member(str(100 + i), f"jo{i:03}") for i in range(d.MEMBER_SEARCH_LIMIT - 1)]
        api = FakeApi(guild_routes(search=[member("1", "jo")] + crowd))
        text, ids, warnings = d.convert_mentions(api, GUILD, "@jo hi", {})
        self.assertEqual(ids, [])
        self.assertEqual(len(warnings), 1)

    def test_escaped_mentions_are_left_alone(self):
        (text, ids, _), _ = self.mentions(r"use \@adam, see \#agents", [member("8", "adam")])
        self.assertEqual(text, r"use \@adam, see \#agents")
        self.assertEqual(ids, [])

    def test_a_hash_right_after_a_mention_is_not_a_channel(self):
        (text, _, _), _ = self.mentions("@adam#agents", [member("8", "adam")])
        self.assertEqual(text, "<@8>#agents")

    def test_the_ambiguity_warning_names_the_ambiguous_name(self):
        api = FakeApi(guild_routes(search=[member("1", "adam."), member("2", "x", nick="adam.")]))
        _, _, warnings = d.convert_mentions(api, GUILD, "@adam. hi", {})
        self.assertEqual(warnings, ["several members are named @adam.; left as plain text"])

    def test_one_name_in_two_cases_is_searched_and_warned_about_once(self):
        api = FakeApi(guild_routes(members=[]))
        _, _, warnings = d.convert_mentions(api, GUILD, "@Bob and @bob", {})
        self.assertEqual(len(warnings), 1)
        self.assertEqual(len([c for c in api.calls if c[1].endswith("members/search")]), 1)

    def test_a_link_without_a_scheme_is_not_a_mention(self):
        for text_in in ("see youtube.com/@adam for that", "my post at medium.com/@adam/why-x"):
            (text, ids, _), _ = self.mentions(text_in, [member("8", "adam")])
            self.assertEqual((text, ids), (text_in, []))

    def test_an_email_address_with_punctuation_before_the_at_is_not_a_mention(self):
        (text, ids, _), _ = self.mentions("mail adam_@gmail.com", [member("1", "gmail.com")])
        self.assertEqual((text, ids), ("mail adam_@gmail.com", []))

    def test_a_package_scope_is_not_a_mention(self):
        (text, ids, _), _ = self.mentions("install @types/node first", [member("1", "types")])
        self.assertEqual((text, ids), ("install @types/node first", []))

    def test_a_dotted_capital_i_does_not_veto_its_own_member(self):
        api = self.by_any_name([member("1", "izzy_t", nick="\u0130zzy")])
        text, ids, warnings = d.convert_mentions(api, GUILD, "thanks @\u0130zzy", {})
        self.assertEqual((text, ids, warnings), ("thanks <@1>", ["1"], []))

    def test_text_without_a_mention_keeps_its_exact_characters(self):
        text_in = "\u212b and \uf900 and \u2126, @Jose\u0301 hi"
        api = self.by_any_name([member("2", "x", nick="Jos\u00e9")])
        text, ids, _ = d.convert_mentions(api, GUILD, text_in, {})
        self.assertEqual(text, "\u212b and \uf900 and \u2126, <@2> hi")
        self.assertEqual(ids, ["2"])

    def test_an_email_address_ending_in_an_accented_letter_is_not_a_mention(self):
        (text, ids, warnings), _ = self.mentions("mail jos\u00e9@adam or zo\u00eb@gmail.com", [member("1", "adam")])
        self.assertEqual((text, ids, warnings), ("mail jos\u00e9@adam or zo\u00eb@gmail.com", [], []))

    def test_a_mention_after_halfwidth_katakana_still_pings(self):
        (text, ids, _), _ = self.mentions("\uff71@adam \u898b\u3066", [member("8", "adam")])
        self.assertEqual((text, ids), ("\uff71<@8> \u898b\u3066", ["8"]))

    def test_a_one_letter_name_is_too_short_however_its_accent_is_typed(self):
        api = self.by_any_name([member("1", "\u00e9")])
        text, ids, _ = d.convert_mentions(api, GUILD, "hi @e\u0301 there", {})
        self.assertEqual((text, ids), ("hi @e\u0301 there", []))

    def test_a_mention_after_thai_or_another_unspaced_script_still_pings(self):
        for before in ("\u0e02\u0e2d\u0e1a\u0e04\u0e38\u0e13", "\u0eaa\u0eb0\u0e9a\u0eb2\u0e8d\u0e94\u0eb5",
                       "\u179f\u17bd\u179f\u17d2\u178f\u17b8", "\u1019\u1004\u103a\u1039\u1002\u101c\u102c\u1015\u102b"):
            (text, ids, _), _ = self.mentions(before + "@adam hi", [member("8", "adam")])
            self.assertEqual((text, ids), (before + "<@8> hi", ["8"]), ascii(before))

    def test_a_dotted_capital_i_alone_is_too_short(self):
        api = self.by_any_name([member("4", "zz", nick="\u0130")])
        text, ids, _ = d.convert_mentions(api, GUILD, "@\u0130. hi", {})
        self.assertEqual((text, ids), ("@\u0130. hi", []))

    def test_an_email_address_ending_in_a_persian_digit_is_not_a_mention(self):
        (text, ids, warnings), _ = self.mentions("\u06f1\u06f2\u06f3@gmail.com", [member("5", "gmail.com")])
        self.assertEqual((text, ids, warnings), ("\u06f1\u06f2\u06f3@gmail.com", [], []))

    def test_an_email_address_ending_in_a_non_ascii_digit_is_not_a_mention(self):
        (text, ids, warnings), _ = self.mentions("\u0661\u0662\u0663@gmail.com", [member("5", "gmail.com")])
        self.assertEqual((text, ids, warnings), ("\u0661\u0662\u0663@gmail.com", [], []))

    def test_a_mention_after_a_fullwidth_or_thai_digit_still_pings(self):
        for before in ("\u8cea\u554f\uff11", "\u0e02\u0e2d\u0e1a\u0e04\u0e38\u0e13\u0e51"):
            (text, ids, _), _ = self.mentions(before + "@adam hi", [member("8", "adam")])
            self.assertEqual((text, ids), (before + "<@8> hi", ["8"]), ascii(before))

    def test_everyone_or_here_with_a_tail_never_pings(self):
        for text_in in ("Hey @everyone. ready?", "_@here_ please"):
            api = FakeApi(guild_routes(search=[member("2", "x", nick="everyone."), member("3", "here_")]))
            text, ids, _ = d.convert_mentions(api, GUILD, text_in, {})
            self.assertEqual((text, ids), (text_in, []), text_in)


class Check(unittest.TestCase):
    def run_check(self, search, application=None):
        routes = guild_routes(search=search)
        routes[("GET", "/applications/@me")] = application if application is not None else {"id": "7", "flags": 0}
        routes[("GET", "/users/@me")] = {"id": BOT, "username": "helper-bot"}
        routes[("GET", f"/guilds/{GUILD}")] = {"id": GUILD, "owner_id": "1", "roles": [
            {"id": GUILD, "permissions": str(d.PERMISSIONS["viewChannel"] | d.PERMISSIONS["sendMessages"])}]}
        routes[("GET", f"/guilds/{GUILD}/members/{BOT}")] = {"roles": []}
        with mock.patch.dict(os.environ, {}, clear=True):
            return d.cmd_check(FakeApi(routes), {"defaultChannel": "agents"}, args())

    def test_member_search_counts_when_the_bot_is_found(self):
        self.assertTrue(self.run_check([member(BOT, "helper-bot")])["memberSearch"])

    def test_a_search_that_returns_nobody_is_not_working(self):
        self.assertFalse(self.run_check([])["memberSearch"])

    def test_a_refused_search_is_not_working(self):
        self.assertFalse(self.run_check(d.Failure("Missing Access", status=403, code=50001))["memberSearch"])

    def test_a_crowded_name_still_counts_as_working(self):
        others = [member(str(i), f"helper-bot{i}") for i in range(100)]
        self.assertTrue(self.run_check(others)["memberSearch"])

    def test_a_search_outage_keeps_the_rest_of_the_report(self):
        result = self.run_check(d.Failure("Internal", status=500))
        self.assertIsNone(result["memberSearch"])
        self.assertIn("Internal", result["memberSearchError"])
        self.assertIn("permissions", result["defaultChannel"])

    def test_check_reports_the_default_channel_permissions(self):
        perms = self.run_check([member(BOT, "helper-bot")])["defaultChannel"]["permissions"]
        self.assertTrue(perms["viewChannel"] and perms["sendMessages"])
        self.assertFalse(perms["createPublicThreads"])


GATEWAY_MESSAGE_CONTENT = 1 << 18
GATEWAY_MESSAGE_CONTENT_LIMITED = 1 << 19
GATEWAY_GUILD_MEMBERS_LIMITED = 1 << 15


class MessageContent(unittest.TestCase):
    """check's messageContent, read from the application's flags.

    Either Message Content bit means on. Any other bit, such as
    GATEWAY_GUILD_MEMBERS_LIMITED, must not count.
    """

    def verdict(self, application):
        return Check.run_check(self, [member(BOT, "helper-bot")], application)

    def test_either_message_content_flag_means_on(self):
        for flags in (GATEWAY_MESSAGE_CONTENT, GATEWAY_MESSAGE_CONTENT_LIMITED,
                      GATEWAY_MESSAGE_CONTENT | GATEWAY_MESSAGE_CONTENT_LIMITED,
                      GATEWAY_MESSAGE_CONTENT_LIMITED | GATEWAY_GUILD_MEMBERS_LIMITED | 1 << 23):
            self.assertIs(self.verdict({"id": "7", "flags": flags})["messageContent"], True, flags)

    def test_neither_flag_means_off(self):
        for flags in (0, GATEWAY_GUILD_MEMBERS_LIMITED, 1 << 12 | 1 << 13 | 1 << 14 | 1 << 23):
            self.assertIs(self.verdict({"id": "7", "flags": flags})["messageContent"], False, flags)

    def test_a_failed_lookup_is_unknown_and_keeps_the_report(self):
        result = self.verdict(d.Failure("401: Unauthorized", status=401))
        self.assertIsNone(result["messageContent"])
        self.assertIn("Unauthorized", result["messageContentError"])
        self.assertTrue(result["memberSearch"])
        self.assertIn("permissions", result["defaultChannel"])

    def test_missing_or_malformed_flags_are_unknown_not_off(self):
        for application in ({"id": "7"}, {"id": "7", "flags": None}, {"id": "7", "flags": "524288"},
                            {"id": "7", "flags": True}):
            result = self.verdict(application)
            self.assertIsNone(result["messageContent"], application)
            self.assertIn("flags", result["messageContentError"])

    def test_reported_even_when_the_default_channel_cannot_be_found(self):
        routes = guild_routes(search=[member(BOT, "helper-bot")])
        routes[("GET", "/applications/@me")] = {"id": "7", "flags": GATEWAY_MESSAGE_CONTENT_LIMITED}
        routes[("GET", "/users/@me")] = {"id": BOT, "username": "helper-bot"}
        with mock.patch.dict(os.environ, {}, clear=True):
            result = d.cmd_check(FakeApi(routes), {"defaultChannel": "missing"}, args())
        self.assertFalse(result["defaultChannel"]["ok"])
        self.assertIs(result["messageContent"], True)

    def test_check_reads_no_messages(self):
        routes = guild_routes(search=[member(BOT, "helper-bot")])
        routes[("GET", "/applications/@me")] = {"id": "7", "flags": GATEWAY_MESSAGE_CONTENT_LIMITED}
        routes[("GET", "/users/@me")] = {"id": BOT, "username": "helper-bot"}
        routes[("GET", f"/guilds/{GUILD}")] = {"id": GUILD, "owner_id": "1", "roles": []}
        routes[("GET", f"/guilds/{GUILD}/members/{BOT}")] = {"roles": []}
        api = FakeApi(routes)
        d.cmd_check(api, {"defaultChannel": "agents"}, args())
        self.assertFalse([c for c in api.calls if c[1].endswith("/messages")])

    def test_read_makes_no_extra_call_and_gives_no_intent_warning(self):
        routes = guild_routes()
        routes[("GET", "/channels/2/messages")] = [
            {"id": "2", "type": 0, "timestamp": "t2", "author": {"id": OTHER, "username": "b"}, "content": ""},
            {"id": "1", "type": 0, "timestamp": "t1", "author": {"id": BOT, "username": "a"}, "content": "mine"},
        ]
        api = FakeApi(routes)
        result = d.cmd_read(api, {}, args(channel="agents"))
        self.assertEqual([m["messageId"] for m in result["messages"]], ["1"])
        self.assertNotIn("warnings", result)
        self.assertEqual([c[:2] for c in api.calls][-1], ("GET", "/channels/2/messages"))
        self.assertNotIn(("GET", "/users/@me"), [c[:2] for c in api.calls])


class InviteUrl(unittest.TestCase):
    APP = "1568714835783585902"

    def run_with(self, application):
        api = FakeApi({("GET", "/applications/@me"): application})
        return d.cmd_invite_url(api, {}, args()), api

    def query(self, url):
        parts = urllib.parse.urlsplit(url)
        self.assertEqual(f"{parts.scheme}://{parts.netloc}{parts.path}", d.AUTHORIZE)
        return dict(urllib.parse.parse_qsl(parts.query))

    def test_the_link_is_a_server_install_with_exactly_the_skills_permissions(self):
        result, _ = self.run_with({"id": self.APP, "bot_public": True, "bot": {"username": "cp-agent"}})
        self.assertEqual(self.query(result["inviteUrl"]),
                         {"client_id": self.APP, "scope": "bot", "permissions": "309237713920"})
        self.assertEqual(result["permissions"], list(d.PERMISSIONS))
        self.assertEqual(result["bot"], "cp-agent")
        self.assertIs(result["publicBot"], True)
        self.assertNotIn("warnings", result)

    def test_it_needs_no_server_so_works_before_the_bot_joins_one(self):
        _, api = self.run_with({"id": self.APP, "bot_public": True})
        self.assertEqual([c[:2] for c in api.calls], [("GET", "/applications/@me")])

    def test_public_bot_off_warns_that_an_admin_cannot_use_the_link(self):
        result, _ = self.run_with({"id": self.APP, "bot_public": False})
        self.assertIs(result["publicBot"], False)
        self.assertIn("Public Bot is off", result["warnings"][0])

    def test_unknown_public_bot_is_null_with_a_warning_not_a_guess(self):
        for value in (None, "yes", 1):
            result, _ = self.run_with({"id": self.APP, "bot_public": value})
            self.assertIsNone(result["publicBot"])
            self.assertIn("could not tell", result["warnings"][0])

    def test_requiring_the_oauth2_code_grant_warns_that_the_link_will_fail(self):
        result, _ = self.run_with({"id": self.APP, "bot_public": True, "bot_require_code_grant": True})
        self.assertTrue(any("Code Grant" in w for w in result.get("warnings", [])))

    def test_guild_install_turned_off_warns_that_the_link_will_fail(self):
        result, _ = self.run_with({"id": self.APP, "bot_public": True, "integration_types_config": {"1": {}}})
        self.assertTrue(any("Guild Install" in w for w in result.get("warnings", [])))

    def test_unknown_install_contexts_never_claim_guild_install_is_off(self):
        for value in (None, "x", {}, {"0": {}}, {"0": {}, "1": {}}):
            result, _ = self.run_with({"id": self.APP, "bot_public": True, "integration_types_config": value})
            self.assertNotIn("warnings", result, value)
        result, _ = self.run_with({"id": self.APP, "bot_public": True})
        self.assertNotIn("warnings", result)

    def test_every_setting_that_breaks_the_link_is_warned_about_at_once(self):
        result, _ = self.run_with({"id": self.APP, "bot_public": False, "bot_require_code_grant": True,
                                   "integration_types_config": {"1": {}}})
        self.assertEqual(len(result["warnings"]), 3)

    def test_a_missing_or_malformed_application_id_fails(self):
        for value in (None, "", "abc", 12):
            with self.assertRaises(d.Failure):
                self.run_with({"id": value, "bot_public": True})

    def test_the_command_line_takes_invite_url(self):
        self.assertEqual(d.parser().parse_args(["invite-url"]).command, "invite-url")
        self.assertIs(d.COMMANDS["invite-url"], d.cmd_invite_url)

    def test_the_hint_for_a_bot_in_no_server_names_its_identity(self):
        api = FakeApi({("GET", "/users/@me"): {"id": BOT, "username": "acme-bot"},
                       ("GET", "/users/@me/guilds"): [],
                       ("GET", "/applications/@me"): {"id": self.APP, "flags": 0}})
        result = d.cmd_check(api, {}, args(identity="acme"))
        self.assertIn("--identity=acme invite-url", result["servers"]["error"])
        with self.assertRaises(d.Failure) as e:
            d.target(api, {"defaultChannel": "agents"}, args(identity="acme"))
        self.assertIn("--identity=acme invite-url", str(e.exception))

    def test_the_fallback_bot_name_is_the_applications_name(self):
        result, _ = self.run_with({"id": self.APP, "bot_public": True, "name": "cp-app"})
        self.assertEqual(result["bot"], "cp-app")

    def test_the_hint_runs_as_written_for_any_valid_identity(self):
        for identity in ("acme", "-staging"):
            with self.assertRaises(d.Failure) as e:
                d.servers(FakeApi({("GET", "/users/@me/guilds"): []}), {}, identity)
            command = str(e.exception).split("'")[1].split()[1:]
            parsed = d.parser().parse_args(command)
            self.assertEqual((parsed.identity, parsed.command), (identity, "invite-url"))

    def test_a_bot_in_no_server_gets_the_hint_even_with_a_server_configured(self):
        with self.assertRaises(d.Failure) as e:
            d.servers(FakeApi({("GET", "/users/@me/guilds"): []}), {"server": "Acme"}, "acme")
        self.assertIn("invite-url", str(e.exception))

    def test_spaces_around_the_configured_server_are_ignored(self):
        api = FakeApi({("GET", "/users/@me/guilds"): [{"id": GUILD, "name": "Acme"}, {"id": "200", "name": "B"}]})
        self.assertEqual([g["name"] for g in d.servers(api, {"server": " B "})], ["B"])
        self.assertEqual([g["name"] for g in d.servers(api, {"server": "   "})], ["Acme", "B"])

    def test_a_bot_missing_from_the_configured_server_is_pointed_at_invite_url(self):
        api = FakeApi({("GET", "/users/@me/guilds"): [{"id": "200", "name": "B"}]})
        with self.assertRaises(d.Failure) as e:
            d.servers(api, {"server": "Acme"}, "acme")
        self.assertIn('"Acme"', str(e.exception))
        self.assertIn("--identity=acme invite-url", str(e.exception))

    def test_check_on_a_bot_in_no_server_keeps_the_rest_of_its_report(self):
        api = FakeApi({("GET", "/users/@me"): {"id": BOT, "username": "acme-bot"},
                       ("GET", "/users/@me/guilds"): [],
                       ("GET", "/applications/@me"): {"id": self.APP, "flags": 1 << 19}})
        result = d.cmd_check(api, {"defaultChannel": "agents"}, args(identity="acme"))
        self.assertEqual((result["identity"], result["bot"], result["messageContent"]), ("acme", "acme-bot", True))
        self.assertEqual(result["userId"], BOT)
        self.assertFalse(result["servers"]["ok"])
        self.assertIn("--identity=acme invite-url", result["servers"]["error"])

    def test_a_server_value_that_matches_nothing_names_the_bots_servers(self):
        api = FakeApi({("GET", "/users/@me/guilds"): [{"id": GUILD, "name": "Aura"}]})
        with self.assertRaises(d.Failure) as e:
            d.servers(api, {"server": "aura"}, "default")
        self.assertIn("Aura", str(e.exception).replace("'aura'", ""))

    def test_check_lists_the_bots_servers_and_echoes_channels_and_people(self):
        def run(config):
            api = FakeApi({("GET", "/users/@me"): {"id": BOT, "username": "acme-bot"},
                           ("GET", "/users/@me/guilds"): [{"id": GUILD, "name": "Team"}],
                           ("GET", f"/guilds/{GUILD}/channels"): [],
                           ("GET", "/applications/@me"): {"id": self.APP, "flags": 0}})
            return d.cmd_check(api, config, args())
        config = {"defaultChannel": "agents", "channels": {"agents": "ours"}, "people": {"@adam": "Adam"}}
        result = run(config)
        self.assertEqual(result["servers"], ["Team"])
        self.assertEqual((result["channels"], result["people"]), (config["channels"], config["people"]))
        result = run({"defaultChannel": "agents", "channels": {}})
        self.assertNotIn("channels", result)
        self.assertNotIn("people", result)

    def test_listed_server_names_can_be_copied_into_the_config(self):
        names = ['Adam\'s "Lab"', "back\\slash"]
        api = FakeApi({("GET", "/users/@me/guilds"): [{"id": str(i), "name": n} for i, n in enumerate(names, 1)]})
        with self.assertRaises(d.Failure) as e:
            d.servers(api, {"server": "x"}, "default")
        for name in names:
            self.assertIn(json.dumps(name), str(e.exception))

    def test_a_bot_in_no_server_is_pointed_at_invite_url(self):
        api = FakeApi({("GET", "/users/@me/guilds"): []})
        with self.assertRaises(d.Failure) as e:
            d.servers(api, {})
        self.assertIn("invite-url", str(e.exception))


if __name__ == "__main__":
    unittest.main()
