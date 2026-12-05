"""Tests for service/record.py: owed pushes and their retries, and the
plans, which are the `log` command's input and flags for each answer,
handled and miss file.

A plan is checked as the `log` command receives it; that command's own
tests check the file it writes."""

import datetime
import unittest
from pathlib import Path
from typing import Any, cast
from unittest import mock

import config
from service import record, relay, state
from test_state import World

QID = "github:o/api#7:11"
URL = "https://github.com/o/api/issues/7#issuecomment-5001"


def ref(path: str, branch: str = "o/lore", *, lore: bool = True, repository: str | None = None,
        asked_from: str | None = None) -> state.FileRef:
    return {"branch": branch, "path": path, "lore": lore, "repository": repository,
            "asked_from": asked_from, "asked_in": None}


class Owing(unittest.TestCase):
    def setUp(self) -> None:
        self.w = World(self)
        self.w.lock()
        self.store = state.load()

    def test_an_answer_takes_its_relay_post_s_url(self) -> None:
        # @scenario answer-service: A relayed answer's file records the relay post as where it is recorded
        # record's part: once posted, the answer's recorded_in and answer_link
        # are both the relay post's URL.
        owed = record.owe(self.store, "answer", QID, {"kind": "answer", "answer": {"text": "Yes."}}, [], True)
        other = record.owe(self.store, "answer", QID, {"kind": "answer", "answer": {}}, [], True)
        record.attach_url(self.store, owed["id"], URL)
        self.assertEqual(owed.get("url"), URL)
        self.assertEqual(owed["input"]["answer"], {"text": "Yes.", "answer_link": URL, "recorded_in": URL})
        self.assertNotIn("url", other)
        self.assertEqual(other["input"]["answer"], {})

    def test_a_reply_s_miss_is_named_by_the_reply(self) -> None:
        # @scenario answer-service: A reply's miss file is pushed after the reply
        # record's part: the miss waits for its reply, and then is named by
        # the reply's surface and id.
        miss = {"kind": "miss", "miss": {"filter": "3", "name": {"kind": "message", "value": "m"}}}
        owed = record.owe(self.store, "miss", QID, miss, ["--asked-from", "o/api"], True)
        self.assertEqual(record.push_owed(self.store), [])
        self.assertEqual(self.w.logs, [])
        record.attach_url(self.store, owed["id"], URL, reply_id="IC_5001", surface="github")
        self.assertEqual(owed["input"]["miss"]["name"], {"kind": "github", "value": "IC_5001"})
        record.push_owed(self.store)
        ((args, payload),) = self.w.logs
        self.assertEqual(args[-2:], ["--asked-from", "o/api"])
        self.assertEqual(payload["miss"]["name"], {"kind": "github", "value": "IC_5001"})

    # No scenario: a URL without a reply leaves a miss's name as it was.
    def test_a_miss_without_a_reply_keeps_its_name(self) -> None:
        name = {"kind": "message", "value": "m"}
        owed = record.owe(self.store, "miss", QID, {"kind": "miss", "miss": {"name": dict(name)}}, wait_url=True)
        record.attach_url(self.store, owed["id"], URL)
        self.assertEqual(owed["input"]["miss"]["name"], name)

    # No scenario: drop removes one owed push.
    def test_drop(self) -> None:
        a = record.owe(self.store, "handled", QID, {})
        b = record.owe(self.store, "handled", QID, {})
        record.drop(self.store, a["id"])
        self.assertEqual([o["id"] for o in self.store.get("owed", [])], [b["id"]])


