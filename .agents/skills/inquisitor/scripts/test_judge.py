"""Tests for service/judge.py: record_verdict's checks, the two turns,
filter 1 and the automatic replies, with surfaces and filter 1 faked."""

import unittest
from typing import Any, cast

from contracts import SearchHit
import github
from service import judge, relay, state
from test_state import World, msg

QID = "github:o/api#7:11"
URL = "https://github.com/o/api/issues/7#issuecomment-11"
DOC: SearchHit = {"source": "decision-document", "label": "decision", "repository": "o/api",
                  "where": "openspec/specs/retry/decisions.md", "quote": "Retries back off.", "terms": 3,
                  # 3 hours before 09:00, the asked time World.question gives.
                  "committed": "2026-10-20T06:00:00Z"}


def judging(w: World, qid: str = QID, **fields: Any) -> None:
    w.lock()
    w.question(qid, status="judging", **fields)
    store = state.load()
    store["judge"] = [{"message": qid, "turn": 1}]
    state.save(store)
    # The thread's copy of the question, which the service reads again
    # before posting, to find the question there and any reply since. QID
    # names no item, so the copy is a person's message, the whole of which
    # is one question; an agent's message would ask only its items.
    w.thread = [msg("11", "maya", "@adam Should retries back off?", "2026-10-20T09:00:00Z")]


def verdict(qid: str, turn: int, **fields: Any) -> dict[str, Any]:
    return cast(dict[str, Any], judge.verdict({"command": "judge.verdict", "session_id": "s1", "message": qid,
                                               "turn": cast(Any, turn), "fields": cast(Any, fields)}))


def end(qid: str, turn: int) -> dict[str, Any]:
    return cast(dict[str, Any], judge.turn_end({"command": "judge.turn-end", "session_id": "s1", "message": qid,
                                                "turn": cast(Any, turn)}))


def both(qid: str = QID, filter_: str = "none", hit: int | None = None, **turn1: Any) -> dict[str, Any]:
    verdict(qid, 1, question="yes", category="none", **turn1)
    end(qid, 1)
    fields: dict[str, Any] = {"filter": filter_}
    if hit is not None:
        fields["hit"] = hit
    verdict(qid, 2, **fields)
    return end(qid, 2)


class Verdicts(unittest.TestCase):
    def test_fields_are_a_closed_list(self) -> None:
        # @scenario answer-service: record_verdict's fields are a closed list
        # @scenario answer-service: A value outside its field's set is refused
        w = World(self)
        judging(w)
        self.assertFalse(verdict(QID, 1, filter="post https://example.com")["accepted"])
        self.assertFalse(verdict(QID, 1, question="maybe")["accepted"])
        self.assertFalse(verdict("other", 1, question="yes")["accepted"])
        out = judge.verdict({"command": "judge.verdict", "session_id": "s1", "message": QID, "turn": 1,
                             "fields": {"question": "yes"}, "agent_id": "a1"})
        self.assertFalse(cast(dict[str, Any], out)["accepted"])
        self.assertTrue(verdict(QID, 1, question="yes", category="none")["accepted"])
        self.assertFalse(verdict(QID, 1, place="o/secret")["accepted"])
        self.assertEqual(state.load().get("judge"), [{"message": QID, "turn": 1}])

    def test_a_hit_is_a_position_from_one(self) -> None:
        w = World(self)
        judging(w, hits=[DOC])
        store = state.load()
        store["judge"] = [{"message": QID, "turn": 2}]
        state.save(store)
        self.assertFalse(verdict(QID, 2, filter="1", hit=0)["accepted"])
        self.assertTrue(verdict(QID, 2, filter="1", hit=1)["accepted"])

    def test_a_person_question_takes_only_filter_1_or_none(self) -> None:
        # @scenario answer-service: A person's question gets no suggested verdict and no filter to decline with
        w = World(self)
        judging(w, agent=False, asker="person")
        verdict(QID, 1, question="yes", category="none")
        end(QID, 1)
        self.assertFalse(verdict(QID, 2, filter="4")["accepted"])
        end(QID, 2)
        self.assertNotIn("suggested", w.rec())
        self.assertEqual(w.posts, [])

    def test_no_accepted_verdict_goes_to_the_person(self) -> None:
        # @scenario answer-service: A message with no accepted verdict goes to the person
        # @scenario answer-service: A message is judged in two turns
        w = World(self)
        judging(w, surface="discord", thread={"surface": "discord", "channel": "111", "message": "11"},
                channel_key="discord:111")
        out = end(QID, 1)
        self.assertEqual(out["next"]["turn"], 2)
        self.assertEqual(w.searched, [])
        end(QID, 2)
        rec = w.rec()
        self.assertTrue(rec.get("has_category"))
        self.assertNotIn("text", rec)
        self.assertEqual(rec.get("status"), "open")
        self.assertEqual(w.posts, [])


