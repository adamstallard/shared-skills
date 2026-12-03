"""Tests for service/setup.py and config.save_answer_service: the checks,
the candidates, saving, guessing a channel's repositories and creating a
lore repository, with GitHub and the relay skills faked."""

import datetime
import json
import unittest
from typing import Any, cast
from unittest import mock

import common
import config
from common import Refused
from service import host, setup, sources, state, surfaces
from test_state import CONFIG, World

REAL_POST = surfaces.post  # kept, since World replaces surfaces.post with a fake
GH_CHECK = {"ok": True, "app": "answers", "permissions": {"issues": "write", "pull_requests": "write"},
            "repositoryNames": ["o/api"]}
DISCORD_CHECK = {"ok": True, "bot": "dbot", "userId": "800", "messageContent": True, "memberSearch": False,
                 "defaultChannel": {"id": "111", "name": "#eng"}}
OPEN_PERMISSIONS = {"viewChannel": True, "readMessageHistory": True, "sendMessages": True,
                    "sendMessagesInThreads": True}
OPEN_CHANNEL: dict[str, Any] = {"ok": True, "defaultChannel": {"permissions": OPEN_PERMISSIONS}}
GUARDED = json.dumps([{"type": "non_fast_forward"}, {"type": "deletion"}])


# linear-app's check output, as its `cmd_check` prints it.
LINEAR_CHECK = {"ok": True, "identity": "lbot", "user": "Answers Bot", "userId": "lin-relay",
                "workspace": {"name": "O", "urlKey": "o"}, "scopes": "read,write", "canBeDelegate": False,
                "tokenDaysLeft": 30}


def world(tc: unittest.TestCase, cfg: dict[str, Any] | None = None) -> World:
    w = World(tc, cfg)
    w.skill_results = {
        "github-app --identity answers check": (GH_CHECK, ""),
        "linear-app --identity lbot check": (LINEAR_CHECK, ""),
        "discord-bot --identity dbot check": (DISCORD_CHECK, ""),
        "discord-bot --identity dbot check --channel 111": (OPEN_CHANNEL, ""),
        "discord-bot --identity dbot check --channel 222": (OPEN_CHANNEL, ""),
    }
    w.gh = {"rules/branches/questions": (0, GUARDED, ""),
            "collaborators/adam/permission": (0, json.dumps({"permission": "write"}), ""),
            "user/repos": (0, "o/api\no/web\n", "")}
    w.lock()
    return w


def checks(w: World) -> list[dict[str, Any]]:
    out = cast(dict[str, Any], setup.status({"command": "setup.status", "session_id": "s1"}))
    return cast(list[dict[str, Any]], out["checks"])


def find(found: list[dict[str, Any]], surface: str, channel: str | None = None, name: str | None = None) -> dict[str, Any]:
    return next(c for c in found if c["surface"] == surface and c.get("channel") == channel
                and (name is None or name in c["name"]))


