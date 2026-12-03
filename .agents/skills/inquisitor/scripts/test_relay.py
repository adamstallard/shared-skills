"""Tests for service/relay.py: previews, posts, declines, pending answers
and the records each post pushes, with surfaces and `log` faked."""

import fcntl
import unittest
from unittest import mock
from typing import Any, Literal, cast

import config
from service import relay, setup, state, surfaces
from test_state import World, msg

QID = "github:o/api#7:11"
REAL_POST = surfaces.post
URL = "https://github.com/o/api/issues/7#issuecomment-11"
FILE = {"branch": "o/api", "path": "questions/2026-10-01-retries-abcdef.md", "lore": False,
        "repository": "o/api", "asked_from": "o/api", "asked_in": URL}


def agreed_hit(committed: str | None) -> dict[str, Any]:
    """A decision hit filter 1 showed, its file last committed at the time
    given, or with no commit time when None. World's questions are asked
    at 09:00."""
    hit: dict[str, Any] = {"source": "decision-document", "label": "decision", "repository": "o/api",
                           "where": "d.md", "quote": "", "terms": 2}
    if committed is not None:
        hit["committed"] = committed
    return hit


def ready(w: World, **fields: Any) -> None:
    w.lock()
    w.question(QID, **fields)
    # The thread's copy of the question, which the service reads again
    # before posting, to find the question there and any reply since. QID
    # names no item, so the copy is a person's message, the whole of which
    # is one question; an agent's message would ask only its items.
    w.thread = [msg("11", "maya", "@adam Should retries back off?", "2026-10-20T09:00:00Z")]


def preview(action: str = "answer", qid: str = QID, **fields: Any) -> dict[str, Any]:
    request: dict[str, Any] = {"command": "preview", "session_id": "s1", "question": qid, "action": action, **fields}
    return cast(dict[str, Any], relay.preview(cast(Any, request)))


def post(pv: dict[str, Any]) -> dict[str, Any]:
    return cast(dict[str, Any], relay.post({"command": "post", "session_id": "s1", "preview": pv["id"]}))


def logged(w: World, kind: str) -> list[tuple[list[str], dict[str, Any]]]:
    return [(a, p) for a, p in w.logs if p.get("kind") == kind]


WEB_QID = "github:o/web#7:11"
WEB_URL = "https://github.com/o/web/issues/7#issuecomment-11"


def ready_web(w: World, **fields: Any) -> None:
    """A question asked in an issue of the public o/web, the one the answer
    mod shows the person."""
    w.lock()
    w.question(WEB_QID, url=WEB_URL, re_url=WEB_URL, channel_key="github:o/web",
               thread={"surface": "github", "channel": "o/web", "repository": "o/web", "number": 7,
                       "message": "11"}, **fields)
    w.thread = [msg("11", "maya", "@adam Should retries back off?", "2026-10-20T09:00:00Z", url=WEB_URL)]

class Answers(unittest.TestCase):
    def test_an_answer_is_posted_with_its_prefix(self) -> None:
        # @scenario answer-service: An answer is posted with its prefix
        # @scenario answer-service: A relay post names its question in its Re line
        # @scenario answer-service: A relay post carries no prose footer and is not vetted
        w = World(self)
        ready(w)
        pv = preview(text="Back off, capped at a minute.")
        self.assertEqual(pv["post"], f"User says: Back off, capped at a minute.\n\nRe: {URL}")
        out = post(pv)
        self.assertEqual(out["status"], "posted")
        self.assertEqual(w.posts[0][2], pv["post"])
        self.assertEqual(state.load().get("relay_posts", {})[QID]["id"], "5001")
        self.assertEqual(w.rec().get("status"), "answered")

    def test_a_confirmed_answer_naming_a_private_repository_is_relayed(self) -> None:
        # @scenario inquisitor: A person's confirmed answer is relayed in its thread
        # The question is in an issue of the public o/web; the answer names the private o/api.
        # Posting the preview is the person's confirmation.
        w = World(self)
        ready_web(w)
        pv = preview(qid=WEB_QID, text="Match o/api's retry policy.")
        self.assertEqual(post(pv)["status"], "posted")
        relay_name, thread, text = w.posts[0]
        self.assertEqual(text, f"User says: Match o/api's retry policy.\n\nRe: {WEB_URL}")
        self.assertEqual(thread.get("repository"), "o/web")
        self.assertEqual(relay_name, "answers")

    def test_a_description_and_a_review_thread(self) -> None:
        # @scenario answer-service: A question in a description is named by its item
        # @scenario answer-service: A review-thread relay post names a later question in its Re line
        w = World(self)
        ready(w, re_url="https://github.com/o/api/pull/7")
        self.assertTrue(preview(text="Yes")["post"].endswith("Re: https://github.com/o/api/pull/7"))
        ready(w, thread={"surface": "github", "repository": "o/api", "number": 7, "review_root": 20, "message": "20"})
        self.assertEqual(preview(text="Yes")["post"], "User says: Yes")
        ready(w, thread={"surface": "github", "repository": "o/api", "number": 7, "review_root": 20, "message": "21"},
              re_url="https://github.com/o/api/pull/7#discussion_r21")
        self.assertTrue(preview(text="Yes")["post"].endswith("Re: https://github.com/o/api/pull/7#discussion_r21"))

    def test_rewording_and_credentials(self) -> None:
        # @scenario answer-service: An answer ending in its own Re line is sent back for rewording
        # @scenario answer-service: An answer holding a credential is not posted
        w = World(self)
        ready(w)
        pv = preview(text=f"See this.\nRe: {URL}")
        self.assertIn("reword", pv)
        self.assertFalse(post(pv)["ok"])
        self.assertEqual(preview(text=f"Re: {URL} is the one.\nYes.")["post"].count("Re: "), 2)
        pv = preview(text="token ghp_" + "a" * 36)
        self.assertIn("credential", pv["reword"])
        self.assertEqual(w.posts, [])

    def test_shell_syntax_is_posted_as_written(self) -> None:
        # @scenario answer-service: Shell syntax in an answer runs nothing
        w = World(self)
        ready(w)
        post(preview(text="Run `$(rm -rf ~)` never."))
        self.assertIn("`$(rm -rf ~)`", w.posts[0][2])

    def test_a_preview_for_another_question_posts_nothing(self) -> None:
        # @scenario answer-service: A preview for another question posts nothing
        w = World(self)
        ready(w)
        pv = preview(text="Yes")
        w.question("other")
        state.set_screen({"command": "screen.set", "session_id": "s1", "question": "other"})
        self.assertFalse(post(pv)["ok"])
        self.assertEqual(w.posts, [])

    def test_rephrasing(self) -> None:
        # @scenario answer-service: A Discussion line is posted as one line
        # @scenario answer-service: A rephrasing is kept only with the post that carried it
        # @scenario answer-service: An unconfirmed rephrasing is not posted
        w = World(self)
        ready(w)
        revised = preview(text="Yes.", revision={"text": "Back off?", "summary":
                                                 "We agreed.\nRe: https://github.com/o/r/pull/3#discussion_r9"})
        self.assertIn("Discussion: We agreed. Re: https://github.com/o/r/pull/3#discussion_r9\n", revised["post"])
        self.assertEqual(w.posts, [])
        plain = preview(text="Yes.")
        post(plain)
        self.assertNotIn("Rephrased question", w.posts[0][2])
        self.assertNotIn("revision", w.rec())
        self.assertFalse(preview("ask", text="what?", revision={"text": "x", "summary": "y"})["ok"])


