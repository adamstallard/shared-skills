"""Tests for service/threads.py: relay posts, mentions, whom a message
reaches, and which questions a thread asks the person, with what state."""

import unittest
from typing import Any

from qtext import Tag
from service import threads
from test_state import ME, msg

ISSUE = "https://github.com/o/api/issues/7"


def read(msgs: list[threads.Msg], igor: set[str] | None = None, assignee: bool = False,
         me: threads.Me = ME) -> list[threads.Found]:
    return threads.read_thread("github:o/api#7", msgs, me, igor or set(), assignee, ISSUE)


def relay(mid: str, text: str, at: str, surface: Any = "github", reply_to: str | None = None) -> threads.Msg:
    author = {"github": "answers[bot]", "linear": "lin-relay", "discord": "dbot"}[surface]
    return msg(mid, author, text, at, bot=True, surface=surface, reply_to=reply_to)


class RelayPosts(unittest.TestCase):
    def test_only_a_prefixed_relay_post_counts(self) -> None:
        # @scenario answer-service: A prefixed post by a relay identity is a relay post
        # @scenario answer-service: A relay identity's post without a prefix is not read
        asks = relay("1", "User asks: what is soon?", "t", "linear")
        self.assertEqual(threads.relay_post(asks, ME).prefix, "User asks: ")  # type: ignore[union-attr]
        q = msg("10", "maya", "@adam should we ship?", "2026-10-20T08:00:00Z")
        other = relay("11", "Deploy finished.\n\nRe: " + q["url"], "2026-10-20T08:30:00Z")
        self.assertIsNone(threads.relay_post(other, ME))
        self.assertEqual(read([q, other])[0].state, "open")

    def test_a_github_apps_comment_names_its_app(self) -> None:
        # @scenario answer-service: A GitHub App's comment names its App
        from service import surfaces
        m = surfaces._gh_msg({"id": 1, "user": {"login": "igor-web[bot]", "type": "Bot"}, "body": "x",  # pyright: ignore[reportPrivateUsage]
                              "html_url": "u", "created_at": "t"}, "comment")
        self.assertTrue(m["bot"])
        self.assertEqual(m["author"].removesuffix("[bot]"), "igor-web")
        person = surfaces._gh_msg({"id": 2, "user": {"login": "maya", "type": "User"}, "body": "x"}, "comment")  # pyright: ignore[reportPrivateUsage]
        self.assertFalse(person["bot"])


class Askers(unittest.TestCase):
    def test_a_relayed_question_is_a_persons(self) -> None:
        # @scenario answer-service: A relayed question is a person's, whoever's relay posted it
        # @scenario answer-service: A relayed question is shown as from its relay bot's account
        m = msg("1", "maya-relay[bot]", "User asks: @adam may I merge?", bot=True)
        f = read([m])[0]
        self.assertTrue(f.relayed)
        self.assertFalse(f.agent)
        self.assertEqual(f.asked.msg["name"], "maya-relay[bot]")

    def test_crossposts_linear_apps_and_person_logins(self) -> None:
        # @scenario answer-service: A Discord crosspost is a person's question
        # @scenario answer-service: A Linear app user's question is an agent's
        # @scenario answer-service: An agent posting with a person's credentials asks a person's question
        cross = msg("1", "hook", "<@900> should we?", surface="discord", bot=True, crosspost=True)
        plain = msg("2", "hook", "<@900> should we?", surface="discord", bot=True)
        found = threads.read_thread("discord:111", [cross, plain], ME, set(), False, "")
        self.assertEqual([f.agent for f in found], [False, True])
        app = msg("3", "app-user", "Should we cache it?", surface="linear", bot=True, mentions=["lin-adam"])
        self.assertTrue(threads.read_thread("linear:ENG-1", [app], ME, set(), False, "")[0].agent)
        person = msg("4", "maya", "@adam should we cache it?")
        self.assertFalse(read([person])[0].agent)


