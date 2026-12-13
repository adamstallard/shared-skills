"""Tests for service/sources.py: the poll's positions, ETags and rate-limit
wait, merging a thread's questions, and the questions branches, with
GitHub and the branches faked."""

import copy
import datetime
import json
import re
import unittest
from collections.abc import Callable
from unittest import mock
from typing import Any, cast

import branches
import config
from service import relay as relays
from service import judge, setup, sources, state, surfaces
from test_state import CONFIG, ME, World, linear_read, msg

# Functions World replaces, as the surfaces module defines them.
REAL_GH_GET = surfaces.gh_get
REAL_LINEAR_MEMBER = surfaces.linear_member
REAL_POST = surfaces.post
REAL_READ_THREAD = surfaces.read_thread
REAL_RELAY_API = surfaces.relay_api
GH_ONLY = {**CONFIG, "answer_service": {"github": CONFIG["answer_service"]["github"]}}


class Groups(unittest.TestCase):
    def test_the_relay_reads_the_persons_roles_in_the_channels_server(self) -> None:
        # @scenario answer-service: A team or role mention reaches its members and any person whose membership cannot be read
        from unittest import mock
        World(self)
        calls: list[list[str]] = []
        answers: list[Any] = [{"ok": True, "roles": ["789"]}, None]

        def skill_json(name: str, script: str, args: list[str], stdin: str | None = None) -> tuple[Any, str]:
            calls.append([name, *args])
            return answers.pop(0), "no"
        me = sources.me(config.load(), state.load())
        with mock.patch("service.host.skill_json", skill_json):
            self.assertEqual(me.groups("discord", "111"), {"&789"})
            self.assertIsNone(me.groups("discord", "111"))
            self.assertIsNone(me.groups("discord", None))
        self.assertEqual(calls[0], ["discord-bot", "--identity", "dbot", "roles", "--channel", "111", "--user", "900"])
        self.assertEqual(len(calls), 2)

    def test_a_person_with_no_discord_user_id_holds_no_role(self) -> None:
        # @scenario answer-service: A role mention does not reach a person with no Discord user id
        from unittest import mock
        discord = {k: v for k, v in CONFIG["answer_service"]["discord"].items() if k != "user"}
        World(self, {**CONFIG, "answer_service": {**CONFIG["answer_service"], "discord": discord}})
        calls: list[list[str]] = []

        def skill_json(name: str, script: str, args: list[str], stdin: str | None = None) -> tuple[Any, str]:
            calls.append([name, *args])
            return None, "no"
        me = sources.me(config.load(), state.load())
        with mock.patch("service.host.skill_json", skill_json):
            self.assertEqual(me.groups("discord", "111"), set())
            self.assertFalse(me.named("&789", "discord", "111"))
        self.assertEqual(calls, [])

    def test_github_groups_are_the_persons_teams(self) -> None:
        from unittest import mock
        World(self)
        me = sources.me(config.load(), state.load())
        with mock.patch("github.user_teams", lambda: {"o/core"}):
            self.assertEqual(me.groups("github", None), {"o/core"})


def poll() -> dict[str, Any]:
    return cast(dict[str, Any], sources.poll({"command": "poll", "session_id": "s1"}))


def log_file(question: str, asked_in: str | None = None, repository: str = "o/api") -> str:
    lines = ["---", f'repository: "{repository}"', 'asked_from: "o/api"', 'asked: "2026-10-01"']
    if asked_in:
        lines.append(f'asked_in: "{asked_in}"')
    return "\n".join(lines + ["---", "## Question", *question.split("\n")]) + "\n"


