"""Tests for tagging: whom a posted question tags."""

import contextlib
import io
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

import config
import tagging
from common import Refused, verdicts_dir
from contracts import TagResult, VerdictRecord
from qtext import UNTAGGED_LINE

HASH = "e" * 64
PICKER: TagResult = {"version": 1, "lines": [], "picker": True}
UNTAGGED: TagResult = {"version": 1, "lines": [UNTAGGED_LINE], "picker": False}


class Tag(unittest.TestCase):
    def setUp(self) -> None:
        self.dir = Path(tempfile.mkdtemp())
        os.chmod(self.dir, 0o700)
        self.access: dict[tuple[str, str], bool | None] = {}
        self.reviewers: dict[str, list[str]] = {}
        self.approver: str | None = None
        self.authors: dict[str, str | None] = {}
        self.called: list[str] = []
        self.configured: str | None = "alice"
        self.gh_user: str | None = "alice"

        def write_access(repository: str, login: str) -> bool | None:
            self.called.append(login)
            return self.access.get((repository, login))

        def approver(decision: str) -> str | None:
            return self.approver

        def author(repository: str, path: str) -> str | None:
            return self.authors.get(path)

        def session_login(configured: str | None) -> str | None:
            return configured if configured == self.gh_user else None

        def load() -> config.Config:
            return config.Config(login=self.configured)

        def reviewers(repository: str) -> list[str] | None:
            return self.reviewers.get(repository)

        patches: list[Any] = [
            mock.patch.dict(os.environ, {"XDG_STATE_HOME": str(self.dir / "state"),
                                         "CLAUDE_CODE_SESSION_ATTENDED": "1"}),
            mock.patch("github.write_access", side_effect=write_access),
            mock.patch("github.decision_approver", side_effect=approver),
            mock.patch("github.last_commit_author", side_effect=author),
            mock.patch("github.session_login", side_effect=session_login),
            mock.patch("github.gh_login", side_effect=lambda: self.gh_user),
            mock.patch("config.load", side_effect=load),
            mock.patch("tagging.reviewers", side_effect=reviewers),
        ]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)

    def tearDown(self) -> None:
        subprocess.run(["rm", "-rf", str(self.dir)], check=True)

    def record(self, **extra: Any) -> None:
        rec: dict[str, Any] = {"version": 1, "hash": HASH, "verdict": "ask", "time": time.time(),
                               "kind": "post", "field": {"recommended": "a", "changes": "b"},
                               "concerns": {"repository": "o/api"}, **extra}
        verdicts_dir().mkdir(parents=True, mode=0o700, exist_ok=True)
        (verdicts_dir() / f"{HASH}.json").write_text(json.dumps(rec))

    def tag(self, identity: str | None = None, persons: tuple[str, ...] = ()) -> TagResult:
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(tagging.run(tagging.TagArgs(hash=HASH, identity=identity,
                                                         persons=persons)), 0)
        return json.loads(out.getvalue())

    def recorded(self) -> VerdictRecord:
        return json.loads((verdicts_dir() / f"{HASH}.json").read_text())

    def test_approver_tagged(self) -> None:
        # @scenario inquisitor: The approver of the earlier decision is tagged
        self.record(related="https://github.com/o/api/pull/3")
        self.approver = "carol"
        self.access[("o/api", "carol")] = True
        self.reviewers["o/api"] = ["dave"]
        self.access[("o/api", "dave")] = True
        self.assertEqual(self.tag(), {"version": 1, "lines": ["@carol"], "picker": False})

    def test_reviewer_next(self) -> None:
        # @scenario inquisitor: A listed reviewer is tagged next
        # @scenario inquisitor: A decision with no known approver is skipped
        self.record(related="https://github.com/o/api/issues/4")
        self.reviewers["o/api"] = ["erin", "dave"]
        self.access[("o/api", "dave")] = True
        self.assertEqual(self.tag()["lines"], ["@dave"])
        self.assertEqual(self.called[:2], ["erin", "dave"])

    def test_collective_reads_lore_reviewers(self) -> None:
        # @scenario inquisitor: An organization's question tags a reviewer from lore
        self.record(concerns={"lore": "o/lore", "asked_from": "o/api"})
        self.reviewers["o/api"] = ["dave"]
        self.access[("o/api", "dave")] = True
        self.reviewers["o/lore"] = ["lena"]
        self.access[("o/lore", "lena")] = True
        self.assertEqual(self.tag()["lines"], ["@lena"])

    def test_last_commit_author_last(self) -> None:
        # @scenario inquisitor: The last commit's author is tagged last
        self.record(files=["src/retry.py"])
        self.authors["src/retry.py"] = "frank"
        self.access[("o/api", "frank")] = True
        self.assertEqual(self.tag()["lines"], ["@frank"])

    def test_last_commit_with_no_account_skipped(self) -> None:
        # @scenario inquisitor: A last commit linked to no GitHub account is skipped
        # Candidates run approver, reviewers, then the last commit's author. With that
        # author skipped, the configured login is tried next.
        self.record(files=["src/retry.py"])
        self.authors["src/retry.py"] = None
        self.access[("o/api", "alice")] = True
        self.assertEqual(self.tag(identity="bot")["lines"], ["@alice"])
        self.assertEqual(self.called, ["alice"])

    def test_session_attended_only_when_the_variable_is_1(self) -> None:
        # @scenario inquisitor: The script tells a person's session by CLAUDE_CODE_SESSION_ATTENDED
        for value, attended in (("1", True), ("0", False), (None, False), ("true", False)):
            with self.subTest(value=value):
                env = {k: v for k, v in os.environ.items() if k != "CLAUDE_CODE_SESSION_ATTENDED"}
                if value is not None:
                    env["CLAUDE_CODE_SESSION_ATTENDED"] = value
                with mock.patch.dict(os.environ, env, clear=True):
                    self.assertEqual(tagging.person_in_session(), attended)
                    # With no candidate and no configured login, a person's
                    # session asks through the picker, and a session with no person
                    # in it posts untagged.
                    self.record()
                    self.configured = None
                    self.assertEqual(self.tag(), PICKER if attended else UNTAGGED)

    def test_malformed_login_skipped(self) -> None:
        # @scenario inquisitor: A malformed login is skipped
        self.record()
        self.reviewers["o/api"] = ["../orgs/x", "dave"]
        self.access[("o/api", "dave")] = True
        self.assertEqual(self.tag()["lines"], ["@dave"])
        self.assertNotIn("../orgs/x", self.called)

    def test_configured_login_tagged_through_app(self) -> None:
        # @scenario inquisitor: The configured login is tagged when no candidate can decide
        # @scenario inquisitor: A post through github-app's gh tags the configured login
        self.record()
        self.access[("o/api", "alice")] = True
        self.assertEqual(self.tag(identity="bot"), {"version": 1, "lines": ["@alice"], "picker": False})
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}):
            self.assertEqual(self.tag(identity="bot")["lines"], ["@alice"])

    def test_tag_for_an_app_post_records_the_identity(self) -> None:
        # @scenario inquisitor: A tag made for an App's post blocks a plain gh post
        # The record holds the identity only while the configured login is tagged for an App's
        # post. A later run of `tag` that tags a reviewer with write access instead, or one with
        # no --identity (here ending in the picker), removes it from the record.
        self.record()
        path = verdicts_dir() / f"{HASH}.json"

        def recorded() -> VerdictRecord:
            return json.loads(path.read_text())

        self.access[("o/api", "alice")] = True
        self.tag(identity="bot")
        self.assertEqual(recorded().get("identity"), "bot")
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)
        self.assertEqual({k: v for k, v in recorded().items() if k != "identity"}["verdict"], "ask")
        self.assertEqual(self.tag(), PICKER)
        self.assertNotIn("identity", recorded())
        self.tag(identity="bot")
        self.reviewers["o/api"] = ["dave"]
        self.access[("o/api", "dave")] = True
        self.assertEqual(self.tag(identity="bot")["lines"], ["@dave"])
        self.assertNotIn("identity", recorded())

    def test_post_as_login_asks_through_picker(self) -> None:
        # @scenario inquisitor: A post by the configured login asks through the picker
        # @scenario inquisitor: github-app's environment alone does not make a post an App's
        self.record()
        self.access[("o/api", "alice")] = True
        with mock.patch.dict(os.environ, {"GITHUB_APP_ACT_AS": "bot", "GIT_AUTHOR_NAME": "x[bot]"}):
            self.assertEqual(self.tag(), PICKER)

    def test_no_configured_login_asks_through_picker(self) -> None:
        # @scenario inquisitor: No configured login means asking through the picker
        self.record()
        self.configured = None
        self.assertEqual(self.tag(identity="bot"), PICKER)
        self.configured, self.gh_user = "maintainer", "contributor"
        self.assertEqual(self.tag(identity="bot"), PICKER)

    def test_headless_does_not_tag_own_login(self) -> None:
        # @scenario inquisitor: A headless session does not tag its own login
        self.record()
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}):
            self.configured = None
            self.assertEqual(self.tag(identity="bot"), UNTAGGED)
            self.configured = "alice"
            self.access[("o/api", "alice")] = True
            self.assertEqual(self.tag(), UNTAGGED)

    def test_no_one_can_decide(self) -> None:
        # @scenario inquisitor: A question no one can decide is posted untagged
        self.record()
        self.access[("o/api", "alice")] = False
        for attended in ("1", "0"):
            with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": attended}):
                self.assertEqual(self.tag(identity="bot"), UNTAGGED)
                self.assertNotIn("identity", self.recorded())

    def test_refusals(self) -> None:
        # @scenario inquisitor: A post holding a question with a category is blocked
        # (tag refuses such a question, saying to ask directly or in the advisory)
        with self.assertRaises(Refused):
            self.tag()
        self.record(verdict="deferred")
        with self.assertRaises(Refused):
            self.tag()
        cat: VerdictRecord = {"version": 1, "hash": HASH, "verdict": "ask", "time": time.time(),
                              "category": "vulnerability"}
        (verdicts_dir() / f"{HASH}.json").write_text(json.dumps(cat))
        with self.assertRaises(Refused) as cm:
            self.tag()
        self.assertIn("security advisory", str(cm.exception))
        with self.assertRaises(Refused):
            tagging.run(tagging.TagArgs(hash="nothex"))
        self.record()
        with self.assertRaises(Refused):
            tagging.run(tagging.TagArgs(hash=HASH, identity="../bot"))

    def test_each_named_person_is_tagged(self) -> None:
        # @scenario inquisitor: Each person a requiring skill names is tagged
        # zed has no write access, and dave, a listed reviewer with write access, would be
        # tagged without --person. The named people are tagged instead, in order, with no
        # write access checked and no picker.
        self.record(requires="reach")
        self.access[("o/api", "zed")] = False
        self.reviewers["o/api"] = ["dave"]
        self.access[("o/api", "dave")] = True
        self.assertEqual(self.tag(identity="bot", persons=("alice", "zed")),
                         {"version": 1, "lines": ["@alice", "@zed"], "picker": False})
        self.assertEqual(self.called, [])
        self.assertEqual(self.tag(persons=("zed",)),
                         {"version": 1, "lines": ["@zed"], "picker": False})
        # A login named twice, in upper or lower case, gets one tag line.
        self.assertEqual(self.tag(persons=("zed", "Zed", "dave"))["lines"], ["@zed", "@dave"])

    def test_named_own_login_for_an_app_post_records_the_identity(self) -> None:
        # @scenario inquisitor: A tag made for an App's post blocks a plain gh post
        # @scenario inquisitor: A plain post never tags a login that may be its own
        # gh_user makes alice the login a plain gh post goes out as. Tagging her, in any
        # letter case, is safe only for the App's post, so `tag` records the identity in
        # the verdict record; test_hooks' test_app_identity shows a recorded identity
        # blocking a plain gh post. A later run naming only others removes it, as does
        # one where gh reads carol.
        self.record(requires="reach")
        self.tag(identity="bot", persons=("Alice", "zed"))
        self.assertEqual(self.recorded().get("identity"), "bot")
        self.tag(identity="bot", persons=("zed",))
        self.assertNotIn("identity", self.recorded())
        self.tag(identity="bot", persons=("alice", "zed"))
        self.gh_user = "carol"
        self.tag(identity="bot", persons=("alice", "zed"))
        self.assertNotIn("identity", self.recorded())

    def test_person_only_for_a_required_question(self) -> None:
        # @scenario inquisitor: A person is named only for a question a skill requires
        for requires, persons in ((None, ("zed",)), ("reach", ("../x",)), ("reach", ("zed", "-x"))):
            with self.subTest(requires=requires, persons=persons):
                if requires is None:
                    self.record()
                else:
                    self.record(requires=requires)
                before = (verdicts_dir() / f"{HASH}.json").read_bytes()
                out = io.StringIO()
                with contextlib.redirect_stdout(out), self.assertRaises(Refused):
                    tagging.run(tagging.TagArgs(hash=HASH, identity="bot", persons=persons))
                self.assertEqual(out.getvalue(), "")
                self.assertEqual((verdicts_dir() / f"{HASH}.json").read_bytes(), before)
        # A question that concerns no repository is about one person's way of working,
        # which is never posted, whoever is named.
        self.record(requires="reach", concerns={})
        with self.assertRaises(Refused):
            self.tag(persons=("zed",))

    def test_own_login_asked_not_tagged(self) -> None:
        # @scenario inquisitor: The post's own login is asked, not tagged
        # The post goes out as alice, the login `gh api user` reads.
        self.record(requires="reach")
        self.assertEqual(self.tag(persons=("alice", "zed")),
                         {"version": 1, "lines": ["@zed"], "picker": True})
        self.assertEqual(self.tag(persons=("ALICE",)), PICKER)
        with mock.patch.dict(os.environ, {"CLAUDE_CODE_SESSION_ATTENDED": "0"}):
            self.assertEqual(self.tag(persons=("alice",)),
                             {"version": 1, "lines": [], "picker": False})
            self.assertEqual(self.tag(persons=("alice", "zed")),
                             {"version": 1, "lines": ["@zed"], "picker": False})
        # Through an App the post goes out as the App's bot login, which ends in `[bot]`
        # and so is never a --person: alice is tagged.
        self.assertEqual(self.tag(identity="bot", persons=("alice",))["lines"], ["@alice"])
        # gh gives a login in its registered case; it matches a --person in any case.
        self.gh_user = "Alice"
        self.assertEqual(self.tag(persons=("alice", "zed")),
                         {"version": 1, "lines": ["@zed"], "picker": True})

    def test_unreadable_own_login_never_tags_it(self) -> None:
        # @scenario inquisitor: A plain post never tags a login that may be its own
        # When gh cannot read the login a plain post goes out as, any named login may be it.
        # So `tag` refuses for a plain post and records nothing. For an App's post it prints
        # every named login and records the identity; test_hooks' test_app_identity shows
        # that identity blocking a plain gh post.
        self.record(requires="reach")
        self.gh_user = None
        before = (verdicts_dir() / f"{HASH}.json").read_bytes()
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(Refused):
            tagging.run(tagging.TagArgs(hash=HASH, persons=("alice", "zed")))
        self.assertEqual(out.getvalue(), "")
        self.assertEqual((verdicts_dir() / f"{HASH}.json").read_bytes(), before)
        self.assertEqual(self.tag(identity="bot", persons=("alice",))["lines"], ["@alice"])
        self.assertEqual(self.recorded().get("identity"), "bot")

    def test_damaged_record_is_named(self) -> None:
        # The refusal names the record file that is not JSON, for whoever reads it to remove:
        # read_records never deletes such a file, since its age cannot be read.
        verdicts_dir().mkdir(parents=True, mode=0o700, exist_ok=True)
        path = verdicts_dir() / f"{HASH}.json"
        path.write_text("{trunc")
        with self.assertRaises(Refused) as cm:
            self.tag()
        self.assertIn(str(path), str(cm.exception))


if __name__ == "__main__":
    unittest.main()
