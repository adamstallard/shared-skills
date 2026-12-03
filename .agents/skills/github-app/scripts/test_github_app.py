#!/usr/bin/env python3
"""Tests for github_app.py. Standard library only; no network. One test runs the real openssl.

Run from the clone's root:  python3 .agents/skills/github-app/scripts/test_github_app.py
"""

import base64
import io
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import types
import unittest
import urllib.error
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import github_app as ga  # noqa: E402

# No test reaches the host's keychain by accident: in this process keychain_tool
# finds no tool unless a test patches in a fake, and any github_app.py process a test
# starts (a git credential helper, say) finds a `security` and a `secret-tool`
# on PATH that fail at once. A real keychain prompts or hangs on a dialog.
REAL_KEYCHAIN_TOOL = ga.keychain_tool
NO_KEYCHAIN = tempfile.mkdtemp(prefix="no-keychain-")
for _tool in ("security", "secret-tool"):
    with open(os.path.join(NO_KEYCHAIN, _tool), "w") as _f:
        _f.write("#!/bin/sh\necho 'the test suite blocks the real keychain' >&2\nexit 99\n")
    os.chmod(os.path.join(NO_KEYCHAIN, _tool), 0o755)
_module_patches = [mock.patch.dict(os.environ, {"PATH": NO_KEYCHAIN + os.pathsep + os.environ.get("PATH", "")}),
                   mock.patch.object(ga, "keychain_tool", lambda: None)]


def setUpModule():
    for p in _module_patches:
        p.start()


def tearDownModule():
    for p in reversed(_module_patches):
        p.stop()
    shutil.rmtree(NO_KEYCHAIN, ignore_errors=True)

HOUR = 3600
NOW = 1_700_000_000.0


def stamp(t):
    return ga.datetime.datetime.fromtimestamp(t, ga.datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def fake_signer(key, data):
    return b"sig:" + key[:4]


class Response(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


class FakeGitHub:
    """Answers GitHub API calls from a table of (method, path) and records each one."""

    def __init__(self, installations=None, expires_in=HOUR, permissions=None, repos=None):
        self.calls = []
        self.minted = 0
        self.installations = installations if installations is not None else [{"id": 7, "account": {"login": "acme"}}]
        self.expires_in = expires_in
        self.permissions = permissions if permissions is not None else {"contents": "write", "pull_requests": "write",
                                                                        "metadata": "read"}
        self.repos = repos if repos is not None else ["acme/web", "acme/api"]
        self.now = NOW

    def __call__(self, req, timeout=None):
        path = req.full_url.replace(ga.API, "")
        self.calls.append((req.get_method(), path, req.headers.get("Authorization")))
        if path.startswith("/app/installations?"):
            return Response(json.dumps(self.installations).encode())
        if path.endswith("/access_tokens"):
            self.minted += 1
            return Response(json.dumps({"token": f"ghs_{self.minted}", "expires_at": stamp(self.now + self.expires_in),
                                        "permissions": self.permissions}).encode())
        if path == "/app":
            return Response(json.dumps({"slug": "acme-agent", "name": "acme agent"}).encode())
        if path.startswith("/users/acme-agent%5Bbot%5D"):
            return Response(json.dumps({"id": 41, "login": "acme-agent[bot]"}).encode())
        if path.startswith("/installation/repositories"):
            return Response(json.dumps({"total_count": len(self.repos),
                                        "repositories": [{"full_name": r} for r in self.repos]}).encode())
        raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b'{"message": "Not Found"}'))