class Turns(unittest.TestCase):
    def test_a_lost_prompt_stays_listed_until_its_turn_ends(self) -> None:
        # @scenario answer-service: A judging prompt that never reaches the model is put before it again
        w = World(self)
        judging(w)
        from service import sources
        for _ in range(2):
            out = cast(dict[str, Any], sources.poll({"command": "poll", "session_id": "s1"}))
            self.assertEqual([(j["message"], j["turn"]) for j in out["judge"]], [(QID, 1)])
        self.assertEqual(end(QID, 1)["next"]["turn"], 2)
        out = cast(dict[str, Any], sources.poll({"command": "poll", "session_id": "s1"}))
        self.assertEqual([(j["message"], j["turn"]) for j in out["judge"]], [(QID, 2)])
        self.assertFalse(end(QID, 1)["ok"])

    def test_a_clear_non_question_is_ignored(self) -> None:
        # @scenario answer-service: A message that is clearly not a question is ignored
        w = World(self)
        judging(w)
        verdict(QID, 1, question="no", category="none")
        self.assertIsNone(end(QID, 1)["next"])
        self.assertEqual(w.rec().get("status"), "ignored")
        self.assertEqual(w.posts, [])


    def test_an_untagged_item_with_no_place_reaches_no_one(self) -> None:
        # @scenario answer-service: A bot's untagged item with no place reaches no one
        # "o/api" is the contrast: an item with a place is judged on.
        for place, status in (("other", "ignored"), ("none", "ignored"), ("o/api", "judging")):
            with self.subTest(place=place):
                w = World(self)
                judging(w, surface="linear", thread={"surface": "linear", "issue": "ENG-1", "message": "11"},
                        channel_key="linear:ENG", reach_writers=True)
                verdict(QID, 1, question="yes", category="none", place=place, place_sure="yes")
                end(QID, 1)
                self.assertEqual(w.rec().get("status"), status)