class Positions(unittest.TestCase):
    def test_a_new_channel_is_read_from_14_days_back_and_positions_saved(self) -> None:
        # @scenario answer-service: A new channel is read from 14 days back
        # @scenario answer-service: Opening catches up
        w = World(self, GH_ONLY)
        w.lock()
        poll()
        since = (w.now - datetime.timedelta(days=14)).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.assertTrue(any(f"since={since}" in p for p, _ in w.gh_asked))
        self.assertIn("github:o/api", state.load().get("positions", {}))

    def test_each_poll_reads_every_questions_branch_and_fetches_lore(self) -> None:
        # @scenario answer-service: The questions branches are read about every minute
        # The mod polls once a minute (answer-mod/tests/opening.test.tsx); each
        # poll reads every subscribed and lore repository's questions branch
        # and fetches each lore repository into its clone.
        import subprocess
        from unittest import mock
        w = World(self, {**GH_ONLY, "lore": [{"path": "~/lore", "owners": ["o"]}]})
        (w.home / "lore").mkdir()
        w.lock()
        read: list[str] = []
        fetched: list[list[str]] = []

        def list_files(repository: str) -> list[branches.BranchFile]:
            read.append(repository)
            return []

        def run(argv: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
            fetched.append(argv)
            return subprocess.CompletedProcess(argv, 0, "", "")
        with mock.patch("config.origin_repository", return_value="o/lore"), \
                mock.patch.object(branches, "list_files", list_files), mock.patch("subprocess.run", run), \
                mock.patch.object(sources, "igor_accounts", return_value=set()):
            for _ in range(3):
                poll()
        self.assertEqual(read, ["o/api", "o/web", "o/lore"] * 3)
        self.assertEqual(fetched, [["git", "-C", str(w.home / "lore"), "fetch", "--quiet", "origin"]] * 3)

    def test_an_unchanged_list_keeps_its_etag(self) -> None:
        # @scenario answer-service: An unchanged list is read with its ETag
        w = World(self, GH_ONLY)
        w.lock()
        w.gh_answers["issues?state=all"] = surfaces.GhAnswer(200, "\"e1\"", [])
        poll()
        w.gh_answers["issues?state=all"] = surfaces.GhAnswer(304, None, None)
        w.gh_asked.clear()
        poll()
        self.assertTrue(any(etag == "\"e1\"" for p, etag in w.gh_asked if "issues?state=all" in p))
        self.assertTrue(any(v == "\"e1\"" for v in state.load().get("etags", {}).values()))

    def test_a_rate_limit_waits_for_the_reset(self) -> None:
        # @scenario answer-service: A poll refused for the rate limit waits for the reset
        w = World(self, GH_ONLY)
        w.lock()
        store = state.load()
        store["positions"] = {"github:o/api": "2026-10-19T00:00:00Z"}
        state.save(store)
        w.gh_answers["issues/comments"] = surfaces.GhAnswer(403, None, None, "2026-10-20T10:20:00Z")
        out = poll()
        self.assertEqual(out["rate_limited_until"], "2026-10-20T10:20:00Z")
        self.assertEqual([n["kind"] for n in out["notices"]], ["rate-limit"])
        self.assertEqual(state.load().get("positions", {})["github:o/api"], "2026-10-19T00:00:00Z")
        w.gh_asked.clear()
        out = poll()
        self.assertEqual(w.gh_asked, [])
        self.assertEqual(out["notices"], [])
        w.now += datetime.timedelta(minutes=21)
        poll()
        self.assertTrue(w.gh_asked)


class Merging(unittest.TestCase):
    def test_a_found_question_awaits_judgement_then_shows(self) -> None:
        # @scenario answer-service: An agent's mention is a question
        # @scenario answer-service: A message's asked time is its posting time
        # @scenario answer-service: A review request, a review-thread reply and a comment on an old issue are found
        w = World(self, GH_ONLY)
        w.lock()
        w.gh_answers["issues/comments"] = surfaces.GhAnswer(200, None, [
            {"issue_url": "https://api.github.com/repos/o/api/issues/7", "updated_at": "2026-10-20T09:00:00Z"}])
        q = msg("11", "api-bot[bot]", "Open questions:\n\n- Should retries back off?\n  @adam\n",
                "2026-10-20T09:00:00Z", bot=True)
        desc = msg("desc", "maya", "Fix retries", "2026-09-20T09:00:00Z", kind="description")
        w.items[7] = surfaces.Item("github:o/api#7", "https://github.com/o/api/issues/7", [desc, q], [], [], {},
                                   "o/api", 7)
        out = poll()
        self.assertEqual([j["message"] for j in out["judge"]], ["github:o/api#7:11#1"])
        self.assertEqual(out["questions"], [])
        rec = w.rec("github:o/api#7:11#1")
        self.assertEqual((rec.get("asked_at"), rec.get("asker")), ("2026-10-20T09:00:00Z", "agent"))

    def test_a_review_request_is_an_item_question(self) -> None:
        # @scenario answer-service: An assigned issue or a review request is a question
        w = World(self, GH_ONLY)
        w.lock()
        w.gh_answers["issues?state=all"] = surfaces.GhAnswer(200, None, [
            {"url": "https://api.github.com/repos/o/api/issues/8", "updated_at": "2026-10-20T09:00:00Z"}])
        desc = msg("desc", "maya", "Adds caching.", "2026-10-20T08:00:00Z", kind="description",
                   url="https://github.com/o/api/pull/8")
        w.items[8] = surfaces.Item("github:o/api#8", "https://github.com/o/api/pull/8", [desc], [], ["adam"],
                                   {"adam": "2026-10-20T08:30:00Z"}, "o/api", 8)
        out = poll()
        self.assertEqual([q["id"] for q in out["questions"]], ["github:o/api#8:request:2026-10-20T08:30:00Z"])
        self.assertEqual(out["questions"][0]["asked_at"], state.iso(w.now))


    def test_a_review_requested_after_the_descriptions_question_is_answered(self) -> None:
        # @scenario answer-service: A review requested after the description's question is answered is a new question
        w = World(self, GH_ONLY)
        w.lock()
        url = "https://github.com/o/api/pull/8"
        w.gh_answers["issues?state=all"] = surfaces.GhAnswer(200, None, [
            {"url": "https://api.github.com/repos/o/api/issues/8", "updated_at": "2026-10-20T09:00:00Z"}])
        desc = msg("desc", "maya", "@adam should the cache expire hourly?", "2026-10-20T08:00:00Z",
                   kind="description", url=url)
        w.items[8] = surfaces.Item("github:o/api#8", url, [desc], [], [], {}, "o/api", 8)
        poll()
        self.assertEqual(sorted(state.questions(state.load())), ["github:o/api#8:desc"])
        answer = msg("30", "answers[bot]", f"User says: yes\n\nRe: {url}", "2026-10-20T09:00:00Z", bot=True)
        w.items[8] = surfaces.Item("github:o/api#8", url, [desc, answer], [], ["adam"],
                                   {"adam": "2026-10-20T09:30:00Z"}, "o/api", 8)
        poll()
        request = "github:o/api#8:request:2026-10-20T09:30:00Z"
        qs = state.questions(state.load())
        self.assertEqual(sorted(qs), ["github:o/api#8:desc", request])
        self.assertNotEqual(qs[request].get("status"), "answered")
        approve = msg("31", "answers[bot]", f"User says: approved\n\nRe: {url}", "2026-10-20T10:00:00Z", bot=True)
        w.gh_answers["issues?state=all"] = surfaces.GhAnswer(200, None, [
            {"url": "https://api.github.com/repos/o/api/issues/8", "updated_at": "2026-10-20T10:00:00Z"}])
        w.items[8] = surfaces.Item("github:o/api#8", url, [desc, answer, approve], [], ["adam"],
                                   {"adam": "2026-10-20T09:30:00Z"}, "o/api", 8)
        poll()
        self.assertEqual(state.questions(state.load())[request].get("status"), "answered")


    def test_a_review_requested_while_the_description_asks_is_no_question_of_its_own(self) -> None:
        # No scenario: the rule *An item that asks the person something is
        # shown once*. A review requested while the description's question is
        # open is no question of its own, and stays none when that question
        # is answered after the request.
        w = World(self, GH_ONLY)
        w.lock()
        url = "https://github.com/o/api/pull/8"
        desc = msg("desc", "maya", "@adam should the cache expire hourly?", "2026-10-20T08:00:00Z",
                   kind="description", url=url)
        answer = msg("30", "answers[bot]", f"User says: yes\n\nRe: {url}", "2026-10-20T10:00:00Z", bot=True)
        request = "github:o/api#8:request:2026-10-20T09:30:00Z"
        for msgs, at in (([desc], "2026-10-20T09:31:00Z"), ([desc, answer], "2026-10-20T10:00:00Z")):
            w.gh_answers["issues?state=all"] = surfaces.GhAnswer(200, None, [
                {"url": "https://api.github.com/repos/o/api/issues/8", "updated_at": at}])
            w.items[8] = surfaces.Item("github:o/api#8", url, msgs, [], ["adam"],
                                       {"adam": "2026-10-20T09:30:00Z"}, "o/api", 8)
            poll()
            self.assertNotIn(request, state.questions(state.load()))

    def test_a_question_asked_back_before_the_request_does_not_answer_the_description(self) -> None:
        # No scenario: the rule *An item that asks the person something is
        # shown once*. A User asks: post leaves the description's question
        # waiting, so a review requested after it comes while that question is
        # open, and is no question of its own.
        w = World(self, GH_ONLY)
        w.lock()
        url = "https://github.com/o/api/pull/8"
        desc = msg("desc", "maya", "@adam\n\nOpen questions:\n1. Cache?\n2. Retry?", "2026-10-20T08:00:00Z",
                   kind="description", url=url)
        asks = msg("30", "answers[bot]", f"User asks: question 1: which cache?\n\nRe: {url}",
                   "2026-10-20T09:00:00Z", bot=True)
        reply = msg("31", "maya", "the redis one", "2026-10-20T09:40:00Z", url=url + "#issuecomment-31")
        a1 = msg("32", "answers[bot]", f"User says: question 1: yes\n\nRe: {url}", "2026-10-20T10:00:00Z", bot=True)
        a2 = msg("33", "answers[bot]", f"User says: question 2: no\n\nRe: {url}", "2026-10-20T10:01:00Z", bot=True)
        for msgs, at in (([desc, asks], "2026-10-20T09:00:00Z"), ([desc, asks, reply], "2026-10-20T09:40:00Z"),
                         ([desc, asks, reply, a1, a2], "2026-10-20T10:01:00Z")):
            w.gh_answers["issues?state=all"] = surfaces.GhAnswer(200, None, [
                {"url": "https://api.github.com/repos/o/api/issues/8", "updated_at": at}])
            w.items[8] = surfaces.Item("github:o/api#8", url, msgs, [], ["adam"],
                                       {"adam": "2026-10-20T09:30:00Z"}, "o/api", 8)
            poll()
        self.assertNotIn("github:o/api#8:request:2026-10-20T09:30:00Z", state.questions(state.load()))

    def test_a_review_requested_before_every_question_is_answered_is_no_question(self) -> None:
        # No scenario: the rule *An item that asks the person something is
        # shown once*. A request is a question of its own only when every one
        # of the description's questions was answered before it was made;
        # here one is answered after it.
        w = World(self, GH_ONLY)
        w.lock()
        url = "https://github.com/o/api/pull/8"
        desc = msg("desc", "maya", "@adam\n\nOpen questions:\n1. Cache?\n2. Retry?", "2026-10-20T08:00:00Z",
                   kind="description", url=url)
        a1 = msg("30", "answers[bot]", f"User says: question 1: yes\n\nRe: {url}", "2026-10-20T09:00:00Z", bot=True)
        a2 = msg("31", "answers[bot]", f"User says: question 2: no\n\nRe: {url}", "2026-10-20T10:00:00Z", bot=True)
        for msgs, at in (([desc, a1], "2026-10-20T09:00:00Z"), ([desc, a1, a2], "2026-10-20T10:00:00Z")):
            w.gh_answers["issues?state=all"] = surfaces.GhAnswer(200, None, [
                {"url": "https://api.github.com/repos/o/api/issues/8", "updated_at": at}])
            w.items[8] = surfaces.Item("github:o/api#8", url, msgs, [], ["adam"],
                                       {"adam": "2026-10-20T09:30:00Z"}, "o/api", 8)
            poll()
        self.assertNotIn("github:o/api#8:request:2026-10-20T09:30:00Z", state.questions(state.load()))

def budgets(core: int, graphql: int, hour: int = 10) -> tuple[int, str, str]:
    """gh's answer for `api rate_limit`, with both resets at 10:20, or 20
    minutes past another hour."""
    at = int(datetime.datetime(2026, 10, 20, hour, 20, tzinfo=datetime.timezone.utc).timestamp())
    return 0, json.dumps({"resources": {"core": {"remaining": core, "reset": at},
                                        "graphql": {"remaining": graphql, "reset": at}}}), ""


class BranchRateLimit(unittest.TestCase):
    def world(self) -> tuple[World, list[str]]:
        w = World(self, GH_ONLY)
        w.lock()
        asked: list[str] = []

        def list_files(repository: str) -> None:
            asked.append(repository)
        p = mock.patch.object(branches, "list_files", list_files)
        p.start()
        self.addCleanup(p.stop)
        return w, asked

    def test_branch_reads_wait_for_the_reset_of_either_budget(self) -> None:
        # @scenario answer-service: Questions-branch reads wait for the rate limit's reset
        for core, graphql, text in ((0, 10, "GitHub is not polled"), (10, 0, "the questions branches are not read")):
            with self.subTest(core=core):
                w, asked = self.world()
                w.gh["api rate_limit"] = budgets(core, graphql)
                notices = poll()["notices"]
                self.assertEqual([(n["kind"], text in n["text"], "2026-10-20T10:20:00Z" in n["text"])
                                  for n in notices], [("rate-limit", True, True)])
                self.assertEqual(len(asked), 1)
                self.assertEqual(poll()["notices"], [])
                self.assertEqual(len(asked), 1)
                # At the reset the branches are read again, and a limit used
                # up later is told again.
                w.now = datetime.datetime(2026, 10, 20, 10, 20, tzinfo=datetime.timezone.utc)
                w.gh["api rate_limit"] = budgets(10, 10)
                self.assertIsNone(poll()["rate_limited_until"])
                self.assertGreater(len(asked), 1)
                w.gh["api rate_limit"] = budgets(core, graphql, hour=11)
                self.assertEqual([n["kind"] for n in poll()["notices"]], ["rate-limit"])

    def test_a_spent_graphql_budget_stops_no_rest_poll(self) -> None:
        # @scenario answer-service: Questions-branch reads wait for the rate limit's reset
        w, _ = self.world()
        w.gh["api rate_limit"] = budgets(10, 0)
        self.assertIsNone(poll()["rate_limited_until"])
        w.gh_asked.clear()
        poll()
        self.assertTrue(w.gh_asked)

    def test_a_branch_that_fails_within_the_limit_is_told_as_before(self) -> None:
        w, asked = self.world()
        for answer in (budgets(10, 10), (1, "", "no")):
            w.gh["api rate_limit"] = answer
            asked.clear()
            self.assertTrue(all(n["kind"] == "check-failed" for n in poll()["notices"]))
            self.assertGreater(len(asked), 1)

    def test_owed_files_wait_too(self) -> None:
        # @scenario answer-service: Owed files wait for the rate limit's reset
        w, _ = self.world()
        w.log_code = 1
        store = state.load()
        store["owed"] = [{"id": "o1", "kind": "answer", "question": "q", "input": {}, "flags": [], "wait_url": False}]
        state.save(store)
        w.gh["api rate_limit"] = budgets(10, 0)
        poll()
        self.assertEqual((w.logs, [o["id"] for o in state.load().get("owed", [])]), ([], ["o1"]))
        w.gh["api rate_limit"] = budgets(10, 10)
        w.now += datetime.timedelta(minutes=21)
        poll()
        self.assertEqual(len(w.logs), 1)

    def test_an_owner_whose_repositories_cannot_be_listed_is_told(self) -> None:
        cfg = json.loads(json.dumps(GH_ONLY))
        cfg["answer_service"]["github"]["subscriptions"] = ["o", "p"]
        for graphql, kinds in ((0, ["rate-limit"]), (10, ["check-failed", "check-failed"])):
            w = World(self, cfg)
            w.lock()
            w.gh["api rate_limit"] = budgets(10, graphql)
            # Two owners, so two lists fail in one poll.
            told = poll()["notices"]
            self.assertEqual([n["kind"] for n in told], kinds)
            self.assertIn("2026-10-20T10:20:00Z" if graphql == 0 else "of o ", told[0]["text"])
            self.assertEqual([n["kind"] for n in poll()["notices"]], kinds if graphql else [])
        w.gh["repo list"] = (0, "o/api\n", "")
        self.assertEqual(poll()["notices"], [])

    def test_a_missing_login_is_told_during_a_wait(self) -> None:
        w, _ = self.world()
        store = state.load()
        store["rate_limited_until"] = "2026-10-20T10:20:00Z"
        state.save(store)
        w.login = None
        w.gh["api rate_limit"] = budgets(10, 10)
        self.assertEqual([n["kind"] for n in poll()["notices"]], ["login"])

    def test_the_persons_graphql_budget_stops_no_read_made_with_a_token(self) -> None:
        w, _ = self.world()
        w.login = None
        w.gh["api rate_limit"] = budgets(0, 0)
        poll()
        self.assertIsNone(state.load().get("graphql_limited_until"))
        w.gh["api rate_limit"] = budgets(10, 0)
        w.now += datetime.timedelta(minutes=21)
        self.assertEqual([n["kind"] for n in poll()["notices"]], ["login"])

    def test_setup_tells_a_spent_limit_as_the_reason(self) -> None:
        # @scenario answer-service: A spent rate limit is not told as a missing login
        w, _ = self.world()
        w.login = None
        for core, text in ((0, "2026-10-20T10:20:00Z"), (10, "log gh in")):
            w.gh["api rate_limit"] = budgets(core, 10)
            self.assertIn(text, setup.run_checks(config.load(), state.load())[0].get("fix", ""))

    def test_a_login_gh_cannot_tell_for_the_rate_limit_is_told_as_that(self) -> None:
        # @scenario answer-service: A spent rate limit is not told as a missing login
        w, _ = self.world()
        w.login = None
        w.gh["api rate_limit"] = budgets(0, 10)
        out = poll()
        self.assertEqual([n["kind"] for n in out["notices"]], ["rate-limit"])
        self.assertEqual(out["rate_limited_until"], "2026-10-20T10:20:00Z")
        self.assertEqual(poll()["notices"], [])
        # A limit used up again before the next poll is told again.
        w.gh["api rate_limit"] = budgets(0, 10, hour=11)
        w.now += datetime.timedelta(minutes=21)
        self.assertEqual([n["kind"] for n in poll()["notices"]], ["rate-limit"])
        w.gh["api rate_limit"] = budgets(10, 10)
        w.now += datetime.timedelta(hours=1)
        self.assertEqual([n["kind"] for n in poll()["notices"]], ["login"])


class OwnerBranches(unittest.TestCase):
    def poll_owner(self, w: World, found: list[str] | None, subscriptions: list[Any]) -> tuple[list[str], list[str], Any]:
        """The owners whose branches a poll asks for, the branches it reads,
        and the poll's response."""
        cfg = json.loads(json.dumps(GH_ONLY))
        cfg["answer_service"]["github"]["subscriptions"] = subscriptions
        w.config(cfg)
        w.gh["repo list"] = (0, "", "")
        owners: list[str] = []
        read: list[str] = []

        def with_branch(owner: str) -> list[str] | None:
            owners.append(owner)
            return found

        def list_files(repository: str) -> list[branches.BranchFile]:
            read.append(repository)
            return w.branch_files.get(repository) or []
        with mock.patch.object(branches, "with_branch", with_branch), \
                mock.patch.object(branches, "list_files", list_files):
            return owners, read, poll()

    def test_a_subscribed_owners_branches_are_read(self) -> None:
        # @scenario answer-service: A subscribed owner's questions branches are read
        w = World(self, GH_ONLY)
        w.lock()
        owners, read, _ = self.poll_owner(w, ["O/api", "o/web", "O/lib"], ["o", "o/api", "O/Lib"])
        self.assertEqual(owners, ["o"])
        # A repository subscribed by name too is read once.
        self.assertEqual([r for r in read if r.lower().startswith("o/")], ["o/api", "O/Lib", "o/web"])

    def test_a_failed_list_of_an_owners_branches_is_told(self) -> None:
        # @scenario answer-service: A subscribed owner's questions branches are read
        w = World(self, GH_ONLY)
        w.lock()
        _, read, out = self.poll_owner(w, None, ["p", "o/api"])
        self.assertIn("o/api", read)
        self.assertEqual([n["text"] for n in out["notices"]],
                         ["the questions branches of p's repositories could not be listed"])

    def test_listing_an_owners_branches_waits_for_the_rate_limit(self) -> None:
        # @scenario answer-service: Questions-branch reads wait for the rate limit's reset
        w = World(self, GH_ONLY)
        w.lock()
        w.gh["api rate_limit"] = budgets(10, 0)
        owners, read, out = self.poll_owner(w, None, ["p", "q", "o/api"])
        self.assertEqual(([n["kind"] for n in out["notices"]], owners, read), (["rate-limit"], ["p"], []))


class QuestionsBranches(unittest.TestCase):
    def test_a_tagging_log_file_is_a_question_of_its_own(self) -> None:
        # @scenario answer-service: A questions-branch file that tags the person is a question
        # @scenario answer-service: A log file with no asked_in is shown on its own
        # @scenario answer-service: A review request, assignment or file is asked when first found
        w = World(self, GH_ONLY)
        w.lock()
        path = "questions/2026-10-01-should-retries-back-off-abcdef.md"
        w.branch_files["o/api"] = [branches.BranchFile(path, log_file("Should retries back off?\n@adam"), "c1")]
        out = poll()
        fid = f"file:o/api:{path}"
        self.assertEqual([j["message"] for j in out["judge"]], [fid])
        rec = w.rec(fid)
        self.assertTrue(rec.get("no_thread"))
        self.assertEqual(rec.get("asked_at"), state.iso(w.now))

    def test_a_log_file_tagging_a_team_is_a_question_for_its_members(self) -> None:
        # @scenario inquisitor: A team or role tag line tags its members
        from unittest import mock
        path = "questions/2026-10-01-should-retries-back-off-abcdef.md"
        for teams, shown in (({"o/devs"}, True), ({"o/core"}, False), (None, True)):
            w = World(self, GH_ONLY)
            w.lock()
            w.branch_files["o/api"] = [branches.BranchFile(path, log_file("Should retries back off?\n@o/devs"), "c1")]
            with mock.patch("github.user_teams", lambda teams=teams: teams):
                out = poll()
            self.assertEqual([j["message"] for j in out["judge"]], [f"file:o/api:{path}"] if shown else [])

    def test_a_log_file_tagging_a_linear_profile_is_no_question_for_a_login(self) -> None:
        # A Linear profile's tag names no GitHub login, even the person's own.
        w = World(self, GH_ONLY)
        w.lock()
        path = "questions/2026-10-01-should-retries-back-off-abcdef.md"
        w.branch_files["o/api"] = [branches.BranchFile(
            path, log_file("Should retries back off?\nhttps://linear.app/o/profiles/adam"), "c1")]
        self.assertEqual(poll()["judge"], [])

    def test_a_file_follows_the_message_it_links(self) -> None:
        # @scenario answer-service: A questions-branch file follows the message it links
        # @scenario answer-service: Each item's file follows only its own item
        w = World(self, GH_ONLY)
        w.lock()
        url = "https://github.com/o/api/issues/7#issuecomment-11"
        # The post's first item: an item is matched to a file by its hash.
        w.question("github:o/api#7:11", item=1)
        from qtext import Question, question_hash, question_text
        digest = question_hash(question_text(Question(kind="post", question="Should retries back off?\n@adam")))
        store = state.load()
        state.questions(store)["github:o/api#7:11"]["hashes"] = [digest]
        state.save(store)
        path = "questions/2026-10-01-should-retries-back-off-abcdef.md"
        other = "questions/2026-10-01-other-bcdef0.md"
        w.branch_files["o/api"] = [
            branches.BranchFile(path, log_file("Should retries back off?\n@adam", url), "c1"),
            branches.BranchFile(other, log_file("Should we cache?\n@adam", url), "c1")]
        poll()
        self.assertEqual([f["path"] for f in w.rec("github:o/api#7:11").get("files", [])], [path])
        self.assertNotIn(f"file:o/api:{path}", state.questions(state.load()))
        # A later poll attaches the file once only.
        poll()
        self.assertEqual([f["path"] for f in w.rec("github:o/api#7:11").get("files", [])], [path])

    def test_an_answer_records_the_question_the_person_saw(self) -> None:
        # @scenario answer-service: An answer records the question the person saw
        from test_relay import logged, post, preview
        w = World(self, GH_ONLY)
        w.lock()
        url = "https://github.com/o/api/issues/7#issuecomment-11"
        w.question("github:o/api#7:11", agent=False, asker="person", text="@adam Should retries back off?")
        w.thread = [msg("11", "maya", "@adam Should retries back off?", "2026-10-20T09:00:00Z")]
        path = "questions/2026-10-01-should-we-retry-abcdef.md"
        w.branch_files["o/api"] = [branches.BranchFile(path, log_file("Should we retry at all?\n@adam", url), "c1")]
        poll()
        self.assertEqual([f["path"] for f in w.rec("github:o/api#7:11").get("files", [])], [path])
        post(preview(qid="github:o/api#7:11", text="Yes"))
        payload = logged(w, "answer")[0][1]
        self.assertEqual(payload["question"], "@adam Should retries back off?")
        self.assertEqual(payload["answer"]["answers"], ["2026-10-01-should-we-retry-abcdef.md"])

    def test_declining_or_ignoring_the_linked_message_settles_the_file(self) -> None:
        # @scenario answer-service: Declining or ignoring the linked message settles the file
        for status in ("closed", "ignored"):
            with self.subTest(status=status):
                w = World(self, GH_ONLY)
                w.lock()
                url = "https://github.com/o/api/issues/7#issuecomment-11"
                w.question("github:o/api#7:11", agent=False, asker="person", status=status)
                path = "questions/2026-10-01-should-retries-back-off-abcdef.md"
                w.branch_files["o/api"] = [branches.BranchFile(path, log_file("Should retries back off?\n@adam", url),
                                                               "c1")]
                out = poll()
                self.assertNotIn(f"file:o/api:{path}", state.questions(state.load()))
                self.assertEqual(out["judge"], [])

    def test_a_log_file_linking_a_message_not_read_here_is_shown_on_its_own(self) -> None:
        # @scenario answer-service: A log file linking a message this machine has not read is shown on its own
        # The message is in an unsubscribed repository, a channel this
        # machine has off, or older than its first poll: no poll read it.
        for asked_in in ("https://github.com/o/infra/issues/3#issuecomment-5", "https://discord.com/channels/1/999/40",
                         "https://linear.app/o/issue/OPS-1#comment-0a1b2c3d"):
            with self.subTest(asked_in=asked_in):
                w = World(self, GH_ONLY)
                w.lock()
                path = "questions/2026-10-01-should-retries-back-off-abcdef.md"
                w.branch_files["o/api"] = [branches.BranchFile(
                    path, log_file("Should retries back off?\n@adam", asked_in), "c1")]
                out = poll()
                fid = f"file:o/api:{path}"
                self.assertEqual([j["message"] for j in out["judge"]], [fid])
                self.assertTrue(w.rec(fid).get("no_thread"))

    def test_an_answer_to_a_closed_files_thread_copy_still_logs(self) -> None:
        # @scenario answer-service: An answer to a closed file's thread copy still logs
        from test_relay import logged, post, preview
        w = World(self, GH_ONLY)
        w.lock()
        url = "https://github.com/o/api/issues/7#issuecomment-11"
        path = "questions/2026-10-01-should-retries-back-off-abcdef.md"
        ref = {"branch": "o/api", "path": path, "lore": False, "repository": "o/api", "asked_from": "o/api",
               "asked_in": url}
        w.question("github:o/api#7:11", agent=False, asker="person", text="@adam Should retries back off?",
                   files=[ref])
        w.thread = [msg("11", "maya", "@adam Should retries back off?", "2026-10-20T09:00:00Z")]
        handled = "questions/2026-10-03-handled-cdef01.md"
        w.branch_files["o/api"] = [
            branches.BranchFile(path, log_file("Should retries back off?\n@adam", url), "c1"),
            branches.BranchFile(handled, f'---\nhandled: "2026-10-03"\ncloses: "{path.rsplit("/", 1)[1]}"\n---\n',
                                "c3")]
        poll()
        self.assertEqual(w.rec("github:o/api#7:11").get("status"), "open")
        self.assertEqual(post(preview(qid="github:o/api#7:11", text="Yes"))["status"], "posted")
        self.assertEqual(logged(w, "answer")[0][1]["answer"].get("answers"), [path.rsplit("/", 1)[1]])

    def test_a_handled_file_closes_only_the_file_it_names(self) -> None:
        # @scenario answer-service: A handled file closes only the file it names
        w = World(self, GH_ONLY)
        w.lock()
        a = "questions/2026-10-01-should-retries-back-off-abcdef.md"
        b = "questions/2026-10-02-should-retries-back-off-bcdef0.md"
        handled = "questions/2026-10-03-handled-cdef01.md"
        w.branch_files["o/api"] = [
            branches.BranchFile(a, log_file("Should retries back off?\n@adam"), "c1"),
            branches.BranchFile(b, log_file("Should retries back off?\n@adam"), "c2"),
            branches.BranchFile(handled, f'---\nhandled: "2026-10-03"\ncloses: "{a.rsplit("/", 1)[1]}"\n---\n', "c3")]
        poll()
        qs = state.questions(state.load())
        self.assertNotIn(f"file:o/api:{a}", qs)
        self.assertIn(f"file:o/api:{b}", qs)


class Concerns(unittest.TestCase):
    def test_concerns_lines_settle_only_inside_the_closed_set(self) -> None:
        # @scenario answer-service: A collective's line names its lore repository
        # A collective is the owners a configured lore repository serves.
        # @scenario answer-service: A line naming a place outside the closed set settles nothing
        import config
        from unittest import mock
        w = World(self, {**CONFIG, "lore": [{"path": "/x/team-lore", "owners": ["o"]}]})
        w.write.update({"o/team-lore": True, "o/web": True, "o/secret": True})
        with mock.patch.object(config, "origin_repository", team_lore):
            cfg = config.load()
            self.assertEqual(sources.settle_concerns(("Concerns: lore o/team-lore",), cfg, "adam"), ("o/team-lore", True))
            self.assertEqual(sources.settle_concerns(("Concerns: o/web",), cfg, "adam"), ("o/web", False))
            for lines in (("Concerns: o/secret",), ("Concerns: lore o/other",), ("Concerns: o/web", "Concerns: o/api")):
                self.assertIsNone(sources.settle_concerns(lines, cfg, "adam"))
            w.write["o/web"] = None
            self.assertIsNone(sources.settle_concerns(("Concerns: o/web",), cfg, "adam"))

    def test_a_review_comments_thread_is_its_review_thread(self) -> None:
        # @scenario answer-service: A review comment's thread is its review thread
        m = msg("21", "maya", "@adam why?", kind="review-comment", reply_to="20")
        item = surfaces.Item("github:o/api#7", "https://github.com/o/api/pull/7", [m], repository="o/api", number=7)
        self.assertEqual(sources._thread_of(m, item, "github:o/api").get("review_root"), 20)  # pyright: ignore[reportPrivateUsage]


def team_lore(clone: Any) -> str | None:
    return "o/team-lore"



class Credentials(unittest.TestCase):
    """Who each read and post runs as, with the surfaces' own code run and
    only the commands under it faked."""

    def test_reading_uses_the_persons_gh_login_and_posting_the_relay(self) -> None:
        # @scenario answer-service: Reading uses the person's gh login and posting the relay
        from unittest import mock
        from service import host
        gh: list[tuple[list[str], Any]] = []
        skills: list[list[str]] = []

        def run_gh(args: list[str], env: dict[str, str] | None = None) -> tuple[int, str, str]:
            gh.append((args, env))
            return 0, "HTTP/2.0 200 OK\n\n[]", ""

        def skill(name: str, script: str, args: list[str], stdin: str | None = None) -> host.Done:
            skills.append([name, *args])
            return host.Done(0, '{"id": 5, "html_url": "u", "created_at": "t"}', "")
        World(self, GH_ONLY)
        with mock.patch("github.run_gh", run_gh), mock.patch("service.host.skill", skill), \
                mock.patch("service.surfaces.relay_api", REAL_RELAY_API):
            REAL_GH_GET("repos/o/api/issues?state=all")
            REAL_POST("answers", {"surface": "github", "repository": "o/api", "number": 7, "message": "11"},
                         "User says: yes")
        self.assertEqual(gh, [(["api", "-i", "repos/o/api/issues?state=all"], None)])
        self.assertEqual(skills[0][:4], ["github-app", "--identity", "answers", "api"])

    def test_discord_is_read_by_its_relay(self) -> None:
        # @scenario answer-service: Discord is read by its relay
        from unittest import mock
        asked: list[list[str]] = []

        def skill_json(name: str, script: str, args: list[str], stdin: str | None = None) -> tuple[Any, str]:
            asked.append([name, *args])
            return {"ok": True, "messages": [], "messageId": "1", "url": "u"}, ""
        World(self)
        with mock.patch("service.host.skill_json", skill_json):
            surfaces.discord_read("dbot", "111")
            REAL_POST("dbot", {"surface": "discord", "channel": "111", "message": "12"}, "User says: yes")
        self.assertEqual([a[:4] for a in asked], [["discord-bot", "--identity", "dbot", "read"],
                                                  ["discord-bot", "--identity", "dbot", "post"]])

    def test_a_discord_page_holds_where_the_one_before_it_starts(self) -> None:
        # @scenario answer-service: A Discord page with unreadable items is not the last
        asked: list[list[str]] = []
        m = {"messageId": "250", "timestamp": "2026-10-20T10:00:00+00:00", "author": "sam", "authorId": "501",
             "bot": False, "content": "ok"}
        answers: list[Any] = [{"messages": [m], "nextBefore": "200", "newest": "299"}, {"messages": []}, None]

        def skill_json(name: str, script: str, args: list[str], stdin: str | None = None) -> tuple[Any, str]:
            asked.append(args)
            return answers.pop(0), "Unknown Channel"
        with mock.patch("service.host.skill_json", skill_json):
            latest = cast(surfaces.Page, surfaces.discord_read("dbot", "111"))
            before = cast(surfaces.Page, surfaces.discord_page("dbot", "111", "55", "200"))
            self.assertEqual(surfaces.discord_read("dbot", "111", "55"), "Unknown Channel")
        self.assertEqual([x["id"] for x in latest], ["250"])
        self.assertEqual((surfaces.older(latest), surfaces.older(before)), ("200", None))
        self.assertEqual((latest.newest, before.newest), ("299", None))
        self.assertEqual(asked[1], ["--identity", "dbot", "read", "--limit", "100", "--before", "200", "--thread", "55"])

    def test_a_channels_active_threads_are_listed_as_the_relay(self) -> None:
        asked: list[list[str]] = []
        answers: list[Any] = [{"channel": "#agents", "threads": [{"threadId": "55", "threadName": "a"}]}, None]

        def skill_json(name: str, script: str, args: list[str], stdin: str | None = None) -> tuple[Any, str]:
            asked.append([name, *args])
            return answers.pop(0), "Missing Access"
        with mock.patch("service.host.skill_json", skill_json):
            self.assertEqual(surfaces.discord_threads("dbot", "111"), ["55"])
            self.assertEqual(surfaces.discord_threads("dbot", "111"), "Missing Access")
        self.assertEqual(asked[0], ["discord-bot", "--identity", "dbot", "threads", "--channel", "111"])

    def test_linear_is_polled_as_the_relay(self) -> None:
        # @scenario answer-service: Linear is read by its relay through query
        from unittest import mock
        w = World(self)
        w.lock()
        relays: list[str | None] = []

        def linear(query: str, variables: dict[str, Any], relay: str | None) -> tuple[dict[str, Any] | None, str]:
            relays.append(relay)
            return {"issues": {"nodes": []}}, ""
        with mock.patch("service.host.linear", linear):
            poll()
        self.assertEqual(relays, ["lbot", "lbot"])  # the list of issues, then of comments


CONNECTIONS = {"issues", "comments", "teams", "members"}


def complexity(query: str, variables: dict[str, Any]) -> float:
    """A Linear query's points by Linear's published formula, whose page
    size is 50 when a connection names none. This function also counts
    each `nodes` as an object, so its result can only be too high."""
    tokens = re.findall(r"[A-Za-z]+|\(|\)|[{}]|\d+|\S", query[query.index("{"):])

    def fields(i: int) -> tuple[float, int]:
        # tokens[i] follows a "{"; returns the points up to its "}".
        total = 0.0
        while tokens[i] != "}":
            i, size = i + 1, 50 if tokens[i] in CONNECTIONS else 1
            if tokens[i] == "(":
                depth = 0
                while True:
                    depth += (tokens[i] == "(") - (tokens[i] == ")")
                    if tokens[i] == "first":
                        size = int(tokens[i + 2]) if tokens[i + 2] != "$" else variables[tokens[i + 3]]
                    i += 1
                    if depth == 0:
                        break
            if tokens[i] == "{":
                inner, i = fields(i + 1)
                total += (1 + inner) * size
            else:
                total += 0.1
        return total, i + 1
    return fields(1)[0]


Hook = Callable[[str, dict[str, Any]], bool]


def never(query: str, variables: dict[str, Any]) -> bool:
    return False


class PagedLinear:
    """Linear's lists and issues as its API documents them: a list ordered by
    update time gives the newest first, a page at a time, and a cursor is the
    id of a page's last node."""

    def __init__(self, issues: int, comments: int, page: int = 2) -> None:
        self.page = page
        self.issues: list[dict[str, Any]] = [
            {"id": f"i{n}", "identifier": f"ENG-{n}", "url": f"https://linear.app/o/issue/ENG-{n}", "description": "",
             "createdAt": "2026-10-01T08:00:00Z", "creator": None, "assignee": None, "team": "ENG",
             "updatedAt": f"2026-10-20T09:{n:02}:00Z"} for n in reversed(range(issues))]
        # Each comment by its id, such as c3-0, whose issue is i3.
        self.written: dict[str, str] = {f"c{n}-{c}": f"2026-10-20T09:{n:02}:00Z"
                                        for n in range(issues) for c in range(comments)}
        self.hidden: set[str] = set()
        self.queries: list[tuple[str, dict[str, Any]]] = []
        self.fail: Hook = never
        self.before: Hook = never
        self.why = "Linear answered 429: Rate limit exceeded"

    def comment(self, cid: str) -> dict[str, Any]:
        n = cid[1:].split("-")[0]
        return {"id": cid, "body": f"@adam What about {cid}?", "createdAt": "2026-10-20T09:00:00Z",
                "url": f"https://linear.app/o/issue/ENG-{n}#comment-{cid}", "user": {"id": "u-m", "name": "maya"},
                "botActor": None, "parent": None, "updatedAt": self.written[cid],
                "issue": {"id": f"i{n}", "identifier": f"ENG-{n}"}, "documentContent": None,
                "bodyData": {"type": "doc", "content": [{"type": "user_mention", "attrs": {"id": "lin-adam"}}]}}

    def paged(self, nodes: list[dict[str, Any]], after: str | None) -> dict[str, Any]:
        start = [n["id"] for n in nodes].index(after) + 1 if after else 0
        got = nodes[start:start + self.page]
        more = start + self.page < len(nodes)
        return {"nodes": got, "pageInfo": {"hasNextPage": more, "endCursor": got[-1]["id"] if got else None}}

    def listed(self, nodes: list[dict[str, Any]], variables: dict[str, Any]) -> dict[str, Any]:
        found = [n for n in nodes if sources.stamp(n["updatedAt"]) >= sources.stamp(variables["since"])]
        return self.paged(sorted(found, key=lambda n: n["updatedAt"], reverse=True), variables.get("after"))

    def shown(self) -> list[dict[str, Any]]:
        return [self.comment(c) for c in self.written if c not in self.hidden]

    def in_team(self, team: str) -> list[dict[str, Any]]:
        issues = {i["id"] for i in self.issues if i["team"] == team}
        return [c for c in self.shown() if c["issue"] is None or c["issue"]["id"] in issues]

    def comments(self, issue: dict[str, Any], after: str | None) -> dict[str, Any]:
        return self.paged([c for c in self.shown() if c["issue"]["id"] == issue["id"]], after)

    def __call__(self, query: str, variables: dict[str, Any], relay: str | None) -> tuple[dict[str, Any] | None, str]:
        self.queries.append((query, variables))
        self.before(query, variables)
        if self.fail(query, variables):
            return None, self.why
        if "members(" in query:
            return {"teams": {"nodes": [{"members": {"nodes": [{"id": variables["user"]}]}}]}}, ""
        if "viewer" in query:
            return {"viewer": {"id": "lin-relay"}}, ""
        if "issue(id" in query:
            issue = next(i for i in self.issues if variables["id"] in (i["id"], i["identifier"]))
            return {"issue": {"team": {"key": issue["team"]},
                              "comments": self.comments(issue, variables.get("after"))}}, ""
        if "$ids" in query:
            found = [i for i in self.issues if i["id"] in variables["ids"]
                     and ("team: {key" not in query or i["team"] == variables["team"])]
            return {"issues": {"nodes": [{**i, "comments": self.comments(i, None)} for i in found]}}, ""
        if " comments(" in query:
            return {"comments": self.listed(self.in_team(variables["team"]), variables)}, ""
        return {"issues": self.listed([i for i in self.issues if i["team"] == variables["team"]], variables)}, ""


class LinearPages(unittest.TestCase):
    def poll(self, linear: PagedLinear) -> dict[str, Any]:
        from unittest import mock
        with mock.patch("service.host.linear", linear):
            return poll()

    def ids(self) -> set[str]:
        return {q for q in state.questions(state.load()) if q.startswith("linear:")}

    def start(self) -> None:
        w = World(self)
        w.lock()
        store = state.load()
        positions = store.setdefault("positions", {})
        positions["linear:ENG"] = positions["linear:ENG:comments"] = "2026-10-20T09:00:00Z"
        state.save(store)

    def read(self, linear: PagedLinear) -> set[str]:
        """The issues a poll tries to read whole."""
        linear.queries.clear()
        self.poll(linear)
        return {i for _, v in linear.queries for i in v.get("ids", [])}

    def test_every_page_of_issues_and_comments_is_read(self) -> None:
        # @scenario answer-service: A question past the first page is shown
        self.start()
        self.poll(PagedLinear(issues=5, comments=5))
        self.assertEqual(len(self.ids()), 25)
        self.assertEqual(state.load().get("positions", {})["linear:ENG"], "2026-10-20T09:04:00Z")

    def test_a_failed_page_moves_nothing_and_is_read_again(self) -> None:
        # @scenario answer-service: A Linear page that fails is read again at the next poll
        failures: list[tuple[str, Hook]] = [
            ("first issue page", lambda q, v: "issues(" in q and "since" in v),
            ("later issue page", lambda q, v: "issues(" in q and v.get("after") == "i3"),
            ("first comment page", lambda q, v: " comments(" in q and "since" in v),
            ("later comment page", lambda q, v: "since" in v and v.get("after") == "c4-1"),
            ("the issues", lambda q, v: "$ids" in q),
            ("an issue's later comments", lambda q, v: "issue(id" in q and v.get("after") == "c0-3")]
        for name, fail in failures:
            with self.subTest(name):
                self.start()
                linear = PagedLinear(issues=5, comments=5)
                linear.fail = fail
                out = self.poll(linear)
                store = state.load()
                self.assertEqual(store.get("positions", {})["linear:ENG"], "2026-10-20T09:00:00Z")
                self.assertEqual(store.get("positions", {})["linear:ENG:comments"], "2026-10-20T09:00:00Z")
                self.assertNotIn("linear:ENG", store.get("last_poll", {}))
                self.assertEqual(store.get("stuck", {}), {})
                self.assertEqual(self.ids(), set())
                self.assertEqual([n["text"] for n in out["notices"] if "Linear" in n["text"]],
                                 ["Linear team ENG could not be read: Linear answered 429: Rate limit exceeded"])
                linear.fail = never
                self.poll(linear)
                self.assertEqual(len(self.ids()), 25)

    def test_a_change_made_while_pages_are_read_is_found_by_the_next_poll(self) -> None:
        # @scenario answer-service: A change made while Linear's pages are read is not lost
        self.start()
        linear = PagedLinear(issues=5, comments=1)

        def change(query: str, variables: dict[str, Any]) -> bool:
            # Before the second page of the issue list: a comment on an issue of
            # the first page, already listed, then a change to an issue of the last page.
            if variables.get("after") == "i3" and "since" in variables:
                linear.written["c4-9"] = "2026-10-20T09:30:00Z"
                linear.issues[0]["updatedAt"] = "2026-10-20T09:30:00Z"
                linear.issues[-1]["updatedAt"] = "2026-10-20T09:31:00Z"
                linear.hidden.add("c4-9")
                linear.before = never
            return True
        linear.before = change
        self.poll(linear)
        self.assertEqual(len(self.ids()), 5)
        linear.hidden.clear()
        self.poll(linear)
        self.assertEqual(len(self.ids()), 6)

    def test_a_comment_that_leaves_its_issues_time_alone_is_found(self) -> None:
        # @scenario answer-service: A comment that leaves its issue's update time alone is found
        self.start()
        linear = PagedLinear(issues=3, comments=1)
        self.poll(linear)
        linear.written["c0-9"] = "2026-10-20T09:40:00Z"
        self.assertEqual(self.read(linear), {"i0"})
        self.assertIn("linear:ENG-0:c0-9", self.ids())
        linear.written["c1-0"] = "2026-10-20T09:41:00Z"  # edited
        self.assertEqual(self.read(linear), {"i1"})

    def test_a_comment_on_a_description_is_found(self) -> None:
        self.start()
        linear = PagedLinear(issues=2, comments=0)
        self.poll(linear)
        linear.written["c0-9"] = "2026-10-20T09:40:00Z"
        real = linear.comment

        def inline(cid: str) -> dict[str, Any]:
            c = real(cid)
            return {**c, "documentContent": {"issue": c["issue"]}, "issue": None}

        def listing(query: str, variables: dict[str, Any]) -> bool:
            linear.comment = inline if " comments(" in query and "since" in variables else real
            return True
        linear.before = listing
        self.assertEqual(self.read(linear), {"i0"})

    def test_a_comment_shown_late_is_found(self) -> None:
        # @scenario answer-service: A comment Linear shows late is found
        self.start()
        linear = PagedLinear(issues=2, comments=1)
        linear.written["c1-0"] = "2026-10-20T09:10:02Z"
        linear.written["c0-9"] = "2026-10-20T09:10:00Z"
        linear.hidden.add("c0-9")
        self.poll(linear)
        self.assertNotIn("linear:ENG-0:c0-9", self.ids())
        linear.hidden.clear()
        self.poll(linear)
        self.assertIn("linear:ENG-0:c0-9", self.ids())

    def test_an_unchanged_issue_is_not_read_again(self) -> None:
        # @scenario answer-service: An unchanged Linear issue is not read again
        self.start()
        linear = PagedLinear(issues=2, comments=1)
        linear.issues[0]["updatedAt"] = linear.issues[1]["updatedAt"]  # changed in one bulk edit
        self.assertEqual(self.read(linear), {"i0", "i1"})
        self.assertEqual(self.read(linear), set())
        linear.issues[0].update(assignee={"id": "lin-adam"}, updatedAt="2026-10-20T09:05:00Z")
        self.assertEqual(self.read(linear), {"i1"})
        self.assertIn("linear:ENG-1:request:first", self.ids())

    def test_an_issue_that_cannot_be_read_does_not_block_its_team(self) -> None:
        # @scenario answer-service: A Linear issue that cannot be read does not block its team
        failures: list[tuple[str, Hook]] = [
            ("the issue", lambda q, v: "i1" in v.get("ids", [])),
            ("its later comments", lambda q, v: v.get("id") == "i1" and v.get("after") is not None)]
        for name, fail in failures:
            with self.subTest(name):
                w = World(self)
                w.lock()
                linear = PagedLinear(issues=3, comments=3)
                linear.fail, linear.why = fail, "Linear answered 500: no"
                told: list[list[str]] = []
                for _ in range(4):
                    out = self.poll(linear)
                    told.append([n["text"] for n in out["notices"] if "Linear" in n["text"]])
                    self.assertEqual(len(self.ids()), 6)
                once = "Linear issue ENG-1 could not be read: Linear answered 500: no"
                self.assertEqual(told, [[once], [once],
                                        [f"{once} on 3 polls in a row: it is skipped and tried again every hour"], []])
                store = state.load()
                self.assertEqual(store.get("positions", {})["linear:ENG"], "2026-10-20T09:02:00Z")
                self.assertIn("linear:ENG", store.get("last_poll", {}))
                self.assertEqual(self.read(linear), set())
                w.now += datetime.timedelta(minutes=61)
                self.assertIn("i1", self.read(linear))
                self.assertEqual(len(self.ids()), 6)
                linear.fail = never
                w.now += datetime.timedelta(minutes=61)
                self.read(linear)
                self.assertEqual(len(self.ids()), 9)
                self.assertEqual(state.load().get("stuck", {}), {})

    def test_a_failing_issue_is_not_counted_while_linear_itself_fails(self) -> None:
        # @scenario answer-service: No issue is blamed when Linear itself fails
        self.start()
        linear = PagedLinear(issues=2, comments=1)
        linear.why = "cannot reach Linear: timed out"

        def down(query: str, variables: dict[str, Any]) -> bool:
            return "$ids" in query or "viewer" in query
        linear.fail = down
        out = self.poll(linear)
        self.assertEqual([n["text"] for n in out["notices"] if "Linear" in n["text"]],
                         ["Linear team ENG could not be read: cannot reach Linear: timed out"])
        self.assertEqual((state.load().get("stuck", {}), self.ids()), ({}, set()))

    def test_a_stuck_issue_that_is_gone_is_forgotten(self) -> None:
        # @scenario answer-service: A deleted Linear issue stops being stuck
        w = World(self)
        w.lock()
        linear = PagedLinear(issues=2, comments=1)

        def second(query: str, variables: dict[str, Any]) -> bool:
            return "i1" in variables.get("ids", [])
        linear.fail, linear.why = second, "Linear answered 500: no"
        for _ in range(3):
            self.poll(linear)
        self.assertEqual(list(state.load().get("stuck", {})), ["linear:ENG-1"])
        linear.fail = never
        del linear.issues[0], linear.written["c1-0"]
        w.now += datetime.timedelta(minutes=61)
        self.poll(linear)
        self.assertEqual(state.load().get("stuck", {}), {})

    def test_an_issue_moved_to_another_team_is_not_read_for_its_old_team(self) -> None:
        # @scenario answer-service: A Linear issue moved to another team is not read for its old one
        self.start()
        linear = PagedLinear(issues=2, comments=1)

        def move(query: str, variables: dict[str, Any]) -> bool:
            if "$ids" in query:  # listed, not yet read
                linear.issues[0].update(team="OPS", identifier="OPS-5")
            return True
        linear.before = move
        self.poll(linear)
        self.assertEqual(self.ids(), {"linear:ENG-0:c0-0"})

    def test_a_stuck_issue_moved_to_another_team_is_not_read_for_its_old_team(self) -> None:
        # @scenario answer-service: A Linear issue moved to another team is not read for its old one
        w = World(self)
        w.lock()
        linear = PagedLinear(issues=1, comments=1)
        linear.why = "Linear answered 500: no"

        def issues(query: str, variables: dict[str, Any]) -> bool:
            return "$ids" in query
        linear.fail = issues
        for _ in range(3):
            self.poll(linear)
        self.assertEqual(list(state.load().get("stuck", {})), ["linear:ENG-0"])
        linear.fail = never
        linear.issues[0].update(team="OPS", identifier="OPS-5")
        w.now += datetime.timedelta(minutes=61)
        self.poll(linear)
        self.assertEqual(self.ids(), set())
        self.assertEqual(state.load().get("stuck", {}), {})

    def test_failures_that_are_not_in_a_row_do_not_make_an_issue_stuck(self) -> None:
        self.start()
        linear = PagedLinear(issues=2, comments=0)
        self.poll(linear)
        linear.why = "Linear answered 500: no"

        def second(query: str, variables: dict[str, Any]) -> bool:
            return "i1" in variables.get("ids", [])
        linear.fail = second
        for n in range(3):
            linear.written["c1-9"] = f"2026-10-20T09:4{n}:00Z"
            self.poll(linear)
            self.assertEqual(state.load().get("stuck", {})["linear:ENG-1"]["failures"], 1)
            del linear.written["c1-9"]
            self.poll(linear)
            self.assertEqual(state.load().get("stuck", {}), {})

    def test_a_rate_limit_is_not_the_issues_fault(self) -> None:
        for why in ("Linear answered 429: Too Many Requests", "Linear answered 400: Rate limit exceeded"):
            with self.subTest(why):
                self.start()
                linear = PagedLinear(issues=2, comments=1)

                def issues(query: str, variables: dict[str, Any]) -> bool:
                    return "$ids" in query
                linear.fail, linear.why = issues, why
                out = self.poll(linear)
                self.assertEqual([n["text"] for n in out["notices"] if "Linear" in n["text"]],
                                 [f"Linear team ENG could not be read: {why}"])
                self.assertEqual(state.load().get("stuck", {}), {})

    def test_429_inside_an_error_is_not_a_rate_limit(self) -> None:
        self.start()
        linear = PagedLinear(issues=2, comments=1)
        linear.why = "Linear answered 400: no issue 3f429aaa"

        def second(query: str, variables: dict[str, Any]) -> bool:
            return "i1" in variables.get("ids", [])
        linear.fail = second
        self.poll(linear)
        self.assertEqual(list(state.load().get("stuck", {})), ["linear:ENG-1"])

    def test_the_position_is_the_newest_of_the_first_page(self) -> None:
        issues = [{"id": f"i{n}", "identifier": f"ENG-{n}", "updatedAt": "2026-10-20T09:01:00Z"} for n in range(51)]
        issues[50]["updatedAt"] = "2026-10-20T09:09:00Z"
        pages: list[dict[str, Any]] = [
            {"issues": {"nodes": issues[:50], "pageInfo": {"hasNextPage": True, "endCursor": "i49"}}},
            {"issues": {"nodes": issues[50:]}}, {"comments": {"nodes": []}}]
        with mock.patch("service.host.linear", side_effect=[(p, "") for p in pages]):
            got = surfaces.linear_changes("ENG", ("2026-10-20T09:00:00Z", "2026-10-20T09:00:00Z"), {}, "lbot")
        assert isinstance(got, surfaces.LinearChanges)
        self.assertEqual(got.positions, ("2026-10-20T09:01:00Z", "2026-10-20T09:00:00Z"))
        self.assertEqual(len(got.ids), 51)

    def test_a_comment_on_no_issue_is_left_out(self) -> None:
        self.start()
        node = {"id": "c1", "updatedAt": "2026-10-20T09:05:00Z", "issue": None, "documentContent": None}
        answers: list[tuple[dict[str, Any], str]] = [({"issues": {"nodes": []}}, ""), ({"comments": {"nodes": [node]}}, "")]
        with mock.patch("service.host.linear", side_effect=answers):
            got = surfaces.linear_changes("ENG", ("2026-10-20T09:00:00Z", "2026-10-20T09:00:00Z"), {}, "lbot")
        assert isinstance(got, surfaces.LinearChanges)
        self.assertEqual((got.ids, got.positions[1]), ({}, "2026-10-20T09:05:00Z"))

    def test_a_stuck_issue_keeps_its_pending_answer(self) -> None:
        # @scenario answer-service: An answer held back by a failed fetch returns after a good poll
        w = World(self)
        w.lock()
        w.question("linear:ENG-1:c1-0", surface="linear", channel_key="linear:ENG", status="pending",
                   url="https://linear.app/o/issue/ENG-1#comment-c1-0",
                   thread={"surface": "linear", "issue": "ENG-1", "message": "c1-0"})
        store = state.load()
        store["pending"] = {"linear:ENG-1:c1-0": cast(Any, {"text": "Yes", "why": "x", "returns": "poll"})}
        store["stuck"] = {"linear:ENG-1": {"repository": "linear:ENG", "number": 0, "failures": 3, "issue": "i1",
                                           "retry_at": state.iso(w.now + datetime.timedelta(minutes=50))}}
        state.save(store)
        linear = PagedLinear(issues=2, comments=1)
        self.poll(linear)
        self.assertEqual(w.rec("linear:ENG-1:c1-0").get("status"), "pending")
        w.now += datetime.timedelta(minutes=61)
        self.poll(linear)
        self.assertNotEqual(w.rec("linear:ENG-1:c1-0").get("status"), "pending")

    def test_an_answer_without_issues_or_times_is_a_failed_read(self) -> None:
        answers: list[tuple[dict[str, Any], str]] = [
            ({"issues": None}, "Linear sent no issues"),
            ({"issues": {"nodes": [{"updatedAt": "soon"}]}}, "Linear sent no update time"),
            ({"issues": {"nodes": []}, "comments": None}, "Linear sent no comments"),
            ({"issues": {"nodes": []}, "comments": {"nodes": [{}]}}, "Linear sent no update time"),
            ({"issues": {"nodes": [{}]}}, "Linear sent no update time")]
        for answer, why in answers:
            with self.subTest(why):
                self.start()
                with mock.patch("service.host.linear", return_value=(answer, "")):
                    out = poll()
                self.assertEqual([n["text"] for n in out["notices"] if "Linear" in n["text"]],
                                 [f"Linear team ENG could not be read: {why}"])
                store = state.load()
                self.assertEqual(store.get("positions", {})["linear:ENG"], "2026-10-20T09:00:00Z")
                self.assertNotIn("linear:ENG", store.get("last_poll", {}))

    def test_a_poll_with_nothing_changed_keeps_its_position(self) -> None:
        # @scenario answer-service: A Linear team with no change keeps its position
        self.start()
        linear = PagedLinear(issues=0, comments=0)
        self.poll(linear)
        self.assertEqual(len(linear.queries), 2)  # the two lists
        self.assertEqual(state.load().get("positions", {})["linear:ENG"], "2026-10-20T09:00:00Z")

    def test_a_next_page_with_no_new_cursor_is_a_failed_read(self) -> None:
        from unittest import mock
        for cursor in (None, "x"):
            with self.subTest(cursor=cursor):
                page: dict[str, Any] = {"nodes": [], "pageInfo": {"hasNextPage": True, "endCursor": cursor}}
                with mock.patch("service.host.linear", return_value=({"issue": {"comments": page}}, "")):
                    self.assertEqual(surfaces.read_thread({"surface": "linear", "issue": "ENG-1"}, "lbot"),
                                     "Linear gave no next page of comments")

    def test_an_issue_linear_does_not_give_is_a_failed_read(self) -> None:
        from unittest import mock
        with mock.patch("service.host.linear", return_value=({"issue": None}, "")):
            self.assertEqual(surfaces.read_thread({"surface": "linear", "issue": "ENG-1"}, "lbot"),
                             "Linear sent no comments")

    def test_a_thread_is_read_whole_or_not_at_all(self) -> None:
        # @scenario answer-service: A thread read that fails on a later page stops the post
        from unittest import mock
        linear = PagedLinear(issues=1, comments=5)

        def fourth(query: str, variables: dict[str, Any]) -> bool:
            return variables.get("after") == "c0-3"
        with mock.patch("service.host.linear", linear):
            msgs = surfaces.read_thread({"surface": "linear", "issue": "ENG-0"}, "lbot")
            assert isinstance(msgs, list)
            self.assertEqual([m["id"] for m in msgs], [f"c0-{n}" for n in range(5)])
            linear.fail = fourth
            self.assertEqual(surfaces.read_thread({"surface": "linear", "issue": "ENG-0"}, "lbot"),
                             "Linear answered 429: Rate limit exceeded")
            w = World(self)
            w.lock()
            w.question("linear:ENG-0:c0-0", surface="linear", channel_key="linear:ENG",
                       url="https://linear.app/o/issue/ENG-0#comment-c0-0",
                       thread={"surface": "linear", "issue": "ENG-0", "issue_id": "i0", "message": "c0-0"})
            with mock.patch.object(surfaces, "read_thread", REAL_READ_THREAD), \
                    mock.patch("service.host.linear", linear):
                status, why = relays.check_thread(state.load(), w.rec("linear:ENG-0:c0-0"), config.load())
            self.assertEqual((status, why), ("failed", "the thread could not be read: Linear answered 429: "
                                                       "Rate limit exceeded"))

    def test_each_query_stays_within_linears_complexity_limit(self) -> None:
        # Linear's published formula: 0.1 point a field, 1 an object, and a
        # connection's fields counted once for each item its page may hold.
        self.start()
        linear = PagedLinear(issues=5, comments=5)
        self.poll(linear)
        for query, variables in linear.queries:
            self.assertLess(complexity(query, variables), 10000, query)
            # The same query asking for the poll's largest page of issues, 50.
            full = {**variables, "size": 50}
            self.assertLess(complexity(query, full), 10000, query)

    def test_an_idle_teams_polls_stay_far_under_linears_hourly_points(self) -> None:
        # @scenario answer-service: An unchanged Linear team costs few points
        # Linear allows an OAuth app 2,000,000 points an hour. 20 teams are
        # each polled about 60 times an hour.
        self.start()
        linear = PagedLinear(issues=100, comments=1, page=50)
        for issue in linear.issues:
            issue["updatedAt"] = "2026-10-20T09:00:00Z"  # changed in one bulk edit
        linear.written = dict.fromkeys(linear.written, "2026-10-20T09:00:00Z")
        self.poll(linear)
        self.assertEqual(len(self.ids()), 100)
        linear.queries.clear()
        with mock.patch("service.host.linear", linear):
            poll()
            REAL_LINEAR_MEMBER("lbot", "ENG", "lin-adam")
        points = sum(complexity(q, v) for q, v in linear.queries)
        self.assertLess(points * 60 * 20, 2000000)


class LinearDescription(unittest.TestCase):
    def test_an_assigned_issue_whose_description_lists_a_question_is_one_item_question(self) -> None:
        # @scenario answer-service: A question in a Linear issue's description is not shown
        # @scenario answer-service: An assigned issue or a review request is a question
        w = World(self)
        w.lock()
        url = "https://linear.app/o/issue/ENG-1"
        desc = msg("desc", "app", "Open questions:\n\n- Should we cache?\n  @adam\n", bot=True, surface="linear",
                   kind="description", url=url)
        item = surfaces.Item("linear:ENG-1", url, [desc], ["lin-adam"])
        with linear_read(item):
            out = poll()
        self.assertEqual(out["judge"], [])
        self.assertEqual([q["id"] for q in out["questions"]], ["linear:ENG-1:request:first"])
        self.assertEqual(w.rec("linear:ENG-1:request:first").get("re_url"), url)


class ItemAskedBack(unittest.TestCase):
    """A `User asks: ` post about a review request or an assigned issue."""

    def poll_item(self, w: World, item: surfaces.Item) -> None:
        if item.key.startswith("linear:"):
            with linear_read(item):
                poll()
            return
        assert item.number is not None
        w.items[item.number] = item
        w.gh_answers["issues?state=all"] = surfaces.GhAnswer(200, None, [
            {"url": f"https://api.github.com/repos/o/api/issues/{item.number}", "updated_at": item.msgs[-1]["at"]}])
        poll()

    def cases(self) -> list[tuple[str, str, Any, Any]]:
        """Each surface: the question's id, the issue's or pull request's
        URL, what makes an item of its messages, and what makes a message
        there from its id, author, text and time."""
        pr, issue = "https://github.com/o/api/pull/8", "https://linear.app/o/issue/ENG-1"

        def gh_item(msgs: list[Any]) -> surfaces.Item:
            return surfaces.Item("github:o/api#8", pr, msgs, [], ["adam"],
                                 {"adam": "2026-10-20T08:30:00Z"}, "o/api", 8)

        def gh_msg(mid: str, author: str, text: str, at: str) -> Any:
            relay = author == "relay"
            return msg(mid, "answers[bot]" if relay else author, text, at, bot=relay, url=f"{pr}#issuecomment-{mid}")

        def lin_item(msgs: list[Any]) -> surfaces.Item:
            return surfaces.Item("linear:ENG-1", issue, msgs, ["lin-adam"])

        def lin_msg(mid: str, author: str, text: str, at: str) -> Any:
            relay = author == "relay"
            return msg(mid, "lin-relay" if relay else author, text, at, bot=relay, surface="linear",
                       reply_to=None if relay else "30")
        return [("github:o/api#8:request:2026-10-20T08:30:00Z", pr, gh_item, gh_msg),
                ("linear:ENG-1:request:first", issue, lin_item, lin_msg)]

    def test_asking_back_waits_and_the_askers_reply_returns_it(self) -> None:
        # @scenario answer-service: Asking back about an item question waits for the asker's reply
        for qid, url, make, say in self.cases():
            with self.subTest(qid=qid):
                w = World(self)
                w.lock()
                surface = qid.split(":")[0]
                desc = msg("desc", "maya", "Adds caching.", "2026-10-20T08:00:00Z", surface=surface,  # type: ignore[arg-type]
                           kind="description", url=url)
                asks = say("30", "relay", f"User asks: @maya which cache?\n\nRe: {url}", "2026-10-20T09:00:00Z")
                reply = say("31", "maya", "Redis, the shared one.", "2026-10-20T09:10:00Z")
                says = say("32", "relay", f"User says: Yes\n\nRe: {url}", "2026-10-20T09:20:00Z")
                self.poll_item(w, make([desc]))
                self.assertEqual(w.rec(qid).get("status"), "open")
                self.poll_item(w, make([desc, asks]))
                self.assertEqual(w.rec(qid).get("status"), "waiting")
                self.poll_item(w, make([desc, asks, reply]))
                self.assertEqual(w.rec(qid).get("status"), "open")
                self.assertEqual([r["text"] for r in w.rec(qid).get("replies", [])], ["Redis, the shared one."])
                # The reply goes with the item and is no question of its own.
                self.assertEqual([q for q in state.questions(state.load()) if q != qid], [])
                self.poll_item(w, make([desc, asks, reply, says]))
                self.assertEqual(w.rec(qid).get("status"), "answered")

    def test_a_reply_that_asks_goes_with_the_item_alone(self) -> None:
        # @scenario answer-service: Asking back about an item question waits for the asker's reply
        for qid, url, make, say in self.cases():
            with self.subTest(qid=qid):
                w = World(self)
                w.lock()
                surface = qid.split(":")[0]
                desc = msg("desc", "maya", "Adds caching.", "2026-10-20T08:00:00Z", surface=surface,  # type: ignore[arg-type]
                           kind="description", url=url)
                asks = say("30", "relay", f"User asks: @maya which cache?\n\nRe: {url}", "2026-10-20T09:00:00Z")
                reply = say("31", "maya", "Do you mean Redis?", "2026-10-20T09:10:00Z")
                self.poll_item(w, make([desc, asks, reply]))
                self.assertEqual(list(state.questions(state.load())), [qid])
                self.assertEqual(w.rec(qid).get("status"), "open")

    def test_asking_back_about_a_later_request_leaves_the_descriptions_answered_question(self) -> None:
        # @scenario answer-service: Asking back about an item question waits for the asker's reply
        w = World(self)
        w.lock()
        qid, url, make, say = self.cases()[0]
        desc = msg("desc", "maya", "@adam should the cache expire hourly?", "2026-10-20T08:00:00Z",
                   kind="description", url=url)
        says = say("29", "relay", f"User says: Yes\n\nRe: {url}", "2026-10-20T08:10:00Z")
        asks = say("30", "relay", f"User asks: @maya which cache?\n\nRe: {url}", "2026-10-20T09:00:00Z")
        reply = say("31", "maya", "Redis, the shared one.", "2026-10-20T09:10:00Z")
        self.poll_item(w, make([desc, says, asks, reply]))
        self.assertEqual(w.rec(qid).get("status"), "open")
        self.assertEqual([r["text"] for r in w.rec(qid).get("replies", [])], ["Redis, the shared one."])
        self.assertEqual(w.rec("github:o/api#8:desc").get("replies", []), [])


    def description(self, qid: str, url: str, text: str = "Adds caching.") -> Any:
        return msg("desc", "maya", text, "2026-10-20T08:00:00Z", kind="description", url=url,
                   surface=cast(Any, qid.split(":")[0]))

    def asks(self, say: Any, url: str, mid: str = "30", at: str = "09:00") -> Any:
        return say(mid, "relay", f"User asks: @maya which cache?\n\nRe: {url}", f"2026-10-20T{at}:00Z")

    def test_asking_back_again_waits_again(self) -> None:
        # @scenario answer-service: Asking back about an item question waits for the asker's reply
        for qid, url, make, say in self.cases():
            with self.subTest(qid=qid):
                w = World(self)
                w.lock()
                msgs = [self.description(qid, url), self.asks(say, url),
                        say("31", "maya", "Redis.", "2026-10-20T09:10:00Z"), self.asks(say, url, "33", "09:20")]
                self.poll_item(w, make(msgs[:3]))
                self.poll_item(w, make(msgs))
                self.assertEqual(w.rec(qid).get("status"), "waiting")
                self.assertEqual([r["text"] for r in w.rec(qid).get("replies", [])], ["Redis."])

    def test_a_later_request_leaves_the_reply_with_the_question_asked_back(self) -> None:
        # @scenario answer-service: Asking back about an item question waits for the asker's reply
        for text in ("Redis.", "Do you mean Redis?"):
            with self.subTest(text=text):
                w = World(self)
                w.lock()
                qid, url, make, say = self.cases()[0]
                msgs = [self.description(qid, url), self.asks(say, url),
                        say("31", "maya", text, "2026-10-20T09:10:00Z")]
                self.poll_item(w, make(msgs[:2]))
                later = make(msgs)
                later.request_at = {"adam": "2026-10-20T09:15:00Z"}
                self.poll_item(w, later)
                new = "github:o/api#8:request:2026-10-20T09:15:00Z"
                self.assertEqual(sorted(state.questions(state.load())), sorted([qid, new]))
                self.assertEqual((w.rec(qid).get("status"), w.rec(new).get("status")), ("open", "open"))
                self.assertEqual([r["text"] for r in w.rec(qid).get("replies", [])], [text])
                # One answer on the item answers every request made before it.
                msgs.append(say("32", "relay", f"User says: Yes\n\nRe: {url}", "2026-10-20T09:20:00Z"))
                later = make(msgs)
                later.request_at = {"adam": "2026-10-20T09:15:00Z"}
                self.poll_item(w, later)
                self.assertEqual((w.rec(qid).get("status"), w.rec(new).get("status")), ("answered", "answered"))

    def test_a_reply_after_the_request_is_withdrawn_returns_the_question(self) -> None:
        # @scenario answer-service: Asking back about an item question waits for the asker's reply
        for text in ("Redis.", "Do you mean Redis?"):
            with self.subTest(text=text):
                w = World(self)
                w.lock()
                qid, url, make, say = self.cases()[0]
                msgs = [self.description(qid, url), self.asks(say, url),
                        say("31", "maya", text, "2026-10-20T09:10:00Z")]
                self.poll_item(w, make(msgs[:2]))
                withdrawn = make(msgs)
                withdrawn.requested = []
                self.poll_item(w, withdrawn)
                self.poll_item(w, withdrawn)
                self.assertEqual(list(state.questions(state.load())), [qid])
                self.assertEqual(w.rec(qid).get("status"), "open")
                self.assertEqual([r["text"] for r in w.rec(qid).get("replies", [])], [text])

    def test_a_question_added_to_the_description_later_is_answered_by_its_own_answer(self) -> None:
        w = World(self)
        w.lock()
        qid, url, make, say = self.cases()[0]
        self.poll_item(w, make([self.description(qid, url)]))
        edited = self.description(qid, url, "@adam should the cache expire hourly?")
        says = say("32", "relay", f"User says: Yes\n\nRe: {url}", "2026-10-20T09:20:00Z")
        self.poll_item(w, make([edited, says]))
        self.assertEqual(w.rec("github:o/api#8:desc").get("status"), "answered")

    def test_a_description_question_asked_back_keeps_a_new_request_unshown(self) -> None:
        w = World(self)
        w.lock()
        qid, url, make, say = self.cases()[0]
        desc = self.description(qid, url, "@adam\n\nOpen questions:\n\n- Cache?\n")
        says = say("29", "relay", f"User says: question 1: Yes\n\nRe: {url}", "2026-10-20T08:10:00Z")
        asks = say("30", "relay", f"User asks: question 1: which?\n\nRe: {url}", "2026-10-20T09:00:00Z")
        self.poll_item(w, make([desc, says, asks]))
        self.assertNotIn(qid, state.questions(state.load()))
        self.assertEqual(w.rec("github:o/api#8:desc#1").get("status"), "waiting")

    def test_a_closed_or_pending_item_keeps_its_status(self) -> None:
        for status in ("closed", "pending"):
            with self.subTest(status=status):
                w = World(self)
                w.lock()
                qid, url, make, say = self.cases()[0]
                self.poll_item(w, make([self.description(qid, url)]))
                store = state.load()
                state.questions(store)[qid]["status"] = cast(Any, status)
                state.save(store)
                self.poll_item(w, make([self.description(qid, url), self.asks(say, url)]))
                self.assertEqual(w.rec(qid).get("status"), status)

    def test_a_post_at_the_moment_of_the_request_is_not_about_it(self) -> None:
        w = World(self)
        w.lock()
        qid, url, make, say = self.cases()[0]
        self.poll_item(w, make([self.description(qid, url), self.asks(say, url, at="08:30")]))
        self.assertEqual(w.rec(qid).get("status"), "open")

    def test_an_item_with_no_post_about_it_keeps_the_status_it_has(self) -> None:
        w = World(self)
        w.lock()
        qid, url, make, _ = self.cases()[0]
        self.poll_item(w, make([self.description(qid, url)]))
        store = state.load()
        state.questions(store)[qid]["status"] = "answered"
        state.save(store)
        self.poll_item(w, make([self.description(qid, url)]))
        self.assertEqual(w.rec(qid).get("status"), "answered")

    def test_a_reply_the_person_saw_is_kept_once(self) -> None:
        w = World(self)
        w.lock()
        qid, url, make, say = self.cases()[0]
        reply = say("31", "maya", "Redis.", "2026-10-20T09:10:00Z")
        item = make([self.description(qid, url), self.asks(say, url), reply])
        self.poll_item(w, item)
        store = state.load()
        state.questions(store)[qid]["seen_urls"] = [reply["url"]]
        state.save(store)
        self.poll_item(w, item)
        self.assertEqual([r["text"] for r in w.rec(qid).get("replies", [])], ["Redis."])


    def test_asking_back_about_both_the_item_and_a_later_description_question(self) -> None:
        # @scenario answer-service: Asking back about an item question waits for the asker's reply
        w = World(self)
        w.lock()
        qid, url, make, say = self.cases()[0]
        self.poll_item(w, make([self.description(qid, url)]))
        edited = self.description(qid, url, "@adam should the cache expire hourly?")
        own = "github:o/api#8:desc"
        self.poll_item(w, make([edited]))
        store = state.load()
        state.questions(store)[own]["status"] = "open"
        state.save(store)
        self.poll_item(w, make([edited, self.asks(say, url)]))
        self.assertEqual((w.rec(qid).get("status"), w.rec(own).get("status")), ("waiting", "waiting"))
        self.poll_item(w, make([edited, self.asks(say, url), say("31", "maya", "Redis.", "2026-10-20T09:10:00Z")]))
        for q in (qid, own):
            self.assertEqual((w.rec(q).get("status"), [r["text"] for r in w.rec(q).get("replies", [])]),
                             ("open", ["Redis."]))

    def test_a_closed_item_takes_no_reply(self) -> None:
        w = World(self)
        w.lock()
        qid, url, make, say = self.cases()[0]
        msgs = [self.description(qid, url), self.asks(say, url),
                say("31", "maya", "@adam do you mean Redis?", "2026-10-20T09:10:00Z")]
        self.poll_item(w, make(msgs[:2]))
        store = state.load()
        state.questions(store)[qid]["status"] = "closed"
        state.save(store)
        self.poll_item(w, make(msgs))
        self.assertEqual(sorted(state.questions(state.load())), sorted([qid, "github:o/api#8:31"]))
        self.assertEqual((w.rec(qid).get("status"), w.rec(qid).get("replies")), ("closed", []))

    def test_asking_back_about_a_newer_request_leaves_an_answered_one(self) -> None:
        # @scenario answer-service: Asking back about an item question waits for the asker's reply
        w = World(self)
        w.lock()
        qid, url, make, say = self.cases()[0]
        says = say("29", "relay", f"User says: Yes\n\nRe: {url}", "2026-10-20T08:40:00Z")
        msgs = [self.description(qid, url), says, self.asks(say, url),
                say("31", "maya", "Redis.", "2026-10-20T09:10:00Z")]
        new = "github:o/api#8:request:2026-10-20T08:50:00Z"
        self.poll_item(w, make(msgs[:2]))
        for n, status in ((3, "waiting"), (4, "open")):
            later = make(msgs[:n])
            later.request_at = {"adam": "2026-10-20T08:50:00Z"}
            self.poll_item(w, later)
            self.assertEqual((w.rec(qid).get("status"), w.rec(new).get("status")), ("answered", status))

    def test_closing_the_newest_request_leaves_an_answered_one(self) -> None:
        # @scenario answer-service: Asking back about an item question waits for the asker's reply
        for text, own in (("Please review.", ""), ("@adam should the cache expire hourly?", "github:o/api#8:desc")):
            with self.subTest(text=text):
                w = World(self)
                w.lock()
                qid, url, make, say = self.cases()[0]
                says = say("29", "relay", f"User says: Yes\n\nRe: {url}", "2026-10-20T08:40:00Z")
                msgs = [self.description(qid, url, text), says, self.asks(say, url),
                        say("31", "maya", "@adam do you mean Redis?", "2026-10-20T09:10:00Z")]
                new = "github:o/api#8:request:2026-10-20T08:50:00Z"
                answered = own or qid
                self.poll_item(w, make(msgs[:1]))
                if own:
                    store = state.load()
                    state.questions(store)[own]["status"] = "open"
                    state.save(store)
                for n, close in ((2, False), (3, True), (3, False), (4, False)):
                    item = make(msgs[:n])
                    item.request_at = {"adam": "2026-10-20T08:50:00Z"}
                    self.poll_item(w, item)
                    if close:
                        store = state.load()
                        state.questions(store)[new]["status"] = "closed"
                        state.save(store)
                    self.assertEqual(w.rec(answered).get("status"), "answered")
                self.assertIn("github:o/api#8:31", state.questions(state.load()))

    def test_a_handed_back_item_is_shown_only_through_its_newest_handback(self) -> None:
        # @scenario answer-service: A handed-back pull request is not also a review request
        w = World(self)
        w.lock()
        qid, url, make, _ = self.cases()[0]
        back = msg("29", "igor[bot]", sources.threads.HANDBACK_MARKER + "\nOpen questions:\n\n- Cap retries?\n",
                   "2026-10-20T08:20:00Z", bot=True, url=f"{url}#issuecomment-29")
        with mock.patch.object(sources, "igor_accounts", return_value={"igor[bot]"}):
            item = make([self.description(qid, url), back])
            item.assignees.append("adam")
            self.poll_item(w, item)
        self.assertEqual(list(state.questions(state.load())), ["github:o/api#8:29#1"])

    def test_a_handback_that_replies_still_asks_its_questions(self) -> None:
        # @scenario answer-service: A newer handback passes over an older unanswered one
        qid, url, make, say = self.cases()[0]
        body = sources.threads.HANDBACK_MARKER + "\nOpen questions:\n\n- {}?\n"
        old = msg("29", "igor[bot]", body.format("Old"), "2026-10-20T08:20:00Z", bot=True,
                  url=f"{url}#issuecomment-29")
        new = msg("33", "igor[bot]", body.format("New"), "2026-10-20T09:30:00Z", bot=True,
                  url=f"{url}#issuecomment-33")
        desc = msg("desc", "igor[bot]", "Adds caching.", "2026-10-20T08:00:00Z", bot=True, kind="description", url=url)
        for before, re in (([], url), ([old], old["url"])):
            with self.subTest(re=re), mock.patch.object(sources, "igor_accounts", return_value={"igor[bot]"}):
                w = World(self)
                w.lock()
                asks = say("30", "relay", f"User asks: {'question 1: ' if before else ''}why?\n\nRe: {re}",
                           "2026-10-20T09:00:00Z")
                for msgs in ([desc, *before], [desc, *before, asks], [desc, *before, asks, new]):
                    item = make(msgs)
                    item.assignees.append("adam")
                    self.poll_item(w, item)
                self.assertIn("github:o/api#8:33#1", state.questions(state.load()))
                # The relay reads a thread without knowing the Igors' accounts.
                self.assertIn("github:o/api#8:33#1", [f.id for f in sources.threads.read_thread(
                    "github:o/api#8", [desc, *before, asks, new], ME, set(), False, url)])
                if not before:
                    self.assertEqual((w.rec(qid).get("status"), len(w.rec(qid).get("replies", []))), ("open", 1))

    def test_a_numbered_post_is_not_about_the_item(self) -> None:
        w = World(self)
        w.lock()
        qid, url, make, say = self.cases()[0]
        self.poll_item(w, make([self.description(qid, url)]))
        asks = say("30", "relay", f"User asks: question 1: which?\n\nRe: {url}", "2026-10-20T09:00:00Z")
        other = say("31", "relay", f"User asks: which?\n\nRe: {url}#issuecomment-5", "2026-10-20T09:00:00Z")
        bare = say("32", "relay", "User asks: which?", "2026-10-20T09:00:00Z")
        self.poll_item(w, make([self.description(qid, url), asks, other, bare]))
        self.assertEqual(w.rec(qid).get("status"), "open")

    def test_an_answer_at_the_moment_of_a_request_answers_the_description(self) -> None:
        w = World(self)
        w.lock()
        qid, url, make, say = self.cases()[0]
        self.poll_item(w, make([self.description(qid, url)]))
        edited = self.description(qid, url, "@adam should the cache expire hourly?")
        says = say("29", "relay", f"User says: Yes\n\nRe: {url}", "2026-10-20T08:30:00Z")
        asks = self.asks(say, url)
        self.poll_item(w, make([edited, says, asks]))
        # The answer was not before the request, so the later post is about the description too.
        self.assertEqual(w.rec("github:o/api#8:desc").get("status"), "waiting")


class LinearMoved(unittest.TestCase):
    """A Linear issue moved to another team after its questions were found."""

    def moved(self, teams: list[str]) -> tuple[World, PagedLinear, list[str]]:
        cfg = copy.deepcopy(CONFIG)
        cfg["answer_service"]["linear"]["subscriptions"] = [{"id": t} for t in teams]
        w = World(self, cfg)
        w.lock()
        linear = PagedLinear(issues=2, comments=2)
        linear.issues[1]["assignee"] = {"id": "lin-adam"}
        with mock.patch("service.host.linear", linear):
            poll()
        ids = ["linear:ENG-0:c0-0", "linear:ENG-0:c0-1", "linear:ENG-0:request:first"]
        store = state.load()
        for qid in ids:
            self.assertIn(qid, state.questions(store))
            state.questions(store)[qid]["status"] = "open"
        state.questions(store)[ids[1]]["status"] = "pending"
        store.setdefault("pending", {})[ids[1]] = cast(Any, {"question": ids[1], "text": "Yes", "why": "x",
                                                             "returns": "poll"})
        store["screen"] = ids[0]
        state.save(store)
        issue = linear.issues[1]
        issue["team"], issue["identifier"], issue["url"] = "NEW", "NEW-5", "https://linear.app/o/issue/NEW-5"
        return w, linear, ids

    def left(self, w: World, ids: list[str]) -> None:
        store = state.load()
        self.assertEqual([state.questions(store)[q].get("status") for q in ids], ["closed"] * 3)
        self.assertEqual(store.get("pending", {}), {})
        self.assertFalse(any(j["message"] in ids for j in store.get("judge", [])))
        self.assertEqual(w.posts, [])
        # Another issue of the old team keeps its questions.
        self.assertNotEqual(state.questions(store)["linear:ENG-1:c1-0"].get("status"), "closed")

    def test_the_new_teams_poll_takes_a_moved_issues_questions_out(self) -> None:
        # @scenario answer-service: A moved Linear issue's questions leave with a notice
        w, linear, ids = self.moved(["ENG", "NEW"])
        # A log file holds the question whose pending answer is dropped. If a
        # move pushed handled files, one would name that log file.
        store = state.load()
        path = "questions/2026-10-01-x-abcdef.md"
        state.questions(store)[ids[1]]["files"] = [
            {"branch": "o/api", "path": path, "lore": False, "repository": "o/api", "asked_from": "o/api", "asked_in": None}]
        state.save(store)
        linear.issues[1]["updatedAt"] = "2026-10-20T10:00:00Z"
        linear.queries.clear()
        with mock.patch("service.host.linear", linear):
            out = poll()
        self.left(w, ids)
        self.assertEqual((w.logs, state.load().get("owed", [])), ([], []))
        told = [n["text"] for n in out["notices"] if "ENG-0" in n["text"]]
        self.assertEqual(len(told), 1)
        self.assertIn("moved", told[0])
        self.assertEqual({q for q in state.questions(state.load()) if q.startswith("linear:NEW-5:")},
                         {"linear:NEW-5:c0-0", "linear:NEW-5:c0-1", "linear:NEW-5:request:first"})
        self.assertFalse([q for q, v in linear.queries if "issue(id" in q and v.get("after") is None])

    def test_a_post_to_a_moved_issue_is_not_made(self) -> None:
        # @scenario answer-service: A post to a moved Linear issue is not made
        from service import relay as relays
        w, linear, ids = self.moved(["ENG"])
        with mock.patch.object(surfaces, "read_thread", REAL_READ_THREAD), mock.patch("service.host.linear", linear):
            pv = cast(Any, relays.preview(cast(Any, {"command": "preview", "session_id": "s1", "question": ids[0],
                                                     "action": "answer", "text": "Yes"})))
            out = cast(Any, relays.post({"command": "post", "session_id": "s1", "preview": pv["id"]}))
        self.left(w, ids)
        self.assertEqual(out["status"], "held")
        self.assertTrue(any("ENG-0" in x and "moved" in x for x in out["warnings"]), out)

    def test_a_kept_answer_posted_to_a_moved_issue_is_told_once(self) -> None:
        # @scenario answer-service: A post to a moved Linear issue is not made
        from service import relay as relays
        w, linear, ids = self.moved(["ENG"])
        store = state.load()
        store["screen"] = ids[1]
        state.save(store)
        with mock.patch.object(surfaces, "read_thread", REAL_READ_THREAD), mock.patch("service.host.linear", linear):
            pv = cast(Any, relays.preview(cast(Any, {"command": "preview", "session_id": "s1", "question": ids[1],
                                                     "action": "answer", "text": "Yes"})))
            out = cast(Any, relays.post({"command": "post", "session_id": "s1", "preview": pv["id"]}))
        self.left(w, ids)
        self.assertIn("issue moved to another team", out["dropped"])
        self.assertIn("Your answer: Yes", out["dropped"])

    def test_a_move_found_with_an_answer_takes_the_issues_other_questions_out(self) -> None:
        # @scenario answer-service: A post to a moved Linear issue is not made
        from service import relay as relays
        _, linear, ids = self.moved(["ENG"])
        comment = linear.comment

        def moved_comment(cid: str) -> dict[str, Any]:
            got = comment(cid)
            if cid == "c0-1":
                got |= {"body": "User says: Yes\n\nRe: https://linear.app/o/issue/ENG-0#comment-c0-0", "bodyData": None,
                        "user": {"id": "lin-relay", "name": "answers", "app": True}}
            return got
        relay_me = mock.patch("service.relay._me", return_value=ME)
        with mock.patch.object(surfaces, "read_thread", REAL_READ_THREAD), relay_me, \
                mock.patch("service.host.linear", linear), mock.patch.object(linear, "comment", moved_comment):
            store = state.load()
            out = relays.check_thread(store, state.questions(store)[ids[0]], config.load())
        self.assertEqual(out[0], "settled")
        self.assertEqual([state.questions(store)[q].get("status") for q in ids], ["answered", "closed", "closed"])
        self.assertTrue(any("ENG-0" in n["text"] for n in store.get("notices", [])))

    def test_a_move_found_with_an_unseen_reply_closes_the_question(self) -> None:
        # @scenario answer-service: A post to a moved Linear issue is not made
        # The issue's second comment is the unseen reply to the first.
        for team, status, kept in (("NEW", "closed", False), ("ENG", "pending", True)):
            with self.subTest(team=team):
                w, linear, ids = self.moved(["ENG"])
                linear.issues[1]["team"] = team
                linear.written["c0-1"] = "2026-10-20T11:00:00Z"
                comment = linear.comment

                def later(cid: str) -> dict[str, Any]:
                    got = comment(cid)
                    return {**got, "createdAt": "2026-10-20T11:00:00Z",
                            "url": "https://linear.app/o/issue/ENG-0#comment-aaaaaaaa"} if cid == "c0-1" else got
                with mock.patch.object(surfaces, "read_thread", REAL_READ_THREAD), \
                        mock.patch("service.host.linear", linear), mock.patch.object(linear, "comment", later):
                    pv = cast(Any, relays.preview(cast(Any, {"command": "preview", "session_id": "s1",
                                                             "question": ids[0], "action": "answer", "text": "Yes"})))
                    relays.post({"command": "post", "session_id": "s1", "preview": pv["id"]})
                store = state.load()
                self.assertEqual(state.questions(store)[ids[0]].get("status"), status)
                self.assertEqual(ids[0] in store.get("pending", {}), kept)
                self.assertEqual((w.posts, w.logs), ([], []))

    def test_an_edit_in_a_moved_issue_posts_only_for_a_question_already_settled(self) -> None:
        # @scenario answer-service: A post to a moved Linear issue is not made
        from service import relay as relays
        for status, out_status in (("waiting", "failed"), ("answered", "posted")):
            with self.subTest(status=status):
                w, linear, ids = self.moved(["ENG"])
                store = state.load()
                state.questions(store)[ids[0]]["status"] = cast(Any, status)
                prefix = "User asks: " if status == "waiting" else "User says: "
                url = "https://linear.app/o/issue/ENG-0#comment-p1"
                store.setdefault("relay_posts", {})[ids[0]] = cast(Any, {
                    "question": ids[0], "surface": "linear", "id": "p1", "url": url,
                    "text": f"{prefix}what?\n\nRe: https://linear.app/o/issue/ENG-0#comment-c0-0"})
                state.save(store)
                with mock.patch.object(surfaces, "read_thread", REAL_READ_THREAD), \
                        mock.patch("service.host.linear", linear):
                    pv = cast(Any, relays.preview(cast(Any, {"command": "preview", "session_id": "s1",
                                                             "question": ids[0], "action": "edit", "text": "new"})))
                    out = cast(Any, relays.post({"command": "post", "session_id": "s1", "preview": pv["id"]}))
                self.assertEqual((out["status"], len(w.edits)), (out_status, int(out_status == "posted")))

    def test_an_answered_question_of_a_moved_issue_is_left_as_it_is(self) -> None:
        # @scenario answer-service: A moved Linear issue's questions leave with a notice
        for status in ("answered", "handled"):
            with self.subTest(status=status):
                _, linear, ids = self.moved(["ENG", "NEW"])
                store = state.load()
                for qid in ids:
                    state.questions(store)[qid]["status"] = cast(Any, status)
                store["pending"] = {}
                state.save(store)
                linear.issues[1]["updatedAt"] = "2026-10-20T10:00:00Z"
                with mock.patch("service.host.linear", linear):
                    out = poll()
                self.assertEqual([state.questions(state.load())[q].get("status") for q in ids], [status] * 3)
                self.assertIn("linear:NEW-5:c0-0", state.questions(state.load()))
                self.assertFalse([n for n in out["notices"] if "moved" in n["text"]])


class LinearMembership(unittest.TestCase):
    def linear_question(self, w: World) -> None:
        w.question("linear:ENG-1:11", surface="linear", channel_key="linear:ENG",
                   url="https://linear.app/o/issue/ENG-1#comment-11",
                   thread={"surface": "linear", "issue": "ENG-1", "issue_id": "i1", "message": "11"})

    def test_a_team_the_person_left_is_no_longer_shown(self) -> None:
        # @scenario answer-service: A team the person left is no longer shown
        from service import setup
        w = World(self)
        w.lock()
        self.linear_question(w)
        self.assertIn("linear:ENG-1:11", [q["id"] for q in poll()["questions"]])
        w.members = set()
        out = poll()
        self.assertNotIn("linear:ENG-1:11", [q["id"] for q in out["questions"]])
        self.assertTrue(any("ENG" in n["text"] and "not a member" in n["text"] for n in out["notices"]))
        store = state.load()
        self.assertFalse(setup.posts_to(store, config.load(), "linear", "ENG"))

    def test_a_membership_that_cannot_be_read_keeps_the_team_hidden(self) -> None:
        # @scenario answer-service: A membership that cannot be read keeps the team hidden
        from unittest import mock
        from service import setup
        for case in ("unreadable", "no user"):
            with self.subTest(case=case):
                cfg = json_copy(CONFIG)
                if case == "no user":
                    del cfg["answer_service"]["linear"]["user"]
                w = World(self, cfg)
                w.lock()
                self.linear_question(w)
                with mock.patch.object(surfaces, "linear_member", return_value="Linear answered 500"):
                    out = poll()
                self.assertNotIn("linear:ENG-1:11", [q["id"] for q in out["questions"]])
                why = "could not be read" if case == "unreadable" else "no Linear user"
                self.assertTrue(any(why in n["text"] for n in out["notices"]), out["notices"])
                self.assertFalse(setup.posts_to(state.load(), config.load(), "linear", "ENG"))


class LinearMembership2(unittest.TestCase):
    def test_a_team_comes_back_once_its_membership_reads_again(self) -> None:
        # @scenario answer-service: A membership that cannot be read keeps the team hidden
        from unittest import mock
        w = World(self)
        w.lock()
        LinearMembership.linear_question(LinearMembership(), w)
        with mock.patch.object(surfaces, "linear_member", return_value="Linear answered 502"):
            self.assertNotIn("linear:ENG-1:11", [q["id"] for q in poll()["questions"]])
        self.assertIn("linear:ENG-1:11", [q["id"] for q in poll()["questions"]])


class LinearMembership3(unittest.TestCase):
    def test_a_team_the_person_is_not_in_is_named_once_not_every_poll(self) -> None:
        # @scenario answer-service: A team the person left is no longer shown
        w = World(self)
        w.lock()
        w.members = set()
        said = [[n for n in poll()["notices"] if "ENG" in n["text"]] for _ in range(3)]
        self.assertEqual([len(n) for n in said], [1, 0, 0])

    def test_an_unsubscribed_teams_pending_answer_stays_shown(self) -> None:
        # @scenario answer-service: Unsubscribing from a team the person left keeps it hidden
        # A pending answer in an unsubscribed team stays shown.
        import copy
        from service import setup
        w = World(self)
        w.lock()
        w.question("linear:ENG-1:11", surface="linear", channel_key="linear:ENG", status="pending",
                   thread={"surface": "linear", "issue": "ENG-1", "issue_id": "i1", "message": "11"})
        store = state.load()
        store.setdefault("pending", {})["linear:ENG-1:11"] = cast(Any, {
            "text": "Yes.", "why": "relay it by hand", "returns": "check", "at": "2026-10-20T09:30:00Z"})
        state.save(store)
        cfg = copy.deepcopy(CONFIG)
        cfg["answer_service"]["linear"]["subscriptions"] = [{"id": "OPS"}]
        w.config(cfg)
        store = state.load()
        setup.run_checks(config.load(), store)
        state.save(store)
        self.assertIn("linear:ENG-1:11", [v["id"] for v in sources.views(state.load(), config.load())])


class UnsubscribedTeams(unittest.TestCase):
    QIDS = ["linear:ENG-1:11", "linear:ENG-1:12"]

    def world(self) -> World:
        """Two open ENG questions, the first with an answer that had returned to the queue."""
        w = World(self)
        w.lock()
        for qid in self.QIDS:
            w.question(qid, surface="linear", channel_key="linear:ENG",
                       thread={"surface": "linear", "issue": "ENG-1", "issue_id": "i1", "message": qid[-2:]})
        store = state.load()
        store.setdefault("pending", {})[self.QIDS[0]] = {"question": self.QIDS[0], "text": "Yes.",
                                                         "why": "its channel is off", "returns": "never"}
        state.save(store)
        return w

    def subscribe(self, w: World, *teams: str, user: str | None = "lin-adam") -> None:
        cfg = json_copy(CONFIG)
        cfg["answer_service"]["linear"]["subscriptions"] = [{"id": t} for t in teams]
        del cfg["answer_service"]["linear"]["user"]
        if user is not None:
            cfg["answer_service"]["linear"]["user"] = user
        w.config(cfg)

    def poll(self) -> dict[str, Any]:
        with linear_read():
            return poll()

    def shown(self) -> list[tuple[str, Any]]:
        return sorted((q["id"], q.get("state")) for q in self.poll()["questions"])

    @property
    def only_pending(self) -> list[tuple[str, Any]]:
        return [(self.QIDS[0], "pending")]

    def test_unsubscribing_from_a_team_the_person_left_keeps_it_hidden(self) -> None:
        # @scenario answer-service: Unsubscribing from a team the person left keeps it hidden
        from service import relay, setup
        w = self.world()
        w.members = set()
        self.assertEqual(self.shown(), self.only_pending)
        self.subscribe(w, "OPS")
        # A save runs the checks, which drops ENG's own check; setup.status runs the same ones.
        setup.status({"command": "setup.status", "session_id": "s1"})
        self.assertEqual(self.shown(), self.only_pending)
        relay.drop_pending({"command": "pending.drop", "session_id": "s1", "question": self.QIDS[0]})
        self.assertEqual(self.shown(), [])

    def test_leaving_an_unsubscribed_team_hides_it_until_the_person_is_back(self) -> None:
        # @scenario answer-service: A person who leaves an unsubscribed team no longer sees its questions
        for subscribed in ((), ("OPS",)):
            with self.subTest(subscribed=subscribed):
                w = self.world()
                self.subscribe(w, *subscribed)
                self.assertEqual([q for q, _ in self.shown()], self.QIDS)
                w.members = set()
                out = self.poll()
                self.assertEqual([(q["id"], q.get("state")) for q in out["questions"]], self.only_pending)
                said = [n["text"] for n in out["notices"] if "ENG" in n["text"]]
                self.assertEqual(len(said), 1)
                self.assertIn("you are not a member", said[0])
                self.assertEqual([n for n in self.poll()["notices"] if "ENG" in n["text"]], [])
                w.members = None
                self.assertEqual([q for q, _ in self.shown()], self.QIDS)

    def test_a_failed_read_hides_no_unsubscribed_team(self) -> None:
        # @scenario answer-service: A failed read hides no unsubscribed team
        from unittest import mock
        w = self.world()
        self.subscribe(w, "OPS")
        with mock.patch.object(surfaces, "linear_member", return_value="Linear answered 502"):
            self.assertEqual([q for q, _ in self.shown()], self.QIDS)
            w.members = set()
        self.assertEqual(self.shown(), self.only_pending)
        with mock.patch.object(surfaces, "linear_member", return_value="Linear answered 502"):
            self.assertEqual(self.shown(), self.only_pending)

    def test_another_linear_user_ignores_the_earlier_read(self) -> None:
        # @scenario answer-service: Changing the Linear user ignores reads of the one before
        from unittest import mock
        w = self.world()
        self.subscribe(w, "OPS")
        w.members = set()
        self.assertEqual(self.shown(), self.only_pending)
        self.subscribe(w, "OPS", user="lin-other")
        with mock.patch.object(surfaces, "linear_member", return_value="Linear answered 502"):
            self.assertEqual([q for q, _ in self.shown()], self.QIDS)
        out = self.poll()
        self.assertEqual([q["id"] for q in out["questions"]], self.QIDS[:1])
        self.assertEqual(len([n for n in out["notices"] if "ENG" in n["text"]]), 1)

    def test_a_returned_answer_in_a_team_another_user_left_is_not_held(self) -> None:
        # @scenario answer-service: Changing the Linear user ignores reads of the one before
        w = self.world()
        self.subscribe(w, "OPS")
        store = state.load()
        store["left_teams"] = {"ENG": "lin-other"}
        state.save(store)
        from unittest import mock
        with mock.patch.object(surfaces, "linear_member", return_value="Linear answered 502"):
            self.assertEqual(self.shown(), [(q, "open") for q in self.QIDS])

    def test_nothing_is_read_without_both_a_user_and_a_relay(self) -> None:
        # No scenario: a read needs the person's Linear user and a relay to read it.
        from service import setup
        for missing in ("user", "relay"):
            with self.subTest(missing=missing):
                w = self.world()
                cfg = json_copy(CONFIG)
                cfg["answer_service"]["linear"]["subscriptions"] = [{"id": "OPS"}]
                del cfg["answer_service"]["linear"][missing]
                w.config(cfg)
                w.members = set()
                store = state.load()
                self.assertEqual(setup.check_unsubscribed(store, config.load()), [])
                self.assertNotIn("left_teams", store)

    def test_with_no_user_a_team_the_person_left_stays_hidden(self) -> None:
        # No scenario: nothing is read without a Linear user, so the last read stands.
        w = self.world()
        self.subscribe(w, "OPS")
        w.members = set()
        self.assertEqual(self.shown(), self.only_pending)
        self.subscribe(w, "OPS", user=None)
        self.assertEqual(self.shown(), self.only_pending)

    def test_a_judge_entry_alone_has_its_team_read(self) -> None:
        # @scenario answer-service: A person who leaves an unsubscribed team no longer sees its questions
        # A message waiting for judgement is hidden like a question.
        from service import setup
        w = self.world()
        self.subscribe(w, "OPS")
        store = state.load()
        store["pending"] = {}
        for qid in self.QIDS:
            state.questions(store)[qid]["status"] = cast(Any, "unjudged")
        store["judge"] = [cast(Any, {"message": self.QIDS[1], "turn": 1})]
        state.save(store)
        w.members = set()
        store = state.load()
        self.assertEqual(setup.check_unsubscribed(store, config.load()), ["ENG"])
        self.assertEqual(sources.listed(store, config.load()), [])

    def test_only_unsubscribed_teams_with_questions_are_read(self) -> None:
        # No scenario: a subscribed team's membership is read once a poll, and
        # an unsubscribed team with only answered questions is not read.
        from unittest import mock
        w = self.world()
        read: list[str] = []

        def member(relay: str | None, team: str, user: str) -> bool:
            read.append(team)
            return True
        with mock.patch.object(surfaces, "linear_member", member):
            self.poll()
            self.assertEqual(read, ["ENG"])
            read.clear()
            self.subscribe(w, "OPS")
            self.poll()
            self.assertEqual(sorted(read), ["ENG", "OPS"])
            store = state.load()
            store["pending"] = {}
            for qid in self.QIDS:
                state.questions(store)[qid]["status"] = "answered"
            state.save(store)
            read.clear()
            self.poll()
            self.assertEqual(read, ["OPS"])


class LinearMembership4(unittest.TestCase):
    def test_a_new_reason_names_the_team_again(self) -> None:
        # @scenario answer-service: A membership that cannot be read keeps the team hidden
        from unittest import mock
        w = World(self)
        w.lock()
        w.members = set()
        self.assertEqual(len([n for n in poll()["notices"] if "ENG" in n["text"]]), 1)
        with mock.patch.object(surfaces, "linear_member", return_value="Linear answered 502"):
            said = [n["text"] for n in poll()["notices"] if "ENG" in n["text"]]
        self.assertEqual(len(said), 1)
        self.assertIn("could not be read", said[0])

    def test_a_team_with_no_relay_says_why_it_is_hidden(self) -> None:
        # @scenario answer-service: A membership that cannot be read keeps the team hidden
        from service import setup
        cfg = json_copy(CONFIG)
        del cfg["answer_service"]["linear"]["relay"]
        World(self, cfg).lock()
        found = cast(dict[str, Any], setup.status({"command": "setup.status", "session_id": "s1"}))["checks"]
        eng = [c for c in found if c["surface"] == "linear" and c.get("channel") == "ENG"]
        self.assertTrue(eng and all(c["ok"] is False for c in eng), found)
        self.assertTrue(any("relay" in c.get("fix", "") for c in eng), eng)


class HiddenTeams(unittest.TestCase):
    QID = "linear:ENG-1:11"

    def world(self, **fields: Any) -> World:
        from test_setup import LINEAR_CHECK
        w = World(self)
        w.lock()
        w.skill_results["linear-app --identity lbot check"] = (LINEAR_CHECK, "")
        w.question(self.QID, surface="linear", channel_key="linear:ENG",
                   url="https://linear.app/o/issue/ENG-1#comment-11", re_url="https://linear.app/o/issue/ENG-1#comment-11",
                   thread={"surface": "linear", "issue": "ENG-1", "issue_id": "i1", "message": "11"}, **fields)
        return w

    def poll(self) -> dict[str, Any]:
        with linear_read():
            return poll()

    def shown(self, out: dict[str, Any]) -> list[str]:
        return [q["id"] for q in out["questions"] if q["id"] == self.QID]

    def eng(self, notices: list[dict[str, Any]]) -> list[str]:
        return [n["text"] for n in notices if "ENG" in n["text"]]

    def test_a_team_setup_found_hidden_is_named_by_the_next_poll(self) -> None:
        # No scenario: a team hidden by a check no one was told of is named.
        from service import setup
        w = self.world()
        w.open()
        w.members = set()
        setup.status({"command": "setup.status", "session_id": "s1"})
        self.assertEqual(len(self.eng(self.poll()["notices"])), 1)
        self.assertEqual(self.eng(self.poll()["notices"]), [])

    def test_a_team_named_at_opening_is_not_named_again_by_a_poll(self) -> None:
        # No scenario: the opening's notice counts as naming the team.
        w = self.world()
        w.members = set()
        self.assertEqual(len(self.eng(w.open()["notices"])), 1)
        self.assertEqual(self.eng(self.poll()["notices"]), [])

    def test_a_team_turned_off_then_left_is_hidden(self) -> None:
        # @scenario answer-service: A team the person left is no longer shown
        from service import setup
        w = self.world()
        w.open()
        store = state.load()
        setup.turn_off(store, "linear", "ENG", "refused")
        state.save(store)
        self.assertEqual(self.shown(self.poll()), [self.QID])
        w.members = set()
        self.assertEqual(self.shown(self.poll()), [])

    def test_a_pending_answer_returns_when_membership_returns(self) -> None:
        # @scenario answer-service: A pending answer returns to the queue once its channel passes its check
        w = self.world(status="pending")
        w.open()
        w.members = set()
        self.poll()
        store = state.load()
        state.questions(store)[self.QID]["status"] = "pending"
        store.setdefault("pending", {})[self.QID] = cast(Any, {
            "text": "Yes.", "why": "its channel is off", "returns": "check", "at": "2026-10-20T09:30:00Z"})
        state.save(store)
        w.members = None
        self.poll()
        self.assertEqual(w.rec(self.QID).get("status"), "open")

    def test_a_pending_answer_returns_when_only_setup_saw_membership_fail(self) -> None:
        # @scenario answer-service: A pending answer returns to the queue once its channel passes its check
        from service import setup
        w = self.world()
        w.open()
        self.poll()
        w.members = set()
        setup.status({"command": "setup.status", "session_id": "s1"})
        store = state.load()
        state.questions(store)[self.QID]["status"] = "pending"
        store.setdefault("pending", {})[self.QID] = {"question": self.QID, "text": "Yes.",
                                                     "why": "its channel is off", "returns": "check"}
        state.save(store)
        w.members = None
        self.poll()
        self.assertEqual(w.rec(self.QID).get("status"), "open")

    def test_a_pending_answer_returns_when_setup_sees_membership_return(self) -> None:
        # @scenario answer-service: A pending answer returns to the queue once its channel passes its check
        from service import setup
        w = self.world()
        w.open()
        self.poll()
        w.members = set()
        w.open()
        store = state.load()
        state.questions(store)[self.QID]["status"] = "pending"
        store.setdefault("pending", {})[self.QID] = {"question": self.QID, "text": "Yes.",
                                                     "why": "its channel is off", "returns": "check"}
        state.save(store)
        w.members = None
        setup.status({"command": "setup.status", "session_id": "s1"})
        self.poll()
        self.assertEqual(w.rec(self.QID).get("status"), "open")

    def test_a_team_whose_relay_is_off_is_not_read(self) -> None:
        # No scenario: a member's team is read only while its relay checks allow it.
        from service import setup
        w = self.world()
        w.open()
        self.poll()
        store = state.load()
        setup.turn_off(store, "linear", "ENG", "refused")
        state.save(store)
        with linear_read() as read:
            poll()
        read.assert_not_called()

    def left_with_pending(self, status: state.Status) -> World:
        w = self.world()
        w.question("linear:ENG-1:12", surface="linear", channel_key="linear:ENG",
                   url="https://linear.app/o/issue/ENG-1#comment-12", re_url="https://linear.app/o/issue/ENG-1#comment-12",
                   thread={"surface": "linear", "issue": "ENG-1", "issue_id": "i1", "message": "12"})
        w.open()
        store = state.load()
        state.questions(store)[self.QID]["status"] = status
        store.setdefault("pending", {})[self.QID] = {"question": self.QID, "text": "Yes.",
                                                     "why": "its channel is off", "returns": "check"}
        state.save(store)
        w.members = set()
        return w

    def test_a_pending_answer_in_a_team_the_person_left_stays_shown(self) -> None:
        # @scenario answer-service: The person's pending answer in a team they left stays shown
        self.left_with_pending("pending")
        self.assertEqual([q["id"] for q in self.poll()["questions"]], [self.QID])
        answers = cast(dict[str, Any], state.pending({"command": "pending.list", "session_id": "s1"}))["answers"]
        self.assertEqual([(a["text"], a["why"]) for a in answers], [("Yes.", "its channel is off")])

    def test_a_returned_answer_in_a_team_the_person_left_stays_shown(self) -> None:
        # @scenario answer-service: The person's pending answer in a team they left stays shown
        # An answer that had returned to the queue becomes pending again once the
        # person leaves the team, so they can drop it. It returns to the queue
        # when they are back in the team.
        w = self.left_with_pending("open")
        store = state.load()
        store.setdefault("pending", {})[self.QID]["returns"] = "never"
        state.save(store)
        self.assertEqual([(q["id"], q.get("state")) for q in self.poll()["questions"]], [(self.QID, "pending")])
        answers = cast(dict[str, Any], state.pending({"command": "pending.list", "session_id": "s1"}))["answers"]
        self.assertIn("relay it by hand", answers[0]["why"])
        w.members = None
        self.poll()
        self.assertEqual(w.rec(self.QID).get("status"), "open")

    def test_a_dropped_answer_in_a_team_the_person_left_leaves_the_screen(self) -> None:
        # @scenario answer-service: The person's pending answer in a team they left stays shown
        from service import relay
        self.left_with_pending("pending")
        self.poll()
        relay.drop_pending({"command": "pending.drop", "session_id": "s1", "question": self.QID})
        self.assertEqual(self.poll()["questions"], [])

    def test_a_returned_answer_set_aside_stays_set_aside_through_a_failed_read(self) -> None:
        # @scenario answer-service: A question set aside stays at the queue's end
        # A read that the person left makes the answer pending, which is no answer or decline.
        w = self.left_with_pending("open")
        state.set_aside({"command": "set-aside", "session_id": "s1", "question": self.QID})
        seen: list[Any] = []
        for members in (None, set[str](), None):
            w.members = members
            seen += [q.get("state") for q in self.poll()["questions"] if q["id"] == self.QID]
        self.assertEqual(seen, ["set-aside", "pending", "set-aside"])

    def test_a_returned_answer_is_listed_after_a_reopening(self) -> None:
        # @scenario answer-service: A returned answer still shows after the service is reopened
        w = self.left_with_pending("pending")
        w.members = None
        w.open()
        self.poll()
        w.open()
        self.assertEqual([(q.get("state"), q.get("kept")) for q in self.poll()["questions"] if q["id"] == self.QID],
                         [("open", {"text": "Yes.", "why": "returned to the queue; confirm it again to post it"})])

    def test_each_kept_answer_is_listed_with_its_question(self) -> None:
        # @scenario answer-service: The person's pending answer in a team they left stays shown
        self.left_with_pending("pending")
        self.assertEqual([q.get("kept") for q in self.poll()["questions"]],
                         [{"text": "Yes.", "why": "its channel is off"}])

    def test_the_opening_notice_does_not_call_the_person_a_member(self) -> None:
        # No scenario: the opening's notice never says the person is a member.
        w = self.world()
        w.members = set()
        said = self.eng(w.open()["notices"])
        self.assertEqual(len(said), 1)
        self.assertNotIn("you are a member", said[0])
        self.assertIn("you are not a member", said[0])


class JudgeMembership(unittest.TestCase):
    def test_a_team_the_person_left_offers_nothing_to_judge(self) -> None:
        # @scenario answer-service: A team the person left is no longer shown
        w = World(self)
        w.lock()
        LinearMembership.linear_question(LinearMembership(), w)
        store = state.load()
        store["judge"] = [{"message": "linear:ENG-1:11", "turn": 1}]
        state.save(store)
        self.assertEqual(len(sources.listed(state.load(), config.load())), 1)
        w.members = set()
        self.assertEqual(poll()["judge"], [])


def json_copy(value: Any) -> Any:
    import json
    return json.loads(json.dumps(value))


class Login(unittest.TestCase):
    def test_a_login_gh_does_not_confirm_turns_github_off(self) -> None:
        # @scenario answer-service: A login gh does not confirm turns GitHub off
        w = World(self, GH_ONLY)
        w.lock()
        w.login = None
        out = poll()
        self.assertEqual(w.gh_asked, [])
        self.assertEqual(out["notices"][0]["kind"], "login")


class Failures(unittest.TestCase):
    """A read that fails leaves the channel's position where it was, so the
    next poll reads what this one missed."""

    def setUp(self) -> None:
        self.w = World(self, GH_ONLY)
        self.w.lock()
        store = state.load()
        store["positions"] = {"github:o/api": "2026-10-19T00:00:00Z", "discord:111": "2026-10-20T09:00:00Z"}
        state.save(store)
        self.w.gh_answers["issues/comments"] = surfaces.GhAnswer(200, None, [
            {"issue_url": "https://api.github.com/repos/o/api/issues/9", "updated_at": "2026-10-20T09:59:00Z"}])

    def test_a_failed_list_keeps_the_position(self) -> None:
        self.w.gh_answers["issues?state=all"] = surfaces.GhAnswer(502, None, None)
        self.w.items[9] = surfaces.Item("github:o/api#9", "https://github.com/o/api/issues/9",
                                        [msg("desc", "maya", "x", "2026-10-01T00:00:00Z", kind="description")],
                                        repository="o/api", number=9)
        poll()
        self.assertEqual(state.load().get("positions", {})["github:o/api"], "2026-10-19T00:00:00Z")

    def test_a_failed_item_keeps_the_position(self) -> None:
        from unittest import mock
        with mock.patch.object(surfaces, "github_item", failed_item):
            out = poll()
        self.assertEqual(state.load().get("positions", {})["github:o/api"], "2026-10-19T00:00:00Z")
        self.assertTrue(out["notices"])

    def test_a_rate_limited_item_read_tells_the_person(self) -> None:
        from unittest import mock
        with mock.patch.object(surfaces, "github_item", limited_item):
            out = poll()
        self.assertEqual([n["kind"] for n in out["notices"]], ["rate-limit"])
        self.assertEqual(state.load().get("positions", {})["github:o/api"], "2026-10-19T00:00:00Z")

    def test_a_full_page_reads_the_next(self) -> None:
        page = [{"issue_url": f"https://api.github.com/repos/o/api/issues/{n}",
                 "updated_at": "2026-10-20T09:59:00Z"} for n in range(100)]
        self.w.gh_answers["per_page=100&page=2"] = surfaces.GhAnswer(200, None, [])
        self.w.gh_answers["issues/comments"] = surfaces.GhAnswer(200, None, page)
        from unittest import mock
        with mock.patch.object(surfaces, "github_item", failed_item):
            poll()
        self.assertTrue(any("page=2" in p for p, _ in self.w.gh_asked if "issues/comments" in p))

    def test_a_failed_discord_read_keeps_the_position(self) -> None:
        from unittest import mock
        w = World(self)
        w.lock()
        store = state.load()
        store["positions"] = {"discord:111": "2026-10-20T09:00:00Z"}
        state.save(store)
        with mock.patch.object(surfaces, "discord_read", discord_down), \
                mock.patch.object(surfaces, "discord_threads", no_threads):
            poll()
        self.assertEqual(state.load().get("positions", {})["discord:111"], "2026-10-20T09:00:00Z")

    def test_a_discord_message_in_the_polls_second_is_read_next_time(self) -> None:
        from unittest import mock
        w = World(self)
        w.lock()
        store = state.load()
        store["positions"] = {"discord:111": "2026-10-20T10:00:00Z"}
        state.save(store)
        q = {"messageId": "12", "timestamp": "2026-10-20T10:00:00.500000+00:00", "author": "maya",
             "authorId": "501", "bot": False, "content": "<@900> ship it?"}

        def read(relay: str, cid: str, where: str | None = None) -> list[Any] | str:
            return [surfaces._discord_msg(q, where or cid)] if cid == "111" else []  # pyright: ignore[reportPrivateUsage]
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", no_threads):
            out = poll()
        self.assertIn("discord:12", [j["message"] for j in out["judge"]])

    def test_a_threads_first_message_is_one_question(self) -> None:
        # @scenario answer-service: A thread's first message is read through its placeholder
        from unittest import mock
        w = World(self)
        w.lock()
        q = {"messageId": "12", "timestamp": "2026-10-20T09:00:00.123000+00:00", "author": "maya",
             "authorId": "501", "bot": False, "content": "<@900> ship it?", "threadId": "77"}

        def read(relay: str, cid: str, where: str | None = None) -> list[Any] | str:
            return [surfaces._discord_msg(q, where or cid)] if cid == "111" else []  # pyright: ignore[reportPrivateUsage]

        def threads_of(relay: str, cid: str) -> list[str]:
            return ["77"] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of):
            out = poll()
        self.assertEqual([j["message"] for j in out["judge"]], ["discord:12"])