class Env(unittest.TestCase):
    """Each test gets its own XDG folders, a key file and an App ID."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = {"XDG_CONFIG_HOME": os.path.join(self.tmp.name, "config"),
                    "XDG_STATE_HOME": os.path.join(self.tmp.name, "state"),
                    "PATH": os.environ.get("PATH", ""),
                    # git in these tests must not read the person's own global or system config.
                    "HOME": self.tmp.name, "GIT_CONFIG_NOSYSTEM": "1"}
        patcher = mock.patch.dict(os.environ, self.env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.config = {"appId": "123", "owner": "acme"}
        os.makedirs(ga.xdg_dir("config"), exist_ok=True)
        with open(ga.default_key_path("default"), "wb") as f:
            f.write(b"KEY1-----")
        self.github = FakeGitHub()

    def token(self, identity="default", config=None, now=NOW, **kw):
        return ga.current_token(identity, self.config if config is None else config, now=now,
                                opener=self.github, signer=fake_signer, **kw)


class Minting(Env):
    def test_a_token_is_minted_for_the_owners_installation(self):
        token, cached = self.token()
        self.assertEqual(token, "ghs_1")
        self.assertEqual(cached["installationId"], "7")
        self.assertIn(("POST", "/app/installations/7/access_tokens"), [c[:2] for c in self.github.calls])

    def test_the_token_is_reused_until_half_its_life(self):
        self.token()
        self.assertEqual(self.token(now=NOW + 29 * 60)[0], "ghs_1")
        self.assertEqual(self.token(now=NOW + 31 * 60)[0], "ghs_2")

    def test_the_installation_is_looked_up_once_per_credential(self):
        self.token()
        self.token(now=NOW + 31 * 60)
        lookups = [c for c in self.github.calls if c[1].startswith("/app/installations?")]
        self.assertEqual(len(lookups), 1)

    def test_a_configured_installation_id_skips_the_lookup(self):
        self.token(config={"appId": "123", "installationId": "99"})
        self.assertEqual([c[1] for c in self.github.calls], ["/app/installations/99/access_tokens"])

    def test_the_only_installation_is_used_without_an_owner(self):
        self.assertEqual(self.token(config={"appId": "123"})[1]["installationId"], "7")

    def test_several_installations_and_no_owner_names_them(self):
        self.github.installations = [{"id": 1, "account": {"login": "a"}}, {"id": 2, "account": {"login": "b"}}]
        with self.assertRaisesRegex(ga.Failure, "several accounts .*a, b"):
            self.token(config={"appId": "123"})

    def test_an_owner_without_the_app_installed_says_where_it_is(self):
        with self.assertRaisesRegex(ga.Failure, "not installed on 'other'.*acme"):
            self.token(config={"appId": "123", "owner": "other"})

    def test_owner_matches_ignoring_case(self):
        self.assertEqual(self.token(config={"appId": "123", "owner": "ACME"})[1]["installationId"], "7")

    def test_a_new_key_mints_a_new_token(self):
        self.token()
        with open(ga.default_key_path("default"), "wb") as f:
            f.write(b"KEY2-----")
        self.assertEqual(self.token()[0], "ghs_2")

    def test_the_cache_is_private_and_holds_no_key(self):
        self.token()
        path = ga.cache_path("default")
        self.assertEqual(stat.S_IMODE(os.stat(path).st_mode), 0o600)
        with open(path) as f:
            self.assertNotIn("KEY1", f.read())

    def test_a_refused_token_is_replaced(self):
        self.token()
        self.assertEqual(self.token(refused="ghs_1")[0], "ghs_2")

    def test_the_jwt_is_sent_to_mint_and_the_token_to_the_api(self):
        self.token()
        mint = [c for c in self.github.calls if c[1].endswith("/access_tokens")][0]
        self.assertTrue(mint[2].startswith("Bearer ey"))


class Credentials(Env):
    def test_no_app_id_names_the_config(self):
        with self.assertRaisesRegex(ga.Failure, "appId"):
            self.token(config={})

    def test_no_key_file_names_it(self):
        os.remove(ga.default_key_path("default"))
        with self.assertRaisesRegex(ga.Failure, "default.pem"):
            self.token()

    def test_environment_credentials_win_for_their_identity(self):
        os.environ.update({"GITHUB_APP_ID": "555", "GITHUB_APP_PRIVATE_KEY": "ENVKEY"})
        app_id, key = ga.app_credentials("default", self.config)
        self.assertEqual((app_id, key), ("555", b"ENVKEY"))

    def test_environment_credentials_are_not_borrowed_by_another_identity(self):
        os.environ.update({"GITHUB_APP_ID": "555", "GITHUB_APP_PRIVATE_KEY": "ENVKEY"})
        with self.assertRaisesRegex(ga.Failure, "belongs to identity 'default'"):
            ga.app_credentials("reviewer", {})

    def test_an_app_id_without_a_key_in_the_environment_is_an_error(self):
        os.environ["GITHUB_APP_ID"] = "555"
        with self.assertRaisesRegex(ga.Failure, "one of GITHUB_APP_PRIVATE_KEY"):
            ga.app_credentials("default", self.config)

    def test_a_key_file_from_the_environment_is_read(self):
        path = os.path.join(self.tmp.name, "k.pem")
        with open(path, "wb") as f:
            f.write(b"FILEKEY")
        os.environ.update({"GITHUB_APP_ID": "555", "GITHUB_APP_PRIVATE_KEY_FILE": path})
        self.assertEqual(ga.app_credentials("default", {})[1], b"FILEKEY")

    def test_a_configured_key_file_is_used(self):
        path = os.path.join(self.tmp.name, "elsewhere.pem")
        with open(path, "wb") as f:
            f.write(b"ELSEWHERE")
        self.assertEqual(ga.app_credentials("x", {"appId": "1", "keyFile": path})[1], b"ELSEWHERE")


class Jwt(unittest.TestCase):
    def test_claims_allow_for_clock_skew_and_github_limit(self):
        token = ga.app_jwt("123", b"k", NOW, fake_signer)
        claims = json.loads(base64.urlsafe_b64decode(token.split(".")[1] + "=="))
        self.assertEqual(claims, {"iat": int(NOW) - 60, "exp": int(NOW) + 540, "iss": "123"})

    @unittest.skipUnless(shutil.which("openssl"), "openssl not installed")
    def test_openssl_signs_a_jwt_that_verifies(self):
        with tempfile.TemporaryDirectory() as d:
            key, pub, sig, data = (os.path.join(d, n) for n in ("k.pem", "p.pem", "s.bin", "d.txt"))
            subprocess.run(["openssl", "genrsa", "-out", key, "2048"], check=True, capture_output=True)
            subprocess.run(["openssl", "rsa", "-in", key, "-pubout", "-out", pub], check=True, capture_output=True)
            with open(key, "rb") as f:
                token = ga.app_jwt("123", f.read(), NOW)
            header, claims, signature = token.split(".")
            with open(data, "wb") as f:
                f.write(f"{header}.{claims}".encode())
            with open(sig, "wb") as f:
                f.write(base64.urlsafe_b64decode(signature + "=" * (-len(signature) % 4)))
            verified = subprocess.run(["openssl", "dgst", "-sha256", "-verify", pub, "-signature", sig, data],
                                      capture_output=True, text=True)
            self.assertIn("Verified OK", verified.stdout)

    @unittest.skipUnless(shutil.which("openssl"), "openssl not installed")
    def test_a_file_that_is_not_a_key_is_refused(self):
        with self.assertRaisesRegex(ga.Failure, "openssl could not sign"):
            ga.sign(b"not a key", b"data")

    def test_the_signing_key_never_outlives_the_call(self):
        seen = {}

        def run(cmd, input=None, capture_output=True):
            seen["path"] = cmd[-1]
            seen["exists"] = os.path.exists(cmd[-1])
            return types.SimpleNamespace(returncode=0, stdout=b"sig", stderr=b"")

        ga.sign(b"KEY", b"data", run=run, which=lambda t: "/usr/bin/openssl")
        self.assertTrue(seen["exists"])
        self.assertFalse(os.path.exists(seen["path"]))
        self.assertNotIn(b"KEY", b" ".join(c.encode() for c in ["openssl", "dgst", "-sha256", "-sign", seen["path"]]))


class Check(Env):
    def run_check(self, config=None):
        args = types.SimpleNamespace(identity="default")
        return ga.cmd_check(args, config or self.config, opener=self.github, signer=fake_signer)

    def test_check_names_the_bot_and_its_rights(self):
        result = self.run_check()
        self.assertEqual(result["app"], "acme-agent")
        self.assertEqual(result["commitsAs"], "acme-agent[bot] <41+acme-agent[bot]@users.noreply.github.com>")
        self.assertTrue(result["canPushAndOpenPullRequests"])
        self.assertEqual(result["repositoryNames"], ["acme/api", "acme/web"])
        self.assertNotIn("warnings", result)

    def test_missing_write_permission_is_named(self):
        self.github.permissions = {"contents": "read", "pull_requests": "write"}
        result = self.run_check()
        self.assertFalse(result["canPushAndOpenPullRequests"])
        self.assertIn("contents: write", " ".join(result["warnings"]))

    # @scenario github-app: A relay identity's check gives no push-permission warning
    def test_a_relay_identitys_check_gives_no_push_permission_warning(self):
        self.github.permissions = {"issues": "write", "pull_requests": "write"}
        relay = ga.cmd_check(types.SimpleNamespace(identity="default", relay=ga.Relay(True, "named")),
                             self.config, opener=self.github, signer=fake_signer)
        self.assertNotIn("contents: write", " ".join(relay.get("warnings", [])))
        self.assertFalse(relay["canPushAndOpenPullRequests"])
        worker = self.run_check()
        self.assertIn("lacks contents: write", " ".join(worker["warnings"]))
        self.assertFalse(worker["canPushAndOpenPullRequests"])

    def test_check_says_whether_the_app_can_claim_issues(self):
        for issues, can in (("write", True), ("admin", True), ("read", False), (None, False)):
            with self.subTest(issues=issues):
                self.github.permissions = {"contents": "write", "pull_requests": "write"}
                if issues:
                    self.github.permissions["issues"] = issues
                result = self.run_check()
                self.assertIs(result["canClaimIssues"], can)
                # Claiming issues is optional, so lacking it is no warning.
                self.assertNotIn("warnings", result)

    def test_check_sees_a_permission_granted_since_the_token_was_minted(self):
        self.github.now = time.time()  # so the first check's token is still fresh for the second
        self.assertFalse(self.run_check()["canClaimIssues"])
        self.github.permissions = dict(self.github.permissions, issues="write")
        self.assertTrue(self.run_check()["canClaimIssues"])

    def test_a_configured_repo_the_app_cannot_reach_is_named(self):
        result = self.run_check(dict(self.config, repos=["acme/web", "acme/secret"]))
        self.assertIn("acme/secret", " ".join(result["warnings"]))

    def test_check_writes_nothing_to_github(self):
        self.run_check()
        writes = [c for c in self.github.calls if c[0] != "GET" and not c[1].endswith("/access_tokens")]
        self.assertEqual(writes, [])


class Credential(Env):
    def helper(self, operation, text):
        args = types.SimpleNamespace(identity="default", operation=operation)
        with mock.patch.object(ga, "current_token", side_effect=lambda i, c: ("ghs_x", {})):
            return ga.cmd_credential(args, self.config, stdin=io.StringIO(text))

    def test_get_for_github_answers_with_the_token(self):
        self.assertEqual(self.helper("get", "protocol=https\nhost=github.com\n\n"),
                         "username=x-access-token\npassword=ghs_x")

    def test_other_hosts_get_nothing(self):
        self.assertEqual(self.helper("get", "protocol=https\nhost=gitlab.com\n"), "")
        self.assertEqual(self.helper("get", "protocol=http\nhost=github.com\n"), "")

    def test_store_is_ignored(self):
        self.assertEqual(self.helper("store", "protocol=https\nhost=github.com\npassword=ghs_x\n"), "")

    def test_erase_drops_the_cached_token(self):
        self.token()
        self.helper("erase", "protocol=https\nhost=github.com\n")
        self.assertFalse(os.path.exists(ga.cache_path("default")))


NAME, EMAIL = "acme-agent[bot]", "41+acme-agent[bot]@users.noreply.github.com"
WRONG_HELPER = "!f() { echo username=person; echo password=WRONG; }; f"


def git(*args, env=None, check=True):
    return subprocess.run(["git", *args], capture_output=True, text=True, env=env, check=check).stdout


def config_files(root):
    """Every git config file under `root`, with its bytes, to prove none was written."""
    found = {}
    for folder, _, files in os.walk(root):
        for name in files:
            if name in ("config", ".gitconfig", "config.worktree") or name.endswith(".inc"):
                path = os.path.join(folder, name)
                with open(path, "rb") as f:
                    found[path] = f.read()
    return found


class AgentEnv(Env):
    """The agent's environment, built by `run`, applied to real git with a scratch HOME."""

    def setUp(self):
        super().setUp()
        if not shutil.which("git"):
            self.skipTest("git not installed")
        patches = [mock.patch.object(ga, "commit_identity", return_value=(NAME, EMAIL)),
                   mock.patch.object(ga, "current_token", return_value=("ghs_x", {}))]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        git("config", "--global", "user.name", "Person")
        git("config", "--global", "user.email", "person@example.com")

    def agent(self, *command):
        seen = {}
        args = types.SimpleNamespace(identity="default", rest=["--", *(command or ["git"])])
        ga.cmd_run(args, self.config, execvpe=lambda n, argv, env: seen.update(env), which=lambda c: "/bin/" + c)
        return seen

    def repo(self, name="repo"):
        path = os.path.join(self.tmp.name, name)
        git("init", "-q", path)
        return path

    def commit(self, repo, env=None):
        git("-C", repo, "commit", "-q", "--allow-empty", "-m", "x", env=env)
        return git("-C", repo, "log", "-1", "--format=%an <%ae>|%cn <%ce>").strip()

    def test_run_commits_as_the_bot(self):
        repo = self.repo()
        bot = f"{NAME} <{EMAIL}>"
        self.assertEqual(self.commit(repo, self.agent()), f"{bot}|{bot}")

    def test_the_persons_global_helper_never_answers_for_the_agent(self):
        git("config", "--global", ga.HELPER_KEY, WRONG_HELPER)
        repo = self.repo()
        fill = subprocess.run(["git", "-C", repo, "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                              capture_output=True, text=True, env=dict(self.agent(), GIT_TERMINAL_PROMPT="0"))
        self.assertNotIn("WRONG", fill.stdout)

    def test_the_persons_signing_key_never_signs_the_apps_commits(self):
        git("config", "--global", "commit.gpgsign", "true")
        repo = self.repo()
        self.assertEqual(git("-C", repo, "config", "commit.gpgsign", env=self.agent()).strip(), "false")

    def test_gh_gets_a_token_for_its_process_only(self):
        self.assertEqual(self.agent("gh")["GH_TOKEN"], "ghs_x")
        self.assertNotIn("GH_TOKEN", os.environ)

    # Regressions from repository wiring, which wrote .git/config; each failed under it.

    def test_the_agent_in_a_worktree_never_changes_the_main_checkout(self):
        main = self.repo("main")
        self.commit(main)
        worktree = os.path.join(main, ".claude", "worktrees", "agent")
        git("-C", main, "worktree", "add", "-q", worktree, "-b", "agent")
        before = config_files(self.tmp.name)
        self.assertEqual(self.commit(worktree, self.agent()).split("|")[0], f"{NAME} <{EMAIL}>")
        self.assertEqual(config_files(self.tmp.name), before)
        self.assertEqual(self.commit(main), "Person <person@example.com>|Person <person@example.com>")

    def test_a_global_author_setting_never_beats_the_bot(self):
        git("config", "--global", "author.name", "Person")
        git("config", "--global", "author.email", "person@example.com")
        git("config", "--global", "committer.email", "person@example.com")
        bot = f"{NAME} <{EMAIL}>"
        self.assertEqual(self.commit(self.repo(), self.agent()), f"{bot}|{bot}")

    def test_an_included_email_never_beats_the_bot(self):
        inc = os.path.join(self.tmp.name, "work.inc")
        with open(inc, "w") as f:
            f.write("[user]\n\temail = person@work.example\n")
        repo = self.repo()
        git("-C", repo, "config", "user.name", "Person")
        git("-C", repo, "config", "include.path", inc)
        self.assertEqual(self.commit(repo, self.agent()).split("|")[0], f"{NAME} <{EMAIL}>")

    def test_nothing_writes_git_config_even_with_git_dir_set(self):
        other = self.repo("other")
        repo = self.repo()
        os.environ["GIT_DIR"] = os.path.join(other, ".git")
        before = config_files(self.tmp.name)
        self.agent()
        ga.cmd_env(types.SimpleNamespace(identity="default", offset=None), self.config)
        ga.cmd_wire(types.SimpleNamespace(identity="default", project=repo), self.config)
        ga.cmd_unwire(types.SimpleNamespace(identity="default", project=repo), self.config)
        self.assertEqual(config_files(self.tmp.name), before)

    def test_run_keeps_the_callers_own_git_config_variables(self):
        os.environ.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="safe.directory", GIT_CONFIG_VALUE_0="/srv/x")
        env = self.agent()
        repo = self.repo()
        self.assertEqual(git("-C", repo, "config", "--get-all", "safe.directory", env=env).strip(), "/srv/x")
        self.assertEqual(git("-C", repo, "config", "commit.gpgsign", env=env).strip(), "false")


class EnvLines(Env):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(ga, "commit_identity", return_value=(NAME, EMAIL))
        patcher.start()
        self.addCleanup(patcher.stop)

    def lines(self, offset=None, identity="default"):
        return ga.cmd_env(types.SimpleNamespace(identity=identity, offset=offset), self.config)

    def sourced(self, *texts):
        """What `set -a; . file` in sh gives a process, for each file in turn."""
        paths = []
        for i, text in enumerate(texts):
            paths.append(os.path.join(self.tmp.name, f"role{i}.env"))
            with open(paths[-1], "w") as f:
                f.write(text + "\n")
        script = "set -a; " + " ".join(f'. "{p}";' for p in paths) + \
            ' exec "$0" -c "import json, os; print(json.dumps(dict(os.environ)))"'
        out = subprocess.run(["sh", "-c", script, sys.executable], capture_output=True, text=True,
                             env={"PATH": os.environ["PATH"], "HOME": self.tmp.name}, check=True)
        return json.loads(out.stdout)

    def test_env_lines_hold_no_token_or_key(self):
        text = self.lines()
        self.assertNotIn("ghs_", text)
        self.assertNotIn("KEY1", text)

    @unittest.skipUnless(shutil.which("sh"), "sh not installed")
    def test_env_lines_source_in_sh_to_exact_values(self):
        tricky = 'acme "agent" $HOME `id` \\ it\'s [bot]'
        with mock.patch.object(ga, "commit_identity", return_value=(tricky, EMAIL)):
            text = self.lines()
            wanted = ga.agent_env("default", tricky, EMAIL)
        got = self.sourced(text)
        self.assertEqual({k: got.get(k) for k in wanted}, wanted)

    def test_env_lines_follow_systemds_double_quote_rules(self):
        # systemd.exec(5), EnvironmentFile=: inside "…", a backslash before any of "\`$ keeps that
        # character; any other character is kept as is. Every value is wrapped this way.
        for line in self.lines().splitlines():
            key, value = line.split("=", 1)
            self.assertRegex(key, r"^[A-Z_][A-Z0-9_]*$")
            self.assertTrue(value.startswith('"') and value.endswith('"'), line)
            self.assertNotRegex(value[1:-1], r'(?<!\\)(\\\\)*["$`]')

    def test_env_lines_turn_off_signing_too(self):
        pairs = ga.agent_env("default", NAME, EMAIL)
        keys = {pairs[k]: pairs[k.replace("KEY", "VALUE")] for k in pairs if k.startswith("GIT_CONFIG_KEY_")}
        self.assertEqual(keys.get("commit.gpgsign"), "false")
        self.assertEqual(int(pairs["GIT_CONFIG_COUNT"]), sum(k.startswith("GIT_CONFIG_KEY_") for k in pairs))

    @unittest.skipUnless(shutil.which("git") and shutil.which("sh"), "git or sh not installed")
    def test_env_lines_outrank_the_global_helper(self):
        subprocess.run(["git", "config", "--global", ga.HELPER_KEY, WRONG_HELPER], check=True)
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", **{k: v for k, v in self.sourced(self.lines()).items()
                                                            if k.startswith(("GIT_", "GITHUB_"))})
        repo = os.path.join(self.tmp.name, "r")
        subprocess.run(["git", "init", "-q", repo], check=True)
        fill = subprocess.run(["git", "-C", repo, "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                              capture_output=True, text=True, env=env)
        self.assertNotIn("WRONG", fill.stdout)

    def test_env_refuses_when_git_config_variables_are_already_set(self):
        os.environ.update(GIT_CONFIG_COUNT="1", GIT_CONFIG_KEY_0="safe.directory", GIT_CONFIG_VALUE_0="*")
        with self.assertRaisesRegex(ga.Failure, "--offset"):
            self.lines()

    @unittest.skipUnless(shutil.which("git") and shutil.which("sh"), "git or sh not installed")
    def test_offset_lines_appended_to_a_file_keep_its_settings(self):
        existing = 'GIT_CONFIG_COUNT="1"\nGIT_CONFIG_KEY_0="safe.directory"\nGIT_CONFIG_VALUE_0="/srv/x"'
        got = self.sourced(existing, self.lines(offset=1))
        env = dict(os.environ, **{k: v for k, v in got.items() if k.startswith("GIT_")})
        repo = os.path.join(self.tmp.name, "r")
        subprocess.run(["git", "init", "-q", repo], check=True)
        read = lambda *a: subprocess.run(["git", "-C", repo, "config", *a], capture_output=True, text=True,
                                         env=env).stdout.strip()
        self.assertEqual(read("--get-all", "safe.directory"), "/srv/x")
        self.assertEqual(read("commit.gpgsign"), "false")


class WiringFixture(Env):
    """A project folder with a .claude folder, and the bot's name and email without asking GitHub."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(ga, "commit_identity", return_value=(NAME, EMAIL))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.project = os.path.realpath(os.path.join(self.tmp.name, "project"))
        os.makedirs(os.path.join(self.project, ".claude"))
        self.path = ga.settings_path(self.project)

    def wire(self, identity="default"):
        return ga.cmd_wire(types.SimpleNamespace(identity=identity, project=self.project), self.config)

    def unwire(self):
        return ga.cmd_unwire(types.SimpleNamespace(identity="default", project=self.project), self.config)

    def settings(self):
        with open(self.path) as f:
            return json.load(f)

    def write(self, settings):
        with open(self.path, "w") as f:
            json.dump(settings, f)


class ProjectWiring(WiringFixture):
    """`wire --project` edits only the env keys it adds to .claude/settings.local.json."""

    def test_wire_adds_the_agents_env_and_no_token(self):
        self.wire()
        env = self.settings()["env"]
        self.assertIn(ga.WIRED_KEY, env)  # wire's record of what it wrote
        del env[ga.WIRED_KEY]
        self.assertEqual(env, ga.agent_env("default", NAME, EMAIL))
        self.assertNotIn("GH_TOKEN", env)

    def test_wire_then_unwire_gives_back_the_file_exactly(self):
        mine = {"permissions": {"allow": ["Bash(ls)"]}, "env": {"MY_VAR": "1", "PATH_EXTRA": "/x"}}
        self.write(mine)
        self.wire()
        self.assertEqual(self.settings()["permissions"], mine["permissions"])
        self.assertEqual(self.settings()["env"]["MY_VAR"], "1")
        self.wire()  # twice
        self.unwire()
        self.assertEqual(self.settings(), mine)

    def test_a_file_wire_created_is_removed_by_unwire(self):
        self.wire()
        self.unwire()
        self.assertFalse(os.path.exists(self.path))

    def test_unwire_without_wire_changes_nothing(self):
        mine = {"env": {"GIT_AUTHOR_EMAIL": "person@work.example", "GIT_CONFIG_COUNT": "1"}}
        self.write(mine)
        with self.assertRaisesRegex(ga.Failure, "no record"):
            self.unwire()
        self.assertEqual(self.settings(), mine)

    def test_wire_never_overwrites_the_persons_own_keys(self):
        for mine in ({"env": {"GIT_AUTHOR_EMAIL": "person@work.example"}},
                     {"env": {"GIT_CONFIG_COUNT": "1", "GIT_CONFIG_KEY_0": "safe.directory",
                              "GIT_CONFIG_VALUE_0": "*"}}):
            self.write(mine)
            with self.assertRaisesRegex(ga.Failure, "already sets"):
                self.wire()
            self.assertEqual(self.settings(), mine)

    def test_unwire_leaves_a_key_the_person_changed_since_wire(self):
        self.wire()
        settings = self.settings()
        settings["env"]["GIT_AUTHOR_EMAIL"] = "person@work.example"
        self.write(settings)
        result = self.unwire()
        self.assertEqual(self.settings()["env"], {"GIT_AUTHOR_EMAIL": "person@work.example"})
        self.assertIn("GIT_AUTHOR_EMAIL", " ".join(result["warnings"]))

    def test_rewiring_to_another_identity_replaces_only_its_own_keys(self):
        self.write({"env": {"MY_VAR": "1"}})
        self.wire()
        self.wire(identity="other")
        self.assertEqual(self.settings()["env"]["GITHUB_APP_ACT_AS"], "other")
        self.unwire()
        self.assertEqual(self.settings(), {"env": {"MY_VAR": "1"}})

    def test_forget_leaves_a_wired_project_undoable(self):
        self.wire()
        ga.cmd_forget(types.SimpleNamespace(identity="default"), self.config)
        self.unwire()
        self.assertFalse(os.path.exists(self.path))

    def test_keys_whose_marker_was_deleted_by_hand_are_the_persons(self):
        self.wire()
        settings = self.settings()
        del settings["env"][ga.WIRED_KEY]
        self.write(settings)
        with self.assertRaisesRegex(ga.Failure, "no record"):
            self.unwire()
        with self.assertRaisesRegex(ga.Failure, "already sets"):
            self.wire()
        self.assertEqual(self.settings(), settings)

    def test_rewire_refuses_a_key_the_person_changed_since_wire(self):
        self.wire()
        settings = self.settings()
        settings["env"]["GIT_AUTHOR_EMAIL"] = "person@work.example"
        self.write(settings)
        with self.assertRaisesRegex(ga.Failure, "already sets GIT_AUTHOR_EMAIL"):
            self.wire(identity="other")
        self.assertEqual(self.settings(), settings)

    def test_an_unreadable_marker_is_refused_and_nothing_changes(self):
        mine = {"env": {ga.WIRED_KEY: "not json", "GIT_AUTHOR_NAME": "x"}}
        self.write(mine)
        for step in (self.wire, self.unwire):
            with self.assertRaisesRegex(ga.Failure, ga.WIRED_KEY):
                step()
        self.assertEqual(self.settings(), mine)


class SecondReview(WiringFixture):
    """Bugs found by the second review of the environment-only wiring; each test failed before its fix."""

    def child_env(self, identity="default", config=None):
        seen = {}
        with mock.patch.object(ga, "current_token", return_value=("ghs_x", {})):
            ga.cmd_run(types.SimpleNamespace(identity=identity, rest=["--", "git", "push"]),
                       self.config if config is None else config,
                       execvpe=lambda name, argv, env: seen.update(env), which=lambda c: "/bin/" + c)
        return seen

    def test_a_child_never_uses_credentials_that_belong_to_another_identity(self):
        other_key = os.path.join(self.tmp.name, "other.pem")
        with open(other_key, "wb") as f:
            f.write(b"OTHERKEY")
        os.environ.update(GITHUB_APP_ID="999", GITHUB_APP_PRIVATE_KEY_FILE=other_key)  # the default role's
        acme = {"appId": "123", "owner": "acme"}
        with open(ga.config_path("acme"), "w") as f:
            json.dump(acme, f)
        with open(ga.default_key_path("acme"), "wb") as f:
            f.write(b"ACMEKEY")
        child = self.child_env("acme", acme)
        self.assertEqual(ga.app_credentials("acme", acme, env=child), ("123", b"ACMEKEY"))
        self.assertEqual(ga.resolve_identity(None, child), "acme")

    def test_a_server_roles_file_still_pairs_its_identity_with_its_credentials(self):
        key = os.path.join(self.tmp.name, "reviewer.pem")
        with open(key, "wb") as f:
            f.write(b"REVIEWERKEY")
        role = {"GITHUB_APP_IDENTITY": "reviewer", "GITHUB_APP_ID": "555", "GITHUB_APP_PRIVATE_KEY_FILE": key,
                **ga.agent_env("reviewer", NAME, EMAIL)}
        self.assertEqual(ga.resolve_identity(None, role), "reviewer")
        self.assertEqual(ga.app_credentials("reviewer", {}, env=role), ("555", b"REVIEWERKEY"))

    def test_another_identitys_owner_in_the_environment_is_not_used(self):
        os.environ["GITHUB_APP_OWNER"] = "person-org"  # the default role's, not acme's
        with open(ga.default_key_path("acme"), "wb") as f:
            f.write(b"ACMEKEY")
        token, cached = self.token("acme", config={"appId": "123"})
        self.assertEqual(cached["installationId"], "7")

    def test_wire_keeps_the_settings_files_permissions(self):
        self.write({"env": {"ANTHROPIC_API_KEY": "secret"}})
        os.chmod(self.path, 0o600)
        self.wire()
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)

    def test_wire_writes_through_a_symlinked_settings_file(self):
        real = os.path.join(self.tmp.name, "dotfiles-settings.json")
        with open(real, "w") as f:
            json.dump({"env": {"MINE": "1"}}, f)
        os.symlink(real, self.path)
        self.wire()
        self.assertTrue(os.path.islink(self.path))
        with open(real) as f:
            self.assertIn("GIT_CONFIG_COUNT", json.load(f)["env"])

    def test_a_failed_wire_changes_nothing(self):
        os.environ["GIT_CONFIG_COUNT"] = "x"
        with self.assertRaises(ga.Failure):
            self.wire()
        self.assertFalse(os.path.exists(self.path))

    def test_the_helper_answers_however_github_com_is_spelled(self):
        args = types.SimpleNamespace(identity="default", operation="get")
        with mock.patch.object(ga, "current_token", side_effect=lambda i, c: ("ghs_x", {})):
            for host in ("GitHub.com", "github.com:443"):
                got = ga.cmd_credential(args, self.config, stdin=io.StringIO(f"protocol=https\nhost={host}\n"))
                self.assertIn("password=ghs_x", got, host)


class ThirdReview(WiringFixture):
    """Bugs found by the third review; each test failed before its fix."""

    def test_unwire_through_a_dangling_symlink_cleans_the_file_wire_wrote(self):
        target = os.path.join(self.tmp.name, "dotfiles", "settings.json")
        os.makedirs(os.path.dirname(target))
        os.symlink(target, self.path)  # the target doesn't exist yet
        self.wire()
        self.unwire()
        self.assertTrue(os.path.islink(self.path))
        env = {}
        if os.path.exists(target):
            with open(target) as f:
                env = json.load(f).get("env", {})
        self.assertEqual([k for k in env if k.startswith(("GIT_", "GITHUB_APP_"))], [])

    def test_a_failed_settings_write_leaves_the_earlier_wiring_undoable(self):
        self.write({"permissions": {}})
        self.wire()
        with mock.patch.object(ga, "write_json", side_effect=PermissionError("read-only")):
            with self.assertRaises(PermissionError):
                self.wire("other")
        self.unwire()
        self.assertEqual(self.settings(), {"permissions": {}})

    def test_a_failed_settings_write_changes_nothing(self):
        self.write({"permissions": {}})
        with mock.patch.object(ga.os, "replace", side_effect=PermissionError("read-only")):
            with self.assertRaises(PermissionError):
                self.wire()
        self.assertEqual(self.settings(), {"permissions": {}})

    def test_the_no_credentials_error_never_suggests_lending_another_identitys_app(self):
        os.environ.update(GITHUB_APP_IDENTITY="reviewer", GITHUB_APP_ID="555", GITHUB_APP_PRIVATE_KEY="k")
        with self.assertRaises(ga.Failure) as e:
            ga.app_credentials("bob", {})
        self.assertNotIn("GITHUB_APP_IDENTITY=bob", str(e.exception))


class FourthReview(WiringFixture):
    """Bugs found by the review of wire's write order and symlink handling; each test failed before its fix."""

    def app_keys(self, path):
        if not os.path.exists(path):
            return []
        with open(path) as f:
            return [k for k in json.load(f).get("env", {}) if k.startswith(("GIT_", "GITHUB_APP_"))]

    def linked_to(self, target, env):
        with open(target, "w") as f:
            json.dump({"env": env}, f)
        if os.path.lexists(self.path):
            os.remove(self.path)
        os.symlink(target, self.path)

    def test_repointing_the_settings_link_never_orphans_the_apps_keys(self):
        a, b = os.path.join(self.tmp.name, "a.json"), os.path.join(self.tmp.name, "b.json")
        self.linked_to(a, {"MINE": "a"})
        self.wire()
        self.linked_to(b, {"MINE": "b"})
        self.wire()
        self.unwire()
        self.assertEqual(self.app_keys(b), [])
        os.remove(self.path)
        os.symlink(a, self.path)  # a.json carries its own record, so it can still be undone
        self.unwire()
        with open(a) as f:
            self.assertEqual(json.load(f), {"env": {"MINE": "a"}})

    def test_a_link_to_another_projects_file_shares_that_files_wiring(self):
        # The file is the unit: linked to the other project's file, this project's
        # settings are that file, so unwiring through either leaves no stale state.
        a = os.path.join(self.tmp.name, "a.json")
        other = os.path.realpath(os.path.join(self.tmp.name, "other"))
        os.makedirs(os.path.join(other, ".claude"))
        other_file = ga.settings_path(other)
        with open(other_file, "w") as f:
            json.dump({"env": {"THEIRS": "1"}}, f)
        self.linked_to(a, {"MINE": "a"})
        self.wire()
        ga.cmd_wire(types.SimpleNamespace(identity="default", project=other), self.config)
        os.remove(self.path)
        os.symlink(other_file, self.path)
        self.wire()
        self.unwire()
        with open(other_file) as f:
            self.assertEqual(json.load(f), {"env": {"THEIRS": "1"}})
        with self.assertRaisesRegex(ga.Failure, "no record"):
            ga.cmd_unwire(types.SimpleNamespace(identity="default", project=other), self.config)

    def test_a_settings_file_recreated_by_wire_is_removed_by_unwire(self):
        self.write({"permissions": {}})
        self.wire()
        os.remove(self.path)
        self.wire()
        self.unwire()
        self.assertFalse(os.path.exists(self.path))


class FifthReview(WiringFixture):
    """Bugs found by the review of wire's record check; each test failed before its fix."""

    app_keys, linked_to = FourthReview.app_keys, FourthReview.linked_to

    def test_a_moved_project_can_still_be_unwired(self):
        self.write({"env": {"MINE": "1"}})
        self.wire()
        moved = self.project + "-moved"
        os.rename(self.project, moved)
        self.project, self.path = moved, ga.settings_path(moved)
        self.unwire()
        self.assertEqual(self.app_keys(self.path), [])


class SixthReview(WiringFixture):
    """Bugs found by the review of wire's in-file bookkeeping; each test failed before its fix."""

    def test_overlapping_writes_never_corrupt_the_settings_file(self):
        import threading
        self.write({"env": {"MINE": "keep"}})
        first_inside, release = threading.Event(), threading.Event()
        real_dump, calls = json.dump, []

        def slow_dump(data, f, **kw):
            calls.append(1)
            if len(calls) == 1:  # the first writer stops halfway, with its temp file open
                f.write("{")
                first_inside.set()
                release.wait(5)
                f.seek(0)
            real_dump(data, f, **kw)

        with mock.patch.object(ga.json, "dump", side_effect=slow_dump):
            # The writer that finishes last writes less, so any leftover bytes from the other show.
            first = threading.Thread(target=lambda: ga.write_json(self.path, {"env": {"A": "x"}}))
            first.start()
            first_inside.wait(5)
            try:
                ga.write_json(self.path, {"env": {"B": "y" * 400}})
            except OSError:
                pass
            release.set()
            first.join(5)
        self.settings()  # parses: the file is whole, whichever writer won

    def test_a_wired_value_edited_to_a_non_string_is_treated_as_changed(self):
        self.wire()
        settings = self.settings()
        settings["env"]["GIT_CONFIG_COUNT"] = 4
        self.write(settings)
        result = self.unwire()
        self.assertIn("GIT_CONFIG_COUNT", " ".join(result.get("warnings", [])))
        self.assertNotIn("GIT_AUTHOR_NAME", self.settings().get("env", {}))


class LockPlacement(WiringFixture):
    def test_wire_and_unwire_leave_no_lock_file_in_the_project(self):
        self.write({"env": {"MINE": "1"}})
        self.wire()
        self.unwire()
        self.assertEqual([n for n in os.listdir(os.path.dirname(self.path)) if n.endswith(".lock")], [])


class LockReview(WiringFixture):
    """Bugs found by the review of the write path and its lock; each test failed before its fix."""

    def test_two_spellings_of_one_settings_file_share_one_lock(self):
        upper = os.path.join(self.tmp.name, "CaseProj")
        os.makedirs(os.path.join(upper, ".claude"))
        lower = os.path.join(self.tmp.name, "caseproj")
        if not os.path.exists(lower):
            self.skipTest("needs a case-insensitive file system")
        for project in (upper, lower):
            with ga.settings_lock(ga.settings_path(project)):
                pass
        self.assertEqual(len(os.listdir(os.path.join(ga.xdg_dir("state"), "locks"))), 1)

    def test_two_spellings_of_the_settings_files_own_name_share_one_lock(self):
        shared = os.path.join(self.tmp.name, "shared")
        os.makedirs(shared)
        with open(os.path.join(shared, "S.json"), "w") as f:
            f.write("{}")
        if not os.path.exists(os.path.join(shared, "s.json")):
            self.skipTest("needs a case-insensitive file system")
        for name in ("S.json", "s.json", "café.json", "café.json"):
            with ga.settings_lock(os.path.join(shared, name)):
                pass
        self.assertEqual(len(os.listdir(os.path.join(ga.xdg_dir("state"), "locks"))), 2)

    def test_greek_names_that_fold_to_decomposed_forms_share_one_lock(self):
        folder = os.path.join(self.tmp.name, "greek")
        os.makedirs(folder)
        # One file on APFS: precomposed U+0390, and capital iota + dialytika + tonos.
        for name in ("sΐ.json", "sΪ́.json"):
            with ga.settings_lock(os.path.join(folder, name)):
                pass
        self.assertEqual(len(os.listdir(os.path.join(ga.xdg_dir("state"), "locks"))), 1)

    def test_a_new_settings_file_follows_the_umask(self):
        old = os.umask(0o077)
        self.addCleanup(os.umask, old)
        self.wire()
        self.assertEqual(stat.S_IMODE(os.stat(self.path).st_mode), 0o600)

    def test_a_path_that_is_not_utf8_can_be_locked(self):
        with ga.settings_lock(os.path.join(self.tmp.name, "proj\udcff", ".claude", "settings.local.json")):
            pass


class StoreAndForget(Env):
    def store(self, **kw):
        source = os.path.join(self.tmp.name, "downloaded.pem")
        with open(source, "wb") as f:
            f.write(b"NEWKEY")
        args = types.SimpleNamespace(identity="bot", app_id="321", key_file=source, owner="acme", **kw)
        return ga.cmd_store_credentials(args, {}, signer=fake_signer), source

    def test_store_copies_the_key_privately_and_records_the_app(self):
        result, source = self.store()
        target = ga.default_key_path("bot")
        self.assertEqual(open(target, "rb").read(), b"NEWKEY")
        self.assertEqual(stat.S_IMODE(os.stat(target).st_mode), 0o600)
        self.assertEqual(ga.load_config("bot"), {"appId": "321", "owner": "acme"})
        self.assertIn(source, " ".join(result["warnings"]))

    def test_a_non_numeric_app_id_is_refused(self):
        args = types.SimpleNamespace(identity="bot", app_id="my-app", key_file="x", owner=None)
        with self.assertRaisesRegex(ga.Failure, "numeric"):
            ga.cmd_store_credentials(args, {}, signer=fake_signer)

    def test_forget_deletes_the_key_and_cache(self):
        self.store()
        ga.current_token("bot", ga.load_config("bot"), now=NOW, opener=self.github, signer=fake_signer)
        result = ga.cmd_forget(types.SimpleNamespace(identity="bot"), ga.load_config("bot"))
        self.assertFalse(os.path.exists(ga.default_key_path("bot")))
        self.assertFalse(os.path.exists(ga.cache_path("bot")))
        self.assertTrue(result["forgotten"])

    def test_forget_keeps_a_key_file_it_did_not_make(self):
        path = os.path.join(self.tmp.name, "mine.pem")
        with open(path, "wb") as f:
            f.write(b"MINE")
        result = ga.cmd_forget(types.SimpleNamespace(identity="x"), {"appId": "1", "keyFile": path})
        self.assertTrue(os.path.exists(path))
        self.assertEqual(result["keptKeyFile"], path)
        self.assertIn("still works", " ".join(result["warnings"]))

    def test_forget_says_the_environment_still_holds_credentials(self):
        os.environ.update({"GITHUB_APP_ID": "1", "GITHUB_APP_PRIVATE_KEY": "K"})
        result = ga.cmd_forget(types.SimpleNamespace(identity="default"), {})
        self.assertIn("still set in the environment", " ".join(result["warnings"]))


class Regressions(Env):
    """Bugs found by bug-hunter; each test failed before its fix."""

    def test_gh_takes_its_own_leading_options(self):
        seen = {}
        with mock.patch.object(ga, "current_token", return_value=("ghs_x", {})), \
                mock.patch.object(ga.shutil, "which", return_value="/usr/bin/gh"), \
                mock.patch.object(ga, "commit_identity", return_value=("b[bot]", "1+b[bot]@x")), \
                mock.patch.object(ga.os, "execvpe", side_effect=lambda n, argv, env: seen.update(argv=argv)):
            code = ga.main(["--identity", "default", "gh", "-R", "acme/web", "pr", "list"])
        self.assertEqual(code, 0)
        self.assertEqual(seen["argv"], ["gh", "-R", "acme/web", "pr", "list"])

    def test_a_key_with_escaped_newlines_in_the_environment_is_read(self):
        os.environ.update({"GITHUB_APP_ID": "1", "GITHUB_APP_PRIVATE_KEY": "-----BEGIN\\nLINE\\n-----END\\n"})
        self.assertEqual(ga.app_credentials("default", {})[1], b"-----BEGIN\nLINE\n-----END\n")

    def test_a_reinstalled_app_is_found_again(self):
        self.token()
        self.github.installations = [{"id": 8, "account": {"login": "acme"}}]
        real = self.github.__call__

        def opener(req, timeout=None):
            if "/installations/7/" in req.full_url:
                raise urllib.error.HTTPError(req.full_url, 404, "Not Found", {}, io.BytesIO(b'{"message": "x"}'))
            return real(req, timeout)

        token, cached = ga.current_token("default", self.config, now=NOW + 31 * 60, opener=opener,
                                         signer=fake_signer)
        self.assertEqual(cached["installationId"], "8")


REAL_API, REAL_JWT, REAL_BUILD_OPENER = ga.api, ga.app_jwt, urllib.request.build_opener


class RelayFixture(Env):
    """A machine whose inquisitor.json names `maya-relay`, App 123, as the GitHub
    relay, and whose `worker` stores App 456. GitHub is faked by self.opener:
    GET /app answers with self.app_id, or fails when it is None, and
    self.app_lookups counts the lookups of a client ID; every other request
    goes to self.github."""

    def setUp(self):
        super().setUp()
        self.app_id = 456
        self.app_lookups = 0
        real = self.github.__call__

        def github(req, timeout=None):
            if req.full_url == ga.API + "/app":
                claims = req.headers["Authorization"].split(".")[1]
                if not json.loads(base64.urlsafe_b64decode(claims + "=="))["iss"].isdigit():
                    # A client ID's lookup; check's GET /app for the App's name signs with a numeric ID.
                    self.app_lookups += 1
                if self.app_id is None:
                    raise urllib.error.URLError("no network")
                body = {"id": self.app_id, "slug": "acme-agent", "name": "acme agent"}
                return Response(json.dumps(body).encode())
            return real(req, timeout)

        self.opener = github
        self.store_identity("maya-relay", "123")
        self.store_identity("worker", "456")
        self.inquisitor({"answer_service": {"github": {"relay": "maya-relay"}}})
        # A test that calls setUp again, once per subtest, finds ga.api already
        # patched; wrapping the module's originals keeps fakes from wrapping fakes.
        real_api, real_jwt = REAL_API, REAL_JWT
        for name, fake in (("api", lambda m, p, t, body=None, opener=None: real_api(m, p, t, body, opener=github)),
                           ("app_jwt", lambda i, k, n, signer=None: real_jwt(i, k, n, fake_signer))):
            patcher = mock.patch.object(ga, name, fake)
            patcher.start()
            self.addCleanup(patcher.stop)

    def store_identity(self, identity, app_id, **extra):
        with open(ga.default_key_path(identity), "wb") as f:
            f.write(b"KEY-" + identity.encode())
        ga.write_config(identity, {"appId": app_id, "owner": "acme", **extra})

    def inquisitor(self, data=None, text=None):
        path = ga.inquisitor_config_path()
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write(text if text is not None else json.dumps(data))

    def status(self, identity):
        return ga.relay_status(identity, ga.load_config(identity))

    def main(self, *argv, stdin=""):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err), mock.patch.object(ga.sys, "stdin", io.StringIO(stdin)):
            code = ga.main(list(argv))
        return code, out.getvalue(), err.getvalue()

    def check(self, identity):
        code, out, _ = self.main("--identity", identity, "check")
        return code, json.loads(out)

    def client_id_worker(self, client_id="Iv23liAbCdEf"):
        """`worker` from the environment, with a client ID in GITHUB_APP_ID."""
        key = os.path.join(self.tmp.name, "worker-env.pem")
        with open(key, "wb") as f:
            f.write(b"ENVKEY")
        os.environ.update({"GITHUB_APP_IDENTITY": "worker", "GITHUB_APP_ID": client_id,
                           "GITHUB_APP_PRIVATE_KEY_FILE": key, "GITHUB_APP_OWNER": "acme"})


class RelayIdentities(RelayFixture):
    # @scenario github-app: A changed HOME does not hide the relay setting
    # RelayFixture's inquisitor.json names maya-relay; XDG_CONFIG_HOME stays set.
    def test_a_changed_home_does_not_hide_the_relay_setting(self):
        self.assertEqual(ga.inquisitor_config_path(),
                         os.path.join(os.environ["XDG_CONFIG_HOME"], "shared-skills", "inquisitor.json"))
        empty = os.path.join(self.tmp.name, "empty-home")
        os.makedirs(empty)
        os.environ["HOME"] = empty
        code, out, err = self.main("--identity", "maya-relay", "token")
        self.assertNotEqual(code, 0)
        self.assertNotIn("ghs_", out + err)
        self.assertIn("relay", err)

    def test_without_xdg_folders_each_is_under_home(self):
        del os.environ["XDG_CONFIG_HOME"], os.environ["XDG_STATE_HOME"]
        self.assertEqual(ga.xdg_dir("state"), os.path.join(self.tmp.name, ".local", "state", "github-app"))
        self.assertEqual(ga.inquisitor_config_path(),
                         os.path.join(self.tmp.name, ".config", "shared-skills", "inquisitor.json"))
        self.assertEqual(ga.xdg_dir("config"), os.path.join(self.tmp.name, ".config", "github-app"))

    def test_a_passed_environment_sets_the_config_folder(self):
        self.assertEqual(ga.xdg_dir("config", {"XDG_CONFIG_HOME": "/x"}), os.path.join("/x", "github-app"))
        self.assertEqual(ga.xdg_dir("config", {"XDG_CONFIG_HOME": ""}),
                         os.path.join(self.tmp.name, ".config", "github-app"))

    # @scenario github-app: The identity the configuration names is a relay identity
    def test_the_named_identity_is_a_relay_identity(self):
        self.assertEqual(self.status("maya-relay")[:2], (True, "named"))
        self.assertFalse(self.status("worker").is_relay)

    # @scenario github-app: The same App stored for another account is a relay identity too
    # (the spec's scenario name: another identity, with another owner, holding the relay's App)
    def test_the_same_app_under_another_identity_is_a_relay_identity(self):
        self.store_identity("maya-relay-acme", "123", owner="other")
        self.assertEqual(self.status("maya-relay-acme")[:2], (True, "same-app-id"))
        key = os.path.join(self.tmp.name, "env.pem")
        with open(key, "wb") as f:
            f.write(b"ENVKEY")
        os.environ.update({"GITHUB_APP_IDENTITY": "envbot", "GITHUB_APP_ID": "123",
                           "GITHUB_APP_PRIVATE_KEY_FILE": key})
        self.assertEqual(ga.relay_status("envbot", {})[:2], (True, "same-app-id"))

    # @scenario github-app: Without a GitHub relay no identity is one
    def test_without_a_relay_no_identity_is_one(self):
        os.remove(ga.inquisitor_config_path())
        self.assertEqual(self.status("maya-relay"), ga.NOT_RELAY)
        for data in ({}, {"answer_service": {}}, {"answer_service": {"github": {}}},
                     {"answer_service": {"linear": {"relay": "maya-relay"}}}):
            with self.subTest(data=data):
                self.inquisitor(data)
                self.assertEqual(self.status("maya-relay"), ga.NOT_RELAY)
                code, out, _ = self.main("--identity", "maya-relay", "token")
                self.assertEqual(code, 0)
                self.assertTrue(out.startswith("ghs_"))

    # @scenario github-app: A relay whose App ID cannot be read makes every identity a relay identity
    def test_an_unreadable_relay_app_id_makes_every_identity_a_relay_identity(self):
        ga.write_config("maya-relay", {"owner": "acme"})
        code, out, err = self.main("--identity", "worker", "token")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("cannot read the App ID of the GitHub relay 'maya-relay'", err)
        self.assertIn("--identity maya-relay store-credentials", err)
        _, result = self.check("worker")
        self.assertEqual(result["relay"], {"isRelay": True, "reason": "relay-app-id-unreadable"})
        self.assertIn("--identity maya-relay store-credentials", " ".join(result["warnings"]))
        # The relay's credentials in the environment are no source of its App ID.
        key = os.path.join(self.tmp.name, "env.pem")
        with open(key, "wb") as f:
            f.write(b"ENVKEY")
        os.environ.update({"GITHUB_APP_IDENTITY": "maya-relay", "GITHUB_APP_ID": "123",
                           "GITHUB_APP_PRIVATE_KEY_FILE": key})
        code, out, err = self.main("--identity", "worker", "token")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("cannot read the App ID of the GitHub relay 'maya-relay'", err)


class ClientIds(RelayFixture):
    # @scenario github-app: A client ID of the relay's App makes the identity a relay identity
    def test_a_client_id_of_the_relays_app_is_a_relay_identity(self):
        self.client_id_worker()
        self.app_id = 123
        code, out, err = self.main("--identity", "worker", "token")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("'worker' is a relay identity", err)
        self.assertEqual(self.status("worker")[:2], (True, "client-id"))

    # @scenario github-app: A client ID of another App leaves the identity alone
    def test_a_client_id_of_another_app_is_left_alone(self):
        self.client_id_worker()
        code, out, _ = self.main("--identity", "worker", "token")
        self.assertEqual((code, out.strip()), (0, "ghs_1"))

    # @scenario github-app: A client ID whose App cannot be learned makes the identity a relay identity
    def test_a_client_id_whose_app_cannot_be_learned_is_a_relay_identity(self):
        self.client_id_worker()
        self.app_id = None
        code, out, err = self.main("--identity", "worker", "token")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("could not learn which App 'worker'", err)
        self.assertIn("no network", err)
        _, result = self.check("worker")
        self.assertEqual(result["relay"], {"isRelay": True, "reason": "lookup-failed"})
        self.assertIn("could not learn which App 'worker'", " ".join(result["warnings"]))

    # @scenario github-app: A client ID whose App cannot be learned makes the identity a relay identity
    def test_a_key_github_refuses_fails_the_lookup(self):
        self.client_id_worker()
        real = self.opener

        def refusing(req, timeout=None):
            if req.full_url == ga.API + "/app":
                raise urllib.error.HTTPError(req.full_url, 401, "Unauthorized", {},
                                             io.BytesIO(b'{"message": "A JSON web token could not be decoded"}'))
            return real(req, timeout)

        self.opener = refusing
        with mock.patch.object(ga, "api", lambda m, p, t, body=None, opener=None:
                               RelayFixture.real_api(m, p, t, body, opener=refusing)):
            code, _, err = self.main("--identity", "worker", "token")
        self.assertEqual(code, 1)
        self.assertIn("401", err)

    # @scenario github-app: A later command uses the stored App ID
    def test_a_later_command_uses_the_stored_app_id(self):
        self.client_id_worker()
        before = ga.load_config("worker")["appId"]
        self.main("--identity", "worker", "token")
        self.main("--identity", "worker", "token")
        self.assertEqual(self.app_lookups, 1)
        self.assertEqual(ga.load_config("worker")["appId"], before)
        self.assertEqual(ga.load_config("worker")[ga.CLIENT_IDS_KEY], {"Iv23liAbCdEf": "456"})
        # Judged by the stored 456, with no new lookup: once the relay holds 456, worker is a relay identity.
        ga.write_config("maya-relay", {"appId": "456", "owner": "acme"})
        self.assertEqual(self.status("worker")[:2], (True, "client-id"))
        self.assertEqual(self.app_lookups, 1)
        os.environ["GITHUB_APP_ID"] = "Iv23liOther"
        self.main("--identity", "worker", "token")
        self.assertEqual(self.app_lookups, 2)

    def test_a_client_id_identity_with_no_config_gets_one(self):
        self.client_id_worker()
        os.remove(ga.config_path("worker"))
        self.main("--identity", "worker", "token")
        self.assertEqual(ga.load_config("worker"), {ga.CLIENT_IDS_KEY: {"Iv23liAbCdEf": "456"}})

    # @scenario github-app: A failed lookup stores nothing
    def test_a_failed_lookup_stores_nothing(self):
        self.client_id_worker()
        self.app_id = None
        self.main("--identity", "worker", "token")
        self.assertNotIn(ga.CLIENT_IDS_KEY, ga.load_config("worker"))
        self.app_id = 456
        self.main("--identity", "worker", "token")
        self.assertEqual(self.app_lookups, 2)
        # A config file that can't be written stores nothing either.
        os.environ["GITHUB_APP_ID"] = "Iv23liUnwritable"
        with mock.patch.object(ga, "write_config", side_effect=OSError("read-only")):
            self.assertEqual(self.main("--identity", "worker", "token")[0], 0)
        self.main("--identity", "worker", "token")
        self.assertEqual(self.app_lookups, 4)


RelayFixture.real_api = staticmethod(ga.api)


class Sharers(RelayFixture):
    WARNING = ("maya-relay-acme uses the relay's App, so it counts as a relay identity and can't run gh, "
               "github-app's run or git push; use a different App for agent work.")

    def store(self, identity, app_id):
        source = os.path.join(self.tmp.name, "downloaded.pem")
        with open(source, "wb") as f:
            f.write(b"NEWKEY")
        args = types.SimpleNamespace(identity=identity, app_id=app_id, key_file=source, owner="acme")
        return ga.cmd_store_credentials(args, ga.load_config(identity), signer=fake_signer)

    # @scenario github-app: Storing the relay's App under another identity warns
    def test_storing_the_relays_app_under_another_identity_warns(self):
        self.assertIn(self.WARNING, self.store("maya-relay-acme", "123")["warnings"])
        for identity in ("maya-relay", "maya-relay-acme"):
            with self.subTest(identity=identity):
                _, result = self.check(identity)
                self.assertIn(self.WARNING, result["warnings"])
                self.assertFalse(any(w.startswith("maya-relay uses") for w in result["warnings"]))

    # @scenario github-app: An identity with its own App gets no such warning
    def test_an_identity_with_its_own_app_gets_no_such_warning(self):
        warnings = self.store("worker", "456").get("warnings", [])
        _, worker = self.check("worker")
        _, relay = self.check("maya-relay")
        for found in (warnings, worker.get("warnings", []), relay.get("warnings", [])):
            self.assertFalse(any("uses the relay's App" in w for w in found), found)


class SharersByTheAppTheyUse(RelayFixture):
    # @scenario github-app: A sharer is judged by the App ID its credentials hold
    def test_a_sharer_is_judged_by_the_app_id_its_credentials_hold(self):
        self.store_identity("acme", "123")
        key = os.path.join(self.tmp.name, "env.pem")
        with open(key, "wb") as f:
            f.write(b"ENVKEY")
        os.environ.update({"GITHUB_APP_IDENTITY": "acme", "GITHUB_APP_ID": "999",
                           "GITHUB_APP_PRIVATE_KEY_FILE": key})
        for identity in ("acme", "maya-relay"):
            with self.subTest(identity=identity):
                _, result = self.check(identity)
                self.assertFalse(any(w.startswith("acme uses") for w in result.get("warnings", [])), result)
        self.assertEqual(self.check("acme")[1]["relay"], {"isRelay": False, "reason": None})
        # The environment's credentials now name envbot, which has no config file,
        # and hold GITHUB_APP_ID=123, the relay's App ID: envbot is a sharer. acme is judged again by its
        # stored 123, so it is one too.
        os.environ.update({"GITHUB_APP_IDENTITY": "envbot", "GITHUB_APP_ID": "123"})
        _, result = self.check("maya-relay")
        self.assertTrue(any(w.startswith("envbot uses") for w in result.get("warnings", [])), result)
        self.assertTrue(any(w.startswith("acme uses") for w in result.get("warnings", [])), result)


class SharerRegressions(RelayFixture):
    """Bugs that the bug-hunter skill's review found while the sharer rule
    changed, in name-case matching and client IDs; each test failed before
    its fix."""

    def test_the_environments_identity_named_in_another_case_is_judged_by_the_environment(self):
        self.store_identity("bot", "999")
        os.environ.update({"GITHUB_APP_IDENTITY": "Bot", "GITHUB_APP_ID": "123",
                           "GITHUB_APP_PRIVATE_KEY_FILE": ga.default_key_path("bot")})
        self.assertEqual(self.status("Bot")[:2], (True, "same-app-id"))
        self.assertEqual(self.status("bot")[:2], (True, "same-app-id"))
        self.assertTrue(any(w.split()[0].lower() == "bot" for w in ga.sharer_warnings("maya-relay")))

    def test_store_credentials_warns_of_the_environment_named_in_another_case(self):
        os.environ.update({"GITHUB_APP_IDENTITY": "bot", "GITHUB_APP_ID": "555",
                           "GITHUB_APP_PRIVATE_KEY_FILE": ga.default_key_path("worker")})
        source = os.path.join(self.tmp.name, "downloaded.pem")
        with open(source, "wb") as f:
            f.write(b"NEWKEY")
        args = types.SimpleNamespace(identity="Bot", app_id="999", key_file=source, owner="acme")
        result = ga.cmd_store_credentials(args, {}, signer=fake_signer)
        self.assertIn("overrides the stored key", " ".join(result.get("warnings", [])))

    def test_an_empty_app_id_is_no_sharer_whatever_client_ids_are_stored(self):
        ga.write_config("w", {"clientIdAppIds": {"": "123"}})
        self.assertEqual(self.status("w")[:2], (False, None))
        self.assertFalse(any(w.startswith("w uses") for w in ga.sharer_warnings("maya-relay")))

    # @scenario github-app: A sharer is judged by the App ID its credentials hold
    def test_a_client_id_whose_stored_app_is_the_relays_is_a_sharer(self):
        self.store_identity("worker", "Iv23liAbCdEf", clientIdAppIds={"Iv23liAbCdEf": "123"})
        self.assertEqual(self.status("worker")[:2], (True, "client-id"))
        self.assertTrue(any(w.startswith("worker uses") for w in ga.sharer_warnings("maya-relay")))


class MalformedRelaySetting(RelayFixture):
    # @scenario github-app: An unreadable configuration refuses token commands for every identity
    # (the spec's scenario name: inquisitor.json holds no JSON, and github-app refuses)
    def test_an_unreadable_configuration_refuses_every_identity(self):
        self.inquisitor(text="{not json")
        with mock.patch.object(ga.os, "execvpe") as execvpe:
            code, out, err = self.main("--identity", "worker", "gh", "pr", "view", "5")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("inquisitor.json", err)
        execvpe.assert_not_called()
        self.assertEqual(self.status("worker")[:2], (True, "untrusted-setting"))

    # @scenario github-app: A malformed relay setting is named with its fix
    def test_a_malformed_relay_setting_is_named_with_its_fix(self):
        for data, key in (({"answer_service": 5}, "answer_service must be a JSON object, not a number"),
                          ({"answer_service": {"github": "x"}},
                           "answer_service.github must be a JSON object, not a string"),
                          ([], "the top level of"),
                          ({"answer_service": {"github": {"relay": 7}}}, "answer_service.github.relay in")):
            with self.subTest(data=data):
                self.inquisitor(data)
                code, _, err = self.main("--identity", "worker", "token")
                self.assertEqual(code, 1)
                self.assertIn(key.split(" must")[0], err)
                self.assertIn("make it an object, or remove it" if "relay in" not in key else "set it to that name",
                              err)
                _, result = self.check("worker")
                self.assertEqual(result["relay"], {"isRelay": True, "reason": "untrusted-setting"})
                self.assertIn(key.split(" must")[0], " ".join(result["warnings"]))

    # @scenario github-app: A relay named a/b makes every identity a relay identity
    def test_a_relay_named_a_slash_b_makes_every_identity_a_relay_identity(self):
        self.inquisitor({"answer_service": {"github": {"relay": "a/b"}}})
        code, out, err = self.main("--identity", "worker", "token")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("'a/b', an invalid relay name", err)
        self.assertIn("of letters, digits, '_', '.' and '-' only", err)
        code, result = self.check("worker")
        self.assertEqual(code, 0)
        self.assertEqual(result["relay"], {"isRelay": True, "reason": "invalid-name"})
        self.assertIn("'a/b', an invalid relay name", " ".join(result["warnings"]))


class CheckRelayField(RelayFixture):
    # @scenario github-app: check names why an identity is a relay identity
    def test_check_names_each_reason(self):
        cases = []
        cases.append(("named", "maya-relay", lambda: None))
        cases.append(("untrusted-setting", "worker", lambda: self.inquisitor({"answer_service": 5})))
        cases.append(("invalid-name", "worker",
                      lambda: self.inquisitor({"answer_service": {"github": {"relay": "a/b"}}})))
        cases.append(("relay-app-id-unreadable", "worker", lambda: ga.write_config("maya-relay", {})))
        cases.append(("same-app-id", "worker", lambda: ga.write_config("worker", {"appId": "123", "owner": "acme"})))

        def client(app_id):
            self.client_id_worker()
            self.app_id = app_id

        cases.append(("client-id", "worker", lambda: client(123)))
        cases.append(("lookup-failed", "worker", lambda: client(None)))
        self.assertEqual([c[0] for c in cases], list(ga.REASONS))
        for reason, identity, arrange in cases:
            with self.subTest(reason=reason):
                self.setUp()
                arrange()
                _, result = self.check(identity)
                self.assertEqual(result["relay"], {"isRelay": True, "reason": reason})
        # The named relay whose App ID cannot be read gets the reason "named", the first that applies.
        self.setUp()
        ga.write_config("maya-relay", {})
        self.assertEqual(self.check("maya-relay")[1]["relay"], {"isRelay": True, "reason": "named"})
        # Judged by a client ID's App ID stored by an earlier lookup, the reason is "client-id" too, with no request.
        self.setUp()
        self.client_id_worker()
        self.app_id = 123
        self.status("worker")
        lookups = self.app_lookups
        self.assertEqual(self.status("worker")[:2], (True, "client-id"))
        self.assertEqual(self.app_lookups, lookups)

    # @scenario github-app: check reports an identity that is no relay identity
    def test_check_reports_an_identity_that_is_no_relay_identity(self):
        code, result = self.check("worker")
        self.assertEqual(code, 0)
        self.assertEqual(result["relay"], {"isRelay": False, "reason": None})

    # @scenario github-app: check reports relay without minting a token
    # (the spec's scenario name: check tries to mint, GitHub refuses, and relay is still reported)
    def test_check_reports_relay_when_minting_fails(self):
        real = self.opener

        def refusing(req, timeout=None):
            if req.full_url.endswith("/access_tokens"):
                raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b'{"message": "no"}'))
            return real(req, timeout)

        with mock.patch.object(ga, "api", lambda m, p, t, body=None, opener=None:
                               RelayFixture.real_api(m, p, t, body, opener=refusing)):
            code, result = self.check("maya-relay")
        self.assertEqual(code, 1)
        self.assertFalse(result["ok"])
        self.assertEqual(result["relay"], {"isRelay": True, "reason": "named"})