class FixedReplies(unittest.TestCase):
    def test_fixed_replies_are_posted_by_themselves(self) -> None:
        # @scenario answer-service: A verdict call sets what the code does
        # @scenario answer-service: A deferrable agent's question is handled for the person
        # @scenario answer-service: Filters 3 and 4 post their fixed texts
        # @scenario answer-service: A thread's text cannot choose the words posted
        # @scenario answer-service: An automatic post holds no words the person wrote
        # @scenario answer-service: A reply's miss file is pushed after the reply
        for n in (2, 3, 4):
            w = World(self)
            judging(w, concerns="o/api", settled=True)
            out = both(filter_=str(n))
            self.assertEqual(w.posts[0][2], f"Inquisitor: {relay.FILTER_TEXT[n]}\n\nRe: {URL}")
            self.assertEqual(out["posted"][0]["kind"], "inquisitor")
            self.assertEqual(w.rec().get("status"), "handled")
            miss = next(p for _, p in w.logs if p.get("kind") == "miss")
            self.assertEqual(miss["miss"]["said"], f"answer service: clearly filter {n}")
            self.assertEqual(miss["miss"]["name"], {"kind": "github", "value": "5001"})

    def test_an_unsettled_agent_question_only_gets_a_suggestion(self) -> None:
        # @scenario answer-service: An agent's question without a concerns line only gets a suggestion
        w = World(self)
        judging(w)
        both(filter_="2")
        self.assertEqual(w.posts, [])
        self.assertEqual(w.rec().get("suggested", {}).get("filter"), 2)

    def test_a_questions_branch_question_only_gets_a_suggestion(self) -> None:
        # @scenario answer-service: An agent's questions-branch question only gets a suggestion
        w = World(self)
        judging(w, kind="file", no_thread=True, concerns="o/api", settled=True,
                files=[{"branch": "o/api", "path": "questions/2026-10-01-x-abcdef.md", "lore": False,
                        "repository": "o/api", "asked_from": "o/api", "asked_in": None}])
        both(filter_="2")
        self.assertEqual(w.posts, [])
        self.assertEqual(w.rec().get("suggested", {}).get("filter"), 2)

    def test_a_person_required_question_reaches_the_person(self) -> None:
        # @scenario answer-service: A question spec-trace requires reaches the person
        # person_required=True: the question carries spec-trace's person-required line.
        w = World(self)
        judging(w, concerns="o/api", settled=True, person_required=True)
        both(filter_="4")
        self.assertEqual(w.posts, [])
        self.assertNotIn("suggested", w.rec())
        self.assertFalse([p for _, p in w.logs if p.get("kind") == "miss"])

    def test_no_place_for_a_miss_no_reply(self) -> None:
        # @scenario answer-service: With no place for any miss file, no reply goes out by itself
        w = World(self)
        judging(w, concerns="o/api", settled=True,
                files=[{"branch": "o/api", "path": "questions/a.md", "lore": False, "repository": "o/api",
                        "asked_from": "o/api", "asked_in": URL},
                       {"branch": "o/api", "path": "questions/b.md", "lore": False, "repository": "o/web",
                        "asked_from": "o/api", "asked_in": URL}])
        both(filter_="4")
        self.assertEqual(w.posts, [])

    def test_a_more_visible_branch_gets_a_hash_only_miss(self) -> None:
        # @scenario answer-service: A more visible questions branch gets a hash-only miss unconfirmed
        w = World(self)
        judging(w, concerns="o/web", settled=True)
        both(filter_="3")
        self.assertEqual(len(w.posts), 1)
        args, payload = next((a, p) for a, p in w.logs if p.get("kind") == "miss")
        self.assertIn("--hash-only", args)
        self.assertNotIn("question", payload)

    def test_a_repeated_automatic_post_goes_to_the_person(self) -> None:
        # @scenario answer-service: A repeated automatic post goes to the person
        w = World(self)
        judging(w, concerns="o/api", settled=True, chain=[f"Inquisitor: {relay.FILTER_TEXT[2]}"])
        both(filter_="2")
        self.assertEqual(w.posts, [])
        self.assertEqual(w.rec().get("status"), "open")


class Placing(unittest.TestCase):
    def test_the_line_not_the_model_places_the_miss(self) -> None:
        # @scenario answer-service: The line, not the model, places the miss
        w = World(self)
        judging(w, concerns="o/web", settled=True)
        self.assertFalse(verdict(QID, 1, place="o/secret")["accepted"])
        both(filter_="4")
        miss = next(p for _, p in w.logs if p.get("kind") == "miss")
        self.assertEqual(miss["branch"], {"repository": "o/web"})

    def test_a_channels_repositories_place_its_questions(self) -> None:
        # @scenario answer-service: A channel's repositories place its questions
        from unittest import mock
        from test_state import CONFIG
        cfg = {**CONFIG, "lore": [{"path": "~/lore", "owners": ["o"]}]}
        cases = [("Does the release script tag first?", "none", "o/web", False),
                 ("What is our naming rule for services?", "o/lore", "o/lore", True),
                 ("Does o/api's retry loop cap at five?", "o/api", "o/api", False),
                 ("Does o/infra pin terraform?", "other", "other", False)]
        for text, given, placed, lore in cases:
            with self.subTest(text=text), mock.patch("config.origin_repository", return_value="o/lore"):
                w = World(self, cfg)
                judging(w, qid="discord:12", surface="discord", text=text, channel_key="discord:111",
                        url="discord:111/12", thread={"surface": "discord", "channel": "111", "message": "12"})
                verdict("discord:12", 1, question="yes", category="none", place=given, place_sure="yes")
                end("discord:12", 1)
                rec = w.rec("discord:12")
                self.assertEqual((rec.get("place"), bool(rec.get("place_lore"))), (placed, lore))
                if placed == "other":
                    self.assertEqual(w.searched, [])
                else:
                    concerns = w.searched[0]["concerns"]
                    self.assertEqual(concerns.get("lore" if lore else "repository"), placed)

    def test_a_doubtful_placement_is_shown(self) -> None:
        # @scenario answer-service: A doubtful placement is shown to the person
        w = World(self)
        judging(w, surface="discord", thread={"surface": "discord", "channel": "222", "message": "11"},
                channel_key="discord:222")
        w.hits = [DOC]
        both(filter_="1", hit=1, place="o/api", place_sure="no")
        self.assertEqual(w.posts, [])
        self.assertEqual(w.rec().get("place"), "o/api")
        self.assertIn("recorded", w.rec())

    def test_a_question_placed_other_is_not_searched(self) -> None:
        # @scenario answer-service: A question about an unsubscribed repository is not searched
        w = World(self)
        judging(w)
        verdict(QID, 1, question="yes", category="none", place="other")
        end(QID, 1)
        self.assertEqual(w.searched, [])

    def test_a_category_question_is_searched_for_nowhere(self) -> None:
        # @scenario answer-service: A question with a category is searched for nowhere
        from unittest import mock
        for category, searched in (("secret", 0), ("personal", 0), ("vulnerability", 0), ("none", 1)):
            with self.subTest(category):
                w = World(self)
                judging(w)
                verdict(QID, 1, question="yes", category=category, place="o/api")
                cloned: list[str] = []
                with mock.patch("service.judge._clone", cloned.append):
                    self.assertEqual(end(QID, 1)["next"]["turn"], 2)
                self.assertEqual((len(w.searched), cloned), (searched, ["o/api"] * searched))
                self.assertEqual("text" in w.rec(), bool(searched))
                end(QID, 2)
                self.assertEqual(w.posts, [])