def failed_item(repository: str, number: int) -> surfaces.GhAnswer:
    return surfaces.GhAnswer(502, None, None)


def limited_item(repository: str, number: int) -> surfaces.GhAnswer:
    return surfaces.GhAnswer(403, None, None, "2026-10-20T10:20:00Z")


def discord_down(relay: str, cid: str, where: str | None = None) -> str:
    return "timed out"


def paged(msgs: list[Any], older: str) -> surfaces.Page:
    """A Discord page with an older one before it."""
    page = surfaces.Page(msgs)
    page.older = older
    return page


def no_threads(relay: str, cid: str) -> list[str]:
    return []


class BranchStates(unittest.TestCase):
    PATH = "questions/2026-10-01-should-retries-back-off-abcdef.md"

    def answer(self, authority: str, by: str = "maya") -> branches.BranchFile:
        name = self.PATH.rsplit("/", 1)[1]
        text = (f'---\nrepository: "o/api"\nasked_from: "o/api"\nasked: "2026-10-02"\nanswered_by: "{by}"\n'
                f'authority: "{authority}"\nrecorded_in: "docs/x.md"\nanswers: "{name}"\n---\n'
                "## Question\nShould retries back off?\n## Answer\n> yes\n")
        return branches.BranchFile("questions/2026-10-02-should-retries-back-off-bcdef0.md", text, "c2")

    def test_an_answered_file_is_settled(self) -> None:
        w = World(self, GH_ONLY)
        w.lock()
        w.branch_files["o/api"] = [branches.BranchFile(self.PATH, log_file("Should retries back off?\n@adam"), "c1")]
        poll()
        fid = f"file:o/api:{self.PATH}"
        store = state.load()
        state.questions(store)[fid]["status"] = "open"
        store["judge"] = []
        state.save(store)
        w.branch_files["o/api"].append(self.answer("decision"))
        poll()
        self.assertEqual(w.rec(fid).get("status"), "answered")

    def test_a_file_named_only_by_input_is_shown(self) -> None:
        # @scenario answer-service: A log file named only by input answers is shown with the newest
        # The log file is shown as a question, with its newest answer file beside it as input.
        w = World(self, GH_ONLY)
        w.lock()
        w.branch_files["o/api"] = [branches.BranchFile(self.PATH, log_file("Should retries back off?\n@adam"), "c1"),
                                   self.answer("input")]
        out = poll()
        self.assertEqual([j["message"] for j in out["judge"]], [f"file:o/api:{self.PATH}"])