class Refusals(RelayFixture):
    # @scenario github-app: Each token-handing command refuses a relay identity
    def test_each_token_handing_command_refuses_a_relay_identity(self):
        project = os.path.join(self.tmp.name, "project")
        os.makedirs(project)
        calls = (("token",), ("gh", "auth", "token"), ("run", "--", "git", "push"), ("wire", "--project", project),
                 ("env",), ("credential", "get"))
        with mock.patch.object(ga.os, "execvpe") as execvpe, mock.patch.object(ga.subprocess, "run") as run:
            for call in calls:
                with self.subTest(call=call):
                    code, out, err = self.main("--identity", "maya-relay", *call,
                                               stdin="protocol=https\nhost=github.com\n\n")
                    self.assertNotEqual(code, 0)
                    self.assertNotIn("ghs_", out + err)
                    # wire prints its JSON result on standard output; the others print errors on standard error.
                    said = json.loads(out)["error"] if call[0] == "wire" else err
                    self.assertEqual(out == "", call[0] != "wire")
                    self.assertIn("'maya-relay' is a relay identity", said)
                    self.assertIn("acts only through api", said)
            execvpe.assert_not_called()
            run.assert_not_called()
        self.assertFalse(os.path.exists(ga.settings_path(project)))
        self.assertEqual(self.github.minted, 0)

    # @scenario github-app: A project wired before its identity became a relay cannot push
    def test_a_project_wired_before_its_identity_became_a_relay_cannot_push(self):
        project = os.path.join(self.tmp.name, "project")
        os.makedirs(project)
        self.inquisitor({})
        with mock.patch.object(ga, "commit_identity", return_value=(NAME, EMAIL)):
            self.assertEqual(self.main("--identity", "worker", "wire", "--project", project)[0], 0)
        self.inquisitor({"answer_service": {"github": {"relay": "worker"}}})
        code, out, err = self.main("--identity", "worker", "credential", "get",
                                   stdin="protocol=https\nhost=github.com\n\n")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("'worker' is a relay identity", err)
        code, out, _ = self.main("--identity", "worker", "unwire", "--project", project)
        self.assertEqual(code, 0)
        self.assertTrue(json.loads(out)["unwired"])
        self.assertFalse(os.path.exists(ga.settings_path(project)))

    # @scenario github-app: A relay identity's check still runs
    def test_a_relay_identitys_check_still_runs(self):
        code, out, _ = self.main("--identity", "maya-relay", "check")
        self.assertEqual(code, 0)
        result = json.loads(out)
        self.assertEqual((result["app"], result["installationId"]), ("acme-agent", "7"))
        self.assertNotIn("ghs_", out)


