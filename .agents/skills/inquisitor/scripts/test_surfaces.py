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

    def run_linear(self, answers: list[dict[str, Any] | str]) -> tuple[list[surfaces.Sent], list[tuple[list[str], int, int, str | None]]]:
        """Run a post, an edit and a delete on one Linear thread, with
        linear-app faked to give answers in turn. Returns the three Sents,
        then how each command ran: argv, the text file's and folder's modes,
        and its text."""
        seen: list[tuple[list[str], int, int, str | None]] = []
        replies = iter(answers)

        def skill(name: str, script: str, args: list[str], stdin: str | None = None) -> host.Done:
            self.assertEqual((name, script, stdin), ("linear-app", "linear_app.py", None))
            if "--body-file" in args:
                path = Path(args[args.index("--body-file") + 1])
                seen.append((args, stat.S_IMODE(path.stat().st_mode), stat.S_IMODE(path.parent.stat().st_mode),
                             path.read_text()))
                self.paths.append(path)
            else:
                seen.append((args, 0, 0, None))
            reply = next(replies)
            return host.Done(1, "", reply) if isinstance(reply, str) else host.Done(0, json.dumps(reply), "")
        self.paths: list[Path] = []
        thread: state.Thread = {"surface": "linear", "issue": "ENG-1", "issue_id": "i-1", "parent": "c-0"}
        with mock.patch.object(host, "skill", skill):
            sent = [surfaces.post("lbot", thread, "User says: yes"),
                    surfaces.edit("lbot", thread, "c-1", "User says: no"),
                    surfaces.delete("lbot", thread, "c-1")]
        return sent, seen

    def test_a_linear_relay_post_goes_through_linear_app(self) -> None:
        # surfaces.delete is how the service deletes its automatic posts.
        # @scenario answer-service: A Linear relay post goes through linear-app
        # @scenario answer-service: An automatic Linear post is deleted through linear-app
        # @scenario answer-service: A post's text file is private
        url = "https://linear.app/o/issue/ENG-1/fix-retries#comment-0a1b2c3d"
        sent, seen = self.run_linear([{"ok": True, "identity": "lbot", "id": "c-1", "url": url},
                                      {"ok": True, "identity": "lbot", "id": "c-1", "url": url},
                                      {"ok": True, "identity": "lbot", "id": "c-1"}])
        self.assertEqual([s.ok for s in sent], [True, True, True])
        self.assertEqual((sent[0].id, sent[0].url), ("c-1", "https://linear.app/o/issue/ENG-1#comment-0a1b2c3d"))
        self.assertEqual(sent[1].url, "https://linear.app/o/issue/ENG-1#comment-0a1b2c3d")
        post, edit, delete = seen
        self.assertEqual(post[0][:-1], ["--identity", "lbot", "post", "--issue", "i-1", "--parent", "c-0",
                                        "--body-file"])
        self.assertEqual(edit[0][:-1], ["--identity", "lbot", "edit", "--comment", "c-1", "--body-file"])
        self.assertEqual(delete[0], ["--identity", "lbot", "delete", "--comment", "c-1"])
        self.assertEqual([(m, d, t) for _, m, d, t in (post, edit)],
                         [(0o600, 0o700, "User says: yes"), (0o600, 0o700, "User says: no")])
        self.assertFalse(any(p.exists() for p in self.paths))

    def test_a_linear_refusal_is_read_from_what_linear_app_passes_on(self) -> None:
        # A refused post through linear-app: its cause is read from linear-app's output.
        # @scenario answer-service: A Linear relay post goes through linear-app
        forbidden = {"ok": False, "error": "Linear rejected the query: Forbidden", "status": 200,
                     "errors": [{"message": "Forbidden", "extensions": {"code": "FORBIDDEN"}}]}
        refused = {"ok": False, "error": "Linear answered 403: no access", "status": 403, "errors": None}
        rejected = {"ok": False, "error": "Linear rejected the query: Entity not found", "status": 200,
                    "errors": [{"message": "Entity not found", "extensions": {"code": "INVALID_INPUT"}}]}
        sent, _ = self.run_linear([forbidden, refused, rejected])
        self.assertEqual([(s.ok, s.refusal) for s in sent[:2]], [(False, "permission"), (False, "permission")])
        self.assertEqual(sent[0].why, "Linear rejected the query: Forbidden")
        self.assertFalse(sent[2].ok)
        unreached = {"ok": False, "error": "cannot reach Linear: timed out"}
        sent, _ = self.run_linear([unreached, "Traceback: boom", rejected])
        self.assertEqual([s.refusal for s in sent[:2]], ["failed", "failed"])
        self.assertEqual(sent[1].why, "Traceback: boom")
        sent, _ = self.run_linear([rejected, rejected, rejected])
        self.assertEqual(sent[0].refusal, "text")

    def test_a_refused_token_request_is_a_refusal_for_lack_of_permission(self) -> None:
        # @scenario answer-service: A refused token request is a refusal for lack of permission
        # @scenario answer-service: A failed or rate-limited token request is not a refusal
        def kind(status: int, token: bool) -> str | None:
            reply = {"ok": False, "error": f"Linear answered {status}", "status": status,
                     **({"tokenRequest": True} if token else {})}
            return self.run_linear([reply, reply, reply])[0][0].refusal
        self.assertEqual([kind(s, True) for s in (400, 401, 403, 404, 422)], ["permission"] * 5)
        self.assertEqual([kind(s, True) for s in (302, 408, 429, 500, 503)], ["failed"] * 5)
        # commentCreate refused with 400, its token accepted.
        self.assertEqual(kind(400, False), "text")


    def test_output_that_is_not_json_is_a_failed_command(self) -> None:
        # The scenario below says the person is told why nothing was posted.
        # The spec has that reason come from what the skill says, so each of
        # the three failed results (post, edit, delete) carries linear-app's
        # error output as its why, and its refusal is "failed", since Linear
        # gave no answer. Each text file is still deleted.
        # @scenario answer-service: A failed question to the asker or automatic post leaves its question unanswered
        files: list[Path] = []

        def skill(name: str, script: str, args: list[str], stdin: str | None = None) -> host.Done:
            if "--body-file" in args:
                files.append(Path(args[args.index("--body-file") + 1]))
            return host.Done(1, "not json", "Traceback: boom")
        thread: state.Thread = {"surface": "linear", "issue": "ENG-1"}
        with mock.patch.object(host, "skill", skill):
            sent = [surfaces.post("lbot", thread, "User says: yes"),
                    surfaces.edit("lbot", thread, "c-1", "User says: no"),
                    surfaces.delete("lbot", thread, "c-1")]
        self.assertEqual([(s.ok, s.refusal, s.why) for s in sent], [(False, "failed", "Traceback: boom")] * 3)
        self.assertFalse(any(f.exists() for f in files))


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
    # profile URL. Each holds `sent`, the markdown posted, and `body` and
    # `bodyData`, what Linear gave back.
    MEASURED: dict[str, dict[str, str]] = json.loads(
        (Path(__file__).parent / "fixtures" / "service" / "linear-mentions.json").read_text())
    USER = "ce78bb10-1c74-4878-87cb-b992ad7d4199"

    def test_a_measured_linear_mention_is_its_user_id(self) -> None:
        # @scenario answer-service: A Linear mention follows the user, not the name
        for form in ("at", "url"):
            with self.subTest(form=form):
                self.assertEqual(surfaces.linear_mentions(self.MEASURED[f"plain-{form}"]["bodyData"]), [self.USER])

    def test_a_linear_comment_reads_its_author_bot_flag_and_parent(self) -> None:
        # The poll (linear_items) and read_thread build a comment alike: its
        # author, whether a bot wrote it, and what it replies to.
        def node(cid: str, user: Any, actor: Any, parent: Any) -> dict[str, Any]:
            return {"id": cid, "body": "x", "bodyData": None, "createdAt": "2026-11-29T09:00:00Z",
                    "url": f"https://linear.app/o/issue/ENG-1#comment-{cid}", "user": user,
                    "botActor": actor, "parent": parent}
        nodes = [node("c1", {"id": "u-app", "name": "agent", "app": True}, None, {"id": "p1"}),
                 node("c2", {"id": "u-h", "name": "Hana", "app": False}, None, None),
                 node("c3", None, {"id": "b-1", "name": "bot"}, None)]
        want = [("u-app", "agent", True, "p1"), ("u-h", "Hana", False, None), ("b-1", "bot", True, None)]

        def thread(query: str, variables: dict[str, Any], key: str) -> tuple[Any, str]:
            return {"issue": {"comments": {"nodes": nodes}}}, ""

        def issues(query: str, variables: dict[str, Any], key: str) -> tuple[Any, str]:
            return {"issues": {"nodes": [{"id": "i1", "identifier": "ENG-1", "url": "https://linear.app/o/issue/ENG-1",
                                          "description": "d", "createdAt": "2026-11-29T08:00:00Z",
                                          "updatedAt": "2026-11-29T09:00:00Z",
                                          "creator": {"id": "u-h", "name": "Hana", "app": False},
                                          "assignee": None, "comments": {"nodes": nodes}}]}}, ""
        with mock.patch.object(host, "linear", thread):
            msgs = surfaces.read_thread({"surface": "linear", "issue": "ENG-1"}, None)
        assert isinstance(msgs, list)
        with mock.patch.object(host, "linear", issues):
            items = surfaces.linear_items(["i1"], "ENG", "key")
        assert isinstance(items, tuple)
        polled = items[0][0].msgs
        self.assertEqual([m["kind"] for m in polled], ["description", "comment", "comment", "comment"])
        for got in (msgs, polled[1:]):
            self.assertEqual([(m["author"], m["name"], m["bot"], m["reply_to"]) for m in got], want)

    def test_a_tag_line_in_a_measured_linear_body_reaches_its_user(self) -> None:
        # @scenario answer-service: Each item of a bot's post reaches the person its tag line names
        # Linear gives `body` back as it was sent, in both forms of the mention,
        # so the tag line the agent wrote is the line the service reads.
        from service import threads
        me = threads.Me(login="adam", linear=self.USER)
        for form in ("at", "url"):
            with self.subTest(form=form):
                case = self.MEASURED[f"plain-{form}"]
                self.assertEqual(case["body"], case["sent"])
                com = {"id": "c1", "body": "Open questions:\n\n- Should we cache the index?\n  "
                       + case["body"].removeprefix("hello "),
                       "bodyData": case["bodyData"], "createdAt": "2026-11-29T09:00:00Z",
                       "url": "https://linear.app/o/issue/ENG-1#comment-c1",
                       "user": {"id": "app-1", "name": "agent", "app": True}}

                def linear(query: str, variables: dict[str, Any], key: str,
                           com: dict[str, Any] = com) -> tuple[Any, str]:
                    return {"issue": {"comments": {"nodes": [com]}}}, ""
                with mock.patch.object(host, "linear", linear):
                    msgs = surfaces.read_thread({"surface": "linear", "issue": "ENG-1"}, None)
                assert isinstance(msgs, list)
                found = threads.read_thread("linear:ENG-1", msgs, me, set(), False,
                                            "https://linear.app/o/issue/ENG-1")
                self.assertEqual([f.reach for f in found], ["me"])
                self.assertEqual(len(found[0].asked.tags), 1)

    def test_a_measured_linear_mention_labels_its_display_name(self) -> None:
        # @scenario answer-service: Each item of a bot's post reaches the person its tag line names
        # Both forms of the mention store the display name as the node's
        # label, which is how a Linear tag line finds its user.
        for form in ("at", "url"):
            with self.subTest(form=form):
                self.assertEqual(surfaces.linear_labels(self.MEASURED[f"plain-{form}"]["bodyData"]),
                                 {"aura-agent-adam": self.USER})
                self.assertEqual(surfaces.linear_labels(self.MEASURED[f"quote-{form}"]["bodyData"]), {})
        node = {"type": "suggestion_userMentions", "attrs": {"id": "u-bob", "label": 7}}
        self.assertEqual(surfaces.linear_labels({"type": "doc", "content": [node]}), {})
        self.assertEqual(surfaces.linear_mentions({"type": "doc", "content": [node]}), ["u-bob"])

    def test_a_linear_thread_read_again_keeps_its_tag_lines_names(self) -> None:
        # @scenario answer-service: Each item of a bot's post reaches the person its tag line names
        # read_thread, which reads a thread again before a relay post, must
        # route a tagged question as the poll did, so it reads each comment's
        # mentions and their display names too.
        from service import threads
        from test_state import ME
        body_data = {"type": "doc", "content": [{"type": "paragraph", "content": [
            {"type": "suggestion_userMentions", "attrs": {"id": "lin-adam", "label": "adam-l"}}]}]}
        node = {"id": "c1", "body": "Open questions:\n\n- Should we cache the index?\n  @adam-l",
                "bodyData": json.dumps(body_data),
                "createdAt": "2026-10-20T09:00:00Z", "url": "https://linear.app/o/issue/ENG-1#comment-c1",
                "user": {"id": "app-1", "name": "agent", "app": True}, "botActor": None, "parent": None}
        def linear(query: str, variables: dict[str, Any], key: str) -> tuple[Any, str]:
            return {"issue": {"comments": {"nodes": [node]}}}, ""
        with mock.patch.object(host, "linear", linear):
            msgs = surfaces.read_thread({"surface": "linear", "issue": "ENG-1"}, None)
        assert isinstance(msgs, list)
        found = threads.read_thread("linear:ENG-1", msgs, ME, set(), False, "https://linear.app/o/issue/ENG-1")
        self.assertEqual([f.reach for f in found], ["me"])
        self.assertEqual(msgs[0]["mentions"], ["lin-adam"])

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
