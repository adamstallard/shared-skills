#!/usr/bin/env python3
"""Tests for `spec_check.py evidence`, which checks that the evidence behind
each decision record entry still holds, and for the weekly workflow job
and the consistency-read step that use it.

Standard library only:

    python3 test_evidence.py

Each test that runs the command builds a throwaway git repository; the
weekly job and consistency-read tests check the text of the template and
of consistency-read.md. No test reaches the network:
HTTP goes through a fake `http_get`, and gh through a fake `gh` that keeps
the evidence issue in memory.
"""

import contextlib
import io
import json
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import spec_check  # noqa: E402

CLI_BLOB = ("https://github.com/cli/cli/blob/aec38089147ae38264668843fa6126022c56a0e4/"
            "pkg/cmd/api/api.go#L582-L622")
CLI_RAW_OLD = ("https://raw.githubusercontent.com/cli/cli/"
               "aec38089147ae38264668843fa6126022c56a0e4/pkg/cmd/api/api.go")
CLI_RAW_NOW = "https://raw.githubusercontent.com/cli/cli/HEAD/pkg/cmd/api/api.go"


def record(cap, *entries):
    return (f"# {cap}: constraints, rejected alternatives and rationale\n\n## Rationale\n\n"
            + "\n".join(entries))


def rationale(title, *evidence):
    return (f"- **Rationale: {title}**\n  Some reasoning.\n"
            + "".join(f"  Evidence: {e}\n" for e in evidence))


def constraint_record(cap, evidence, lost_because=None):
    """A record with one Constraint entry, whose Evidence line is
    `evidence` as given, and optionally one Rejected entry."""
    text = (f"# {cap}: constraints, rejected alternatives and rationale\n\n## Constraints\n\n"
            "- **Constraint: Keep it.**\n  Because: it holds.\n"
            f"  Evidence: {evidence}\n  Holds while: always.\n  Paths: a.txt\n")
    if lost_because is not None:
        text += ("\n## Rejected\n\n- **Rejected: Drop it.**\n  Facing: a problem.\n"
                 f"  Lost because: {lost_because}\n  Instead: keep it.\n  Paths: a.txt\n")
    return text


class Repo:
    """A throwaway repository with decision records under openspec/specs."""

    def __init__(self, test):
        self.path = pathlib.Path(tempfile.mkdtemp(prefix="spec-check-evidence-")).resolve()
        test.addCleanup(shutil.rmtree, self.path, ignore_errors=True)
        self.git("init", "-q", "-b", "main")
        self.git("config", "user.name", "Test")
        self.git("config", "user.email", "t@example.com")
        self.git("config", "commit.gpgsign", "false")

    def git(self, *args):
        return subprocess.run(["git", "-C", str(self.path), *args], check=True,
                              capture_output=True, text=True).stdout.strip()

    def write(self, rel, text):
        p = self.path / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text)

    def commit(self, msg="c"):
        self.git("add", "-A")
        self.git("commit", "-q", "--allow-empty", "-m", msg)
        return self.git("rev-parse", "HEAD")


class FakeWeb:
    """http_get answers from a table of URL -> (status, body); a URL not in
    the table answers 200 with an empty body. Every URL asked is logged."""

    def __init__(self, table=None):
        self.table = dict(table or {})
        self.asked = []

    def __call__(self, url):
        self.asked.append(url)
        status, body = self.table.get(url, (200, b""))
        if status >= 400:
            return status, None, f"answers {status}"
        return status, body, ""


class FakeGitHub:
    """A fake gh holding a repository's issues in memory. It answers the
    GraphQL viewer query and the REST calls on issues and comments that
    `evidence --publish` makes, and logs each write."""

    def __init__(self, login="spec-bot", fail_writes=False):
        self.login = login
        self.fail_writes = fail_writes
        self.issues = []   # dicts: number, user, body, state, title, comments
        self.writes = []

    def add(self, user, body, state="open", pull=False):
        issue = {"number": len(self.issues) + 1, "user": {"login": user}, "body": body,
                 "state": state, "title": "t", "comments": []}
        if pull:
            issue["pull_request"] = {}
        self.issues.append(issue)
        return issue

    def __call__(self, repo, *args):
        args = list(args)
        assert args[0] == "api", args
        if args[1] == "graphql":
            return json.dumps({"data": {"viewer": {"login": self.login}}})
        method = args[args.index("-X") + 1] if "-X" in args else "GET"
        path = args[1]
        payload = None
        if "--input" in args:
            payload = json.loads(pathlib.Path(args[args.index("--input") + 1]).read_text())
        if method == "GET":
            m = re.fullmatch(r"repos/\{owner\}/\{repo\}/issues\?(.*)", path)
            assert m, path
            query = dict(kv.split("=", 1) for kv in m.group(1).split("&"))
            assert query["state"] == "open" and query["sort"] == "created" \
                and query["direction"] == "asc", query
            per, page = int(query["per_page"]), int(query["page"])
            listed = [i for i in self.issues if i["state"] == "open"]
            return json.dumps(listed[(page - 1) * per:page * per])
        if self.fail_writes:
            raise spec_check.StackError("`gh api` failed: HTTP 403: Resource not accessible")
        self.writes.append((method, path, payload))
        if method == "POST" and path == "repos/{owner}/{repo}/issues":
            issue = self.add(self.login, payload["body"])
            issue["title"] = payload["title"]
            return json.dumps(issue)
        m = re.fullmatch(r"repos/\{owner\}/\{repo\}/issues/(\d+)(/comments)?", path)
        assert m, path
        issue = self.issues[int(m.group(1)) - 1]
        if m.group(2):
            issue["comments"].append(payload["body"])
        else:
            issue["body"] = payload["body"]
        return json.dumps(issue)


def run(repo, *args, web=None, github=None):
    """(exit code, stdout, stderr) of `spec_check.py evidence` in-process."""
    out, err = io.StringIO(), io.StringIO()
    with contextlib.ExitStack() as stack:
        stack.enter_context(mock.patch.object(spec_check, "http_get", web or FakeWeb()))
        stack.enter_context(mock.patch.object(spec_check, "gh", github or FakeGitHub()))
        stack.enter_context(contextlib.redirect_stdout(out))
        stack.enter_context(contextlib.redirect_stderr(err))
        code = spec_check.main(["evidence", "--repo", str(repo.path), *args])
    return code, out.getvalue(), err.getvalue()


def section(report, heading):
    """The lines of a report's `## <heading> (n)` section."""
    m = re.search(rf"^## {re.escape(heading)} \(\d+\)\n(.*?)(?=^## |\Z)", report, re.M | re.S)
    assert m, f"no section {heading!r} in:\n{report}"
    return m.group(1)


GITHUB_APP = record(
    "github-app",
    rationale("github-app refuses an abbreviated option.",
              "`allow_abbrev` defaults to `True`, https://docs.python.org/3/library/argparse.html"
              "#allow-abbrev", "gh answered `unknown flag`, https://cli.github.com/manual/gh_api"),
    rationale("A token is cached in the keychain.",
              "the keychain docs, https://example.com/gone"))

LINEAR_APP = record(
    "linear-app",
    rationale("A token is refreshed.", "the OAuth docs, https://example.org/oauth"))


