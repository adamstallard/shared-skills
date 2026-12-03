#!/usr/bin/env python3
"""Let an agent act on GitHub as its own GitHub App, with tokens that never need renewing by hand.

The long-lived credential is the App's private key. Installation tokens, which
last an hour, are minted from it on demand, cached per identity, and replaced
halfway through their life. Standard library only, plus the `openssl` command
for the RS256 signature.
"""

import argparse
import base64
import codecs
import contextlib
import datetime
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import string
import subprocess
import sys
import tempfile
import time
import typing
import unicodedata
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "lib" / "config-home"))
import config_home  # noqa: E402

try:
    import fcntl
except ImportError:  # not on Windows, which this skill does not support
    fcntl = None

API = "https://api.github.com"
API_VERSION = "2022-11-28"
IDENTITY_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
HELPER_KEY = "credential.https://github.com.helper"
WIRED_KEY = "GITHUB_APP_WIRED"  # wire's record, in the env it wrote
# What an App needs to push branches and open pull requests.
NEEDED = {"contents": "write", "pull_requests": "write"}


class Failure(Exception):
    """An error to report to the caller. `status` is GitHub's HTTP status, when there was one."""

    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


# --- identity, config and credentials -------------------------------------------


def resolve_identity(arg, env=None):
    """--identity, else GITHUB_APP_ACT_AS (set by run, wire and env), else GITHUB_APP_IDENTITY, else default."""
    env = os.environ if env is None else env
    identity = arg or env.get("GITHUB_APP_ACT_AS") or env.get("GITHUB_APP_IDENTITY") or "default"
    if not IDENTITY_RE.fullmatch(identity):
        raise Failure(f"identity {identity!r} may use only letters, digits, '_', '.' and '-'")
    return identity


def xdg_dir(kind, env=None):
    env = os.environ if env is None else env
    if kind == "config":
        return os.path.join(config_home.config_home(env), "github-app")
    base = env.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    return os.path.join(base, "github-app")


def config_path(identity, env=None):
    return os.path.join(xdg_dir("config", env), identity + ".json")


def load_config(identity, env=None):
    path = config_path(identity, env)
    try:
        with open(path, encoding="utf-8") as f:
            config = json.load(f)
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        raise Failure(f"cannot read {path}: {e}")
    if not isinstance(config, dict):
        raise Failure(f"{path} must hold a JSON object")
    return config


def default_key_path(identity, env=None):
    return os.path.join(xdg_dir("config", env), identity + ".pem")


def key_path(identity, config, env=None):
    """Where this identity's private key file is: the config's `keyFile`, else the default path."""
    configured = config.get("keyFile")
    if configured:
        return os.path.expanduser(str(configured))
    return default_key_path(identity, env)


def env_identity(env):
    """The one identity that the GITHUB_APP_* credentials in the environment belong to.

    Only GITHUB_APP_IDENTITY says this, never GITHUB_APP_ACT_AS: a child that
    run or wire points at another identity must not borrow these credentials.
    """
    return env.get("GITHUB_APP_IDENTITY") or "default"


def env_for(identity, env):
    """The environment's GITHUB_APP_* settings if they belong to `identity`, else none of them."""
    return env if same_identity(identity, env_identity(env)) else {}


def env_credentials_set(env):
    return [k for k in ("GITHUB_APP_ID", "GITHUB_APP_PRIVATE_KEY", "GITHUB_APP_PRIVATE_KEY_FILE")
            if env.get(k, "").strip()]


def app_credentials(identity, config, env=None):
    """(app ID, private key bytes): the environment first, for its own identity only, then the config and key file."""
    env = os.environ if env is None else env
    present = env_credentials_set(env)
    if present and same_identity(identity, env_identity(env)):
        app_id = env.get("GITHUB_APP_ID", "").strip()
        key = env.get("GITHUB_APP_PRIVATE_KEY", "")
        key_file = env.get("GITHUB_APP_PRIVATE_KEY_FILE", "").strip()
        if not app_id or not (key.strip() or key_file):
            raise Failure("set GITHUB_APP_ID and one of GITHUB_APP_PRIVATE_KEY or GITHUB_APP_PRIVATE_KEY_FILE, "
                          "or none of them")
        if key.strip() and key_file:
            raise Failure("set GITHUB_APP_PRIVATE_KEY or GITHUB_APP_PRIVATE_KEY_FILE, not both")
        if "\n" not in key.strip():
            # An environment file can't hold a line break, so a key there is
            # usually written with "\n" escapes; turn them back into newlines.
            key = key.replace("\\n", "\n")
        return app_id, key.encode() if key.strip() else read_key(key_file)
    app_id = str(config.get("appId") or "").strip()
    path = key_path(identity, config, env)
    if app_id and os.path.exists(path):
        return app_id, read_key(path)
    if present:
        raise Failure(
            f"no App credentials for identity {identity!r}: GITHUB_APP_* is set in the environment, but it "
            f"belongs to identity {env_identity(env)!r} (GITHUB_APP_IDENTITY) and is never lent to another; "
            f"run 'github_app.py --identity {identity} store-credentials', or give {identity!r} its own "
            "environment with its own GITHUB_APP_IDENTITY, GITHUB_APP_ID and key")
    missing = "an appId in " + config_path(identity, env) if not app_id else "the key file " + path
    raise Failure(f"no App credentials for identity {identity!r}: {missing} is missing; "
                  f"run 'github_app.py --identity {identity} store-credentials', or set GITHUB_APP_ID and "
                  "GITHUB_APP_PRIVATE_KEY_FILE")


def read_key(path):
    try:
        with open(path, "rb") as f:
            return f.read()
    except OSError as e:
        raise Failure(f"cannot read the private key {path}: {e.strerror}")


# --- signing and HTTP ------------------------------------------------------------


def b64url(data):
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def sign(key, data, run=subprocess.run, which=shutil.which):
    """An RS256 signature of `data`, made by `openssl` from the key's bytes.

    The key goes to openssl as a file in a private temporary folder, never as an
    argument, and the folder is removed straight after.
    """
    if not which("openssl"):
        raise Failure("'openssl' is not on PATH; it signs the App's tokens")
    folder = tempfile.mkdtemp(prefix="github-app-")
    try:
        path = os.path.join(folder, "key.pem")
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(key)
        result = run(["openssl", "dgst", "-sha256", "-sign", path], input=data, capture_output=True)
    finally:
        shutil.rmtree(folder, ignore_errors=True)
    if result.returncode != 0 or not result.stdout:
        detail = result.stderr.decode(errors="replace").strip().splitlines()
        raise Failure("openssl could not sign with the App's private key"
                      + (f": {detail[-1]}" if detail else "") + "; is it the .pem file GitHub generated?")
    return result.stdout


def app_jwt(app_id, key, now, signer=sign):
    """A JSON Web Token proving to GitHub that we hold the App's key. GitHub allows 10 minutes; this asks for 9."""
    header = b64url(json.dumps({"alg": "RS256", "typ": "JWT"}, separators=(",", ":")).encode())
    # Issued a minute early, so a slightly fast clock here isn't refused as "issued in the future".
    claims = b64url(json.dumps({"iat": int(now) - 60, "exp": int(now) + 540, "iss": str(app_id)},
                               separators=(",", ":")).encode())
    signing_input = f"{header}.{claims}".encode()
    return f"{header}.{claims}.{b64url(signer(key, signing_input))}"


def api(method, path, token, body=None, opener=urllib.request.urlopen):
    url = path if path.startswith("https://") else API + path
    data = None if body is None else json.dumps(body).encode()
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": API_VERSION,
               "Authorization": "Bearer " + token, "User-Agent": "github-app-skill"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with opener(req, timeout=30) as resp:
            raw = resp.read()
            return json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        try:
            message = json.loads(e.read() or b"{}").get("message") or e.reason
        except (ValueError, OSError):
            message = e.reason
        raise Failure(f"GitHub answered {e.code} to {method} {path}: {message}", status=e.code)
    except (urllib.error.URLError, OSError) as e:
        raise Failure(f"cannot reach GitHub: {getattr(e, 'reason', e)}")
    except ValueError:
        raise Failure("GitHub sent a response that is not JSON")


def parse_time(stamp):
    """Seconds since the epoch for GitHub's `2024-01-01T00:00:00Z` timestamps."""
    try:
        moment = datetime.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    except (TypeError, ValueError):
        raise Failure(f"GitHub sent an expiry time this script cannot read: {stamp!r}")
    return moment.replace(tzinfo=datetime.timezone.utc).timestamp()