class Questions(unittest.TestCase):
    def test_a_question_in_a_code_block_is_not_shown(self) -> None:
        # @scenario answer-service: A question in a code block is not shown
        m = msg("1", "bot[bot]", "@adam see:\n\n```\nshould we?\n```\n", bot=True)
        self.assertEqual(read([m]), [])

    def test_a_post_without_a_section_is_one_question(self) -> None:
        # @scenario answer-service: A post with no open-questions section is one question
        m = msg("1", "bot[bot]", "@adam Should we cache? Should we retry?", bot=True)
        found = read([m])
        self.assertEqual(len(found), 1)
        self.assertIsNone(found[0].asked.item)
        person = msg("2", "maya", "@lin-adam\n\nOpen questions:\n1. Cache?\n2. Retry?", surface="linear",
                     mentions=["lin-adam"])
        self.assertEqual(len(threads.read_thread("linear:ENG-1", [person], ME, set(), False, "")), 1)

    def test_items_are_split_and_deferred_ones_skipped(self) -> None:
        # @scenario answer-service: A deferred item is not shown as a question
        # @scenario answer-service: A question sentence outside the list is one more question
        text = ("@adam Is the plan sound?\n\nNot in this change:\n\n- Should we drop X?\n- Should we drop Y?\n\n"
                "Open questions:\n\n- Should we cache?\n  Concerns: o/api\n")
        found = read([msg("1", "bot[bot]", text, bot=True)])
        self.assertEqual([f.asked.item for f in found], [3, 4])
        self.assertIn("Is the plan sound?", found[1].asked.text)

    def test_a_bots_linear_message_is_split(self) -> None:
        # @scenario answer-service: A bot's Linear message is split like a post
        text = "Open questions:\n\n- Should we cache?\n  @adam\n- Should we retry?\n  @adam\n"
        m = msg("1", "igor", text, surface="linear", bot=True, mentions=[])
        found = threads.read_thread("linear:ENG-1", [m], threads.Me(login="adam", linear="adam",
                                                                    relays={"linear": "lin-relay"}), set(), False, "")
        self.assertEqual([f.asked.item for f in found], [1, 2])
        self.assertEqual(found[1].id, "linear:ENG-1:1#2")


class Reach(unittest.TestCase):
    def test_a_bots_message_reaches_its_first_mention(self) -> None:
        # @scenario answer-service: A bot's message reaches only the first person it mentions
        # @scenario answer-service: A person's message reaches everyone it mentions
        # @scenario answer-service: A bot's message mentioning the relay first reaches the relay's person
        self.assertEqual(read([msg("1", "b[bot]", "@maya @adam should we?", bot=True)]), [])
        self.assertEqual(len(read([msg("1", "maya", "@maya @adam should we?")])), 1)
        self.assertEqual(len(read([msg("1", "b[bot]", "@answers @maya should we?", bot=True,
                                       mentions=["answers[bot]", "maya"])])), 1)

    def test_an_untagged_discord_message_reaches_a_mention_in_code_first(self) -> None:
        # @scenario answer-service: A bot's untagged Discord message reaches a mention pasted in code first
        # ME's Discord id is 900. A mention in code counts like any other, so the
        # first id takes the question: ME when 900 comes first, and not when the
        # ids are swapped and 900 comes second.
        for text in ("`<@900>`, should <@222> cache it?", "```<@900>```, then <@222> should we cache it?"):
            with self.subTest(text=text):
                self.assertEqual(len(read([msg("1", "b[bot]", text, bot=True, surface="discord")])), 1)
                self.assertEqual(read([msg("1", "b[bot]", text.replace("900", "111").replace("222", "900"),
                                           bot=True, surface="discord")]), [])

    def test_a_tag_line_takes_an_untagged_discord_message_from_its_first_mention(self) -> None:
        # @scenario answer-service: A bot's untagged Discord message reaches a mention pasted in code first
        # The scenario's last step: once the question has a tag line, the tag
        # line decides whom it reaches, not the mention in code.
        text = "`<@111>`, should <@222> cache it?\n<@{}>"
        self.assertEqual(len(read([msg("1", "b[bot]", text.format(900), bot=True, surface="discord")])), 1)
        self.assertEqual(read([msg("1", "b[bot]", text.format(222), bot=True, surface="discord")]), [])

    def test_a_bot_message_mentioning_no_one_reaches_writers(self) -> None:
        # @scenario answer-service: A bot's message that mentions no one reaches whoever can decide it
        f = read([msg("1", "b[bot]", "Should we ship o/web today?", bot=True)])[0]
        self.assertEqual(f.reach, "writers")

    def test_items_reach_their_tag_line(self) -> None:
        # @scenario answer-service: Each item of a bot's post reaches the person its tag line names
        text = ("Is the plan sound?\n@adam\n\nOpen questions:\n\n- Should we cache?\n  @maya\n"
                "- Should we retry?\n  @adam\n- Should we log?\n")
        found = read([msg("1", "b[bot]", text, bot=True)])
        self.assertEqual({(f.asked.item, f.reach) for f in found}, {(2, "me"), (3, "writers"), (4, "me")})

    def test_bot_replies_to_the_relay(self) -> None:
        # @scenario answer-service: A bot's reply to a relay post that mentions no one reaches that relay's person
        # @scenario answer-service: A bot's reply to a relay post mentioning Maya first reaches Maya
        q = msg("1", "b[bot]", "@adam Should we cache?", "2026-10-20T08:00:00Z", bot=True, surface="discord",
                mentions=["900"])
        post = relay("2", "User says: Yes.", "2026-10-20T08:10:00Z", "discord", reply_to="1")
        ask = msg("3", "b[bot]", "Which size?", "2026-10-20T08:20:00Z", bot=True, surface="discord", reply_to="2")
        maya = msg("4", "b[bot]", "<@555> which size?", "2026-10-20T08:30:00Z", bot=True, surface="discord",
                   reply_to="2")
        found = threads.read_thread("discord:111", [q, post, ask, maya], ME, set(), False, "")
        self.assertEqual([f.asked.msg["id"] for f in found if f.state == "open"], ["3"])

    def test_mentions_are_read_by_the_shared_reading(self) -> None:
        text = "@o/devs\n\n```\n@maya\n```\n> @maya\n"
        self.assertEqual(threads.mentions(text, "github"), ["o/devs"])
        self.assertEqual(threads.mentions("> <@900>", "discord"), ["900"])
        self.assertEqual(threads.mentions("see `@maya` and [@bob](https://x)", "github"), ["maya", "bob"])
        self.assertEqual(threads.mentions("@maya <@900> <@!900>", "discord"), ["900"])