class Checks(unittest.TestCase):
    def test_refused_member_search_does_not_fail_setup(self) -> None:
        # @scenario answer-service: Refused member search does not fail setup
        w = world(self)
        self.assertTrue(find(checks(w), "discord")["ok"])
        self.assertTrue(setup.is_on(state.load(), "discord", "111"))

    def test_message_content_keeps_discord_off(self) -> None:
        # @scenario answer-service: A relay that cannot read message content keeps Discord off
        for value, fix in ((False, "Message Content intent"), (None, "could not read")):
            w = world(self)
            w.skill_results["discord-bot --identity dbot check"] = (
                {**DISCORD_CHECK, "messageContent": value, "memberSearch": True, "messageContentError": "could not read"}, "")
            c = find(checks(w), "discord")
            self.assertFalse(c["ok"])
            self.assertIn(fix, c["fix"])
            self.assertFalse(setup.is_on(state.load(), "discord", "111"))

    def test_setup_shows_the_warnings_a_relays_check_returns(self) -> None:
        # @scenario answer-service: Setup shows the warnings a relay's check returns
        warning = ("maya-relay-acme uses the relay's App, so it counts as a relay identity and can't run gh, "
                   "github-app's run or git push; use a different App for agent work.")
        w = world(self)
        w.skill_results["github-app --identity answers check"] = ({**GH_CHECK, "warnings": [warning]}, "")
        c = find(checks(w), "github")
        self.assertTrue(c["ok"])
        self.assertEqual(c["warnings"], [warning])
        self.assertTrue(setup.is_on(state.load(), "github", "o/api"))
        self.assertNotIn("warnings", find(checks(world(self)), "github"))

    def test_the_installations_repositories_are_read_page_by_page_through_api(self) -> None:
        # @scenario answer-service: A repository outside the App's installation is off
        w = world(self)
        w.relay_repositories = [f"o/r{n}" for n in range(150)] + ["o/api"]
        found = checks(w)
        self.assertTrue(find(found, "github", "o/api")["ok"])
        self.assertIn("install the answers App on o/web", find(found, "github", "o/web")["fix"])
        self.assertEqual([c[:3] for c in w.relay_api_calls if "installation" in c[2]][:2], [
            ("answers", "GET", "installation/repositories?per_page=100&page=1"),
            ("answers", "GET", "installation/repositories?per_page=100&page=2")])
        w = world(self)
        w.relay_repositories = None
        self.assertIsNone(find(checks(w), "github", "o/api")["ok"])

    def test_a_channel_the_relay_cannot_post_in_is_off_alone(self) -> None:
        # @scenario answer-service: A channel the relay cannot post in is off alone
        # @scenario answer-service: A team or channel the relay cannot post in is off
        w = world(self)
        closed = {"ok": True, "defaultChannel": {"permissions": {**OPEN_PERMISSIONS, "sendMessages": False}}}
        w.skill_results["discord-bot --identity dbot check --channel 222"] = (closed, "")
        c = find(checks(w), "discord", "222")
        self.assertFalse(c["ok"])
        self.assertIn("sendMessages", c["fix"])
        store = state.load()
        self.assertTrue(setup.is_on(store, "discord", "111"))
        self.assertFalse(setup.is_on(store, "discord", "222"))

    def test_a_failed_identity_check_turns_off_its_surface(self) -> None:
        # @scenario answer-service: A failed identity check turns off its whole surface
        w = world(self)
        w.skill_results["github-app --identity answers check"] = (None, "no credentials")
        self.assertFalse(find(checks(w), "github")["ok"])
        store = state.load()
        self.assertFalse(setup.is_on(store, "github", "o/api"))
        self.assertFalse(setup.is_on(store, "github", "o/web"))

    def test_a_repository_outside_the_installation_is_off(self) -> None:
        # @scenario answer-service: A repository outside the App's installation is off
        w = world(self)
        c = find(checks(w), "github", "o/web", "relay can post")
        self.assertFalse(c["ok"])
        self.assertIn("install the answers App on o/web", c["fix"])
        store = state.load()
        self.assertTrue(setup.is_on(store, "github", "o/api"))
        self.assertFalse(setup.is_on(store, "github", "o/web"))

    def test_an_unreadable_posting_check_is_not_checked(self) -> None:
        # @scenario answer-service: A posting check that cannot be read is shown as not checked
        w = world(self)
        c = find(checks(w), "linear", "ENG")
        self.assertIsNone(c["ok"])
        self.assertIn("named no scopes", c["fix"])
        store = state.load()
        self.assertTrue(setup.is_on(store, "linear", "ENG"))
        setup.turn_off(store, "linear", "ENG", "Linear refused: permission")
        self.assertFalse(setup.is_on(store, "linear", "ENG"))

    def test_a_linear_team_the_relay_cannot_post_in_is_off(self) -> None:
        # @scenario answer-service: A team or channel the relay cannot post in is off
        cfg = json.loads(json.dumps(CONFIG))
        cfg["answer_service"]["linear"]["subscriptions"] = [{"id": "ENG"}, {"id": "OPS"}]
        w = world(self, cfg)
        granted = {**LINEAR_CHECK, "grantedScopes": ["read", "write"], "visibleTeams": ["ENG", "WEB"]}
        w.skill_results["linear-app --identity lbot check"] = (granted, "")
        found = checks(w)
        self.assertTrue(find(found, "linear", "ENG")["ok"])
        ops = find(found, "linear", "OPS")
        self.assertFalse(ops["ok"])
        self.assertIn("team OPS", ops["fix"])
        store = state.load()
        self.assertTrue(setup.is_on(store, "linear", "ENG"))
        self.assertFalse(setup.is_on(store, "linear", "OPS"))
        # A missing write scope fails every team's check, whether linear-app
        # listed the teams or could not.
        for teams in ({"visibleTeams": ["ENG", "OPS"]}, {"visibleTeamsError": "Linear refused"}):
            with self.subTest(teams=teams):
                w.skill_results["linear-app --identity lbot check"] = (
                    {**LINEAR_CHECK, "grantedScopes": ["read"], **teams}, "")
                found = checks(w)
                for team in ("ENG", "OPS"):
                    self.assertFalse(find(found, "linear", team)["ok"])
                    self.assertIn("write scope", find(found, "linear", team)["fix"])
                self.assertFalse(setup.is_on(state.load(), "linear", "ENG"))

    def test_teams_linear_app_could_not_list_leave_the_check_not_checked(self) -> None:
        # The scenario's last clause: a check that could not read the teams.
        # @scenario answer-service: A team or channel the relay cannot post in is off
        # @scenario answer-service: A posting check that cannot be read is shown as not checked
        w = world(self)
        w.skill_results["linear-app --identity lbot check"] = (
            {**LINEAR_CHECK, "grantedScopes": ["read", "write"],
             "visibleTeamsError": "could not read the teams the app user can see: Linear answered 500"}, "")
        c = find(checks(w), "linear", "ENG")
        self.assertIsNone(c["ok"])
        self.assertIn("Linear answered 500", c["fix"])
        self.assertTrue(setup.is_on(state.load(), "linear", "ENG"))

    def test_an_opening_reruns_a_failed_check(self) -> None:
        # @scenario answer-service: An opening reruns a failed check
        w = world(self)
        store = state.load()
        setup.turn_off(store, "discord", "111", "missing access")
        state.save(store)
        w.open()
        self.assertTrue(setup.is_on(state.load(), "discord", "111"))