def find_installation(jwt, config, env, opener=urllib.request.urlopen):
    """The installation to mint for: the configured ID, else the one on the configured owner, else the only one."""
    configured = str(config.get("installationId") or env.get("GITHUB_APP_INSTALLATION_ID", "")).strip()
    if configured:
        return configured
    owner = str(config.get("owner") or env.get("GITHUB_APP_OWNER", "")).strip()
    installations, page = [], 1
    while True:
        batch = api("GET", f"/app/installations?per_page=100&page={page}", jwt, opener=opener)
        if not isinstance(batch, list):
            raise Failure("GitHub's list of the App's installations was not a list")
        installations += batch
        if len(batch) < 100:
            break
        page += 1
    logins = [str((i.get("account") or {}).get("login", "")) for i in installations]
    if owner:
        for inst, login in zip(installations, logins):
            if login.lower() == owner.lower():
                return str(inst["id"])
        raise Failure(f"the App is not installed on {owner!r}; it is installed on: {', '.join(logins) or 'nothing'}. "
                      "Install it on that account, or fix 'owner' in the config")
    if len(installations) == 1:
        return str(installations[0]["id"])
    if not installations:
        raise Failure("the App is not installed anywhere yet; install it on the account that owns the repositories")
    raise Failure(f"the App is installed on several accounts ({', '.join(logins)}); "
                  "set 'owner' in the config to the one to act on")


# --- relay identities --------------------------------------------------------------
#
# The inquisitor skill's answer service posts each answer a person gives to an
# agent's question as its GitHub relay identity. Every installation of one App
# posts as the same bot, so any identity holding the relay's App could pass as
# the relay; each one is a relay identity (github-app spec). No command hands a
# relay identity's token to a program: a relay identity acts only through `api`.


class Relay(typing.NamedTuple):
    """Whether an identity is a relay identity: `reason` is one of REASONS, or
    None for no relay identity; `why` says in a sentence why it is one, for refusals; and
    `warning` is a fault the person must fix, for check's warnings, or ""."""

    is_relay: bool
    reason: typing.Optional[str] = None
    why: str = ""
    warning: str = ""


NOT_RELAY = Relay(False)
# check's relay.reason values: check reports the first in this order that applies.
# relay_status tests untrusted-setting and invalid-name before named, since
# while either applies inquisitor.json names no identity.
REASONS = ("named", "untrusted-setting", "invalid-name", "relay-app-id-unreadable", "same-app-id", "client-id",
           "lookup-failed")
CLIENT_IDS_KEY = "clientIdAppIds"  # in <identity>.json: each client ID's App ID, from GET /app


def inquisitor_config_path():
    # The shared helper puts inquisitor.json under the folder that holds
    # github-app's own config folder. So changing HOME or XDG_CONFIG_HOME moves
    # inquisitor.json, which names the relay, together with the relay
    # identity's <identity>.json. Were inquisitor.json looked for where it is
    # not while <identity>.json stayed readable, the relay would count as an
    # ordinary identity, and token would print its token to any caller
    # (github-app spec: *github-app finds inquisitor.json by the rule that
    # finds its own config*).
    return str(config_home.inquisitor_config_path())


def json_type(value):
    """The JSON name of a parsed value's type, for messages."""
    for kind, name in ((bool, "a boolean"), (int, "a number"), (float, "a number"), (str, "a string"),
                       (list, "an array"), (dict, "an object")):
        if isinstance(value, kind):
            return name
    return "null"


EVERYONE = "; until it is fixed, every identity counts as a relay identity"


def configured_relay(path=None):
    """A pair: the GitHub relay that inquisitor.json names, valid name or not,
    or None; and what is wrong with the file and how to fix it, or None."""
    path = path or inquisitor_config_path()
    try:
        with open(path, encoding="utf-8") as f:
            node = json.load(f)
    except (FileNotFoundError, NotADirectoryError):
        return None, None
    except (OSError, ValueError) as e:
        return None, f"{path} cannot be read as JSON ({e}); fix the file or remove it{EVERYONE}"
    where = "the top level"
    for name in ("answer_service", "github", "relay"):
        if not isinstance(node, dict):
            return None, (f"{where} of {path} must be a JSON object, not {json_type(node)}; make it an object, "
                          f"or remove it{EVERYONE}")
        if name not in node:
            return None, None
        node = node[name]
        where = name if where == "the top level" else f"{where}.{name}"
    if not isinstance(node, str):
        return None, (f"{where} in {path} must be a string naming the relay identity, not {json_type(node)}; "
                      f"set it to that name, or remove it{EVERYONE}")
    return node, None


def own_app_id(identity, config, env):
    """The App ID this identity's credentials hold: GITHUB_APP_ID when the
    environment's credentials belong to this identity (GITHUB_APP_IDENTITY),
    else its config's appId; "" when it has none. It may be a client ID."""
    if env_credentials_set(env) and same_identity(identity, env_identity(env)):
        return env.get("GITHUB_APP_ID", "").strip()
    return str(config.get("appId") or "").strip()


def write_config(identity, config, env=None):
    """Replace <identity>.json atomically with `config`."""
    path = config_path(identity, env)
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2)
        f.write("\n")
    os.replace(tmp, path)


def client_id_app_id(identity, client_id, config, env, opener, signer):
    """The numeric App ID behind a client ID: the one stored by an earlier lookup,
    else GitHub's answer to `GET /app`, stored when the config can be written,
    since a client ID's App never changes. Raises Failure when the request
    fails or its answer holds no App ID."""
    stored = config.get(CLIENT_IDS_KEY)
    if isinstance(stored, dict) and str(stored.get(client_id) or "").isdigit():
        return str(stored[client_id])
    _, key = app_credentials(identity, config, env)
    app = api("GET", "/app", app_jwt(client_id, key, time.time(), signer), opener=opener)
    app_id = str(app.get("id") or "") if isinstance(app, dict) else ""
    if not app_id.isdigit():
        raise Failure("GitHub's answer to GET /app held no App ID")
    try:
        # Read the file again rather than write the caller's copy, which another
        # process may have changed since: only this key changes, and an appId
        # the file holds stays as it is.
        current = load_config(identity, env)
        known = current.get(CLIENT_IDS_KEY)
        known = dict(known) if isinstance(known, dict) else {}
        known[client_id] = app_id
        write_config(identity, dict(current, **{CLIENT_IDS_KEY: known}), env)
    except (Failure, OSError):
        pass  # stored nowhere: the next command asks again
    return app_id


def same_identity(a, b):
    """Whether two identity names name one identity, ignoring case, wherever
    github-app matches names: the relay, sharers, and the identity the
    environment's credentials belong to (GITHUB_APP_IDENTITY). On a
    case-insensitive file system, such as macOS's default, two names that
    differ only in case open the same config file, github-app/<identity>.json.
    Ignoring case on every file system gives a set of names the same relay
    and sharers whatever the file system. The accepted cost: on a
    case-sensitive one, a Maya-Relay.json beside the relay's maya-relay.json
    counts as the relay, so it is refused and never listed as a sharer."""
    return a.lower() == b.lower()


def relay_status(identity, config, env=None, opener=urllib.request.urlopen, signer=sign):
    """Whether `identity` is a relay identity, and why (github-app spec)."""
    env = os.environ if env is None else env
    path = inquisitor_config_path()
    relay, problem = configured_relay(path)
    if problem:
        return Relay(True, "untrusted-setting", f"github-app cannot trust the relay setting: {problem}", problem)
    if relay is None:
        return NOT_RELAY
    if not IDENTITY_RE.fullmatch(relay):
        problem = (f"answer_service.github.relay in {path} is {relay!r}, an invalid relay name: the relay must be "
                   f"an identity name, of letters, digits, '_', '.' and '-' only; set it to one{EVERYONE}")
        return Relay(True, "invalid-name", problem, problem)
    try:
        relay_app_id = str(load_config(relay, env).get("appId") or "").strip()
        detail = "no appId is stored for it" if not relay_app_id else f"its stored appId {relay_app_id!r} is no App ID"
    except Failure as e:
        relay_app_id, detail = "", str(e)
    problem = "" if relay_app_id.isdigit() else (
        f"cannot read the App ID of the GitHub relay {relay!r} ({detail}); run 'github_app.py --identity {relay} "
        f"store-credentials'{EVERYONE}")
    if same_identity(identity, relay):
        # The reason is named, as the spec orders it, but the warning still says
        # the App ID is unreadable: the relay's own check is where the person
        # learns why every other identity is refused.
        return Relay(True, "named", f"{path} names it as the answer service's GitHub relay", problem)
    if problem:
        return Relay(True, "relay-app-id-unreadable", problem, problem)
    own = own_app_id(identity, config, env)
    if not own:
        return NOT_RELAY
    if own.isdigit():
        if own == relay_app_id:
            return Relay(True, "same-app-id", f"it holds the App ID {own} of the GitHub relay {relay!r}")
        return NOT_RELAY
    try:
        behind = client_id_app_id(identity, own, config, env, opener, signer)
    except Failure as e:
        problem = (f"could not learn which App {identity!r}'s client ID {own} belongs to ({e}), so it counts as a "
                   "relay identity until GET /app answers")
        return Relay(True, "lookup-failed", problem, problem)
    if behind == relay_app_id:
        return Relay(True, "client-id", f"its client ID {own} belongs to the App {behind} of the GitHub relay {relay!r}")
    return NOT_RELAY