class Pending(unittest.TestCase):
    def test_a_refused_answer_is_kept_pending_and_returns(self) -> None:
        # @scenario answer-service: A refused answer is kept pending
        # @scenario answer-service: A pending answer returns to the queue once its channel passes its check
        w = World(self)
        ready(w)
        w.sent = surfaces.Sent(False, why="Missing Permissions (50013)", refusal="permission")
        out = post(preview(text="Yes"))
        self.assertEqual(out["status"], "pending")
        store = state.load()
        self.assertEqual(store.get("pending", {})[QID]["text"], "Yes")
        self.assertEqual(w.rec().get("status"), "pending")
        self.assertFalse(setup.is_on(store, "github", "o/api"))
        store.get("checks", {})["github:o/api"]["ok"] = True
        relay.return_pending(store, "check")
        self.assertEqual(state.questions(store)[QID].get("status"), "open")
        self.assertIn(QID, store.get("pending", {}))

    def test_a_text_refusal_stays_pending(self) -> None:
        # @scenario answer-service: A text refused for its length stays pending after a recheck
        # @scenario answer-service: A refusal the service cannot place waits for the person
        w = World(self)
        ready(w)
        w.sent = surfaces.Sent(False, why="body is too long", refusal="text")
        post(preview(text="Yes"))
        store = state.load()
        relay.return_pending(store, "check")
        self.assertEqual(state.questions(store)[QID].get("status"), "pending")
        self.assertIn("too long", store.get("pending", {})[QID]["why"])

    def test_an_edited_pending_answer_is_posted_as_edited(self) -> None:
        # @scenario answer-service: An edited pending answer is posted as edited
        w = World(self)
        ready(w)
        w.sent = surfaces.Sent(False, why="body is too long", refusal="text")
        post(preview(text="A very long answer"))
        w.sent = surfaces.Sent(True, "5002", URL + "2", "t")
        out = post(preview(text="Short."))
        self.assertEqual(out["status"], "posted")
        self.assertTrue(w.posts[-1][2].startswith("User says: Short."))
        self.assertNotIn(QID, state.load().get("pending", {}))
        store = state.load()
        setup.turn_off(store, "github", "o/api", "x")
        state.questions(store)[QID]["status"] = "pending"
        state.save(store)
        self.assertFalse(preview(text="Again")["ok"])

    def test_an_edited_pending_answer_refused_again_stays_pending_with_the_new_reason(self) -> None:
        # @scenario answer-service: An edited pending answer is posted as edited
        # The scenario's last step: refused again, it stays pending.
        w = World(self)
        ready(w)
        w.sent = surfaces.Sent(False, why="body is too long", refusal="text")
        post(preview(text="A very long answer"))
        w.sent = surfaces.Sent(False, why="body holds a banned word", refusal="text")
        self.assertEqual(post(preview(text="Shorter, but banned"))["status"], "pending")
        kept = state.load().get("pending", {})[QID]
        self.assertEqual(kept["text"], "Shorter, but banned")
        self.assertIn("banned word", kept["why"])
        self.assertEqual(w.rec().get("status"), "pending")

    def test_a_dropped_pending_answer_closes_its_question_for_good(self) -> None:
        # @scenario answer-service: A dropped pending answer is never posted
        w = World(self)
        ready(w, concerns="o/api", settled=True, files=[FILE, {**FILE, "path": "questions/b.md"}])
        w.sent = surfaces.Sent(False, why="body is too long", refusal="text")
        post(preview(text="A very long answer"))
        posts = len(w.posts)
        drop = cast(dict[str, Any], relay.drop_pending({"command": "pending.drop", "session_id": "s1",
                                                        "question": QID}))
        self.assertTrue(drop["ok"])
        self.assertEqual(len(w.posts), posts)
        self.assertNotIn(QID, state.load().get("pending", {}))
        self.assertEqual(w.rec().get("status"), "closed")
        self.assertEqual(len(logged(w, "handled")), 2)
        self.assertEqual(logged(w, "answer"), [])
        self.assertNotIn(QID, [q["id"] for q in state.queue(state.load())])
        self.assertNotIn(QID, [p["question"] for p in state.pending(
            {"command": "pending.list", "session_id": "s1"}).get("answers", [])])
        from service import sources
        polled = sources.poll({"command": "poll", "session_id": "s1"})
        self.assertNotIn(QID, [v["id"] for v in polled.get("questions", [])])
        self.assertEqual(w.rec().get("status"), "closed")
        again = cast(dict[str, Any], relay.drop_pending({"command": "pending.drop", "session_id": "s1",
                                                         "question": QID}))
        self.assertFalse(again["ok"])

    def test_a_dropped_answer_whose_file_was_answered_pushes_no_handled_file(self) -> None:
        # @scenario answer-service: A dropped pending answer is never posted
        # A post refused for permission pushes the answer file at once. That
        # file answers the questions-branch file, so the drop pushes it no
        # handled file.
        w = World(self)
        ready(w, concerns="o/api", settled=True, files=[FILE])
        w.sent = surfaces.Sent(False, why="Missing Permissions (50013)", refusal="permission")
        post(preview(text="Yes"))
        self.assertTrue(state.load().get("pending", {})[QID].get("pushed"))
        relay.drop_pending({"command": "pending.drop", "session_id": "s1", "question": QID})
        self.assertEqual(logged(w, "handled"), [])
        self.assertEqual(w.rec().get("status"), "closed")

    def test_a_dropped_answer_closes_a_file_attached_after_its_answer_files(self) -> None:
        # @scenario answer-service: A dropped pending answer is never posted
        # A file attached after the kept answer pushed its answer files was
        # named by none of them, so the drop closes it with a handled file.
        w = World(self)
        ready(w, concerns="o/api", settled=True, files=[FILE])
        w.sent = surfaces.Sent(False, why="Missing Permissions (50013)", refusal="permission")
        post(preview(text="Yes"))
        store = state.load()
        later = {**FILE, "path": "questions/2026-10-02-retries-later.md"}
        state.questions(store)[QID].setdefault("files", []).append(cast(Any, later))
        state.save(store)
        relay.drop_pending({"command": "pending.drop", "session_id": "s1", "question": QID})
        self.assertEqual([p.get("closes") for _, p in logged(w, "handled")], ["2026-10-02-retries-later.md"])

    def test_a_file_attached_later_on_another_branch_is_not_taken_as_answered(self) -> None:
        # @scenario answer-service: A dropped pending answer is never posted
        # Files are told apart by branch and lore as well as path: one with
        # the same path on another branch, or in lore, still gets its handled file.
        w = World(self)
        ready(w, concerns="o/api", settled=True, files=[FILE])
        w.sent = surfaces.Sent(False, why="Missing Permissions (50013)", refusal="permission")
        post(preview(text="Yes"))
        store = state.load()
        files = state.questions(store)[QID].setdefault("files", [])
        files.append(cast(Any, {**FILE, "branch": "o/web", "repository": "o/web", "asked_from": "o/web"}))
        files.append(cast(Any, {**FILE, "lore": True}))
        state.save(store)
        relay.drop_pending({"command": "pending.drop", "session_id": "s1", "question": QID})
        self.assertEqual(len(logged(w, "handled")), 2)

    def test_a_dropped_answer_whose_answer_files_were_refused_closes_every_file(self) -> None:
        # @scenario answer-service: A dropped pending answer is never posted
        # When one questions branch cannot be pushed to, no answer file is
        # written on any branch, so the kept answer pushed nothing and the
        # drop closes every file.
        w = World(self)
        w.write["o/web"] = False
        web = {**FILE, "branch": "o/web", "repository": "o/web", "asked_from": "o/web",
               "path": "questions/2026-10-03-web.md"}
        ready(w, concerns="o/api", settled=True, files=[FILE, web])
        w.sent = surfaces.Sent(False, why="Missing Permissions (50013)", refusal="permission")
        post(preview(text="Yes"))
        self.assertEqual(logged(w, "answer"), [])
        self.assertNotIn("pushed", state.load().get("pending", {})[QID])
        relay.drop_pending({"command": "pending.drop", "session_id": "s1", "question": QID})
        self.assertIn("2026-10-01-retries-abcdef.md", [p.get("closes") for _, p in logged(w, "handled")])

    def _returned_after_answer_files(self) -> World:
        # A refusal for permission turns the channel off, and an answer kept
        # while its channel is off pushes its answer files at once. Then the
        # posting check passes and returns the answer to the queue.
        w = World(self)
        ready(w, concerns="o/api", settled=True, files=[FILE])
        w.sent = surfaces.Sent(False, why="Missing Permissions (50013)", refusal="permission")
        post(preview(text="Yes"))
        store = state.load()
        store.get("checks", {})["github:o/api"]["ok"] = True
        relay.return_pending(store, "check")
        state.save(store)
        self.assertEqual(len(logged(w, "answer")), 1)
        return w

    def test_a_returned_answer_kept_again_still_knows_its_answer_files(self) -> None:
        # @scenario answer-service: A dropped pending answer is never posted
        # Kept again after a refusal for its text, the answer keeps the
        # answer files it pushed, so a drop closes no file they answered.
        w = self._returned_after_answer_files()
        w.sent = surfaces.Sent(False, why="body is too long", refusal="text")
        post(preview(text="Yes"))
        relay.drop_pending({"command": "pending.drop", "session_id": "s1", "question": QID})
        self.assertEqual(logged(w, "handled"), [])

    def test_a_returned_answer_edited_and_kept_again_still_knows_its_answer_files(self) -> None:
        # @scenario answer-service: A dropped pending answer is never posted
        # The scenario's drop pushes a handled file only for each unanswered
        # file. Edited, then kept again after a refusal for its text or a
        # failed read of its thread, the answer pushes no new answer file;
        # the earlier one still answers FILE, so the drop logs no handled file.
        for fail in ("text", "fetch"):
            w = self._returned_after_answer_files()
            if fail == "text":
                w.sent = surfaces.Sent(False, why="body is too long", refusal="text")
            else:
                w.fetch_fails = "GitHub answered 403"
            post(preview(text="Yes, edited"))
            relay.drop_pending({"command": "pending.drop", "session_id": "s1", "question": QID})
            self.assertEqual(logged(w, "handled"), [])

    def test_an_answer_edited_while_kept_gets_its_file_once_posted(self) -> None:
        # @scenario answer-service: An edited answer pushed at once pushes a new file when posted
        # Kept again after an edit, the answer has no answer file for its new
        # text, so posting it later pushes one.
        for fail in ("text", "fetch"):
            w = self._returned_after_answer_files()
            if fail == "text":
                w.sent = surfaces.Sent(False, why="body is too long", refusal="text")
            else:
                w.fetch_fails = "GitHub answered 403"
            post(preview(text="Yes, edited"))
            w.fetch_fails = None
            w.sent = surfaces.Sent(True, url="https://github.com/o/api/issues/7#issuecomment-9", id="9")
            self.assertEqual(post(preview(text="Yes, edited"))["status"], "posted")
            self.assertEqual(len(logged(w, "answer")), 2)

    def test_an_unedited_answer_kept_again_gets_no_second_file_once_posted(self) -> None:
        # @scenario answer-service: An edited answer pushed at once pushes a new file when posted
        # Kept again unedited, after a refusal for its text or a failed read
        # of its thread, the answer already has an answer file holding its
        # text, so posting it from its question view pushes no second one.
        for fail in ("text", "fetch"):
            w = self._returned_after_answer_files()
            if fail == "text":
                w.sent = surfaces.Sent(False, why="body is too long", refusal="text")
            else:
                w.fetch_fails = "GitHub answered 403"
            post(preview(text="Yes"))
            w.fetch_fails = None
            w.sent = surfaces.Sent(True, url="https://github.com/o/api/issues/7#issuecomment-9", id="9")
            self.assertEqual(post(preview(text="Yes"))["status"], "posted")
            self.assertEqual(len(logged(w, "answer")), 1)

    def test_a_returned_answer_refused_again_pushes_no_second_answer_file(self) -> None:
        # @scenario answer-service: An edited answer pushed at once pushes a new file when posted
        # Unedited, the same answer refused again pushes no second file.
        w = self._returned_after_answer_files()
        w.sent = surfaces.Sent(False, why="Missing Permissions (50013)", refusal="permission")
        post(preview(text="Yes"))
        self.assertEqual(len(logged(w, "answer")), 1)

    def test_a_kept_answer_says_what_returns_it(self) -> None:
        # @scenario answer-service: A refused answer is kept pending
        # The answer mod words the kept answer's note from `returns`: an
        # answer refused for its text does not return to the queue once the
        # channel works again.
        cases: tuple[tuple[Literal["text", "permission"], str], ...] = (("text", "never"), ("permission", "check"))
        for refusal, returns in cases:
            w = World(self)
            ready(w)
            w.sent = surfaces.Sent(False, why="refused", refusal=refusal)
            out = post(preview(text="Yes"))
            self.assertEqual((out["status"], out.get("returns")), ("pending", returns))

    def test_a_drop_from_another_session_changes_nothing(self) -> None:
        # @scenario answer-service: A dropped pending answer is never posted
        # Only the session holding the lock may drop it.
        w = World(self)
        ready(w)
        w.sent = surfaces.Sent(False, why="body is too long", refusal="text")
        post(preview(text="A very long answer"))
        out = cast(dict[str, Any], relay.drop_pending({"command": "pending.drop", "session_id": "s2",
                                                       "question": QID}))
        self.assertTrue(out.get("lock_lost"))
        self.assertIn(QID, state.load().get("pending", {}))
        self.assertEqual(w.rec().get("status"), "pending")

    def test_a_failed_fetch_holds_the_answer_until_a_good_poll(self) -> None:
        # @scenario answer-service: A failed fetch stops the post
        # @scenario answer-service: An answer held back by a failed fetch returns after a good poll
        w = World(self)
        ready(w)
        w.fetch_fails = "GitHub answered 403"
        out = post(preview(text="Yes"))
        self.assertEqual(out["status"], "failed")
        self.assertEqual(w.posts, [])
        store = state.load()
        self.assertEqual(store.get("pending", {})[QID]["returns"], "poll")
        store.setdefault("last_poll", {})["github:o/api"] = state.iso(w.now)
        relay.return_pending(store, "poll")
        self.assertEqual(state.questions(store)[QID].get("status"), "open")

    def test_a_new_reply_stops_the_post(self) -> None:
        # @scenario answer-service: A new reply stops the post
        # @scenario answer-service: An answer held back by a new message pushes no file
        w = World(self)
        ready(w, files=[FILE])
        w.thread.append(msg("12", "api-bot[bot]", "Actually, also caching?", "2026-10-20T09:30:00Z", bot=True))
        out = post(preview(text="Yes"))
        self.assertEqual(out["status"], "held")
        self.assertEqual(w.posts, [])
        self.assertEqual(logged(w, "answer"), [])
        self.assertEqual(w.rec().get("replies", [])[0]["text"], "Actually, also caching?")
        self.assertEqual(w.rec().get("status"), "pending")

    def test_a_later_message_in_the_questions_comment_thread_stops_the_post(self) -> None:
        # @scenario answer-service: A later message in the question's comment thread stops a post
        for surface, kind, thread in (
                ("github", "review-comment", {"channel": "o/api", "repository": "o/api", "number": 7,
                                              "message": "11", "review_root": 10}),
                ("linear", "comment", {"channel": "linear:ENG", "issue": "ENG-1", "message": "11", "parent": "10"})):
            with self.subTest(surface=surface):
                w = World(self)
                qid = {"github": QID, "linear": "linear:ENG-1:11"}[surface]
                def say(mid: str, text: str, at: str, root: str | None) -> Any:
                    return msg(mid, "maya", text, at, surface=cast(Any, surface), kind=kind, reply_to=root)
                asked = say("11", "@adam Should retries back off?", "2026-10-20T09:00:00Z", "10")
                w.lock()
                w.question(qid, surface=surface, url=asked["url"], re_url=asked["url"],
                           channel_key={"github": "github:o/api", "linear": "linear:ENG"}[surface],
                           thread={"surface": surface, **thread})
                w.thread = [say("10", "About this line.", "2026-10-20T08:00:00Z", None), asked,
                            say("13", "Elsewhere.", "2026-10-20T09:10:00Z", "9")]
                with mock.patch.object(surfaces, "read_thread", return_value=w.thread):
                    store, cfg = state.load(), config.load()
                    rec = state.questions(store)[qid]
                    self.assertEqual(relay.check_thread(store, rec, cfg)[0], "ok")
                    later = say("12", "Never mind, sam.", "2026-10-20T09:20:00Z", "10")
                    w.thread.append(later)
                    self.assertEqual(relay.check_thread(store, rec, cfg)[0], "reply")
                    self.assertEqual([r["url"] for r in rec.get("replies", [])], [later["url"]])
                    self.assertEqual(relay.check_thread(store, rec, cfg)[0], "ok")

    def test_the_persons_own_message_stops_the_post(self) -> None:
        # @scenario answer-service: A new reply stops the post
        w = World(self)
        ready(w)
        w.thread.append(msg("12", "adam", "Let me check first.", "2026-10-20T09:30:00Z"))
        self.assertEqual(post(preview(text="Yes"))["status"], "held")
        self.assertEqual(w.posts, [])

    def test_an_answer_relayed_elsewhere_is_not_posted_twice(self) -> None:
        # @scenario answer-service: An answer relayed elsewhere is not posted twice
        w = World(self)
        ready(w)
        w.thread.append(msg("13", "answers[bot]", f"User says: yes\n\nRe: {URL}", "2026-10-20T09:40:00Z", bot=True))
        out = post(preview(text="Yes"))
        self.assertEqual(out["status"], "held")
        self.assertEqual(w.posts, [])
        self.assertEqual(w.rec().get("status"), "answered")

    def settled_at_the_post(self, **rec: Any) -> Any:
        w = World(self)
        ready(w, **rec)
        store = state.load()
        store["pending"] = {QID: {"question": QID, "text": "Yes, hourly.", "why": "r", "returns": "never",
                                  "named": ["o/api:questions/a.md"]}}
        state.save(store)
        w.thread.append(msg("13", "answers[bot]", f"User says: yes\n\nRe: {URL}", "2026-10-20T09:40:00Z", bot=True))
        out: Any = post(preview(text="Yes, daily."))
        self.assertEqual(out["status"], "held")
        self.assertNotIn(QID, state.load().get("pending", {}))
        return w, out

    def test_a_kept_answer_dropped_by_a_post_is_told_once(self) -> None:
        # @scenario answer-service: A post that finds its question answered tells the kept answer
        w, out = self.settled_at_the_post()
        self.assertIn("already settled: " + w.rec().get("url", "-"), out["dropped"])
        self.assertIn("Your answer: Yes, hourly.", out["dropped"])
        self.assertEqual(w.rec().get("handled_for"), ["o/api:questions/a.md"])
        res: Any = state.open_service({"command": "open", "session_id": "s1", "session_name": "s", "takeover": True})
        self.assertEqual([n for n in res["notices"] if n["kind"] == "kept-dropped"], [])

    def test_a_post_with_no_kept_answer_tells_none(self) -> None:
        # @scenario answer-service: A post that finds its question answered may have no text to tell
        w = World(self)
        ready(w)
        w.thread.append(msg("13", "answers[bot]", f"User says: yes\n\nRe: {URL}", "2026-10-20T09:40:00Z", bot=True))
        self.assertNotIn("dropped", post(preview(text="Yes")))

    def test_a_category_questions_answer_is_not_told(self) -> None:
        # @scenario answer-service: A post that finds its question answered may have no text to tell
        _, out = self.settled_at_the_post(has_category=True)
        self.assertNotIn("dropped", out)
        self.assertNotIn("hourly", str(out))