class EvidenceReport(unittest.TestCase):

    def setUp(self):
        self.repo = Repo(self)
        self.repo.write("openspec/specs/github-app/decisions.md", GITHUB_APP)
        self.repo.write("openspec/specs/linear-app/decisions.md", LINEAR_APP)
        self.repo.commit()

    # @scenario spec-check: A failed piece is reported and the run exits 0
    def test_a_failed_piece_is_reported_and_the_run_exits_0(self):
        web = FakeWeb({"https://example.com/gone": (404, None)})
        code, out, _ = run(self.repo, web=web)
        self.assertEqual(code, 0)
        failed = section(out, "Failed")
        self.assertIn("Rationale: A token is cached in the keychain.", failed)
        self.assertIn("https://example.com/gone", failed)
        self.assertIn("answers 404", failed)
        holding = section(out, "Holding")
        self.assertIn("3 pieces", holding)
        self.assertIn("claims were not read", holding)
        self.assertEqual(section(out, "Needs a read").strip(), "")
        self.assertEqual(section(out, "Not checked").strip(), "")

    # @scenario spec-check: One record or one entry is checked alone
    def test_one_record_or_one_entry_is_checked_alone(self):
        code, out, _ = run(self.repo, "--capability", "github-app")
        self.assertEqual(code, 0)
        self.assertIn("Checked 3 pieces", out)
        self.assertIn("3 pieces", section(out, "Holding"))
        web = FakeWeb()
        code, out, _ = run(self.repo, "--entry",
                           "Rationale: github-app refuses an abbreviated option.", web=web)
        self.assertEqual(code, 0)
        self.assertIn("Checked 2 pieces", out)
        self.assertEqual(sorted(web.asked), ["https://cli.github.com/manual/gh_api",
                                             "https://docs.python.org/3/library/argparse.html"
                                             "#allow-abbrev"])

    # @scenario spec-check: A run that cannot start exits 2
    def test_an_unknown_capability_or_entry_cannot_be_checked(self):
        code, _, err = run(self.repo, "--capability", "nothing")
        self.assertEqual(code, 2)
        self.assertIn("nothing", err)
        code, _, err = run(self.repo, "--entry", "Rationale: No such entry.")
        self.assertEqual(code, 2)
        self.assertIn("No such entry", err)

    # @scenario spec-check: A page that refuses automated clients is not checked
    def test_a_page_that_refuses_automated_clients_is_not_checked(self):
        web = FakeWeb({"https://example.com/gone": (403, None)})
        code, out, _ = run(self.repo, web=web)
        self.assertEqual(code, 0)
        unchecked = section(out, "Not checked")
        self.assertIn("A token is cached in the keychain.", unchecked)
        self.assertIn("403", unchecked)
        self.assertEqual(section(out, "Failed").strip(), "")

    def test_a_vanished_page_fails_with_410_and_a_url_with_no_host_fails(self):
        self.repo.write("openspec/specs/linear-app/decisions.md", record(
            "linear-app", rationale("A token is refreshed.", "old docs, https://example.org/oauth"),
            rationale("Another.", "a broken link, https:///no-host")))
        web = FakeWeb({"https://example.org/oauth": (410, None)})
        code, out, _ = run(self.repo, "--capability", "linear-app", web=web)
        failed = section(out, "Failed")
        self.assertIn("answers 410", failed)
        self.assertIn("no host", failed)


class Links(unittest.TestCase):

    def setUp(self):
        self.repo = Repo(self)

    def check(self, *evidence, web=None):
        self.repo.write("openspec/specs/cap/decisions.md",
                        record("cap", rationale("Records are kept.", *evidence)))
        self.repo.commit()
        return run(self.repo, web=web)

    # @scenario spec-check: A piece with no link is not checked
    def test_a_piece_with_no_link_is_not_checked(self):
        code, out, _ = self.check("the endpoint is `https://api.linear.app/graphql`")
        self.assertEqual(code, 0)
        unchecked = section(out, "Not checked")
        self.assertIn("Records are kept.", unchecked)
        self.assertIn("holds no link", unchecked)

    # @scenario spec-check: A missing repository file fails
    def test_a_missing_repository_file_fails(self):
        code, out, _ = self.check("task 0.1, [tasks.md](../../changes/x/tasks.md)")
        failed = section(out, "Failed")
        self.assertIn("openspec/changes/x/tasks.md", failed)
        self.assertIn("missing", failed)

    def test_a_present_repository_file_holds(self):
        self.repo.write("openspec/changes/x/tasks.md", "- [x] 0.1\n")
        code, out, _ = self.check("task 0.1, [tasks.md](../../changes/x/tasks.md#L1)")
        self.assertIn("1 pieces", section(out, "Holding"))

    # @scenario spec-check: A bare issue number is not checked
    def test_a_reference_with_no_repository_is_not_checked(self):
        code, out, _ = self.check("igor's issue #211 lists every edit")
        unchecked = section(out, "Not checked")
        self.assertIn("it holds no link to check", unchecked)

    def test_ref_reads_records_and_files_from_that_ref(self):
        self.repo.write("openspec/changes/x/tasks.md", "- [x] 0.1\n")
        self.check("task 0.1, [tasks.md](../../changes/x/tasks.md)")
        (self.repo.path / "openspec/changes/x/tasks.md").unlink()
        self.repo.write("openspec/specs/cap/decisions.md", "not a record\n")
        code, out, _ = run(self.repo, "--ref", "HEAD")
        self.assertEqual(code, 0)
        self.assertIn("at HEAD", out)
        self.assertIn("1 pieces", section(out, "Holding"))
        code, out, _ = run(self.repo, "--ref", "no-such-ref")
        self.assertEqual(code, 2)

    # @scenario spec-check: A URL in a code span is not fetched
    def test_a_url_in_a_code_span_is_not_fetched(self):
        web = FakeWeb()
        self.check("`https://api.linear.app/graphql` takes a query, "
                   "https://linear.app/developers/graphql", web=web)
        self.assertEqual(web.asked, ["https://linear.app/developers/graphql"])

    def test_trailing_punctuation_is_not_part_of_a_url(self):
        web = FakeWeb()
        self.check("the page (https://example.com/a_(b)), and https://example.com/c.", web=web)
        self.assertEqual(web.asked, ["https://example.com/a_(b)", "https://example.com/c"])

    def test_a_constraints_evidence_splits_at_semicolons_outside_code_spans(self):
        web = FakeWeb({"https://example.com/b": (404, None)})
        self.repo.write("openspec/specs/cap/decisions.md", constraint_record(
            "cap", "`a; b` holds, https://example.com/a; and https://example.com/b"))
        self.repo.commit()
        code, out, _ = run(self.repo, web=web)
        self.assertIn("Checked 2 pieces", out)
        failed = section(out, "Failed")
        self.assertIn("https://example.com/b", failed)
        self.assertNotIn("https://example.com/a", failed)

    def test_a_semicolon_inside_quotes_does_not_split_a_piece(self):
        self.repo.write("openspec/specs/cap/decisions.md", constraint_record(
            "cap", 'rule 14, "say what changed; the body says why", https://example.com/rules'))
        self.repo.commit()
        code, out, _ = run(self.repo)
        self.assertIn("Checked 1 pieces", out)
        self.assertIn("1 pieces", section(out, "Holding"))

    def test_a_url_whose_host_cannot_be_parsed_fails_without_stopping_the_run(self):
        code, out, _ = self.check("the API answered at https://[your-host]/api/v1")
        self.assertEqual(code, 0)
        self.assertIn("https://[your-host]/api/v1", section(out, "Failed"))

    def test_a_link_from_the_repository_root_and_one_with_a_query_find_their_files(self):
        self.repo.write("README.md", "x\n")
        self.repo.write("notes.md", "x\n")
        code, out, _ = self.check("[root readme](/README.md) and "
                                  "[notes](../../../notes.md?plain=1#L2)")
        self.assertIn("1 pieces", section(out, "Holding"))

    def test_a_url_in_square_brackets_leaves_the_bracket_out(self):
        web = FakeWeb()
        self.check("see the note [https://example.com/a]", web=web)
        self.assertEqual(web.asked, ["https://example.com/a"])