class RetryRelays(unittest.TestCase):
    def world(self, relay: str) -> World:
        """A service opened while the relay's own check failed."""
        w = world(self)
        self.good = w.skill_results[f"{relay} check"]
        w.skill_results[f"{relay} check"] = (None, "down")
        w.open()
        self.calls: list[str] = []
        real = w.skill_json

        def spy(name: str, script: str, args: list[str], stdin: str | None = None) -> tuple[dict[str, Any] | None, str]:
            if "check" in args:
                self.calls.append(f"{name} {' '.join(args)}")
            return real(name, script, args, stdin)
        patch = mock.patch.object(host, "skill_json", spy)
        patch.start()
        self.addCleanup(patch.stop)
        return w

    def poll(self) -> tuple[dict[str, Any], list[str]]:
        """A poll's reply and the checks it ran."""
        self.calls.clear()
        with mock.patch.object(surfaces, "linear_items", return_value=([], "2026-10-20T09:00:00Z")) as self.linear, \
                mock.patch.object(sources, "read_new", return_value="no") as self.discord:
            out = cast(dict[str, Any], sources.poll({"command": "poll", "session_id": "s1"}))
        return out, list(self.calls)

    def test_a_relay_check_that_passes_at_a_poll_turns_its_channels_on(self) -> None:
        # @scenario answer-service: A relay check that passes at a poll turns its channels on
        relay = "linear-app --identity lbot"
        w = self.world(relay)
        w.question("linear:ENG-1:11", surface="linear", channel_key="linear:ENG", status="pending",
                   thread={"surface": "linear", "issue": "ENG-1", "issue_id": "i1", "message": "11"})
        store = state.load()
        store.setdefault("pending", {})["linear:ENG-1:11"] = {
            "question": "linear:ENG-1:11", "text": "Yes.", "why": "off", "returns": "check"}
        state.save(store)
        _, ran = self.poll()
        self.assertEqual(ran, [f"{relay} check"])
        self.linear.assert_not_called()
        self.assertFalse(setup.is_on(state.load(), "linear", "ENG"))
        w.skill_results[f"{relay} check"] = self.good
        out, ran = self.poll()
        self.assertEqual(ran, [f"{relay} check"])
        self.linear.assert_called_once()
        self.assertEqual([q["state"] for q in out["questions"] if q["id"] == "linear:ENG-1:11"], ["open"])
        self.assertEqual(state.load().get("relay_accounts", {}).get("linear"), "lin-relay")
        self.assertEqual(self.poll()[1], [])

    def test_the_poll_a_relay_comes_back_at_knows_its_account(self) -> None:
        # @scenario answer-service: A relay check that passes at a poll turns its channels on
        relay = "linear-app --identity lbot"
        w = self.world(relay)
        w.skill_results[f"{relay} check"] = self.good
        store = state.load()
        store["relay_accounts"] = {}
        state.save(store)
        with mock.patch.object(sources, "poll_linear") as read:
            self.poll()
        self.assertIn("lin-relay", str(read.call_args.args[2]))

    def test_a_relay_changed_in_setup_during_a_poll_keeps_its_own_result(self) -> None:
        # @scenario answer-service: A failed identity check turns off its whole surface
        w = self.world("discord-bot --identity dbot")
        w.skill_results["discord-bot --identity dbot check"] = self.good
        w.skill_results["discord-bot --identity newbot check"] = (None, "no token")

        def save(cfg: Any) -> None:
            section = json.loads(json.dumps(CONFIG["answer_service"]))
            section["discord"]["relay"] = "newbot"
            section["discord"]["subscriptions"].pop()
            setup.save({"command": "setup.save", "session_id": "s1", "config": section})
        with mock.patch.object(sources, "fetch_lore", save):
            self.poll()
        found = state.load().get("checks", {})
        self.assertIs(found["discord:"]["ok"], False)
        # The save also removed channel 222.
        self.assertNotIn("discord:222", found)

    def test_an_old_relays_posting_pass_does_not_stand_for_a_new_relay(self) -> None:
        # @scenario answer-service: A relay check that passes at a poll turns its channels on
        # A poll that overlaps a change of relay in setup may save the old pass.
        w = self.world("linear-app --identity lbot")
        section = json.loads(json.dumps(CONFIG["answer_service"]))
        section["linear"]["relay"] = "lbot2"
        config.save_answer_service(section)
        store = state.load()
        store.setdefault("checks", {})["linear:ENG"] = {
            "surface": "linear", "channel": "ENG", "name": "relay can post", "ok": True, "relay": "lbot"}
        state.save(store)
        w.skill_results["linear-app --identity lbot2 check"] = (
            {**cast(dict[str, Any], self.good[0]), "grantedScopes": ["read"]}, "")
        self.poll()
        self.assertIs(state.load().get("checks", {})["linear:ENG"]["ok"], False)

    def test_an_answer_kept_before_a_check_that_passed_elsewhere_returns(self) -> None:
        # @scenario answer-service: A pending answer returns to the queue once its channel passes its check
        relay = "linear-app --identity lbot"
        for where in ("setup", "an overlapped poll"):
            with self.subTest(where=where):
                w = self.world(relay)
                w.skill_results[f"{relay} check"] = self.good
                qid = "linear:ENG-1:11"

                def keep(cfg: Any) -> None:
                    w.question(qid, surface="linear", channel_key="linear:ENG", status="pending",
                               thread={"surface": "linear", "issue": "ENG-1", "issue_id": "i1", "message": "11"})
                    store = state.load()
                    store.setdefault("pending", {})[qid] = {
                        "question": qid, "text": "Yes.", "why": "off", "returns": "check"}
                    state.save(store)
                if where == "setup":
                    keep(None)
                    setup.status({"command": "setup.status", "session_id": "s1"})
                else:
                    with mock.patch.object(sources, "fetch_lore", keep):
                        self.poll()
                out, _ = self.poll()
                self.assertEqual([q["state"] for q in out["questions"] if q["id"] == qid], ["open"])

    def test_a_relay_check_that_still_fails_is_run_again(self) -> None:
        # @scenario answer-service: A relay check that still fails keeps its channels off
        self.world("discord-bot --identity dbot")
        for _ in range(2):
            out, ran = self.poll()
            self.assertEqual(ran, ["discord-bot --identity dbot check"])
            self.discord.assert_not_called()
            self.assertEqual(out["ok"], True)

    def test_a_failed_posting_check_alone_waits_for_the_next_opening(self) -> None:
        # @scenario answer-service: A failed posting check alone waits for the next opening
        w = self.world("linear-app --identity lbot")
        w.skill_results["linear-app --identity lbot check"] = self.good
        w.skill_results["discord-bot --identity dbot check --channel 111"] = (
            {"ok": True, "defaultChannel": {"permissions": {**OPEN_PERMISSIONS, "sendMessages": False}}}, "")
        w.open()
        w.skill_results["discord-bot --identity dbot check --channel 111"] = (OPEN_CHANNEL, "")
        self.assertEqual(self.poll()[1], [])
        self.assertFalse(setup.is_on(state.load(), "discord", "111"))

    def test_a_relay_that_passes_reruns_only_the_posting_checks_not_passed(self) -> None:
        # @scenario answer-service: A relay that passes shows which of its channels stay off
        relay = "discord-bot --identity dbot"
        w = self.world(relay)
        closed: dict[str, Any] = {"ok": True, "defaultChannel": {
            "permissions": {**OPEN_PERMISSIONS, "sendMessages": False}}}
        w.skill_results[f"{relay} check --channel 111"] = (closed, "")
        store = state.load()
        setup.turn_off(store, "discord", "111", "unread")
        state.save(store)
        w.skill_results[f"{relay} check"] = self.good
        out, ran = self.poll()
        # 222's posting check passed at the opening: on Discord it runs
        # even when the relay's own check fails.
        self.assertEqual(ran, [f"{relay} check", f"{relay} check --channel 111"])
        self.assertEqual([c.args[1] for c in self.discord.call_args_list], ["222"])
        self.assertEqual([n for n in out["notices"] if "111" in n["text"]],
                         [{"kind": "channel-off", "text": "relay can post (111): give the bot sendMessages in channel 111"}])

    def test_the_github_relays_check_waits_for_the_rate_limits_reset(self) -> None:
        # @scenario answer-service: The GitHub relay's check waits for the rate limit's reset
        relay = "github-app --identity answers"
        w = self.world(relay)
        store = state.load()
        store["rate_limited_until"] = state.iso(w.now + datetime.timedelta(minutes=20))
        state.save(store)
        self.assertEqual(self.poll()[1], [])
        w.now += datetime.timedelta(minutes=20)
        self.assertEqual(self.poll()[1], [f"{relay} check"])