class Records(unittest.TestCase):
    def test_a_branch_question_is_logged_after_its_post(self) -> None:
        # @scenario answer-service: A questions-branch question asked in a post is answered in both places
        # @scenario answer-service: A relayed answer's file records the relay post as where it is recorded
        # @scenario answer-service: A GitHub relay's answer is read from the comment
        w = World(self)
        ready(w, files=[FILE])
        post(preview(text="Yes"))
        args, payload = logged(w, "answer")[0]
        self.assertEqual(payload["answer"]["answer_link"], w.sent.url)
        self.assertEqual(payload["answer"]["recorded_in"], w.sent.url)
        self.assertEqual(payload["answer"]["answers"], ["2026-10-01-retries-abcdef.md"])
        self.assertNotIn("text", payload["answer"])
        self.assertIn("--service", args)

    def test_logged_at_once_while_the_channel_is_off(self) -> None:
        # @scenario answer-service: An answer to a questions-branch question is logged at once
        w = World(self)
        ready(w, files=[FILE])
        store = state.load()
        setup.turn_off(store, "github", "o/api", "off")
        state.save(store)
        out = post(preview(text="Yes"))
        self.assertEqual(out["status"], "pending")
        payload = logged(w, "answer")[0][1]
        self.assertNotIn("answer_link", payload["answer"])
        self.assertTrue(state.load().get("pending", {})[QID].get("pushed"))

    def test_an_answer_kept_twice_while_the_channel_is_off_pushes_one_file(self) -> None:
        # @scenario answer-service: An edited answer pushed at once pushes a new file when posted
        # Back in the queue once the channel worked, then confirmed unedited
        # after it went off again: no second answer file. The first still
        # answers FILE, so a drop logs no handled file.
        w = World(self)
        ready(w, concerns="o/api", settled=True, files=[FILE])
        store = state.load()
        setup.turn_off(store, "github", "o/api", "off")
        state.save(store)
        post(preview(text="Yes"))
        store = state.load()
        store.get("checks", {})["github:o/api"]["ok"] = True
        relay.return_pending(store, "check")
        setup.turn_off(store, "github", "o/api", "off again")
        state.save(store)
        self.assertEqual(post(preview(text="Yes"))["status"], "pending")
        self.assertEqual(len(logged(w, "answer")), 1)
        relay.drop_pending({"command": "pending.drop", "session_id": "s1", "question": QID})
        self.assertEqual(logged(w, "handled"), [])

    def test_an_answer_pushed_at_once_pushes_a_new_file_only_when_edited(self) -> None:
        # @scenario answer-service: An edited answer pushed at once pushes a new file when posted
        # The answer's log file was pushed while the answer sat pending;
        # posting it pushes another only if its text was edited.
        for text, files in (("Yes, capped at a minute.", 2), ("Yes", 1)):
            with self.subTest(text=text):
                w = World(self)
                ready(w, files=[FILE])
                store = state.load()
                setup.turn_off(store, "github", "o/api", "off")
                state.save(store)
                self.assertEqual(post(preview(text="Yes"))["status"], "pending")
                store = state.load()
                store.get("checks", {})["github:o/api"]["ok"] = True
                relay.return_pending(store, "check")
                state.save(store)
                self.assertEqual(post(preview(text=text))["status"], "posted")
                found = logged(w, "answer")
                self.assertEqual(len(found), files)
                if files == 2:
                    self.assertEqual(found[1][1]["answer"]["answers"], ["2026-10-01-retries-abcdef.md"])
                    self.assertEqual(found[1][1]["answer"]["answer_link"], w.sent.url)

    def test_no_thread_is_logged_and_retried(self) -> None:
        # @scenario answer-service: A questions-branch question is answered by a new file
        # @scenario answer-service: A failed push of an answer with no thread is retried
        # @scenario answer-service: An unrelayed answer is logged as the person confirmed it
        w = World(self)
        ready(w, kind="file", no_thread=True, files=[{**FILE, "asked_in": None}], concerns="o/api", settled=True)
        w.log_result = {"version": 1, "status": "failed", "path": None, "why": "network down"}
        out = post(preview(text="Exactly this."))
        self.assertEqual(out["status"], "posted")
        self.assertEqual(w.posts, [])
        self.assertEqual(len(state.load().get("owed", [])), 1)
        self.assertEqual(logged(w, "answer")[0][1]["answer"]["text"], "Exactly this.")
        self.assertNotIn(QID, state.load().get("pending", {}))

    def test_one_answer_file_names_both_files(self) -> None:
        # @scenario answer-service: One answer file names both files holding the question
        w = World(self)
        ready(w, files=[{**FILE, "branch": "o/lore", "lore": True, "repository": None},
                        {**FILE, "branch": "o/lore", "lore": True, "repository": None,
                         "path": "questions/2026-10-02-retries-bcdef0.md"}])
        w.write["o/lore"] = True
        post(preview(text="Yes"))
        found = logged(w, "answer")
        self.assertEqual(len(found), 1)
        self.assertEqual(len(found[0][1]["answer"]["answers"]), 2)

    def test_an_answer_no_file_holds_is_recorded_or_not(self) -> None:
        # @scenario answer-service: An answer to a question no file holds is recorded too
        # @scenario answer-service: An answer the service cannot place is relayed, not recorded
        # @scenario answer-service: Without a lore repository, repository questions are still recorded
        w = World(self)
        ready(w, place="o/api")
        post(preview(text="Yes"))
        payload = logged(w, "answer")[0][1]
        self.assertEqual(payload["branch"], {"repository": "o/api"})
        self.assertNotIn("answers", payload["answer"])
        w2 = World(self)
        ready(w2, place="other")
        pv = preview(text="Yes")
        self.assertIn("not_recorded", pv["record"])
        post(pv)
        self.assertEqual(len(w2.posts), 1)
        self.assertEqual(logged(w2, "answer"), [])

    def test_an_owed_push_survives_a_crash(self) -> None:
        # @scenario answer-service: An owed push survives a crash
        # @scenario answer-service: A miss or citation owed when the service stopped is pushed later
        # Only answer pushes are owed here. on_open drops a miss without a URL as it
        # drops an answer, and holds a citation until the thread shows a relay post
        # that settles it, which this test does not reach.
        from service import record
        w = World(self)
        w.lock()
        store = state.load()
        with_url = record.owe(store, "answer", QID, {"kind": "answer", "answer": {}}, [], True)
        record.attach_url(store, with_url["id"], URL)
        record.owe(store, "answer", QID, {"kind": "answer", "answer": {}}, [], True)
        notices = record.on_open(store)
        self.assertEqual(notices, [])
        self.assertEqual(len(w.logs), 1)
        self.assertEqual(store.get("owed"), [])

    def test_a_push_refused_for_good_is_not_retried(self) -> None:
        # @scenario answer-service: A push the log command refuses for good is not retried
        # @scenario answer-service: A failed handled-file push is retried
        from service import record
        w = World(self)
        w.lock()
        store = state.load()
        record.owe(store, "handled", QID, {"kind": "handled"})
        w.log_code = 1
        notices = record.push_owed(store)
        self.assertEqual(store.get("owed"), [])
        self.assertIn("will not be retried", notices[0]["text"])
        w.log_code = 0
        w.log_result = {"version": 1, "status": "failed", "path": None, "why": "network down"}
        record.owe(store, "handled", QID, {"kind": "handled"})
        record.push_owed(store)
        self.assertEqual(len(store.get("owed", [])), 1)