class Judging(unittest.TestCase):
    def test_a_question_closed_while_judged_stays_closed(self) -> None:
        from service import judge
        w = World(self, GH_ONLY)
        w.lock()
        path = "questions/2026-10-01-should-retries-back-off-abcdef.md"
        w.branch_files["o/api"] = [branches.BranchFile(path, log_file("Should retries back off?\n@adam"), "c1")]
        poll()
        fid = f"file:o/api:{path}"
        judge.verdict(cast(Any, {"command": "verdict", "session_id": "s1", "message": fid, "turn": 1,
                       "fields": {"question": "yes", "category": "none"}}))
        judge.turn_end(cast(Any, {"command": "turn_end", "session_id": "s1", "message": fid, "turn": 1}))
        w.branch_files["o/api"].append(branches.BranchFile(
            "questions/2026-10-03-handled-cdef01.md",
            f'---\nhandled: "2026-10-03"\ncloses: "{path.rsplit("/", 1)[1]}"\n---\n', "c3"))
        poll()
        judge.turn_end(cast(Any, {"command": "turn_end", "session_id": "s1", "message": fid, "turn": 2}))
        self.assertEqual(w.rec(fid).get("status"), "closed")


class CategoryCopies(unittest.TestCase):
    def on_disk(self) -> str:
        return (state.folder() / "state.json").read_text()

    def judged(self, w: World, question: str, qid: str = "discord:20") -> None:
        for cmd in ("verdict", "turn_end"):
            getattr(judge, cmd)(cast(Any, {"command": cmd, "session_id": "s1", "message": qid, "turn": 1,
                                           "fields": {"question": question, "category": "secret"}}))

    def asked(self, w: World) -> None:
        """Save discord:20, being judged, with replies and a relay post, and
        its message as a reply to discord:12 too."""
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", asked_at="2026-10-20T09:00:00Z",
                   thread={"surface": "discord", "channel": "111", "message": "12"}, channel_key="discord:111")
        w.question("discord:20", surface="discord", url="discord:111/20", text="is hunter2 the password?",
                   asked_at="2026-10-20T09:05:00Z", status="judging",
                   thread={"surface": "discord", "channel": "111", "message": "20"}, channel_key="discord:111")
        copy = {"author": "maya", "text": "is hunter2 the password?", "at": "2026-10-20T09:05:00Z",
                "url": "discord:111/20"}
        later = {"author": "maya", "text": "swordfish, I mean", "at": "2026-10-20T09:06:00Z", "url": "discord:111/21"}
        store = state.load()
        qs = cast(dict[str, Any], state.questions(store))
        qs["discord:12"]["replies"] = [copy]
        qs["discord:12"]["thread_replies"] = [copy, {**copy, "text": "ok", "url": "discord:111/22"}]
        qs["discord:20"]["replies"], qs["discord:20"]["thread_replies"] = [later], [later]
        post = {"question": "discord:20", "url": "discord:111/30", "text": "User says: not hunter2"}
        store["relay_posts"] = cast(Any, {"discord:20": {**post, "surface": "discord", "id": "30"}})
        store["discord_posts"] = cast(Any, {"30": {**post, "prefix": "User says: ", "at": "t", "place": "111"}})
        store["judge"] = [{"message": "discord:20", "turn": 1}]
        state.save(store)

    def test_judging_a_category_question_removes_every_copy_of_its_text(self) -> None:
        # @scenario answer-service: A judged secret's text is in none of the service's files
        for question in ("yes", "no"):
            with self.subTest(question):
                w = World(self)
                self.asked(w)
                self.assertIn("hunter2", self.on_disk())
                state.append_discussion({"command": "discussion.append", "session_id": "s1",
                                         "question": "discord:20", "role": "person", "text": "hunter2?"})
                self.judged(w, question)
                self.assertEqual(state.discussion("discord:20"), [])
                for secret in ("hunter2", "swordfish"):
                    self.assertNotIn(secret, self.on_disk())
                self.assertEqual(w.rec("discord:20").get("status") == "ignored", question == "no")
                self.assertEqual([r["text"] for r in w.rec("discord:12").get("thread_replies", [])], ["", "ok"])
                self.assertEqual(state.load().get("relay_posts", {})["discord:20"]["text"], "User says: ")

    def test_a_later_copy_of_a_judged_secret_is_not_saved(self) -> None:
        # @scenario answer-service: A judged secret's text is in none of the service's files
        w = World(self)
        self.asked(w)
        self.judged(w, "no")
        store = state.load()
        state.questions(store)["discord:12"]["thread_replies"] = cast(Any, [
            {"author": "maya", "text": "is hunter2 the password?", "at": "t", "url": "discord:111/20"}])
        state.save(store)
        self.assertNotIn("hunter2", self.on_disk())

    def test_a_reply_kept_by_a_secret_and_another_question_keeps_the_others_text(self) -> None:
        # @scenario answer-service: A judged secret's text is in none of the service's files
        # One reply is saved with two questions; only the secret question's
        # copy loses its text.
        w = World(self)
        self.asked(w)
        self.judged(w, "yes")
        store = state.load()
        state.questions(store)["discord:12"]["replies"] = cast(Any, [
            {"author": "bob", "text": "I mean the colour", "at": "t", "url": "discord:111/21"}])
        state.save(store)
        self.assertIn("I mean the colour", self.on_disk())

    def test_an_item_question_on_a_secret_description_has_the_category_too(self) -> None:
        # @scenario answer-service: A judged secret's text is in none of the service's files
        w = World(self)
        self.asked(w)
        w.question("github:o/api#8:request:t", kind="item", url="discord:111/20", text="is hunter2 the password?")
        self.judged(w, "yes")
        self.assertNotIn("hunter2", self.on_disk())
        self.assertIs(w.rec("github:o/api#8:request:t").get("has_category"), True)

    def test_a_message_that_is_no_question_and_has_no_category_keeps_its_text(self) -> None:
        w = World(self)
        self.asked(w)
        for cmd in ("verdict", "turn_end"):
            getattr(judge, cmd)(cast(Any, {"command": cmd, "session_id": "s1", "message": "discord:20", "turn": 1,
                                           "fields": {"question": "no", "category": "none"}}))
        self.assertIn("hunter2", self.on_disk())


