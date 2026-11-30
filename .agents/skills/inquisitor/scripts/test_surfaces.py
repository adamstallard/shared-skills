"""Tests for service/surfaces.py: reading GitHub answers, Linear URLs and
mentions, and the relay posts' private files, with the host commands
faked."""

import json
import os
import stat
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import github
import qtext
from service import host, state, surfaces


class Files(unittest.TestCase):
    def setUp(self) -> None:
        p = mock.patch.dict(os.environ, {"XDG_STATE_HOME": tempfile.mkdtemp()})
        p.start()
        self.addCleanup(p.stop)

    def test_a_relay_posts_file_is_private_and_deleted(self) -> None:
        # @scenario answer-service: A post's text file is private
        # @scenario answer-service: A relay post's file is gone once it is posted
        # @scenario answer-service: A Discord relay post has no header and pings whom the person names
        # @scenario answer-service: An unmatched Discord name is shown to the person
        seen: list[tuple[int, int, str, list[str]]] = []
        paths: list[Path] = []

        def skill_json(name: str, script: str, args: list[str], stdin: str | None = None) -> tuple[dict[str, Any] | None, str]:
            path = Path(args[args.index("--message-file") + 1])
            paths.append(path)
            seen.append((stat.S_IMODE(path.stat().st_mode), stat.S_IMODE(path.parent.stat().st_mode),
                         path.read_text(), args))
            if len(seen) > 1:
                return None, "Discord refused: Missing Access (50001)"
            return {"ok": True, "messageId": "9", "url": "u", "warnings": ["@maya matched no single member"]}, ""
        thread: state.Thread = {"surface": "discord", "channel": "111", "message": "5"}
        with mock.patch.object(host, "skill_json", skill_json):
            ok = surfaces.post("dbot", thread, "User says: ask @maya, see #ops")
            refused = surfaces.post("dbot", thread, "User says: the password is hunter2")
        self.assertTrue(ok.ok)
        self.assertEqual(ok.warnings, ("@maya matched no single member",))
        self.assertEqual(refused.refusal, "permission")
        self.assertEqual([(m, d) for m, d, _, _ in seen], [(0o600, 0o700)] * 2)
        self.assertEqual(seen[0][2], "User says: ask @maya, see #ops")
        self.assertFalse(any(a in seen[0][3] for a in ("--agent", "--session", "--project")))
        self.assertIn("--reply-to", seen[0][3])
        self.assertFalse(any(p.exists() for p in paths))

    def test_the_linear_relay_waits_on_linear_app(self) -> None:
        sent = surfaces.post("lbot", {"surface": "linear", "issue": "ENG-1"}, "User says: yes")
        self.assertFalse(sent.ok)
        self.assertIn("task 6.4", sent.why)
        for other in (surfaces.edit("lbot", {"surface": "linear", "issue": "ENG-1"}, "c-1", "User says: no"),
                      surfaces.delete("lbot", {"surface": "linear", "issue": "ENG-1"}, "c-1")):
            self.assertFalse(other.ok)
            self.assertIn("task 6.4", other.why)


class GitHubRelayPosts(unittest.TestCase):
    def test_a_github_relay_post_goes_through_github_apps_api(self) -> None:
        # @scenario answer-service: A GitHub relay post goes through github-app's api
        calls: list[tuple[str, str, list[str], str | None]] = []
        answers = iter([host.Done(0, '{"id": 9, "html_url": "u", "created_at": "t"}', ""),
                        host.Done(0, '{"html_url": "u2"}', ""), host.Done(0, "", ""),
                        host.Done(1, "", "github_app: GitHub answered 403 to POST: Resource not accessible")])

        def skill(name: str, script: str, args: list[str], stdin: str | None = None) -> host.Done:
            calls.append((name, script, args, stdin))
            return next(answers)
        thread: state.Thread = {"surface": "github", "repository": "o/api", "number": 5}
        with mock.patch.object(host, "skill", skill):
            posted = surfaces.post("answers", thread, "User says: $(rm -rf ~) `x`")
            edited = surfaces.edit("answers", thread, "9", "User says: no")
            deleted = surfaces.delete("answers", thread, "9")
            refused = surfaces.post("answers", thread, "User says: yes")
        self.assertEqual((posted.ok, posted.id, posted.url), (True, "9", "u"))
        self.assertEqual((edited.ok, edited.url, deleted.ok), (True, "u2", True))
        self.assertEqual(refused.refusal, "permission")
        self.assertEqual([c[:2] for c in calls], [("github-app", "github_app.py")] * 4)
        self.assertEqual([c[2] for c in calls[:3]], [
            ["--identity", "answers", "api", "-X", "POST", "repos/o/api/issues/5/comments", "-F", "body=@-"],
            ["--identity", "answers", "api", "-X", "PATCH", "repos/o/api/issues/comments/9", "-F", "body=@-"],
            ["--identity", "answers", "api", "-X", "DELETE", "repos/o/api/issues/comments/9"]])
        # The texts go on standard input, as written; a delete sends none.
        self.assertEqual([c[3] for c in calls[:3]], ["User says: $(rm -rf ~) `x`", "User says: no", None])