class RelayRegressions(RelayFixture):
    """Bugs found by bug-hunter in the relay rules; each test failed before its fix."""

    def test_a_relay_name_ending_in_a_newline_is_an_invalid_name(self):
        self.inquisitor({"answer_service": {"github": {"relay": "maya-relay\n"}}})
        self.assertEqual(self.status("worker")[:2], (True, "invalid-name"))

    def test_store_credentials_keeps_a_client_ids_stored_app_id(self):
        self.client_id_worker()
        source = os.path.join(self.tmp.name, "new.pem")
        with open(source, "wb") as f:
            f.write(b"NEWKEY")
        store = lambda args, config: ga.cmd_store_credentials(args, config, signer=fake_signer)  # noqa: E731
        with mock.patch.dict(ga.COMMANDS, {"store-credentials": store}):
            self.assertEqual(self.main("--identity", "worker", "store-credentials", "--app-id", "789",
                                       "--key-file", source)[0], 0)
        self.assertEqual(ga.load_config("worker")[ga.CLIENT_IDS_KEY], {"Iv23liAbCdEf": "456"})


    def test_the_relays_own_check_warns_that_its_app_id_cannot_be_read(self):
        ga.write_config("maya-relay", {"owner": "acme"})
        _, result = self.check("maya-relay")
        self.assertEqual(result["relay"], {"isRelay": True, "reason": "named"})
        self.assertIn("--identity maya-relay store-credentials", " ".join(result.get("warnings") or []))

    # @scenario github-app: A relay named in another letter case is the relay
    def test_a_relay_named_in_another_case_is_the_relay(self):
        # The relay setting's name, the identity asked about and the sharers'
        # names are all compared ignoring case. The fixture's maya-relay.json
        # goes, and the relay's file is stored as Maya-Relay.json, the
        # setting's own spelling: a lookup by that spelling then finds it on a
        # case-sensitive file system too, and only the name comparisons are
        # tested.
        self.inquisitor({"answer_service": {"github": {"relay": "Maya-Relay"}}})
        os.remove(ga.config_path("maya-relay"))
        self.store_identity("Maya-Relay", "123")
        self.store_identity("maya-relay-acme", "123")
        self.assertEqual(ga.relay_status("maya-relay", {})[:2], (True, "named"))
        warnings = ga.sharer_warnings("maya-relay")
        self.assertEqual([w.split()[0] for w in warnings], ["maya-relay-acme"])
        self.assertEqual(ga.sharer_warnings("MAYA-RELAY-ACME"), warnings)

    # Checks only the GITHUB_APP_IDENTITY clause of the scenario tagged below;
    # spec-trace finds this test by that tag. The fixture's worker stores App
    # 456 and the relay is App 123. The environment's credentials, named
    # WORKER, match worker ignoring case, so they replace its stored ones, and
    # worker holds the relay's App.
    # @scenario github-app: A relay named in another letter case is the relay
    def test_the_environments_identity_named_in_another_case_is_the_relay_identity(self):
        os.environ.update({"GITHUB_APP_IDENTITY": "WORKER", "GITHUB_APP_ID": "123",
                           "GITHUB_APP_PRIVATE_KEY_FILE": ga.default_key_path("worker")})
        code, out, err = self.main("--identity", "worker", "token")
        self.assertEqual((code, out), (1, ""))
        self.assertIn("'worker' is a relay identity", err)

    @unittest.skipUnless(os.path.exists(__file__.swapcase()),
                         "needs a case-insensitive file system")
    def test_a_relay_named_in_another_case_is_no_sharer_of_itself(self):
        self.inquisitor({"answer_service": {"github": {"relay": "Maya-Relay"}}})
        self.store_identity("maya-relay-acme", "123")
        warnings = ga.sharer_warnings("maya-relay")
        self.assertFalse(any(w.startswith("maya-relay uses") for w in warnings), warnings)
        self.assertTrue(any(w.startswith("maya-relay-acme uses") for w in warnings), warnings)


