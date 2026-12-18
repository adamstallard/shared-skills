"""Tests for reach's reads through gh, with gh's answers canned."""

import json
import unittest
from unittest import mock

from reach_gh import GITHUB_APP, GhGitHub, app_access


class Canned(GhGitHub):
    def __init__(self, answers: dict[str, tuple[int, str, str]], identity: str | None = None) -> None:
        super().__init__(identity)
        self.answers = answers
        self.calls: list[list[str]] = []

    def _gh(self, args: list[str]) -> tuple[int, str, str]:
        self.calls.append(args)
        for key, answer in self.answers.items():
            if key in " ".join(args):
                return answer
        return 1, "", "gh: Not Found (HTTP 404)"


class Reads(unittest.TestCase):
    def test_public_and_private(self) -> None:
        gh = Canned({"repos/o/pub": (0, json.dumps({"full_name": "o/pub", "private": False,
                                                    "visibility": "public", "default_branch": "trunk"}), ""),
                     "repos/o/priv": (0, json.dumps({"full_name": "o/priv", "private": True,
                                                     "visibility": "private"}), "")})
        info = gh.repo("o/pub")
        self.assertEqual((info.public, info.default_branch), (True, "trunk"))
        self.assertFalse(gh.repo("o/priv").public)

    def test_opt_out_list_from_labeled_events(self) -> None:
        events = [[{"event": "labeled", "label": {"name": "reach-opt-outs"}, "issue": {"number": 4}},
                   {"event": "unlabeled", "label": {"name": "reach-opt-outs"}, "issue": {"number": 4}},
                   {"event": "labeled", "label": {"name": "bug"}, "issue": {"number": 5}}]]
        gh = Canned({"issues/events": (0, json.dumps(events), "")})
        self.assertEqual(gh.labelled_ever("o/r", "reach-opt-outs"), [4])

    def test_missing_file_and_deleted_comment(self) -> None:
        gh = Canned({})
        self.assertIsNone(gh.default_file("o/r", "reach/kinds/x.md"))
        self.assertIsNone(gh.comment("o/r", 9))

    def test_hidden_reason(self) -> None:
        from reach_gh import Comment
        gh = Canned({"graphql": (0, json.dumps({"data": {"node": {"isMinimized": True, "minimizedReason": "spam"}}}), "")})
        self.assertEqual(gh.hidden(Comment(9, "u", "a", "b", "t", "N_9")), "spam")
        self.assertNotIn("mutation", " ".join(gh.calls[0]))

    def test_app_reads_through_github_app(self) -> None:
        with mock.patch("subprocess.run", side_effect=OSError("not run")) as run:
            GhGitHub("reach")._gh(["api", "x"])  # pyright: ignore[reportPrivateUsage]
        self.assertEqual(run.call_args.args[0][:6], ["python3", "-I", str(GITHUB_APP), "--identity", "reach", "gh"])

    def test_app_access_complete(self) -> None:
        a = app_access({"commitsAs": "r[bot] <1+r[bot]@users.noreply.github.com>", "repositoryNames": ["O/R"],
                        "permissions": {"issues": "write", "contents": "write", "pull_requests": "write"}}, "o/r")
        self.assertEqual((a.login, a.lacking), ("r[bot]", ()))


if __name__ == "__main__":
    unittest.main()