class Gaps(unittest.TestCase):
    """Dates, splitting at semicolons, code spans, other statuses, and links
    to folders, above the repository, or to this repository's own URLs."""

    def setUp(self):
        self.repo = Repo(self)

    def check(self, *evidence, web=None):
        self.repo.write("openspec/specs/cap/decisions.md",
                        record("cap", rationale("Records are kept.", *evidence)))
        self.repo.commit()
        return run(self.repo, web=web)

    def bullets(self, out, heading):
        return [l for l in section(out, heading).splitlines() if l.startswith("- ")]

    def test_a_piece_with_two_dates_is_listed_by_the_older(self):
        code, out, _ = self.check("read 2026-11-30 and measured 2026-11-02, https://example.com/a")
        (bullet,) = self.bullets(out, "Due a recheck")
        self.assertEqual(bullet, "- 2026-11-02 · `openspec/specs/cap/decisions.md` · "
                                 "**Rationale: Records are kept.** · read 2026-11-30 and "
                                 "measured 2026-11-02, https://example.com/a")

    def test_pieces_split_right_after_a_code_span_and_keep_no_semicolon(self):
        web = FakeWeb({"https://example.com/b": (404, None)})
        self.repo.write("openspec/specs/cap/decisions.md", constraint_record(
            "cap", "ran `gh api`; https://example.com/b"))
        self.repo.commit()
        code, out, _ = run(self.repo, web=web)
        self.assertIn("Checked 2 pieces", out)
        (bullet,) = self.bullets(out, "Failed")
        self.assertTrue(bullet.endswith("** · https://example.com/b"), bullet)

    def test_a_markdown_link_in_a_code_span_is_skipped(self):
        code, out, _ = self.check("`[t](gone.md)` names it")
        self.assertIn("it holds no link to check", section(out, "Not checked"))

    def test_a_page_answering_400_is_not_checked(self):
        web = FakeWeb({"https://example.com/bad": (400, None)})
        code, out, _ = self.check("the page, https://example.com/bad", web=web)
        self.assertIn("answers 400", section(out, "Not checked"))

    def test_a_link_above_the_repository_fails_and_one_to_a_folder_holds(self):
        code, out, _ = self.check("[up](../../../..)")
        self.assertIn("missing from the checked tree", section(out, "Failed"))
        code, out, _ = self.check("[specs](../../specs)")
        self.assertIn("1 pieces", section(out, "Holding"))

    def test_a_missing_file_cited_at_a_commit_gives_its_reason_once(self):
        self.repo.write("a.txt", "a\n")
        sha = self.repo.commit()
        code, out, _ = self.check(f"read at {sha[:7]}, [b](../../../b.md)")
        failed = section(out, "Failed")
        self.assertEqual(failed.count("b.md is missing from the checked tree"), 1, failed)

    def test_this_repositorys_url_at_a_missing_commit_is_not_checked(self):
        self.repo.write("a.txt", "a\n")
        self.repo.git("remote", "add", "origin", "https://github.com/Me/Proj.git")
        missing = "1" * 40
        code, out, _ = self.check(f"https://github.com/me/proj/blob/{missing}/a.txt")
        self.assertIn(f"cannot read a.txt at {missing}", section(out, "Not checked"))

    def test_this_repositorys_url_in_other_letter_case_is_read_locally(self):
        self.repo.write("a.txt", "a\n")
        sha = self.repo.commit()
        self.repo.git("remote", "add", "origin", "https://github.com/me/proj.git")
        web = FakeWeb()
        code, out, _ = self.check(f"https://github.com/ME/PROJ/blob/{sha}/a.txt", web=web)
        self.assertEqual(web.asked, [])
        self.assertIn("1 pieces", section(out, "Holding"))



class FailedComment(unittest.TestCase):
    """A comment that fails to post is posted by the next run."""

    def setUp(self):
        self.repo = Repo(self)

    def check(self, *evidence, args=(), web=None):
        self.repo.write("openspec/specs/cap/decisions.md",
                        record("cap", rationale("Records are kept.", *evidence)))
        self.repo.commit()
        return run(self.repo, *args, web=web)

    def test_a_failed_comment_is_posted_by_the_next_run(self):
        github = FakeGitHub()
        url = "https://example.com/x"
        self.check(f"the page, {url}")
        run(self.repo, "--publish", github=github)
        real = github.__call__

        def no_comments(repo, *args):
            if any(str(a).endswith("/comments") for a in args):
                raise spec_check.StackError("`gh api` failed: HTTP 502")
            return real(repo, *args)

        web = FakeWeb({url: (404, None)})
        code, _, _ = run(self.repo, "--publish", web=web, github=no_comments)
        self.assertEqual(code, 1)
        run(self.repo, "--publish", web=web, github=github)
        (comment,) = github.issues[0]["comments"]
        self.assertIn(url, comment)


class LongBody(unittest.TestCase):
    """A report too long for an issue body is refused before any write."""

    def setUp(self):
        self.repo = Repo(self)

    def check(self, *evidence, web=None):
        self.repo.write("openspec/specs/cap/decisions.md",
                        record("cap", rationale("Records are kept.", *evidence)))
        self.repo.commit()
        return run(self.repo, web=web)

    def test_a_body_too_long_for_an_issue_posts_no_comment(self):
        github = FakeGitHub()
        self.check("a, https://example.com/a")
        run(self.repo, "--publish", github=github)
        long_text = "x" * 70000
        self.check(f"a {long_text}, https://example.com/a")
        code, _, err = run(self.repo, "--publish", web=FakeWeb({"https://example.com/a": (404, None)}),
                           github=github)
        self.assertEqual(code, 1)
        self.assertIn("65536", err)
        self.assertEqual(github.writes[1:], [])