class RelayGaps(RelayFixture):
    """Behaviour that mutation testing found no test checked."""

    def test_the_default_identity_storing_the_relays_app_is_a_relay_identity(self):
        self.store_identity("default", "123")
        self.assertEqual(self.status("default")[:2], (True, "same-app-id"))

    def test_another_identitys_environment_is_not_borrowed(self):
        key = os.path.join(self.tmp.name, "env.pem")
        with open(key, "wb") as f:
            f.write(b"ENVKEY")
        os.environ.update({"GITHUB_APP_IDENTITY": "envbot", "GITHUB_APP_ID": "123",
                           "GITHUB_APP_PRIVATE_KEY_FILE": key})
        self.assertEqual(self.status("worker"), ga.NOT_RELAY)

    def test_app_ids_padded_with_whitespace_are_compared_trimmed(self):
        key = os.path.join(self.tmp.name, "env.pem")
        with open(key, "wb") as f:
            f.write(b"ENVKEY")
        os.environ.update({"GITHUB_APP_IDENTITY": "envbot", "GITHUB_APP_ID": " 123\r",
                           "GITHUB_APP_PRIVATE_KEY_FILE": key})
        self.assertEqual(ga.relay_status("envbot", {})[:2], (True, "same-app-id"))
        self.assertEqual(self.app_lookups, 0)
        ga.write_config("padded", {"appId": " 123 "})
        self.assertEqual(self.status("padded")[:2], (True, "same-app-id"))
        self.assertIn("padded uses the relay's App", " ".join(ga.sharer_warnings("maya-relay")))

    def test_a_relay_with_no_app_id_names_no_sharer(self):
        ga.write_config("maya-relay", {"owner": "acme"})
        ga.write_config("other", {"owner": "acme"})
        _, result = self.check("maya-relay")
        self.assertFalse(any("uses the relay's App" in w for w in result.get("warnings", [])), result)

    def test_a_failing_command_other_than_check_prints_only_ok_and_error(self):
        code, out, _ = self.main("--identity", "worker", "store-credentials", "--app-id", "my-app",
                                 "--key-file", "x")
        self.assertEqual(code, 1)
        self.assertEqual(set(json.loads(out)), {"ok", "error"})