class Previews(unittest.TestCase):
    def test_the_preview_names_the_branch(self) -> None:
        # @scenario answer-service: The preview names the branch and its visibility
        w = World(self)
        ready(w, place="o/api")
        self.assertEqual(preview(text="Yes")["record"], {"place": "o/api", "visibility": "private"})

    def test_the_preview_says_when_nothing_is_recorded(self) -> None:
        # @scenario answer-service: The preview says when nothing will be recorded
        # @scenario answer-service: An answer to a review request is recorded only on the item
        w = World(self)
        ready(w, kind="file", no_thread=True, has_category=True, files=[FILE])
        pv = preview(text="Yes")
        self.assertIn("category", pv["record"]["not_recorded"])
        self.assertTrue(any("asker gets nothing" in x for x in pv["warnings"]))
        ready(w, kind="item")
        self.assertIn("only record", preview(text="Looks good")["record"]["not_recorded"])

    def test_the_preview_warns_before_a_more_visible_record(self) -> None:
        # @scenario answer-service: The preview warns before a record more visible than its thread
        w = World(self)
        ready(w, surface="discord", thread={"surface": "discord", "channel": "111", "message": "11"},
              channel_key="discord:111", place="o/web")
        pv = preview(text="Yes")
        self.assertEqual(pv["record"]["visibility"], "public")
        self.assertIn("more_visible_than", pv["record"])
        self.assertEqual(w.posts, [])

    def test_the_preview_reads_the_place_s_visibility_once(self) -> None:
        # @scenario answer-service: The preview reports a branch visibility it could not read
        # The first read of o/web fails (None) and a later one would answer
        # private. The record's "visibility" and its more_visible_than key
        # must both rest on the failed read, so that the band's line saying
        # the place was treated as public matches the warning. Reading o/web
        # once is how _record_view meets that.
        reads: list[str] = []

        def visible(repo: str) -> Any:
            reads.append(repo)
            return None if reads.count(repo) == 1 else "private"

        rec = cast(Any, {"id": QID, "surface": "discord", "url": "discord:111/11",
                         "thread": {"surface": "discord", "channel": "111", "message": "11"}})
        with mock.patch.object(relay.github, "visibility", visible):
            view = relay._record_view(rec, [({"branch": {"repository": "o/web"}}, [])])  # pyright: ignore[reportPrivateUsage]
        self.assertIsNone(view["visibility"])
        self.assertIn("more_visible_than", view)
        self.assertEqual(reads.count("o/web"), 1)

    # No scenario covers this case. It checks the inquisitor spec's
    # requirement *An unreadable visibility that changes an outcome is
    # reported* for the thread's or source files' visibility, not for the
    # visibility of the repository that holds the record.
    def test_the_preview_names_a_thread_whose_visibility_it_could_not_read(self) -> None:
        w = World(self)
        ready(w, place="o/web")
        w.visibility["o/api"] = None
        record = preview(text="Yes")["record"]
        self.assertEqual(record["unreadable_sources"], ["o/api"])
        self.assertIn("more_visible_than", record)
        # A Discord thread counts as private by rule, not for lack of a read.
        ready(w, surface="discord", thread={"surface": "discord", "channel": "111", "message": "11"},
              channel_key="discord:111", place="o/web")
        record = preview(text="Yes")["record"]
        self.assertIn("more_visible_than", record)
        self.assertNotIn("unreadable_sources", record)

    # No scenario covers this case. It checks the inquisitor spec's
    # requirement *An unreadable visibility that changes an outcome is
    # reported* for the thread's or source files' visibility, not for the
    # visibility of the repository that holds the record.
    # An unread repository is listed only when the visibilities that were
    # read would not raise the more-visible warning by themselves.
    def test_an_unread_source_is_named_only_where_it_raised_the_warning(self) -> None:
        w = World(self)
        w.visibility["o/lib"] = None
        # World reads o/api as private, which raises the warning by itself.
        ready(w, kind="file", no_thread=True, concerns="o/web", settled=True,
              files=[{**FILE, "branch": "o/web", "repository": "o/lib", "asked_from": "o/api"}])
        record = preview(text="Yes")["record"]
        self.assertIn("more_visible_than", record)
        self.assertNotIn("unreadable_sources", record)

    # No scenario covers this case. It checks the inquisitor spec's
    # requirement *An unreadable visibility that changes an outcome is
    # reported* for the thread's or source files' visibility, not for the
    # visibility of the repository that holds the record.
    # Every unread repository is listed.
    def test_every_unread_source_is_named(self) -> None:
        w = World(self)
        w.visibility["o/lib"] = None
        w.visibility["o/api"] = None
        ready(w, kind="file", no_thread=True, concerns="o/web", settled=True,
              files=[{**FILE, "branch": "o/web", "repository": "o/lib", "asked_from": "o/api"}])
        self.assertEqual(preview(text="Yes")["record"]["unreadable_sources"], ["o/lib", "o/api"])

    def test_a_record_in_its_thread_s_own_repository_gets_no_warning(self) -> None:
        # @scenario answer-service: A record in its thread's own repository gets no warning
        w = World(self)
        ready_web(w, concerns="o/web", settled=True)
        w.visibility["o/web"] = None
        pv = preview(qid=WEB_QID, text="Yes")
        self.assertEqual(pv["record"]["place"], "o/web")
        self.assertNotIn("more_visible_than", pv["record"])
        self.assertNotIn("unreadable_sources", pv["record"])
        # The push agrees with the preview: the record is not sent as one
        # the person confirmed for a more visible place.
        self.assertEqual(post(pv)["status"], "posted")
        (args, _), = logged(w, "answer")
        self.assertNotIn("--confirm-visible", args)

    # No scenario covers this case. It checks the answer-service
    # requirement *A record in its source's own repository is not more
    # visible* for a question with no thread: only the files' repositories
    # other than the place are compared, and GitHub matches names without
    # regard to case.
    def test_only_files_naming_other_repositories_are_compared(self) -> None:
        w = World(self)
        w.visibility["o/web"] = None
        ready(w, kind="file", no_thread=True, concerns="o/web", settled=True,
              files=[{**FILE, "branch": "O/Web", "repository": "o/web", "asked_from": "o/web"}])
        self.assertNotIn("more_visible_than", preview(text="Yes")["record"])
        w.visibility["o/lib"] = None
        ready(w, kind="file", no_thread=True, concerns="o/web", settled=True,
              files=[{**FILE, "branch": "o/web", "repository": "o/web", "asked_from": "o/lib"}])
        record = preview(text="Yes")["record"]
        self.assertIn("more_visible_than", record)
        self.assertEqual(record["unreadable_sources"], ["o/lib"])

    # No scenario covers this case. It checks the inquisitor spec's
    # requirement *An unreadable visibility that changes an outcome is
    # reported*, here the more-visible warning: a repository whose
    # visibility cannot be read, spelled in two capitalisations, is listed
    # once in unreadable_sources, in the first spelling read, since GitHub
    # matches names without regard to case.
    def test_an_unread_source_is_named_once_whatever_its_case(self) -> None:
        w = World(self)
        w.visibility["o/api"] = None
        ready(w, kind="file", no_thread=True, concerns="o/web", settled=True,
              files=[{**FILE, "branch": "o/web", "repository": "o/api", "asked_from": "O/Api"}])
        self.assertEqual(preview(text="Yes")["record"]["unreadable_sources"], ["o/api"])

    def test_the_preview_says_an_answer_reaches_a_more_visible_run(self) -> None:
        # @scenario answer-service: The preview says an answer also reaches a more visible item's run
        w = World(self)
        ready(w, kind="file", no_thread=True, concerns="o/api", settled=True,
              files=[{**FILE, "asked_in": None, "asked_from": "o/web"}])
        self.assertIn("o/web", preview(text="Yes")["reaches_run"])
        # A question asked in a thread reaches no run this way, and nor does a file with no asked_from.
        for file in ({**FILE, "asked_in": "https://github.com/o/web/issues/1#issuecomment-1", "asked_from": "o/web"},
                     {**FILE, "asked_in": None, "asked_from": None}):
            with self.subTest(file=file):
                w = World(self)
                ready(w, kind="file", no_thread=True, concerns="o/api", settled=True, files=[file])
                self.assertNotIn("reaches_run", preview(text="Yes"))

    def test_a_pick_moves_the_record(self) -> None:
        # @scenario answer-service: The person moves a question to another place
        w = World(self)
        ready(w, surface="discord", thread={"surface": "discord", "channel": "111", "message": "11"},
              channel_key="discord:111", place="other")
        w.hits = [{"source": "decision-document", "label": "decision", "repository": "o/web",
                   "where": "openspec/specs/x/decisions.md", "quote": "", "terms": 1}]
        pv = preview(text="Yes", place="o/web")
        self.assertEqual(pv["record"]["place"], "o/web")
        self.assertTrue(any("recorded answer" in x for x in pv["warnings"]))


    # No scenario covers this case. It checks the answer-service requirement
    # *The person can pick another place in the preview*: the poll's view
    # marks each question whose place the core refuses to change in a
    # preview, so the mod offers no other place.
    def test_a_fixed_place_is_marked_in_the_view(self) -> None:
        w = World(self)
        ready(w, kind="item")
        self.assertTrue(state.view(w.rec(QID), None).get("place_fixed"))
        self.assertFalse(preview(text="Yes", place="o/web")["ok"])
        ready(w, files=[FILE])
        self.assertTrue(state.view(w.rec(QID), None).get("place_fixed"))
        ready(w)
        self.assertNotIn("place_fixed", state.view(w.rec(QID), None))

    def test_a_concerns_line_keeps_a_declines_miss_on_its_branch(self) -> None:
        # @scenario answer-service: A concerns line keeps a decline's miss on its branch
        w = World(self)
        ready(w, surface="discord", url="discord:111/11", re_url="discord:111/11",
              thread={"surface": "discord", "channel": "111", "message": "11"}, channel_key="discord:111",
              concerns="o/web", settled=True)
        self.assertEqual(preview(text="Yes", place="o/api")["record"]["place"], "o/api")
        self.assertFalse(preview("decline", reason=2, filter=3, place="o/api")["ok"])
        post(preview("decline", reason=2, filter=3))
        self.assertEqual(logged(w, "miss")[0][1]["branch"], {"repository": "o/web"})