class Pushing(unittest.TestCase):
    def setUp(self) -> None:
        self.w = World(self)
        self.w.lock()
        self.store = state.load()

    def test_a_log_push_passes_a_private_file_deleted_after(self) -> None:
        # @scenario answer-service: A failed handled-file push is retried
        # The World's fake checks the input file has mode 0600; it is gone
        # once the command returns, pushed or not.
        seen: list[Path] = []
        real = self.w.inquisitor

        def inquisitor(args: list[str], stdin: str | None = None) -> Any:
            seen.append(Path(args[args.index("--input") + 1]))
            self.assertTrue(seen[-1].is_relative_to(state.folder()))
            return real(args, stdin)

        record.owe(self.store, "handled", QID, {"version": 1, "kind": "handled", "closes": "f.md"})
        self.w.log_result = {"version": 1, "status": "failed", "path": None, "why": "network down"}
        with mock.patch.object(record.host, "inquisitor", inquisitor):
            self.assertEqual(record.push_owed(self.store), [])
            self.assertEqual(len(self.store.get("owed", [])), 1)
            self.w.log_result = {"version": 1, "status": "pushed", "path": "handled/f.md"}
            self.assertEqual(record.push_owed(self.store), [])
        self.assertEqual(self.store.get("owed"), [])
        self.assertEqual(len(seen), 2)
        self.assertFalse(any(p.exists() for p in seen))
        args, payload = self.w.logs[-1]
        self.assertEqual(args[:2] + args[3:], ["log", "--input", "--service"])
        self.assertEqual(payload, {"version": 1, "kind": "handled", "closes": "f.md"})

    def test_a_citation_push_passes_only_arguments(self) -> None:
        # @scenario answer-service: A lore entry's recorded answer sends a citation
        # record's part: the citation is pushed by `cite --service` for its entry.
        record.owe(self.store, "citation", QID, {"lore": "o/lore", "entry": "retry-backoff"})
        record.push_owed(self.store)
        self.assertEqual(self.w.logs, [(["cite", "--lore", "o/lore", "--entry", "retry-backoff", "--service"], {})])
        self.assertEqual(self.store.get("owed"), [])

    # No scenario: pushed, taken and skipped all end the owed push.
    def test_pushed_taken_and_skipped_are_done(self) -> None:
        for status in ("pushed", "taken", "skipped"):
            with self.subTest(status=status):
                self.w.log_result = {"version": 1, "status": status, "path": None}
                record.owe(self.store, "miss", QID, {})
                self.assertEqual(record.push_owed(self.store), [])
                self.assertEqual(self.store.get("owed"), [])

    def test_a_push_refused_for_good_is_dropped_and_told(self) -> None:
        # @scenario answer-service: A push the log command refuses for good is not retried
        for why in ("the push was refused: 403", "a rule protects the branch", "you lack push access",
                    "the branch needs a first commit"):
            with self.subTest(why=why):
                self.w.log_result = {"version": 1, "status": "failed", "path": None, "why": why}
                record.owe(self.store, "answer", QID, {})
                (notice,) = record.push_owed(self.store)
                self.assertEqual(notice["kind"], "push-failed")
                self.assertEqual(notice["text"], f"The answer file for question {QID} was not logged and "
                                                 f"will not be retried: {why}")
                self.assertEqual(self.store.get("owed"), [])

    def test_any_other_failure_stays_owed(self) -> None:
        # @scenario answer-service: A failed push of an answer with no thread is retried
        cases: list[tuple[int, str]] = [(2, ""), (127, ""), (0, "not json"), (0, "")]
        for code, out in cases:
            with self.subTest(code=code, out=out), \
                    mock.patch.object(record.host, "inquisitor", return_value=record.host.Done(code, out, "")):
                record.owe(self.store, "answer", QID, {})
                self.assertEqual(record.push_owed(self.store), [])
                self.assertEqual(len(self.store.get("owed", [])), 1)
                self.store["owed"] = []

    # No scenario: the command refusing (exit 1) is for good, with its reason.
    def test_a_refusing_command_is_for_good(self) -> None:
        self.w.log_code = 1
        record.owe(self.store, "miss", QID, {})
        (notice,) = record.push_owed(self.store)
        self.assertIn("will not be retried: refused: no push access", notice["text"])

    # No scenario: the last line of the command's output is its result.
    def test_the_last_line_is_the_result(self) -> None:
        out = 'warning: slow\n{"version": 1, "status": "pushed", "path": "x"}\n'
        with mock.patch.object(record.host, "inquisitor", return_value=record.host.Done(0, out, "")):
            record.owe(self.store, "answer", QID, {})
            record.push_owed(self.store)
        self.assertEqual(self.store.get("owed"), [])