class Replies(unittest.TestCase):
    def test_replies_on_each_surface(self) -> None:
        # @scenario answer-service: Replies to the relay on each surface are questions
        q = msg("1", "maya", "<@900> should we?", "2026-10-20T08:00:00Z", surface="discord")
        p = relay("2", "User says: yes", "2026-10-20T08:10:00Z", "discord", reply_to="1")
        r = msg("3", "maya", "And the cache?", "2026-10-20T08:20:00Z", surface="discord", reply_to="2")
        found = threads.read_thread("discord:111", [q, p, r], ME, set(), False, "")
        self.assertEqual([(f.asked.msg["id"], f.state) for f in found], [("1", "answered"), ("3", "open")])

    def test_only_the_askers_next_comment_replies_in_a_conversation(self) -> None:
        # @scenario answer-service: Only the asker's next comment replies in a GitHub conversation
        q = msg("1", "maya", "@adam should we?", "2026-10-20T08:00:00Z")
        p = relay("2", "User says: yes\n\nRe: " + q["url"], "2026-10-20T08:10:00Z")
        other = msg("3", "bob", "What about caching?", "2026-10-20T08:20:00Z")
        first = msg("4", "maya", "And caching?", "2026-10-20T08:30:00Z")
        second = msg("5", "maya", "And logging?", "2026-10-20T08:40:00Z")
        found = read([q, p, other, first, second])
        self.assertEqual([f.asked.msg["id"] for f in found if f.state == "open"], ["4"])
        own = relay("6", "User says: no\n\nRe: " + other["url"], "2026-10-20T08:15:00Z")
        found = read([q, p, own, other, first])
        self.assertIn("4", [f.asked.msg["id"] for f in found])

    def test_later_messages_after_an_answer_are_new_questions(self) -> None:
        # @scenario answer-service: A later message in an answered or declined thread is a new question
        q = msg("1", "maya", "@adam should we?", "2026-10-20T08:00:00Z")
        p = relay("2", "Inquisitor: filter 2, deferrable.\n\nRe: " + q["url"], "2026-10-20T08:10:00Z")
        again = msg("3", "maya", "Can it wait?", "2026-10-20T08:20:00Z")
        mention = msg("4", "bob", "@adam is this right?", "2026-10-20T08:30:00Z")
        found = read([q, p, again, mention])
        self.assertEqual([(f.asked.msg["id"], f.state) for f in found],
                         [("1", "handled"), ("3", "open"), ("4", "open")])