class Declines(unittest.TestCase):
    def test_declining_with_nothing_to_answer(self) -> None:
        # @scenario answer-service: Declining with nothing to answer posts nothing
        # @scenario answer-service: A decline with nothing posted is kept in the state folder
        # @scenario answer-service: A message picked up by mistake logs no miss
        w = World(self)
        ready(w)
        w.question("sibling")
        state.set_screen({"command": "screen.set", "session_id": "s1", "question": QID})
        pv = preview("decline", reason=1)
        self.assertIsNone(pv["post"])
        post(pv)
        self.assertEqual(w.posts, [])
        self.assertEqual(w.rec().get("status"), "closed")
        self.assertTrue(w.rec().get("declined_nothing"))
        self.assertEqual(w.rec("sibling").get("status"), "open")
        self.assertEqual(logged(w, "miss"), [])

    def test_a_decline_drops_the_kept_answer(self) -> None:
        # @scenario answer-service: Declining a question drops its kept answer
        declines: list[dict[str, Any]] = [{"reason": 1}, {"reason": 2, "filter": 3, "unasked": True},
                                          {"reason": 2, "filter": 4}]
        for fields in declines:
            with self.subTest(**fields):
                w = World(self)
                ready(w, concerns="o/api", settled=True)
                w.sent = surfaces.Sent(False, why="body is too long", refusal="text")
                post(preview(text="A very long answer"))
                w.sent = surfaces.Sent(True, "5002", "https://github.com/o/api/issues/7#issuecomment-5002",
                                       "2026-10-20T10:00:01Z")
                self.assertIn(QID, state.load().get("pending", {}))
                self.assertEqual(post(preview("decline", **fields))["status"], "posted")
                self.assertEqual(state.load().get("pending"), {})

    def test_a_decline_closes_only_the_files_the_kept_answer_left_unanswered(self) -> None:
        # @scenario answer-service: Declining a question drops its kept answer
        # When a post is refused for permission, the service pushes the answer
        # file at once; for other refusals it does not.
        declines: list[dict[str, Any]] = [{"reason": 1}, {"reason": 2, "filter": 3, "unasked": True},
                                          {"reason": 2, "filter": 4}]
        for fields in declines:
            with self.subTest(**fields):
                w = World(self)
                ready(w, concerns="o/api", settled=True, files=[FILE])
                sent = w.sent
                w.sent = surfaces.Sent(False, why="Missing Permissions (50013)", refusal="permission")
                post(preview(text="Yes"))
                w.sent = sent
                store = state.load()
                store["checks"] = {k: {**c, "ok": True} for k, c in store.get("checks", {}).items()}
                later = {**FILE, "path": "questions/2026-10-02-retries-later.md"}
                state.questions(store)[QID].setdefault("files", []).append(cast(Any, later))
                state.save(store)
                self.assertEqual(post(preview("decline", **fields))["status"], "posted")
                self.assertEqual([p["closes"] for _, p in logged(w, "handled")], ["2026-10-02-retries-later.md"])

    def test_a_decline_after_an_ask_closes_no_file_the_kept_answer_answered(self) -> None:
        # @scenario answer-service: Declining a question drops its kept answer
        w = World(self)
        ready(w, concerns="o/api", settled=True, files=[FILE])
        sent = w.sent
        w.sent = surfaces.Sent(False, why="Missing Permissions (50013)", refusal="permission")
        post(preview(text="Yes"))
        w.sent = sent
        store = state.load()
        store["checks"] = {k: {**c, "ok": True} for k, c in store.get("checks", {}).items()}
        state.save(store)
        self.assertEqual(post(preview("ask", text="Which calls?"))["status"], "posted")
        store = state.load()
        # As the asker's reply would leave it.
        state.questions(store)[QID]["status"] = "open"
        state.save(store)
        post(preview("decline", reason=1))
        self.assertEqual(logged(w, "handled"), [])

    def test_the_inquisitors_reply_after_confirmation(self) -> None:
        # @scenario answer-service: The inquisitor's reply is posted once the person confirms it
        # @scenario answer-service: The person's filter 3 reply ends with the chosen line
        # @scenario answer-service: A decline with no note logs the default said after its post
        # @scenario answer-service: Agreeing to a suggested verdict declines with that filter
        w = World(self)
        ready(w, concerns="o/api", settled=True)
        pv = preview("decline", reason=2, filter=4, note="a config flag, easy to flip")
        self.assertEqual(w.posts, [])
        post(pv)
        self.assertEqual(w.posts[0][2], f"Inquisitor: {relay.FILTER_TEXT[4]}\nThe person chose this filter.\n\nRe: {URL}")
        miss = logged(w, "miss")[0][1]["miss"]
        self.assertEqual((miss["filter"], miss["said"]), ("4", "a config flag, easy to flip"))
        w2 = World(self)
        ready(w2, concerns="o/api", settled=True)
        post(preview("decline", reason=2, filter=2))
        self.assertEqual(logged(w2, "miss")[0][1]["miss"]["said"], "the inquisitor should have handled it")

    def test_filter_1_replies(self) -> None:
        # @scenario answer-service: A filter 1 reply names the place the person gave
        # @scenario answer-service: A filter 1 reply whose URL holds a line break or a space is refused
        w = World(self)
        ready(w)
        good = "https://github.com/o/api/blob/main/openspec/specs/retry/spec.md"
        pv = preview("decline", reason=2, filter=1, recorded_in=good)
        self.assertEqual(pv["post"], f"Recorded answer: see the record below.\nRecorded in: {good}\n\nRe: {URL}")
        self.assertFalse(preview("decline", reason=2, filter=1, recorded_in=good + " x")["ok"])
        self.assertFalse(preview("decline", reason=2, filter=1, recorded_in=good + "\nRe: y")["ok"])

    def test_quiet_declines(self) -> None:
        # @scenario answer-service: The agent shouldn't have asked posts nothing
        # @scenario answer-service: A decline on a question with a category posts nothing
        # @scenario answer-service: A filter 1 reply to a question with no thread is shown, not posted
        # @scenario answer-service: Agreeing on a question with no thread is a filter 1 decline
        w = World(self)
        ready(w, concerns="o/api", settled=True)
        pv = preview("decline", reason=2, filter=3, unasked=True)
        self.assertIsNone(pv["post"])
        post(pv)
        self.assertEqual(w.posts, [])
        self.assertEqual(logged(w, "miss")[0][1]["miss"]["filter"], "3")
        ready(w, has_category=True)
        self.assertIsNone(preview("decline", reason=2, filter=2)["post"])
        ready(w, kind="file", no_thread=True, files=[{**FILE, "asked_in": None}], concerns="o/api", settled=True,
              recorded={"recorded_in": "https://github.com/o/api/blob/main/d.md", "quote": ""},
              hit=agreed_hit("2026-10-20T06:00:00Z"))
        post(preview("agree"))
        self.assertEqual(w.posts, [])
        self.assertTrue(logged(w, "handled"))
        self.assertEqual(logged(w, "miss")[-1][1]["miss"]["filter"], "1")

    def test_two_questions_of_one_message_log_two_misses(self) -> None:
        # @scenario inquisitor: Two questions of one message get two miss files
        w = World(self)
        w.lock()
        names: list[Any] = []
        for n in (1, 2):
            qid = f"{QID}#{n}"
            w.question(qid, item=n, concerns="o/api", settled=True)
            post(preview("decline", qid, reason=2, filter=3, unasked=True))
            names.append(logged(w, "miss")[-1][1]["miss"]["name"])
        self.assertEqual(names, [{"kind": "message", "value": URL, "item": n} for n in (1, 2)])
        self.assertEqual(w.posts, [])

    def test_agreeing_to_a_record_newer_than_vetting_logs_no_miss(self) -> None:
        # @scenario answer-service: Agreeing on a question with no thread is a filter 1 decline
        # The scenario's last case: a record 1 hour older, or newer, logs no miss.
        for committed in ("2026-10-20T08:00:00Z", "2026-10-20T10:00:00Z", None):
            with self.subTest(committed=committed):
                w = World(self)
                ready(w, kind="file", no_thread=True, files=[{**FILE, "asked_in": None}], concerns="o/api",
                      settled=True, recorded={"recorded_in": "https://github.com/o/api/blob/main/d.md", "quote": ""},
                      hit=agreed_hit(committed))
                pv = preview("agree")
                self.assertIn("no miss is logged", pv["record"]["not_recorded"])
                self.assertIn(relay.NEWER_RECORD, post(pv)["warnings"])
                self.assertEqual(w.posts, [])
                self.assertTrue(logged(w, "handled"))
                self.assertEqual(logged(w, "miss"), [])

    def test_agreeing_on_a_persons_question_posts_with_no_miss(self) -> None:
        # @scenario answer-service: Agreeing to a person's question's recorded answer posts it with no miss
        w = World(self)
        w.visibility["o/api"] = "public"
        w.visibility["o/priv"] = "private"
        ready(w, agent=False, asker="person",
              recorded={"recorded_in": "https://github.com/o/priv/blob/main/d.md", "quote": ""})
        pv = preview("agree")
        self.assertTrue(any("shows that the record exists" in x for x in pv["warnings"]))
        post(pv)
        self.assertTrue(w.posts[0][2].startswith("Recorded answer: "))
        self.assertEqual(logged(w, "miss"), [])
        self.assertEqual(logged(w, "answer"), [])

    def test_where_misses_go(self) -> None:
        # @scenario answer-service: A miss on files sharing a repository holds it
        # @scenario answer-service: Files naming different repositories get no miss
        # @scenario answer-service: A miss on a thread question holds the repository it concerns
        # @scenario answer-service: A miss on a thread question names the thread's repository
        # @scenario answer-service: A decline's preview says an unsettled question's reply is input
        w = World(self)
        ready(w, concerns="o/api", settled=True, files=[FILE, {**FILE, "path": "questions/b.md"}])
        post(preview("decline", reason=2, filter=3))
        args, payload = logged(w, "miss")[0]
        self.assertEqual(payload["repository"], "o/api")
        self.assertEqual(args[args.index("--asked-from") + 1], "o/api")
        ready(w, concerns="o/api", settled=True, files=[FILE, {**FILE, "path": "questions/b.md", "repository": "o/web"}])
        pv = preview("decline", reason=2, filter=4)
        self.assertIn("different repositories", pv["record"]["not_recorded"])
        self.assertTrue(any("as input" in x for x in pv["warnings"]))
        ready(w, place="o/api")
        self.assertTrue(any("as input" in x for x in preview("decline", reason=2, filter=4)["warnings"]))

    def test_no_miss_outside_the_places(self) -> None:
        # @scenario answer-service: No miss goes outside the service's places or to a branch closed to the person
        # @scenario answer-service: A question with a category gets no miss
        # @scenario answer-service: A decline that posts nothing gets no hash-only miss
        w = World(self)
        for fields in ({"place": "other"}, {"place": "o/api", "has_category": True}):
            ready(w, **fields)
            self.assertIn("not_recorded", preview("decline", reason=2, filter=3)["record"])
        w.write["o/api"] = False
        ready(w, place="o/api")
        self.assertIn("cannot push", preview("decline", reason=2, filter=3)["record"]["not_recorded"])
        ready(w, surface="linear", thread={"surface": "linear", "issue": "ENG-1"}, channel_key="linear:ENG",
              place="o/web")
        pv = preview("decline", reason=2, filter=3, unasked=True)
        self.assertIsNone(pv["post"])
        self.assertTrue(any("more visible" in x for x in pv["warnings"]))
        self.assertEqual(logged(w, "miss"), [])

    def test_posting_a_warned_preview_confirms_the_miss(self) -> None:
        # @scenario answer-service: A confirmed miss goes to the more visible branch
        w = World(self)
        ready(w, surface="linear", thread={"surface": "linear", "issue": "ENG-1"}, channel_key="linear:ENG",
              url="https://linear.app/o/issue/ENG-1#comment-0a1b2c3d", place="o/web")
        post(preview("decline", reason=2, filter=3, unasked=True))
        args, payload = logged(w, "miss")[0]
        self.assertIn("--confirm-visible", args)
        self.assertEqual(payload["branch"], {"repository": "o/web"})
        self.assertNotIn("asked_in", payload)

    def test_a_confirmed_decline_note_goes_into_its_miss_file(self) -> None:
        # @scenario inquisitor: A person's confirmed decline note goes into its miss file
        # Posting the preview confirms the decline. The miss stays on o/web, so it needs
        # no confirmation that it is more visible.
        w = World(self)
        ready_web(w, concerns="o/web", settled=True)
        note = "o/api already retries this way"
        post(preview("decline", qid=WEB_QID, reason=2, filter=4, note=note))
        args, payload = logged(w, "miss")[0]
        self.assertEqual(payload["branch"], {"repository": "o/web"})
        self.assertEqual(payload["miss"]["said"], note)
        self.assertNotIn("--confirm-visible", args)

    def test_a_confirmed_record_names_its_own_branchs_repository(self) -> None:
        # @scenario answer-service: A confirmed record names its own branch's repository
        w = World(self)
        w.visibility["o/lore"] = "public"
        w.write["o/lore"] = True
        ready(w, concerns="o/lore", concerns_lore=True, settled=True)
        pv = preview("decline", reason=2, filter=3)
        self.assertTrue(any("o/lore is more visible" in x for x in pv["warnings"]))
        post(pv)
        args, payload = logged(w, "miss")[0]
        self.assertEqual(args[args.index("--asked-from") + 1], "o/lore")
        self.assertIn("--confirm-visible", args)
        self.assertEqual(payload["branch"], {"lore": "o/lore"})

    def test_a_person_required_question_declines_only_with_filter_1(self) -> None:
        # @scenario answer-service: A question spec-trace requires reaches the person
        # person_required=True: the question carries spec-trace's person-required line.
        w = World(self)
        ready(w, person_required=True)
        self.assertFalse(preview("decline", reason=2, filter=4)["ok"])

    def test_handled_files(self) -> None:
        # @scenario answer-service: Two questions-branch files get two handled files
        # @scenario answer-service: A failed post pushes no handled file
        # @scenario answer-service: An answer to a question with a category pushes only a handled file
        w = World(self)
        ready(w, concerns="o/api", settled=True, files=[FILE, {**FILE, "path": "questions/b.md"}])
        post(preview("decline", reason=1))
        self.assertEqual(len(logged(w, "handled")), 2)
        w2 = World(self)
        ready(w2, concerns="o/api", settled=True, files=[FILE])
        w2.sent = surfaces.Sent(False, why="boom", refusal="failed")
        post(preview("decline", reason=2, filter=2))
        self.assertEqual(logged(w2, "handled"), [])
        w3 = World(self)
        ready(w3, has_category=True, files=[FILE])
        post(preview(text="Yes"))
        self.assertEqual(len(logged(w3, "handled")), 1)
        self.assertEqual(logged(w3, "answer"), [])


class Asking(unittest.TestCase):
    def test_a_clarifying_question_goes_to_the_askers_thread(self) -> None:
        # @scenario answer-service: A clarifying question goes to the asker's thread
        w = World(self)
        ready(w, agent=False, asker="person", asked_by="maya")
        post(preview("ask", text="What do you mean by soon?"))
        self.assertTrue(w.posts[0][2].startswith("User asks: @maya What do you mean by soon?"))
        self.assertEqual(w.rec().get("status"), "waiting")

    def test_a_failed_question_to_the_asker_leaves_it_unanswered(self) -> None:
        # @scenario answer-service: A failed question to the asker or automatic post leaves its question unanswered
        w = World(self)
        ready(w)
        w.sent = surfaces.Sent(False, why="boom", refusal="failed")
        out = post(preview("ask", text="Which?"))
        self.assertEqual(out["status"], "failed")
        self.assertEqual(w.rec().get("status"), "open")