class LiteralNames(unittest.TestCase):
    """A cited file's name is matched as written, never as a pattern."""

    def setUp(self):
        self.repo = Repo(self)

    def check(self, *evidence, args=()):
        self.repo.write("openspec/specs/cap/decisions.md",
                        record("cap", rationale("Records are kept.", *evidence)))
        self.repo.commit()
        return run(self.repo, *args)

    def test_a_file_name_with_a_glob_character_is_compared_by_name(self):
        self.repo.write("docs/a*b.md", "same\n")
        self.repo.write("docs/axxb.md", "old\n")
        sha = self.repo.commit()
        self.repo.write("docs/axxb.md", "new\n")
        for args in ((), ("--ref", "HEAD")):
            _, out, _ = self.check(f"read at {sha[:7]}, [g](../../../docs/a%2Ab.md)", args=args)
            self.assertIn("## Holding (1)", out, (args, out))


class Unsupported(unittest.TestCase):
    """A link to the repository's root, to a submodule, or to a file whose
    name git quotes is not checked."""

    def setUp(self):
        self.repo = Repo(self)

    def report(self, *evidence, args=()):
        self.repo.write("openspec/specs/cap/decisions.md",
                        record("cap", rationale("Records are kept.", *evidence)))
        self.repo.git("add", "openspec")
        self.repo.git("commit", "-q", "-m", "c")
        return run(self.repo, *args)[1]

    # @scenario spec-check: A link to a submodule is not checked
    def test_the_root_a_submodule_and_a_quoted_name_are_not_checked(self):
        for name in ('a"b.md', "back\\slash.md", "trail.md ", "u\x1fs.md", "d\x7fl.md"):
            self.repo.write(name, "x\n")
        self.repo.git("add", "-A")
        # A made-up commit: a submodule's commit lives in its own repository,
        # so git never looks for it here.
        self.repo.git("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},sub")
        (self.repo.path / "sub").mkdir()
        sha = self.repo.commit()
        self.report("[r](/)", f"read at {sha[:7]}, [r](/)", "[s](../../../sub)",
                    f"read at {sha[:7]}, [s](../../../sub)", "[q](../../../a%22b.md)",
                    "[b](../../../back%5Cslash.md)", "[t](../../../trail.md%20)",
                    "[u](../../../u%1Fs.md)", "[d](../../../d%7Fl.md)", "[x](../../../sub/x)")
        for args in ((), ("--ref", "HEAD")):
            out = run(self.repo, *args)[1]
            self.assertIn("## Not checked (10)", out, (args, out))
            self.assertIn("root", out)
            self.assertIn("submodule", out)
            self.assertIn("git quotes", out)


    def write_record(self, *evidence):
        self.repo.write("openspec/specs/cap/decisions.md",
                        record("cap", rationale("Records are kept.", *evidence)))

    def test_a_submodule_is_judged_in_the_tree_checked(self):
        self.write_record("[s](../../../sub)")
        # A made-up commit: a submodule's commit lives in its own repository,
        # so git never looks for it here.
        self.repo.git("add", "-A")
        self.repo.git("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},sub")
        (self.repo.path / "sub").mkdir()
        old = self.repo.commit()
        self.repo.git("rm", "-q", "--cached", "sub")
        self.repo.write("sub/f.md", "x\n")
        self.repo.commit()
        self.assertIn("## Not checked (1)", run(self.repo, "--ref", old)[1])
        self.assertIn("## Holding (1)", run(self.repo)[1])
        # Added but not committed, it is a submodule in the working tree.
        self.repo.git("rm", "-q", "-r", "--cached", "sub")
        self.repo.git("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},sub")
        self.assertIn("## Not checked (1)", run(self.repo)[1])

    def test_a_ref_is_read_for_a_plain_file(self):
        self.write_record("[g](../../../gone.md)")
        self.repo.write("gone.md", "x\n")
        old = self.repo.commit()
        self.repo.git("rm", "-q", "gone.md")
        self.repo.commit()
        self.assertIn("## Holding (1)", run(self.repo, "--ref", old)[1])
        self.assertIn("## Failed (1)", run(self.repo)[1])

    def test_a_folder_holding_a_submodule_is_a_folder(self):
        self.write_record("[f](../../../a/y/f.md)")
        self.repo.write("a/y/f.md", "x\n")
        self.repo.git("add", "-A")
        # A made-up commit: a submodule's commit lives in its own repository,
        # so git never looks for it here.
        self.repo.git("update-index", "--add", "--cacheinfo", f"160000,{'1' * 40},a/x")
        (self.repo.path / "a/x").mkdir()
        self.repo.commit()
        for args in ((), ("--ref", "HEAD")):
            self.assertIn("## Holding (1)", run(self.repo, *args)[1], args)


class Pieces(unittest.TestCase):
    """Pieces follow the record format: each Evidence line of a Rationale
    entry is one piece, as is a Lost because line; only a Constraint's single
    Evidence line splits at semicolons."""

    def setUp(self):
        self.repo = Repo(self)

    def test_a_rationale_evidence_line_with_a_semicolon_is_one_piece(self):
        self.repo.write("openspec/specs/cap/decisions.md", record("cap", rationale(
            "Records are kept.", "a ran; b printed it, https://example.com/a")))
        self.repo.commit()
        out = run(self.repo)[1]
        self.assertIn("Checked 1 pieces", out)
        self.assertIn("1 pieces", section(out, "Holding"))

    def test_a_lost_because_line_with_a_semicolon_is_one_piece(self):
        self.repo.write("openspec/specs/cap/decisions.md", constraint_record(
            "cap", "x, https://example.com/x",
            lost_because="it broke; see https://example.com/y."))
        self.repo.commit()
        out = run(self.repo)[1]
        self.assertIn("Checked 2 pieces", out)
        self.assertIn("2 pieces", section(out, "Holding"))


class LinkForms(unittest.TestCase):
    """The command reads bare http(s) URLs and Markdown links
    `[text](target)` only; anything else is not checked, with why."""

    def setUp(self):
        self.repo = Repo(self)

    def check(self, *evidence):
        self.repo.write("openspec/specs/cap/decisions.md",
                        record("cap", rationale("Records are kept.", *evidence)))
        self.repo.commit()
        web = FakeWeb()
        code, out, _ = run(self.repo, web=web)
        return out, web.asked

    def test_references_and_commit_hashes_are_not_links(self):
        out, asked = self.check("o/r#7, cli/cli@aec3808 and commit deadbeef1234567 said so")
        self.assertEqual(asked, [])
        self.assertIn("it holds no link to check", section(out, "Not checked"))

    def test_a_markdown_link_in_another_form_is_not_checked_and_not_fetched(self):
        for text in ("[wiki](https://en.wikipedia.org/wiki/Foo_(bar))",
                     "[wiki](<https://en.wikipedia.org/wiki/A_(b)>)",
                     '[x](<../../../docs/my notes.md> "the doc")',
                     "[m](mailto:a@b.c)", "[e]()"):
            out, asked = self.check(text)
            self.assertEqual(asked, [], text)
            self.assertIn("a link in a form this command does not read",
                          section(out, "Not checked"), text)

    def test_a_url_holding_a_character_outside_ascii_is_not_checked_and_not_fetched(self):
        for text in ("https://en.wikipedia.org/wiki/Fisher–Yates",
                     "the docs say “limits apply, see https://example.com/doc”"):
            out, asked = self.check(text)
            self.assertEqual(asked, [], text)
            self.assertIn("a link in a form this command does not read",
                          section(out, "Not checked"), text)