class Branches(unittest.TestCase):
    def branch(self, w: World) -> list[dict[str, Any]]:
        return [c for c in checks(w) if c.get("channel") == "o/api" and "branch" in c["name"]]

    def test_a_rule_refusing_direct_pushes_is_shown_with_its_fix(self) -> None:
        # @scenario answer-service: A rule that refuses direct pushes is shown with its fix
        w = world(self)
        w.gh["rules/branches/questions"] = (0, json.dumps([{"type": "pull_request"}]), "")
        push = self.branch(w)[0]
        self.assertFalse(push["ok"])
        self.assertIn("exempt the questions branch", push["fix"])

    def test_an_unprotected_branch_passes(self) -> None:
        # @scenario answer-service: An unprotected or missing questions branch passes
        # @scenario answer-service: A person without admin access is told to ask an admin
        w = world(self)
        w.gh["rules/branches/questions"] = (0, "[]", "")
        push, guard = self.branch(w)
        self.assertTrue(push["ok"])
        self.assertFalse(guard["ok"])
        self.assertIn("blocking force pushes and deletion", guard["fix"])
        self.assertIn("ask an admin", guard["fix"])

    def test_unreadable_rules_are_not_checked_and_get_the_suggestion(self) -> None:
        # @scenario answer-service: Unreadable branch rules leave the check not checked
        # @scenario answer-service: Unreadable branch rules still get the suggestion
        w = world(self)
        w.gh["rules/branches/questions"] = (1, "", "HTTP 403")
        push, guard = self.branch(w)
        self.assertIsNone(push["ok"])
        self.assertIn("could not tell whether a rule", guard["fix"])

    def test_setup_sets_no_rule_and_a_guarded_branch_gets_no_suggestion(self) -> None:
        # @scenario answer-service: Setup leaves branch rules as they are
        # @scenario answer-service: A branch already guarded gets no suggestion
        w = world(self)
        w.gh["collaborators/adam/permission"] = (0, json.dumps({"permission": "admin"}), "")
        calls: list[list[str]] = []
        real = w.run_gh

        def spy(args: list[str], env: dict[str, str] | None = None) -> tuple[int, str, str]:
            calls.append(args)
            return real(args, env)
        with mock.patch("github.run_gh", spy):
            push, guard = self.branch(w)
        self.assertTrue(push["ok"] and guard["ok"])
        self.assertNotIn("fix", guard)
        self.assertFalse(any("-X" in a or "PUT" in a or "POST" in a for a in calls))


class Saving(unittest.TestCase):
    def test_a_save_keeps_other_keys_and_reads_only_its_own(self) -> None:
        # @scenario answer-service: The answer service reads only its keys of the configuration
        # @scenario answer-service: Each surface's object names its relay identity and channels
        world(self, {**CONFIG, "other": {"x": 1}})
        out = cast(dict[str, Any], setup.save({"command": "setup.save", "session_id": "s1", "login": "adam",
                                               "config": CONFIG["answer_service"]}))
        self.assertTrue(out["ok"])
        saved = json.loads(common.config_path().read_text())
        self.assertEqual(saved["other"], {"x": 1})
        self.assertEqual(saved["answer_service"]["discord"]["user"], "900")
        self.assertEqual(config.load().answer_service["github"].get("relay"), "answers")

    def test_no_token_is_written(self) -> None:
        # @scenario answer-service: No token is written into the configuration
        world(self)
        for section in ({"linear": {"relay": "lbot", "token": "lin_api_x"}},
                        {"linear": {"relay": "lbot", "subscriptions": [{"id": "ENG", "key": "lin_api_x"}]}},
                        {"github": {"relay": "answers", "user": "1"}}):
            with self.assertRaises(Refused):
                config.save_answer_service(cast(Any, section))
        self.assertNotIn("lin_api_x", common.config_path().read_text())

    def test_the_persons_linear_email_becomes_their_user_id(self) -> None:
        # @scenario answer-service: The person's Linear email becomes their user id
        w = world(self)
        asked: list[tuple[dict[str, Any], str | None]] = []

        def linear(query: str, variables: dict[str, Any], relay: str | None) -> tuple[dict[str, Any] | None, str]:
            asked.append((variables, relay))
            found = [{"id": "u-7"}] if variables.get("email") == "maya@example.com" else []
            return {"users": {"nodes": found}, "teams": {"nodes": []}}, ""
        section = json.loads(json.dumps(CONFIG["answer_service"]))
        section["linear"]["user"] = "maya@example.com"
        with mock.patch.object(host, "linear", linear):
            out = cast(dict[str, Any], setup.save({"command": "setup.save", "session_id": "s1",
                                                   "config": section, "login": "adam"}))
            self.assertTrue(out["ok"], out)
            saved = json.loads(common.config_path().read_text())["answer_service"]["linear"]
            self.assertEqual(saved["user"], "u-7")
            self.assertNotIn("maya@example.com", common.config_path().read_text())
            self.assertEqual([a for a in asked if "email" in a[0]], [({"email": "maya@example.com"}, "lbot")])
            self.assertNotIn("unsaved", out)
        del w

    def save_unmatched(self, saved_user: str | None, data: dict[str, Any] | None) -> tuple[dict[str, Any], str]:
        """Saves a new Discord channel with an email whose lookup gives data."""
        cfg = json.loads(json.dumps(CONFIG))
        cfg["answer_service"]["linear"].pop("user", None)
        if saved_user is not None:
            cfg["answer_service"]["linear"]["user"] = saved_user
        world(self, cfg)

        def linear(query: str, variables: dict[str, Any], relay: str | None) -> tuple[dict[str, Any] | None, str]:
            return (data, "Linear answered 502") if "email" in variables else ({"teams": {"nodes": []}}, "")
        section = json.loads(json.dumps(cfg["answer_service"]))
        section["linear"]["user"] = "nobody@example.com"
        section["discord"]["subscriptions"].append({"id": "999"})
        with mock.patch.object(host, "linear", linear):
            out = cast(dict[str, Any], setup.save({"command": "setup.save", "session_id": "s1",
                                                   "config": section, "login": "adam"}))
        return out, common.config_path().read_text()

    def test_an_unmatched_email_saves_the_rest_and_keeps_the_user(self) -> None:
        # @scenario answer-service: A Linear email that cannot be matched leaves the saved user unchanged
        none: dict[str, Any] = {"users": {"nodes": []}}
        cases: list[tuple[dict[str, Any] | None, str]] = [(none, "nobody@example.com"), (None, "Linear answered 502")]
        for data, why in cases:
            with self.subTest(why=why):
                out, text = self.save_unmatched("u-7", data)
                self.assertTrue(out["ok"], out)
                self.assertIn(why, out["unsaved"])
                self.assertIn(why, out["checks"][0]["fix"])
                saved = json.loads(text)["answer_service"]
                self.assertEqual(saved["linear"]["user"], "u-7")
                self.assertIn({"id": "999"}, saved["discord"]["subscriptions"])
                self.assertEqual(out["config"], saved)
                self.assertNotIn("nobody@example.com", text)

    def test_an_unmatched_email_with_no_saved_user_saves_none(self) -> None:
        # @scenario answer-service: A Linear email that cannot be matched leaves the saved user unchanged
        # A saved value that is not a user id counts as no saved user.
        for before in (None, "old@example.com", "lin adam"):
            with self.subTest(before=before):
                out, text = self.save_unmatched(before, {"users": {"nodes": []}})
                self.assertTrue(out["ok"], out)
                self.assertNotIn("user", json.loads(text)["answer_service"]["linear"])
                self.assertEqual(out["checks"][0]["name"], "your Linear user")

    def test_a_save_writes_a_new_login(self) -> None:
        # No scenario: setup's login is saved beside the answer service's section.
        world(self)
        setup.save({"command": "setup.save", "session_id": "s1", "login": "maya",
                    "config": CONFIG["answer_service"]})
        self.assertEqual(config.load().login, "maya")

    def test_setup_asks_for_the_login(self) -> None:
        # @scenario answer-service: Setup asks for the GitHub login of a Discord-only person
        world(self, {"answer_service": {"discord": CONFIG["answer_service"]["discord"]}})
        out = cast(dict[str, Any], setup.status({"command": "setup.status", "session_id": "s1"}))
        self.assertFalse(out["complete"])
        self.assertIn("every answer file", out["checks"][0]["fix"])

    def test_setup_offers_the_channels_and_runs_again(self) -> None:
        # @scenario answer-service: Setup offers the person's channels
        # @scenario answer-service: Setup runs again on request
        world(self)
        out = cast(dict[str, Any], setup.status({"command": "setup.status", "session_id": "s1"}))
        ids = {(c["surface"], c["id"]): c["subscribed"] for c in out["candidates"]}
        self.assertEqual(ids[("github", "o")], False)
        self.assertEqual(ids[("github", "o/api")], True)
        self.assertEqual(ids[("discord", "111")], True)
        self.assertEqual(out["config"]["github"]["subscriptions"], ["o/api", "o/web"])


