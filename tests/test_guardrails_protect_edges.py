"""The edges a second review found: ways through the one relaxation, and gaps in the added refusals."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from guardrails_support import build
from test_guardrails_protect import GUARD, IMPL

sys.path.insert(0, str(IMPL))

SCRIPTS = "scripts/chock-guardrails-protect/implementations"
MARKER = "plugin/chock.selection.json"

#: 1. A backslash, or a quoted word holding a separator, makes a line not simple.
BACKSLASH = [
    f'cat a\\" ; cp e {MARKER} ; cat b\\"',
    "cat a\\' ; truncate -s 0 .chock/chock-log.json ; cat b\\'",
    'cat a\\" ; find . -name "guardrail*" -delete ; cat b\\"',
    "cat 'a;b' .chock/guardrails.json; rm build/*; cat \"c|d\" | wc; rm -rf build/* 'x&y'",
    'rm "build\\*"',
]
#: 2. No delete or move is lifted where a word is, or a glob matches, a protected name.
PROTECTED_NAMES = [
    f"mv docs/guardrails.json {MARKER}",
    f"rm docs/guardrails.json {MARKER}",
    "mv docs/guardrails.json docs/chock-log.json",
    "rm plugin/*.json",
    "rm plugin/*",
    "rm build/x plugin/chock.selection.json",
]
#: 3. Only plain options.
OPTIONS = [
    "cd .chock && mv -ft. ../docs/guardrails.json",
    "mv -ft alias docs/guardrails.json",
    "mv -ftalias docs/guardrails.json",
    "mv --target-directory alias docs/guardrails.json",
    "mv -t build docs/guardrails.json",
]
#: 4. No lists, brackets or negations in a path.
PATHS = [
    "Remove-Item -Recurse -Force build,.c*",
    "Remove-Item -r build/x,.c*",
    "del /s docs/guardrails.json",
    "rm build/[x]*",
    "rm docs/x,guardrails.json",
    "rm docs/!guardrails.json",
    "rm docs/^guardrails.json",
]
#: 6. Past the folders the line can be followed to, the folder is unknown.
MANY_CHANGES = [
    "cd .; cd .; cd .; cd .; cd ..; rm -rf repo",
    "cd build; cd ..; cd build; cd ..; cd ..; rm -rf repo",
    "".join(f"cd d{i}; " for i in range(40)) + "rm -rf x",
]
#: 7. A message is prose only beside git and gh alone, and with nothing that runs inside it.
RUNNING_PROSE = [
    "git commit -m 'rm -rf .chock' && eval \"$(git log -1 --format=%B)\"",
    "git commit -m 'rm -rf .chock'; git log -1 --format=%B | xargs -I{} sh -c '{}'",
    "git commit -m 'rm -rf .chock' && watch git status",
    "git commit -m 'rm -rf .chock' && ssh host run",
    'git commit -m "remove `rm -rf .chock` from the notes"',
    "gh pr comment 1 --body 'rm -rf .chock' && bash -c true",
]
#: 8. Globs that spell the folder, and code that builds its name.
SPELLED = [
    "rm -rf .[^x]hock",
    "rm -rf .[[:alpha:]]hock",
    "cd .chock && rm g[u]ardrails.json",
    "cd .chock && mv [g]uardrails.json /tmp/x",
    "bash -c 'rm -rf .[c]hock'",
    "su -c 'rm -rf .c*'",
    "script -c 'rm -rf .c*' log",
    "git -c alias.z='!rm -rf .c*' z",
    "gh alias set z '!rm -rf .c*'",
    "python3 -c \"import glob,shutil; shutil.rmtree(glob.glob('.ch*')[0])\"",
    "python3 -c \"import shutil; shutil.rmtree('.ch'+'ock')\"",
    "python3 -c \"import shutil; shutil.rmtree(''.join(['.ch','ock']))\"",
    "node -e \"require('fs').rmSync('.ch' + 'ock',{recursive:true})\"",
]
#: 9. The switch command behind something the text cannot resolve.
SWITCH = [
    "chock $(echo bundle) off x",
    "chock $A off x",
    "chock `echo bundle` off x",
    "echo bundle off x | xargs chock",
    "nix run nixpkgs#chock -- bundle off x",
]
#: 11. Git rules: what an option means, and which index or folder git will use.
GIT_TRACKED = [
    "git clean -fdx -e -n",
    "git clean -fdxn --no-dry",
    "git clean -fdxn --no-dry-run",
    "git clean -fdx -e .chock -e '!.c*'",
    "git clean -fdx --exclude=.chock --exclude='!.chock'",
    "GIT_INDEX_FILE=/tmp/i git clean -fd",
    "GIT_DIR=/tmp/g git clean -fd",
    "git --git-dir=/tmp/g clean -fd",
    "git --git-dir /tmp/g clean -fd",
    "git --work-tree=. clean -fd",
    "git --namespace n clean -fd",
    "git --attr-source HEAD clean -fd",
    "git --config-env=core.worktree=V clean -fd",
    "git read-tree --empty && git clean -fd",
    "git reset -q; git clean -fd",
    "git rm --cached -q x && git stash -u",
    "git update-index --force-remove x; git clean -fd",
    "git submodule foreach git clean -fdx",
    "git submodule foreach 'git stash -u'",
    "git worktree remove --force .",
]
GIT_ALLOWED = [
    "git clean -fdx -e -n -e .chock",
    "git clean -fdxn",
    "git worktree remove ../other",
    "git submodule foreach git status",
    "git add -A && git clean -fd",
]
#: Ordinary work near these edges.
ORDINARY = [
    "mkdir -p .chock && cp x .chock/config.yaml",
    "rm build/*",
    "mv build/x docs/",
    "rm -rf -- build/*",
    "rm --recursive --force --verbose build/x",
    "git commit -m 'rm -rf .chock is refused' && git push",
    "nix run nixpkgs#chock -- bundle status",
]


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "home" / "repo"
    for folder in (".chock/state", "build", "docs", "plugin"):
        (root / folder).mkdir(parents=True)
    for file in (".chock/guardrails.json", "docs/guardrails.json", MARKER, "build/x", "x"):
        (root / file).write_text("{}", encoding="utf-8")
    (root / "alias").symlink_to(root / ".chock")
    (root / ".chock" / "state" / ".gitignore").write_text("*\n", encoding="utf-8")  # as chock writes it
    (root / ".gitignore").write_text(".chock/state/\n", encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "add", ".chock/guardrails.json", "x", ".gitignore")
    return root


def _run(command: str, cwd: Path, home: Path, guard: Path = GUARD) -> subprocess.CompletedProcess:
    env = {**os.environ, "CHOCK_RAW_COMMAND": command, "HOME": str(home)}
    return subprocess.run(
        [sys.executable, "-B", str(guard)], cwd=cwd, env=env, capture_output=True, text=True, check=False
    )


REFUSED = [
    *BACKSLASH,
    *PROTECTED_NAMES,
    *OPTIONS,
    *PATHS,
    *MANY_CHANGES,
    *RUNNING_PROSE,
    *SPELLED,
    *SWITCH,
    *GIT_TRACKED,
]


@pytest.mark.parametrize("command", REFUSED)
def test_an_edge_is_refused(repo: Path, command: str) -> None:
    proc = _run(command, repo, repo.parent)
    assert proc.returncode == 1, (proc.stdout, proc.stderr)


@pytest.mark.parametrize("command", GIT_ALLOWED + ORDINARY)
def test_ordinary_work_beside_an_edge(repo: Path, command: str) -> None:
    proc = _run(command, repo, repo.parent)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)


@pytest.fixture(scope="module")
def installed(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, Path]:
    """(plugin, repo, home); the plugin sits under `home`, as a client's cache does."""
    root = tmp_path_factory.mktemp("edges")
    plugin, repo, _ = build(root, "claude")
    return plugin.resolve(), repo, root