def sharer_warnings(identity, env=None):
    """check's and store-credentials' sharer warnings (github-app spec: *A sharer
    is an identity that uses the relay's App ID*). An identity's App ID is
    what own_app_id returns; for a client ID, this function reads the App ID
    an earlier GET /app lookup stored for it, and makes no request itself.
    relay_status asks GitHub instead and judges a failed lookup a relay
    identity, so an identity judged a relay identity through a client ID
    never stored may get no sharer warning here. When the environment holds
    credentials, the identity GITHUB_APP_IDENTITY names is judged too; a
    missing config file loads as empty. There is one warning per sharer when
    `identity` is the relay or a sharer. There are none for any other
    identity, nor while the relay setting is missing, malformed or an
    invalid name, or the relay's config cannot be read or holds no numeric
    appId. Any other name that is not a valid identity, or whose config
    cannot be read, is skipped."""
    env = os.environ if env is None else env
    relay, problem = configured_relay()
    if problem or relay is None or not IDENTITY_RE.fullmatch(relay):
        return []
    try:
        relay_app_id = str(load_config(relay, env).get("appId") or "").strip()
    except Failure:
        return []
    if not relay_app_id.isdigit():
        return []
    folder = xdg_dir("config", env)
    try:
        names = sorted(n[:-len(".json")] for n in os.listdir(folder) if n.endswith(".json"))
    except OSError:
        names = []
    if env_credentials_set(env) and not any(same_identity(env_identity(env), n) for n in names):
        names.append(env_identity(env))
    def is_relay(name):
        return same_identity(name, relay)

    sharers = []
    for name in names:
        if is_relay(name) or not IDENTITY_RE.fullmatch(name):
            continue
        try:
            config = load_config(name, env)
            own = own_app_id(name, config, env)
            # A client ID counts by the App ID a lookup stored for it
            # (relay_status stores one when it asks GitHub). One never looked
            # up counts as no sharer, since sharer_warnings makes no request;
            # relay_status may still judge that identity a relay identity.
            stored = config.get(CLIENT_IDS_KEY)
            if own and not own.isdigit() and isinstance(stored, dict):
                own = str(stored.get(own) or "").strip()
            if own == relay_app_id:
                sharers.append(name)
        except Failure:
            continue
    if not is_relay(identity) and not any(same_identity(identity, s) for s in sharers):
        return []
    return [f"{s} uses the relay's App, so it counts as a relay identity and can't run gh, github-app's run or git "
            "push; use a different App for agent work." for s in sharers]


def relay_of(args):
    relay = getattr(args, "relay", None)
    return relay if isinstance(relay, Relay) else NOT_RELAY


def refuse_relay(args):
    """Refuse a command that would hand a relay identity's token to a program."""
    relay = relay_of(args)
    if relay.is_relay:
        raise Failure(f"identity {args.identity!r} is a relay identity ({relay.why}); a relay identity acts only "
                      "through api, and no github-app command hands its token to a program")


def check_warnings(args):
    """check's relay warnings: the fault in the relay setting, if any, and the sharers."""
    relay = relay_of(args)
    return ([relay.warning] if relay.warning else []) + sharer_warnings(args.identity)


# --- the token cache ---------------------------------------------------------------


def cache_path(identity, env=None):
    return os.path.join(xdg_dir("state", env), identity + ".json")


def read_cache(path):
    try:
        with open(path, encoding="utf-8") as f:
            cached = json.load(f)
        return cached if isinstance(cached, dict) else {}
    except (OSError, ValueError):
        return {}


def write_cache(path, cached):
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        json.dump(cached, f)
    os.replace(tmp, path)


def fingerprint(app_id, key, config, env):
    """Identifies what a token was minted from, without holding the key.

    A different App, key or installation makes the cached token unusable.
    """
    target = [str(config.get("installationId") or env.get("GITHUB_APP_INSTALLATION_ID", "")),
              str(config.get("owner") or env.get("GITHUB_APP_OWNER", "")).lower()]
    return hashlib.sha256(json.dumps([str(app_id), hashlib.sha256(key).hexdigest(), target]).encode()).hexdigest()


def usable(cached, credential, now):
    return cached.get("token") and cached.get("credential") == credential and now < cached.get("renewAt", 0)


def current_token(identity, config, env=None, now=None, opener=urllib.request.urlopen, signer=sign, refused=None,
                  fresh=False, relay=False):
    """An installation token in the first half of its life, minting a new one only when needed.

    `fresh` always mints: a token keeps the permissions it was minted with, so
    one granted since then shows only on a new token. A relay identity's token
    is cached only in the keychain, by relay_token, which takes no lock and no
    `refused`. For any other identity, every process shares one cached token,
    under a lock, so they never mint over each other, and `refused` is a token
    GitHub rejected: it is replaced, unless another process has already
    replaced it.
    """
    env = os.environ if env is None else env
    now = time.time() if now is None else now
    app_id, key = app_credentials(identity, config, env)
    target_env = env_for(identity, env)  # GITHUB_APP_OWNER and _INSTALLATION_ID belong to one identity too
    credential = fingerprint(app_id, key, config, target_env)
    if relay:
        cached = relay_token(identity, now, credential, fresh,
                             lambda remembered: mint(app_id, key, credential, config, target_env, now, opener, signer,
                                                     remembered))
        return cached["token"], cached
    path = cache_path(identity, env)
    cached = read_cache(path)
    if refused is None and not fresh and usable(cached, credential, now):
        return cached["token"], cached
    os.makedirs(os.path.dirname(path), mode=0o700, exist_ok=True)
    with open(path + ".lock", "w") as lock:
        if fcntl:
            fcntl.flock(lock, fcntl.LOCK_EX)
        cached = read_cache(path)  # another process may have minted while we waited
        if not fresh and usable(cached, credential, now) and cached.get("token") != refused:
            return cached["token"], cached
        remembered = cached.get("installationId") if cached.get("credential") == credential else None
        cached = mint(app_id, key, credential, config, target_env, now, opener, signer, remembered)
        write_cache(path, cached)
    return cached["token"], cached


def mint(app_id, key, credential, config, target_env, now, opener, signer, remembered):
    """A new installation token, in the cache's form, for the remembered installation or the one found."""
    jwt = app_jwt(app_id, key, now, signer)
    installation = remembered or find_installation(jwt, config, target_env, opener)
    try:
        body = api("POST", f"/app/installations/{installation}/access_tokens", jwt, body={}, opener=opener)
    except Failure as e:
        if e.status != 404 or not remembered:
            raise
        # A reinstalled App has a new installation ID; look it up again once.
        installation = find_installation(jwt, config, target_env, opener)
        body = api("POST", f"/app/installations/{installation}/access_tokens", jwt, body={}, opener=opener)
    token = body.get("token")
    if not token:
        raise Failure("GitHub returned no installation token")
    expires_at = parse_time(body.get("expires_at"))
    # Renewed halfway through its life, so a process that keeps the token it
    # was handed still has half that life left: half an hour, since GitHub's
    # installation tokens last an hour.
    return {"token": token, "credential": credential, "appId": str(app_id), "installationId": str(installation),
            "permissions": body.get("permissions") or {},
            "renewAt": int(now + (expires_at - now) / 2), "expiresAt": int(expires_at)}


# --- a relay identity's token, in the keychain -------------------------------------
#
# A file in the state folder would keep the token from other users, but not from
# the person's own agents, which could `cat` it by accident; the keychain hands
# it only to a program that asks for this entry by name. Where no keychain
# tool works, the token is minted for each command and cached nowhere: the App's
# key, read from a file, can always mint one (github-app spec).

KEYCHAIN_SERVICE = "github-app"
# Seconds. A locked keychain makes `security` wait on its unlock prompt, which
# may be on a screen nobody is watching; a lookup that needs no prompt takes
# about 0.01 seconds, so 10 leaves a slow host ample room.
KEYCHAIN_LIMIT = 10


class KeychainFailed(Exception):
    """A keychain tool failed or ran past KEYCHAIN_LIMIT."""


def keychain_tool():
    for tool in ("security", "secret-tool"):
        if shutil.which(tool):
            return tool
    return None


def token_account(identity):
    # Lower case, since identity names match ignoring case (same_identity).
    return identity.lower() + ":token"