class Guess(unittest.TestCase):
    def test_a_guess_names_subscribed_repositories(self) -> None:
        # @scenario answer-service: A guess naming repositories is saved with its evidence
        # This test checks which repositories the guess names, not that the evidence is saved.
        # @scenario answer-service: A channel whose history names no repository is asked about
        w = world(self)
        w.skill_results["discord-bot --identity dbot read --channel 111 --limit 100"] = (
            {"ok": True, "messages": [{"content": "see https://github.com/o/web/pull/4"},
                                      {"content": "o/api#12 broke, and x/y too"}]}, "")
        out = cast(dict[str, Any], setup.guess_repos({"command": "setup.guess-repos", "session_id": "s1",
                                                      "surface": "discord", "channel": "111",
                                                      "config": CONFIG["answer_service"]}))
        self.assertEqual(out["repos"], ["o/api", "o/web"])
        w.skill_results["discord-bot --identity dbot read --channel 111 --limit 100"] = (
            {"ok": True, "messages": [{"content": "nothing here"}]}, "")
        out = cast(dict[str, Any], setup.guess_repos({"command": "setup.guess-repos", "session_id": "s1",
                                                      "surface": "discord", "channel": "111",
                                                      "config": CONFIG["answer_service"]}))
        self.assertEqual(out["repos"], [])


class GuessBeforeSaving(unittest.TestCase):
    DRAFT: dict[str, Any] = {"github": {"relay": "g", "subscriptions": ["o/api"]},
             "linear": {"relay": "draft-lbot", "user": "Maya@example.com", "subscriptions": []},
             "discord": {"relay": "draft-dbot", "subscriptions": []}}

    def guess(self, surface: str, channel: str, draft: dict[str, Any]) -> dict[str, Any]:
        return cast(dict[str, Any], setup.guess_repos(cast(Any, {
            "command": "setup.guess-repos", "session_id": "s1", "surface": surface, "channel": channel,
            "config": draft})))

    def test_a_linear_team_is_guessed_with_the_unsaved_relay_and_email(self) -> None:
        # @scenario answer-service: A team added before the first save has its repositories guessed from the screen
        world(self, {})
        store = state.load()
        store.setdefault("checks", {}).pop(setup.member_key("ENG"), None)
        state.save(store)
        asked: list[tuple[str, dict[str, Any], str | None]] = []
        members: list[tuple[str | None, str, str]] = []

        def linear(query: str, variables: dict[str, Any], relay: str | None) -> tuple[dict[str, Any] | None, str]:
            asked.append((query, variables, relay))
            if "email" in variables:
                return {"users": {"nodes": [{"id": "u-7"}]}}, ""
            return {"issues": {"nodes": [{"attachments": {"nodes": [{"url": "https://github.com/o/api/pull/3"}]}}]}}, ""

        def member(relay: str | None, team: str, user: str) -> bool:
            members.append((relay, team, user))
            return True
        with mock.patch.object(host, "linear", linear), mock.patch.object(surfaces, "linear_member", member):
            out = self.guess("linear", "ENG", self.DRAFT)
        self.assertEqual(out["repos"], ["o/api"])
        self.assertEqual(members, [("draft-lbot", "ENG", "u-7")])
        self.assertEqual({relay for _, _, relay in asked}, {"draft-lbot"})
        self.assertFalse(common.config_path().exists() and "linear" in common.config_path().read_text())
        self.assertNotIn(setup.member_key("ENG"), state.load().get("checks", {}))

    def test_an_email_no_user_holds_says_why_the_team_was_not_guessed(self) -> None:
        # No scenario: an email no user holds fails the guess, which reads the
        # person's membership of the team by their Linear user.
        world(self, {})

        def linear(query: str, variables: dict[str, Any], relay: str | None) -> tuple[dict[str, Any] | None, str]:
            return {"users": {"nodes": []}}, ""
        with mock.patch.object(host, "linear", linear):
            out = self.guess("linear", "ENG", self.DRAFT)
        self.assertFalse(out["ok"])
        self.assertIn("Maya@example.com", out["error"])

    def test_a_saved_user_id_is_used_as_it_is(self) -> None:
        # No scenario: a user id is used as given; only an email is turned into one.
        world(self, {})
        draft: dict[str, Any] = {**self.DRAFT, "linear": {"relay": "draft-lbot", "user": "u-9"}}
        members: list[str] = []

        def member(relay: str | None, team: str, user: str) -> bool:
            members.append(user)
            return True
        with mock.patch.object(host, "linear", return_value=({"issues": {"nodes": []}}, "")), \
                mock.patch.object(surfaces, "linear_member", member):
            out = self.guess("linear", "ENG", draft)
        self.assertEqual((out["ok"], out["repos"], members), (True, [], ["u-9"]))

    def test_a_discord_channel_is_guessed_with_the_unsaved_relay(self) -> None:
        # @scenario answer-service: A team added before the first save has its repositories guessed from the screen
        # Discord's part: the channel is read with the relay on screen.
        w = world(self, {})
        w.skill_results["discord-bot --identity draft-dbot read --channel 111 --limit 100"] = (
            {"ok": True, "messages": [{"content": "see https://github.com/o/api/pull/4"}]}, "")
        self.assertEqual(self.guess("discord", "111", self.DRAFT)["repos"], ["o/api"])