class State(unittest.TestCase):
    def test_state_comes_from_the_latest_relay_post(self) -> None:
        # @scenario answer-service: A relay reply marks the question answered on every machine
        # @scenario answer-service: An answer to one question leaves another in the thread open
        # @scenario answer-service: An automatic post marks the question answered or handled for the person
        a = msg("1", "maya", "@adam first?", "2026-10-20T08:00:00Z")
        b = msg("2", "bob", "@adam second?", "2026-10-20T08:01:00Z")
        p = relay("3", "User says: yes\n\nRe: " + b["url"], "2026-10-20T08:10:00Z")
        found = read([a, b, p])
        self.assertEqual([f.state for f in found], ["open", "answered"])
        p2 = relay("4", "Recorded answer: see the record below.\nRecorded in: u\n\nRe: " + a["url"],
                   "2026-10-20T08:11:00Z")
        p3 = relay("5", "Inquisitor: filter 4, cheap.\n\nRe: " + b["url"], "2026-10-20T08:12:00Z")
        self.assertEqual([f.state for f in read([a, b, p, p2, p3])], ["answered", "handled"])

    def test_a_clarifying_question_waits_for_the_asker(self) -> None:
        # @scenario answer-service: A clarifying question waits for the asker's reply
        # @scenario answer-service: The asker's thanks after a clarifying question is not ignored
        q = msg("1", "maya", "@adam ship soon?", "2026-10-20T08:00:00Z")
        p = relay("2", "User asks: @maya what is soon?\n\nRe: " + q["url"], "2026-10-20T08:10:00Z")
        self.assertEqual(read([q, p])[0].state, "waiting")
        thanks = msg("3", "maya", "Thanks!", "2026-10-20T08:20:00Z")
        found = read([q, p, thanks])
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0].state, "open")
        self.assertEqual([r["id"] for r in found[0].replies], ["3"])

    def test_the_askers_message_after_an_answer_is_a_new_question(self) -> None:
        # Owner decision: a reply to a `User asks: ` post goes with its
        # question unless a later relay post naming it answers or handles it.
        q = msg("1", "maya", "@adam ship soon?", "2026-10-20T08:00:00Z")
        asks = relay("2", "User asks: @maya what is soon?\n\nRe: " + q["url"], "2026-10-20T08:10:00Z")
        says = relay("3", "User says: yes\n\nRe: " + q["url"], "2026-10-20T08:20:00Z")
        later = msg("4", "maya", "@adam also, does staging need it?", "2026-10-20T08:30:00Z")
        found = read([q, asks, says, later])
        self.assertEqual([(f.asked.msg["id"], f.state) for f in found], [("1", "answered"), ("4", "open")])
        self.assertEqual(found[0].replies, [])

    def test_a_reply_after_a_second_clarifying_question_answers_it(self) -> None:
        # @scenario answer-service: A clarifying question waits for the asker's reply
        # A reply goes with the latest relay post in its thread about one of its
        # author's questions: here the second `User asks: `, which the reply answers.
        cases: list[tuple[Any, str | None, str, str]] = [
            ("github", None, "adam", "User says: yes"), ("linear", "1", "lin-adam", "User says: yes"),
            ("github", None, "adam", "Recorded answer: yes\nRecorded in: u"),
            ("linear", "1", "lin-adam", "Recorded answer: yes\nRecorded in: u")]
        for s, to, me, first in cases:
            q = msg("1", "maya", "@adam ship soon?", "2026-10-20T08:00:00Z", surface=s, mentions=[me])
            posts = [relay("2", "User asks: @maya what is soon?\n\nRe: " + q["url"], "2026-10-20T08:10:00Z", s, to),
                     relay("3", first + "\n\nRe: " + q["url"], "2026-10-20T08:20:00Z", s, to),
                     relay("4", "User asks: @maya which env?\n\nRe: " + q["url"], "2026-10-20T08:30:00Z", s, to)]
            reply = msg("5", "maya", "staging, thanks", "2026-10-20T08:40:00Z", surface=s, reply_to=to, mentions=[])
            for msgs in ([q, *posts, reply], [q, *posts[1:], reply]):
                found = threads.read_thread("k", msgs, ME, set(), False, ISSUE)
                self.assertEqual([(f.state, [r["id"] for r in f.replies]) for f in found], [("open", ["5"])],
                                 (s, first, len(msgs)))

    def test_a_discord_reply_to_an_answer_is_a_new_message(self) -> None:
        # Owner decision: threads.asks_answer's rule covers a reply to a `User asks: ` post only.
        for first in ("User says: yes", "Recorded answer: yes\nRecorded in: u"):
            q = msg("1", "maya", "<@900> ship soon?", "2026-10-20T08:00:00Z", surface="discord")
            posts = [relay("2", first, "2026-10-20T08:10:00Z", "discord", "1"),
                     relay("3", "User asks: which env?", "2026-10-20T08:20:00Z", "discord", "1")]
            r = msg("4", "maya", "also, can we ship docs too?", "2026-10-20T08:30:00Z", surface="discord",
                    reply_to="2", mentions=[])
            found = threads.read_thread("k", [q, *posts, r], ME, set(), False, "")
            self.assertEqual([(f.asked.msg["id"], f.state, len(f.replies)) for f in found],
                             [("1", "waiting", 0), ("4", "open", 0)], first)

    def test_a_reply_after_a_clarifying_question_about_another_question_answers_it(self) -> None:
        # @scenario answer-service: A clarifying question waits for the asker's reply
        q1 = msg("1", "maya", "@adam ship soon?", "2026-10-20T08:00:00Z")
        q2 = msg("2", "maya", "@adam and which region?", "2026-10-20T08:01:00Z")
        says = relay("3", "User says: yes\n\nRe: " + q1["url"], "2026-10-20T08:10:00Z")
        asks = relay("4", "User asks: @maya which region list?\n\nRe: " + q2["url"], "2026-10-20T08:20:00Z")
        r = msg("5", "maya", "eu only", "2026-10-20T08:30:00Z", mentions=[])
        found = read([q1, q2, says, asks, r])
        self.assertEqual([(f.state, [x["id"] for x in f.replies]) for f in found], [("answered", []), ("open", ["5"])])
        t = "@adam\n\nOpen questions:\n\n- Should we A?\n- Should we B?\n"
        cases: list[tuple[Any, str | None, str]] = [("github", None, ISSUE), ("github", None, "https://github.com/o/api/pull/7"),
                                                     ("linear", "1", "")]
        for s, to, url in cases:
            m = msg("1", "bot1", t if s == "github" else "@adam " + t, "2026-10-20T08:00:00Z", surface=s, bot=True,
                    mentions=["adam" if s == "github" else "lin-adam"])
            says = relay("2", "User says: question 1: yes\n\nRe: " + m["url"], "2026-10-20T08:10:00Z", s, to)
            asks = relay("3", "User asks: question 2: @bot1 B how?\n\nRe: " + m["url"], "2026-10-20T08:20:00Z", s, to)
            r = msg("4", "bot1", "B via X", "2026-10-20T08:30:00Z", surface=s, bot=True, reply_to=to, mentions=[])
            found = threads.read_thread("k", [m, says, asks, r], ME, set(), False, url)
            self.assertEqual([(f.asked.item, f.state, [x["id"] for x in f.replies]) for f in found],
                             [(1, "answered", []), (2, "open", ["4"])], (s, url))

    def test_the_askers_reply_goes_with_the_clarifying_question_in_its_own_thread(self) -> None:
        # @scenario answer-service: A clarifying question waits for the asker's reply
        # @scenario answer-service: Replies to the relay on each surface are questions
        lin = "https://linear.app/o/issue/ENG-1"
        a = msg("a1", "lin-maya", "@adam ship soon?", "2026-10-20T08:00:00Z", surface="linear", mentions=["lin-adam"])
        b = msg("b1", "lin-maya", "@adam which region?", "2026-10-20T08:01:00Z", surface="linear", mentions=["lin-adam"])
        asks = relay("P1", "User asks: @maya how soon is soon?\n\nRe: " + a["url"], "2026-10-20T08:10:00Z", "linear", "a1")
        says = relay("P2", "User says: eu\n\nRe: " + b["url"], "2026-10-20T08:20:00Z", "linear", "b1")
        r = msg("r", "lin-maya", "this week", "2026-10-20T08:30:00Z", surface="linear", reply_to="a1", mentions=[])
        found = threads.read_thread("linear:ENG-1", [a, b, asks, says, r], ME, set(), False, lin)
        self.assertEqual([(f.state, [x["id"] for x in f.replies]) for f in found], [("open", ["r"]), ("answered", [])])

        pr = "https://github.com/o/api/pull/7"

        def rc(mid: str, author: str, text: str, at: str, bot: bool = False) -> threads.Msg:
            return msg(mid, author, text, at, kind="review-comment", reply_to=None if mid == "2" else "2", bot=bot,
                       url=f"{pr}#discussion_r{mid}")
        q1 = msg("1", "maya", "@adam ship soon?", "2026-10-20T08:00:00Z", url=f"{pr}#issuecomment-1")
        root = rc("2", "maya", "@adam rename this?", "2026-10-20T08:01:00Z")
        in_review = rc("3", "answers[bot]", "User asks: @maya to what?", "2026-10-20T08:05:00Z", bot=True)
        flat = msg("4", "answers[bot]", "User says: this week\n\nRe: " + q1["url"], "2026-10-20T08:10:00Z", bot=True,
                   url=f"{pr}#issuecomment-4")
        found = threads.read_thread("k", [q1, root, in_review, flat, rc("5", "maya", "to fetch_all", "2026-10-20T08:20:00Z")],
                                    ME, set(), False, pr)
        self.assertEqual([(f.state, [x["id"] for x in f.replies]) for f in found], [("answered", []), ("open", ["5"])])

        in_review = rc("3", "answers[bot]", "User says: yes", "2026-10-20T08:05:00Z", bot=True)
        flat = msg("4", "answers[bot]", "User asks: @maya soon meaning?\n\nRe: " + q1["url"], "2026-10-20T08:10:00Z",
                   bot=True, url=f"{pr}#issuecomment-4")
        new = rc("5", "maya", "@adam also, should the old name stay as an alias?", "2026-10-20T08:20:00Z")
        found = threads.read_thread("k", [q1, root, in_review, flat, new], ME, set(), False, pr)
        self.assertEqual([(f.asked.msg["id"], f.state, [x["id"] for x in f.replies]) for f in found],
                         [("1", "waiting", []), ("2", "answered", []), ("5", "open", [])])

    def test_anyone_elses_message_after_a_relay_post_in_its_thread_replies_to_it(self) -> None:
        # On Linear, a message from someone other than the question's asker takes the
        # latest relay post in its thread.
        q = msg("1", "lin-maya", "@adam ship soon?", "2026-10-20T08:00:00Z", surface="linear", mentions=["lin-adam"])
        p = relay("2", "User says: yes\n\nRe: " + q["url"], "2026-10-20T08:10:00Z", "linear", "1")
        b = msg("3", "lin-bob", "should we also ship docs?", "2026-10-20T08:20:00Z", surface="linear", reply_to="1",
                mentions=[])
        found = threads.read_thread("linear:ENG-1", [q, p, b], ME, set(), False, "https://linear.app/o/issue/ENG-1")
        self.assertEqual([(f.asked.msg["id"], f.reach) for f in found], [("1", "me"), ("3", "me")])

    def test_a_relay_post_takes_one_relayed_post_on_flat_comments(self) -> None:
        # On flat comments, each relay post takes one relayed `User says: ` post.
        q = msg("1", "maya", "@adam ship soon?", "2026-10-20T08:00:00Z")
        p = relay("2", "User says: yes\n\nRe: " + q["url"], "2026-10-20T08:10:00Z")
        first = msg("3", "peer-relay[bot]", "User says: should we ship?", "2026-10-20T08:20:00Z", bot=True, mentions=[])
        second = msg("4", "peer-relay[bot]", "User says: should we tag?", "2026-10-20T08:30:00Z", bot=True, mentions=[])
        self.assertEqual([f.asked.msg["id"] for f in read([q, p, first, second])], ["1", "3"])

    def test_a_reply_linked_post_in_a_thread_pairs_the_askers_plain_message(self) -> None:
        # In a thread not started on a message, a relay post replying to the question
        # makes the question's author its asker, so the asker's plain message pairs with it.
        q = msg("1", "maya", "<@900> ship soon?", "2026-10-20T08:00:00Z", surface="discord")
        asks = relay("2", "User asks: which env?", "2026-10-20T08:10:00Z", "discord", "1")
        r = msg("3", "maya", "staging", "2026-10-20T08:20:00Z", surface="discord", mentions=[])
        for m in (q, asks, r):
            m["place"] = "66"
        found = threads.read_thread("discord:66", [q, asks, r], ME, set(), False, "", True)
        self.assertEqual([(f.state, [x["id"] for x in f.replies]) for f in found], [("open", ["3"])])

    def test_a_relay_message_without_a_prefix_is_not_a_question(self) -> None:
        # The relay account's own message with no prefix is skipped.
        m = relay("1", "@adam should we ship?", "2026-10-20T08:00:00Z")
        self.assertEqual(read([m]), [])

    def test_items_are_settled_by_numbered_posts(self) -> None:
        # @scenario answer-service: Each listed question is shown and answered by itself
        text = "Open questions:\n\n- Should we A?\n- Should we B?\n- Should we C?\n"
        q = msg("1", "b[bot]", "@adam\n\n" + text, "2026-10-20T08:00:00Z", bot=True)
        p = relay("2", "Inquisitor: question 2: filter 4, cheap to reverse.\n\nRe: " + q["url"], "2026-10-20T08:10:00Z")
        p3 = relay("3", "User says: question 3: Use X\n\nRe: " + q["url"], "2026-10-20T08:11:00Z")
        found = read([q, p, p3])
        self.assertEqual([(f.asked.item, f.state) for f in found], [(1, "open"), (2, "handled"), (3, "answered")])