class Editing(unittest.TestCase):
    def test_an_automatic_post_edited_becomes_the_persons_words(self) -> None:
        # @scenario answer-service: An edited automatic post becomes the person's words
        # @scenario answer-service: An answer is edited in place
        # @scenario answer-service: An edit on another machine finds the post in the thread
        w = World(self)
        ready(w, status="answered")
        w.thread.append(msg("13", "answers[bot]", f"Recorded answer: see the record below.\nRecorded in: u\n\nRe: {URL}",
                            "2026-10-20T09:40:00Z", bot=True))
        pv = preview("edit", text="Back off.")
        self.assertEqual(pv["post"], f"User says: Back off.\n\nRe: {URL}")
        post(pv)
        self.assertEqual(w.edits, [("13", pv["post"])])
        self.assertEqual(w.posts, [])

    def test_editing_a_logged_answer_pushes_a_new_file(self) -> None:
        # @scenario answer-service: Editing a logged answer pushes a new log file
        w = World(self)
        ready(w, files=[FILE])
        post(preview(text="Yes"))
        post(preview("edit", text="Yes, capped."))
        found = logged(w, "answer")
        self.assertEqual(len(found), 2)
        self.assertEqual(found[1][1]["answer"]["answers"], ["2026-10-01-retries-abcdef.md"])


class MoreRecords(unittest.TestCase):
    def test_misses_off_github(self) -> None:
        # @scenario answer-service: A miss on a Linear question holds the asking message's URL
        # @scenario answer-service: A miss on an organization's Linear question names its lore repository
        # @scenario answer-service: A miss copies the most private asked_from
        # @scenario answer-service: A file's visibility stands in for a missing thread
        # @scenario answer-service: A miss goes to the questions branch
        from service import record
        w = World(self)
        w.write["o/lore"] = True
        w.visibility.update({"o/lore": "private", "o/public-item": "public", "o/private-item": "private"})
        linear: dict[str, Any] = {"id": "q", "surface": "linear", "url": "https://linear.app/o/issue/ENG-1#comment-0a1b2c3d",
                                  "text": "Q?", "asked_by": "bot", "thread": {"surface": "linear", "issue": "ENG-1"}}
        plan = record.miss_plan(cast(Any, {**linear, "concerns": "o/api"}), "adam", "3", "s", False, False)
        assert not isinstance(plan, str)
        self.assertEqual((plan[0]["repository"], plan[0]["asked_in"]), ("o/api", linear["url"]))
        self.assertEqual(plan[1][plan[1].index("--asked-from") + 1], "o/api")
        plan = record.miss_plan(cast(Any, {**linear, "concerns": "o/lore", "concerns_lore": True}), "adam", "3", "s",
                                False, False)
        assert not isinstance(plan, str)
        self.assertEqual((plan[0]["branch"], plan[1][-1]), ({"lore": "o/lore"}, "o/lore"))
        self.assertNotIn("repository", plan[0])
        files = [{**FILE, "branch": "o/lore", "lore": True, "repository": None, "asked_from": "o/public-item"},
                 {**FILE, "branch": "o/lore", "lore": True, "repository": None, "asked_from": "o/private-item"}]
        rec = cast(Any, {**linear, "surface": "github", "thread": {"repository": "o/api"}, "concerns": "o/lore",
                         "concerns_lore": True, "files": files})
        self.assertEqual(record.asked_from(rec, "o/lore", False), "o/private-item")
        w.visibility["o/lore"] = "public"
        lonely = cast(Any, {"id": "f", "surface": "github", "no_thread": True, "text": "Q?", "concerns": "o/lore",
                            "concerns_lore": True, "files": [files[1]]})
        self.assertIn("more visible", cast(str, record.miss_plan(lonely, "adam", "3", "s", False, False)))

    def test_agreeing_in_a_thread_pushes_no_answer_file(self) -> None:
        # @scenario answer-service: Agreeing in a thread on a questions-branch question pushes no answer file
        w = World(self)
        ready(w, files=[FILE], recorded={"recorded_in": "https://github.com/o/api/blob/main/d.md", "quote": ""})
        post(preview("agree"))
        self.assertTrue(w.posts[0][2].startswith("Recorded answer: "))
        self.assertEqual(len(logged(w, "handled")), 1)
        self.assertEqual(logged(w, "answer"), [])

    def test_agreeing_in_a_thread_logs_a_miss_only_for_an_older_record(self) -> None:
        for committed, misses in (("2026-10-20T06:00:00Z", 1), ("2026-10-20T08:00:00Z", 0), (None, 0)):
            with self.subTest(committed=committed):
                w = World(self)
                w.visibility["o/api"] = "public"
                ready(w, concerns="o/api", settled=True, hit=agreed_hit(committed),
                      recorded={"recorded_in": "https://github.com/o/api/blob/main/d.md", "quote": ""})
                post(preview("agree"))
                self.assertTrue(w.posts[0][2].startswith("Recorded answer: "))
                self.assertEqual(len(logged(w, "miss")), misses)

    def test_an_edited_automatic_post_is_recorded(self) -> None:
        # @scenario answer-service: An automatic post edited into the person's words is recorded
        # @scenario answer-service: Editing an agreed recorded answer into the person's words pushes a log file
        w = World(self)
        ready(w, status="answered", place="o/api")
        store = state.load()
        store["relay_posts"] = {QID: {"question": QID, "surface": "github", "id": "13", "url": URL + "3",
                                      "text": f"Recorded answer: see the record below.\nRecorded in: u\n\nRe: {URL}"}}
        state.save(store)
        post(preview("edit", text="Back off."))
        payload = logged(w, "answer")[0][1]
        self.assertEqual(payload["branch"], {"repository": "o/api"})
        self.assertEqual(payload["question"], "Should retries back off?")


    def test_an_edits_preview_warns_before_a_more_visible_record(self) -> None:
        # @scenario answer-service: An edit's preview warns before a more visible record
        w = World(self)
        discord = {"surface": "discord", "url": "discord:111/11", "re_url": "discord:111/11",
                   "thread": {"surface": "discord", "channel": "111", "message": "11"}, "channel_key": "discord:111"}
        ready(w, status="answered", concerns="o/web", settled=True, **discord)
        store = state.load()
        store["relay_posts"] = {QID: {"question": QID, "surface": "discord", "id": "13", "url": "discord:111/13",
                                      "channel": "111",
                                      "text": "Recorded answer: see the record below.\nRecorded in: u\n\nRe: discord:111/11"}}
        state.save(store)
        pv = preview("edit", text="Back off.")
        self.assertEqual(pv["record"]["place"], "o/web")
        self.assertTrue(any("o/web is more visible" in x for x in pv["warnings"]))
        self.assertEqual((w.edits, w.logs), ([], []))
        post(pv)
        self.assertEqual(w.edits[0][0], "13")
        self.assertEqual(logged(w, "answer")[0][1]["branch"], {"repository": "o/web"})



ENTRY = "https://github.com/o/lore/blob/main/entries/retry-1.md"
ENTRY_HIT: dict[str, Any] = {"source": "lore-entry", "label": "decision", "repository": "o/lore",
                             "where": "entries/retry-1.md", "quote": "Retries back off.", "terms": 2,
                             "committed": "2026-10-20T06:00:00Z"}


def cites(w: World) -> list[list[str]]:
    return [a[:5] for a, _ in w.logs if a and a[0] == "cite"]


class Citations(unittest.TestCase):
    def test_a_filter_1_decline_with_no_thread_still_cites_its_entry(self) -> None:
        # @scenario answer-service: A filter-1 decline with no thread still cites its entry
        w = World(self)
        w.visibility["o/lore"] = "private"
        w.write["o/lore"] = True
        ready(w, kind="file", no_thread=True, files=[{**FILE, "asked_in": None}], concerns="o/api", settled=True,
              hit=ENTRY_HIT, recorded={"recorded_in": ENTRY, "quote": "Retries back off."})
        pv = preview("decline", reason=2, filter=1, recorded_in=ENTRY)
        self.assertIsNone(pv["post"])
        post(pv)
        self.assertEqual(w.posts, [])
        self.assertIn("recorded", w.rec())
        self.assertEqual(cites(w), [["cite", "--lore", "o/lore", "--entry", "retry-1"]])

    def test_a_filter_1_decline_cites_its_entry_with_no_miss_file(self) -> None:
        # @scenario answer-service: A filter 1 decline pushes its citation even with no miss file
        w = World(self)
        w.write["o/api"] = False
        w.write["o/lore"] = True
        ready(w, concerns="o/api", settled=True, hit=ENTRY_HIT, recorded={"recorded_in": ENTRY, "quote": ""})
        pv = preview("decline", reason=2, filter=1, recorded_in=ENTRY)
        self.assertIn("cannot push", pv["record"].get("not_recorded", ""))
        post(pv)
        self.assertEqual(logged(w, "miss"), [])
        self.assertEqual(cites(w), [["cite", "--lore", "o/lore", "--entry", "retry-1"]])

    def test_citing_another_entry_than_the_one_shown_sends_none(self) -> None:
        # @scenario answer-service: Citing an inactive or out-of-scope entry sends none
        # Filter 1 shows only an active entry in scope, so an entry the
        # person names that is not the one shown may be inactive or out of
        # scope, and gets no citation.
        other = "https://github.com/o/lore/blob/main/entries/old-retry-2.md"
        for fields in ({"hit": ENTRY_HIT, "recorded": {"recorded_in": ENTRY, "quote": ""}}, {}):
            with self.subTest(shown=bool(fields)):
                w = World(self)
                w.write["o/lore"] = True
                ready(w, concerns="o/api", settled=True, **fields)
                post(preview("decline", reason=2, filter=1, recorded_in=other))
                self.assertEqual(cites(w), [])


    def test_a_record_that_is_no_lore_entry_sends_no_citation(self) -> None:
        # No scenario: a recorded_in that is no lore entry's URL, while the
        # question also has a lore entry filter 1 showed. The post goes on,
        # citing nothing.
        w = World(self)
        w.write["o/lore"] = True
        ready(w, concerns="o/api", settled=True, hit=ENTRY_HIT,
              recorded={"recorded_in": ENTRY, "quote": ""})
        post(preview("decline", reason=2, filter=1,
                     recorded_in="https://github.com/o/api/blob/main/docs/decisions.md"))
        self.assertEqual(cites(w), [])

    def test_a_decline_at_another_filter_cites_nothing(self) -> None:
        # No scenario: among declines, only one at filter 1 cites the entry
        # filter 1 showed; declined at filter 3 or 4, the same question
        # pushes no citation.
        for filt in (3, 4):
            with self.subTest(filter=filt):
                w = World(self)
                w.write["o/lore"] = True
                ready(w, concerns="o/api", settled=True, hit=ENTRY_HIT,
                      recorded={"recorded_in": ENTRY, "quote": ""})
                post(preview("decline", reason=2, filter=filt))
                self.assertEqual(cites(w), [])