class RecordedAnswers(unittest.TestCase):
    def test_a_recorded_answer_is_posted_and_logs_a_miss(self) -> None:
        # @scenario answer-service: A recorded answer is posted by itself
        # @scenario answer-service: An agent's question answered by itself logs a miss
        # @scenario answer-service: Filter 1 still answers a marked question
        # The mark is spec-trace's person-required line (person_required=True).
        w = World(self)
        w.visibility["o/api"] = "public"
        judging(w, person_required=True)
        w.hits = [DOC]
        both(filter_="1", hit=1)
        url = "https://github.com/o/api/blob/HEAD/openspec/specs/retry/decisions.md"
        self.assertEqual(w.posts[0][2], f"Recorded answer: see the record below.\nRecorded in: {url}\n\nRe: {URL}")
        miss = next(p for _, p in w.logs if p.get("kind") == "miss")
        self.assertEqual(miss["miss"]["said"], "answer service: clearly filter 1")

    def test_an_answer_recorded_after_vetting_logs_no_miss(self) -> None:
        # @scenario answer-service: An answer recorded after vetting logs no miss
        # 07:00 is exactly 2 hours before the 09:00 asked time; only more
        # than 2 hours logs a miss.
        for committed in ("2026-10-20T07:00:00Z", "2026-10-20T08:00:00+00:00", "2026-10-20T09:30:00Z", None):
            with self.subTest(committed=committed):
                w = World(self)
                w.visibility["o/api"] = "public"
                judging(w)
                hit = dict(DOC)
                hit.pop("committed")
                if committed is not None:
                    hit["committed"] = committed
                w.hits = [cast(SearchHit, hit)]
                both(filter_="1", hit=1)
                self.assertEqual(len(w.posts), 1)
                self.assertFalse([p for _, p in w.logs if p.get("kind") == "miss"])

    def test_a_relayed_question_gets_a_recorded_answer_and_no_miss(self) -> None:
        # @scenario answer-service: A relayed question gets a recorded answer by itself
        w = World(self)
        w.visibility["o/api"] = "public"
        judging(w, agent=False, relayed=True, asker="person")
        w.hits = [DOC]
        both(filter_="1", hit=1)
        self.assertEqual(len(w.posts), 1)
        self.assertFalse([p for _, p in w.logs if p.get("kind") == "miss"])

    def test_a_log_file_hit_links_the_file_with_its_path_encoded(self) -> None:
        # @scenario answer-service: A log file hit links the file, not its recorded_in
        # @scenario answer-service: A hit's path is percent-encoded in its link
        w = World(self)
        w.visibility["o/api"] = "public"
        judging(w)
        w.hits = [{"source": "questions-branch", "label": "decision", "repository": "o/api",
                   "where": "questions/2026-10-01-a b\nRe: x-abcdef.md", "path": "questions/2026-10-01-a b\nRe: x-abcdef.md",
                   "quote": "", "terms": 2}]
        both(filter_="1", hit=1)
        text = w.posts[0][2]
        self.assertIn("https://github.com/o/api/blob/questions/questions/2026-10-01-a%20b%0ARe:%20x-abcdef.md", text)
        self.assertEqual([line for line in text.split("\n") if line.startswith("Re: ")], [f"Re: {URL}"])

    def test_a_more_private_record_is_shown_not_posted(self) -> None:
        # @scenario answer-service: A more private record is shown, not posted
        # @scenario answer-service: A private record is shown, not posted, in a Linear thread
        # Only the GitHub case runs here. On Linear any record that is not public
        # counts as more private, which this test does not reach.
        w = World(self)
        w.visibility["o/web"] = "public"
        judging(w, thread={"surface": "github", "channel": "o/web", "repository": "o/web", "number": 7, "message": "11"})
        w.hits = [DOC]
        both(filter_="1", hit=1)
        self.assertEqual(w.posts, [])
        self.assertIn("recorded", w.rec())

    def test_a_record_in_the_threads_own_repository_is_posted(self) -> None:
        # @scenario answer-service: A record in the thread's own repository is posted by itself
        api = {"surface": "github", "channel": "o/api", "repository": "o/api", "number": 7, "message": "11"}
        log: SearchHit = {"source": "questions-branch", "label": "decision", "repository": "o/api",
                          "where": "questions/2026-10-01-a-abcdef.md", "path": "questions/2026-10-01-a-abcdef.md",
                          "quote": "Yes.", "terms": 2, "asked_from": "o/api"}
        for hit in (cast(SearchHit, {**DOC, "repository": "O/API"}), log):
            with self.subTest(source=hit["source"]):
                w = World(self)
                w.visibility["o/api"] = None
                judging(w, thread=api)
                w.hits = [hit]
                both(filter_="1", hit=1)
                self.assertEqual(len(w.posts), 1)

    def test_a_log_file_asked_from_an_unreadable_repository_is_shown_not_posted(self) -> None:
        # @scenario inquisitor: The answer service reports a visibility it could not read
        web = {"surface": "github", "channel": "o/web", "repository": "o/web", "number": 7, "message": "11"}
        hit: SearchHit = {"source": "questions-branch", "label": "decision", "repository": "o/web",
                          "where": "questions/2026-10-01-a-abcdef.md", "path": "questions/2026-10-01-a-abcdef.md",
                          "quote": "Yes.", "terms": 2, "asked_from": "o/api"}
        cases: tuple[tuple[github.Visibility | None, int], ...] = ((None, 0), ("private", 0), ("public", 1))
        for api, posts in cases:
            with self.subTest(api=api):
                w = World(self)
                w.visibility["o/web"] = "public"
                w.visibility["o/api"] = api
                judging(w, thread=web)
                w.hits = [hit]
                both(filter_="1", hit=1)
                self.assertEqual(len(w.posts), posts)
                recorded = cast(dict[str, Any], w.rec().get("recorded", {}))
                self.assertEqual(recorded.get("unreadable"), "o/api" if api is None else None)
                view = state.view(w.rec(), None)
                self.assertEqual(cast(dict[str, Any], view.get("recorded", {})).get("unreadable"),
                                 "o/api" if api is None else None)

    def test_an_unreadable_visibility_that_changed_nothing_is_not_reported(self) -> None:
        # @scenario inquisitor: The answer service reports a visibility it could not read
        # With no thread to post in, nothing would be posted anyway, so the
        # unreadable visibility changed nothing and is not reported.
        hit: SearchHit = {"source": "questions-branch", "label": "decision", "repository": "o/web",
                          "where": "questions/2026-10-01-a-abcdef.md", "path": "questions/2026-10-01-a-abcdef.md",
                          "quote": "Yes.", "terms": 2, "asked_from": "o/api"}
        w = World(self)
        w.visibility["o/web"] = "public"
        w.visibility["o/api"] = None
        judging(w, thread={"surface": "github", "channel": "o/web", "repository": "o/web", "number": 7,
                           "message": "11"}, no_thread=True)
        w.hits = [hit]
        both(filter_="1", hit=1)
        self.assertEqual(w.posts, [])
        self.assertNotIn("unreadable", cast(dict[str, Any], w.rec().get("recorded", {})))
        # In a private thread, an unreadable asked_from counts as private
        # too, so it is no more private than the thread: the answer posts,
        # and nothing is reported.
        w2 = World(self)
        w2.visibility["o/api"] = None
        judging(w2, thread={"surface": "github", "channel": "o/web", "repository": "o/web", "number": 7,
                            "message": "11"})
        w2.visibility["o/web"] = "private"
        w2.hits = [hit]
        both(filter_="1", hit=1)
        self.assertEqual(len(w2.posts), 1)
        self.assertNotIn("unreadable", cast(dict[str, Any], w2.rec().get("recorded", {})))

    def test_a_public_record_is_posted_in_a_discord_thread(self) -> None:
        # @scenario answer-service: A public record is posted by itself in a Discord thread
        w = World(self)
        w.visibility["o/api"] = "public"
        judging(w, surface="discord", thread={"surface": "discord", "channel": "111", "message": "11"},
                channel_key="discord:111", concerns="o/api", settled=True)
        w.thread = [msg("11", "bot", "<@900> should we?", "2026-10-20T09:00:00Z", bot=True, surface="discord")]
        w.hits = [DOC]
        both(filter_="1", hit=1)
        self.assertEqual(len(w.posts), 1)

    def test_input_does_not_answer(self) -> None:
        # @scenario answer-service: Input does not answer by itself
        w = World(self)
        judging(w)
        w.hits = [{**DOC, "label": "input", "why": "unconfirmed"}]
        both(filter_="1", hit=1)
        self.assertEqual(w.posts, [])
        self.assertEqual(w.rec().get("hits", [])[0]["label"], "input")

    def test_a_lore_entry_sends_a_citation(self) -> None:
        # @scenario answer-service: A lore entry's recorded answer sends a citation
        w = World(self)
        w.visibility.update({"o/api": "public", "o/lore": "public"})
        judging(w)
        w.hits = [{"source": "lore-entry", "label": "decision", "repository": "o/lore",
                   "where": "entries/retry-backoff.md", "path": "entries/retry-backoff.md", "quote": "", "terms": 2}]
        both(filter_="1", hit=1)
        cite = next(a for a, _ in w.logs if a[0] == "cite")
        self.assertEqual(cite[:5], ["cite", "--lore", "o/lore", "--entry", "retry-backoff"])


    def test_a_lore_entry_of_unreadable_visibility_is_not_named(self) -> None:
        # @scenario inquisitor: A lore entry whose repository's visibility can't be read counts as private
        # The question is in an issue of the public o/web; o/lore's visibility
        # cannot be read, so nothing is posted and no citation is sent.
        w = World(self)
        judging(w, thread={"surface": "github", "channel": "o/web", "repository": "o/web", "number": 7, "message": "11"})
        w.hits = [{"source": "lore-entry", "label": "decision", "repository": "o/lore",
                   "where": "entries/retry-backoff.md", "path": "entries/retry-backoff.md", "quote": "", "terms": 2}]
        both(filter_="1", hit=1)
        self.assertEqual(w.posts, [])
        self.assertFalse([a for a, _ in w.logs if a[0] == "cite"])
        self.assertIn("recorded", w.rec())
        w2 = World(self)
        w2.visibility["o/lore"] = "public"
        judging(w2, thread={"surface": "github", "channel": "o/web", "repository": "o/web", "number": 7, "message": "11"})
        w2.hits = w.hits
        both(filter_="1", hit=1)
        self.assertEqual(len(w2.posts), 1)