def capital_accounts(identity):
    """Keychain accounts whose names have capitals, under which an earlier
    version of github-app may have saved an identity's token: its name as
    spelled by the caller, GITHUB_APP_IDENTITY, inquisitor.json's relay and
    the config files' names."""
    names = {identity, env_identity(os.environ)}
    relay, _ = configured_relay(inquisitor_config_path())
    if relay:
        names.add(relay)
    with contextlib.suppress(OSError):
        names.update(n[:-len(".json")] for n in os.listdir(xdg_dir("config")) if n.endswith(".json"))
    return sorted(n + ":token" for n in names
                  if same_identity(n, identity) and IDENTITY_RE.fullmatch(n) and n != n.lower())


def run_keychain(cmd, stdin=None):
    """Run a keychain tool, killing it after KEYCHAIN_LIMIT seconds. Never pass a token in `cmd`."""
    try:
        return subprocess.run(cmd, input=stdin, capture_output=True, text=True, timeout=KEYCHAIN_LIMIT)
    except subprocess.TimeoutExpired:
        raise KeychainFailed(f"'{cmd[0]}' was still running after {KEYCHAIN_LIMIT} seconds, as it is while it "
                             "waits on a locked keychain's unlock prompt, and was killed")
    except OSError as e:
        raise KeychainFailed(f"'{cmd[0]}' could not run: {e}")


def keychain_read(tool, identity):
    """The cached value, or None when the keychain holds none."""
    account = token_account(identity)
    if tool == "security":
        result = run_keychain(["security", "find-generic-password", "-s", KEYCHAIN_SERVICE, "-a", account, "-w"])
    else:
        result = run_keychain(["secret-tool", "lookup", "service", KEYCHAIN_SERVICE, "account", account])
    if result.returncode == 0:
        return result.stdout.strip() or None
    # Each tool's answer for a missing entry: security exits 44; secret-tool
    # exits 1, as it does on a failure, but writes nothing to standard error.
    if tool == "security" and result.returncode == 44:
        return None
    if tool == "secret-tool" and result.returncode == 1 and not result.stderr.strip():
        return None
    raise KeychainFailed(f"'{tool}' failed reading the cached token (exit {result.returncode}: "
                         f"{result.stderr.strip() or 'no message'})")


def keychain_write(tool, identity, value):
    """Store `value`, on standard input: `security -i` reads its command there, the value in hex after -X."""
    account = token_account(identity)
    if tool == "security":
        command = f"add-generic-password -U -s {KEYCHAIN_SERVICE} -a {account} -X {value.encode().hex()}\n"
        result = run_keychain(["security", "-i"], command)
    else:
        result = run_keychain(["secret-tool", "store", "--label", f"github-app token for {identity}",
                               "service", KEYCHAIN_SERVICE, "account", account], value)
    if result.returncode != 0:
        raise KeychainFailed(f"'{tool}' failed storing the token (exit {result.returncode}: "
                             f"{result.stderr.strip() or 'no message'})")
    # security -i exits 0 even when the add-generic-password command this code
    # sends on its standard input fails, so the entry is read back to check it.
    if tool == "security" and keychain_read(tool, identity) != value.strip():
        raise KeychainFailed(f"the token 'security -i' stored did not read back "
                             f"({result.stderr.strip() or 'no message'})")


def keychain_delete(tool, account):
    if tool == "security":
        result = run_keychain(["security", "delete-generic-password", "-s", KEYCHAIN_SERVICE, "-a", account])
        gone = result.returncode in (0, 44)  # 44: no such entry
    else:
        result = run_keychain(["secret-tool", "clear", "service", KEYCHAIN_SERVICE, "account", account])
        # clear exits 1 with nothing on standard error when nothing matched.
        gone = result.returncode == 0 or result.returncode == 1 and not result.stderr.strip()
    if not gone:
        raise KeychainFailed(f"'{tool}' failed deleting the cached token (exit {result.returncode}: "
                             f"{result.stderr.strip() or 'no message'})")


def keychain_warning(failure):
    print(f"github_app: warning: {failure}; this command minted its own token and cached it nowhere",
          file=sys.stderr)


def relay_token(identity, now, credential, fresh, minter):
    """A relay identity's token, in the cache's form.

    The keychain's token is returned while it is in the first half of its life and
    minted from the same credentials, unless `fresh` is set. Otherwise `minter` mints
    one, which is stored in the keychain. With no keychain tool, or one whose read
    fails, the token is minted and cached nowhere; a failing store only warns."""
    tool = keychain_tool()
    if tool is None:
        return minter(None)
    try:
        raw = keychain_read(tool, identity)
    except KeychainFailed as e:
        keychain_warning(e)
        return minter(None)
    try:
        cached = json.loads(raw) if raw else {}
    except ValueError:
        cached = {}
    cached = cached if isinstance(cached, dict) else {}
    if not fresh and usable(cached, credential, now):
        return cached
    cached = minter(cached.get("installationId") if cached.get("credential") == credential else None)
    # Only what reusing the token needs; appId and permissions are read only
    # from a token just minted, by check. `security -i` splits a command line
    # longer than 4095 characters, and the permissions could make one.
    kept = {k: cached[k] for k in ("token", "credential", "installationId", "renewAt", "expiresAt") if k in cached}
    try:
        keychain_write(tool, identity, json.dumps(kept, separators=(",", ":")))
    except KeychainFailed as e:
        keychain_warning(e)
    return cached


def drop_state_token(identity, env=None):
    """Delete any token github-app's state folder holds for a relay identity."""
    path = cache_path(identity, env)
    for p in (path, path + ".tmp"):
        with contextlib.suppress(FileNotFoundError):
            os.remove(p)


# --- who the App is ----------------------------------------------------------------


def bot_identity(slug, token, opener=urllib.request.urlopen):
    """The commit name and email GitHub shows as the App's bot user, with its avatar."""
    login = f"{slug}[bot]"
    user = api("GET", "/users/" + urllib.parse.quote(login), token, opener=opener)
    return login, f"{user['id']}+{login}@users.noreply.github.com"


def describe(identity, config, opener=urllib.request.urlopen, signer=sign, env=None, fresh=False, relay=False):
    """The App's slug, bot name and email, and a valid token, for the commands that need all of them."""
    env = os.environ if env is None else env
    token, cached = current_token(identity, config, env, opener=opener, signer=signer, fresh=fresh, relay=relay)
    app_id, key = app_credentials(identity, config, env)
    app = api("GET", "/app", app_jwt(app_id, key, time.time(), signer), opener=opener)
    name, email = bot_identity(app["slug"], token, opener)
    return app, name, email, token, cached


# --- commands ----------------------------------------------------------------------


def cmd_token(args, config):
    refuse_relay(args)
    token, _ = current_token(args.identity, config)
    return token