class Handbacks(unittest.TestCase):
    def test_only_the_newest_handback_is_shown(self) -> None:
        # @scenario answer-service: A newer handback passes over an older unanswered one
        # @scenario answer-service: An Igor comment without the handback marker is not a handback
        # @scenario answer-service: Another App's marked comment is not a handback
        # @scenario answer-service: A handback that mentions no one reaches the assignee
        old = msg("1", "igor-web[bot]", f"{threads.HANDBACK_MARKER}\nShould we A?", "2026-10-20T08:00:00Z", bot=True)
        new = msg("2", "igor-web[bot]", f"{threads.HANDBACK_MARKER}\nShould we B?", "2026-10-20T09:00:00Z", bot=True)
        plain = msg("3", "igor-web[bot]", "Should we C?", "2026-10-20T09:30:00Z", bot=True)
        found = read([old, new, plain], {"igor-web[bot]"}, assignee=True)
        self.assertEqual([(f.asked.msg["id"], f.passed, f.reach) for f in found if f.handback],
                         [("1", True, "assignee"), ("2", False, "assignee")])
        self.assertEqual(next(f for f in found if f.asked.msg["id"] == "3").reach, "writers")
        self.assertEqual([f for f in read([new], set(), assignee=True) if f.handback], [])
        self.assertEqual([f for f in read([new], {"igor-web[bot]"}, assignee=False)], [])