class Opening(unittest.TestCase):
    def setUp(self) -> None:
        self.w = World(self)
        self.w.lock()
        self.w.question(QID)
        self.store = state.load()

    def on_open(self, outcome: str) -> list[Any]:
        calls: list[str] = []

        def check(store: state.Store, rec: state.QRec, cfg: config.Config) -> tuple[str, str]:
            calls.append(rec["id"])
            return outcome, ""

        with mock.patch.object(relay, "check_thread", check):
            notices = record.on_open(self.store)
        self.assertLessEqual(len(calls), 1, "the thread is checked once per question")
        return notices

    def test_a_handled_file_or_citation_waits_for_the_thread(self) -> None:
        # @scenario answer-service: A miss or citation owed when the service stopped is pushed later
        # The citation's case: a citation whose post went out before the stop
        # is pushed at the next opening once the thread shows that post, kept
        # while the thread cannot be read, and dropped otherwise. A handled
        # file is held the same way.
        for outcome, kept, pushed in (("settled", 0, 2), ("failed", 2, 0), ("ok", 0, 0), ("reply", 0, 0)):
            with self.subTest(outcome=outcome):
                self.w.logs.clear()
                self.store["owed"] = []
                record.owe(self.store, "handled", QID, {"kind": "handled"}, wait_url=True)
                record.owe(self.store, "citation", QID, {"lore": "o/lore", "entry": "e"}, wait_url=True)
                self.assertEqual(self.on_open(outcome), [])
                self.assertEqual(len(self.store.get("owed", [])), kept)
                self.assertEqual(len(self.w.logs), pushed)

    def test_an_answer_or_miss_without_its_post_s_url_is_dropped(self) -> None:
        # @scenario answer-service: An owed push survives a crash
        # At the next opening, an owed answer that has its post's URL is
        # pushed, and so is a push that never waited for a URL. An answer or
        # miss whose post never returned a URL is dropped, as is a push for a
        # question gone from the store.
        done = record.owe(self.store, "answer", QID, {"kind": "answer", "answer": {}}, wait_url=True)
        record.attach_url(self.store, done["id"], URL)
        record.owe(self.store, "answer", QID, {"kind": "answer"}, wait_url=True)
        record.owe(self.store, "miss", QID, {"kind": "miss"}, wait_url=True)
        record.owe(self.store, "handled", "github:o/api#9:1", {"kind": "handled"}, wait_url=True)
        record.owe(self.store, "handled", QID, {"kind": "handled"})
        self.on_open("ok")
        self.assertEqual(self.store.get("owed"), [])
        self.assertEqual([p["kind"] for _, p in self.w.logs], ["answer", "handled"])


def rec(**fields: Any) -> state.QRec:
    base: dict[str, Any] = {
        "id": QID, "surface": "github", "kind": "message", "asked_by": "api-bot[bot]",
        "asked_at": "2026-10-20T09:00:00Z", "url": "https://github.com/o/api/issues/7#issuecomment-11",
        "text": "Should retries back off?", "thread": {"surface": "github", "repository": "o/api"},
    }
    base.update(fields)
    return cast(state.QRec, base)


LINEAR = {"surface": "linear", "url": "https://linear.app/o/issue/ENG-1#comment-c1",
          "thread": {"surface": "linear", "channel": "ENG"}}