class CategoryReplies(unittest.TestCase):
    def test_a_category_questions_replies_keep_no_text(self) -> None:
        # @scenario answer-service: A discussed question holding a secret leaves nothing readable
        from service import judge
        w = World(self, GH_ONLY)
        w.lock()
        qid = "github:o/api#7:11"
        url = "https://github.com/o/api/issues/7#issuecomment-11"
        desc = msg("desc", "maya", "Fix", "2026-09-20T09:00:00Z", kind="description")
        q = msg("11", "api-bot[bot]", "@adam What is the db password?", "2026-10-20T09:00:00Z", bot=True)
        w.items[7] = surfaces.Item("github:o/api#7", "https://github.com/o/api/issues/7", [desc, q],
                                   repository="o/api", number=7)
        w.gh_answers["issues/comments"] = surfaces.GhAnswer(200, None, [
            {"issue_url": "https://api.github.com/repos/o/api/issues/7", "updated_at": "2026-10-20T09:00:00Z"}])
        poll()
        judge.verdict(cast(Any, {"command": "verdict", "session_id": "s1", "message": qid, "turn": 1,
                       "fields": {"question": "yes", "category": "secret"}}))
        judge.turn_end(cast(Any, {"command": "turn_end", "session_id": "s1", "message": qid, "turn": 1}))
        judge.turn_end(cast(Any, {"command": "turn_end", "session_id": "s1", "message": qid, "turn": 2}))
        ask = msg("12", "answers[bot]", f"User asks: which database?\n\nRe: {url}", "2026-10-20T09:03:00Z",
                  bot=True, reply_to="11")
        reply = msg("13", "api-bot[bot]", "the prod one, password swordfish", "2026-10-20T09:05:00Z",
                    bot=True, reply_to="12")
        w.items[7] = surfaces.Item("github:o/api#7", "https://github.com/o/api/issues/7", [desc, q, ask, reply],
                                   repository="o/api", number=7)
        w.gh_answers["issues/comments"] = surfaces.GhAnswer(200, None, [
            {"issue_url": "https://api.github.com/repos/o/api/issues/7", "updated_at": "2026-10-20T09:05:00Z"}])
        w.now = w.now.replace(minute=5)
        poll()
        self.assertNotIn("swordfish", (state.folder() / "state.json").read_text())


class Found2(unittest.TestCase):
    def test_a_named_file_leaves_its_thread_copy(self) -> None:
        from qtext import Question, question_hash, question_text
        w = World(self, GH_ONLY)
        w.lock()
        url = "https://github.com/o/api/issues/7#issuecomment-11"
        w.question("github:o/api#7:11", url=url)
        store = state.load()
        digest = question_hash(question_text(Question(kind="post", question="Should retries back off?\n@adam")))
        state.questions(store)["github:o/api#7:11"]["hashes"] = [digest]
        state.save(store)
        files = [branches.BranchFile(BranchStates.PATH, log_file("Should retries back off?\n@adam", url), "c1")]
        w.branch_files["o/api"] = files
        poll()
        self.assertEqual(len(w.rec("github:o/api#7:11").get("files", [])), 1)
        files.append(BranchStates().answer("decision"))
        poll()
        self.assertEqual(w.rec("github:o/api#7:11").get("files", []), [])

    def test_a_failed_poll_returns_no_pending_answer(self) -> None:
        w = World(self, GH_ONLY)
        w.lock()
        store = state.load()
        store["positions"] = {"github:o/api": "2026-10-19T00:00:00Z"}
        store["last_poll"] = {"github:o/api": "2026-10-19T00:00:00Z"}
        state.save(store)
        w.gh_answers["issues?state=all"] = surfaces.GhAnswer(502, None, None)
        poll()
        self.assertEqual(state.load().get("last_poll", {}).get("github:o/api"), "2026-10-19T00:00:00Z")


class Found3(unittest.TestCase):
    def test_the_persons_own_answer_file_keeps_the_copys_file(self) -> None:
        from test_relay import FILE, URL, post, preview, ready
        w = World(self, GH_ONLY)
        ready(w, files=[{**FILE, "path": BranchStates.PATH}], concerns="o/api", settled=True)
        post(preview(text="Yes, back off."))
        w.branch_files["o/api"] = [branches.BranchFile(BranchStates.PATH,
                                                       log_file("Should retries back off?\n@adam", URL), "c1"),
                                   BranchStates().answer("decision", by="adam")]
        poll()
        self.assertEqual(len(w.rec().get("files", [])), 1)


class StuckItems(unittest.TestCase):
    def test_an_item_failing_three_polls_is_skipped_then_retried_hourly(self) -> None:
        from unittest import mock
        w = World(self, GH_ONLY)
        w.lock()
        store = state.load()
        store["positions"] = {"github:o/api": "2026-10-19T00:00:00Z"}
        state.save(store)
        w.gh_answers["issues/comments"] = surfaces.GhAnswer(200, None, [
            {"issue_url": "https://api.github.com/repos/o/api/issues/9", "updated_at": "2026-10-20T09:59:00Z"}])
        texts: list[str] = []
        with mock.patch.object(surfaces, "github_item", failed_item):
            for _ in range(3):
                texts += [n["text"] for n in poll()["notices"]]
                if not any("every hour" in t for t in texts):
                    self.assertEqual(state.load().get("positions", {})["github:o/api"], "2026-10-19T00:00:00Z")
        self.assertEqual(state.load().get("positions", {})["github:o/api"], "2026-10-20T09:59:00Z")
        self.assertTrue(any("o/api#9" in t and "every hour" in t for t in texts))
        w.gh_answers["issues/comments"] = surfaces.GhAnswer(200, None, [])
        asked: list[str] = []

        def item(repository: str, number: int) -> surfaces.Item | surfaces.GhAnswer:
            asked.append(f"{repository}#{number}")
            return surfaces.Item("github:o/api#9", "https://github.com/o/api/issues/9",
                                 [msg("desc", "maya", "x", "2026-10-01T00:00:00Z", kind="description"),
                                  msg("11", "maya", "@adam Ship it?", "2026-10-20T09:00:00Z")],
                                 repository="o/api", number=9)
        with mock.patch.object(surfaces, "github_item", item):
            poll()
            self.assertEqual(asked, [])
            w.now += datetime.timedelta(hours=1)
            out = poll()
        self.assertEqual(asked, ["o/api#9", "o/web#9"])
        self.assertIn("github:o/api#9:11", [j["message"] for j in out["judge"]])
        self.assertEqual(state.load().get("stuck"), {})


class Found4(unittest.TestCase):
    def test_an_unreadable_thread_hides_no_channel_question(self) -> None:
        from unittest import mock
        w = World(self)
        w.lock()
        q = {"messageId": "12", "timestamp": "2026-10-20T09:00:00.123000+00:00", "author": "maya",
             "authorId": "501", "bot": False, "content": "<@900> ship it?"}

        def read(relay: str, cid: str, where: str | None = None) -> list[Any] | str:
            if cid != "111":
                return []
            if where == "55":
                return "403 Missing Access"
            return [surfaces._discord_msg(q, cid)]  # pyright: ignore[reportPrivateUsage]

        def threads_of(relay: str, cid: str) -> list[str]:
            return ["55"] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of):
            out = poll()
        self.assertEqual([j["message"] for j in out["judge"]], ["discord:12"])

    def stuck(self, w: World) -> None:
        from unittest import mock
        store = state.load()
        store["positions"] = {"github:o/api": "2026-10-19T00:00:00Z"}
        state.save(store)
        w.gh_answers["issues/comments"] = surfaces.GhAnswer(200, None, [
            {"issue_url": "https://api.github.com/repos/o/api/issues/9", "updated_at": "2026-10-20T09:59:00Z"}])
        with mock.patch.object(surfaces, "github_item", failed_item):
            for _ in range(3):
                poll()

    def test_a_stuck_item_that_is_gone_is_dropped(self) -> None:
        from unittest import mock
        w = World(self, GH_ONLY)
        w.lock()
        self.stuck(w)
        w.gh_answers["issues/comments"] = surfaces.GhAnswer(200, None, [])
        asked: list[str] = []

        def gone(repository: str, number: int) -> surfaces.GhAnswer:
            asked.append(f"{repository}#{number}")
            return surfaces.GhAnswer(404, None, None)
        with mock.patch.object(surfaces, "github_item", gone):
            w.now += datetime.timedelta(hours=1)
            for _ in range(3):
                poll()
                w.now += datetime.timedelta(minutes=1)
        self.assertEqual(sorted(asked), ["o/api#9", "o/web#9"])
        self.assertEqual(state.load().get("stuck"), {})

    def test_a_pending_answer_on_a_stuck_item_stays_pending(self) -> None:
        # @scenario answer-service: An answer held back by a failed fetch returns after a good poll
        # Checks that scenario's last line.
        w = World(self, GH_ONLY)
        w.lock()
        qid = "github:o/api#9:11"
        w.question(qid, status="pending",
                   thread={"surface": "github", "channel": "o/api", "repository": "o/api", "number": 9, "message": "11"})
        store = state.load()
        store.setdefault("pending", {})[qid] = {"question": qid, "text": "yes", "why": "the thread could not be read",
                                                "returns": "poll"}
        state.save(store)
        self.stuck(w)
        self.assertEqual(w.rec(qid).get("status"), "pending")


def _dm(mid: str, author: str, text: str, at: str, cid: str, thread: str | None = None) -> Any:
    m: dict[str, Any] = {"messageId": mid, "timestamp": at, "author": author,
                         "authorId": "501" if author == "maya" else author, "bot": False, "content": text}
    if thread:
        m["threadId"] = thread
    return surfaces._discord_msg(m, cid)  # pyright: ignore[reportPrivateUsage]


class Found5(unittest.TestCase):
    def test_a_retried_item_survives_a_rate_limit_in_the_same_poll(self) -> None:
        from unittest import mock
        w = World(self, GH_ONLY)
        w.lock()
        store = state.load()
        store["positions"] = {"github:o/api": "2026-10-20T09:00:00Z", "github:o/web": "2026-10-20T09:00:00Z"}
        store["stuck"] = {"o/api#9": {"repository": "o/api", "number": 9, "failures": 3,
                                      "retry_at": "2026-10-20T09:30:00Z"}}
        state.save(store)
        w.gh_answers["repos/o/api/issues/comments"] = surfaces.GhAnswer(200, None, [
            {"issue_url": "https://api.github.com/repos/o/api/issues/10", "updated_at": "2026-10-20T09:59:00Z"}])

        def item(repository: str, number: int) -> surfaces.Item | surfaces.GhAnswer:
            if number == 9:
                return surfaces.Item("github:o/api#9", "https://github.com/o/api/issues/9",
                                     [msg("desc", "maya", "x", "2026-10-01T00:00:00Z", kind="description"),
                                      msg("11", "api-bot[bot]", "@adam Ship it?", "2026-10-20T08:00:00Z", bot=True)],
                                     repository="o/api", number=9)
            return surfaces.GhAnswer(403, None, None, "2026-10-20T10:20:00Z")
        with mock.patch.object(surfaces, "github_item", item):
            poll()
        self.assertIn("o/api#9", state.load().get("stuck", {}))

    def test_an_unreadable_other_place_blocks_no_post(self) -> None:
        from unittest import mock
        from test_relay import post, preview
        w = World(self)
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_at="2026-10-20T09:00:00.000000+00:00",
                   thread={"surface": "discord", "channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["55"])
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111")

        def read(thread: state.Thread, relay_: str | None) -> list[Any] | str:
            return "Unknown Channel" if thread.get("channel") == "55" else [q]
        with mock.patch.object(surfaces, "read_thread", read):
            self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "posted")
        self.assertEqual(w.rec("discord:12").get("also_read"), [])

    def test_only_discord_bots_gone_error_drops_a_place(self) -> None:
        from unittest import mock
        from test_relay import post, preview
        w = World(self)
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_at="2026-10-20T09:00:00.000000+00:00",
                   thread={"surface": "discord", "channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["55"])
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111")

        def read(thread: state.Thread, relay_: str | None) -> list[Any] | str:
            return "404: message 404 not found upstream" if thread.get("channel") == "55" else [q]
        with mock.patch.object(surfaces, "read_thread", read):
            self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "failed")
        self.assertEqual(w.rec("discord:12").get("also_read"), ["55"])

    def test_a_thread_reply_holds_a_post_once(self) -> None:
        from unittest import mock
        from test_relay import post, preview
        w = World(self)
        w.lock()
        q_ch = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")
        q_th = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "55", thread="55")
        r1 = _dm("13", "sam", "I think yes", "2026-10-20T09:01:00.000000+00:00", "55")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            return ([q_th, r1] if where == "55" else [q_ch]) if cid == "111" else []

        def threads_of(relay_: str, cid: str) -> list[str]:
            return ["55"] if cid == "111" else []

        def rt(thread: state.Thread, relay_: str | None) -> list[Any] | str:
            return [q_th, r1] if thread.get("channel") == "55" else [q_ch]
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of), \
                mock.patch.object(surfaces, "read_thread", rt):
            poll()
            store = state.load()
            state.questions(store)["discord:12"]["status"] = "open"
            store["judge"], store["screen"] = [], "discord:12"
            state.save(store)
            self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "held")
            poll()
            self.assertEqual([r["url"] for r in w.rec("discord:12").get("replies", [])], [r1["url"]])
            store = state.load()
            state.questions(store)["discord:12"]["status"] = "open"
            store["screen"] = "discord:12"
            state.save(store)
            self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "posted")

    def test_a_starter_first_read_in_its_thread_is_answered_in_its_thread(self) -> None:
        from unittest import mock
        w = World(self)
        w.lock()
        q_ch = _dm("12", "maya", "<@900> ship it?", "2026-10-19T09:00:00.000000+00:00", "111", thread="55")
        q_th = _dm("12", "maya", "<@900> ship it?", "2026-10-19T09:00:00.000000+00:00", "55", thread="55")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            return ([q_th] if where == "55" else [q_ch]) if cid == "111" else []

        def threads_of(relay_: str, cid: str) -> list[str]:
            return ["55"] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of):
            poll()
        rec = state.questions(state.load())["discord:12"]
        self.assertEqual((rec.get("thread", {}).get("channel"), rec.get("thread", {}).get("starter_channel"),
                          rec.get("also_read")), ("55", "111", ["111"]))


class DiscordThreads(unittest.TestCase):
    Q = {"messageId": "77", "timestamp": "2026-10-20T09:00:00.123000+00:00", "author": "maya",
         "authorId": "501", "bot": False, "content": "<@900> ship it?"}
    ANSWER = {"messageId": "90", "timestamp": "2026-10-20T09:10:00.123000+00:00", "author": "dbot",
              "authorId": "800", "bot": True, "content": "User says: yes\n\nRe: discord:111/77", "replyTo": "77"}
    REPLY = {"messageId": "91", "timestamp": "2026-10-20T09:30:00.123000+00:00", "author": "bob",
             "authorId": "502", "bot": False, "content": "let's discuss here"}

    def run_polls(self, answered: bool) -> state.Store:
        from unittest import mock
        w = World(self)
        self.w = w
        w.lock()
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        state.save(store)
        threaded = {"on": False}
        d = surfaces._discord_msg  # pyright: ignore[reportPrivateUsage]

        def read(relay: str, cid: str, where: str | None = None) -> list[Any] | str:
            if cid != "111":
                return []
            if where == "77":
                return [d(dict(self.Q, threadId="77"), "77"), d(self.REPLY, "77")]
            q = d(dict(self.Q, threadId="77") if threaded["on"] else self.Q, cid)
            return [q, d(self.ANSWER, cid)] if answered else [q]

        def threads_of(relay: str, cid: str) -> list[str]:
            return ["77"] if cid == "111" and threaded["on"] else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of):
            poll()
            threaded["on"] = True
            poll()
        return state.load()

    def test_a_question_first_read_in_both_places_is_answered_in_its_thread(self) -> None:
        # @scenario answer-service: A Discord question moves into the thread started on it
        from unittest import mock
        w = World(self)
        w.lock()
        d = surfaces._discord_msg  # pyright: ignore[reportPrivateUsage]

        def read(relay: str, cid: str, where: str | None = None) -> list[Any] | str:
            if cid != "111":
                return []
            return [d(dict(self.Q, threadId="77"), where or cid)]

        def threads_of(relay: str, cid: str) -> list[str]:
            return ["77"] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of):
            poll()
        rec = state.questions(state.load())["discord:77"]
        self.assertEqual((rec.get("thread", {}).get("channel"), rec.get("url")), ("77", "discord:111/77"))

    def test_replies_from_the_thread_attach_when_the_channel_copy_leads(self) -> None:
        from service import threads as th
        q_channel = msg("77", "maya", "<@900> ship it?", "2026-10-20T09:00:00Z", surface="discord")
        q_thread = msg("77", "maya", "<@900> ship it?", "2026-10-20T09:00:00Z", surface="discord",
                       url="discord:77/77")
        reply = msg("92", "maya", "the blue one", "2026-10-20T09:40:00Z", surface="discord", url="discord:77/92")
        f = th.Found("discord:77", th.asked(q_channel)[0], False, False, False, "me")
        g = th.Found("discord:77", th.asked(q_thread)[0], False, False, False, "me", replies=[reply])
        item = surfaces.Item("discord:111", "", [q_channel])
        lead, _, place = sources._joined((f, item, "111"), (g, item, "77"))  # pyright: ignore[reportPrivateUsage]
        self.assertEqual(([m["id"] for m in lead.replies], place, lead.asked.msg["url"]), (["92"], "111", q_channel["url"]))

    def test_a_thread_started_later_is_the_same_question(self) -> None:
        store = self.run_polls(answered=False)
        qs = state.questions(store)
        self.assertEqual(sorted(qs), ["discord:77"])
        self.assertEqual((qs["discord:77"].get("thread", {}).get("channel"), qs["discord:77"].get("also_read")),
                         ("77", ["111"]))

    def test_a_reply_in_the_thread_holds_a_post_to_the_channel(self) -> None:
        from test_relay import post, preview
        self.run_polls(answered=False)
        w2 = self.w
        store = state.load()
        store["screen"] = "discord:77"
        state.save(store)
        d = surfaces._discord_msg  # pyright: ignore[reportPrivateUsage]
        w2.thread = [d(self.Q, "111")]
        w2.threads_by_channel = {"77": [d(dict(self.Q, threadId="77"), "77"),
                                        d(dict(self.REPLY, timestamp="2026-10-20T10:30:00.123000+00:00",
                                               content="wait, not yet"), "77")]}
        self.assertEqual(post(preview(qid="discord:77", text="Ship it."))["status"], "held")

    def test_an_answered_question_stays_answered_when_a_thread_starts(self) -> None:
        store = self.run_polls(answered=True)
        self.assertEqual(state.questions(store)["discord:77"].get("status"), "answered")


class StarterThreads(unittest.TestCase):
    # Owner decision: once a Discord message has its own thread, the relay
    # posts in the thread and reads replies there; the channel only when the
    # relay cannot post in the thread.
    def starter(self, w: World) -> None:
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_at="2026-10-20T09:00:00.000000+00:00",
                   thread={"surface": "discord", "channel": "55", "starter_channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["111"])
        w.thread = [_dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")]

    def test_a_refused_thread_post_goes_to_the_channel(self) -> None:
        # @scenario answer-service: A thread closed to the relay gets its post in the channel
        from test_relay import post, preview
        w = World(self)
        self.starter(w)
        sent = [surfaces.Sent(False, why="Missing Access", refusal="permission"),
                surfaces.Sent(True, "300", "discord:111/300", "2026-10-20T10:00:00Z")]

        def posting(relay: str, thread: state.Thread, text: str) -> surfaces.Sent:
            w.posts.append((relay, thread, text))
            return sent.pop(0)
        from unittest import mock
        with mock.patch.object(surfaces, "post", posting):
            self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "posted")
        self.assertEqual([(t.get("channel"), t.get("message")) for _, t, _ in w.posts], [("55", "12"), ("111", "12")])
        self.assertEqual(state.load().get("relay_posts", {})["discord:12"].get("channel"), "111")
        self.assertNotIn("discord:111", state.load().get("checks", {}))

    def test_an_archived_thread_sends_the_post_to_the_channel(self) -> None:
        from unittest import mock
        from test_relay import post, preview
        w = World(self)
        self.starter(w)
        sent = [surfaces.Sent(False, why="Thread is archived", refusal="text"),
                surfaces.Sent(True, "300", "discord:111/300", "2026-10-20T10:00:00Z")]

        def posting(relay: str, thread: state.Thread, text: str) -> surfaces.Sent:
            w.posts.append((relay, thread, text))
            return sent.pop(0)
        with mock.patch.object(surfaces, "post", posting):
            self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "posted")
        self.assertEqual([t.get("channel") for _, t, _ in w.posts], ["55", "111"])

    def test_an_answer_in_the_thread_needs_no_fallback(self) -> None:
        # @scenario answer-service: A Discord question moves into the thread started on it
        from test_relay import post, preview
        w = World(self)
        self.starter(w)
        w.sent = surfaces.Sent(True, "300", "discord:55/300", "2026-10-20T10:00:00Z")
        self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "posted")
        self.assertEqual([t.get("channel") for _, t, _ in w.posts], ["55"])
        self.assertEqual(state.load().get("relay_posts", {})["discord:12"].get("channel"), "55")

    def test_a_post_in_a_starters_thread_replies_to_nothing(self) -> None:
        from unittest import mock
        calls: list[list[str]] = []

        def skill_json(name: str, script: str, args: list[str], stdin: str | None = None) -> tuple[Any, str]:
            calls.append(args)
            return {"ok": True, "messageId": "300", "url": "u"}, ""
        with mock.patch("service.host.skill_json", skill_json):
            surfaces.post("dbot", {"surface": "discord", "channel": "55", "starter_channel": "111", "message": "12"}, "x")
            surfaces.post("dbot", {"surface": "discord", "channel": "111", "message": "12"}, "x")
        self.assertEqual(["--reply-to" in a for a in calls], [False, True])

    def test_the_askers_answer_in_the_thread_attaches(self) -> None:
        # @scenario answer-service: A Discord question moves into the thread started on it
        from unittest import mock
        w = World(self)
        w.lock()
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        state.save(store)
        d = surfaces._discord_msg  # pyright: ignore[reportPrivateUsage]
        q_ch = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")
        q_th = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "55", thread="55")
        ask = d({"messageId": "20", "timestamp": "2026-10-20T09:05:00.000000+00:00", "author": "dbot",
                 "authorId": "800", "bot": True, "content": "User asks: which branch?"}, "55")
        # A reply to a relay post on Discord is a Discord reply to it.
        answer = d({"messageId": "21", "timestamp": "2026-10-20T09:10:00.000000+00:00", "author": "maya",
                    "authorId": "501", "bot": False, "content": "main", "replyTo": "20"}, "55")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            return ([q_th, ask, answer] if where == "55" else [q_ch]) if cid == "111" else []

        def threads_of(relay_: str, cid: str) -> list[str]:
            return ["55"] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of):
            poll()
        rec = w.rec("discord:12")
        self.assertEqual([r["url"] for r in rec.get("replies", [])], [answer["url"]])
        self.assertNotEqual(rec.get("status"), "waiting")


