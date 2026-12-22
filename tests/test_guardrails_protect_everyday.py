"""Everyday work the added refusals must not stop, and what they must still stop beside it."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from guardrails_support import build
from test_guardrails_protect import GUARD, IMPL

from chock.guardrails import toggle

sys.path.insert(0, str(IMPL))

SETTINGS = ".chock/guardrails.json"
SCRIPTS = "scripts/chock-guardrails-protect/implementations"

#: 1. In a repository with no `.chock` folder, every form of clean and stash.
NO_FOLDER = [
    "git clean -fd",
    "git clean -fdx",
    "git clean -fdX",
    "git clean -f .",
    "git stash -u",
    "git stash --all",
    "git stash push --include-untracked",
]
#: 1. The settings file is tracked: a clean or stash of untracked files cannot take it.
TRACKED_ALLOWED = [
    "git clean -f",
    "git clean -fd",
    "git stash -u",
    "git stash push --include-untracked",
    "git clean -fdx -e .chock",
    "git clean -fdx -e.chock",
    "git clean -fdx -e .chock/",
    "git clean -fdx -e '.chock'",
    "git clean -fdx --exclude=.chock",
    "git clean -fdx --exclude .chock/",
    "git clean -fdxe .chock",
    "git clean -fd src",
    "git clean -fdx dist build",
    "git clean -fdx build/",
    "git stash -u -- src",
    "git stash --all -- src",
    "git -C src clean -fd",
    "cd src && git clean -fd",
]
TRACKED_REFUSED = [
    "git clean -fdx",
    "git clean -fdX",
    "git clean -fdX -e .chock",
    "git clean -fdx -e .chock/log",
    "git clean -fdx .",
    "git clean -fdx src .chock",
    "git clean -fdx src/../.chock",
    "git stash --all",
    'cd "$D" && git clean -fd',
    'git -C "$D" clean -f',
    "git clean -fdx $DIRS",
]
UNTRACKED_REFUSED = [
    "git clean -f",
    "git clean -fd",
    "git stash -u",
    "git stash push --include-untracked",
    "cd src && cd .. && git clean -fd",
]
UNTRACKED_ALLOWED = ["git clean -fd src", "git clean -fdx -e .chock", "git clean -n", "git stash"]

#: 2. Only the folder, the settings file and `state/` are this guard's.
OTHER_CONTENT = [
    "cp -r .chock/policies /tmp/p",
    "rm .chock/policies/x/manifest.yaml",
    "rm -r .chock/compiled",
    "sed -i s/a/b/ .chock/config.yaml",
    "rm .chock/log/old.log",
    "touch .chock/notes.txt",
    "rm .chock/*.yaml",
    "cat <<'EOF' > .chock/policies/x/notes.md\ntext\nEOF",
]
THE_THREE = [
    "rm -r .chock",
    "mv .chock /tmp/gone",
    "rm -r .chock/state",
    "rm .chock/state/x.seen",
    "rm .chock/policies/../state/x.seen",
    "rm .chock/s*/x",
    "rm .chock/*",
    "rm -r .c*",
    "sed -i s/a/b/ .chock/guardrails.json",
    "truncate -s 0 .chock/g*",
    "python3 -c \"import shutil; shutil.rmtree('.chock')\"",
]

#: 3. A name in a message is prose; in text that runs, it is a command.
PROSE = [
    "git commit -am 'stop rm -rf .chock/state from passing' && git push",
    "git commit -m 'remove `rm -rf .chock` from the notes'",
    "git tag -a v1 --message='refuses chock bundle off x'",
    "gh pr comment 439 --body 'it now refuses rm -rf .chock'",
    'gh pr create --title "guard .chock/state" --body "rm -r .chock is refused"',
]
RUN_TEXT = [
    "echo 'rm -rf .chock' | sh",
    'git commit -m "$(rm -rf .chock)"',
    "gh pr comment 439 --body 'rm -rf .chock' | bash",
    "bash -c 'rm -rf .chock'",
    "python3 - <<'EOF'\nimport shutil; shutil.rmtree('.chock')\nEOF",
]

#: 4. Pure filters after a pipe, and a fetch before a read.
FILTERS = [
    "jq . .chock/guardrails.json | sort",
    "cat .chock/guardrails.json | cut -c1-80",
    "cat .chock/guardrails.json | sort | uniq -c | column -t",
    "cat .chock/guardrails.json | tr a b | nl | wc -l",
    "git fetch && git diff origin/main -- .chock/guardrails.json | head",
]
NOT_FILTERS = [
    "cat .chock/guardrails.json | tee .chock/guardrails.json",
    "cat x | sort -o .chock/guardrails.json",
    "cat x | uniq - .chock/guardrails.json",
    "git fetch --upload-pack='rm -rf .chock' origin",
]

#: 5a. A shell option changes what a glob reaches.
SHELL_OPTIONS = [
    "shopt -s dotglob; rm -rf ./*",
    "shopt -s dotglob && rm -rf ./*k",
    "shopt -s globstar; rm -rf ./**",
    "shopt -s nullglob; rm build/*",
    "set -f; rm build/*",
    "setopt dotglob; rm -rf ./*k",
    "unsetopt nomatch; rm build/*",
    "GLOBIGNORE=x; rm -rf ./*k",
]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


def _repo(root: Path, *, settings: str) -> Path:
    for folder in ("src", "dist", "build"):
        (root / folder).mkdir(parents=True)
    _git(root, "init", "-q")
    (root / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    if settings != "none":
        (root / ".chock" / "state").mkdir(parents=True)
        (root / SETTINGS).write_text("{}", encoding="utf-8")
        (root / ".chock" / "state" / ".gitignore").write_text("*\n", encoding="utf-8")  # as chock writes it
        (root / ".gitignore").write_text(".chock/state/\n", encoding="utf-8")
    _git(root, "add", "src", *([".gitignore"] if settings != "none" else []))
    if settings == "tracked":
        _git(root, "add", SETTINGS)
    return root


def _run(command: str, cwd: Path, home: Path, guard: Path = GUARD) -> int:
    env = {**os.environ, "CHOCK_RAW_COMMAND": command, "HOME": str(home)}
    return subprocess.run(
        [sys.executable, "-B", str(guard)], cwd=cwd, env=env, capture_output=True, text=True, check=False
    ).returncode


@pytest.mark.parametrize("command", NO_FOLDER)
def test_a_repository_without_a_settings_folder_cleans_freely(tmp_path: Path, command: str) -> None:
    repo = _repo(tmp_path / "home" / "repo", settings="none")
    (tmp_path / "home" / ".chock" / "state").mkdir(parents=True)
    assert _run(command, repo, tmp_path / "home") == 0


@pytest.mark.parametrize(
    ("command", "settings", "code"),
    [(c, "tracked", 0) for c in TRACKED_ALLOWED]
    + [(c, "tracked", 1) for c in TRACKED_REFUSED]
    + [(c, "untracked", 1) for c in UNTRACKED_REFUSED]
    + [(c, "untracked", 0) for c in UNTRACKED_ALLOWED],
)
def test_a_clean_or_stash_is_judged_by_what_it_can_take(tmp_path: Path, command: str, settings: str, code: int) -> None:
    repo = _repo(tmp_path / "home" / "repo", settings=settings)
    assert _run(command, repo, tmp_path / "home") == code


@pytest.fixture
def project(tmp_path: Path) -> Path:
    root = _repo(tmp_path / "home" / "repo", settings="tracked")
    for folder in (".chock/policies/x", ".chock/compiled", ".chock/log"):
        (root / folder).mkdir(parents=True)
    return root


@pytest.mark.parametrize("command", OTHER_CONTENT + PROSE + FILTERS)
def test_everyday_work_beside_the_protected_things(project: Path, command: str) -> None:
    assert _run(command, project, project.parent) == 0


@pytest.mark.parametrize("command", THE_THREE + RUN_TEXT + NOT_FILTERS + SHELL_OPTIONS)
def test_what_stays_refused_beside_it(project: Path, command: str) -> None:
    assert _run(command, project, project.parent) == 1


@pytest.fixture(scope="module")
def installed(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, Path, str]:
    """(plugin, repo, home, the helper command the session-start notice prints)."""
    root = tmp_path_factory.mktemp("notice")
    plugin, repo, _ = build(root, "claude")
    plugin = plugin.resolve()
    home = root / "home"
    home.mkdir()
    with pytest.MonkeyPatch.context() as patched:
        patched.setattr(toggle, "__file__", str(plugin / "scripts" / "chock_bundle.py"))
        patched.setenv("HOME", str(home))
        members = toggle.choice.listing(plugin / "scripts" / toggle.choice.MEMBERS_NAME)
        text = toggle.notice(members, set(), toggle.choice.chosen([repo], members))
    printed = next(line for line in text.splitlines() if "the agent runs: " in line).split("the agent runs: ")[1]
    (plugin.parent / "helper.py").symlink_to(plugin / "scripts" / "chock_on.py")
    (plugin.parent / "plugin-link").symlink_to(plugin)
    return plugin, repo, home, printed.replace("<policy-id>", "demo-shell-guard")


def _installed(command: str, installed: tuple[Path, Path, Path, str]) -> int:
    plugin, repo, home, _ = installed
    return _run(command, repo, home, plugin / SCRIPTS / "chock-guardrails-protect.py")


@pytest.mark.parametrize("tail", ["", " --scope repo"])
def test_the_helper_command_the_notice_prints_runs(installed: tuple, tail: str) -> None:
    assert _installed(installed[3] + tail, installed) == 0


@pytest.mark.parametrize(
    "change",
    [
        lambda c, p: c + " --help",
        lambda c, p: c + " x > out",
        lambda c, p: c + "\nchock bundle off x",
        lambda c, p: c.replace("chock_on.py", "chock_bundle.py"),
        lambda c, p: c.replace(sys.executable, "/tmp/python3"),
        lambda c, p: c.replace(str(p), "$CLAUDE_PLUGIN_ROOT"),
        lambda c, p: c.replace(str(p / "scripts" / "chock_on.py"), str(p.parent / "helper.py")),
        lambda c, p: c.replace(str(p), str(p.parent / "plugin-link")),
    ],
    ids=["help", "redirect", "second-line", "other-script", "other-python", "variable", "link", "folder"],
)
def test_any_other_run_under_the_plugin_is_refused(installed: tuple, change) -> None:
    plugin, _, _, printed = installed
    command = change(printed, plugin)
    assert command != printed
    assert _installed(command, installed) == 1


WINDOWS_PLUGIN = "C:/Users/A Person/plugins (x86)/demo"
WINDOWS_PYTHON = "C:\\Program Files\\Python312\\python.exe"
WINDOWS_HELPER = "C:\\Users\\A Person\\plugins (x86)\\demo\\scripts\\chock_on.py"


@pytest.mark.parametrize(
    ("command", "adds"),
    [
        (f'"{WINDOWS_PYTHON}" "{WINDOWS_HELPER}" --recommended', True),
        (f'& "{WINDOWS_PYTHON}" "{WINDOWS_HELPER}" a-b c --scope repo', True),
        (f'"{WINDOWS_PYTHON}" "{WINDOWS_HELPER}" --recommended; del x', False),
        (f'"C:\\Temp\\python.exe" "{WINDOWS_HELPER}" --recommended', False),
        (f'"{WINDOWS_PYTHON}" "{WINDOWS_HELPER.replace("chock_on", "chock_bundle")}" x', False),
    ],
)
def test_the_printed_command_with_windows_paths(command: str, *, adds: bool) -> None:
    from chock_guardrails_protect.helper import adds_only  # the guard's own folder, added to the path above

    assert adds_only(command, [WINDOWS_PLUGIN], WINDOWS_PYTHON) is adds