class Places(unittest.TestCase):
    def setUp(self) -> None:
        self.w = World(self)
        self.w.visibility.update({"o/lore": "public", "o/private-item": "private", "o/public-item": "public",
                                  "o/int": "internal"})

    # No scenario: the concerns field wins over the place field; a place of
    # other, none or "" is no place.
    def test_place(self) -> None:
        self.assertEqual(record.place(rec(concerns="o/lore", concerns_lore=True, place="o/web")), ("o/lore", True))
        self.assertEqual(record.place(rec(place="o/web")), ("o/web", False))
        for p in ("other", "none", ""):
            self.assertIsNone(record.place(rec(place=p)))
        self.assertIsNone(record.place(rec()))

    def test_a_thread_s_visibility(self) -> None:
        # @scenario answer-service: A file's visibility stands in for a missing thread
        # record's part: a question with no thread takes the least visible of
        # the repositories its files name (branch, repository and
        # asked_from), and none when any cannot be told.
        self.assertEqual(record.thread_visibility(rec()), "private")
        self.assertIsNone(record.thread_visibility(rec(**LINEAR)))
        # For a Linear thread, thread_visibility returns None, counted as
        # private, without reading any visibility: a Linear thread has no
        # repository, and the real github.visibility raises on None.
        with mock.patch.object(record.github, "visibility", side_effect=AssertionError("read")):
            self.assertIsNone(record.thread_visibility(rec(**LINEAR)))
        files = [ref("questions/a.md", "o/lore", asked_from="o/int"), ref("questions/b.md", "o/lore")]
        self.assertEqual(record.thread_visibility(rec(no_thread=True, files=files)), "internal")
        files.append(ref("questions/c.md", "o/unknown"))
        self.assertIsNone(record.thread_visibility(rec(no_thread=True, files=files)))
        self.assertTrue(record.more_visible("o/lore", rec(no_thread=True, files=files[:1])))
        self.assertFalse(record.more_visible("o/int", rec(no_thread=True, files=files[:1])))

    def test_a_confirmed_record_names_its_own_branch(self) -> None:
        # @scenario answer-service: A confirmed record names its own branch's repository
        files = [ref("questions/a.md", asked_from="o/private-item")]
        self.assertEqual(record.asked_from(rec(files=files), "o/lore", True), "o/lore")

    def test_a_miss_copies_the_most_private_asked_from(self) -> None:
        # @scenario answer-service: A miss copies the most private asked_from
        files = [ref("questions/a.md", asked_from="o/public-item"), ref("questions/b.md", asked_from="o/private-item")]
        self.assertEqual(record.asked_from(rec(files=files), "o/lore", False), "o/private-item")
        files.reverse()
        self.assertEqual(record.asked_from(rec(files=files), "o/lore", False), "o/private-item")

    def test_a_thread_question_names_its_thread_s_repository(self) -> None:
        # @scenario answer-service: A miss on a thread question names the thread's repository
        # @scenario answer-service: A miss on an organization's Linear question names its lore repository
        self.assertEqual(record.asked_from(rec(thread={"surface": "github", "repository": "o/web"}), "o/lore",
                                           False), "o/web")
        self.assertEqual(record.asked_from(rec(**LINEAR), "o/lore", False), "o/lore")


class Vetting(unittest.TestCase):
    def test_a_record_landed_over_2_hours_before_asking_predates_vetting(self) -> None:
        # @scenario answer-service: An agent's question answered by itself logs a miss
        # @scenario answer-service: An answer recorded after vetting logs no miss
        # record's part: whether the decision's file landed more than 2 hours
        # before the question was asked.
        asked = rec(asked_at="2026-10-20T09:00:00Z")
        at = datetime.datetime(2026, 10, 20, 9, tzinfo=datetime.timezone.utc)
        for hours, before in ((3, True), (2, False), (1, False), (-1, False)):
            with self.subTest(hours=hours):
                committed = (at - datetime.timedelta(hours=hours)).isoformat()
                self.assertIs(record.recorded_before_vetting(asked, {"committed": committed}), before)
        self.assertTrue(record.recorded_before_vetting(asked, {"committed": "2026-10-20T05:59:59+00:00"}))

    # No scenario: an unknown or unreadable time counts as after vetting.
    def test_an_unknown_time_is_not_before_vetting(self) -> None:
        asked = rec()
        for hit in (None, {}, {"committed": None}, {"committed": "yesterday"}):
            with self.subTest(hit=hit):
                self.assertFalse(record.recorded_before_vetting(asked, hit))
        self.assertFalse(record.recorded_before_vetting(rec(asked_at=None), {"committed": "2026-01-01T00:00:00Z"}))