class GuessRefused(unittest.TestCase):
    def test_a_failed_read_says_why(self) -> None:
        # No scenario: a guess that cannot read the channel gives the reason.
        w = world(self)
        w.skill_results["discord-bot --identity dbot read --channel 111 --limit 100"] = (None, "no access")
        asked: list[tuple[str, str]] = [("discord", "111"), ("linear", "ENG")]
        for surface, channel in asked:
            with self.subTest(surface=surface), mock.patch.object(host, "linear", return_value=(None, "no access")):
                out = cast(dict[str, Any], setup.guess_repos(cast(Any, {
                    "command": "setup.guess-repos", "session_id": "s1", "surface": surface, "channel": channel,
                    "config": CONFIG["answer_service"]})))
                self.assertFalse(out["ok"])
                self.assertIn("no access", out["error"])

    def test_a_session_without_the_lock_guesses_nothing(self) -> None:
        # No scenario: a session without the lock guesses nothing.
        world(self)
        out = cast(dict[str, Any], setup.guess_repos({"command": "setup.guess-repos", "session_id": "other",
                                                      "surface": "discord", "channel": "111",
                                                      "config": CONFIG["answer_service"]}))
        self.assertTrue(out["lock_lost"])

    def test_a_discord_channel_is_not_read_without_a_relay(self) -> None:
        # No scenario: with no relay on screen, no bot reads the channel.
        w = world(self, {})
        w.skill_results["discord-bot --identity default read --channel 111 --limit 100"] = ({"ok": True, "messages": []}, "")
        out = cast(dict[str, Any], setup.guess_repos({"command": "setup.guess-repos", "session_id": "s1",
                                                      "surface": "discord", "channel": "111", "config": {}}))
        self.assertFalse(out["ok"])
        self.assertIn("no Discord relay", out["error"])


def lore_origin(clone: Any) -> str | None:
    return "o/lore"


class Lore(unittest.TestCase):
    def test_setup_creates_the_repository_and_entry(self) -> None:
        # @scenario answer-service: Setup creates the repository and its configuration entry
        w = world(self)
        made: list[list[str]] = []

        def gh(args: list[str], env: dict[str, str] | None = None) -> tuple[int, str, str]:
            made.append(args)
            return 0, "", ""
        path = str(w.home / "lore")
        with mock.patch("github.run_gh", gh), mock.patch.object(config, "origin_repository", lore_origin):
            out = setup.create_lore({"command": "setup.create-lore", "session_id": "s1", "repository": "o/lore",
                                     "path": path, "serves": ["o"]})
            self.assertTrue(out["ok"])
            self.assertEqual(made[0], ["repo", "create", "o/lore", "--private"])
            self.assertEqual(made[1][:3], ["repo", "clone", "o/lore"])
            self.assertEqual(len(made), 2)
            lore = config.load().lore
        self.assertEqual((lore[0].path, lore[0].owners), (path, ("o",)))


class Found4(unittest.TestCase):
    def test_guessing_repos_reads_no_team_the_person_is_not_a_member_of(self) -> None:
        # @scenario answer-service: A team the person left is no longer shown
        # Setup's part: a team the person is not in is not read for a guess.
        w = world(self)
        w.members = set()
        read: list[str] = []

        def linear(query: str, variables: dict[str, Any], relay: str | None) -> tuple[dict[str, Any] | None, str]:
            read.append(query)
            return {"issues": {"nodes": [{"attachments": {"nodes": [{"url": "https://github.com/o/api/pull/3"}]}}]}}, ""
        with mock.patch.object(host, "linear", linear):
            out = cast(dict[str, Any], setup.guess_repos({"command": "setup.guess-repos", "session_id": "s1",
                                                          "surface": "linear", "channel": "ENG",
                                                      "config": CONFIG["answer_service"]}))
        self.assertFalse(out["ok"])
        self.assertEqual([q for q in read if "issues(" in q], [])

    def test_an_email_in_other_case_finds_the_user(self) -> None:
        # @scenario answer-service: The person's Linear email becomes their user id
        world(self)

        def linear(query: str, variables: dict[str, Any], relay: str | None) -> tuple[dict[str, Any] | None, str]:
            # Linear's `eq` compares case-sensitively, `eqIgnoreCase` does not.
            email = str(variables.get("email", ""))
            if "eqIgnoreCase: $email" in query:
                hit = email.lower() == "maya@example.com"
            else:
                hit = email == "maya@example.com"
            return {"users": {"nodes": [{"id": "u-7"}] if hit else []}, "teams": {"nodes": []}}, ""
        section = json.loads(json.dumps(CONFIG["answer_service"]))
        section["linear"]["user"] = "Maya@Example.com"
        with mock.patch.object(host, "linear", linear):
            out = cast(dict[str, Any], setup.save({"command": "setup.save", "session_id": "s1",
                                                   "config": section, "login": "adam"}))
        self.assertTrue(out["ok"], out)
        self.assertEqual(json.loads(common.config_path().read_text())["answer_service"]["linear"]["user"], "u-7")