class Chain(unittest.TestCase):
    def test_the_chain_holds_earlier_automatic_posts(self) -> None:
        # @scenario answer-service: A repeated automatic post goes to the person
        q = msg("1", "b[bot]", "@adam Can it wait?", "2026-10-20T08:00:00Z", bot=True)
        p = relay("2", "Inquisitor: filter 2, deferrable.\n\nRe: " + q["url"], "2026-10-20T08:10:00Z")
        r = msg("3", "b[bot]", "Is it cheap?", "2026-10-20T08:20:00Z", bot=True, reply_to="2", surface="github",
                kind="comment")
        found = read([q, p, r])
        self.assertEqual(threads.automatic_text("Inquisitor: filter 2, deferrable.\n\nRe: x"),
                         "Inquisitor: filter 2, deferrable.")
        self.assertIn("Inquisitor: filter 2, deferrable.", found[-1].chain)


class Lines(unittest.TestCase):
    def test_person_required_lines(self) -> None:
        # @scenario answer-service: A line is matched on its fixed wording, markup aside
        # @scenario answer-service: A person-required line after a related-decision line counts
        self.assertTrue(threads.person_required(("**Inquisitor: a person must decide this (required by spec-trace).**",)))
        self.assertFalse(threads.person_required(("Inquisitor: a person should decide this.",)))
        m = msg("1", "b[bot]", "@adam Adopt spec-trace?\nRelated: https://github.com/o/r/pull/3\n"
                "Inquisitor: a person must decide this (required by spec-trace).", bot=True)
        self.assertTrue(threads.person_required(read([m])[0].asked.lines))

    def test_two_tagged_sentences_reach_both(self) -> None:
        # @scenario answer-service: Two tagged sentences in a message with no section reach both people
        # @scenario answer-service: A message mentioning only the relay is a question
        m = msg("1", "b[bot]", "Should we cache?\n@maya\n\nShould we retry?\n@adam\n", bot=True)
        found = read([m])
        self.assertEqual([(f.asked.item, f.reach) for f in found], [(None, "me")])
        maya = threads.Me(login="maya", relays={"github": "maya-relay[bot]"})
        self.assertEqual(len(read([m], me=maya)), 1)
        self.assertEqual(len(read([msg("2", "bob", "@answers should we?", mentions=["answers[bot]"])])), 1)