class Survivors(unittest.TestCase):
    def test_a_category_answer_is_not_kept_pending(self) -> None:
        # @scenario answer-service: An answer to a question with a category pushes only a handled file
        # With nothing kept, the post is reported failed, with a `why` saying
        # so, not as a pending answer, and the question stays open to answer again. The
        # handled file is pushed all the same, once the answer is confirmed.
        for refusal in ("off", "text", "permission"):
            w = World(self)
            ready(w, has_category=True, files=[FILE])
            if refusal == "off":
                store = state.load()
                setup.turn_off(store, "github", "o/api", "off")
                state.save(store)
            else:
                w.sent = surfaces.Sent(False, why="refused", refusal=cast(Any, refusal))
            out = post(preview(text="the password is hunter2"))
            self.assertEqual(state.load().get("pending", {}), {})
            self.assertEqual(out["status"], "failed")
            self.assertIn("keeps no pending answer", out.get("why", ""))
            self.assertNotIn("returns", out)
            self.assertEqual(w.rec().get("status"), "open")
            self.assertEqual(len(logged(w, "handled")), 1)
            # Answered again after the failure, it pushes no second handled file.
            post(preview(text="the password is hunter2"))
            self.assertEqual(len(logged(w, "handled")), 1)

    def test_a_category_question_gets_one_handled_file_per_file(self) -> None:
        # @scenario answer-service: An answer to a question with a category pushes only a handled file
        # After a failed answer, a file attached since still gets its handled
        # file, and a later decline with nothing posted owes none again for a
        # file already handled.
        later = {**FILE, "path": "questions/2026-10-02-retries-123456.md"}
        w = World(self)
        ready(w, has_category=True, files=[FILE])
        w.sent = surfaces.Sent(False, why="refused", refusal="text")
        post(preview(text="a"))
        store = state.load()
        state.questions(store)[QID].setdefault("files", []).append(cast(Any, later))
        state.save(store)
        w.sent = surfaces.Sent(True, id="5001", url="https://github.com/o/api/issues/7#issuecomment-5001")
        post(preview(text="a"))
        self.assertEqual(sorted(str(p.get("closes")) for _, p in logged(w, "handled")),
                         ["2026-10-01-retries-abcdef.md", "2026-10-02-retries-123456.md"])
        w = World(self)
        ready(w, has_category=True, files=[FILE])
        w.sent = surfaces.Sent(False, why="refused", refusal="text")
        post(preview(text="a"))
        post(preview("decline", reason=1, filter=1, note="no"))
        self.assertEqual(w.rec().get("status"), "closed")
        self.assertEqual(len(logged(w, "handled")), 1)
        # Declined with nothing posted, reopened and then answered, it owes
        # no second handled file either.
        w = World(self)
        ready(w, has_category=True, files=[FILE])
        post(preview("decline", reason=1, filter=1, note="no"))
        self.assertTrue(state.reopen({"command": "reopen", "session_id": "s1", "question": QID})["ok"])
        w.sent = surfaces.Sent(True, id="5002", url="https://github.com/o/api/issues/7#issuecomment-5002")
        post(preview(text="a"))
        self.assertEqual(len(logged(w, "handled")), 1)

    def test_a_handling_relay_post_stops_the_answer(self) -> None:
        w = World(self)
        ready(w)
        w.thread.append(msg("13", "answers[bot]", f"Inquisitor: {relay.FILTER_TEXT[2]}\n\nRe: {URL}",
                            "2026-10-20T09:40:00Z", bot=True))
        self.assertEqual(post(preview(text="Yes"))["status"], "held")
        self.assertEqual(w.posts, [])
        self.assertEqual(w.rec().get("status"), "handled")


class Crash(Exception):
    pass


class Found(unittest.TestCase):
    def test_a_handled_file_survives_a_crash_after_the_post(self) -> None:
        from unittest import mock
        from service import record
        w = World(self)
        ready(w, files=[FILE], concerns="o/api", settled=True)
        pv = preview("decline", reason=2, filter=4)
        real = surfaces.post

        def boom(relay_: str, thread: state.Thread, text: str) -> surfaces.Sent:
            real(relay_, thread, text)
            w.thread.append(msg("5001", "answers[bot]", text, "2026-10-20T10:00:01Z", bot=True))
            raise Crash()
        with mock.patch.object(surfaces, "post", boom), self.assertRaises(Crash):
            post(pv)
        store = state.load()
        record.on_open(store)
        self.assertEqual(len(logged(w, "handled")), 1)

    def test_a_handled_file_owed_before_a_post_that_never_went_out_is_dropped(self) -> None:
        from unittest import mock
        from service import record
        w = World(self)
        ready(w, files=[FILE], concerns="o/api", settled=True)
        pv = preview("decline", reason=2, filter=4)

        def boom(relay_: str, thread: state.Thread, text: str) -> surfaces.Sent:
            raise Crash()
        with mock.patch.object(surfaces, "post", boom), self.assertRaises(Crash):
            post(pv)
        store = state.load()
        record.on_open(store)
        self.assertEqual(logged(w, "handled"), [])
        self.assertEqual(store.get("owed"), [])

    def test_a_reply_in_the_questions_second_stops_the_post(self) -> None:
        w = World(self)
        ready(w)
        w.thread.append(msg("12", "api-bot[bot]", "Also caching?", "2026-10-20T09:00:00Z", bot=True))
        self.assertEqual(post(preview(text="Yes"))["status"], "held")
        self.assertEqual(w.posts, [])

    def test_the_picked_place_is_recorded(self) -> None:
        w = World(self)
        ready(w, agent=False, asker="person", place="other")
        post(preview(text="Yes.", place="o/web"))
        self.assertEqual([p["branch"] for _, p in logged(w, "answer")], [{"repository": "o/web"}])

    def test_an_answer_cites_no_entry(self) -> None:
        w = World(self)
        ready(w, hit={"source": "lore-entry", "repository": "o/lore"},
              recorded={"recorded_in": "https://github.com/o/lore/blob/main/entries/retry-1.md", "quote": ""})
        post(preview(text="No, do not back off."))
        self.assertEqual([a for a, _ in w.logs if a and a[0] == "cite"], [])

    def test_a_category_answer_leaves_no_text_after_its_post(self) -> None:
        w = World(self)
        ready(w, has_category=True)
        post(preview(text="the password is hunter2"))
        self.assertNotIn("hunter2", (state.folder() / "state.json").read_text())

    def test_a_secret_answer_is_on_disk_only_until_posted(self) -> None:
        # @scenario answer-service: A secret question's previewed answer is on disk only until posted
        import os
        import stat
        from unittest import mock
        w = World(self)
        ready(w, has_category=True)

        def files_holding(text: str) -> list[str]:
            return [str(p) for p in state.folder().rglob("*") if p.is_file() and text in p.read_text()]
        pv = preview(text="the password is hunter2")
        held = files_holding("hunter2")
        self.assertTrue(held)
        for path in held:
            self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        post(pv)
        self.assertEqual(files_holding("hunter2"), [])
        # The relay's command reads the text from a private file, deleted
        # once the command returns.
        during: list[list[str]] = []

        def skill_json(name: str, script: str, args: list[str], stdin: str | None = None) -> tuple[Any, str]:
            during.append(files_holding("hunter2"))
            return {"ok": True, "messageId": "300", "url": "u"}, ""
        with mock.patch.object(surfaces, "post", REAL_POST), mock.patch("service.host.skill_json", skill_json):
            surfaces.post("dbot", {"surface": "discord", "channel": "111", "message": "11"},
                          "User says: the password is hunter2")
        self.assertTrue(during[0])
        self.assertEqual(files_holding("hunter2"), [])
        # A preview and an input file an earlier session left are deleted
        # when the service next opens.
        preview(text="the password is swordfish")
        state.private_input("the password is swordfish")
        self.assertTrue(files_holding("swordfish"))
        w.open()
        self.assertEqual(files_holding("swordfish"), [])

    def test_no_answer_service_file_holds_the_relays_token(self) -> None:
        # @scenario answer-service: No answer-service file holds a relay identity's token
        import os
        from unittest import mock
        from common import config_path
        w = World(self)
        ready(w, surface="discord", url="discord:111/11", re_url="discord:111/11",
              thread={"surface": "discord", "channel": "111", "message": "11"}, channel_key="discord:111")
        w.thread = [msg("11", "maya", "<@900> Should retries back off?", "2026-10-20T09:00:00Z", surface="discord")]
        calls: list[tuple[str, list[str]]] = []

        def skill_json(name: str, script: str, args: list[str], stdin: str | None = None) -> tuple[Any, str]:
            calls.append((name, args))
            return {"ok": True, "messageId": "300", "url": "discord:111/300"}, ""
        token = "MTIzNDU2Nzg5MDEyMzQ1Njc4.relay-token"
        with mock.patch.object(surfaces, "post", REAL_POST), mock.patch("service.host.skill_json", skill_json), \
                mock.patch.dict(os.environ, {"DISCORD_BOT_TOKEN": token}):
            self.assertEqual(post(preview(text="Yes"))["status"], "posted")
        self.assertEqual([(n, a[:3]) for n, a in calls], [("discord-bot", ["--identity", "dbot", "post"])])
        written = [p for p in state.folder().rglob("*") if p.is_file()] + [config_path()]
        self.assertTrue(written)
        self.assertFalse([str(p) for p in written if token in p.read_text()])

    def test_a_discord_relayed_answers_file_holds_the_text_sent(self) -> None:
        # @scenario answer-service: A log file of a Discord-relayed answer holds the text before mentions are rewritten
        from unittest import mock
        w = World(self)
        ready(w, surface="discord", url="discord:111/11", re_url="discord:111/11",
              thread={"surface": "discord", "channel": "111", "message": "11"}, channel_key="discord:111",
              files=[{**FILE, "asked_in": "https://discord.com/channels/1/111/11"}])
        w.thread = [msg("11", "maya", "<@900> Should retries back off?", "2026-10-20T09:00:00Z", surface="discord")]
        sent: list[str] = []

        def skill_json(name: str, script: str, args: list[str], stdin: str | None = None) -> tuple[Any, str]:
            from pathlib import Path
            sent.append(Path(args[args.index("--message-file") + 1]).read_text())
            return {"ok": True, "messageId": "300", "url": "discord:111/300"}, ""
        with mock.patch.object(surfaces, "post", REAL_POST), mock.patch("service.host.skill_json", skill_json):
            post(preview(text="Ask @maya, she owns it."))
        self.assertEqual(logged(w, "answer")[0][1]["answer"]["text"], sent[0])
        self.assertTrue(sent[0].startswith("User says: Ask @maya, she owns it."))

    def test_a_linear_relayed_answer_keeps_its_link_unfetched(self) -> None:
        # @scenario answer-service: A questions-branch answer relayed on Linear keeps its link unfetched
        import json
        from unittest import mock
        from service import host
        w = World(self)
        link = "https://linear.app/o/issue/ENG-1#comment-0a1b2c3d"
        ready(w, surface="linear", url="https://linear.app/o/issue/ENG-1#comment-11",
              re_url="https://linear.app/o/issue/ENG-1#comment-11",
              thread={"surface": "linear", "issue": "ENG-1", "issue_id": "i1", "message": "11"},
              channel_key="linear:ENG", files=[{**FILE, "asked_in": "https://linear.app/o/issue/ENG-1#comment-11"}])
        w.thread = [msg("11", "lin-bot", "@lin-adam Should retries back off?", "2026-10-20T09:00:00Z",
                        surface="linear", mentions=["lin-adam"])]
        sent: list[str] = []
        fetched: list[Any] = []

        def skill(name: str, script: str, args: list[str], stdin: str | None = None) -> host.Done:
            from pathlib import Path
            sent.append(Path(args[args.index("--body-file") + 1]).read_text())
            return host.Done(0, json.dumps({"ok": True, "id": "c1", "url": link}), "")
        def linear(query: str, variables: dict[str, Any], relay: str | None) -> tuple[dict[str, Any] | None, str]:
            fetched.append(query)
            return None, "not faked"
        with mock.patch.object(surfaces, "post", REAL_POST), mock.patch("service.host.skill", skill), \
                mock.patch("service.host.linear", linear):
            self.assertEqual(post(preview(text="Yes, capped."))["status"], "posted")
        payload = logged(w, "answer")[0][1]["answer"]
        self.assertEqual(payload["text"], sent[0])
        self.assertTrue(payload["text"].startswith("User says: Yes, capped."))
        self.assertEqual(payload["answer_link"], link)
        self.assertEqual((fetched, w.gh_asked), ([], []))

    def test_the_answer_service_writes_only_to_the_state_folder(self) -> None:
        # @scenario answer-service: The answer service writes only to the state folder
        from service import sources
        w = World(self)
        ready(w, files=[FILE])

        def everything() -> dict[str, float]:
            return {str(p): p.stat().st_mtime for p in w.home.rglob("*") if p.is_file()}
        before = everything()
        sources.poll({"command": "poll", "session_id": "s1"})
        state.set_screen({"command": "screen.set", "session_id": "s1", "question": QID})
        post(preview(text="Yes"))
        changed = [p for p, t in everything().items() if before.get(p) != t]
        self.assertTrue(changed)
        folder = str(state.folder())
        self.assertEqual([p for p in changed if not p.startswith(folder + "/")], [])
        # Its clones of subscribed repositories are in the state folder too.
        import search
        self.assertTrue(str(search.subscribed_clone("o/api")).startswith(folder + "/"))

    def test_asking_on_a_question_with_no_thread_is_refused(self) -> None:
        w = World(self)
        ready(w, kind="file", no_thread=True, files=[{**FILE, "asked_in": None}], concerns="o/api", settled=True)
        self.assertFalse(preview("ask", text="What do you mean?")["ok"])
        self.assertEqual(w.rec().get("status"), "open")

    def test_agreeing_on_a_persons_thread_copy_closes_its_file(self) -> None:
        w = World(self)
        ready(w, agent=False, asker="person", files=[FILE],
              recorded={"recorded_in": "https://github.com/o/api/blob/main/d.md", "quote": ""})
        post(preview("agree"))
        self.assertEqual(len(logged(w, "handled")), 1)

    def test_an_edit_after_a_deleted_automatic_post_edits_the_survivor(self) -> None:
        from test_judge import both, judging
        w = World(self)
        judging(w, concerns="o/api", settled=True)
        q = w.thread[0]
        first = msg("4000", "answers[bot]", f"Inquisitor: {relay.FILTER_TEXT[4]}\n\nRe: {URL}",
                    "2026-10-20T10:00:00Z", bot=True)
        mine = msg("5001", "answers[bot]", f"Inquisitor: {relay.FILTER_TEXT[4]}\n\nRe: {URL}",
                   "2026-10-20T10:00:05Z", bot=True)
        w.after = [q, first, mine]
        both(filter_="4")
        self.assertEqual(w.deletes, ["5001"])
        w.thread = [q, first]
        store = state.load()
        store["screen"] = QID
        state.save(store)
        post(preview("edit", text="Actually, ask me."))
        self.assertEqual([e for e, _ in w.edits], ["4000"])