class MemberSurvivors(unittest.TestCase):
    def test_a_linear_user_that_is_not_an_id_is_refused(self) -> None:
        # No scenario: a saved answer_service.linear.user holds only a Linear
        # user id; an email is turned into one before the save.
        world(self)
        section = json.loads(json.dumps(CONFIG["answer_service"]))
        section["linear"]["user"] = "not an id!"
        out = cast(dict[str, Any], setup.save({"command": "setup.save", "session_id": "s1",
                                               "config": section, "login": "adam"}))
        self.assertFalse(out["ok"])
        self.assertIn("answer_service.linear.user must be a Linear user id", out["error"])

    def test_an_empty_linear_user_is_no_user(self) -> None:
        # @scenario answer-service: A membership that cannot be read keeps the team hidden
        cfg = json.loads(json.dumps(CONFIG))
        cfg["answer_service"]["linear"]["user"] = ""
        world(self, cfg)
        store = state.load()
        with mock.patch.object(surfaces, "linear_member", side_effect=AssertionError("no read")):
            self.assertFalse(setup.check_member(store, config.load(), "ENG"))
        self.assertIn("no Linear user", store.get("checks", {})[setup.member_key("ENG")].get("fix", ""))

    def test_the_relay_s_membership_read(self) -> None:
        # @scenario answer-service: A membership that cannot be read keeps the team hidden
        cases: list[tuple[tuple[dict[str, Any] | None, str], bool | str]] = [
            (({"teams": {"nodes": [{"members": {"nodes": [{"id": "u-7"}]}}]}}, ""), True),
            (({"teams": {"nodes": [{"members": {"nodes": []}}]}}, ""), False),
            ((None, "Linear answered 500"), "Linear answered 500"),
            (({"teams": {"nodes": []}}, ""), "the Linear relay sees no team ENG"),
        ]
        for reply, want in cases:
            with self.subTest(want=want), mock.patch.object(host, "linear", return_value=reply):
                self.assertEqual(REAL_LINEAR_MEMBER("lbot", "ENG", "u-7"), want)


# The real function: every World replaces surfaces.linear_member with a fake.
REAL_LINEAR_MEMBER = surfaces.linear_member


class Survivors(unittest.TestCase):
    def test_the_github_relay_posts_as_its_bot_account(self) -> None:
        w = world(self)
        checks(w)
        self.assertEqual(state.load().get("relay_accounts", {}).get("github"), "answers[bot]")

    def test_a_branch_blocking_only_force_pushes_is_not_guarded(self) -> None:
        w = world(self)
        w.gh["rules/branches/questions"] = (0, json.dumps([{"type": "non_fast_forward"}]), "")
        guard = [c for c in checks(w) if c.get("channel") == "o/api" and "branch" in c["name"]][1]
        self.assertFalse(guard["ok"])

    def test_a_discord_user_that_is_not_an_id_is_refused(self) -> None:
        world(self)
        with self.assertRaises(Refused):
            config.save_answer_service(cast(Any, {"discord": {"relay": "dbot", "user": "maya"}}))