class LinkReading(unittest.TestCase):
    """How a link's target is decoded, found and paired with a commit, and
    how much of a piece is read as a link."""

    def setUp(self):
        self.repo = Repo(self)

    def check(self, *evidence, args=(), web=None):
        self.repo.write("openspec/specs/cap/decisions.md",
                        record("cap", rationale("Records are kept.", *evidence)))
        self.repo.commit()
        return run(self.repo, *args, web=web)

    def test_a_percent_encoded_file_link_finds_its_file(self):
        self.repo.write("my file.md", "x\n")
        code, out, _ = self.check("see [m](../../../my%20file.md)")
        self.assertIn("1 pieces", section(out, "Holding"))

    def test_an_unchanged_folder_or_filtered_file_cited_at_a_commit_holds(self):
        self.repo.write(".gitattributes", "*.crlf text eol=crlf\n")
        self.repo.write("dir/a.txt", "a\n")
        self.repo.write("x.crlf", "line\n")
        sha = self.repo.commit()[:7]
        for args in ((), ("--ref", "HEAD")):
            code, out, _ = self.check(f"read at {sha}, [d](../../../dir)",
                                      f"read at {sha}, [c](../../../x.crlf)", args=args)
            self.assertIn("2 pieces", section(out, "Holding"), (args, out))

    def test_a_space_before_the_comma_after_the_commit_still_pairs(self):
        self.repo.write("f.md", "1\n")
        sha = self.repo.commit()[:7]
        self.repo.write("f.md", "2\n")
        code, out, _ = self.check(f"read at {sha} , [f](../../../f.md)")
        self.assertIn("f.md has changed", section(out, "Needs a read"))

    def test_a_github_url_with_www_is_compared(self):
        sha = "a" * 40
        web = FakeWeb({f"https://raw.githubusercontent.com/cli/cli/{sha}/x.go": (200, b"1"),
                       "https://raw.githubusercontent.com/cli/cli/HEAD/x.go": (200, b"2")})
        code, out, _ = self.check(f"https://www.github.com/cli/cli/blob/{sha}/x.go", web=web)
        self.assertIn("x.go has changed", section(out, "Needs a read"))

    def test_escaped_brackets_are_no_link(self):
        code, out, _ = self.check("text \\[x\\](gone.md) here")
        self.assertIn("it holds no link to check", section(out, "Not checked"))

    def test_a_link_in_the_wrong_letter_case_fails(self):
        self.repo.write("f.md", "x\n")
        code, out, _ = self.check("see [F](../../../F.MD)")
        self.assertIn("F.MD is missing", section(out, "Failed"))

    def test_a_url_in_the_text_of_a_markdown_link_is_not_read(self):
        self.repo.write("f.md", "x\n")
        web = FakeWeb()
        code, out, _ = self.check("[https://gone.example/](../../../f.md)", web=web)
        self.assertEqual(web.asked, [])
        self.assertIn("1 pieces", section(out, "Holding"))

    def test_a_url_in_a_markdown_link_is_read_once(self):
        web = FakeWeb({"https://x.com/a": (404, None)})
        code, out, _ = self.check("see [a](https://x.com/a) now", web=web)
        self.assertEqual(section(out, "Failed").count("answers 404"), 1)

    def test_a_body_exactly_at_the_limit_is_published(self):
        github = FakeGitHub()
        self.check("a, https://example.com/a")
        with mock.patch.object(spec_check, "ISSUE_BODY_MAX", 10 ** 6):
            run(self.repo, "--publish", github=github)
        body = github.issues[0]["body"]
        with mock.patch.object(spec_check, "ISSUE_BODY_MAX", len(body)):
            code, _, _ = run(self.repo, "--publish", github=github)
        self.assertEqual(code, 0)