class SurfaceTagReach(unittest.TestCase):
    """A tag line names the person by their account on the message's own
    surface, or by their GitHub login on any surface."""

    def reach(self, text: str, surface: Any, labels: dict[str, str] | None = None) -> list[str]:
        m = msg("1", "b[bot]", text, bot=True, surface=surface)
        m["place"] = "111"
        if labels is not None:
            m["labels"] = labels
        return [threads.reaches(m, ME, a, False, False) for a in threads.asked(m)]

    def test_a_discord_user_tag_line_names_the_discord_id(self) -> None:
        # @scenario answer-service: Each item of a bot's post reaches the person its tag line names
        text = "<@222> first.\n\nOpen questions:\n\n- Should we cache?\n  <@{}>\n- Should we retry?\n  <@!{}>\n"
        self.assertEqual(self.reach(text.format(900, 900), "discord"), ["me", "me"])
        self.assertEqual(self.reach(text.format(222, 222), "discord"), ["other", "other"])
        # Off Discord a Discord user's tag names no one, so the item falls to whom
        # its message would reach if it mentioned no one.
        self.assertEqual(self.reach(text.format(900, 900), "github"), ["writers", "writers"])

    def test_a_linear_tag_line_names_the_linear_account(self) -> None:
        # @scenario answer-service: Each item of a bot's post reaches the person its tag line names
        labels = {"adam-l": "lin-adam", "maya": "lin-maya", "relay": "lin-relay"}
        labels["adam.l_x"] = "lin-adam"
        for tag in ("@adam-l", "https://linear.app/o/profiles/Adam-L", "@relay", "@adam", "@Adam.L_x"):
            with self.subTest(tag=tag):
                text = f"Open questions:\n\n- Should we cache?\n  {tag}\n"
                self.assertEqual(self.reach(text, "linear", labels), ["me"])
        for tag in ("@maya", "https://linear.app/o/profiles/maya", "@nobody"):
            with self.subTest(tag=tag):
                text = f"Open questions:\n\n- Should we cache?\n  {tag}\n"
                self.assertEqual(self.reach(text, "linear", labels), ["other"])
        # A profile link that the comment holds no mention for names no one, as
        # does one off Linear, where it is no mention.
        link = "Open questions:\n\n- Should we cache?\n  https://linear.app/o/profiles/adam-l\n"
        self.assertEqual(self.reach(link, "linear", {}), ["writers"])
        self.assertEqual(self.reach(link, "linear"), ["writers"])
        self.assertEqual(self.reach(link, "github"), ["writers"])
        # On GitHub `@adam-l` is read as the GitHub login adam-l, someone
        # else, not as the person's Linear display name.
        self.assertEqual(self.reach("Open questions:\n\n- Should we cache?\n  @adam-l\n", "github", labels),
                         ["other"])


