"""`setup-ci`: write the sequencer's workflow, pin the order's issue in it,
and list the Apps it trusts.

It checks first that it runs as a writer (spec: *setup-ci runs only as a
writer*), and writes `.github/workflows/sequencer.yml` in the clone it runs
in, for the agent that ran it to propose in a pull request. Standard library only.
"""

import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, cast

import render
from data import Repo
from order import WRITE
from sequencer import LABEL, WORKFLOW, Refused, Settings, read_settings

SKILL = Path(__file__).resolve().parents[1]
TEMPLATE = SKILL / "ci" / "sequencer.yml"
SKILLS_REPO = "adamstallard/shared-skills"
SLUG = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*")
# Each --model-step value, and the SEQUENCER_MODEL it writes to the workflow.
MODES = {"none": "none", "api-key": "api", "igor": "igor"}


def run_cmd(args: list[str]) -> tuple[int, str]:
    """Run a command; its exit code and stdout. Tests replace this."""
    try:
        done = subprocess.run(args, capture_output=True, text=True, timeout=120, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError):
        return 127, ""
    return done.returncode, done.stdout


def skills_commit() -> str:
    """The newest commit on shared-skills' main that changed the sequencer
    skill, which the workflow fetches the script and lockfile from."""
    code, out = run_cmd(["gh", "api", f"repos/{SKILLS_REPO}/commits?sha=main&path=.agents/skills/sequencer"
                         "&per_page=1", "--jq", ".[0].sha"])
    sha = out.strip()
    if code != 0 or not re.fullmatch(r"[0-9a-f]{40}", sha):
        raise Refused(f"cannot find the sequencer on {SKILLS_REPO}'s main, to pin the workflow to")
    return sha


def app_identities() -> list[tuple[str, str]]:
    """Each github-app identity on this machine with the slug of its App:
    (identity, slug), from `<identity>.bot.json`'s `<slug>[bot]` name."""
    base = os.environ.get("XDG_STATE_HOME") or os.path.join(os.path.expanduser("~"), ".local", "state")
    folder = Path(base) / "github-app"
    out: list[tuple[str, str]] = []
    for f in sorted(folder.glob("*.bot.json")) if folder.is_dir() else []:
        try:
            name = cast(dict[str, Any], json.loads(f.read_text(encoding="utf-8"))).get("name")
        except (OSError, ValueError, AttributeError):
            continue
        if isinstance(name, str) and name.endswith("[bot]") and SLUG.fullmatch(name[:-5]):
            out.append((f.name[:-len(".bot.json")], name[:-5]))
    return out


def installed_on(identity: str, repository: str) -> bool:
    """Whether the identity's installation includes repository. It asks the
    github-app skill's script for the repositories that installation was
    granted. Reading the repository would prove nothing, since an
    installation token reads any public repository."""
    script = SKILL.parent / "github-app" / "scripts" / "github_app.py"
    page = 1
    while True:
        code, out = run_cmd([sys.executable, "-I", str(script), "--identity", identity, "api",
                             f"installation/repositories?per_page=100&page={page}"])
        if code != 0:
            return False
        try:
            data = cast(dict[str, Any], json.loads(out))
            repos = cast(list[dict[str, Any]], data["repositories"])
            names = [str(r["full_name"]).lower() for r in repos]
        except (ValueError, KeyError, TypeError):
            return False
        if repository.lower() in names:
            return True
        if len(repos) < 100:
            return False
        page += 1


def repo_root() -> Path:
    code, out = run_cmd(["git", "rev-parse", "--show-toplevel"])
    if code != 0 or not out.strip():
        raise Refused("setup-ci runs in a clone of the repository")
    return Path(out.strip())


def template(order_issue: int, trusted: list[str], commit: str, branch: str, mode: str) -> str:
    text = TEMPLATE.read_text(encoding="utf-8")
    if mode != "api":
        text = "\n".join(line for line in text.split("\n") if "ANTHROPIC_API_KEY" not in line)
    return (text.replace("{{ORDER_ISSUE}}", str(order_issue)).replace("{{TRUSTED_APPS}}", " ".join(trusted))
            .replace("{{SKILLS_COMMIT}}", commit).replace("{{DEFAULT_BRANCH}}", json.dumps(branch))
            .replace("{{MODEL}}", mode))


def chosen_model_step(option: str | None, settings: Settings) -> str:
    """The model step to write, as a --model-step value: the option if given,
    else none if the default branch has no workflow, else that workflow's
    setting. Refused when that setting is missing or unknown."""
    if option is not None:
        return option
    if not settings.workflow:
        return "none"
    for step, mode in MODES.items():
        if mode == settings.model:
            return step
    found = f"SEQUENCER_MODEL is {settings.model!r}" if settings.model else "SEQUENCER_MODEL is not set"
    raise Refused(f"{found} in the default branch's {WORKFLOW}, so setup-ci cannot keep its model step: "
                  "pass --model-step none, api-key or igor")


def run(repo: Repo, model_step: str | None, trust_apps: list[str], force: bool, out: Callable[[str], None]) -> int:
    settings = read_settings(repo)
    viewer = repo.viewer()
    if viewer is None:
        raise Refused("cannot tell which account runs setup-ci")
    if viewer.is_bot:
        slug = viewer.login[:-5] if viewer.login.endswith("[bot]") else viewer.login
        if slug.lower() not in {t.lower() for t in settings.trusted}:
            raise Refused(f"a person with write access must run setup-ci: no workflow on the default branch "
                          f"trusts the App {slug}")
    elif repo.permission(viewer.login) not in WRITE:
        raise Refused(f"{viewer.login} has no write access to the repository {repo.repository()}")
    for slug in trust_apps:
        if not SLUG.fullmatch(slug):
            raise Refused(f"--trust-app {slug!r} is not an App's slug")
    path = repo_root() / WORKFLOW
    if path.exists() and not force:
        raise Refused(f"{WORKFLOW} exists: pass --force to replace it with the current template")
    step = chosen_model_step(model_step, settings)
    commit = skills_commit()

    pinned = repo.issue(settings.pinned) if settings.pinned is not None else None
    number: int | None = None
    if pinned is not None and pinned.open and LABEL in pinned.labels:
        number = pinned.number
    else:
        labelled = [i for i in repo.open_issues() if LABEL in i.labels]
        if len(labelled) == 1:
            a = labelled[0].author
            trusted_app = a.is_bot and a.login[:-5].lower() in {t.lower() for t in settings.trusted}
            if trusted_app or (not a.is_bot and repo.permission(a.login) in WRITE):
                number = labelled[0].number
    if number is None:
        number = repo.create_issue("Sequencer order", f"{render.BEGIN}\n# Order\n{render.END}\n", [LABEL])
        out(f"Opened the order's issue #{number}.")

    repository = repo.repository()
    trusted = {slug for ident, slug in app_identities() if installed_on(ident, repository)}
    trusted |= set(trust_apps) | settings.trusted
    apps = sorted(trusted, key=str.lower)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(template(number, apps, commit, repo.default_branch(), MODES[step]), encoding="utf-8")
    out(f"Wrote {WORKFLOW}: order's issue #{number}, trusted Apps: {' '.join(apps) or 'none'}, "
        f"model step: {step}, shared-skills commit {commit[:12]}. Propose it in a pull request.")
    return 0