def cmd_check(args, config, opener=urllib.request.urlopen, signer=sign):
    # A fresh token, so permissions granted since the last mint show, and `run` and `gh` get them too.
    app, name, email, token, cached = describe(args.identity, config, opener, signer, fresh=True,
                                               relay=relay_of(args).is_relay)
    remember_bot(args.identity, cached["appId"], name, email)  # check refreshes what `run` and `env` use
    permissions = cached.get("permissions") or {}
    repos = api("GET", "/installation/repositories?per_page=100", token, opener=opener)
    names = sorted(r["full_name"] for r in repos.get("repositories", []))
    result = {
        "identity": args.identity,
        "app": app.get("slug"),
        "commitsAs": f"{name} <{email}>",
        "installationId": cached["installationId"],
        "permissions": permissions,
        "canPushAndOpenPullRequests": all(permissions.get(k) in ("write", "admin") for k in NEEDED),
        # Optional: claiming an issue adds a label and a comment.
        "canClaimIssues": permissions.get("issues") in ("write", "admin"),
        "repositories": repos.get("total_count", len(names)),
        "tokenMinutesLeft": max(0, int((cached["expiresAt"] - time.time()) // 60)),
        "relay": relay_field(args),
    }
    if len(names) == repos.get("total_count", len(names)):
        result["repositoryNames"] = names
    wanted = config.get("repos") or []
    if wanted:
        missing = [r for r in wanted if r.lower() not in {n.lower() for n in names}]
        if missing and len(names) < repos.get("total_count", 0):
            # More than one page: ask about each missing one directly.
            missing = [r for r in missing if not repo_visible(r, token, opener)]
        if missing:
            result["warnings"] = [f"the App cannot reach {', '.join(missing)}; add them to its installation"]
    # No push-permission warning for a relay identity: every command that
    # would push with its token refuses it (github-app spec: *check gives a
    # relay identity no push-permission warning*).
    if not result["canPushAndOpenPullRequests"] and not relay_of(args).is_relay:
        lacking = [f"{k}: write" for k in NEEDED if permissions.get(k) not in ("write", "admin")]
        result.setdefault("warnings", []).append(
            "the App's installation lacks " + ", ".join(lacking) + "; grant it in the App's settings, "
            "then accept the new permissions on the installation")
    warnings = check_warnings(args)
    if warnings:
        result.setdefault("warnings", []).extend(warnings)
    return result


def relay_field(args):
    """check's `relay`: whether the identity is a relay identity, and the reason."""
    relay = relay_of(args)
    return {"isRelay": relay.is_relay, "reason": relay.reason if relay.is_relay else None}


def repo_visible(full_name, token, opener):
    try:
        api("GET", "/repos/" + full_name, token, opener=opener)
        return True
    except Failure as e:
        if e.status in (403, 404):
            return False
        raise


def cmd_store_credentials(args, config, signer=sign):
    if not str(args.app_id).isdigit():
        raise Failure(f"--app-id must be the App's numeric ID, not {args.app_id!r}")
    source = os.path.expanduser(args.key_file)
    key = read_key(source)
    signer(key, b"check")  # refuse a file that is not a usable private key, before storing anything
    target = key_path(args.identity, config)
    os.makedirs(os.path.dirname(target), mode=0o700, exist_ok=True)
    if os.path.abspath(source) != os.path.abspath(target):
        tmp = target + ".tmp"
        fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "wb") as f:
            f.write(key)
        os.replace(tmp, target)
    os.chmod(target, 0o600)
    # Read again: the relay check before this command may have stored a client ID's App ID.
    updated = dict(load_config(args.identity), appId=str(args.app_id))
    if args.owner:
        updated["owner"] = args.owner
    write_config(args.identity, updated)
    path = config_path(args.identity)
    stored = {"identity": args.identity, "stored": True, "keyFile": target, "config": path}
    warnings = []
    if os.path.abspath(source) != os.path.abspath(target):
        warnings.append(f"the key is now copied to {target}; delete {source}")
    if env_credentials_set(os.environ) and same_identity(args.identity, env_identity(os.environ)):
        warnings.append("GITHUB_APP_* in the environment overrides the stored key for this identity; "
                        "unset it for the stored key to take effect")
    warnings += sharer_warnings(args.identity)
    if warnings:
        stored["warnings"] = warnings
    return stored


def script_command(identity, *rest, python=None, script=None):
    python = python or sys.executable
    script = script or os.path.abspath(__file__)
    return " ".join(shlex.quote(p) for p in (python, script, "--identity", identity, *rest))


# --- the agent's environment -------------------------------------------------------
#
# The agent's identity lives only in the environment of the processes that act
# as it. Nothing here writes a git config file.


def bot_cache_path(identity, env=None):
    return os.path.join(xdg_dir("state", env), identity + ".bot.json")


def remember_bot(identity, app_id, name, email, env=None):
    write_cache(bot_cache_path(identity, env), {"appId": str(app_id), "name": name, "email": email})


def commit_identity(identity, config, opener=urllib.request.urlopen, signer=sign, env=None):
    """The bot's commit name and email, remembered per App, so `run` asks GitHub only once."""
    env = os.environ if env is None else env
    app_id, _ = app_credentials(identity, config, env)
    known = read_cache(bot_cache_path(identity, env))
    if known.get("appId") == str(app_id) and known.get("name") and known.get("email"):
        return known["name"], known["email"]
    _, name, email, _, _ = describe(identity, config, opener, signer, env)
    remember_bot(identity, app_id, name, email, env)
    return name, email


def agent_env(identity, name, email, offset=0):
    """Every variable that makes git and gh act as the App: the one source for `env`, `run` and `wire`.

    GIT_CONFIG_* outranks every git config file, and GIT_AUTHOR_*/GIT_COMMITTER_*
    outrank user.*, author.*, committer.* and anything included. No token: the
    helper mints one when git asks. `offset` numbers the GIT_CONFIG_* entries
    after ones the environment already has.
    """
    settings = [
        # The empty value first clears every helper from config files, such as
        # the macOS keychain, for github.com.
        (HELPER_KEY, ""),
        (HELPER_KEY, "!" + script_command(identity, "credential")),
        # Never the person's own signing key on the App's commits.
        ("commit.gpgsign", "false"),
        ("tag.gpgsign", "false"),
    ]
    variables = {
        # Not GITHUB_APP_IDENTITY: that names whose GITHUB_APP_* credentials the
        # environment holds, and a child may inherit another identity's.
        "GITHUB_APP_ACT_AS": identity,
        "GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": email,
        "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": email,
        "GIT_CONFIG_COUNT": str(offset + len(settings)),
    }
    for i, (key, value) in enumerate(settings, offset):
        variables[f"GIT_CONFIG_KEY_{i}"] = key
        variables[f"GIT_CONFIG_VALUE_{i}"] = value
    return variables


def config_count(env):
    """GIT_CONFIG_COUNT already in an environment, or 0."""
    raw = env.get("GIT_CONFIG_COUNT", "").strip()
    if not raw:
        return 0
    if not raw.isdigit():
        raise Failure(f"GIT_CONFIG_COUNT is {raw!r}, which git refuses; fix or unset it")
    return int(raw)


def env_file_line(key, value):
    """KEY="value", read identically by systemd's EnvironmentFile= and by `set -a; . file` in sh.

    Inside double quotes both treat a backslash before \\ " $ ` as an escape and
    keep every other character as it is.
    """
    return key + '="' + re.sub(r'([\\"$`])', r"\\\1", value) + '"'


def cmd_env(args, config, opener=urllib.request.urlopen, signer=sign):
    """Lines for a server role's environment file: git identity and helper, no secrets."""
    refuse_relay(args)
    offset = args.offset
    if offset is None:
        present = config_count(os.environ)
        if present:
            raise Failure(f"GIT_CONFIG_COUNT={present} is already set here, and these lines would replace "
                          f"those settings; pass --offset N, where N is the GIT_CONFIG_COUNT of the "
                          f"environment the lines go into")
        offset = 0
    if offset < 0:
        raise Failure("--offset must be 0 or more")
    name, email = commit_identity(args.identity, config, opener, signer)
    return "\n".join(env_file_line(k, v) for k, v in agent_env(args.identity, name, email, offset).items())


def cmd_run(args, config, execvpe=None, which=None, opener=urllib.request.urlopen, signer=sign):
    """Run one command as the App: git's identity and helper, and GH_TOKEN, for that process only."""
    refuse_relay(args)
    execvpe = execvpe or os.execvpe  # looked up now, so a stub of os.execvpe applies
    which = which or shutil.which
    command = args.rest[1:] if args.rest[:1] == ["--"] else list(args.rest)
    if not command:
        raise Failure("give a command to run, e.g. 'run -- git push'")
    if not which(command[0]):
        raise Failure(f"{command[0]!r} is not on PATH")
    name, email = commit_identity(args.identity, config, opener, signer)
    token, _ = current_token(args.identity, config)
    # Numbered after any GIT_CONFIG_* the caller already has, which keep working.
    env = dict(os.environ, **agent_env(args.identity, name, email, config_count(os.environ)), GH_TOKEN=token)
    # gh prefers GH_TOKEN, but other tools called from 'run' might use GITHUB_TOKEN and act as the person.
    env.pop("GITHUB_TOKEN", None)
    execvpe(command[0], command, env)
    return ""


def cmd_gh(args, config, execvpe=None, which=None, opener=urllib.request.urlopen, signer=sign):
    """`run -- gh …`."""
    rest = args.rest[1:] if args.rest[:1] == ["--"] else args.rest
    return cmd_run(argparse.Namespace(identity=args.identity, rest=["gh", *rest], relay=relay_of(args)), config,
                   execvpe, which, opener, signer)


# --- Claude Code projects ----------------------------------------------------------


def settings_path(project):
    return os.path.join(project, ".claude", "settings.local.json")


def value_digest(value):
    """Enough of a value's SHA-256 to tell whether it still matches what wire wrote.

    None for anything but a string, which wire never writes, so such a value
    never matches and is the person's.
    """
    if not isinstance(value, str):
        return None
    return hashlib.sha256(value.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def read_marker(env, path):
    """What wire recorded in this env object, or None if it holds no marker."""
    raw = env.get(WIRED_KEY)
    if raw is None:
        return None
    try:
        marker = json.loads(raw)
    except (TypeError, ValueError):
        marker = None
    if (not isinstance(marker, dict) or not isinstance(marker.get("sha256"), dict)
            or not all(isinstance(v, str) for v in marker["sha256"].values())):
        raise Failure(f"{path} has a {WIRED_KEY} that this script can't read; fix or remove it by hand; "
                      "nothing was changed")
    return marker


def read_settings(path):
    try:
        with open(path, encoding="utf-8") as f:
            settings = json.load(f)
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as e:
        raise Failure(f"cannot read {path}: {e}; fix it first, nothing was changed")
    if not isinstance(settings, dict) or not isinstance(settings.get("env", {}), dict):
        raise Failure(f"{path} must hold a JSON object whose 'env' is an object; nothing was changed")
    return settings


def current_umask():
    """The process umask. Python can only read it by setting it, so put it straight back."""
    umask = os.umask(0o022)
    os.umask(umask)
    return umask


def write_json(path, data):
    """Replace a JSON file atomically: through a symlink to its target, keeping an existing file's mode.

    A new file gets what open() would give it, 0666 less the umask.
    """
    path = os.path.realpath(path)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        mode = stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        mode = 0o666 & ~current_umask()
    # A temp file of its own, so two writers never write into one file.
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(path), prefix=os.path.basename(path) + ".", suffix=".tmp")
    try:
        os.fchmod(fd, mode)  # mkstemp makes it 0600
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except FileNotFoundError:
            pass
        raise


@contextlib.contextmanager
def settings_lock(real):
    """Hold an exclusive lock on one settings file's read, work-out and write.

    Without it, two wires (or a wire and an unwire) both read the old file and
    the later write drops the earlier one's change, marker included. The lock
    file lives in this script's state folder, so nothing is left in the person's
    project.

    It is named by the device and inode of the file's folder and the file's name
    in one canonical form (case-folded, canonically normalised), not by its path: on macOS ~/Proj
    and ~/proj, or links to S.json and s.json, are one file under several real
    paths, and two lock names would not exclude each other. Folding can give two
    genuinely different files one lock, which only makes them take turns. Only
    when the folder doesn't exist yet is the whole path used. Names go to bytes
    with os.fsencode, since a path need not be UTF-8.
    """
    if not fcntl:
        yield
        return
    folder = os.path.join(xdg_dir("state"), "locks")
    os.makedirs(folder, mode=0o700, exist_ok=True)
    real = os.path.realpath(real)

    def canonical(name):
        # Unicode's canonical caseless match: casefold can produce decomposed
        # forms (Greek ΐ), so normalise on both sides of it.
        return os.fsencode(unicodedata.normalize("NFD", unicodedata.normalize("NFD", name).casefold()))

    try:
        st = os.stat(os.path.dirname(real))
        key = f"{st.st_dev}:{st.st_ino}/".encode() + canonical(os.path.basename(real))
    except FileNotFoundError:
        key = canonical(real)
    name = hashlib.sha256(key).hexdigest()[:24] + ".lock"
    with open(os.path.join(folder, name), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def project_dir(path):
    project = os.path.realpath(os.path.expanduser(path))
    if not os.path.isdir(project):
        raise Failure(f"{path!r} is not a folder")
    return project


def cmd_wire(args, config, opener=urllib.request.urlopen, signer=sign):
    """Make Claude Code sessions in one project act as the App, through its settings.local.json env."""
    refuse_relay(args)  # the helper wire sets up would hand git the token
    project = project_dir(args.project)
    path = settings_path(project)
    # The file actually written: through a symlink, its target, so the person's link stays.
    real = os.path.realpath(path)
    os.makedirs(os.path.dirname(real), exist_ok=True)  # wire writes here anyway; the lock needs it now
    with settings_lock(real):
        return wire_locked(args, config, opener, signer, project, path, real)


def wire_locked(args, config, opener, signer, project, path, real):
    settings = read_settings(real)
    existed = settings is not None
    settings = settings or {}
    env = dict(settings.get("env") or {})
    # The marker in the file is the only record of what wire wrote there.
    marker = read_marker(env, real)
    ours = marker["sha256"] if marker else {}
    mine = lambda k: k in ours and value_digest(env[k]) == ours[k]
    name, email = commit_identity(args.identity, config, opener, signer)
    wanted = agent_env(args.identity, name, email)
    # Anything this script didn't put there, or that no longer matches what it wrote, is the person's:
    # never overwrite it, and never mix GIT_CONFIG_* numbering with theirs.
    theirs = sorted(k for k in env if (k in wanted or k.startswith("GIT_CONFIG_")) and not mine(k))
    if theirs:
        raise Failure(f"{path} already sets {', '.join(theirs)} in 'env'; remove them first, or use 'run' "
                      "instead; nothing was changed")
    # Whether the first wire created the file or its env, so unwire removes only that.
    if marker:
        created_file, created_env = bool(marker.get("createdFile")), bool(marker.get("createdEnv"))
    else:
        created_file, created_env = not existed, "env" not in settings
    warnings = []
    if config_count(os.environ) and os.environ.get("GIT_CONFIG_VALUE_1") != wanted["GIT_CONFIG_VALUE_1"]:
        warnings.append("GIT_CONFIG_* is set in this shell; in Claude Code sessions in this project the "
                        "App's GIT_CONFIG_* replace it")
    for k in list(ours):
        if k not in wanted and k in env and mine(k):
            del env[k]
    env.update(wanted)
    env[WIRED_KEY] = json.dumps({"identity": args.identity, "createdFile": created_file, "createdEnv": created_env,
                                 "sha256": {k: value_digest(v) for k, v in wanted.items()}},
                                separators=(",", ":"), sort_keys=True)
    settings["env"] = env
    # Everything is worked out above; this one atomic write is the only change.
    write_json(real, settings)
    wired = {"identity": args.identity, "project": project, "settings": path, "commitsAs": f"{name} <{email}>"}
    if warnings:
        wired["warnings"] = warnings
    return wired


def cmd_unwire(args, config):
    """Remove exactly the env keys wire added to a project's settings.local.json, and nothing else."""
    project = project_dir(args.project)
    real = os.path.realpath(settings_path(project))
    with settings_lock(real):
        return unwire_locked(project, real)


def unwire_locked(project, real):
    settings = read_settings(real)
    env = (settings or {}).get("env") or {}
    marker = read_marker(env, real)
    if not marker:
        raise Failure(f"{real} has no record of being wired by this script (no {WIRED_KEY} in its 'env'); "
                      "nothing was changed")
    ours = marker["sha256"]
    changed = sorted(k for k in ours if k in env and value_digest(env[k]) != ours[k])
    for k in ours:
        if k in env and value_digest(env[k]) == ours[k]:
            del env[k]
    del env[WIRED_KEY]
    if env or not marker.get("createdEnv"):
        settings["env"] = env
    else:
        settings.pop("env", None)
    if not settings and marker.get("createdFile"):
        os.remove(real)
    else:
        write_json(real, settings)
    unwired = {"identity": marker.get("identity"), "project": project, "settings": real, "unwired": True}
    if changed:
        unwired["warnings"] = [f"left {', '.join(changed)} in {real}: changed since wire, so they are yours"]
    return unwired


def cmd_credential(args, config, stdin=None):
    """git's credential-helper protocol: answer `get` for https://github.com, ignore the rest."""
    if args.operation == "erase":
        # git says the token it was given was refused; mint a fresh one next time.
        try:
            os.remove(cache_path(args.identity))
        except FileNotFoundError:
            pass
        return ""
    if args.operation != "get":
        return ""
    fields = {}
    for line in (stdin or sys.stdin).read().splitlines():
        if "=" in line:
            k, v = line.split("=", 1)
            fields[k] = v
    host = fields.get("host", "").lower()
    if host.endswith(":443"):  # the default port, which git's URL matching ignores too
        host = host[:-len(":443")]
    if fields.get("protocol") != "https" or host != "github.com":
        return ""
    refuse_relay(args)
    token, _ = current_token(args.identity, config)
    return f"username=x-access-token\npassword={token}"


def cmd_forget(args, config):
    forgotten = {"identity": args.identity, "forgotten": True}
    warnings = []
    if config.get("keyFile"):  # a file the user placed and pointed at, which forget leaves alone
        forgotten["keptKeyFile"] = os.path.expanduser(str(config["keyFile"]))
    else:
        path = default_key_path(args.identity)
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        except OSError as e:
            warnings.append(f"could not delete the key file {path}: {e.strerror}")
    state = cache_path(args.identity)
    for p in (state, state + ".lock", bot_cache_path(args.identity)):
        try:
            os.remove(p)
        except FileNotFoundError:
            pass
    # Delete the keychain token for any identity, not only a relay identity:
    # a token cached while the identity was one stays there after
    # inquisitor.json stops naming it, and today's relay check would miss it.
    tool = keychain_tool()
    if tool:
        for account in (token_account(args.identity), *capital_accounts(args.identity)):
            try:
                keychain_delete(tool, account)
            except KeychainFailed as e:
                warnings.append(f"could not delete the token cached in the keychain: {e}")
    env = os.environ
    present = env_credentials_set(env)
    if present and same_identity(args.identity, env_identity(env)):
        warnings.append("GITHUB_APP_* is still set in the environment, so this identity keeps working from it; "
                        "unset " + ", ".join(present))
    if "keptKeyFile" in forgotten and os.path.exists(forgotten["keptKeyFile"]) and config.get("appId"):
        warnings.append(f"this identity still works from {forgotten['keptKeyFile']}, which forget keeps")
    if warnings:
        forgotten["warnings"] = warnings
    return forgotten


# --- the api command ---------------------------------------------------------------
#
# `api` makes one GitHub request in this process, so the token reaches no other
# program. It takes gh api's method, field and input options with gh's forms and
# meanings, since the post hooks read an `api` call as the gh api call with the
# same words (gh-post spec), and refuses everything else.

API_HOST = "api.github.com"
# gh fills these from the local repository; api fills none, so it refuses them
# wherever gh would fill one: in the endpoint and in a -F value typed in the
# command (not read with @).
PLACEHOLDER = re.compile(r"\{(?:owner|repo|branch)\}|:(?:owner|repo|branch)\b", re.ASCII)  # gh's regex is Go's, whose \b is ASCII
API_SHORT = {"-X": "method", "-f": "raw", "-F": "field"}
API_LONG = {"--method": "method", "--raw-field": "raw", "--field": "field", "--input": "input"}
INT = re.compile(r"[+-]?[0-9]+")
INT_LIMIT = 2 ** 63  # gh reads a -F integer with Go's strconv.Atoi, which takes the int64 range


def parse_api_args(rest):
    """(endpoint, method or None, [(kind, field)], input file or None) from api's
    words, read as gh's flag parser reads them: an option anywhere, its value as
    the next word, joined with `=` for a long option, or joined to a short one
    (`-XPOST`, `-X=POST`); `--` ends the options. Any other option is refused,
    an abbreviated one included."""
    positional, fields = [], []
    method = input_file = None
    i = 0
    while i < len(rest):
        word = rest[i]
        if word == "--":
            positional += rest[i + 1:]
            break
        if word.startswith("--"):
            name, eq, joined = word.partition("=")
            kind = API_LONG.get(name)
            if kind is None:
                raise Failure(f"api does not accept the option {name}; it takes only -X/--method, "
                              "-f/--raw-field, -F/--field and --input")
            value = joined if eq else None
        elif word.startswith("-") and word != "-":
            name = word[:2]
            kind = API_SHORT.get(name)
            if kind is None:
                raise Failure(f"api does not accept the option {name}; it takes only -X/--method, "
                              "-f/--raw-field, -F/--field and --input")
            tail = word[2:]
            # gh's flag parser, pflag, reads `-X=POST` as POST, but `-X=` as the value `=`.
            value = (tail[1:] if tail.startswith("=") and len(tail) > 1 else tail) if tail else None
        else:
            positional.append(word)
            i += 1
            continue
        if value is None:
            if i + 1 >= len(rest):
                raise Failure(f"api's {name} needs a value")
            value = rest[i + 1]
            i += 1
        i += 1
        if kind == "method":
            method = value
        elif kind == "input":
            input_file = value
        else:
            fields.append((kind, value))
    if len(positional) != 1:
        raise Failure("api takes exactly one endpoint, such as repos/OWNER/REPO/issues/5/comments"
                      if not positional else f"api takes one endpoint, not {len(positional)}: {' '.join(positional)}")
    return positional[0], method, fields, input_file


def read_user_file(name, stdin):
    """A file's bytes, or standard input's for `-`, as gh's ReadUserFile reads them."""
    if name == "-":
        raw = getattr(stdin, "buffer", None)
        return raw.read() if raw is not None else stdin.read().encode()
    try:
        with open(name, "rb") as f:
            return f.read()
    except OSError as e:
        raise Failure(f"cannot read {name}: {e}")


def magic_value(value, stdin):
    """A -F value as gh reads it: @file's text, an integer, true, false, null, else the string."""
    if value.startswith("@"):
        return read_user_file(value[1:], stdin).decode("utf-8", errors="surrogateescape")
    if INT.fullmatch(value) and -INT_LIMIT <= int(value) < INT_LIMIT:
        return int(value)
    return {"true": True, "false": False, "null": None}.get(value, value)


# gh holds every value as bytes, as typed or read: a byte that is not part of
# valid UTF-8 reaches a query or path as a %XX of its own, and Go's JSON gives
# each such byte a U+FFFD of its own.
# Here such a byte is a surrogate escape, as Python gives it in sys.argv, until
# the request is built.
codecs.register_error("github-app-per-byte", lambda e: ("\ufffd", e.start + 1))  # type: ignore[arg-type,return-value]


def as_go_json(value):
    """value with each byte that is no UTF-8 replaced by U+FFFD, as Go's JSON encoder replaces it."""
    if isinstance(value, str):
        return value.encode("utf-8", "surrogateescape").decode("utf-8", "github-app-per-byte")
    if isinstance(value, dict):
        return {as_go_json(k): as_go_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [as_go_json(v) for v in value]
    return value


def parse_fields(fields, stdin):
    """gh's parseFields: the -f fields, then the -F ones, into one parameter map, keys
    nesting as `a[b]` for an object and `a[]` for an array."""
    params: dict[str, typing.Any] = {}
    for kind, field in sorted(fields, key=lambda f: f[0] != "raw"):  # sorted() keeps each kind's order
        add_field(params, field, kind == "field", stdin)
    return params


def add_field(params, field, magic, stdin):
    """One field into params, read character by character as gh reads it."""
    keystack, key_start, value_at = [], 0, 0
    for i, ch in enumerate(field):
        if ch == "[":
            if key_start == 0:
                keystack.append(field[:i])
            key_start = i + 1
        elif ch == "]":
            keystack.append(field[key_start:i])
        elif ch == "=":
            if key_start == 0:
                keystack.append(field[:i])
            value_at = i + 1
            break
    if not keystack:
        raise Failure(f"invalid key: {field!r}")
    value = None
    if value_at == 0:
        if keystack[-1] != "":
            raise Failure(f"field {field!r} requires a value separated by an '=' sign")
    else:
        value = field[value_at:]
        if magic:
            value = magic_value(value, stdin)
    dest, is_array, subkey = params, False, ""
    for k in keystack:
        if k == "":
            is_array = True
            continue
        if subkey:
            if is_array:
                dest = object_in_array(dest, subkey, k)
                is_array = False
            else:
                child = dest.setdefault(subkey, {})
                if not isinstance(child, dict):
                    raise Failure(f"expected map type under {subkey!r}")
                dest = child
        subkey = k
    if is_array:
        if value is None:
            dest[subkey] = []
        elif subkey in dest:
            if not isinstance(dest[subkey], list):
                raise Failure(f"expected array type under {subkey!r}")
            dest[subkey].append(value)
        else:
            dest[subkey] = [value]
        return
    if subkey in dest:
        raise Failure(f"unexpected override existing field under {subkey!r}")
    dest[subkey] = value


def object_in_array(dest, key, next_key):
    """gh's addParamsSlice: the object in dest[key]'s array that next_key goes into:
    the last item when it is an object lacking next_key or holding an array
    under it, else a new object appended."""
    items = dest.setdefault(key, [])
    if not isinstance(items, list):
        raise Failure(f"expected array type under {key!r}")
    if items and isinstance(items[-1], dict) and (
            next_key not in items[-1] or isinstance(items[-1][next_key], list)):
        return items[-1]
    items.append({})
    return items[-1]


def add_query(path, params):
    """path with params added as gh's addQuery adds them, sorted by key: an
    object's entries by their own keys, its name dropped (`a[b]=1` goes as
    `b=1`), and an array's items by its key plus `[]`."""
    if not params:
        return path
    pairs: dict[str, list[str]] = {}

    def add(key, value):
        if isinstance(value, dict):
            for sub, item in value.items():
                add(sub, item)
        elif isinstance(value, list):
            for item in value:
                add(key + "[]", item)
        else:
            text = "" if value is None else ("true" if value else "false") if isinstance(value, bool) else str(value)
            pairs.setdefault(key, []).append(text)

    add("", params)
    query = urllib.parse.urlencode([(k, v) for k in sorted(pairs) for v in pairs[k]], errors="surrogateescape")
    return path + ("&" if "?" in path else "?") + query


METHOD = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]*")  # an HTTP token; Go sends an empty method as GET


def api_request(args, stdin):
    """The (method, url, body bytes or None) an api call sends, as gh api would send
    it, refusing what api does not accept."""
    endpoint, method, fields, input_file = parse_api_args(args.rest)
    if "://" in endpoint or endpoint.startswith("//"):
        raise Failure(f"api does not accept an endpoint naming a host: {endpoint}")
    sent, _, fragment = endpoint.partition("#")
    path_part, _, query_part = sent.partition("?")
    # Go's url.Parse refuses a control character, and a space in the query
    # makes a request line GitHub refuses.
    if any(ord(ch) < 0x20 or ord(ch) == 0x7f for ch in endpoint) or " " in query_part:
        raise Failure(f"api does not accept a control character, or a space in the query: {endpoint!r}")
    if re.search(r"%(?![0-9A-Fa-f]{2})", path_part + "#" + fragment):
        raise Failure(f"api does not accept a % in the endpoint's path or fragment that starts no escape: "
                      f"{endpoint!r}")
    for where, text in [("the endpoint", endpoint)] + [
            ("-F " + v, v) for kind, v in fields if kind == "field" and not v.partition("=")[2].startswith("@")]:
        found = PLACEHOLDER.search(text)
        if found:
            raise Failure(f"api does not fill gh's placeholder {found.group()} in {where}; write the value itself")
    if method is not None and not METHOD.fullmatch(method):
        raise Failure(f"api does not accept the method {method!r}")
    input_file = input_file or None  # gh reads `--input ''` as no --input
    params = parse_fields(fields, stdin)
    if method is None:
        method = "POST" if params or input_file is not None else "GET"
    method = method.upper()
    graphql = endpoint == "graphql"
    path = "graphql" if graphql else endpoint[1:] if endpoint.startswith("/") else endpoint
    body = None
    if input_file is not None:
        path = add_query(path, params)
        body = read_user_file(input_file, stdin)
    elif params and method == "GET":
        path = add_query(path, params)
    elif params:
        if graphql:
            top = {k: params.pop(k) for k in ("query", "operationName") if k in params}
            if params:
                top["variables"] = params
            params = top
        body = json.dumps(as_go_json(params)).encode()
    # An empty method is no GET, so a JSON body was built above, as gh builds
    # one; the request then goes out as GET.
    return method or "GET", f"https://{API_HOST}/{go_escaped(path)}", body


GO_PATH_KEPT = frozenset(string.ascii_letters + string.digits + "-._~!$&'()*+,;=:@[]%/")


def go_escaped(path):
    """path and query as Go's net/url sends them: the path as typed if every
    character in it is one an escaped path may hold, else rebuilt from its
    decoded bytes; nothing from a `#` on, which Go reads as a fragment and does
    not send; and the query as typed, except that each byte that is not
    printable ASCII goes as %XX. Go sends such bytes raw, which no request line
    may hold, and GitHub decodes either to the same bytes."""
    raw_path, mark, query = path.partition("#")[0].partition("?")
    if not set(raw_path) <= GO_PATH_KEPT:
        decoded = urllib.parse.unquote_to_bytes(raw_path.encode("utf-8", "surrogateescape"))
        raw_path = urllib.parse.quote_from_bytes(decoded, safe="$&+,/:;=@")
    printable = "".join(chr(c) for c in range(0x21, 0x7f))
    return raw_path + mark + urllib.parse.quote(query, safe=printable, errors="surrogateescape")


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None  # urllib then raises the 3xx as an HTTPError


def cmd_api(args, config, stdin=None, opener=None, signer=sign):
    """One GitHub request with the installation token, never the App's key, printing the response body."""
    stdin = stdin or sys.stdin
    method, url, body = api_request(args, stdin)
    token, _ = current_token(args.identity, config, signer=signer, relay=relay_of(args).is_relay)
    headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": API_VERSION,
               "Authorization": "Bearer " + token, "User-Agent": "github-app-skill"}
    if body is not None:
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    opener = opener or urllib.request.build_opener(NoRedirect).open
    try:
        with opener(req, timeout=30) as resp:
            return resp.read().decode("utf-8", errors="replace")
    except urllib.error.HTTPError as e:
        with contextlib.closing(e):
            raise api_failure(e, method, url) from None
    except (urllib.error.URLError, OSError) as e:
        raise Failure(f"cannot reach GitHub: {getattr(e, 'reason', e)}")


def api_failure(e, method, url):
    """The Failure that an HTTP error answering an api request becomes."""
    if 300 <= e.code < 400:
        # No part of any redirect's location is shown, since a location may
        # carry a token: a repository archive redirects to codeload.github.com
        # with a short-lived download token in the query.
        return Failure(f"GitHub answered {e.code}, a redirect, which api does not follow", status=e.code)
    try:
        message = json.loads(e.read() or b"{}").get("message") or e.reason
    except (ValueError, OSError, AttributeError):
        message = e.reason
    return Failure(f"GitHub answered {e.code} to {method} {url}: {message}", status=e.code)


# --- command line ------------------------------------------------------------------


def parser():
    # No option is read by a prefix of its name. The post hooks skip only a
    # whole `--identity` to find `api`, so `--iden` between the script and `api`
    # would hide an api post from them (github-app spec).
    p = argparse.ArgumentParser(prog="github_app.py", description="Act on GitHub as a GitHub App.",
                                allow_abbrev=False)
    p.add_argument("--identity", help="which App to act as (default: $GITHUB_APP_ACT_AS, else "
                                         "$GITHUB_APP_IDENTITY, else 'default')")
    sub = p.add_subparsers(dest="command", required=True)

    def command(name: str, **kw: typing.Any) -> argparse.ArgumentParser:
        return sub.add_parser(name, allow_abbrev=False, **kw)

    command("token", help="print a valid installation token, minting one if needed")
    command("check", help="show which App and installation this is, and what it may do")
    s = command("store-credentials", help="store the App's ID and a copy of its private key")
    s.add_argument("--app-id", required=True, help="the App's numeric ID, from its settings page")
    s.add_argument("--key-file", required=True, help="the .pem file GitHub generated")
    s.add_argument("--owner", help="the account the App is installed on, if it is installed on several")
    command("run", help="run one command as the App, e.g. 'run -- git push'; everything after 'run' is the command")
    command("gh", help="run gh as the App, e.g. 'gh pr create ...'; everything after 'gh' goes to gh")
    command("api", help="make one GitHub API request as the App, printing the response body, e.g. "
                               "'api repos/OWNER/REPO/issues/5/comments -X POST -F body=@-'; takes gh api's "
                               "-X/--method, -f/--raw-field, -F/--field and --input")
    w = command("wire", help="make Claude Code sessions in one project act as the App, through its "
                                    ".claude/settings.local.json")
    w.add_argument("--project", required=True, help="the project folder Claude Code is started in")
    u = command("unwire", help="undo 'wire' in one project")
    u.add_argument("--project", required=True, help="the project folder that was wired")
    e = command("env", help="print environment-file lines that make a server process act as the App")
    e.add_argument("--offset", type=int, help="number the GIT_CONFIG_* lines after the N the target "
                                              "environment already has")
    c = command("credential", help="git credential helper; git runs this itself")
    c.add_argument("operation", choices=["get", "store", "erase"])
    command("forget", help="delete this identity's stored key and cached token")
    return p


COMMANDS = {
    "token": cmd_token,
    "check": cmd_check,
    "store-credentials": cmd_store_credentials,
    "wire": cmd_wire,
    "unwire": cmd_unwire,
    "env": cmd_env,
    "credential": cmd_credential,
    "run": cmd_run,
    "gh": cmd_gh,
    "api": cmd_api,
    "forget": cmd_forget,
}
RAW_OUTPUT = {"token", "env", "credential", "run", "gh", "api"}  # printed bare, for $(...), env files, git and gh
PASS_THROUGH = {"run", "gh", "api"}  # commands whose remaining arguments argparse does not read


def split_rest(argv):
    """The command line up to and including `run`, `gh` or `api`, and the arguments after it.

    argparse can't pass on arguments that begin with an option, such as
    `gh -R owner/repo pr list`, so argparse never sees what follows `run` or
    `gh`; api reads its own arguments, by gh's rules.
    """
    i = 0
    while i < len(argv):
        if argv[i] == "--identity":
            i += 2
        elif argv[i].startswith("--identity="):
            i += 1
        elif argv[i] in PASS_THROUGH:
            return argv[:i + 1], argv[i + 1:]
        else:
            break
    return argv, []


def main(argv=None):
    head, rest = split_rest(sys.argv[1:] if argv is None else list(argv))
    args = parser().parse_args(head)
    args.rest = rest
    try:
        args.identity = resolve_identity(args.identity)
        config = load_config(args.identity)
        args.relay = relay_status(args.identity, config)
        if args.relay.is_relay:
            drop_state_token(args.identity)
        result = COMMANDS[args.command](args, config)
    except Failure as e:
        if args.command in RAW_OUTPUT:
            print(f"github_app: {e}", file=sys.stderr)
        else:
            failed = {"ok": False, "error": str(e)}
            if args.command == "check" and hasattr(args, "relay"):
                # args.relay is worked out before any token is minted, so a check
                # whose mint failed still reports it.
                failed["relay"] = relay_field(args)
                failed["warnings"] = check_warnings(args)
            print(json.dumps(failed))
        return 1
    except Exception as e:  # callers parse stdout, so even a bug answers predictably
        import traceback
        traceback.print_exc()
        if args.command not in RAW_OUTPUT:
            print(json.dumps({"ok": False, "error": f"unexpected error: {e!r}"}))
        return 1
    if args.command in RAW_OUTPUT:
        if result:
            print(result)
    else:
        print(json.dumps({"ok": True, **result}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