class Misses(unittest.TestCase):
    def setUp(self) -> None:
        self.w = World(self)
        self.w.visibility.update({"o/lore": "public"})
        self.w.write.update({"o/lore": True})

    def plan(self, r: state.QRec, *, login: str | None = "adam", confirmed: bool = False,
             backs: bool = False) -> tuple[dict[str, Any], list[str]] | str:
        return record.miss_plan(r, login, "3", "answer service: clearly filter 3", confirmed, backs)

    def test_no_miss_where_it_cannot_be_placed_privately(self) -> None:
        # @scenario answer-service: No miss goes outside the service's places or to a branch closed to the person
        # @scenario answer-service: A question with a category gets no miss
        self.assertIn("has a category", self.plan(rec(concerns="o/api", has_category=True)))
        self.assertIn("no GitHub login", self.plan(rec(concerns="o/api"), login=None))
        self.assertIn("concerns no place", self.plan(rec(place="other")))
        self.w.write["o/web"] = False
        self.assertIn("cannot push to the questions branch of o/web", self.plan(rec(concerns="o/web")))
        self.w.write["o/web"] = None
        self.assertIn("cannot push", self.plan(rec(concerns="o/web")))

    def test_files_naming_different_repositories_get_no_miss(self) -> None:
        # @scenario answer-service: Files naming different repositories get no miss
        for other in ("o/web", None):
            with self.subTest(other=other):
                files = [ref("questions/a.md", repository="o/api"), ref("questions/b.md", repository=other)]
                plan = self.plan(rec(concerns="o/lore", concerns_lore=True, files=files))
                self.assertIn("name different repositories", cast(str, plan))

    def test_a_miss_on_files_sharing_a_repository_holds_it(self) -> None:
        # @scenario answer-service: A miss on files sharing a repository holds it
        files = [ref("questions/a.md", repository="o/api"), ref("questions/b.md", repository="o/api")]
        payload, _ = cast(tuple[dict[str, Any], list[str]],
                          self.plan(rec(concerns="o/lore", concerns_lore=True, files=files), confirmed=True))
        self.assertEqual(payload["repository"], "o/api")
        self.assertEqual(payload["branch"], {"lore": "o/lore"})

    def test_a_thread_miss_holds_what_it_concerns(self) -> None:
        # @scenario answer-service: A miss on a thread question holds the repository it concerns
        # An agent's question about o/api asked in an issue of o/web.
        r = rec(concerns="o/api", thread={"surface": "github", "repository": "o/web"})
        self.w.visibility["o/web"] = "public"
        payload, flags = cast(tuple[dict[str, Any], list[str]], self.plan(r))
        self.assertEqual(payload, {
            "version": 1, "kind": "miss", "branch": {"repository": "o/api"}, "question": "Should retries back off?",
            "repository": "o/api",
            "miss": {"filter": "3", "said": "answer service: clearly filter 3", "said_by": "adam",
                     "asked_by": "api-bot[bot]", "name": {"kind": "message", "value": r.get("url")}}})
        self.assertEqual(flags, ["--asked-from", "o/web"])

    def test_a_collective_s_miss_holds_no_repository(self) -> None:
        # @scenario answer-service: A miss on an organization's Linear question names its lore repository
        self.w.visibility["o/lore"] = "private"
        payload, flags = cast(tuple[dict[str, Any], list[str]],
                              self.plan(rec(concerns="o/lore", concerns_lore=True, **LINEAR)))
        self.assertNotIn("repository", payload)
        self.assertEqual(payload["branch"], {"lore": "o/lore"})
        self.assertEqual(flags, ["--asked-from", "o/lore"])

    def test_a_linear_miss_holds_the_asking_message_s_url(self) -> None:
        # @scenario answer-service: A miss on a Linear question holds the asking message's URL
        payload, flags = cast(tuple[dict[str, Any], list[str]], self.plan(rec(concerns="o/api", **LINEAR)))
        self.assertEqual((payload["repository"], payload["asked_in"]), ("o/api", LINEAR["url"]))
        self.assertEqual(flags, ["--asked-from", "o/api"])

    def test_a_more_visible_branch_needs_confirming_or_a_reply_to_back(self) -> None:
        # @scenario answer-service: A decline that posts nothing gets no hash-only miss
        # @scenario answer-service: A more visible questions branch gets a hash-only miss unconfirmed
        # @scenario answer-service: A confirmed miss goes to the more visible branch
        # o/web is public; the question was asked on Linear, read as private.
        r = rec(concerns="o/web", **LINEAR)
        self.assertIn("did not confirm the miss", cast(str, self.plan(r)))
        payload, flags = cast(tuple[dict[str, Any], list[str]], self.plan(r, backs=True))
        self.assertEqual(flags, ["--hash-only", "--asked-from", "o/web"])
        self.assertEqual(set(payload), {"version", "kind", "branch", "miss"})
        payload, flags = cast(tuple[dict[str, Any], list[str]], self.plan(r, confirmed=True))
        self.assertEqual(flags, ["--asked-from", "o/web", "--confirm-visible"])
        self.assertNotIn("asked_in", payload)
        self.assertEqual(payload["question"], "Should retries back off?")

    # No scenario: a question shown from its file, with no thread, is named
    # by that file and has no asker to record.
    def test_a_file_question_s_miss_is_named_by_its_file(self) -> None:
        files = [ref("questions/a.md", "o/api", lore=False, repository="o/api", asked_from="o/api")]
        payload, flags = cast(tuple[dict[str, Any], list[str]],
                              self.plan(rec(concerns="o/api", no_thread=True, files=files)))
        self.assertEqual(payload["miss"]["name"], {"kind": "file", "value": "questions/a.md"})
        self.assertNotIn("asked_by", payload["miss"])
        self.assertNotIn("asked_in", payload)
        self.assertEqual(flags, ["--asked-from", "o/api"])