class GroupReach(unittest.TestCase):
    def me(self, held: set[str] | None, calls: list[tuple[str, str | None]] | None = None) -> threads.Me:
        def groups(surface: Any, place: str | None) -> set[str] | None:
            if calls is not None:
                calls.append((surface, place))
            return held
        return threads.Me(login="adam", discord="900", relays={"github": "answers[bot]", "discord": "dbot"},
                          groups=groups)

    def test_a_team_mention_reaches_members_and_unread_teams(self) -> None:
        # @scenario answer-service: A team or role mention reaches its members and any person whose membership cannot be read
        m = msg("1", "b[bot]", "@O/Devs should retries back off?", bot=True)
        self.assertEqual(threads.reaches(m, self.me({"o/devs"}), None, False, False), "me")
        self.assertEqual(threads.reaches(m, self.me({"o/core"}), None, False, False), "other")
        self.assertEqual(threads.reaches(m, self.me(None), None, False, False), "me")
        person = msg("2", "maya", "@o/devs should retries back off?")
        self.assertEqual(threads.reaches(person, self.me({"o/devs"}), None, False, False), "me")

    def test_a_team_or_role_tag_line_reaches_members(self) -> None:
        # @scenario inquisitor: A team or role tag line tags its members
        text = "Open questions:\n\n- Should we cache?\n  @o/devs\n- Should we retry?\n  @maya\n"
        found = threads.asked(msg("1", "b[bot]", text, bot=True))
        self.assertEqual([a.tags for a in found], [(Tag("github", "o/devs"),), (Tag("github", "maya"),)])
        self.assertEqual(threads.reaches(found[0].msg, self.me({"o/devs"}), found[0], False, False), "me")
        self.assertEqual(threads.reaches(found[0].msg, self.me({"o/core"}), found[0], False, False), "other")
        m = msg("2", "b[bot]", "Open questions:\n\n- Should we cache?\n  <@&789>\n- Should we retry?\n  <@1>\n",
                bot=True, surface="discord")
        m["place"] = "111"
        found = threads.asked(m)
        self.assertEqual(found[0].tags, (Tag("role", "&789"),))
        self.assertEqual(threads.reaches(m, self.me({"&789"}), found[0], False, False), "me")
        self.assertEqual(threads.reaches(m, self.me({"&790"}), found[0], False, False), "other")

    def test_a_role_tag_line_off_discord_tags_no_one(self) -> None:
        # @scenario inquisitor: A team or role tag line tags its members
        m = msg("5", "b[bot]", "Open questions:\n\n- Should we cache?\n  <@&789>\n- Should we retry?\n", bot=True)
        found = threads.asked(m)
        self.assertEqual(threads.reaches(m, self.me({"&789"}), found[0], False, False), "writers")

    def test_a_role_mention_reaches_holders_and_unread_roles(self) -> None:
        # @scenario answer-service: A team or role mention reaches its members and any person whose membership cannot be read
        m = msg("3", "b[bot]", "<@&789> should retries back off?", bot=True, surface="discord")
        m["place"] = "111"
        self.assertEqual(m["mentions"], ["&789"])
        calls: list[tuple[str, str | None]] = []
        held = self.me({"&789"}, calls)
        self.assertEqual(threads.reaches(m, held, None, False, False), "me")
        self.assertEqual(threads.reaches(m, held, None, False, False), "me")
        self.assertEqual(calls, [("discord", "111")])
        self.assertEqual(threads.reaches(m, self.me({"&790"}), None, False, False), "other")
        self.assertEqual(threads.reaches(m, self.me(None), None, False, False), "me")
        # A human's message has the role looked up in the message's own channel.
        person = msg("4", "maya", "<@&789> ship it?", surface="discord")
        person["place"] = "222"
        calls = []
        self.assertEqual(threads.reaches(person, self.me({"&789"}, calls), None, False, False), "me")
        self.assertEqual(calls, [("discord", "222")])
        # Another user's id is no role, even when roles cannot be read.
        other = msg("5", "b[bot]", "<@555> should retries back off?", bot=True, surface="discord")
        other["place"] = "111"
        self.assertEqual(threads.reaches(other, self.me(None), None, False, False), "other")

    def test_a_login_tag_on_discord_names_the_persons_github_login(self) -> None:
        tagged = msg("6", "b[bot]", "Open questions:\n\n- Should retries back off?\n  @adam\n", bot=True,
                     surface="discord")
        tagged["place"] = "111"
        asked = threads.asked(tagged)
        self.assertEqual(asked[0].tags, (Tag("github", "adam"),))
        self.assertEqual(threads.reaches(tagged, self.me(set()), asked[0], False, False), "me")

    def test_a_login_or_a_role_on_github_is_no_group(self) -> None:
        calls: list[tuple[str, str | None]] = []
        me = self.me(None, calls)
        self.assertFalse(me.named("maya", "github"))
        self.assertFalse(me.named("&789", "github"))
        self.assertFalse(me.named("o/devs", "linear"))
        self.assertEqual(calls, [])


class HandbackReach(unittest.TestCase):
    def test_a_bots_reply_to_the_relay_on_a_handback_reaches_the_person(self) -> None:
        m = msg("3", "b[bot]", "Which size?", bot=True, reply_to="2")
        self.assertEqual(threads.reaches(m, ME, None, True, True), "me")


class Relayed(unittest.TestCase):
    def test_a_relayed_question_reaches_whom_it_mentions(self) -> None:
        mentioned = msg("11", "peer-relay[bot]", "User says: @maya @adam should we ship?", bot=True)
        unmentioned = msg("12", "peer-relay[bot]", "User says: should we ship?", bot=True)
        found = read([mentioned, unmentioned])
        self.assertEqual([(f.id.rsplit(":", 1)[1], f.reach) for f in found], [("11", "me")])


if __name__ == "__main__":
    unittest.main()