class Found6(unittest.TestCase):
    def starter(self, w: World, **extra: Any) -> None:
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_at="2026-10-20T09:00:00.000000+00:00",
                   thread={"surface": "discord", "channel": "55", "starter_channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["111"], **extra)

    def test_a_passing_failure_to_read_a_starters_thread_posts_nothing(self) -> None:
        from unittest import mock
        from test_relay import post, preview
        w = World(self)
        self.starter(w)
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")

        def read(thread: state.Thread, relay_: str | None) -> list[Any] | str:
            return "rate limited by Discord; try again shortly" if thread.get("channel") == "55" else [q]
        with mock.patch.object(surfaces, "read_thread", read):
            self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "failed")
        self.assertEqual(w.posts, [])

    def test_an_edit_goes_where_its_post_is_after_a_thread_starts(self) -> None:
        from unittest import mock
        from test_relay import post, preview
        w = World(self)
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_at="2026-10-20T09:00:00.000000+00:00",
                   thread={"surface": "discord", "channel": "111", "message": "12"}, channel_key="discord:111")
        w.sent = surfaces.Sent(True, "300", "discord:111/300", "2026-10-20T10:00:00Z")
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111")
        w.thread = [q]
        self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "posted")
        d = surfaces._discord_msg  # pyright: ignore[reportPrivateUsage]
        relay_msg = d({"messageId": "300", "timestamp": "2026-10-20T10:00:00.000000+00:00", "author": "dbot",
                       "authorId": "800", "bot": True, "content": "User says: Yes\n\nRe: discord:111/12",
                       "replyTo": "12"}, "111")
        q_ch = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")
        q_th = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "55", thread="55")
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        state.save(store)

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            return ([q_th] if where == "55" else [q_ch, relay_msg]) if cid == "111" else []

        def threads_of(relay_: str, cid: str) -> list[str]:
            return ["55"] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of):
            poll()
        edits: list[tuple[str | None, str]] = []

        def editing(relay_: str, thread: state.Thread, post_id: str, text: str) -> surfaces.Sent:
            edits.append((thread.get("channel"), post_id))
            return surfaces.Sent(True, post_id, None)
        w.thread = [q_ch, relay_msg]
        store = state.load()
        store["screen"] = "discord:12"
        state.save(store)
        with mock.patch.object(surfaces, "edit", editing):
            post(preview("edit", qid="discord:12", text="No"))
        self.assertEqual(edits, [("111", "300")])

    def test_a_stuck_thread_off_the_channels_page_is_still_retried(self) -> None:
        from unittest import mock
        w = World(self)
        self.starter(w, status="pending")
        store = state.load()
        store.setdefault("pending", {})["discord:12"] = cast(Any, {"question": "discord:12", "text": "Yes", "why": "x",
                                                                   "returns": "poll"})
        store["stuck"] = {"discord:111/55": {"repository": "discord:111", "number": 55, "failures": 3,
                                             "retry_at": state.iso(w.now - datetime.timedelta(hours=2))}}
        state.save(store)
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111")
        q_th = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "55", thread="55")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            return ([q_th] if where == "55" else [q]) if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", no_threads):
            poll()
        s = state.load()
        self.assertNotIn("discord:111/55", s.get("stuck", {}))
        self.assertEqual(s.get("pending", {})["discord:12"]["returns"], "never")

    def test_a_poll_crossing_a_minute_returns_pending_answers(self) -> None:
        from unittest import mock
        w = World(self)
        self.starter(w, status="pending")
        store = state.load()
        store.setdefault("pending", {})["discord:12"] = cast(Any, {"question": "discord:12", "text": "Yes", "why": "x",
                                                                   "returns": "poll"})
        state.save(store)
        w.now = w.now.replace(second=59, microsecond=500000)
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")

        def threads_of(relay_: str, cid: str) -> list[str]:
            w.now += datetime.timedelta(seconds=2)
            return ["55"] if cid == "111" else []

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            return [q] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of):
            poll()
        self.assertEqual(state.load().get("pending", {})["discord:12"]["returns"], "never")

    def test_a_waiting_starters_thread_is_read_off_the_channels_page(self) -> None:
        # @scenario answer-service: A question's thread is read though no longer active
        from unittest import mock
        w = World(self)
        self.starter(w, status="waiting", asker_id="501")
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        store["discord_posts"] = {"20": {"question": "discord:12", "prefix": "User asks: ",
                                         "at": "2026-10-20T09:05:00.000000+00:00", "place": "55",
                                         "url": "discord:55/20", "text": "User asks: which branch?"}}
        state.save(store)
        d = surfaces._discord_msg  # pyright: ignore[reportPrivateUsage]
        q_th = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "55", thread="55")
        ask = d({"messageId": "20", "timestamp": "2026-10-20T09:05:00.000000+00:00", "author": "dbot",
                 "authorId": "800", "bot": True, "content": "User asks: which branch?"}, "55")
        answer = d({"messageId": "21", "timestamp": "2026-10-20T09:10:00.000000+00:00", "author": "maya",
                    "authorId": "501", "bot": False, "content": "main", "replyTo": "20"}, "55")
        read_places: list[str | None] = []

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            read_places.append(where)
            return ([q_th, ask, answer] if where == "55" else []) if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", no_threads):
            poll()
        self.assertIn("55", read_places)
        self.assertEqual([r["url"] for r in w.rec("discord:12").get("replies", [])], [answer["url"]])


class Found7(unittest.TestCase):
    def pending_starter(self, w: World) -> None:
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_at="2026-10-20T09:00:00.000000+00:00", status="pending",
                   thread={"surface": "discord", "channel": "55", "starter_channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["111"])
        store = state.load()
        store.setdefault("pending", {})["discord:12"] = cast(Any, {"question": "discord:12", "text": "Yes", "why": "x",
                                                                   "returns": "poll"})
        state.save(store)

    def polled(self, w: World, error: str, thread: str | None) -> state.Store:
        from unittest import mock
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread=thread)

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            return (error if where == "55" else [q]) if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", no_threads):
            poll()
        return state.load()

    def test_a_deleted_home_thread_moves_the_question_to_its_channel(self) -> None:
        # @scenario answer-service: A deleted thread's question leaves with a notice
        # The scenario's second question: one whose thread was started on its
        # channel message is read in its channel again. The first is checked
        # by the test of a question asked inside the deleted thread.
        w = World(self)
        self.pending_starter(w)
        s = self.polled(w, "thread 55 not found", None)
        rec = state.questions(s)["discord:12"]
        self.assertEqual((rec.get("thread", {}).get("channel"), rec.get("thread", {}).get("starter_channel")),
                         ("111", None))
        self.assertEqual((s.get("stuck", {}), s.get("pending", {})["discord:12"]["returns"]), ({}, "never"))

    def test_another_stuck_place_keeps_a_pending_answer(self) -> None:
        # @scenario answer-service: A stuck thread's answer is kept until a poll reads the thread
        w = World(self)
        self.pending_starter(w)
        store = state.load()
        state.questions(store)["discord:12"]["also_read"] = ["111", "66"]
        store["stuck"] = {"discord:111/66": {"repository": "discord:111", "number": 66, "failures": 3,
                                             "retry_at": state.iso(w.now + datetime.timedelta(hours=1))}}
        state.save(store)
        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", no_threads):
            poll()
        self.assertEqual(state.load().get("pending", {})["discord:12"]["returns"], "poll")

    def test_a_stuck_threads_pending_answer_returns_once_it_reads_again(self) -> None:
        # @scenario answer-service: A stuck thread's answer is kept until a poll reads the thread
        w = World(self)
        self.pending_starter(w)
        for _ in range(2):
            s = self.polled(w, "Missing Access", "55")
            self.assertNotIn("discord:111", s.get("last_poll", {}))
        s = self.polled(w, "Missing Access", "55")
        self.assertIn("discord:111", s.get("last_poll", {}))
        self.assertIsNotNone(s.get("stuck", {})["discord:111/55"]["retry_at"])
        self.assertEqual(s.get("pending", {})["discord:12"]["returns"], "poll")
        w.now += datetime.timedelta(hours=2)
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return [q] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", no_threads):
            poll()
        self.assertEqual(state.load().get("pending", {})["discord:12"]["returns"], "never")

    def test_an_archived_thread_falls_back_on_discords_own_words(self) -> None:
        from unittest import mock
        from test_relay import post, preview
        w = World(self)
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_at="2026-10-20T09:00:00.000000+00:00",
                   thread={"surface": "discord", "channel": "55", "starter_channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["111"])
        w.thread = [_dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")]
        sent = [surfaces.Sent(False, why="Operation cannot be performed on an archived thread", refusal="text"),
                surfaces.Sent(True, "300", "discord:111/300", "2026-10-20T10:00:00Z")]

        def posting(relay: str, thread: state.Thread, text: str) -> surfaces.Sent:
            w.posts.append((relay, thread, text))
            return sent.pop(0)
        with mock.patch.object(surfaces, "post", posting):
            self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "posted")
        self.assertEqual([t.get("channel") for _, t, _ in w.posts], ["55", "111"])


class PartialReads(unittest.TestCase):
    # Owner decision: a question keeps its last known state whenever any of
    # its places was not read; a question asked in a thread since deleted
    # leaves the queue with a notice, and nothing is posted.
    def answered_starter(self, w: World) -> None:
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_at="2026-10-20T09:00:00.000000+00:00", status="answered",
                   thread={"surface": "discord", "channel": "55", "starter_channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["111"])

    def poll_with(self, error: str | None, listed: list[str], channel_msgs: list[Any],
                  thread_msgs: list[Any] | None = None) -> dict[str, Any]:
        from unittest import mock

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            if cid != "111":
                return []
            if where is None:
                return channel_msgs
            return error if error is not None else (thread_msgs or [])

        def threads_of(relay_: str, cid: str) -> list[str]:
            return listed if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of):
            return poll()

    def test_an_answered_starter_stays_answered_when_its_thread_fails(self) -> None:
        # @scenario answer-service: A question keeps its state while one of its places goes unread
        w = World(self)
        self.answered_starter(w)
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")
        self.poll_with("Missing Access", ["55"], [q])
        self.assertEqual(w.rec("discord:12").get("status"), "answered")

    def test_an_answered_starter_stays_answered_when_its_thread_is_not_read(self) -> None:
        w = World(self)
        self.answered_starter(w)
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")
        self.poll_with(None, [], [q])
        self.assertEqual(w.rec("discord:12").get("status"), "answered")

    def test_a_stuck_answered_starter_stays_answered(self) -> None:
        w = World(self)
        self.answered_starter(w)
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")
        for _ in range(4):
            self.poll_with("Missing Access", ["55"], [q])
        self.assertEqual(w.rec("discord:12").get("status"), "answered")

    def test_a_thread_without_access_is_told_after_three_polls(self) -> None:
        w = World(self)
        w.lock()
        w.question("discord:30", surface="discord", url="discord:55/30", re_url="discord:55/30",
                   asked_at="2026-10-20T09:00:00.000000+00:00", status="open",
                   thread={"surface": "discord", "channel": "55", "message": "30"}, channel_key="discord:111")
        outs = [self.poll_with("Missing Access", ["55"], []) for _ in range(3)]
        self.assertTrue(any("3 polls in a row" in n["text"] for n in outs[2].get("notices", [])))

    def test_a_question_in_a_deleted_thread_leaves_the_queue(self) -> None:
        # @scenario answer-service: A deleted thread's question leaves with a notice
        w = World(self)
        w.lock()
        w.question("discord:30", surface="discord", url="discord:55/30", re_url="discord:55/30",
                   asked_at="2026-10-20T09:00:00.000000+00:00", status="pending",
                   thread={"surface": "discord", "channel": "55", "message": "30"}, channel_key="discord:111")
        store = state.load()
        store.setdefault("pending", {})["discord:30"] = cast(Any, {"question": "discord:30", "text": "Yes", "why": "x",
                                                                   "returns": "poll"})
        state.save(store)
        out = self.poll_with("thread 55 not found", ["55"], [])
        s = state.load()
        self.assertEqual(state.questions(s)["discord:30"].get("status"), "closed")
        self.assertNotIn("discord:30", s.get("pending", {}))
        self.assertTrue(any("thread was deleted" in n["text"] for n in out.get("notices", [])))
        self.assertEqual(w.posts, [])

    def test_a_new_starter_whose_thread_is_gone_is_homed_in_the_channel(self) -> None:
        w = World(self)
        w.lock()
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")
        self.poll_with("thread 55 not found", ["55"], [q])
        t = w.rec("discord:12").get("thread", {})
        self.assertEqual((t.get("channel"), t.get("starter_channel")), ("111", None))


class MutationGaps(unittest.TestCase):
    def test_a_reply_only_in_the_channel_holds_a_starters_post(self) -> None:
        # @scenario answer-service: A thread closed to the relay gets its post in the channel
        # The scenario's reading side: replies are read in the channel too,
        # so a reply there holds the post. The post's move to the channel is
        # checked by test_a_refused_thread_post_goes_to_the_channel.
        from test_relay import post, preview
        w = World(self)
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_at="2026-10-20T09:00:00.000000+00:00",
                   thread={"surface": "discord", "channel": "55", "starter_channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["111"])
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")
        d = surfaces._discord_msg  # pyright: ignore[reportPrivateUsage]
        reply = d({"messageId": "13", "timestamp": "2026-10-20T09:01:00.000000+00:00", "author": "sam",
                   "authorId": "sam", "bot": False, "content": "wait, it breaks v2", "replyTo": "12"}, "111")
        w.threads_by_channel = {"55": [q], "111": [q, reply]}
        self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "held")

    def stuck_channel(self, w: World, retry_at: str, extra: dict[str, Any] | None = None) -> list[str | None]:
        from unittest import mock
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_at="2026-10-20T09:00:00.000000+00:00", status="open",
                   thread={"surface": "discord", "channel": "111", "message": "12"}, channel_key="discord:111")
        store = state.load()
        store["stuck"] = {"discord:111/55": {"repository": "discord:111", "number": 55, "failures": 3,
                                             "retry_at": retry_at}, **(extra or {})}
        state.save(store)
        reads: list[str | None] = []

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            if cid == "111":
                reads.append(where)
            return []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", no_threads):
            poll()
        return reads

    def test_a_stuck_thread_due_exactly_now_is_retried(self) -> None:
        w = World(self)
        self.assertIn("55", self.stuck_channel(w, state.iso(w.now)))

    def test_only_this_channels_due_threads_are_read(self) -> None:
        w = World(self)
        reads = self.stuck_channel(w, state.iso(w.now + datetime.timedelta(hours=1)), {
            "o/zzz#7": {"repository": "o/zzz", "number": 7, "failures": 3, "retry_at": state.iso(w.now)},
            "discord:111/66": {"repository": "discord:111", "number": 66, "failures": 1, "retry_at": None}})
        # Thread 66, not yet stuck, is read at each poll.
        self.assertEqual(reads, [None, "66"])

    def test_the_channel_is_never_read_as_its_own_thread(self) -> None:
        from unittest import mock
        w = World(self)
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_at="2026-10-20T09:00:00.000000+00:00", status="open",
                   thread={"surface": "discord", "channel": "55", "starter_channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["111", ""])
        reads: list[str | None] = []

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            if cid == "111":
                reads.append(where)
            return []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", no_threads):
            poll()
        self.assertEqual(reads, [None, "55"])

    def test_a_new_starter_whose_thread_fails_is_recorded_from_the_channel(self) -> None:
        # Owner decision: the record is the truth, so a question is recorded
        # from the copy read; its thread's messages come when it is read.
        from unittest import mock
        w = World(self)
        w.lock()
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            return ("cannot reach Discord: timed out" if where == "55" else [q]) if cid == "111" else []

        def threads_of(relay_: str, cid: str) -> list[str]:
            return ["55"] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of):
            poll()
        t = w.rec("discord:12").get("thread", {})
        self.assertEqual((t.get("channel"), t.get("starter_channel")), ("55", "111"))


class Found8(unittest.TestCase):
    def test_a_relay_post_in_a_messages_own_thread_answers_it(self) -> None:
        # The relay posts in a message's own thread with no Re line and no
        # reply, so the post names the thread's starter by where it is.
        from unittest import mock
        w = World(self)
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_at="2026-10-20T09:00:00.000000+00:00", status="answered",
                   thread={"surface": "discord", "channel": "55", "starter_channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["111"])
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        state.save(store)
        q_ch = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")
        q_th = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "55", thread="55")
        d = surfaces._discord_msg  # pyright: ignore[reportPrivateUsage]
        answer = d({"messageId": "300", "timestamp": "2026-10-20T10:00:00.000000+00:00", "author": "dbot",
                    "authorId": "800", "bot": True, "content": "User says: Yes"}, "55")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            return ([q_th, answer] if where == "55" else [q_ch]) if cid == "111" else []

        def threads_of(relay_: str, cid: str) -> list[str]:
            return ["55"] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of):
            poll()
        self.assertEqual(w.rec("discord:12").get("status"), "answered")

    def test_a_post_in_a_long_thread_still_answers_its_starter(self) -> None:
        # A thread read holds only its latest messages, so the starter's own
        # copy can be gone from it while its relay post is still there.
        from unittest import mock
        w = World(self)
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_at="2026-10-20T09:00:00.000000+00:00", status="answered",
                   thread={"surface": "discord", "channel": "55", "starter_channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["111"])
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        state.save(store)
        q_ch = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")
        d = surfaces._discord_msg  # pyright: ignore[reportPrivateUsage]
        answer = d({"messageId": "300", "timestamp": "2026-10-20T10:00:00.000000+00:00", "author": "dbot",
                    "authorId": "800", "bot": True, "content": "User says: Yes"}, "55")
        chatter = [_dm(str(400 + i), "sam", "ok", f"2026-10-20T10:0{i + 1}:00.000000+00:00", "55") for i in range(3)]

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            return ([answer, *chatter] if where == "55" else [q_ch]) if cid == "111" else []

        def threads_of(relay_: str, cid: str) -> list[str]:
            return ["55"] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of):
            poll()
        self.assertEqual(w.rec("discord:12").get("status"), "answered")


class RecordModel(unittest.TestCase):
    # Owner decision: for Discord the stored record is the truth. A poll adds
    # only messages newer than the last one seen in each place; the service
    # records its own relay posts when it makes them.
    def starter(self, w: World, **extra: Any) -> None:
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_by="maya", asked_at="2026-10-20T09:00:00.000000+00:00",
                   thread={"surface": "discord", "channel": "55", "starter_channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["111"], **extra)
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        state.save(store)

    def polls(self, channel: list[Any], thread: list[Any], page: list[Any] | None = None) -> list[str]:
        from unittest import mock
        befores: list[str] = []

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            return (thread if where == "55" else channel) if cid == "111" else []

        def older(relay_: str, cid: str, where: str | None, before: str) -> list[Any] | str:
            befores.append(before)
            return page or []

        def threads_of(relay_: str, cid: str) -> list[str]:
            return ["55"] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_page", older), \
                mock.patch.object(surfaces, "discord_threads", threads_of):
            poll()
        return befores

    def test_a_message_already_read_changes_nothing(self) -> None:
        w = World(self)
        w.lock()
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111")
        self.polls([q], [])
        self.assertEqual(state.load().get("discord_seen", {}).get("111"), "12")
        store = state.load()
        state.settle(store, "discord:12", "closed")
        state.save(store)
        self.polls([q], [])
        self.assertEqual(w.rec("discord:12").get("status"), "closed")

    def test_a_long_gap_is_read_back_to_the_last_message_seen(self) -> None:
        w = World(self)
        w.lock()
        store = state.load()
        store["discord_seen"] = {"111": "100"}
        state.save(store)
        latest = [_dm(str(200 + i), "sam", "ok", f"2026-10-20T10:{i // 60:02d}:{i % 60:02d}.000000+00:00", "111")
                  for i in range(100)]
        q = _dm("150", "maya", "<@900> ship it?", "2026-10-20T09:30:00.000000+00:00", "111")
        old = _dm("90", "maya", "<@900> old one?", "2026-10-20T09:00:00.000000+00:00", "111")
        befores = self.polls(paged(latest, "200"), [], paged([old, q], "90"))
        self.assertEqual(befores, ["200"])
        self.assertIn("discord:150", state.questions(state.load()))
        self.assertNotIn("discord:90", state.questions(state.load()))

    def test_an_active_thread_on_an_older_message_is_read(self) -> None:
        # @scenario answer-service: A thread started on an older message is read while active
        w = World(self)
        w.lock()
        store = state.load()
        store["discord_seen"] = {"111": "140"}
        state.save(store)
        # The thread's first message, 90, was deleted, so the read lists only the question.
        q = _dm("150", "maya", "<@900> ship it?", "2026-10-20T09:30:00.000000+00:00", "90")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return [q] if where == "90" else []

        def threads_of(relay_: str, cid: str) -> list[str]:
            return ["90"] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), \
                mock.patch.object(surfaces, "discord_threads", threads_of):
            poll()
        self.assertIn("discord:150", state.questions(state.load()))

    def test_a_thread_archived_after_a_failed_read_is_read_again(self) -> None:
        # @scenario answer-service: A thread whose read failed is read at the next poll
        w = World(self)
        w.lock()
        store = state.load()
        store["discord_seen"] = {"111": "140"}
        state.save(store)
        q = _dm("150", "maya", "<@900> ship it?", "2026-10-20T09:30:00.000000+00:00", "90")
        polls: list[int] = [0]

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any] | str:
            return [] if where != "90" else "timed out" if polls[0] == 0 else [q]

        def threads_of(relay_: str, cid: str) -> list[str]:
            return ["90"] if cid == "111" and polls[0] == 0 else []
        with mock.patch.object(surfaces, "discord_read", read), \
                mock.patch.object(surfaces, "discord_threads", threads_of):
            poll()
            polls[0] = 1
            poll()
        self.assertIn("discord:150", state.questions(state.load()))

    def test_threads_started_on_the_latest_page_are_read(self) -> None:
        w = World(self)
        w.lock()
        store = state.load()
        store["discord_seen"] = {"111": "100"}
        state.save(store)
        # The thread's starter was seen before, and Discord lists no active thread.
        starter = {**_dm("90", "sam", "release notes", "2026-10-20T08:00:00.000000+00:00", "111"), "thread": "90"}
        q = _dm("150", "maya", "<@900> ship it?", "2026-10-20T09:30:00.000000+00:00", "90")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return {None: [starter] if cid == "111" else [], "90": [q]}[where]
        with mock.patch.object(surfaces, "discord_read", read), \
                mock.patch.object(surfaces, "discord_threads", no_threads):
            poll()
        self.assertIn("discord:150", state.questions(state.load()))

    def test_a_failed_list_of_active_threads_is_told_and_stops_nothing_else(self) -> None:
        # @scenario answer-service: Active threads that cannot be listed are told
        w = World(self)
        w.lock()
        q = _dm("150", "maya", "<@900> ship it?", "2026-10-20T09:30:00.000000+00:00", "111")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return [q] if cid == "111" else []

        def threads_of(relay_: str, cid: str) -> list[str] | str:
            return "Missing Access" if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), \
                mock.patch.object(surfaces, "discord_threads", threads_of):
            out = poll()
        self.assertIn("discord:150", state.questions(state.load()))
        self.assertEqual([n["kind"] for n in out["notices"] if "active threads" in n["text"]
                          and "Missing Access" in n["text"]], ["check-failed"])
        self.assertNotIn("discord:111", state.load().get("last_poll", {}))

    def test_a_page_with_items_left_out_is_not_taken_for_the_last(self) -> None:
        # @scenario answer-service: A Discord page with unreadable items is not the last
        w = World(self)
        w.lock()
        store = state.load()
        store["discord_seen"] = {"111": "100"}
        state.save(store)
        late = _dm("260", "sam", "ok", "2026-10-20T10:00:00.000000+00:00", "111")
        q = _dm("150", "maya", "<@900> ship it?", "2026-10-20T09:30:00.000000+00:00", "111")
        # 99 of the latest page's 100 items are "joined" notices, and so are
        # all 100 of the next page's.
        pages = {"200": paged([], "160"), "160": paged([q], "90")}

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return paged([late], "200") if cid == "111" else []

        def older(relay_: str, cid: str, where: str | None, before: str) -> list[Any]:
            return pages[before]
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_page", older), \
                mock.patch.object(surfaces, "discord_threads", no_threads):
            poll()
        self.assertIn("discord:150", state.questions(state.load()))

    def test_a_place_with_only_items_left_out_is_read_once(self) -> None:
        # @scenario answer-service: A Discord gap over 1,000 messages is cut with a notice
        w = World(self)
        w.lock()
        store = state.load()
        store["discord_seen"] = {"111": "800"}
        state.save(store)

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            page = paged([], "1901")
            page.newest = "2000"
            return page if cid == "111" else []

        def older(relay_: str, cid: str, where: str | None, before: str) -> list[Any]:
            return paged([], str(int(before) - 100))
        told: list[int] = []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_page", older), \
                mock.patch.object(surfaces, "discord_threads", no_threads):
            for _ in range(2):
                told.append(len([n for n in poll()["notices"] if "not read" in n["text"]]))
        self.assertEqual(told, [1, 0])

    def test_a_first_read_stops_fourteen_days_back_though_every_item_is_left_out(self) -> None:
        # @scenario answer-service: A new channel is read from 14 days back
        w = World(self)
        w.lock()

        def made(at: datetime.datetime) -> str:
            return str((int(at.timestamp() * 1000) - 1420070400000) << 22)

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return paged([], made(w.now - datetime.timedelta(days=13))) if cid == "111" else []
        befores: list[str] = []

        def older(relay_: str, cid: str, where: str | None, before: str) -> list[Any]:
            befores.append(before)
            return paged([], made(w.now - datetime.timedelta(days=15)))
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_page", older), \
                mock.patch.object(surfaces, "discord_threads", no_threads):
            out = poll()
        self.assertEqual(len(befores), 1)
        self.assertFalse([n for n in out["notices"] if "not read" in n["text"]])

    def test_another_machines_post_is_recorded_and_edited_where_it_is(self) -> None:
        w = World(self)
        self.starter(w, status="open")
        d = surfaces._discord_msg  # pyright: ignore[reportPrivateUsage]
        answer = d({"messageId": "300", "timestamp": "2026-10-20T10:00:00.000000+00:00", "author": "dbot",
                    "authorId": "800", "bot": True, "content": "User says: Yes"}, "55")
        self.polls([], [answer])
        store = state.load()
        self.assertEqual(state.questions(store)["discord:12"].get("status"), "answered")
        self.assertEqual(store.get("discord_posts", {})["300"]["place"], "55")
        from service import relay
        found = relay.find_post(store, state.questions(store)["discord:12"], config.load())
        self.assertEqual((found or {}).get("channel"), "55")

    def test_this_machines_post_is_recorded_when_made(self) -> None:
        from test_relay import post, preview
        w = World(self)
        self.starter(w, status="open")
        w.sent = surfaces.Sent(True, "300", "discord:55/300", "2026-10-20T10:00:00Z")
        self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "posted")
        kept = state.load().get("discord_posts", {})["300"]
        self.assertEqual((kept["question"], kept["prefix"], kept["place"]), ("discord:12", "User says: ", "55"))

    def test_a_plain_reply_a_poll_read_holds_the_next_post(self) -> None:
        from test_relay import post, preview
        w = World(self)
        self.starter(w, status="open")
        reply = _dm("13", "sam", "wait, it breaks v2", "2026-10-20T09:01:00.000000+00:00", "55")
        self.polls([], [reply])
        store = state.load()
        store["screen"] = "discord:12"
        state.save(store)
        self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "held")
        self.assertEqual([r["url"] for r in w.rec("discord:12").get("replies", [])], [reply["url"]])

    def after_automatic(self, other_at: str) -> bool:
        from service import relay
        w = World(self)
        self.starter(w, status="answered",
                     answered_at="2026-10-20T09:20:00.000000+00:00",
                     replies=[{"author": "maya", "text": "main", "at": "2026-10-20T09:20:00.000000+00:00",
                               "url": "discord:55/21"}])
        store = state.load()
        store["discord_posts"] = {
            "290": {"question": "discord:12", "prefix": "User says: ", "at": other_at, "place": "55",
                    "url": "discord:55/290", "text": "User says: Yes"},
            "300": {"question": "discord:12", "prefix": "Recorded answer: ", "at": "2026-10-20T10:00:00Z",
                    "place": "55", "url": "discord:55/300", "text": "Recorded answer: yes"}}
        rec = state.questions(store)["discord:12"]
        deleted = relay._after_automatic(store, rec, config.load(),  # pyright: ignore[reportPrivateUsage]
                                         surfaces.Sent(True, "300", "discord:55/300", "2026-10-20T10:00:00Z"),
                                         rec.get("thread", {}))
        return deleted

    def test_a_post_older_than_the_askers_last_answer_deletes_nothing(self) -> None:
        self.assertFalse(self.after_automatic("2026-10-20T09:10:00.000000+00:00"))

    def test_a_post_after_the_askers_last_answer_deletes_the_automatic_post(self) -> None:
        self.assertTrue(self.after_automatic("2026-10-20T09:30:00.000000+00:00"))