class Found(unittest.TestCase):
    def test_the_linear_relays_user_id_comes_from_its_check(self) -> None:
        w = World(self)
        w.lock()
        w.skill_results["linear-app --identity lbot check"] = (LINEAR_CHECK, "")
        store = state.load()
        store["relay_accounts"] = {}
        setup.run_checks(config.load(), store)
        self.assertEqual(store.get("relay_accounts", {}).get("linear"), "lin-relay")

    def test_the_discord_relays_user_id_comes_from_its_check(self) -> None:
        # @scenario answer-service: A tag line naming the relay reaches the relay's person
        # A `<@id>` tag line can name the relay only once setup has stored its id.
        w = world(self)
        w.skill_results["discord-bot --identity dbot check"] = ({**DISCORD_CHECK, "userId": "555"}, "")
        store = state.load()
        store["relay_accounts"] = {}
        setup.run_checks(config.load(), store)
        self.assertEqual(store.get("relay_accounts", {}).get("discord"), "dbot")
        self.assertEqual(store.get("relay_accounts", {}).get("discord-id"), "555")
        self.assertEqual(sources.me(config.load(), store).relays.get("discord"), "555")

    def test_a_discord_check_without_the_bots_user_id_keeps_discord_off(self) -> None:
        # @scenario answer-service: A relay whose check gives no user id keeps Discord off
        w = world(self)
        w.skill_results["discord-bot --identity dbot check"] = (
            {k: v for k, v in DISCORD_CHECK.items() if k != "userId"}, "")
        store = state.load()
        shown = setup.run_checks(config.load(), store)
        [check] = [c for c in shown if c["name"] == "discord relay dbot passes its check"]
        self.assertEqual((check["ok"], check.get("fix")),
                         (False, "update the discord-bot skill: its check gave no user id for the bot"))
        self.assertFalse(setup.is_on(store, "discord", "111"))

    def test_discord_is_off_while_no_user_id_is_saved(self) -> None:
        w = world(self)
        w.lock()
        w.skill_results["discord-bot --identity dbot check"] = (DISCORD_CHECK, "")
        store = state.load()
        self.assertTrue(setup.is_on(store, "discord", "111"))
        del store.get("relay_accounts", {})["discord-id"]
        self.assertFalse(setup.is_on(store, "discord", "111"))
        self.assertFalse(setup.posts_to(store, config.load(), "discord", "111"))
        self.assertTrue(setup.is_on(store, "github", "o/api"))
        setup.recheck(store)
        self.assertTrue(setup.is_on(store, "discord", "111"))

    def test_the_relays_user_id_comes_from_check_once(self) -> None:
        # @scenario answer-service: The relay's user id comes from check
        w = World(self)
        w.lock()
        w.skill_results["linear-app --identity lbot check"] = (LINEAR_CHECK, "")
        store = state.load()
        store["relay_accounts"] = {}
        setup.run_checks(config.load(), store)
        state.save(store)
        asked: list[str] = []

        def skill_json(name: str, script: str, args: list[str], stdin: str | None = None) -> tuple[Any, str]:
            asked.append(" ".join([name, *args]))
            return None, "not faked"
        with mock.patch("service.host.skill_json", skill_json):
            person = sources.me(config.load(), state.load())
        self.assertTrue(person.names_relay("lin-relay", "linear"))
        self.assertEqual([a for a in asked if "check" in a], [])
        self.assertNotIn("token", json.dumps(state.load()).lower())

    def test_a_pending_answer_returns_where_no_check_reads_posting_rights(self) -> None:
        # @scenario answer-service: Where no check reads posting rights, the identity's own check returns the answer
        # The channel's posting rights cannot be read, so the relay
        # identity's own passing check puts the pending answer back in the queue.
        from test_relay import post, preview, ready
        w = world(self)
        ready(w, surface="discord", url="discord:111/11", re_url="discord:111/11",
              thread={"surface": "discord", "channel": "111", "message": "11"}, channel_key="discord:111")
        w.sent = surfaces.Sent(
            False, why="Missing Permissions (50013)", refusal="permission")
        self.assertEqual(post(preview(text="Yes"))["status"], "pending")
        # The channel's permissions cannot be read now, but the relay's own check passes.
        w.skill_results["discord-bot --identity dbot check --channel 111"] = ({"ok": True}, "")
        store = state.load()
        setup.recheck(store)
        self.assertEqual(state.questions(store)["github:o/api#7:11"].get("status"), "open")
        self.assertEqual(store.get("pending", {})["github:o/api#7:11"]["text"], "Yes")
        posting = find(cast(list[dict[str, Any]], setup.run_checks(config.load(), store)), "discord", "111")
        self.assertIsNone(posting["ok"])
        self.assertIn("not checked", posting.get("fix", ""))

    def test_a_team_off_after_a_refused_token_request_is_on_once_the_relays_check_passes(self) -> None:
        # @scenario answer-service: A refused token request is a refusal for lack of permission
        from test_relay import post, preview, ready
        w = world(self)
        ready(w, surface="linear", url="https://linear.app/o/issue/ENG-1#comment-11",
              re_url="https://linear.app/o/issue/ENG-1#comment-11", channel_key="linear:ENG",
              thread={"surface": "linear", "issue": "ENG-1", "issue_id": "i-1", "parent": "c-0", "message": "11"})
        answered: dict[str, Any] = {"ok": False, "error": "Linear answered 400: Invalid client: client is invalid",
                    "status": 400, "tokenRequest": True}
        with mock.patch.object(host, "skill", return_value=host.Done(1, json.dumps(answered), "")):
            w.sent = REAL_POST("lbot", {"surface": "linear", "issue": "ENG-1", "issue_id": "i-1"}, "User says: Yes")
        self.assertEqual(post(preview(text="Yes"))["status"], "pending")
        store = state.load()
        self.assertFalse(setup.is_on(store, "linear", "ENG"))
        # linear-app's own check needs a token too, so it fails while Linear
        # refuses token requests, and the answer stays pending.
        w.skill_results["linear-app --identity lbot check"] = (None, answered["error"])
        setup.recheck(store)
        self.assertFalse(setup.is_on(store, "linear", "ENG"))
        self.assertEqual(state.questions(store)["github:o/api#7:11"].get("status"), "pending")
        w.skill_results["linear-app --identity lbot check"] = (
            {**LINEAR_CHECK, "grantedScopes": ["read", "write"], "visibleTeams": ["ENG"]}, "")
        setup.recheck(store)
        self.assertTrue(setup.is_on(store, "linear", "ENG"))
        self.assertEqual(state.questions(store)["github:o/api#7:11"].get("status"), "open")
        self.assertEqual(store.get("pending", {})["github:o/api#7:11"]["text"], "Yes")

    def test_setup_offers_the_teams_past_the_first_page(self) -> None:
        # @scenario answer-service: Setup offers the person's teams past the first page
        world(self)

        def linear(query: str, variables: dict[str, Any], relay: str | None) -> tuple[dict[str, Any] | None, str]:
            def team(key: str) -> dict[str, Any]:
                return {"key": key, "name": key, "members": {"nodes": [{"id": "lin-adam"}]}}
            if variables.get("after") == "c1":
                return {"teams": {"nodes": [team("ZED")], "pageInfo": {"hasNextPage": False, "endCursor": "c2"}}}, ""
            return {"teams": {"nodes": [team("ABC")], "pageInfo": {"hasNextPage": True, "endCursor": "c1"}}}, ""
        with mock.patch.object(host, "linear", linear):
            offered = [c["id"] for c in setup.candidates(config.load()) if c["surface"] == "linear"]
        self.assertEqual([t for t in offered if t in ("ABC", "ZED")], ["ABC", "ZED"])

    def test_setup_says_when_a_page_of_teams_could_not_be_read(self) -> None:
        # @scenario answer-service: Setup says when the Linear teams could not be read
        world(self)

        def linear(query: str, variables: dict[str, Any], relay: str | None) -> tuple[dict[str, Any] | None, str]:
            if variables.get("after") == "c1":
                return None, "Linear answered 429: Rate limit exceeded"
            return {"teams": {"nodes": [], "pageInfo": {"hasNextPage": True, "endCursor": "c1"}}}, ""
        with mock.patch.object(host, "linear", linear):
            out = cast(dict[str, Any], setup.status({"command": "setup.status", "session_id": "s1"}))
        shown = [c for c in out["checks"] if c["name"] == "Linear's teams can be listed"]
        self.assertEqual([(c["surface"], c["ok"], c["fix"]) for c in shown],
                         [("linear", False, "Linear's teams could not be read: Linear answered 429: "
                                            "Rate limit exceeded")])
        self.assertTrue(any(c["id"] == "ENG" for c in out["candidates"]))

    def test_an_unsubscribed_channels_check_is_dropped(self) -> None:
        cfg: dict[str, Any] = {"login": "adam", "lore": [],
                               "answer_service": {"github": {"relay": "answers", "subscriptions": ["o/api", "o/web"]}}}
        w = World(self, cfg)
        w.lock()
        w.skill_results["github-app --identity answers check"] = (
            {"ok": True, "app": "answers", "permissions": {"issues": "write", "pull_requests": "write"},
             "repositoryNames": ["o/api"]}, "")
        store = state.load()
        setup.recheck(store)
        state.save(store)
        cfg["answer_service"]["github"]["subscriptions"] = ["o/api"]
        w.config(cfg)
        store = state.load()
        self.assertEqual([n["text"] for n in setup.recheck(store) if "o/web" in n["text"]], [])


if __name__ == "__main__":
    unittest.main()