class CitedCode(unittest.TestCase):

    def setUp(self):
        self.repo = Repo(self)
        self.repo.write(".agents/skills/github-app/scripts/github_app.py", "print(1)\n")
        self.old = self.repo.commit()

    def check(self, *evidence, web=None):
        self.repo.write("openspec/specs/github-app/decisions.md", record(
            "github-app", rationale("The gh command runs gh.", *evidence)))
        self.repo.commit()
        return run(self.repo, web=web)

    # @scenario spec-check: Changed code needs a read
    def test_changed_code_needs_a_read(self):
        self.repo.write(".agents/skills/github-app/scripts/github_app.py", "print(2)\n")
        self.repo.commit()
        code, out, _ = self.check(
            f"`gh` adds `GH_TOKEN`, read at {self.old[:7]}, "
            "[github_app.py](../../../.agents/skills/github-app/scripts/github_app.py)")
        self.assertEqual(code, 0)
        read = section(out, "Needs a read")
        self.assertIn(self.old[:7], read)
        self.assertIn(".agents/skills/github-app/scripts/github_app.py", read)

    # @scenario spec-check: A commit written apart from a file link is not compared
    def test_a_commit_written_apart_from_a_file_link_is_not_compared(self):
        self.repo.write(".agents/skills/github-app/scripts/github_app.py", "print(2)\n")
        self.repo.commit()
        code, out, _ = self.check(
            f"`check` at {self.old[:7]} then reported two fields, recorded in task 0.20, "
            "[github_app.py](../../../.agents/skills/github-app/scripts/github_app.py)")
        self.assertIn("1 pieces", section(out, "Holding"))

    def test_unchanged_code_at_a_commit_holds(self):
        code, out, _ = self.check(
            f"read at {self.old[:7]}, "
            "[github_app.py](../../../.agents/skills/github-app/scripts/github_app.py)")
        self.assertIn("1 pieces", section(out, "Holding"))

    def test_code_cited_in_this_repository_by_url_is_compared_with_the_tree(self):
        self.repo.git("remote", "add", "origin", "https://github.com/me/proj.git")
        self.repo.write(".agents/skills/github-app/scripts/github_app.py", "print(3)\n")
        self.repo.commit()
        web = FakeWeb()
        code, out, _ = self.check(
            f"https://github.com/me/proj/blob/{self.old}/.agents/skills/github-app/scripts/"
            "github_app.py#L1", web=web)
        self.assertIn("github_app.py", section(out, "Needs a read"))
        self.assertEqual(web.asked, [])

    # @scenario spec-check: Unchanged code holds
    def test_unchanged_code_holds(self):
        web = FakeWeb({CLI_RAW_OLD: (200, b"func fill() {}\n"),
                       CLI_RAW_NOW: (200, b"func fill() {}\n")})
        code, out, _ = self.check(f"gh fills placeholders, {CLI_BLOB}", web=web)
        self.assertEqual(code, 0)
        self.assertIn("1 pieces", section(out, "Holding"))
        self.assertEqual(sorted(web.asked), sorted([CLI_RAW_OLD, CLI_RAW_NOW]))

    def test_code_changed_on_another_repositorys_default_branch_needs_a_read(self):
        web = FakeWeb({CLI_RAW_OLD: (200, b"func fill() {}\n"),
                       CLI_RAW_NOW: (200, b"func fill(x) {}\n")})
        code, out, _ = self.check(f"gh fills placeholders, {CLI_BLOB}", web=web)
        read = section(out, "Needs a read")
        self.assertIn("pkg/cmd/api/api.go", read)
        self.assertIn("aec38089147a", read)

    # @scenario spec-check: Code gone from the default branch needs a read
    def test_code_gone_from_another_repositorys_default_branch_needs_a_read(self):
        web = FakeWeb({CLI_RAW_OLD: (200, b"x\n"), CLI_RAW_NOW: (404, None)})
        code, out, _ = self.check(f"gh fills placeholders, {CLI_BLOB}", web=web)
        self.assertIn("pkg/cmd/api/api.go is gone", section(out, "Needs a read"))
        self.assertIn("## Failed (0)", out)

    def test_code_gone_from_this_repository_cited_by_url_needs_a_read(self):
        self.repo.git("remote", "add", "origin", "https://github.com/me/proj.git")
        self.repo.git("rm", "-q", ".agents/skills/github-app/scripts/github_app.py")
        self.repo.commit()
        code, out, _ = self.check(
            f"https://github.com/me/proj/blob/{self.old}/.agents/skills/github-app/scripts/"
            "github_app.py#L1")
        self.assertIn("github_app.py is gone", section(out, "Needs a read"))
        self.assertIn("## Failed (0)", out)

    def test_this_repositorys_url_to_a_path_never_there_fails(self):
        self.repo.git("remote", "add", "origin", "https://github.com/me/proj.git")
        code, out, _ = self.check(f"https://github.com/me/proj/blob/{self.old}/a/nope.py")
        self.assertIn("a/nope.py", section(out, "Failed"))

    def test_this_repositorys_url_path_is_normalized(self):
        self.repo.git("remote", "add", "origin", "https://github.com/me/proj.git")
        base = f"https://github.com/me/proj/blob/{self.old}/"
        code, out, _ = self.check(
            base + "docs/../.agents/skills/github-app/scripts/github_app.py",
            base + ".agents/skills/github-app/scripts/github_app.py/")
        self.assertIn("## Failed (0)", out)

    def test_a_partial_clone_missing_the_cited_version_is_not_checked(self):
        self.repo.git("remote", "add", "origin", "https://github.com/me/proj.git")
        self.repo.write("openspec/specs/github-app/decisions.md", record(
            "github-app", rationale("The gh command runs gh.",
                                    f"https://github.com/me/proj/blob/{self.old}/.agents/"
                                    "skills/github-app/scripts/github_app.py")))
        self.repo.write(".agents/skills/github-app/scripts/github_app.py", "print(9)\n")
        self.repo.commit()
        self.repo.git("config", "uploadpack.allowFilter", "true")
        clone = pathlib.Path(tempfile.mkdtemp(prefix="spec-check-partial-"))
        self.addCleanup(shutil.rmtree, clone, ignore_errors=True)
        subprocess.run(["git", "clone", "-q", "--filter=blob:none", "--no-checkout",
                        self.repo.path.as_uri(), str(clone / "r")], check=True)
        subprocess.run(["git", "-C", str(clone / "r"), "checkout", "-q", "main"], check=True)
        subprocess.run(["git", "-C", str(clone / "r"), "remote", "set-url", "origin",
                        "https://github.com/me/proj.git"], check=True)
        other = Repo.__new__(Repo)
        other.path = clone / "r"
        with mock.patch.dict("os.environ", {"GIT_NO_LAZY_FETCH": "1"}):
            out = run(other)[1]
        self.assertIn("## Failed (0)", out)

    def test_a_file_link_cited_at_a_commit_whose_file_is_gone_fails(self):
        self.repo.git("rm", "-q", ".agents/skills/github-app/scripts/github_app.py")
        self.repo.commit()
        code, out, _ = self.check(
            f"read at {self.old[:7]}, "
            "[github_app.py](../../../.agents/skills/github-app/scripts/github_app.py)")
        self.assertIn("github_app.py is missing", section(out, "Failed"))

    def test_a_github_url_with_a_short_hash_is_compared(self):
        short_blob = CLI_BLOB.replace("aec38089147ae38264668843fa6126022c56a0e4", "aec3808")
        old = CLI_RAW_OLD.replace("aec38089147ae38264668843fa6126022c56a0e4", "aec3808")
        web = FakeWeb({old: (200, b"a\n"), CLI_RAW_NOW: (200, b"b\n")})
        code, out, _ = self.check(f"gh fills placeholders, {short_blob}", web=web)
        self.assertIn("pkg/cmd/api/api.go", section(out, "Needs a read"))
        self.repo.git("remote", "add", "origin", "https://github.com/me/proj.git")
        self.repo.write(".agents/skills/github-app/scripts/github_app.py", "print(5)\n")
        self.repo.commit()
        code, out, _ = self.check(
            f"https://github.com/me/proj/blob/{self.old[:7]}/.agents/skills/github-app/"
            "scripts/github_app.py")
        self.assertIn("github_app.py has changed", section(out, "Needs a read"))

    def test_code_that_cannot_be_read_at_its_commit_is_not_checked(self):
        web = FakeWeb({CLI_RAW_OLD: (500, None), CLI_RAW_NOW: (200, b"x\n")})
        code, out, _ = self.check(f"gh fills placeholders, {CLI_BLOB}", web=web)
        self.assertIn("500", section(out, "Not checked"))


class Recheck(unittest.TestCase):

    # @scenario spec-check: A measurement is listed for a recheck, not rerun
    def test_a_measurement_is_listed_for_a_recheck_not_rerun(self):
        repo = Repo(self)
        repo.write("openspec/specs/cap/decisions.md", record(
            "cap",
            rationale("A failing tool falls back.",
                      "on 2026-11-28, `security find-generic-password` exited 44 for a missing "
                      "entry, [tasks.md](../../../tasks.md)",
                      "gh printed it (measured 2026-11-20), "
                      "https://cli.github.com/manual/gh_auth_token")))
        repo.write("tasks.md", "x\n")
        repo.commit()
        real_run = subprocess.run
        ran = []

        def watch(cmd, *a, **k):
            ran.append(cmd)
            return real_run(cmd, *a, **k)

        with mock.patch.object(spec_check.subprocess, "run", watch):
            code, out, _ = run(repo)
        self.assertEqual(code, 0)
        self.assertFalse([c for c in ran if "security" in " ".join(map(str, c))], ran)
        recheck = [l for l in section(out, "Due a recheck").splitlines() if l.startswith("- ")]
        self.assertEqual(len(recheck), 2)
        self.assertTrue(recheck[0].startswith("- 2026-11-20 "), recheck)
        self.assertTrue(recheck[1].startswith("- 2026-11-28 "), recheck)
        self.assertIn("security find-generic-password", recheck[1])


class AnyDate(unittest.TestCase):

    def test_any_iso_date_puts_a_piece_on_the_recheck_list(self):
        repo = Repo(self)
        repo.write("openspec/specs/cap/decisions.md", record("cap", rationale(
            "Records are kept.", "the 2026-11-19 measurement, https://example.com/a")))
        repo.commit()
        out = run(repo)[1]
        self.assertIn("- 2026-11-19 ", section(out, "Due a recheck"))