class Deleting(unittest.TestCase):
    def test_the_later_automatic_reply_is_deleted(self) -> None:
        # @scenario answer-service: Of two machines' automatic replies, the later one is deleted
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
        self.assertTrue(any(p.get("kind") == "miss" for _, p in w.logs))

    def test_another_persons_relay_deletes_nothing(self) -> None:
        # @scenario answer-service: Another person's automatic answer deletes nothing
        w = World(self)
        judging(w, concerns="o/api", settled=True)
        q = w.thread[0]
        carol = msg("4000", "carol-relay[bot]", f"Inquisitor: {relay.FILTER_TEXT[4]}\n\nRe: {URL}",
                    "2026-10-20T09:59:00Z", bot=True)
        mine = msg("5001", "answers[bot]", f"Inquisitor: {relay.FILTER_TEXT[4]}\n\nRe: {URL}",
                   "2026-10-20T10:00:05Z", bot=True)
        w.thread = [q, carol]
        w.after = [q, carol, mine]
        both(filter_="4")
        self.assertEqual(len(w.posts), 1)
        self.assertEqual(w.deletes, [])


if __name__ == "__main__":
    unittest.main()



class FileQuestions(unittest.TestCase):
    def test_a_questions_branch_questions_recorded_answer_is_shown_not_posted(self) -> None:
        # @scenario answer-service: A questions-branch question's recorded answer is shown, not posted
        for asked_in in (None, "https://github.com/o/infra/issues/3#issuecomment-5"):
            with self.subTest(asked_in=asked_in):
                w = World(self)
                w.visibility["o/api"] = "public"
                fid = "file:o/api:questions/2026-10-01-x-abcdef.md"
                judging(w, qid=fid, kind="file", no_thread=True, concerns="o/api", settled=True,
                        url="https://github.com/o/api/blob/questions/questions/2026-10-01-x-abcdef.md",
                        files=[{"branch": "o/api", "path": "questions/2026-10-01-x-abcdef.md", "lore": False,
                                "repository": "o/api", "asked_from": "o/api", "asked_in": asked_in}])
                w.hits = [DOC]
                both(qid=fid, filter_="1", hit=1)
                self.assertEqual(w.posts, [])
                self.assertIn("recorded", w.rec(fid))
                self.assertEqual(w.rec(fid).get("status"), "open")

    def test_a_filed_message_that_asks_nothing_is_ignored(self) -> None:
        # @scenario answer-service: A message that is clearly not a question is ignored
        # A file judged `unclear` is the contrast: it is shown.
        fid = "file:o/api:questions/2026-10-01-x-abcdef.md"
        for answer, status in (("no", "ignored"), ("unclear", "open")):
            with self.subTest(answer=answer):
                w = World(self)
                judging(w, qid=fid, kind="file", no_thread=True, concerns="o/api", settled=True)
                verdict(fid, 1, question=answer, category="none")
                if end(fid, 1)["next"] is not None:
                    end(fid, 2)
                self.assertEqual(w.rec(fid).get("status"), status)
                self.assertEqual(w.posts, [])