class GitHubReads(unittest.TestCase):
    def test_an_etag_and_a_rate_limit_are_read(self) -> None:
        # @scenario answer-service: An unchanged list is read with its ETag
        asked: list[list[str]] = []

        def gh(args: list[str], env: dict[str, str] | None = None) -> tuple[int, str, str]:
            asked.append(args)
            if "If-None-Match: \"e1\"" in args:
                return 1, "HTTP/2.0 304 Not Modified\nEtag: \"e1\"\n\n", ""
            return 1, ("HTTP/2.0 403 Forbidden\nX-Ratelimit-Remaining: 0\nX-Ratelimit-Reset: 1792490400\n\n"
                       "{\"message\": \"API rate limit exceeded\"}"), ""
        with mock.patch.object(github, "run_gh", gh):
            unchanged = surfaces.gh_get("repos/o/api/issues", "\"e1\"")
            limited = surfaces.gh_get("repos/o/api/issues")
        self.assertEqual(unchanged.status, 304)
        self.assertEqual(limited.status, 403)
        self.assertEqual(limited.reset, "2026-10-20T10:00:00Z")
        self.assertEqual(asked[0][:3], ["api", "-i", "repos/o/api/issues"])


class LinearReads(unittest.TestCase):
    def test_linear_urls_and_mentions(self) -> None:
        # @scenario answer-service: A Linear mention follows the user, not the name
        # Each user mention node gives its user's id, nested nodes included,
        # in node order; no name is read.
        self.assertEqual(surfaces.linear_url("https://linear.app/o/issue/ENG-12/fix-retries#comment-0a1b2c3d"),
                         "https://linear.app/o/issue/ENG-12#comment-0a1b2c3d")
        data = {"type": "doc", "content": [{"type": "suggestion_userMentions", "attrs": {"id": "u-maya"}},
                                           {"type": "paragraph", "content": [
                                               {"type": "suggestion_userMentions", "attrs": {"id": "u-bob"}}]}]}
        self.assertEqual(surfaces.linear_mentions(data), ["u-maya", "u-bob"])

    def test_linear_mentions_are_user_mention_nodes_once_each(self) -> None:
        # @scenario answer-service: A Linear mention follows the user, not the name
        # Linear's API gives bodyData as a JSON string; only a user mention
        # node with a string id counts, each user once.
        data = {"type": "doc", "content": [
            {"type": "suggestion_userMentions", "attrs": {"id": "u-maya"}},
            {"type": "suggestion_issueMentions", "attrs": {"id": "i-12"}},
            {"type": "image", "attrs": {"id": "img-1"}},
            {"type": "suggestion_userMentions", "attrs": {"id": 7}},
            {"type": "suggestion_userMentions"},
            {"type": "suggestion_userMentions", "attrs": {"id": "u-maya"}}]}
        self.assertEqual(surfaces.linear_mentions(json.dumps(data)), ["u-maya"])

    def test_a_linear_mention_inside_a_blockquote_does_not_count(self) -> None:
        # @scenario answer-service: A Linear mention inside a blockquote does not count
        # Only the blockquote's own subtree is skipped: a mention node after
        # it, or under any other node, still counts.
        data = {"type": "doc", "content": [
            {"type": "blockquote", "content": [{"type": "paragraph", "content": [
                {"type": "suggestion_userMentions", "attrs": {"id": "u-maya"}}]}]},
            {"type": "paragraph", "content": [{"type": "suggestion_userMentions", "attrs": {"id": "u-bob"}}]},
            {"type": "codeBlock", "content": [{"type": "suggestion_userMentions", "attrs": {"id": "u-cy"}}]}]}
        self.assertEqual(surfaces.linear_mentions(json.dumps(data)), ["u-bob", "u-cy"])

    # Comments posted through Linear's API on 2026-11-29 (task 0.47 in the
    # inquisitor change's tasks.md), keyed `<case>-at` where the mention was
    # written as `@<displayName>` and `<case>-url` where it was the user's
    # profile URL. Each holds `sent`, the markdown posted, and `bodyData`,
    # what Linear stored.
    MEASURED: dict[str, dict[str, str]] = json.loads(
        (Path(__file__).parent / "fixtures" / "service" / "linear-mentions.json").read_text())
    USER = "ce78bb10-1c74-4878-87cb-b992ad7d4199"

    def test_a_measured_linear_mention_is_its_user_id(self) -> None:
        # @scenario answer-service: A Linear mention follows the user, not the name
        for form in ("at", "url"):
            with self.subTest(form=form):
                self.assertEqual(surfaces.linear_mentions(self.MEASURED[f"plain-{form}"]["bodyData"]), [self.USER])

    def test_a_measured_linear_quote_holds_its_mention_in_a_blockquote(self) -> None:
        # @scenario answer-service: A Linear mention inside a blockquote does not count
        for form in ("at", "url"):
            with self.subTest(form=form):
                self.assertEqual(surfaces.linear_mentions(self.MEASURED[f"quote-{form}"]["bodyData"]), [])

    def test_a_name_in_linear_code_is_no_mention(self) -> None:
        # @scenario answer-service: A Linear mention follows the user, not the name
        # Linear makes no mention node in a fenced code block or a code
        # span, so the name written there names no one.
        for case in ("code_block", "code_span"):
            for form in ("at", "url"):
                with self.subTest(case=case, form=form):
                    self.assertEqual(surfaces.linear_mentions(self.MEASURED[f"{case}-{form}"]["bodyData"]), [])

    def test_a_mention_after_a_quote_line_counts_for_the_hook_alone(self) -> None:
        # @scenario answer-service: On Linear a mention right after a quote line counts for the post hook alone
        # The post hook (qtext.mentions) skips only lines that start with
        # `>`, while Linear carries the next unquoted line into the
        # blockquote. The spec accepts this difference; the test pins it.
        for form in ("at", "url"):
            with self.subTest(form=form):
                case = self.MEASURED[f"lazy-{form}"]
                self.assertEqual(surfaces.linear_mentions(case["bodyData"]), [])
        self.assertEqual([m.name for m in qtext.mentions(self.MEASURED["lazy-at"]["sent"])], ["aura-agent-adam"])

    def test_a_mention_in_a_code_span_counts_for_the_hook_alone(self) -> None:
        # @scenario answer-service: On Linear a mention in a code span counts for the post hook alone
        # The post hook counts a mention in a code span, while Linear makes
        # no mention node there. The spec accepts this difference, as it
        # does the one after a quote line, above.
        for form in ("at", "url"):
            with self.subTest(form=form):
                case = self.MEASURED[f"code_span-{form}"]
                self.assertEqual(surfaces.linear_mentions(case["bodyData"]), [])
                self.assertEqual([m.name for m in qtext.mentions(case["sent"], linear=True)],
                                 ["aura-agent-adam"])

    def test_a_measured_profile_link_is_a_mention_for_the_hook(self) -> None:
        # @scenario answer-service: A Linear profile link in a post to Linear is a mention
        # The URL's last segment is the user's display name, and Linear
        # stored each profile link as the same mention node as
        # `@<displayName>` (none in a code block). So for each measured case,
        # the hook finds the same names in the link's body as in the `@` one.
        for case in ("plain", "quote", "lazy", "code_block"):
            with self.subTest(case=case):
                hook = [m.name for m in qtext.mentions(self.MEASURED[f"{case}-url"]["sent"], linear=True)]
                at = [m.name for m in qtext.mentions(self.MEASURED[f"{case}-at"]["sent"])]
                self.assertEqual(hook, at)


if __name__ == "__main__":
    unittest.main()