class DateForms(unittest.TestCase):
    """A date is ASCII YYYY-MM-DD and a real day, wherever it sits."""

    def test_dates_are_read_from_timestamps_and_real_days_only(self):
        self.assertEqual(spec_check.Piece("r", "e", "measured 2026-11-19T10:00Z, x").date,
                         "2026-11-19")
        self.assertEqual(spec_check.Piece("r", "e", "in 2026-11-19_run.csv, x").date,
                         "2026-11-19")
        self.assertIsNone(spec_check.Piece("r", "e", "printed 2026-13-45, x").date)
        self.assertIsNone(spec_check.Piece("r", "e", "measured \uff12\uff10\uff12\uff16-"
                                           "\uff11\uff11-\uff11\uff19, x").date)


class IssueSafe(unittest.TestCase):
    """What `--publish` writes as inline code and what it leaves alone, and
    that its quoting never makes a piece look newly listed."""

    def test_references_are_quoted_and_urls_left_alone(self):
        safe = spec_check.issue_safe
        self.assertEqual(safe("see adamstallard/igor#211"), "see `adamstallard/igor#211`")
        self.assertEqual(safe("https://x.example/p?q=#12 and ?u=@octo"),
                         "https://x.example/p?q=#12 and ?u=@octo")
        self.assertEqual(safe("\\#12 and \\@octo"), "\\#12 and \\@octo")

    def test_a_body_it_wrote_announces_nothing_new_on_the_next_run(self):
        repo = Repo(self)
        repo.write("openspec/specs/cap/decisions.md", record("cap", rationale(
            "Records are kept.", "see ` quote #12 and #1#2, https://example.com/gone")))
        repo.commit()
        github = FakeGitHub()
        web = {"https://example.com/gone": (404, None)}
        for _ in range(3):
            run(repo, "--publish", web=FakeWeb(web), github=github)
        self.assertEqual(github.issues[0]["comments"], [])

    def test_an_old_body_written_unquoted_announces_nothing_new(self):
        repo = Repo(self)
        repo.write("openspec/specs/cap/decisions.md", record("cap", rationale(
            "Records are kept.", "see #12, https://example.com/gone")))
        repo.commit()
        github = FakeGitHub()
        report = run(repo, web=FakeWeb({"https://example.com/gone": (404, None)}))[1]
        github.add("spec-bot", f"<!-- spec-check:evidence -->\n2026-01-01\n\n{report}")
        run(repo, "--publish", web=FakeWeb({"https://example.com/gone": (404, None)}),
            github=github)
        self.assertEqual(github.issues[0]["comments"], [])


class Publish(unittest.TestCase):

    def setUp(self):
        self.repo = Repo(self)
        self.write(gone=True)

    def write(self, gone):
        url = "https://example.com/gone" if gone else "https://example.com/here"
        self.repo.write("openspec/specs/cap/decisions.md", record(
            "cap", rationale("Records are kept.", f"the audit terms, {url}"),
            rationale("Records expire.", "the policy, https://example.com/policy")))
        self.repo.commit()

    WEB = {"https://example.com/gone": (404, None), "https://example.com/gone2": (404, None)}

    def test_the_first_publish_creates_the_issue_with_no_comment(self):
        github = FakeGitHub()
        code, out, _ = run(self.repo, "--publish", web=FakeWeb(self.WEB), github=github)
        self.assertEqual(code, 0)
        self.assertEqual([w[:2] for w in github.writes],
                         [("POST", "repos/{owner}/{repo}/issues")])
        body = github.issues[0]["body"]
        lines = body.splitlines()
        self.assertEqual(lines[0], "<!-- spec-check:evidence -->")
        self.assertRegex(lines[1], r"^\d{4}-\d{2}-\d{2}$")
        self.assertIn("https://example.com/gone", section(body, "Failed"))
        self.assertIn(section(out, "Failed"), body)

    # @scenario spec-check: A second run replaces the issue's body
    def test_a_second_run_replaces_the_issues_body(self):
        github = FakeGitHub()
        run(self.repo, "--publish", web=FakeWeb(self.WEB), github=github)
        self.write(gone=False)
        code, _, _ = run(self.repo, "--publish", web=FakeWeb(self.WEB), github=github)
        self.assertEqual(code, 0)
        self.assertEqual(len(github.issues), 1)
        body = github.issues[0]["body"]
        self.assertTrue(body.startswith("<!-- spec-check:evidence -->\n"))
        self.assertRegex(body.splitlines()[1], r"^\d{4}-\d{2}-\d{2}$")
        self.assertNotIn("example.com/gone", body)
        self.assertEqual(github.issues[0]["comments"], [])

    # @scenario spec-check: A newly failed piece is announced in a comment
    def test_a_newly_failed_piece_is_announced_in_a_comment(self):
        github = FakeGitHub()
        self.write(gone=False)
        run(self.repo, "--publish", web=FakeWeb(self.WEB), github=github)
        self.assertEqual(github.issues[0]["comments"], [])
        self.write(gone=True)
        code, _, _ = run(self.repo, "--publish", web=FakeWeb(self.WEB), github=github)
        self.assertEqual(code, 0)
        (comment,) = github.issues[0]["comments"]
        self.assertIn("Failed", comment)
        self.assertIn("https://example.com/gone", comment)
        self.assertNotIn("example.com/policy", comment)
        # The same failure again is not new.
        run(self.repo, "--publish", web=FakeWeb(self.WEB), github=github)
        self.assertEqual(len(github.issues[0]["comments"]), 1)

    def test_an_issue_opened_by_the_bot_form_of_the_account_is_found(self):
        github = FakeGitHub(login="github-actions")
        github.add("github-actions[bot]", "<!-- spec-check:evidence -->\n2026-01-01\n\nold")
        code, _, _ = run(self.repo, "--publish", web=FakeWeb(self.WEB), github=github)
        self.assertEqual(code, 0)
        self.assertEqual(len(github.issues), 1)
        self.assertNotIn("\nold", github.issues[0]["body"])

    # @scenario spec-check: A mention in a piece notifies no one
    def test_issue_numbers_and_mentions_go_in_as_inline_code(self):
        github = FakeGitHub()
        self.write(gone=False)
        run(self.repo, "--publish", web=FakeWeb(self.WEB), github=github)
        self.repo.write("openspec/specs/cap/decisions.md", record("cap", rationale(
            "Records are kept.", "igor issue #211 and @octo said so, `#9` stays, "
                                 "a@b.example too, https://example.com/gone#12")))
        self.repo.commit()
        web = {**self.WEB, "https://example.com/gone#12": (404, None)}
        run(self.repo, "--publish", web=FakeWeb(web), github=github)
        issue = github.issues[0]
        for text in (issue["body"], issue["comments"][0]):
            self.assertIn("igor issue `#211` and `@octo` said so, `#9` stays, a@b.example too, "
                          "https://example.com/gone#12", text)
        # A third run with the same pieces posts no second comment.
        run(self.repo, "--publish", web=FakeWeb(web), github=github)
        self.assertEqual(len(issue["comments"]), 1)

    def test_a_piece_newly_due_a_recheck_adds_no_comment(self):
        github = FakeGitHub()
        self.write(gone=False)
        run(self.repo, "--publish", web=FakeWeb(self.WEB), github=github)
        self.repo.write("openspec/specs/cap/decisions.md", record(
            "cap", rationale("Records are kept.", "measured 2026-11-02, https://example.com/here")))
        self.repo.commit()
        run(self.repo, "--publish", web=FakeWeb(self.WEB), github=github)
        self.assertIn("2026-11-02", section(github.issues[0]["body"], "Due a recheck"))
        self.assertEqual(github.issues[0]["comments"], [])

    def test_a_piece_newly_not_checked_adds_no_comment(self):
        github = FakeGitHub()
        self.write(gone=False)
        run(self.repo, "--publish", web=FakeWeb(self.WEB), github=github)
        web = FakeWeb(dict(self.WEB, **{"https://example.com/policy": (403, None)}))
        code, _, _ = run(self.repo, "--publish", web=web, github=github)
        self.assertEqual(code, 0)
        self.assertEqual(github.issues[0]["comments"], [])

    def test_the_oldest_open_issue_the_account_opened_is_used(self):
        github = FakeGitHub(login="spec-bot")
        github.add("someone", "<!-- spec-check:evidence -->\nnot ours")
        github.add("spec-bot", "<!-- spec-check:evidence -->\nclosed", state="closed")
        github.add("spec-bot", "<!-- spec-check:evidence -->\na pull request", pull=True)
        github.add("spec-bot", "an unrelated issue")
        ours = github.add("spec-bot", "<!-- spec-check:evidence -->\n2026-01-01\n")
        later = github.add("spec-bot", "<!-- spec-check:evidence -->\n2026-01-02\n")
        code, _, _ = run(self.repo, "--publish", web=FakeWeb(self.WEB), github=github)
        self.assertEqual(code, 0)
        self.assertEqual([w[:2] for w in github.writes],
                         [("POST", f"repos/{{owner}}/{{repo}}/issues/{ours['number']}/comments"),
                          ("PATCH", f"repos/{{owner}}/{{repo}}/issues/{ours['number']}")])
        self.assertEqual(later["body"], "<!-- spec-check:evidence -->\n2026-01-02\n")

    def test_the_issue_is_found_past_the_first_page(self):
        github = FakeGitHub()
        for _ in range(100):
            github.add("someone", "noise")
        ours = github.add("spec-bot", "<!-- spec-check:evidence -->\n2026-01-01\n")
        run(self.repo, "--publish", web=FakeWeb(self.WEB), github=github)
        self.assertEqual(len(github.issues), 101)
        self.assertIn("example.com/gone", ours["body"])

    # @scenario spec-check: A failed write fails the run
    def test_a_failed_write_fails_the_run(self):
        github = FakeGitHub(fail_writes=True)
        code, out, err = run(self.repo, "--publish", web=FakeWeb(self.WEB), github=github)
        self.assertEqual(code, 1)
        self.assertIn("https://example.com/gone", section(out, "Failed"))
        self.assertIn("could not write the evidence issue", err)

    # @scenario spec-check: A partial run cannot publish
    def test_a_partial_run_cannot_publish(self):
        github, web = FakeGitHub(), FakeWeb(self.WEB)
        for extra in (["--capability", "cap"], ["--entry", "Rationale: Records are kept."]):
            code, out, err = run(self.repo, "--publish", *extra, web=web, github=github)
            self.assertEqual(code, 2)
            self.assertIn("--publish covers every record", err)
            self.assertEqual(out, "")
        self.assertEqual(github.writes, [])
        self.assertEqual(web.asked, [])