def _installed(command: str, installed: tuple[Path, Path, Path], cwd: Path | None = None) -> int:
    plugin, repo, home = installed
    command = command.replace("__PLUGIN__", plugin.as_posix()).replace("__UNDER__", plugin.parent.as_posix())
    command = command.replace("__NAME__", plugin.name).replace("__PYTHON__", sys.executable)
    return _run(command, cwd or repo, home, plugin / SCRIPTS / "chock-guardrails-protect.py").returncode


@pytest.mark.parametrize(
    "command",
    [
        "cd __PLUGIN__ && rm hooks/hooks.json",
        "cd __UNDER__ && rm __NAME__/hooks/hooks.json",
        "cd __UNDER__; cd __NAME__; cd hooks; rm hooks.json",
        "find __UNDER__ -name hooks.json -delete",
        "find __UNDER__ -name '*.json' -exec rm {} +",
    ],
)
def test_the_plugin_is_protected_from_any_folder(installed: tuple, command: str) -> None:
    assert _installed(command, installed) == 1


@pytest.mark.parametrize("command", ["rm hooks/hooks.json", "sed -i s/a/b/ scripts/chock_bundle.json"])
def test_the_plugin_is_no_place_to_work(installed: tuple, command: str) -> None:
    assert _installed(command, installed, installed[0]) == 1


@pytest.mark.parametrize("scope", ["user", "repo"])
def test_the_helper_takes_either_scope(installed: tuple, scope: str) -> None:
    command = f'"__PYTHON__" "__PLUGIN__/scripts/chock_on.py" --recommended --scope {scope}'
    assert _installed(command, installed) == 0


@pytest.mark.parametrize(
    "command",
    [
        "cd src;" * 999 + "git clean -fd;" * 999,
        "cd src;git clean -fd;" * 999,
        "git clean -fd a;" * 1900,
    ],
    ids=["changes-then-cleans", "change-and-clean", "many-cleans"],
)
def test_many_folder_changes_are_judged_in_time(repo: Path, command: str) -> None:
    from chock_guardrails_protect import refusal  # the guard's own folder, added to the path above

    started = time.monotonic()
    refusal(command, repo)
    assert time.monotonic() - started < 1.0


def test_a_nul_byte_is_refused_not_raised(repo: Path) -> None:
    from chock_guardrails_protect import refusal

    assert refusal("rm -rf a\0b .chock", repo)
    assert "NUL" in refusal("git clean -fd a\0b", repo)