class Found2(unittest.TestCase):
    def test_an_owner_subscriptions_repository_is_posted_to(self) -> None:
        from test_state import CONFIG
        w = World(self, {**CONFIG, "answer_service": {**CONFIG["answer_service"],
                                                     "github": {"relay": "answers", "subscriptions": ["o"]}}})
        ready(w)
        self.assertEqual(post(preview(text="Back off."))["status"], "posted")

    def test_an_old_review_is_no_new_reply(self) -> None:
        w = World(self)
        ready(w)
        w.thread = [msg("desc", "maya", "A PR", "2026-10-19T08:00:00Z", kind="description"),
                    msg("11", "api-bot[bot]", "@adam Should retries back off?", "2026-10-20T09:00:00Z", bot=True),
                    msg("r1", "bob", "LGTM overall", "2026-10-19T12:00:00Z", kind="review",
                        url="https://github.com/o/api/pull/7#pullrequestreview-1")]
        self.assertEqual(post(preview(text="Back off."))["status"], "posted")

    def test_a_category_ask_edited_stays_an_ask(self) -> None:
        w = World(self)
        ready(w, has_category=True)
        post(preview("ask", text="Which service?"))
        self.assertTrue(cast(str, preview("edit", text="Which service exactly?")["post"]).startswith("User asks: "))

    def test_a_category_post_found_in_the_thread_leaves_no_text(self) -> None:
        w = World(self)
        ready(w, has_category=True, status="answered")
        w.thread.append(msg("13", "answers[bot]", f"User says: the password is hunter2\n\nRe: {URL}",
                            "2026-10-20T09:40:00Z", bot=True))
        preview("edit", text="Never mind.")
        self.assertNotIn("hunter2", (state.folder() / "state.json").read_text())

    def test_an_edit_takes_no_place(self) -> None:
        w = World(self)
        ready(w, status="answered", place="other")
        store = state.load()
        store["relay_posts"] = {QID: {"question": QID, "surface": "github", "id": "13", "url": URL + "3",
                                      "text": f"User says: yes\n\nRe: {URL}"}}
        state.save(store)
        self.assertFalse(preview("edit", text="Yes, capped.", place="o/web")["ok"])


class Found3(unittest.TestCase):
    def test_an_owners_failed_posting_check_keeps_its_repositories_off(self) -> None:
        import config
        from test_state import CONFIG
        World(self, {**CONFIG, "answer_service": {**CONFIG["answer_service"],
                                                  "github": {"relay": "answers", "subscriptions": ["o"]}}})
        store = state.load()
        store["checks"] = {"github:": {"surface": "github", "name": "id", "ok": True},
                           "github:o": {"surface": "github", "name": "relay can post", "ok": False}}
        self.assertFalse(setup.posts_to(store, config.load(), "github", "o/api"))

    def test_a_repository_owner_in_another_case_matches_its_subscription(self) -> None:
        import config
        from test_state import CONFIG
        World(self, {**CONFIG, "answer_service": {**CONFIG["answer_service"],
                                                  "github": {"relay": "answers", "subscriptions": ["org"]}}})
        store = state.load()
        store["checks"] = {"github:": {"surface": "github", "name": "id", "ok": True}}
        self.assertTrue(setup.posts_to(store, config.load(), "github", "Org/r"))

    def test_an_owner_subscription_matches_any_case(self) -> None:
        import config
        from test_state import CONFIG
        World(self, {**CONFIG, "answer_service": {**CONFIG["answer_service"],
                                                  "github": {"relay": "answers", "subscriptions": ["O"]}}})
        store = state.load()
        store["checks"] = {"github:": {"surface": "github", "name": "id", "ok": True}}
        self.assertTrue(setup.posts_to(store, config.load(), "github", "o/api"))

    def test_a_category_answer_keeps_no_rephrasing(self) -> None:
        w = World(self)
        ready(w, has_category=True)
        post(preview(text="Yes.", revision={"text": "Is the vault password rotated?", "summary": "s"}))
        self.assertNotIn("vault", (state.folder() / "state.json").read_text())


class SettledKept(unittest.TestCase):
    def kept(self, status: state.Status, returns: Any = "never") -> World:
        w = World(self)
        w.question(QID, status=status)
        store = state.load()
        store["pending"] = {QID: {"question": QID, "text": "Yes, hourly.", "why": "r", "returns": returns,
                                  "named": ["o/api:questions/a.md"]}}
        state.save(store)
        return w

    def told(self) -> Any:
        res: Any = state.open_service({"command": "open", "session_id": "s1", "session_name": "s", "takeover": True})
        return [n for n in res["notices"] if n["kind"] == "kept-dropped"]

    def test_a_settled_questions_kept_answer_is_dropped_at_opening(self) -> None:
        # @scenario answer-service: An answer kept for a question answered elsewhere is dropped
        statuses: list[state.Status] = ["answered", "handled", "closed", "ignored"]
        for status in statuses:
            with self.subTest(status=status):
                w = self.kept(status)
                [notice] = self.told()
                store = state.load()
                self.assertNotIn(QID, store.get("pending", {}))
                self.assertEqual(w.rec().get("handled_for"), ["o/api:questions/a.md"])
                self.assertEqual(w.rec().get("status"), status)
                self.assertIn("already settled: " + w.rec().get("url", "-"), notice["text"])
                self.assertIn("Your answer: Yes, hourly.", notice["text"])
                self.assertEqual(self.told(), [])

    def test_a_dropped_answer_to_a_question_with_a_category_shows_no_text(self) -> None:
        # @scenario answer-service: An answer kept for a question answered elsewhere is dropped
        w = self.kept("answered")
        store = state.load()
        state.questions(store)[QID]["has_category"] = True
        state.save(store)
        [notice] = self.told()
        self.assertIn("already settled: " + w.rec().get("url", "-"), notice["text"])
        self.assertNotIn("Your answer", notice["text"])
        self.assertNotIn("Yes, hourly.", notice["text"])
        self.assertNotIn(QID, state.load().get("pending", {}))

    def test_a_kept_answer_whose_question_is_not_settled_stays(self) -> None:
        # @scenario answer-service: An answer kept for a question answered elsewhere is dropped
        statuses: list[state.Status] = ["pending", "open", "waiting", "judging"]
        for status in statuses:
            with self.subTest(status=status):
                self.kept(status)
                self.assertEqual(self.told(), [])
                self.assertIn(QID, state.load().get("pending", {}))

    def test_a_settled_questions_answer_does_not_return_to_the_queue(self) -> None:
        # @scenario answer-service: An answer kept for a question answered elsewhere is dropped
        ways: list[Literal["check", "poll"]] = ["check", "poll"]
        for why in ways:
            with self.subTest(returns=why):
                w = self.kept("answered", why)
                ready(w, status="answered")
                store = state.load()
                store["last_poll"] = {"github:o/api": state.iso(w.now)}
                relay.return_pending(store, why)
                state.save(store)
                self.assertEqual(w.rec().get("status"), "answered")
                self.assertEqual(len(self.told()), 1)
                self.assertEqual(w.rec().get("status"), "answered")

    def test_no_kept_answer_is_dropped_while_a_post_runs(self) -> None:
        # @scenario answer-service: No kept answer is dropped while a post runs
        self.kept("answered")
        with state.holding("post.mutex", fcntl.LOCK_SH), state.holding("post.mutex", fcntl.LOCK_SH):
            self.assertEqual(self.told(), [])
            self.assertIn(QID, state.load().get("pending", {}))
        self.assertEqual(len(self.told()), 1)
        self.assertNotIn(QID, state.load().get("pending", {}))

    def test_an_answer_a_post_removed_just_before_the_lock_was_taken_is_not_told(self) -> None:
        # @scenario answer-service: An answer kept for a question answered elsewhere is dropped
        self.kept("answered")
        real = state.holding

        def holding(name: str, how: int = fcntl.LOCK_EX) -> Any:
            if name == "post.mutex":
                store = state.load()
                store.get("pending", {}).pop(QID)
                state.save(store)
            return real(name, how)
        with mock.patch.object(state, "holding", holding):
            self.assertEqual(self.told(), [])

    def test_a_post_holds_the_lock_while_it_runs(self) -> None:
        # @scenario answer-service: No kept answer is dropped while a post runs
        self.kept("open")
        alone = fcntl.LOCK_EX | fcntl.LOCK_NB

        def run(request: Any) -> Any:
            with self.assertRaises(BlockingIOError), state.holding("post.mutex", alone):
                pass
            with state.holding("post.mutex", fcntl.LOCK_SH | fcntl.LOCK_NB):
                return {"version": 1, "ok": True}
        with mock.patch.object(relay, "_post", run):
            self.assertTrue(relay.post({"command": "post", "session_id": "s1", "preview": "p"})["ok"])
        with state.holding("post.mutex", alone):
            pass


if __name__ == "__main__":
    unittest.main()


class Found4(unittest.TestCase):
    LQ = "linear:ENG-1:11"

    def non_member(self) -> World:
        w = World(self)
        ready(w)
        w.question(self.LQ, surface="linear", url="https://linear.app/o/issue/ENG-1#comment-11",
                   re_url="https://linear.app/o/issue/ENG-1#comment-11",
                   thread={"surface": "linear", "issue": "ENG-1", "issue_id": "i1", "message": "11"},
                   channel_key="linear:ENG")
        w.thread = [msg("11", "maya", "Should retries back off?", surface="linear", mentions=["lin-adam"])]
        store = state.load()
        store.setdefault("checks", {})["linear-member:ENG"]["ok"] = False
        state.save(store)
        return w

    def test_a_decline_posts_nothing_in_a_team_the_person_left(self) -> None:
        # @scenario answer-service: A team the person left is no longer shown
        w = self.non_member()
        out = post(preview("decline", qid=self.LQ, reason=2, filter=3))
        self.assertNotEqual(out["status"], "posted")
        self.assertEqual(w.posts, [])

    def test_an_edit_posts_nothing_in_a_team_the_person_left(self) -> None:
        # @scenario answer-service: A team the person left is no longer shown
        w = self.non_member()
        store = state.load()
        store.setdefault("relay_posts", {})[self.LQ] = cast(Any, {"id": "p9", "text": "old", "channel": None,
                                                                  "url": "https://linear.app/o/issue/ENG-1#comment-p9"})
        state.questions(store)[self.LQ]["status"] = "answered"
        state.save(store)
        pv = preview("edit", qid=self.LQ, text="Edited")
        if pv.get("ok"):
            self.assertNotEqual(post(pv)["status"], "posted")
        self.assertEqual(w.edits, [])