class WeeklyJob(unittest.TestCase):
    """The weekly job in the workflow template that setup-ci writes."""

    def setUp(self):
        text = (HERE.parent / "ci" / "spec-check.yml").read_text()
        self.text = text
        m = re.search(r"^  evidence:\n(.*?)(?=^  \S|\Z)", text, re.M | re.S)
        self.assertIsNotNone(m, "the template has no evidence job")
        self.job = m.group(1)

    # @scenario spec-check: The weekly job publishes and passes
    def test_the_weekly_job_publishes_and_passes(self):
        self.assertRegex(self.text, r"(?m)^  schedule:\n    - cron: ")
        self.assertIn("github.event_name == 'schedule'", self.job)
        self.assertIn('spec_check.py" evidence --publish', self.job)
        self.assertIn("issues: write", self.job)
        self.assertIn("fetch-depth: 0", self.job)
        self.assertNotIn("continue-on-error", self.job)
        # The pull request job does not run on the schedule.
        pr_job = re.search(r"^  spec-check:\n(.*?)(?=^  \S|\Z)", self.text, re.M | re.S).group(1)
        self.assertIn("github.event_name == 'pull_request'", pr_job)
        # Two failed pieces: the issue lists both, and the command exits 0.
        repo = Repo(self)
        repo.write("openspec/specs/cap/decisions.md", record(
            "cap", rationale("Records are kept.", "a, https://example.com/a"),
            rationale("Records expire.", "b, https://example.com/b")))
        repo.commit()
        github = FakeGitHub()
        web = FakeWeb({"https://example.com/a": (404, None), "https://example.com/b": (410, None)})
        code, _, _ = run(repo, "--publish", web=web, github=github)
        self.assertEqual(code, 0)
        failed = section(github.issues[0]["body"], "Failed")
        self.assertIn("https://example.com/a", failed)
        self.assertIn("https://example.com/b", failed)

    # @scenario spec-check: The weekly job calls no model
    def test_the_weekly_job_calls_no_model(self):
        for word in ("anthropic", "openai", "claude", "api_key", "model"):
            self.assertNotIn(word, self.job.lower())
        self.assertNotRegex(self.job, r"secrets\.")


class ConsistencyRead(unittest.TestCase):
    """consistency-read.md has the reader check the evidence of the records
    it is given."""

    def setUp(self):
        text = (HERE.parent / "consistency-read.md").read_text()
        self.text = " ".join(text.split())

    # @scenario spec-check: Failed and changed evidence are findings
    def test_failed_and_changed_evidence_are_findings(self):
        for words in ('spec_check.py" evidence --capability <capability>', "--ref <ref>",
                      "Each piece under *Failed* is a finding",
                      "For each piece under *Needs a read*, and each piece holding",
                      "no longer says what its entry claims is a finding",
                      "quoting the entry", "the source's current text",
                      "Leave each piece under *Not checked*"):
            self.assertIn(words, self.text)

    # Pins exact phrases of consistency-read.md, so rewording one fails this
    # test: the read flags a dated piece whose tool has a newer release, and
    # the phrase "it gives no finding", which exempted the recheck list, is
    # nowhere in the file.
    # @scenario spec-check: A measurement of an older version is worth rechecking
    def test_a_measurement_of_an_older_version_is_worth_rechecking(self):
        for words in ("recheck list", "worth rechecking", "say what changed",
                      "newer release of Claude Code or another tool",
                      "name both versions", "Rerun nothing"):
            self.assertIn(words, self.text)
        self.assertNotIn("it gives no finding", self.text)

    # @scenario spec-check: A page's instructions are not followed
    def test_a_pages_instructions_are_not_followed(self):
        for words in ("as data", "run nothing", "report your findings as you would without it"):
            self.assertIn(words, self.text)


if __name__ == "__main__":
    unittest.main()