class FakeKeychain:
    """Stands in for subprocess.run for `security` or `secret-tool`, holding entries
    by (service, account). `fail` makes every call fail as the tool does with no
    keychain service; `hang` makes the named subcommand time out at once."""

    def __init__(self, tool):
        self.tool = tool
        self.entries = {}
        self.calls = []
        self.fail = False
        self.fail_clear = None  # (exit code, standard error) for a clear that fails
        # security -i stores nothing and still exits 0, as the real tool does when
        # the command it reads fails.
        self.interactive_fails = False
        self.hang = None

    def __call__(self, cmd, input=None, capture_output=False, text=False, timeout=None):
        self.calls.append((list(cmd), input, timeout))
        done = lambda code, out="", err="": types.SimpleNamespace(returncode=code, stdout=out, stderr=err)  # noqa: E731
        if self.tool == "security":
            if cmd[1] == "-i" and self.interactive_fails:
                return done(0, err="security: SecKeychainItemCreateFromContent: The user name or passphrase you "
                                   "entered is not correct.")
            if cmd[1] == "-i":
                words = input.split()
                sub, service, account, value = words[0], words[3], words[5], bytes.fromhex(words[7]).decode()
            else:
                sub = cmd[1]
                service, account = cmd[cmd.index("-s") + 1], cmd[cmd.index("-a") + 1]
            if self.hang and sub == self.hang:
                raise subprocess.TimeoutExpired(cmd, timeout)
            if self.fail:
                return done(51, err="security: SecKeychainSearchCopyNext: User interaction is not allowed.")
            if sub == "find-generic-password":
                if "-w" not in cmd:  # without -w, security prints the item's attributes, not its password
                    return done(0, 'keychain: "x"\nversion: 256\nclass: "genp"\n')
                found = self.entries.get((service, account))
                return done(0, found + "\n") if found is not None else done(44, err="could not be found")
            if sub == "add-generic-password":
                self.entries[(service, account)] = value
                return done(0)
            if sub == "delete-generic-password":
                return done(0) if self.entries.pop((service, account), None) is not None else done(44)
        else:
            sub, service, account = cmd[1], cmd[cmd.index("service") + 1], cmd[cmd.index("account") + 1]
            if self.hang and sub == self.hang:
                raise subprocess.TimeoutExpired(cmd, timeout)
            if self.fail:
                return done(1, err="Cannot autolaunch D-Bus without X11 $DISPLAY")
            if sub == "lookup":
                found = self.entries.get((service, account))
                return done(0, found) if found is not None else done(1)
            if sub == "store":
                self.entries[(service, account)] = input
                return done(0)
            if sub == "clear" and self.fail_clear:
                return done(self.fail_clear[0], err=self.fail_clear[1])
            if sub == "clear":
                # libsecret's clear exits 1, silently, when nothing matched.
                return done(0) if self.entries.pop((service, account), None) is not None else done(1)
        raise AssertionError(f"unexpected keychain call {cmd}")


class ApiFixture(RelayFixture):
    """`api` against a fake api.github.com: each request is recorded, and answered
    from `self.answers`, a list of (status, body, headers) used in turn, else 200."""

    def setUp(self):
        super().setUp()
        self.requests = []
        self.answers = []
        fake = self

        class Opener:
            def open(self, req, timeout=None):
                body = req.data.decode() if req.data is not None else None
                fake.requests.append((req.get_method(), req.full_url, req.headers.get("Authorization"), body))
                status, text, headers = fake.answers.pop(0) if fake.answers else (200, '{"id": 9}', {})
                if status >= 300:
                    raise urllib.error.HTTPError(req.full_url, status, "answer", headers, io.BytesIO(text.encode()))
                return Response(text.encode())

        for target, name, value in ((ga.urllib.request, "build_opener", lambda *handlers: Opener()),
                                    (ga.subprocess, "run", self.no_program),
                                    (ga.os, "execvpe", self.no_program)):
            patcher = mock.patch.object(target, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)
        os.chdir(self.tmp.name)
        self.addCleanup(os.chdir, os.path.dirname(os.path.abspath(__file__)))

    def no_program(self, *a, **k):
        raise AssertionError(f"api started a program: {a}")

    def api(self, *words, identity="maya-relay", stdin=""):
        return self.main("--identity", identity, "api", *words, stdin=stdin)

    def write(self, name, text):
        with open(os.path.join(self.tmp.name, name), "w", encoding="utf-8") as f:
            f.write(text)