class Answers(unittest.TestCase):
    def setUp(self) -> None:
        self.w = World(self)
        self.w.visibility.update({"o/lore": "public"})
        self.w.write.update({"o/lore": True})

    def test_two_files_get_two_handled_files(self) -> None:
        # @scenario answer-service: Two questions-branch files get two handled files
        files = [ref("questions/a.md"), ref("questions/b.md", "o/api", lore=False)]
        self.assertEqual(record.handled_plans(rec(files=files)), [
            {"version": 1, "kind": "handled", "branch": {"lore": "o/lore"}, "closes": "a.md"},
            {"version": 1, "kind": "handled", "branch": {"repository": "o/api"}, "closes": "b.md"}])
        self.assertEqual(record.handled_plans(rec()), [])

    def test_one_answer_file_names_both_files_on_a_branch(self) -> None:
        # @scenario answer-service: One answer file names both files holding the question
        files = [ref("questions/a.md"), ref("questions/b.md"), ref("questions/c.md", "o/api", lore=False,
                                                                     repository="o/api")]
        plans = cast(list[tuple[dict[str, Any], list[str]]],
                     record.answer_plans(rec(files=files, no_thread=True), "adam", "Yes.", None, False))
        self.assertEqual([(p["branch"], p["answer"]["answers"]) for p, _ in plans],
                         [({"lore": "o/lore"}, ["a.md", "b.md"]), ({"repository": "o/api"}, ["c.md"])])
        self.assertNotIn("repository", plans[0][0])
        self.assertEqual(plans[1][0]["repository"], "o/api")
        self.assertNotIn("asked_in", plans[0][0])

    def test_an_answer_no_file_holds_goes_where_the_question_concerns(self) -> None:
        # @scenario answer-service: An answer to a question no file holds is recorded too
        plans = cast(list[tuple[dict[str, Any], list[str]]],
                     record.answer_plans(rec(concerns="o/api"), "adam", "Yes.", None, False))
        ((payload, flags),) = plans
        self.assertEqual(payload, {
            "version": 1, "kind": "answer", "branch": {"repository": "o/api"}, "question": "Should retries back off?",
            "answer": {"answered_by": "adam", "authority": "decision", "text": "Yes."}, "repository": "o/api",
            "asked_in": "https://github.com/o/api/issues/7#issuecomment-11"})
        self.assertEqual(flags, ["--asked-from", "o/api"])

    def test_an_answer_the_service_cannot_place_is_not_recorded(self) -> None:
        # @scenario answer-service: An answer the service cannot place is relayed, not recorded
        self.assertEqual(record.answer_plans(rec(place="other"), "adam", "Yes.", None, False),
                         "the question concerns no place the answer service lists")
        self.w.write["o/web"] = False
        self.assertEqual(record.answer_plans(rec(concerns="o/web"), "adam", "Yes.", None, False),
                         "you cannot push to the questions branch of o/web")
        files = [ref("questions/a.md"), ref("questions/b.md", "o/web", lore=False)]
        self.assertIsInstance(record.answer_plans(rec(files=files), "adam", "Yes.", None, False), str)

    def test_an_item_question_is_recorded_only_on_the_item(self) -> None:
        # @scenario answer-service: An answer to a review request is recorded only on the item
        # record's part: an item question gets no answer file.
        self.assertEqual(record.answer_plans(rec(kind="item", concerns="o/api"), "adam", "Yes.", None, False),
                         "this comment on the item is the only record")

    # No scenario: a category or a missing login records nothing.
    def test_a_category_or_no_login_records_nothing(self) -> None:
        self.assertIn("by hash only", cast(str, record.answer_plans(rec(concerns="o/api", has_category=True),
                                                                    "adam", "Yes.", None, False)))
        self.assertEqual(record.answer_plans(rec(concerns="o/api"), None, "Yes.", None, False),
                         "the record needs your GitHub login")

    def test_a_rephrased_answer_keeps_its_rephrasing_and_discussion(self) -> None:
        # @scenario answer-service: An answer records the question the person saw
        # record's part: the question is the one the person saw, and the
        # rephrasing and discussion go in on one line each.
        revision = {"text": "Should retries\nback off  exponentially?", "summary": "We agreed\n on a cap."}
        plans = cast(list[tuple[dict[str, Any], list[str]]],
                     record.answer_plans(rec(concerns="o/api", text="Retry?"), "adam", "Yes.", revision, False))
        answer = plans[0][0]["answer"]
        self.assertEqual(plans[0][0]["question"], "Retry?")
        self.assertEqual((answer["rephrased"], answer["discussion"]),
                         ("Should retries back off exponentially?", "We agreed on a cap."))

    def test_a_confirmed_answer_for_a_more_visible_branch(self) -> None:
        # @scenario answer-service: A confirmed record names its own branch's repository
        # An answer from the private o/api's thread, confirmed for the public o/lore.
        r = rec(concerns="o/lore", concerns_lore=True)
        ((_, flags),) = cast(list[tuple[dict[str, Any], list[str]]],
                             record.answer_plans(r, "adam", "Yes.", None, True))
        self.assertEqual(flags, ["--asked-from", "o/lore", "--confirm-visible"])
        ((_, flags),) = cast(list[tuple[dict[str, Any], list[str]]],
                             record.answer_plans(r, "adam", "Yes.", None, False))
        self.assertEqual(flags, ["--asked-from", "o/api"])


if __name__ == "__main__":
    unittest.main()