class Handled(unittest.TestCase):
    def test_an_automatic_reply_pushes_a_handled_file(self) -> None:
        # @scenario answer-service: An automatic reply pushes a handled file
        w = World(self)
        judging(w, concerns="o/api", settled=True,
                files=[{"branch": "o/api", "path": "questions/2026-10-01-x-abcdef.md", "lore": False,
                        "repository": "o/api", "asked_from": "o/api", "asked_in": URL}])
        both(filter_="2")
        handled = [p for _, p in w.logs if p.get("kind") == "handled"]
        self.assertEqual(handled[0]["closes"], "2026-10-01-x-abcdef.md")

    def test_a_question_with_no_place_gets_no_reply_or_record(self) -> None:
        # @scenario answer-service: A question with no place gets no automatic reply and no record
        w = World(self)
        judging(w, surface="linear", thread={"surface": "linear", "issue": "ENG-1", "message": "11"},
                channel_key="linear:ENG")
        w.hits = [DOC]
        both(filter_="1", hit=1, place="none", place_sure="no")
        self.assertEqual(w.posts, [])
        self.assertEqual(w.searched[0]["concerns"], {})


class HiddenMidTurn(unittest.TestCase):
    def test_a_team_hidden_during_a_turn_keeps_its_default_place(self) -> None:
        # No scenario: a team hidden during a judging turn still places the
        # question in its channel's `repos` when the turn ends.
        import copy
        from test_state import CONFIG
        qid = "linear:ENG-1:c1"
        cfg = copy.deepcopy(CONFIG)
        cfg["answer_service"]["linear"]["subscriptions"] = [{"id": "ENG", "repos": ["o/web"]}]
        w = World(self, cfg)
        judging(w, qid=qid, surface="linear", text="Does the release script tag first?", channel_key="linear:ENG",
                url="https://linear.app/o/issue/ENG-1#comment-c1",
                thread={"surface": "linear", "channel": "ENG", "issue": "ENG-1"})
        store = state.load()
        store.setdefault("checks", {})["linear-member:ENG"] = {
            "surface": "linear", "channel": "ENG", "name": "your membership", "ok": False,
            "fix": "whether you are a member could not be read: timeout"}
        state.save(store)
        self.assertTrue(verdict(qid, 1, question="yes", category="none", place="none", place_sure="no")["accepted"])
        end(qid, 1)
        rec = w.rec(qid)
        self.assertEqual((rec.get("place"), rec.get("place_default")), ("o/web", True))