class Found9(unittest.TestCase):
    def patched(self, read: Any, threads_of: Any = no_threads, page: Any = None) -> list[Any]:
        from unittest import mock

        def no_page(relay_: str, cid: str, where: str | None, before: str) -> list[Any]:
            return []
        ps = [mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of),
              mock.patch.object(surfaces, "discord_page", page or no_page)]
        for p in ps:
            p.start()
            self.addCleanup(p.stop)
        return ps

    def channel_question(self, w: World, **extra: Any) -> None:
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_by="maya", asked_at="2026-10-20T09:00:00.000000+00:00",
                   thread={"surface": "discord", "channel": "111", "message": "12"},
                   channel_key="discord:111", **extra)
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        store["discord_seen"] = {"111": "12"}
        state.save(store)

    def other_post(self, prefix: str) -> Any:
        return surfaces._discord_msg(  # pyright: ignore[reportPrivateUsage]
            {"messageId": "300", "timestamp": "2026-10-20T10:00:00.000000+00:00", "author": "dbot",
             "authorId": "800", "bot": True, "content": f"{prefix}yes\n\nRe: discord:111/12", "replyTo": "12"}, "111")

    def test_a_quiet_channel_is_read_from_fourteen_days_back_only(self) -> None:
        w = World(self)
        w.lock()
        old = _dm("12", "maya", "<@900> ancient?", "2026-06-01T09:00:00.000000+00:00", "111")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return [old] if cid == "111" else []
        self.patched(read)
        poll()
        poll()
        self.assertNotIn("discord:12", state.questions(state.load()))

    def test_another_machines_recorded_answer_settles_the_question(self) -> None:
        w = World(self)
        self.channel_question(w, status="open")
        post_msg = self.other_post("Recorded answer: ")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return [post_msg] if cid == "111" else []
        self.patched(read)
        poll()
        self.assertEqual(w.rec("discord:12").get("status"), "answered")

    def test_a_recorded_answer_since_the_poll_stops_the_post(self) -> None:
        from test_relay import post, preview
        w = World(self)
        self.channel_question(w, status="open")
        w.thread = [_dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111"),
                    self.other_post("Recorded answer: ")]
        self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "held")
        self.assertEqual(w.posts, [])

    def test_a_question_answered_elsewhere_while_judged_is_answered(self) -> None:
        w = World(self)
        self.channel_question(w, status="judging")
        store = state.load()
        store["judge"] = [{"message": "discord:12", "turn": 1}]
        state.save(store)
        answer = self.other_post("User says: ")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return [answer] if cid == "111" else []
        self.patched(read)
        poll()
        # Its judging turn runs on; the answer is taken when judging ends.
        store = state.load()
        self.assertEqual(store.get("judge", []), [{"message": "discord:12", "turn": 1}])
        from service import judge
        rec = state.questions(store)["discord:12"]
        self.assertEqual(judge._decide(store, config.load(), rec), [])  # pyright: ignore[reportPrivateUsage]
        self.assertEqual(rec.get("status"), "answered")

    def test_a_recorded_answer_stops_a_returned_pending_answer(self) -> None:
        from test_relay import post, preview
        w = World(self)
        self.channel_question(w, status="open")
        store = state.load()
        store["discord_posts"] = {"300": {"question": "discord:12", "prefix": "User says: ",
                                          "at": "2026-10-20T10:00:00.000000+00:00", "place": "111",
                                          "url": "discord:111/300", "text": "User says: yes"}}
        store["discord_seen"] = {"111": "300"}
        state.save(store)
        self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "held")
        self.assertEqual(w.posts, [])

    def stuck_starter(self, w: World, why: str, screen: str = "discord:12") -> None:
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_by="maya", asked_at="2026-10-20T09:00:00.000000+00:00",
                   thread={"surface": "discord", "channel": "55", "starter_channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["111"])
        w.question("discord:13", surface="discord", url="discord:111/13", re_url="discord:111/13",
                   asked_by="maya", asked_at="2026-10-20T09:01:00.000000+00:00",
                   thread={"surface": "discord", "channel": "111", "message": "13"}, channel_key="discord:111")
        store = state.load()
        store["stuck"] = {"discord:111/55": {"repository": "discord:111", "number": 55, "failures": 3,
                                             "retry_at": state.iso(w.now + datetime.timedelta(minutes=30))}}
        store["screen"] = screen
        state.save(store)
        w.threads_by_channel = {"55": cast(Any, why),
                                "111": [_dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00",
                                            "111", thread="55")]}
        w.sent = surfaces.Sent(True, "301", "discord:111/301", "2026-10-20T10:01:00Z")

    def test_a_stuck_threads_answer_is_kept(self) -> None:
        # @scenario answer-service: A stuck thread's answer is kept until a poll reads the thread
        from test_relay import post, preview
        for why in ("cannot reach Discord: timed out", "Missing Access"):
            with self.subTest(why):
                w = World(self)
                self.stuck_starter(w, why)
                self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "failed")
                self.assertEqual((w.posts, state.load().get("pending", {})["discord:12"]["returns"]), ([], "poll"))

    def test_a_refused_thread_that_is_not_stuck_gets_its_post_in_the_channel(self) -> None:
        # @scenario answer-service: A thread closed to the relay gets its post in the channel
        from test_relay import post, preview
        for failed in (False, True):
            with self.subTest(failed):
                w = World(self)
                self.stuck_starter(w, "Missing Access")
                store = state.load()
                store["stuck"] = {"discord:111/55": {"repository": "discord:111", "number": 55, "failures": 1,
                                                     "retry_at": None}} if failed else {}
                state.save(store)
                self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "posted")

    def test_an_unreadable_channel_holds_a_threads_post(self) -> None:
        # @scenario answer-service: A failed fetch stops the post
        from test_relay import post, preview
        w = World(self)
        self.stuck_starter(w, "")
        w.threads_by_channel = {"55": [], "111": cast(Any, "Missing Access")}
        self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "failed")

    def test_a_stuck_thread_holds_no_other_questions_post(self) -> None:
        # @scenario answer-service: A stuck thread holds no other question's post
        from test_relay import post, preview
        w = World(self)
        self.stuck_starter(w, "cannot reach Discord: timed out", "discord:13")
        self.assertEqual(post(preview(qid="discord:13", text="Yes"))["status"], "posted")

    def test_a_stuck_thread_holds_no_edit_in_its_channel(self) -> None:
        # @scenario answer-service: A stuck thread holds no edit in its channel
        from test_relay import post, preview
        w = World(self)
        self.stuck_starter(w, "cannot reach Discord: timed out")
        store = state.load()
        store["relay_posts"] = {"discord:12": {"question": "discord:12", "surface": "discord", "id": "301",
                                               "url": "discord:111/301", "text": "User says: Yes", "channel": "111"}}
        state.questions(store)["discord:12"]["status"] = "answered"
        state.save(store)
        # A new post is held, whatever is already in the channel.
        self.assertEqual(post(preview("ask", qid="discord:12", text="which?"))["status"], "failed")
        self.assertEqual(post(preview("edit", qid="discord:12", text="No"))["status"], "posted")
        store = state.load()
        self.assertEqual(store.get("relay_posts", {})["discord:12"]["text"], "User says: No")
        # So is the edit of a post in the stuck thread.
        store.get("relay_posts", {})["discord:12"]["channel"] = "55"
        state.save(store)
        self.assertEqual(post(preview("edit", qid="discord:12", text="Maybe"))["status"], "failed")

    def test_a_stuck_thread_gets_no_clarifying_question(self) -> None:
        # @scenario answer-service: A stuck thread's answer is kept until a poll reads the thread
        from test_relay import post, preview
        w = World(self)
        self.stuck_starter(w, "Missing Access")
        self.assertEqual((post(preview("ask", qid="discord:12", text="which?"))["status"], w.posts), ("failed", []))

    def test_a_stuck_thread_that_reads_again_takes_the_post(self) -> None:
        # @scenario answer-service: A stuck thread takes a post once it can be read
        from test_relay import post, preview
        w = World(self)
        self.stuck_starter(w, "")
        w.threads_by_channel["55"] = []
        self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "posted")
        self.assertEqual([t.get("channel") for _, t, _ in w.posts], ["55"])

    def test_a_gap_too_long_to_read_is_told(self) -> None:
        # @scenario answer-service: A Discord gap over 1,000 messages is cut with a notice
        w = World(self)
        w.lock()
        store = state.load()
        store["discord_seen"] = {"111": "100"}
        state.save(store)

        def page_of(top: int) -> list[Any]:
            return [_dm(str(top - 99 + i), "sam", "ok", "2026-10-20T09:30:00.000000+00:00", "111") for i in range(100)]

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return paged(page_of(2499), "2400") if cid == "111" else []

        def older(relay_: str, cid: str, where: str | None, before: str) -> list[Any]:
            befores.append(before)
            # One message of every older page is an item discord-bot leaves out.
            return paged(page_of(int(before) - 1)[1:], str(int(before) - 100))
        befores: list[str] = []
        self.patched(read, page=older)
        out = poll()
        self.assertEqual(len(befores), 9)
        self.assertEqual(state.load().get("discord_seen", {})["111"], "2499")
        self.assertTrue(any("111" in n["text"] and "not read" in n["text"] for n in out.get("notices", [])))

    def test_a_new_thread_is_read_from_fourteen_days_back_only(self) -> None:
        w = World(self)
        w.lock()
        starter = _dm("500", "sam", "see thread", "2026-10-19T09:00:00.000000+00:00", "111", thread="55")
        old = _dm("60", "maya", "<@900> from June?", "2026-06-01T09:00:00.000000+00:00", "55")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return ([old] if where == "55" else [starter]) if cid == "111" else []

        def threads_of(relay_: str, cid: str) -> list[str]:
            return ["55"] if cid == "111" else []
        self.patched(read, threads_of)
        poll()
        self.assertNotIn("discord:60", state.questions(state.load()))


class RelayGaps(unittest.TestCase):
    def channel_question(self, w: World, **extra: Any) -> None:
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_by="maya", asked_at="2026-10-20T09:00:00.000000+00:00",
                   thread={"surface": "discord", "channel": "111", "message": "12"},
                   channel_key="discord:111", **extra)
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        store["discord_seen"] = {"111": "12"}
        state.save(store)

    def relay_msg(self, mid: str, at: str, prefix: str = "User says: ") -> Any:
        return surfaces._discord_msg(  # pyright: ignore[reportPrivateUsage]
            {"messageId": mid, "timestamp": at, "author": "dbot", "authorId": "800", "bot": True,
             "content": f"{prefix}yes\n\nRe: discord:111/12", "replyTo": "12"}, "111")

    def test_a_full_page_is_read_back_before_a_post(self) -> None:
        # @scenario answer-service: A Discord page with unreadable items is not the last
        from unittest import mock
        from test_relay import post, preview
        w = World(self)
        self.channel_question(w, status="open")
        # One of the latest page's 100 items is left out, as a "joined" notice is.
        w.thread = paged([_dm(str(1001 + i), "sam", "ok", "2026-10-20T10:30:00.000000+00:00", "111")
                          for i in range(99)], "1000")
        older = self.relay_msg("500", "2026-10-20T10:00:00.000000+00:00")
        asked: list[tuple[str | None, str]] = []

        def page(relay_: str, cid: str, where: str | None, before: str) -> list[Any]:
            asked.append((where, before))
            return [older] if before == "1000" else []
        def latest(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return w.thread
        with mock.patch.object(surfaces, "discord_read", latest), mock.patch.object(surfaces, "discord_page", page):
            self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "held")
        self.assertIn((None, "1000"), asked)

    def test_another_machines_post_since_the_poll_deletes_the_automatic_post(self) -> None:
        from service import relay
        w = World(self)
        self.channel_question(w, status="answered")
        w.thread = [self.relay_msg("290", "2026-10-20T09:59:00.000000+00:00")]
        store = state.load()
        rec = state.questions(store)["discord:12"]
        self.assertTrue(relay._after_automatic(  # pyright: ignore[reportPrivateUsage]
            store, rec, config.load(), surfaces.Sent(True, "300", "discord:111/300", "2026-10-20T10:00:00Z"),
            rec.get("thread", {})))

    def after(self, other_at: str, other_id: str) -> bool:
        from service import relay
        w = World(self)
        self.channel_question(w, status="answered",
                              answered_at="2026-10-20T09:20:00.000000+00:00",
                     replies=[{"author": "maya", "text": "main", "at": "2026-10-20T09:20:00.000000+00:00",
                                        "url": "discord:111/21"}])
        store = state.load()
        store["discord_posts"] = {other_id: {"question": "discord:12", "prefix": "User says: ", "at": other_at,
                                             "place": "111", "url": f"discord:111/{other_id}",
                                             "text": "User says: Yes"}}
        rec = state.questions(store)["discord:12"]
        return relay._after_automatic(  # pyright: ignore[reportPrivateUsage]
            store, rec, config.load(), surfaces.Sent(True, "300", "discord:111/300", "2026-10-20T10:00:00Z"),
            rec.get("thread", {}))

    def test_a_post_at_the_askers_answer_time_deletes_nothing(self) -> None:
        self.assertFalse(self.after("2026-10-20T09:20:00.000000+00:00", "290"))

    def test_a_post_at_the_same_time_counts_only_with_an_earlier_id(self) -> None:
        self.assertFalse(self.after("2026-10-20T10:00:00Z", "310"))


class SourceGaps(unittest.TestCase):
    def channel_question(self, w: World, **extra: Any) -> None:
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_by="maya", asked_at="2026-10-20T09:00:00.000000+00:00", asker_id="501",
                   thread={"surface": "discord", "channel": "111", "message": "12"},
                   channel_key="discord:111", **extra)
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        store["discord_seen"] = {"111": "12"}
        state.save(store)

    def poll_channel(self, msgs: list[Any], page: Any = None) -> list[str]:
        from unittest import mock
        befores: list[str] = []

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return msgs if cid == "111" else []

        def older(relay_: str, cid: str, where: str | None, before: str) -> list[Any]:
            befores.append(before)
            return page(before) if page else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_page", older), \
                mock.patch.object(surfaces, "discord_threads", no_threads):
            poll()
        return befores

    def d(self, mid: str, author: str, aid: str, text: str, reply_to: str | None = None, bot: bool = False) -> Any:
        m: dict[str, Any] = {"messageId": mid, "timestamp": f"2026-10-20T10:{int(mid) % 60:02d}:00.000000+00:00",
                             "author": author, "authorId": aid, "bot": bot, "content": text}
        if reply_to:
            m["replyTo"] = reply_to
        return surfaces._discord_msg(m, "111")  # pyright: ignore[reportPrivateUsage]

    def test_a_read_stops_at_the_last_message_seen(self) -> None:
        w = World(self)
        w.lock()
        store = state.load()
        store["discord_seen"] = {"111": "100"}
        state.save(store)
        page = paged([self.d(str(100 + i), "sam", "sam", "ok") for i in range(100)], "100")
        def nothing(before: str) -> list[Any]:
            return []
        self.assertEqual(self.poll_channel(page, nothing), [])

    def test_an_edit_or_deletion_of_a_message_already_read_changes_nothing(self) -> None:
        # @scenario answer-service: Editing or deleting a Discord message leaves its question alone
        w = World(self)
        self.channel_question(w, status="open")
        before = w.rec("discord:12")
        self.poll_channel([self.d("12", "maya", "501", "<@900> never mind, ship Friday?")])
        self.assertEqual(w.rec("discord:12"), before)
        self.poll_channel([])
        self.assertEqual(w.rec("discord:12"), before)

    def test_the_last_message_seen_is_not_taken_again(self) -> None:
        w = World(self)
        self.channel_question(w, status="open")
        reply = self.d("13", "sam", "sam", "wait")
        self.poll_channel([reply])
        store = state.load()
        state.questions(store)["discord:12"]["thread_replies"] = []
        state.save(store)
        self.poll_channel([reply])
        self.assertEqual(w.rec("discord:12").get("thread_replies", []), [])

    def test_another_machines_reply_without_a_re_line_settles_the_question(self) -> None:
        w = World(self)
        self.channel_question(w, status="open")
        self.poll_channel([self.d("300", "dbot", "800", "User says: yes", reply_to="12", bot=True)])
        self.assertEqual(w.rec("discord:12").get("status"), "answered")

    def test_another_account_with_the_relays_name_is_not_the_relay(self) -> None:
        # @scenario answer-service: A Discord account with the relay's name is not the relay
        for bot in (True, False):
            with self.subTest(bot=bot):
                w = World(self)
                self.channel_question(w, status="open")
                store = state.load()
                store.setdefault("relay_accounts", {})["discord"] = "dbot"
                state.save(store)
                self.poll_channel([self.d("300", "dbot", "555", "User says: yes", reply_to="12", bot=bot)])
                self.assertEqual(w.rec("discord:12").get("status"), "open")

    def test_another_machines_post_leaves_an_ignored_question_ignored(self) -> None:
        # @scenario answer-service: Another machine's relay post leaves an ignored question ignored
        # Post 20 is another machine's: this machine has no record of making it.
        w = World(self)
        self.channel_question(w, status="ignored")
        asks = self.d("20", "dbot", "800", "User asks: which branch?", reply_to="12", bot=True)
        self.poll_channel([asks])
        self.assertEqual(w.rec("discord:12").get("status"), "ignored")
        self.poll_channel([asks, self.d("21", "maya", "501", "main", reply_to="20")])
        self.assertEqual(w.rec("discord:12").get("status"), "ignored")
        self.assertNotIn("discord:21", state.questions(state.load()))

    def test_another_machines_post_leaves_an_ignored_github_question_ignored(self) -> None:
        # @scenario answer-service: Another machine's relay post leaves an ignored question ignored
        w = World(self, GH_ONLY)
        w.lock()
        w.question(asked_by="maya", agent=False, asker="person", status="ignored")
        url = "https://github.com/o/api/issues/7"
        msgs = [msg("desc", "bob", "x", kind="description"), msg("11", "maya", "@adam thanks?", "2026-10-20T09:00:00Z"),
                msg("12", "answers[bot]", f"User asks: which branch?\n\nRe: {url}#issuecomment-11",
                    "2026-10-20T09:10:00Z", bot=True)]
        w.gh_answers["issues?state=all"] = surfaces.GhAnswer(200, None, [{"url": "x/7", "updated_at": "2026-10-20T09:20:00Z"}])
        for more in ([], [msg("13", "maya", "main", "2026-10-20T09:20:00Z")]):
            msgs += more
            w.items[7] = surfaces.Item("github:o/api#7", url, msgs, repository="o/api", number=7)
            poll()
            self.assertEqual(w.rec().get("status"), "ignored")

    def test_the_askers_answer_reopens_a_waiting_question(self) -> None:
        w = World(self)
        self.channel_question(w, status="waiting")
        store = state.load()
        store["discord_posts"] = {"20": {"mine": True, "question": "discord:12", "prefix": "User asks: ",
                                         "at": "2026-10-20T09:05:00.000000+00:00", "place": "111",
                                         "url": "discord:111/20", "text": "User asks: which branch?"}}
        state.save(store)
        self.poll_channel([self.d("21", "maya", "501", "main", reply_to="20")])
        self.assertEqual(w.rec("discord:12").get("status"), "open")

    def test_two_later_replies_both_hold_the_post(self) -> None:
        w = World(self)
        self.channel_question(w, status="open")
        self.poll_channel([self.d("13", "sam", "sam", "wait", reply_to="12"), self.d("14", "bob", "bob", "and v3", reply_to="12")])
        self.assertEqual(len(w.rec("discord:12").get("thread_replies", [])), 2)

    def test_a_reply_to_a_recorded_relay_post_reaches_the_person(self) -> None:
        w = World(self)
        self.channel_question(w, status="answered")
        store = state.load()
        store["discord_posts"] = {"20": {"mine": True, "question": "discord:12", "prefix": "User says: ",
                                         "at": "2026-10-20T09:05:00.000000+00:00", "place": "111",
                                         "url": "discord:111/20", "text": "User says: yes"}}
        state.save(store)
        self.poll_channel([self.d("21", "sam", "sam", "Does that cover v2?", reply_to="20")])
        self.assertIn("discord:21", state.questions(state.load()))


class Found10(unittest.TestCase):
    def test_a_thread_started_on_an_old_message_holds_and_takes_the_post(self) -> None:
        from unittest import mock
        from test_relay import post, preview
        w = World(self)
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_by="maya", asked_at="2026-10-20T09:00:00.000000+00:00",
                   thread={"surface": "discord", "channel": "111", "message": "12"}, channel_key="discord:111")
        store = state.load()
        store["discord_seen"] = {"111": "212"}
        state.save(store)
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")
        reply = _dm("300", "sam", "wait, it breaks v2", "2026-10-20T10:00:00.000000+00:00", "55")
        w.threads_by_channel = {"111": [], "55": [q, reply]}

        def page(relay_: str, cid: str, where: str | None, before: str) -> list[Any]:
            return [q] if before == "13" and where is None else []
        with mock.patch.object(surfaces, "discord_page", page):
            self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "held")
        t = w.rec("discord:12").get("thread", {})
        self.assertEqual((t.get("channel"), t.get("starter_channel")), ("55", "111"))

    def test_the_latest_answering_post_settles_the_question(self) -> None:
        from service import relay
        w = World(self)
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_by="maya", asked_at="2026-10-20T09:00:00.000000+00:00",
                   thread={"surface": "discord", "channel": "111", "message": "12"}, channel_key="discord:111")
        store = state.load()
        store["discord_posts"] = {
            "301": {"question": "discord:12", "prefix": "Inquisitor: ", "at": "2026-10-20T10:00:00.000000+00:00",
                    "place": "111", "url": "discord:111/301", "text": "Inquisitor: see the guide"},
            "300": {"question": "discord:12", "prefix": "User says: ", "at": "2026-10-20T10:05:00.000000+00:00",
                    "place": "111", "url": "discord:111/300", "text": "User says: yes"}}
        self.assertEqual(relay.latest_post(store, state.questions(store)["discord:12"]), "User says: ")


class Found11(unittest.TestCase):
    def channel_question(self, w: World, **extra: Any) -> None:
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_by="maya", asked_at="2026-10-20T09:00:00.000000+00:00",
                   thread={"surface": "discord", "channel": "111", "message": "12"}, channel_key="discord:111", **extra)

    def other(self, pid: str, prefix: str, at: str) -> state.DiscordPost:
        return {"question": "discord:12", "prefix": prefix, "at": at, "place": "111", "url": f"discord:111/{pid}",
                "text": prefix + "x"}

    def test_a_clarifying_question_asked_while_judged_leaves_it_waiting(self) -> None:
        from service import judge
        w = World(self)
        self.channel_question(w, status="judging")
        store = state.load()
        store["discord_posts"] = {"300": self.other("300", "User asks: ", "2026-10-20T10:00:00.000000+00:00")}
        rec = state.questions(store)["discord:12"]
        self.assertEqual(judge._decide(store, config.load(), rec), [])  # pyright: ignore[reportPrivateUsage]
        self.assertEqual(rec.get("status"), "waiting")

    def test_a_later_clarifying_question_wins_over_an_earlier_answer(self) -> None:
        from service import relay
        w = World(self)
        self.channel_question(w, status="open")
        store = state.load()
        store["discord_posts"] = {"300": self.other("300", "User says: ", "2026-10-20T10:00:00.000000+00:00"),
                                  "301": self.other("301", "User asks: ", "2026-10-20T10:05:00.000000+00:00")}
        self.assertEqual(relay.latest_post(store, state.questions(store)["discord:12"]), "User asks: ")

    def test_a_failed_look_at_the_questions_message_posts_nothing(self) -> None:
        from unittest import mock
        from test_relay import post, preview
        w = World(self)
        self.channel_question(w, status="open")

        def page(relay_: str, cid: str, where: str | None, before: str) -> list[Any] | str:
            return "cannot reach Discord: timed out"
        with mock.patch.object(surfaces, "discord_page", page):
            self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "failed")
        self.assertEqual(w.posts, [])
        self.assertEqual(state.load().get("pending", {})["discord:12"]["returns"], "poll")

    def test_a_deleted_automatic_post_takes_the_latest_earlier_post(self) -> None:
        from service import relay
        w = World(self)
        self.channel_question(w, status="answered")
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        store["discord_posts"] = {"290": self.other("290", "Inquisitor: ", "2026-10-20T09:58:00.000000+00:00"),
                                  "295": self.other("295", "User says: ", "2026-10-20T09:59:00.000000+00:00")}
        rec = state.questions(store)["discord:12"]
        self.assertTrue(relay._after_automatic(  # pyright: ignore[reportPrivateUsage]
            store, rec, config.load(), surfaces.Sent(True, "300", "discord:111/300", "2026-10-20T10:00:00Z"),
            rec.get("thread", {})))
        self.assertEqual(rec.get("status"), "answered")


class ChannelReplies(SourceGaps):
    # Owner decision: in a channel, a later message holds a post only if it
    # replies to the question's message or to a relay post about it, or
    # mentions the asker; in a thread, every message counts.
    def held(self, msg: Any) -> list[str]:
        w = World(self)
        self.channel_question(w, status="open")
        store = state.load()
        store["discord_posts"] = {"20": {"mine": True, "question": "discord:12", "prefix": "User says: ",
                                         "at": "2026-10-20T09:05:00.000000+00:00", "place": "111",
                                         "url": "discord:111/20", "text": "User says: yes"}}
        state.save(store)
        self.poll_channel([msg])
        return [r["url"] for r in w.rec("discord:12").get("thread_replies", [])]

    def test_a_plain_later_channel_message_holds_nothing(self) -> None:
        self.assertEqual(self.held(self.d("13", "sam", "sam", "lunch?")), [])

    def test_a_channel_message_mentioning_the_asker_holds_the_post(self) -> None:
        self.assertEqual(self.held(self.d("13", "sam", "sam", "<@501> wait")), ["discord:111/13"])

    def test_the_persons_own_channel_message_replying_to_it_holds_the_post(self) -> None:
        # @scenario answer-service: A new reply stops the post
        self.assertEqual(self.held(self.d("13", "adam", "900", "let me check", reply_to="12")), ["discord:111/13"])

    def test_a_reply_to_a_relay_post_about_it_holds_the_post(self) -> None:
        self.assertEqual(self.held(self.d("13", "sam", "sam", "not quite", reply_to="20")), ["discord:111/13"])

    def test_only_the_reply_of_two_later_channel_messages_holds_the_post(self) -> None:
        # @scenario answer-service: In a Discord channel only a linked or mentioning message stops a post
        self.assertEqual(self.held_all([self.d("13", "sam", "sam", "lunch at noon"),
                                        self.d("14", "bob", "bob", "not yet", reply_to="12")]),
                         ["discord:111/14"])

    def held_all(self, msgs: list[Any]) -> list[str]:
        w = World(self)
        self.channel_question(w, status="open")
        self.poll_channel(msgs)
        return [r["url"] for r in w.rec("discord:12").get("thread_replies", [])]

    def test_the_asker_answer_time_is_found_by_id(self) -> None:
        from service import relay
        w = World(self)
        self.channel_question(w, status="waiting")
        store = state.load()
        state.questions(store)["discord:12"]["asked_by"] = "maya-old-nick"
        store["discord_posts"] = {"20": {"mine": True, "question": "discord:12", "prefix": "User asks: ",
                                         "at": "2026-10-20T09:05:00.000000+00:00", "place": "111",
                                         "url": "discord:111/20", "text": "User asks: which branch?"}}
        state.save(store)
        self.poll_channel([self.d("21", "maya", "501", "main", reply_to="20")])
        rec = w.rec("discord:12")
        self.assertEqual(relay._answer_floor(rec), stamp_of("2026-10-20T10:21:00.000000+00:00"))  # pyright: ignore[reportPrivateUsage]

    def test_a_pending_answer_settled_elsewhere_is_dropped(self) -> None:
        from test_relay import post, preview
        w = World(self)
        self.channel_question(w, status="open")
        store = state.load()
        store["pending"] = {"discord:12": cast(Any, {"question": "discord:12", "text": "Yes", "why": "x",
                                                     "returns": "never"})}
        store["discord_posts"] = {"300": {"question": "discord:12", "prefix": "User says: ",
                                          "at": "2026-10-20T10:00:00.000000+00:00", "place": "111",
                                          "url": "discord:111/300", "text": "User says: yes"}}
        state.save(store)
        self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "held")
        self.assertNotIn("discord:12", state.load().get("pending", {}))


def stamp_of(at: str) -> datetime.datetime:
    return sources.stamp(at)