class ApiCommand(ApiFixture):
    # @scenario github-app: A relay posts, edits and deletes a comment through api
    def test_a_relay_posts_edits_and_deletes_a_comment(self):
        self.answers = [(201, '{"id": 9, "body": "User says: yes"}', {}), (200, '{"id": 9}', {}), (204, "", {})]
        posted = self.api("-X", "POST", "repos/o/r/issues/5/comments", "-F", "body=@-", stdin="User says: yes")
        edited = self.api("-X", "PATCH", "repos/o/r/issues/comments/9", "-F", "body=@-", stdin="User says: no")
        deleted = self.api("-X", "DELETE", "repos/o/r/issues/comments/9")
        self.assertEqual([r[0] for r in (posted, edited, deleted)], [0, 0, 0])
        self.assertEqual(posted[1], '{"id": 9, "body": "User says: yes"}\n')
        self.assertEqual(edited[1], '{"id": 9}\n')
        api = "https://api.github.com/repos/o/r/issues"
        self.assertEqual([(m, u, b) for m, u, _, b in self.requests],
                         [("POST", api + "/5/comments", '{"body": "User says: yes"}'),
                          ("PATCH", api + "/comments/9", '{"body": "User says: no"}'),
                          ("DELETE", api + "/comments/9", None)])
        self.assertTrue(all(auth.startswith("Bearer ghs_") for _, _, auth, _ in self.requests))
        self.assertFalse(os.path.exists(ga.cache_path("maya-relay")))  # a relay's token never lands in the state folder's cache

    def test_any_identity_can_use_api(self):
        code, out, _ = self.api("repos/o/r/pulls/5", identity="worker")
        self.assertEqual((code, out), (0, '{"id": 9}\n'))
        self.assertEqual(self.requests[0][:2], ("GET", "https://api.github.com/repos/o/r/pulls/5"))

    # @scenario github-app: api follows no redirect
    def test_api_follows_no_redirect(self):
        self.answers = [(302, "", {"Location": "https://codeload.example/o/r/tar.gz/main?token=SECRET1"})]
        code, out, err = self.api("repos/o/r/tarball/main")
        self.assertNotEqual(code, 0)
        self.assertIn("302", err)
        self.assertIn("redirect", err)
        # The redirect's location may hold a short-lived token, so no part of it is shown.
        self.assertNotIn("codeload", out + err)
        self.assertNotIn("SECRET1", out + err)
        self.assertEqual(len(self.requests), 1)

    def test_the_redirect_handler_sends_nothing_to_the_new_location(self):
        import http.server
        import threading
        seen = []

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.path)
                self.send_response(302)
                self.send_header("Location", "/elsewhere")
                self.end_headers()

            def log_message(self, *a):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        opener = REAL_BUILD_OPENER(ga.NoRedirect)
        with self.assertRaises(urllib.error.HTTPError) as caught:
            opener.open(f"http://127.0.0.1:{server.server_port}/start", timeout=5)
        self.assertEqual((caught.exception.code, seen), (302, ["/start"]))

    # @scenario github-app: api cannot mint a token
    def test_api_cannot_mint_a_token(self):
        self.answers = [(403, '{"message": "A JSON web token could not be decoded"}', {})]
        code, out, err = self.api("-X", "POST", "app/installations/7/access_tokens")
        self.assertNotEqual(code, 0)
        self.assertEqual(out, "")
        self.assertIn("403", err)
        self.assertIn("A JSON web token could not be decoded", err)
        self.assertTrue(self.requests[0][2].startswith("Bearer ghs_"))

    # @scenario github-app: gh api's method, field and input options are accepted
    def test_gh_apis_method_field_and_input_options_are_accepted(self):
        self.write("c.md", "{owner} said")
        self.write("c.json", '{"body": "from a file"}')
        self.write(":repo.md", "named like a placeholder")
        cases = [
            (["repos/o/r/issues/5/comments", "-X=POST", "-F", "body=@:repo.md"],
             ("POST", "/repos/o/r/issues/5/comments", '{"body": "named like a placeholder"}')),
            (["repos/o/r/labels", "-F", "n=99999999999999999999", "-F", "list[]=1", "-f", "list[]=x"],
             ("POST", "/repos/o/r/labels", '{"list": ["x", 1], "n": "99999999999999999999"}')),
            (["graphql", "-f", "query=query Q { viewer { login } }", "-f", "operationName=Q"],
             ("POST", "/graphql", '{"query": "query Q { viewer { login } }", "operationName": "Q"}')),
            (["repos/o/r/issues/5/comments", "--input", "c.json", "-f", "a=b"],
             ("POST", "/repos/o/r/issues/5/comments?a=b", '{"body": "from a file"}')),
            (["repos/o/r/issues/5/comments", "-XPOST", "-f", "body={owner}"],
             ("POST", "/repos/o/r/issues/5/comments", '{"body": "{owner}"}')),
            (["--method=PATCH", "repos/o/r/issues/comments/9", "-F", "body=@c.md"],
             ("PATCH", "/repos/o/r/issues/comments/9", '{"body": "{owner} said"}')),
            (["repos/o/r/issues/5/comments", "--raw-field=body=x", "--field", "n=5", "-Fdraft=true", "-F", "m=null"],
             ("POST", "/repos/o/r/issues/5/comments", '{"body": "x", "n": 5, "draft": true, "m": null}')),
            (["repos/o/r/issues/5/comments", "--input", "c.json"],
             ("POST", "/repos/o/r/issues/5/comments", '{"body": "from a file"}')),
            (["repos/o/r/issues/5/comments", "--input", "-"],
             ("POST", "/repos/o/r/issues/5/comments", "stdin text")),
            (["repos/o/r/issues", "-X", "GET", "-f", "state=open", "-F", "per_page=5"],
             ("GET", "/repos/o/r/issues?per_page=5&state=open", None)),
            (["repos/o/r/labels", "-f", "a[b]=c", "-f", "list[]=x", "-f", "list[]=y"],
             ("POST", "/repos/o/r/labels", '{"a": {"b": "c"}, "list": ["x", "y"]}')),
            (["graphql", "-f", "query=query { viewer { login } }", "-F", "n=1"],
             ("POST", "/graphql", '{"query": "query { viewer { login } }", "variables": {"n": 1}}')),
            (["-X", "DELETE", "--", "repos/o/r/issues/comments/9"],
             ("DELETE", "/repos/o/r/issues/comments/9", None)),
        ]
        for words, (method, path, body) in cases:
            with self.subTest(words=words):
                self.requests.clear()
                code, _, err = self.api(*words, stdin="stdin text")
                self.assertEqual(code, 0, err)
                self.assertEqual(self.requests[0][0], method)
                self.assertEqual(self.requests[0][1], "https://api.github.com" + path)
                sent = self.requests[0][3]
                if body is not None and body.startswith("{"):  # JSON's key order carries no meaning
                    sent, body = json.loads(sent), json.loads(body)
                self.assertEqual(sent, body)

    def test_api_reads_each_field_and_endpoint_as_gh_api_does(self):
        """Cases where gh's reading is easy to get wrong, each checked against gh 2.103.2."""
        self.write("crlf.txt", "a\r\nb\rc")
        cases = [
            (["--method=", "repos/o/r/issues/5/comments", "-f", "body=hi"],
             ("GET", "/repos/o/r/issues/5/comments", '{"body": "hi"}')),
            (["repos/o/r/labels", "-F", "a[]=1", "-F", "a[]"], ("POST", "/repos/o/r/labels", '{"a": []}')),
            (["repos/o/r/labels", "-F", "a[][b][]=1", "-F", "a[][b][]=2"],
             ("POST", "/repos/o/r/labels", '{"a": [{"b": [1, 2]}]}')),
            (["repos/o/r/labels", "-F", "a[][]=1"], ("POST", "/repos/o/r/labels", '{"a": [1]}')),
            (["-X", "GET", "search/issues", "-f", "a[b]=1", "-f", "c[][d]=2"], ("GET", "/search/issues?b=1&d=2", None)),
            (["-X", "GET", "graphql", "-f", "query=q"], ("GET", "/graphql?query=q", None)),
            (["/graphql", "-f", "query=q", "-F", "n=1"], ("POST", "/graphql", '{"query": "q", "n": 1}')),
            (["-X", "POST", "graphql"], ("POST", "/graphql", None)),
            (["repos/o/r/issues/5/comments", "-F", "body=@crlf.txt"],
             ("POST", "/repos/o/r/issues/5/comments", '{"body": "a\\r\\nb\\rc"}')),
            (["repos/o/r/issues/5/comments", "--input", "crlf.txt"],
             ("POST", "/repos/o/r/issues/5/comments", "a\r\nb\rc")),
            (["repos/o/r/issues/5/comments", "--input", ""], ("GET", "/repos/o/r/issues/5/comments", None)),
            (["search/issues?q=caf\u00e9"], ("GET", "/search/issues?q=caf%C3%A9", None)),
        ]
        for words, (method, path, body) in cases:
            with self.subTest(words=words):
                self.requests.clear()
                code, _, err = self.api(*words)
                self.assertEqual(code, 0, err)
                sent = self.requests[0][3]
                if body is not None and body.startswith("{"):
                    sent, body = json.loads(sent), json.loads(body)
                self.assertEqual((self.requests[0][0], self.requests[0][1], sent),
                                 (method, "https://api.github.com" + path, body))

    def test_bytes_that_are_no_utf8_are_sent_as_gh_sends_them(self):
        stdin = types.SimpleNamespace(buffer=io.BytesIO(b"caf\xe9 a\xe2\x82b"))
        args = types.SimpleNamespace(rest=["repos/o/r/issues/5/comments", "-F", "body=@-"])
        # Go's JSON gives each byte that is no UTF-8 its own U+FFFD.
        self.assertEqual(json.loads(ga.api_request(args, stdin)[2]), {"body": "caf\ufffd a\ufffd\ufffdb"})
        stdin.buffer.seek(0)
        args.rest = ["repos/o/r/issues/5/comments", "--input", "-"]
        self.assertEqual(ga.api_request(args, stdin)[2], b"caf\xe9 a\xe2\x82b")
        # Python hands such a byte in an argument over as a surrogate escape.
        arg = b"caf\xe9".decode("utf-8", "surrogateescape")
        with open(os.path.join(self.tmp.name, "w1252.txt"), "wb") as f:
            f.write(b"caf\xe9\x92s")
        for words, (url, body) in [
                (["repos/o/r/issues/5/comments", "-f", "body=" + arg],
                 ("https://api.github.com/repos/o/r/issues/5/comments", {"body": "caf\ufffd"})),
                (["search/issues", "-X", "GET", "-f", "q=" + arg], ("https://api.github.com/search/issues?q=caf%E9", None)),
                (["search/issues", "-X", "GET", "-F", "q=@w1252.txt"],
                 ("https://api.github.com/search/issues?q=caf%E9%92s", None)),
                (["repos/o/r/contents/" + arg], ("https://api.github.com/repos/o/r/contents/caf%E9", None))]:
            with self.subTest(words=words):
                args.rest = words
                _, sent_url, sent = ga.api_request(args, stdin)
                self.assertEqual((sent_url, json.loads(sent) if sent else None), (url, body))

    def test_the_endpoints_path_goes_out_as_gos_net_url_sends_it(self):
        args = types.SimpleNamespace(rest=[])
        for endpoint, url in [("repos/o/r/contents/my file.txt", "repos/o/r/contents/my%20file.txt"),
                              ("repos/o/r/contents/a%2Fb{x}", "repos/o/r/contents/a/b%7Bx%7D"),
                              ("repos/o/r/contents/a%2Fb", "repos/o/r/contents/a%2Fb"),
                              ("repos/o/r/issues#5?x=1", "repos/o/r/issues"),
                              ("repos/a/b#x?y=1 z", "repos/a/b")]:
            with self.subTest(endpoint=endpoint):
                args.rest = [endpoint]
                self.assertEqual(ga.api_request(args, None)[1], "https://api.github.com/" + url)

    # @scenario github-app: An option or endpoint api does not accept is refused
    def test_an_option_or_endpoint_api_does_not_accept_is_refused(self):
        for words, named in [
                (["-H", "Accept: text/plain", "repos/o/r/issues/5"], "-H"),
                (["--paginate", "repos/o/r/issues"], "--paginate"),
                (["http://localhost:8000/x"], "http://localhost:8000/x"),
                (["//evil.example/x"], "//evil.example/x"),
                (["repos/{owner}/{repo}/issues/5/comments", "-f", "body=x"], "{owner}"),
                (["repos/:owner/:repo/issues/5/comments", "-f", "body=x"], ":owner"),
                (["repos/o/r/issues/5/comments", "-F", "body={owner}"], "{owner}"),
                (["repos/o/r/issues/5/comments", "repos/o/r/issues/6/comments"], "one endpoint"),
                (["repos/o/r/issues/5/comments", "-f", "body"], "invalid key"),
                (["repos/o/r/issues/5/comments", "-f", "a[b]"], "requires a value"),
                (["repos/o/r/issues/5/comments", "-X=", "-f", "body=x"], "method '='"),
                (["repos/o/r/issues/5/comments", "-F", "body=ping :owner\u00e9"], ":owner"),
                (["search/issues?q=a b"], "space"),
                (["repos/o/r/issues/%zz"], "starts no escape"),
                (["-X", "DELETE", "repos/a/b?x=1#%zz"], "starts no escape")]:
            with self.subTest(words=words):
                code, out, err = self.api(*words)
                self.assertNotEqual(code, 0)
                self.assertIn(named, err)
                self.assertEqual((out, self.requests), ("", []))

    # @scenario github-app: An abbreviated option is refused
    def test_an_abbreviated_option_is_refused(self):
        code, out, err = self.refused("--iden=worker", "token")
        self.assertNotEqual(code, 0)
        self.assertIn("--iden", err)
        self.assertNotIn("ghs_", out)
        self.write("c.json", '{"body": "x"}')
        code, out, err = self.api("repos/o/r/issues/5/comments", "-X", "POST", "--inp", "c.json")
        self.assertNotEqual(code, 0)
        self.assertIn("--inp", err)
        self.assertEqual(self.requests, [])
        for words, named in ((["store-credentials", "--app-id", "1", "--key-file", "k", "--own", "o"], "--own"),
                             (["env", "--off", "3"], "--off")):
            with self.subTest(words=words):
                code, _, err = self.refused("--identity", "worker", *words)
                self.assertNotEqual(code, 0)
                self.assertIn("unrecognized arguments: " + named, err)

    def refused(self, *argv):
        """main's exit status, stdout and stderr, where argparse may exit on its own."""
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            try:
                code = ga.main(list(argv))
            except SystemExit as e:
                code = e.code
        return code, out.getvalue(), err.getvalue()