class Found12(SourceGaps):
    def test_a_new_question_already_answered_by_its_asker_is_not_waiting(self) -> None:
        from service import judge
        w = World(self)
        w.lock()
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        store["discord_seen"] = {"111": "11"}
        state.save(store)
        self.poll_channel([self.d("12", "maya", "501", "<@900> ship it?"),
                           self.d("20", "dbot", "800", "User asks: which branch?", reply_to="12", bot=True),
                           self.d("21", "maya", "501", "main", reply_to="20")])
        store = state.load()
        rec = state.questions(store)["discord:12"]
        judge._decide(store, config.load(), rec)  # pyright: ignore[reportPrivateUsage]
        self.assertNotEqual(rec.get("status"), "waiting")

    def test_a_reply_to_an_old_clarifying_question_after_the_answer_is_a_new_question(self) -> None:
        w = World(self)
        self.channel_question(w, status="answered", answered_at="2026-10-20T10:05:00.000000+00:00")
        store = state.load()
        store["discord_posts"] = {
            "20": {"question": "discord:12", "prefix": "User asks: ", "at": "2026-10-20T10:00:00.000000+00:00",
                   "place": "111", "url": "discord:111/20", "text": "User asks: which branch?"},
            "30": {"question": "discord:12", "prefix": "User says: ", "at": "2026-10-20T10:10:00.000000+00:00",
                   "place": "111", "url": "discord:111/30", "text": "User says: yes"}}
        state.save(store)
        self.poll_channel([self.d("40", "maya", "501", "<@900> also, does staging need it?", reply_to="20")])
        self.assertIn("discord:40", state.questions(state.load()))

    def test_a_reply_answered_later_is_no_new_question(self) -> None:
        # @scenario answer-service: An answer after the asker's reply leaves the reply with its question
        w = World(self)
        self.channel_question(w, status="waiting")
        store = state.load()
        store["discord_posts"] = {
            "20": {"question": "discord:12", "prefix": "User asks: ", "at": "2026-10-20T10:00:00.000000+00:00",
                   "place": "111", "url": "discord:111/20", "text": "User asks: which branch?"}}
        state.save(store)
        # The poll reads the reply and the answer posted after it together.
        self.poll_channel([self.d("40", "maya", "501", "the v2 one?", reply_to="20"),
                           self.d("50", "relay", "800", "User says: yes", reply_to="12", bot=True)])
        self.assertNotIn("discord:40", state.questions(state.load()))
        self.assertEqual(w.rec("discord:12").get("status"), "answered")

    def test_in_a_thread_every_later_message_holds_the_post(self) -> None:
        # @scenario answer-service: In a Discord channel only a linked or mentioning message stops a post
        # The contrast the scenario draws: in a thread, unlike in a channel,
        # any later message holds the post.
        from unittest import mock
        w = World(self)
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_by="maya", asked_at="2026-10-20T09:00:00.000000+00:00", asker_id="501", status="open",
                   thread={"surface": "discord", "channel": "55", "starter_channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["111"])
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        store["discord_seen"] = {"111": "12", "55": "12"}
        state.save(store)
        a = _dm("13", "bob", "use v2?", "2026-10-20T10:13:00.000000+00:00", "55")
        b = surfaces._discord_msg({"messageId": "14", "timestamp": "2026-10-20T10:14:00.000000+00:00",  # pyright: ignore[reportPrivateUsage]
                                   "author": "sam", "authorId": "sam", "bot": False, "content": "no, v2 breaks it",
                                   "replyTo": "13"}, "55")

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return ([a, b] if where == "55" else []) if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", no_threads):
            poll()
        self.assertEqual([r["url"] for r in w.rec("discord:12").get("thread_replies", [])], [a["url"], b["url"]])


class MutationGaps6(SourceGaps):
    def other(self, pid: str, prefix: str, at: str, question: str = "discord:12", mine: bool = False) -> state.DiscordPost:
        p: state.DiscordPost = {"question": question, "prefix": prefix, "at": at, "place": "111",
                                "url": f"discord:111/{pid}", "text": prefix + "x"}
        if mine:
            p["mine"] = True
        return p

    def asks(self, w: World) -> None:
        self.channel_question(w, status="waiting")
        store = state.load()
        store["discord_posts"] = {"20": self.other("20", "User asks: ", "2026-10-20T09:05:00.000000+00:00", mine=True)}
        state.save(store)

    def test_the_askers_answer_read_twice_is_shown_once(self) -> None:
        w = World(self)
        self.asks(w)
        answer = self.d("21", "maya", "501", "main", reply_to="20")
        self.poll_channel([answer])
        store = state.load()
        store["discord_seen"] = {"111": "12"}
        state.save(store)
        self.poll_channel([answer])
        self.assertEqual([r["url"] for r in w.rec("discord:12").get("replies", [])], ["discord:111/21"])

    def test_another_bots_reply_holds_the_post(self) -> None:
        w = World(self)
        self.channel_question(w, status="open")
        self.poll_channel([self.d("13", "ci", "ci", "build failed", reply_to="12", bot=True)])
        self.assertEqual([r["url"] for r in w.rec("discord:12").get("thread_replies", [])], ["discord:111/13"])

    def test_only_another_machines_later_post_on_this_question_counts(self) -> None:
        from service import relay
        w = World(self)
        self.channel_question(w, status="open", answered_at="2026-10-20T09:30:00.000000+00:00")
        store = state.load()
        store["discord_posts"] = {
            "300": self.other("300", "User says: ", "2026-10-20T10:00:00.000000+00:00", mine=True),
            "301": self.other("301", "User says: ", "2026-10-20T09:10:00.000000+00:00"),
            "302": self.other("302", "User says: ", "2026-10-20T10:00:00.000000+00:00", question="discord:99"),
            "303": self.other("303", "User says: ", "2026-10-20T09:30:00.000000+00:00")}
        self.assertIsNone(relay.latest_post(store, state.questions(store)["discord:12"]))

    def test_a_question_in_its_own_thread_needs_no_look_at_its_message(self) -> None:
        from unittest import mock
        from test_relay import post, preview
        w = World(self)
        w.lock()
        w.question("discord:12", surface="discord", url="discord:111/12", re_url="discord:111/12",
                   asked_by="maya", asked_at="2026-10-20T09:00:00.000000+00:00", status="open",
                   thread={"surface": "discord", "channel": "55", "starter_channel": "111", "message": "12"},
                   channel_key="discord:111", also_read=["111"])
        w.sent = surfaces.Sent(True, "301", "discord:55/301", "2026-10-20T10:01:00Z")

        def page(relay_: str, cid: str, where: str | None, before: str) -> list[Any] | str:
            return "cannot reach Discord: timed out"
        with mock.patch.object(surfaces, "discord_page", page):
            self.assertEqual(post(preview(qid="discord:12", text="Yes"))["status"], "posted")

    def test_a_failed_read_after_an_automatic_post_keeps_it(self) -> None:
        from service import relay
        w = World(self)
        self.channel_question(w, status="answered")
        w.fetch_fails = "cannot reach Discord: timed out"
        store = state.load()
        rec = state.questions(store)["discord:12"]
        self.assertFalse(relay._after_automatic(  # pyright: ignore[reportPrivateUsage]
            store, rec, config.load(), surfaces.Sent(True, "300", "discord:111/300", "2026-10-20T10:00:00Z"),
            rec.get("thread", {})))

    def test_a_thread_found_on_its_message_keeps_the_channel_as_a_place(self) -> None:
        from unittest import mock
        from test_relay import post, preview
        w = World(self)
        self.channel_question(w, status="open")
        q = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")
        w.threads_by_channel = {"111": [], "55": [q]}
        w.sent = surfaces.Sent(True, "301", "discord:55/301", "2026-10-20T10:01:00Z")

        def page(relay_: str, cid: str, where: str | None, before: str) -> list[Any]:
            return [q] if before == "13" else []
        with mock.patch.object(surfaces, "discord_page", page):
            post(preview(qid="discord:12", text="Yes"))
        self.assertEqual(w.rec("discord:12").get("also_read"), ["111"])

    def test_a_post_held_as_settled_settles_the_question(self) -> None:
        from test_relay import post, preview
        w = World(self)
        self.channel_question(w, status="open")
        store = state.load()
        store["discord_posts"] = {"300": self.other("300", "User says: ", "2026-10-20T10:00:00.000000+00:00")}
        state.save(store)
        post(preview(qid="discord:12", text="Yes"))
        self.assertEqual(w.rec("discord:12").get("status"), "answered")

    def test_a_deleted_automatic_post_is_no_longer_kept(self) -> None:
        from service import relay
        w = World(self)
        self.channel_question(w, status="answered")
        store = state.load()
        store["discord_posts"] = {"295": self.other("295", "User says: ", "2026-10-20T09:59:00.000000+00:00")}
        store["relay_posts"] = {"discord:12": {"question": "discord:12", "surface": "discord", "id": "300",
                                               "url": "discord:111/300", "text": "Recorded answer: yes", "channel": "111"}}
        rec = state.questions(store)["discord:12"]
        relay._after_automatic(store, rec, config.load(),  # pyright: ignore[reportPrivateUsage]
                               surfaces.Sent(True, "300", "discord:111/300", "2026-10-20T10:00:00Z"), rec.get("thread", {}))
        self.assertNotIn("discord:12", store.get("relay_posts", {}))

    def test_the_automatic_posts_own_time_decides_what_came_first(self) -> None:
        from service import relay
        w = World(self)
        self.channel_question(w, status="answered")
        d = surfaces._discord_msg  # pyright: ignore[reportPrivateUsage]
        mine = d({"messageId": "300", "timestamp": "2026-10-20T10:00:00.000000+00:00", "author": "dbot",
                  "authorId": "800", "bot": True, "content": "Recorded answer: yes\n\nRe: discord:111/12",
                  "replyTo": "12"}, "111")
        later = d({"messageId": "310", "timestamp": "2026-10-20T10:05:00.000000+00:00", "author": "dbot",
                   "authorId": "800", "bot": True, "content": "User says: yes\n\nRe: discord:111/12",
                   "replyTo": "12"}, "111")
        w.thread = [later, mine]
        store = state.load()
        store["discord_posts"] = {"300": self.other("300", "Recorded answer: ", "2026-10-20T10:00:00.000000+00:00",
                                                    mine=True)}
        rec = state.questions(store)["discord:12"]
        self.assertFalse(relay._after_automatic(  # pyright: ignore[reportPrivateUsage]
            store, rec, config.load(), surfaces.Sent(True, "300", "discord:111/300", "2026-10-20T10:00:00Z"),
            rec.get("thread", {})))


class Found13(MutationGaps6):
    def test_the_askers_answer_to_an_older_clarifying_question_still_requeues_it(self) -> None:
        w = World(self)
        self.channel_question(w, status="waiting", answered_at="2026-10-20T10:05:00.000000+00:00")
        store = state.load()
        store["discord_posts"] = {
            "20": self.other("20", "User asks: ", "2026-10-20T10:00:00.000000+00:00", mine=True),
            "30": self.other("30", "User asks: ", "2026-10-20T10:10:00.000000+00:00", mine=True)}
        state.save(store)
        self.poll_channel([self.d("35", "maya", "501", "eu-west", reply_to="20")])
        rec = w.rec("discord:12")
        self.assertEqual((rec.get("status"), [r["url"] for r in rec.get("replies", [])]),
                         ("open", ["discord:111/35"]))


class OneAsksRule(MutationGaps6):
    # One rule, on every path: a reply to a `User asks: ` post goes with the
    # asker's question unless a relay post between the two answers or handles
    # that question.
    def fresh(self) -> None:
        w = World(self)
        w.lock()
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        store["discord_seen"] = {"111": "11"}
        state.save(store)

    def test_a_new_questions_follow_up_after_the_answer_is_a_new_question(self) -> None:
        self.fresh()
        self.poll_channel([self.d("12", "maya", "501", "<@900> ship it?"),
                           self.d("20", "dbot", "800", "User asks: which branch?", reply_to="12", bot=True),
                           self.d("30", "dbot", "800", "User says: yes", reply_to="12", bot=True),
                           self.d("40", "maya", "501", "<@900> also, does staging need it?", reply_to="20")])
        qs = state.questions(state.load())
        self.assertIn("discord:40", qs)
        self.assertEqual((qs["discord:12"].get("replies"), qs["discord:12"].get("answered_at")), ([], None))

    def test_a_new_questions_reply_before_the_answer_is_no_new_question(self) -> None:
        # @scenario answer-service: An answer after the asker's reply leaves the reply with its question
        self.fresh()
        self.poll_channel([self.d("12", "maya", "501", "<@900> ship it?"),
                           self.d("20", "dbot", "800", "User asks: which branch?", reply_to="12", bot=True),
                           self.d("21", "maya", "501", "<@900> main, but does staging need it?", reply_to="20"),
                           self.d("30", "dbot", "800", "User says: yes", reply_to="12", bot=True)])
        self.assertEqual([(k, r.get("status")) for k, r in state.questions(state.load()).items()],
                         [("discord:12", "answered")])

    def test_an_asker_recorded_without_an_id_is_found_by_name(self) -> None:
        # A question recorded with no asker id finds its asker by name.
        w = World(self)
        self.asks(w)
        store = state.load()
        state.questions(store)["discord:12"].pop("asker_id", None)
        state.save(store)
        self.poll_channel([self.d("21", "bob", "502", "<@900> what about docs?", reply_to="20")])
        self.assertEqual(w.rec("discord:12").get("status"), "waiting")
        self.poll_channel([self.d("22", "maya", "501", "main", reply_to="20")])
        self.assertEqual(w.rec("discord:12").get("status"), "open")

    def test_a_relay_post_read_with_its_new_question_is_recorded(self) -> None:
        # The post is recorded, so the asker's later reply to it is the answer.
        self.fresh()
        self.poll_channel([self.d("12", "maya", "501", "<@900> ship it?"),
                           self.d("20", "dbot", "800", "User asks: which branch?", reply_to="12", bot=True)])
        self.assertEqual(state.load().get("discord_posts", {})["20"]["question"], "discord:12")
        self.poll_channel([self.d("21", "maya", "501", "main", reply_to="20")])
        rec = state.questions(state.load())["discord:12"]
        self.assertEqual(([r["url"] for r in rec.get("replies", [])], rec.get("status")),
                         (["discord:111/21"], "open"))

    def test_an_answer_read_in_the_same_poll_counts_before_it_is_recorded(self) -> None:
        w = World(self)
        self.asks(w)
        self.poll_channel([self.d("30", "maya", "501", "<@900> main, but does staging need it?", reply_to="20"),
                           self.d("21", "dbot", "800", "User says: yes", reply_to="12", bot=True)])
        self.assertIn("discord:30", state.questions(state.load()))
        self.assertIsNone(w.rec("discord:12").get("answered_at"))


class PairedInThread(MutationGaps6):
    # Owner decision (2026-11-28): a reply goes with the latest relay post in its
    # own thread about one of its author's questions; on Discord a reply link wins.
    def in_thread(self, w: World) -> None:
        self.channel_question(w, status="waiting")
        store = state.load()
        state.questions(store)["discord:12"]["thread"] = {"surface": "discord", "channel": "55", "starter_channel": "111",
                                                           "message": "12"}
        store["discord_posts"] = {"20": {**self.other("20", "User asks: ", "2026-10-20T09:05:00.000000+00:00", mine=True),
                                         "place": "55"}}
        store["discord_seen"] = {"111": "12", "55": "20"}
        state.save(store)

    def poll_thread(self, msgs: list[Any]) -> None:
        from unittest import mock

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return msgs if where == "55" else []

        def threads_of(relay_: str, cid: str) -> list[str]:
            return ["55"] if cid == "111" else []

        def page(relay_: str, cid: str, where: str | None, before: str) -> list[Any]:
            return []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_page", page), \
                mock.patch.object(surfaces, "discord_threads", threads_of):
            poll()

    def thread_msg(self, mid: str, text: str, reply_to: str | None = None) -> Any:
        m: dict[str, Any] = {"messageId": mid, "timestamp": f"2026-10-20T10:{int(mid) % 60:02d}:00.000000+00:00",
                             "author": "maya", "authorId": "501", "bot": False, "content": text}
        if reply_to:
            m["replyTo"] = reply_to
        return surfaces._discord_msg(m, "55")  # pyright: ignore[reportPrivateUsage]

    def test_the_askers_message_in_the_thread_answers_a_clarifying_question(self) -> None:
        # @scenario answer-service: The asker's reply in a thread goes with the question asked back
        w = World(self)
        self.in_thread(w)
        self.poll_thread([self.thread_msg("21", "main")])
        rec = w.rec("discord:12")
        self.assertEqual((rec.get("status"), [r["url"] for r in rec.get("replies", [])]), ("open", ["discord:55/21"]))

    def test_the_askers_message_pairs_with_the_post_to_them_not_a_later_one_to_another(self) -> None:
        # In a thread, the asker's message pairs with the latest post about one
        # of their questions, not a later post about someone else's.
        w = World(self)
        self.in_thread(w)
        w.question("discord:13", surface="discord", url="discord:111/13", asked_by="bob", asker_id="502",
                   channel_key="discord:111", status="answered")
        store = state.load()
        store.setdefault("discord_posts", {})["25"] = {
            **self.other("25", "User says: ", "2026-10-20T09:06:00.000000+00:00", question="discord:13", mine=True),
            "place": "55"}
        store.setdefault("discord_seen", {})["55"] = "25"
        state.save(store)
        self.poll_thread([self.thread_msg("41", "main")])
        self.assertEqual(w.rec("discord:12").get("status"), "open")

    def test_a_reply_link_to_another_message_wins(self) -> None:
        w = World(self)
        self.in_thread(w)
        self.poll_thread([self.thread_msg("21", "<@900> unrelated?", reply_to="19")])
        self.assertEqual((w.rec("discord:12").get("status"), w.rec("discord:12").get("replies", [])), ("waiting", []))

    def test_the_askers_follow_up_in_the_thread_after_the_answer_is_a_new_question(self) -> None:
        # @scenario answer-service: The asker's reply in a thread goes with the question asked back
        w = World(self)
        self.in_thread(w)
        store = state.load()
        store.setdefault("discord_posts", {})["30"] = {
            **self.other("30", "User says: ", "2026-10-20T09:30:00.000000+00:00", mine=True), "place": "55"}
        state.questions(store)["discord:12"]["status"] = "answered"
        store.setdefault("discord_seen", {})["55"] = "30"
        state.save(store)
        self.poll_thread([self.thread_msg("41", "does staging need it too?")])
        new = state.questions(state.load())["discord:41"]
        # Asked inside the thread, not on a message that started one.
        self.assertEqual((new.get("thread", {}).get("channel"), new.get("thread", {}).get("starter_channel"),
                          new.get("also_read")), ("55", None, None))

    def place_msg(self, mid: str, aid: str, text: str, place: str, reply_to: str | None = None,
                  thread: str | None = None) -> Any:
        m: dict[str, Any] = {"messageId": mid, "timestamp": f"2026-10-20T10:{int(mid) % 60:02d}:00.000000+00:00",
                             "author": "dbot" if aid == "800" else "maya", "authorId": aid, "bot": aid == "800",
                             "content": text}
        if reply_to:
            m["replyTo"] = reply_to
        if thread:
            m["threadId"] = thread
        return surfaces._discord_msg(m, place)  # pyright: ignore[reportPrivateUsage]

    def poll_places(self, chan: list[Any], th: list[Any]) -> None:
        from unittest import mock

        def read(relay_: str, cid: str, where: str | None = None) -> list[Any]:
            return th if where == "55" else chan if cid == "111" else []

        def page(relay_: str, cid: str, where: str | None, before: str) -> list[Any]:
            return []

        def threads_of(relay_: str, cid: str) -> list[str]:
            return ["55"] if cid == "111" and th else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_page", page), \
                mock.patch.object(surfaces, "discord_threads", threads_of):
            poll()

    def test_an_answer_in_a_thread_started_this_poll_counts(self) -> None:
        # Another machine's answer in a thread first read in this poll names the question.
        w = World(self)
        w.lock()
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        store["discord_seen"] = {"111": "11"}
        state.save(store)
        dm = self.place_msg
        self.poll_places([dm("12", "501", "<@900> ship it?", "111"),
                          dm("20", "800", "User asks: which branch?", "111", reply_to="12")], [])
        self.poll_places([dm("12", "501", "<@900> ship it?", "111", thread="55"),
                          dm("20", "800", "User asks: which branch?", "111", reply_to="12"),
                          dm("31", "501", "main, but does staging need it?", "111", reply_to="20")],
                         [dm("12", "501", "<@900> ship it?", "55", thread="55"), dm("30", "800", "User says: yes", "55")])
        qs = state.questions(state.load())
        self.assertIn("discord:31", qs)
        self.assertEqual((qs["discord:12"].get("replies"), qs["discord:12"].get("answered_at")), ([], None))

    def test_a_thread_started_between_the_channel_read_and_the_thread_list_is_its_home(self) -> None:
        w = World(self)
        w.lock()
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        store["discord_seen"] = {"111": "11"}
        state.save(store)
        dm = self.place_msg
        self.poll_places([dm("12", "501", "<@900> ship it?", "111")],
                         [dm("12", "501", "<@900> ship it?", "55", thread="55")])
        t = w.rec("discord:12").get("thread", {})
        self.assertEqual((t.get("channel"), t.get("starter_channel")), ("55", "111"))

    def test_an_answer_in_the_starters_thread_counts_for_the_channel_copy(self) -> None:
        w = World(self)
        w.lock()
        store = state.load()
        store.setdefault("relay_accounts", {})["discord-id"] = "800"
        store["discord_seen"] = {"111": "11"}
        state.save(store)

        dm = self.place_msg
        self.poll_places([dm("12", "501", "<@900> ship it?", "111", thread="55"),
                          dm("20", "800", "User asks: which branch?", "111", reply_to="12"),
                          dm("31", "501", "main, but does staging need it?", "111", reply_to="20")],
                         [dm("12", "501", "<@900> ship it?", "55", thread="55"), dm("30", "800", "User says: yes", "55")])
        qs = state.questions(state.load())
        self.assertIn("discord:31", qs)
        self.assertEqual((qs["discord:12"].get("replies"), qs["discord:12"].get("answered_at")), ([], None))

    def test_a_new_starters_thread_pairs_the_askers_reply(self) -> None:
        q = msg("1", "maya", "<@900> ship soon?", "2026-10-20T08:00:00Z", surface="discord")
        q["thread"], q["place"] = "55", "55"
        asks = msg("2", "dbot", "User asks: which env?", "2026-10-20T08:10:00Z", bot=True, surface="discord")
        asks["place"] = "55"
        r = msg("3", "maya", "staging", "2026-10-20T08:20:00Z", surface="discord", mentions=[])
        r["place"] = "55"
        cases: list[tuple[bool, list[tuple[str, list[str]]]]] = [(True, [("open", ["3"])]), (False, [("waiting", [])])]
        for in_thread, want in cases:
            found = sources.threads.read_thread("discord:55", [q, asks, r], ME, set(), False, "", in_thread)
            self.assertEqual([(f.state, [x["id"] for x in f.replies]) for f in found], want, in_thread)


class StuckThreads(unittest.TestCase):
    def test_an_unreadable_thread_is_skipped_after_three_polls(self) -> None:
        # Owner decision, for Discord threads: after 3 failed
        # reads the thread is skipped with a notice, so its channel's poll
        # position and last poll move past it, and it is tried hourly.
        from unittest import mock
        w = World(self)
        w.lock()
        q_ch = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")
        q2 = _dm("14", "maya", "<@900> other?", "2026-10-20T09:02:00.000000+00:00", "111")
        reads: list[str | None] = []

        def read(relay: str, cid: str, where: str | None = None) -> list[Any] | str:
            if cid != "111":
                return []
            reads.append(where)
            return "cannot reach Discord: timed out" if where == "55" else [q_ch, q2]

        def threads_of(relay: str, cid: str) -> list[str]:
            return ["55"] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of):
            outs = [poll() for _ in range(3)]
            s = state.load()
            self.assertIn("discord:111", s.get("last_poll", {}))
            self.assertIn("discord:12", state.questions(s))
            self.assertTrue(any("3 polls in a row" in n["text"] for n in outs[2].get("notices", [])))
            reads.clear()
            poll()
            self.assertNotIn("55", reads)


    def test_a_thread_the_relay_cannot_read_is_retried_hourly(self) -> None:
        # @scenario answer-service: A thread the relay cannot read is retried hourly
        from unittest import mock
        w = World(self)
        w.lock()
        q_ch = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "111", thread="55")
        q2 = _dm("14", "maya", "<@900> other?", "2026-10-20T09:02:00.000000+00:00", "111")
        q_th = _dm("12", "maya", "<@900> ship it?", "2026-10-20T09:00:00.000000+00:00", "55", thread="55")
        reads: list[str | None] = []
        lost = {"on": True}

        def read(relay: str, cid: str, where: str | None = None) -> list[Any] | str:
            if cid != "111":
                return []
            reads.append(where)
            if where == "55":
                return "Missing Access" if lost["on"] else [q_th]
            return [q_ch, q2]

        def threads_of(relay: str, cid: str) -> list[str]:
            return ["55"] if cid == "111" else []
        with mock.patch.object(surfaces, "discord_read", read), mock.patch.object(surfaces, "discord_threads", threads_of):
            outs = [poll() for _ in range(4)]
            told = [n for out in outs for n in out.get("notices", []) if "3 polls in a row" in n["text"]]
            self.assertEqual(len(told), 1)
            self.assertIn("discord:14", state.questions(state.load()))
            reads.clear()
            w.now += datetime.timedelta(minutes=30)
            poll()
            self.assertNotIn("55", reads)
            w.now += datetime.timedelta(minutes=31)
            lost["on"] = False
            poll()
            self.assertIn("55", reads)
            reads.clear()
            poll()
            self.assertIn("55", reads)


class ItemPages(unittest.TestCase):
    def test_an_items_comments_are_read_past_the_first_page(self) -> None:
        from unittest import mock
        asked: list[str] = []
        page = [{"id": n, "user": {"login": "bob", "type": "User"}, "body": "x", "created_at": "2026-10-20T09:00:00Z",
                 "html_url": f"https://github.com/o/api/issues/7#issuecomment-{n}"} for n in range(100)]

        def gh(path: str, etag: str | None = None) -> surfaces.GhAnswer:
            asked.append(path)
            if path == "repos/o/api/issues/7":
                return surfaces.GhAnswer(200, None, {"html_url": "https://github.com/o/api/issues/7", "body": "",
                                                     "user": {"login": "maya", "type": "User"},
                                                     "created_at": "2026-10-01T00:00:00Z"})
            if path.endswith("comments?per_page=100"):
                return surfaces.GhAnswer(200, None, page)
            return surfaces.GhAnswer(200, None, [])
        with mock.patch.object(surfaces, "gh_get", gh):
            item = surfaces.github_item("o/api", 7)
        self.assertTrue(any("page=2" in p for p in asked))
        self.assertIsInstance(item, surfaces.Item)


if __name__ == "__main__":
    unittest.main()


def _lore_clone(root: str, files: dict[str, str]) -> str:
    """A clone of a lore repository whose default branch holds files, a map
    from each path to its text, with
    origin/HEAD set, as `git clone` leaves it."""
    import subprocess
    from pathlib import Path
    src, bare, clone = Path(root, "src"), Path(root, "bare.git"), Path(root, "clone")

    def git(*args: str, cwd: Path | None = None) -> None:
        subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True)
    git("init", "-q", "-b", "main", str(src))
    for name, text in files.items():
        Path(src, name).parent.mkdir(parents=True, exist_ok=True)
        Path(src, name).write_text(text, encoding="utf-8")
    Path(src, "README").write_text("lore\n", encoding="utf-8")
    git("add", "-A", cwd=src)
    git("-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "lore", cwd=src)
    git("clone", "-q", "--bare", str(src), str(bare))
    git("clone", "-q", str(bare), str(clone))
    return str(clone)


REVIEWER = "role: reviewer\napp_id: 12345\nbot_login: igor-acme-reviewer[bot]\nbot_user_id: 98765\n"


class IgorAccounts(unittest.TestCase):
    def accounts(self, files: dict[str, str]) -> set[str]:
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            clone = _lore_clone(root, files)
            cfg = config.Config(login="adam", lore=(config.LoreRepo(path=clone, owners=("o",), repository="o/lore"),))
            return sources.igor_accounts(cfg)

    def test_an_identity_file_names_its_accounts(self) -> None:
        # @scenario answer-service: An App an identity file names is an Igor's
        linear = REVIEWER + "linear_app_user_id: 9f1c2d3e-0000-4000-8000-000000000001\n"
        self.assertEqual(self.accounts({"igors/reviewer.yaml": REVIEWER, "igors/web.yaml":
                                        REVIEWER.replace("reviewer", "web").replace("12345", "1")}),
                         {"igor-acme-reviewer[bot]", "igor-acme-web[bot]"})
        self.assertEqual(self.accounts({"igors/reviewer.yaml": linear}),
                         {"igor-acme-reviewer[bot]", "9f1c2d3e-0000-4000-8000-000000000001"})
        # igor compares text and sets no form for a role's name, so any name counts.
        for r in ("123", "null"):
            self.assertEqual(self.accounts({f"igors/{r}.yaml": REVIEWER.replace("role: reviewer", f"role: {r}")}),
                             {"igor-acme-reviewer[bot]"})
        # Accounts come lowercased: the poll compares them lowercased.
        self.assertEqual(self.accounts({"igors/reviewer.yaml": REVIEWER.replace("igor-acme", "Igor-Acme")}),
                         {"igor-acme-reviewer[bot]"})
        # A file outside igors/, or in a folder below it, names no one.
        self.assertEqual(self.accounts({"other/reviewer.yaml": REVIEWER, "igors/x/reviewer.yaml": REVIEWER}), set())

    def test_an_identity_file_off_igors_form_names_no_account(self) -> None:
        # @scenario answer-service: An identity file off igor's form names no account
        for name, text in ([("igors/reviewer.yaml", REVIEWER + "extra: 1\n"),
                           ("igors/web.yaml", REVIEWER),
                           ("igors/reviewer.yaml", REVIEWER.replace("app_id: 12345\n", "")),
                           ("igors/reviewer.yaml", REVIEWER.replace("12345", "abc")),
                           ("igors/reviewer.yaml", REVIEWER.replace("98765", "-1")),
                           ("igors/reviewer.yaml", REVIEWER.replace("[bot]", "")),
                           ("igors/reviewer.yaml", REVIEWER + "role: reviewer\n"),
                           ("igors/reviewer.yaml", REVIEWER + "linear_app_user_id: 5\n"),
                           ("igors/reviewer.yml", REVIEWER),
                           ("igors/reviewer.yaml", REVIEWER + 'linear_app_user_id: ""\n'),
                           ("igors/reviewer.yaml", REVIEWER + 'linear_app_user_id: "a\\b"\n'),
                           ("igors/reviewer.yaml", REVIEWER + "linear_app_user_id: 'it's'\n"),
                           ("igors/reviewer.yaml", REVIEWER.replace("igor-acme-reviewer[bot]", '"igor-acme-reviewer[bot]')),
                           ("igors/reviewer.yaml", REVIEWER.replace("igor-acme-reviewer[bot]", "&a igor-acme-reviewer[bot]")),
                           ("igors/reviewer.yaml", REVIEWER.replace("12345", "'12345'")),
                           ("igors/reviewer.yaml", REVIEWER.replace("bot_login", "---\nbot_login")),
                           ("igors/reviewer.yaml", REVIEWER + '...\nlinear_app_user_id: "x"\n')]
                          + [("igors/reviewer.yaml", REVIEWER + f"linear_app_user_id: {v}\n")
                             for v in ("null", "~", "NULL", "true", "1.5", "1e5", "0x1f", "+5", ".inf")]
                          + [("igors/web.yaml", REVIEWER.replace("role: reviewer", "role: web "))]
                          + [("igors/reviewer.yaml", t.removesuffix("\n"))
                             for t in (REVIEWER, REVIEWER + "linear_app_user_id: 9f1c2d3e-0000-4000-8000-000000000001\n")]
                          + [("igors/reviewer.yaml", t) for t in (
                              REVIEWER.replace("igor-acme-reviewer[bot]", "igor: acme[bot]"),
                              REVIEWER.replace("igor-acme-reviewer[bot]", "igor:\tacme[bot]"),
                              REVIEWER + "linear_app_user_id: abc:\n", REVIEWER + "\u00a0\n",
                              REVIEWER + "\u3000# c\n", REVIEWER + "\x0c\n")]):
            with self.subTest(name=name, text=text):
                self.assertEqual(self.accounts({name: text}), set())

    def test_the_poll_reads_the_igors_accounts(self) -> None:
        # @scenario answer-service: An App an identity file names is an Igor's
        w = World(self)
        w.lock()
        with mock.patch.object(sources, "igor_accounts", return_value={"igor[bot]"}) as read, \
                mock.patch.object(sources, "IGOR_ACCOUNTS", set[str]()):
            poll()
            read.assert_called_once()
            self.assertEqual(sources.IGOR_ACCOUNTS, {"igor[bot]"})

    def test_a_clone_without_origin_head_reads_its_default_branch(self) -> None:
        # @scenario answer-service: An App an identity file names is an Igor's
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            clone = _lore_clone(root, {"igors/reviewer.yaml": REVIEWER})
            subprocess.run(["git", "-C", clone, "remote", "set-head", "origin", "-d"], check=True, capture_output=True)
            cfg = config.Config(login="adam", lore=(config.LoreRepo(path=clone, owners=("o",), repository="o/lore"),))
            self.assertEqual(sources.igor_accounts(cfg), {"igor-acme-reviewer[bot]"})
            # A configured path that holds no clone names no one.
            missing = config.Config(login="adam", lore=(config.LoreRepo(path=root + "/none", owners=("o",)),))
            self.assertEqual(sources.igor_accounts(missing), set())

    def test_an_identity_file_with_a_cr_line_end_names_no_account(self) -> None:
        for text in (REVIEWER.replace("\n", "\r"), REVIEWER.replace("reviewer\n", "reviewer\r", 1)):
            with self.subTest(text=text):
                self.assertEqual(self.accounts({"igors/reviewer.yaml": text}), set())

    def test_an_identity_file_in_any_other_layout_names_no_account(self) -> None:
        # @scenario answer-service: An identity file off igor's form names no account
        swapped = REVIEWER.replace("app_id: 12345\nbot_login: igor-acme-reviewer[bot]\n",
                                   "bot_login: igor-acme-reviewer[bot]\napp_id: 12345\n")
        quoted = REVIEWER.replace("igor-acme-reviewer[bot]", '"igor-acme-reviewer[bot]"')
        for text in ["# reviewer Igor\n" + REVIEWER, REVIEWER.replace("98765", "98765  # bot user"),
                     REVIEWER.replace("[bot]", "[bot] "), "---\n" + REVIEWER, REVIEWER + "\n",
                     REVIEWER.replace("app_id: ", "app_id:  "), "\ufeff" + REVIEWER,
                     REVIEWER.replace("role: ", "role:\t"), REVIEWER.replace("\n", "\r\n"), swapped, quoted,
                     REVIEWER.replace("role: reviewer\n", "") + "role: reviewer\n",
                     REVIEWER.replace("bot_user_id: 98765\n", ""),
                     REVIEWER + "linear_app_user_id: 9f1c2d3e-0000-4000-8000-000000000001\n" + "extra: 1\n"]:
            with self.subTest(text=text):
                self.assertEqual(sources.identity_accounts("reviewer", text), set())

    def test_an_unreadable_identity_entry_is_skipped(self) -> None:
        # @scenario answer-service: An App an identity file names is an Igor's
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            clone = _lore_clone(root, {"igors/reviewer.yaml": REVIEWER})
            head = subprocess.run(["git", "-C", clone, "rev-parse", "HEAD"], check=True, capture_output=True,
                                  text=True).stdout.strip()
            # A submodule entry named like an identity file: ls-tree lists it, git show can't read it.
            for args in (["update-index", "--add", "--cacheinfo", f"160000,{head},igors/web.yaml"],
                         ["-c", "user.name=t", "-c", "user.email=t@example.com", "commit", "-q", "-m", "x"],
                         ["update-ref", "refs/remotes/origin/main", "HEAD"]):
                subprocess.run(["git", "-C", clone, *args], check=True, capture_output=True)
            cfg = config.Config(login="adam", lore=(config.LoreRepo(path=clone, owners=("o",), repository="o/lore"),))
            self.assertEqual(sources.igor_accounts(cfg), {"igor-acme-reviewer[bot]"})

    def test_a_clone_git_cannot_read_names_no_account(self) -> None:
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            clone = _lore_clone(root, {"igors/reviewer.yaml": REVIEWER})
            cfg = config.Config(login="adam", lore=(config.LoreRepo(path=clone, owners=("o",), repository="o/lore"),))
            run = subprocess.run
            for error in (OSError("no git"), subprocess.TimeoutExpired("git", 30)):
                # Finding the default branch works; listing or reading igors/ fails.
                def failing(args: list[str], *rest: Any, error: Exception = error, **kw: Any) -> Any:
                    if "ls-tree" in args or "show" in args:
                        raise error
                    return cast(Any, run(args, *rest, **kw))
                with mock.patch("subprocess.run", failing):
                    self.assertEqual(sources.igor_accounts(cfg), set())