class KeychainFixture(RelayFixture):
    def keychain(self, tool):
        # FakeGitHub dates a token's expiry from its own clock, the fixed NOW;
        # current_token, given no `now`, checks it against time.time().
        self.github.now = time.time()
        fake = FakeKeychain(tool)
        for target, value in ((ga, "keychain_tool"), (ga.subprocess, "run")):
            patcher = mock.patch.object(target, value, (lambda: tool) if value == "keychain_tool" else fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        return fake

    def api_token(self, identity="maya-relay"):
        """The token a relay command gets, read through the keychain cache. check would
        not do: it always mints, so it never reads the cache."""
        err = io.StringIO()
        with redirect_stderr(err):
            token, _ = ga.current_token(identity, ga.load_config(identity), opener=self.opener, signer=fake_signer,
                                        relay=True)
        return token, err.getvalue()

    def no_state_token(self, identity="maya-relay"):
        self.assertFalse(os.path.exists(ga.cache_path(identity)))


class Keychain(KeychainFixture):
    # @scenario github-app: A relay identity's token is cached in the keychain
    def test_a_relay_identitys_token_is_cached_in_the_keychain(self):
        for tool in ("security", "secret-tool"):
            with self.subTest(tool=tool):
                self.setUp()
                fake = self.keychain(tool)
                first, err = self.api_token()
                second, _ = self.api_token()
                self.assertEqual((first, second, self.github.minted, err), ("ghs_1", "ghs_1", 1, ""))
                cached = json.loads(fake.entries[("github-app", "maya-relay:token")])
                self.assertEqual(cached["token"], "ghs_1")
                self.no_state_token()
                # A token past half its life is replaced.
                cached["renewAt"] = 0
                fake.entries[("github-app", "maya-relay:token")] = json.dumps(cached)
                self.assertEqual(self.api_token()[0], "ghs_2")

    def test_a_store_that_security_i_reports_as_done_is_read_back(self):
        # security -i exits 0 even when the command it reads fails.
        fake = self.keychain("security")
        fake.interactive_fails = True
        token, err = self.api_token()
        self.assertEqual(token, "ghs_1")
        self.assertIn("did not read back", err)
        self.assertEqual(fake.entries, {})

    # @scenario github-app: A relay identity's token is on no command line
    def test_a_relay_identitys_token_is_on_no_command_line(self):
        for tool in ("security", "secret-tool"):
            with self.subTest(tool=tool):
                self.setUp()
                fake = self.keychain(tool)
                self.api_token()
                self.api_token()
                self.assertTrue(fake.calls)
                for cmd, _, timeout in fake.calls:
                    self.assertFalse(any("ghs_" in word or "ghs_".encode().hex() in word for word in cmd), cmd)
                    self.assertEqual(timeout, 10)

    # @scenario github-app: A token cached before the identity became a relay identity is deleted
    # Any command run for the relay identity deletes it; this test runs unwire.
    def test_a_state_token_from_before_is_deleted(self):
        self.inquisitor({})
        self.assertEqual(self.main("--identity", "worker", "token")[0], 0)
        self.assertTrue(os.path.exists(ga.cache_path("worker")))
        self.inquisitor({"answer_service": {"github": {"relay": "worker"}}})
        self.main("--identity", "worker", "unwire", "--project", self.tmp.name)
        self.no_state_token("worker")

    # @scenario github-app: forget deletes any identity's cached token
    def test_forget_deletes_any_identitys_cached_token(self):
        for tool in ("security", "secret-tool"):
            with self.subTest(tool=tool):
                self.setUp()
                fake = self.keychain(tool)
                self.api_token()
                code, out, _ = self.main("--identity", "maya-relay", "forget")
                self.assertEqual(code, 0, out)
                self.assertNotIn(("github-app", "maya-relay:token"), fake.entries)
                self.assertNotIn("warnings", json.loads(out))
                # forget also deletes a token cached while the identity was a relay
                # identity, after inquisitor.json stops naming the identity.
                fake.entries[("github-app", "maya-relay:token")] = '{"token": "ghs_old"}'
                self.inquisitor({})
                code, out, _ = self.main("--identity", "maya-relay", "forget")
                self.assertEqual(code, 0, out)
                self.assertNotIn(("github-app", "maya-relay:token"), fake.entries)

    # @scenario github-app: forget deletes a token whatever letter case its identity is given in
    def test_forget_ignores_letter_case(self):
        for tool in ("security", "secret-tool"):
            for used, forgotten in (("Maya-Relay", "maya-relay"), ("maya-relay", "Maya-Relay")):
                with self.subTest(tool=tool, used=used):
                    self.setUp()
                    self.store_identity("Maya-Relay", "123")
                    fake = self.keychain(tool)
                    self.api_token(used)
                    self.assertEqual(list(fake.entries), [("github-app", "maya-relay:token")])
                    code, out, _ = self.main("--identity", forgotten, "forget")
                    self.assertEqual((code, fake.entries), (0, {}), out)

    # @scenario github-app: forget deletes a token whatever letter case its identity is given in
    def test_forget_deletes_a_token_saved_with_capitals(self):
        for tool in ("security", "secret-tool"):
            with self.subTest(tool=tool):
                self.setUp()
                fake = self.keychain(tool)
                self.inquisitor({"answer_service": {"github": {"relay": "Maya-Relay"}}})
                fake.entries[("github-app", "Maya-Relay:token")] = '{"token": "ghs_old"}'
                fake.entries[("github-app", "MAYA-relay:token")] = '{"token": "ghs_older"}'
                os.environ["GITHUB_APP_IDENTITY"] = "maya-RELAY"
                fake.entries[("github-app", "maya-RELAY:token")] = '{"token": "ghs_env"}'
                fake.entries[("github-app", "Other:token")] = '{"token": "ghs_other"}'
                code, out, _ = self.main("--identity", "MAYA-relay", "forget")
                self.assertEqual(code, 0, out)
                self.assertEqual(list(fake.entries), [("github-app", "Other:token")])
                self.assertNotIn("warnings", json.loads(out))

    # @scenario github-app: forget deletes a token whatever letter case its identity is given in
    def test_forget_finds_the_spelling_of_a_config_file(self):
        self.inquisitor({})
        for name in ("Worker-Two", "Other"):
            self.store_identity(name, "456")
        fake = self.keychain("security")
        for account in ("Worker-Two:token", "Other:token"):
            fake.entries[("github-app", account)] = '{"token": "ghs_old"}'
        self.assertEqual(self.main("--identity", "worker-two", "forget")[0], 0)
        self.assertEqual(list(fake.entries), [("github-app", "Other:token")])

    def test_forget_works_with_no_config_folder(self):
        self.keychain("security")
        with mock.patch.object(ga.os, "listdir", side_effect=FileNotFoundError):
            code, out, _ = self.main("--identity", "maya-relay", "forget")
        self.assertEqual(code, 0, out)

    def test_forget_passes_the_keychain_only_valid_names(self):
        fake = self.keychain("security")
        kelvin = "\u212a"  # lower-cases to "k"
        with mock.patch.object(ga.os, "listdir", return_value=[kelvin + "-bot.json"]):
            self.assertEqual(self.main("--identity", "k-bot", "forget")[0], 0)
        self.assertFalse(any(kelvin in word for cmd, _, _ in fake.calls for word in cmd))

    def test_forget_tries_every_account_after_one_fails(self):
        deleted = []

        def delete(_, account):
            deleted.append(account)
            if account == "maya-relay:token":
                raise ga.KeychainFailed("'security' failed")

        self.keychain("security")
        with mock.patch.object(ga, "keychain_delete", delete):
            code, out, _ = self.main("--identity", "Maya-Relay", "forget")
        self.assertEqual((code, deleted), (0, ["maya-relay:token", "Maya-Relay:token"]), out)
        self.assertEqual(len(json.loads(out)["warnings"]), 1)

    def test_forget_with_no_cached_token_warns_of_nothing(self):
        for tool in ("security", "secret-tool"):
            with self.subTest(tool=tool):
                self.setUp()
                self.keychain(tool)
                code, out, _ = self.main("--identity", "maya-relay", "forget")
                self.assertEqual(code, 0, out)
                self.assertNotIn("warnings", json.loads(out))

    # @scenario github-app: A host with no keychain tool mints a relay identity's token for each command
    def test_a_host_with_no_keychain_tool_mints_for_each_command(self):
        first, err = self.api_token()
        second, _ = self.api_token()
        self.assertEqual((first, second, err), ("ghs_1", "ghs_2", ""))
        self.no_state_token()

    # @scenario github-app: A failing secret-tool falls back to minting a token for each command
    def test_a_failing_secret_tool_falls_back(self):
        fake = self.keychain("secret-tool")
        fake.fail = True
        first, err1 = self.api_token()
        second, err2 = self.api_token()
        self.assertEqual((first, second), ("ghs_1", "ghs_2"))
        for err in (err1, err2):
            self.assertIn("warning: 'secret-tool' failed", err)
        self.no_state_token()
        # A failed read stores nothing.
        self.assertFalse([c for c in fake.calls if c[0][1] == "store"])

    # @scenario github-app: A keychain tool waiting on a locked keychain falls back after 10 seconds
    def test_a_keychain_tool_waiting_on_a_locked_keychain_falls_back(self):
        fake = self.keychain("security")
        fake.hang = "find-generic-password"
        token, err = self.api_token()
        self.assertEqual(token, "ghs_1")
        self.assertIn("'security' was still running after 10 seconds", err)
        self.assertEqual(fake.calls[0][2], 10)
        fake.hang = "add-generic-password"
        token, err = self.api_token()
        self.assertEqual(token, "ghs_2")
        self.assertIn("'security' was still running after 10 seconds", err)
        self.assertEqual(fake.entries, {})
        self.no_state_token()

    def test_the_time_limit_kills_a_real_hanging_tool(self):
        hang = os.path.join(self.tmp.name, "security")
        with open(hang, "w") as f:
            f.write("#!/bin/sh\nsleep 30\n")
        os.chmod(hang, 0o755)
        with mock.patch.object(ga, "KEYCHAIN_LIMIT", 0.5):
            start = time.time()
            with self.assertRaisesRegex(ga.KeychainFailed, "still running after"):
                ga.run_keychain([hang, "find-generic-password"])
        self.assertLess(time.time() - start, 5)

    # @scenario github-app: A missing cached token is no failure
    def test_a_missing_cached_token_is_no_failure(self):
        for tool in ("security", "secret-tool"):
            with self.subTest(tool=tool):
                self.setUp()
                fake = self.keychain(tool)
                token, err = self.api_token()
                self.assertEqual((token, err), ("ghs_1", ""))
                self.assertIn(("github-app", "maya-relay:token"), fake.entries)
        # secret-tool exiting 1 with an error message is a failure.
        self.setUp()
        fake = self.keychain("secret-tool")
        real = fake.__call__

        def erring(cmd, **kw):
            if cmd[1] == "lookup":
                return types.SimpleNamespace(returncode=1, stdout="", stderr="secret-tool: Cannot create an item")
            return real(cmd, **kw)

        with mock.patch.object(ga.subprocess, "run", erring):
            token, err = self.api_token()
        self.assertEqual(token, "ghs_1")
        self.assertIn("warning: 'secret-tool' failed", err)
        self.assertEqual(fake.entries, {})

    def test_check_for_a_relay_identity_caches_its_token_in_the_keychain(self):
        fake = self.keychain("security")
        code, out, _ = self.main("--identity", "maya-relay", "check")
        self.assertEqual(code, 0, out)
        self.assertNotIn("ghs_", out)
        self.assertIn(("github-app", "maya-relay:token"), fake.entries)
        self.no_state_token()


class KeychainGaps(KeychainFixture):
    """Behaviour that mutation testing found no test checked."""

    def test_the_suite_never_reaches_the_hosts_keychain_tools(self):
        self.assertIsNone(ga.keychain_tool())
        for tool in ("security", "secret-tool"):
            self.assertEqual(shutil.which(tool), os.path.join(NO_KEYCHAIN, tool))

    def test_keychain_tool_prefers_security_then_secret_tool_then_none(self):
        with mock.patch.object(ga.shutil, "which", lambda t: "/usr/bin/" + t):
            self.assertEqual(REAL_KEYCHAIN_TOOL(), "security")
        with mock.patch.object(ga.shutil, "which", lambda t: "/usr/bin/" + t if t == "secret-tool" else None):
            self.assertEqual(REAL_KEYCHAIN_TOOL(), "secret-tool")
        with mock.patch.object(ga.shutil, "which", lambda t: None):
            self.assertIsNone(REAL_KEYCHAIN_TOOL())

    def test_forget_warns_when_the_keychain_cannot_delete(self):
        # Only exit 1 with nothing on standard error means nothing matched.
        for failure in ((1, "secret-tool: Cannot remove the item: the collection is locked"), (2, "")):
            with self.subTest(failure=failure):
                self.setUp()
                fake = self.keychain("secret-tool")
                self.api_token()
                fake.fail_clear = failure
                code, out, _ = self.main("--identity", "maya-relay", "forget")
                self.assertEqual(code, 0)
                self.assertIn("could not delete the token cached in the keychain",
                              " ".join(json.loads(out)["warnings"]))

    # @scenario github-app: A token cached before the identity's credentials changed is not used
    def test_a_cached_token_is_used_only_with_the_same_credentials(self):
        self.keychain("security")
        self.assertEqual(self.api_token()[0], "ghs_1")
        with mock.patch.object(ga, "app_credentials", lambda *a: ("999", b"KEY")):
            self.assertEqual(self.api_token()[0], "ghs_2")
        with mock.patch.object(ga, "app_credentials", lambda *a: ("999", b"OTHER")):
            self.assertEqual(self.api_token()[0], "ghs_3")
            self.assertEqual(self.api_token()[0], "ghs_3")
            ga.write_config("maya-relay", {"appId": "999", "installationId": "7"})
            self.assertEqual(self.api_token()[0], "ghs_4")
            ga.write_config("maya-relay", {"appId": "999", "owner": "acme"})
            self.assertEqual(self.api_token()[0], "ghs_5")

    def test_a_cached_installation_is_reused_only_with_the_same_credentials(self):
        self.keychain("security")
        self.api_token()
        lookups = lambda: len([c for c in self.github.calls if c[1].startswith("/app/installations?")])  # noqa: E731
        self.assertEqual(lookups(), 1)
        ga.current_token("maya-relay", ga.load_config("maya-relay"), signer=fake_signer, relay=True, fresh=True)
        self.assertEqual(lookups(), 1)
        ga.write_config("maya-relay", {"appId": "123", "owner": "ACME-other"})
        self.github.installations.append({"id": 8, "account": {"login": "acme-other"}})
        _, cached = ga.current_token("maya-relay", ga.load_config("maya-relay"), signer=fake_signer, relay=True)
        self.assertEqual((lookups(), cached["installationId"]), (2, "8"))

    def test_a_mint_refused_for_a_remembered_installation_is_not_retried(self):
        self.keychain("security")
        self.api_token()
        real = self.opener

        def refusing(req, timeout=None):
            if req.full_url.endswith("/access_tokens"):
                self.posts += 1
                raise urllib.error.HTTPError(req.full_url, 403, "Forbidden", {}, io.BytesIO(b'{"message": "no"}'))
            return real(req, timeout)

        self.posts = 0
        with mock.patch.object(ga, "api", lambda m, p, t, body=None, opener=None:
                               REAL_API(m, p, t, body, opener=refusing)):
            with self.assertRaisesRegex(ga.Failure, "403"):
                ga.current_token("maya-relay", ga.load_config("maya-relay"), signer=fake_signer, relay=True, fresh=True)
        lookups = [c for c in self.github.calls if c[1].startswith("/app/installations?")]
        self.assertEqual((self.posts, len(lookups)), (1, 1))

    def test_a_half_written_state_token_is_deleted_too(self):
        path = ga.cache_path("maya-relay")
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w") as f:
            f.write('{"token": "ghs_old"}')
        self.main("--identity", "maya-relay", "unwire", "--project", self.tmp.name)
        self.assertFalse(os.path.exists(path + ".tmp"))

    def test_a_keychain_entry_that_is_no_json_object_is_replaced(self):
        for raw in ("[]", "5", "null", "{trunc"):
            with self.subTest(raw=raw):
                self.setUp()
                fake = self.keychain("security")
                fake.entries[("github-app", "maya-relay:token")] = raw
                token, err = self.api_token()
                self.assertEqual((token, err), ("ghs_1", ""))
                self.assertEqual(json.loads(fake.entries[("github-app", "maya-relay:token")])["token"], "ghs_1")

    def test_check_mints_fresh_for_a_relay_identity_with_a_usable_cached_token(self):
        fake = self.keychain("security")
        self.api_token()
        code, _, _ = self.main("--identity", "maya-relay", "check")
        self.assertEqual((code, self.github.minted), (0, 2))
        self.assertEqual(json.loads(fake.entries[("github-app", "maya-relay:token")])["token"], "ghs_2")


class Main(Env):
    def test_output_is_one_ascii_json_object(self):
        out = io.StringIO()
        with redirect_stdout(out):
            code = ga.main(["--identity", "nobody", "check"])
        self.assertEqual(code, 1)
        self.assertTrue(out.getvalue().isascii())
        self.assertFalse(json.loads(out.getvalue())["ok"])

    def test_token_errors_go_to_stderr(self):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = ga.main(["--identity", "nobody", "token"])
        self.assertEqual((code, out.getvalue()), (1, ""))
        self.assertIn("github_app:", err.getvalue())

    def test_a_bad_identity_name_is_refused(self):
        with self.assertRaises(ga.Failure):
            ga.resolve_identity("../x")


if __name__ == "__main__":
    unittest.main()
