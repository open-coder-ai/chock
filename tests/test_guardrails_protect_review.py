"""Review cases for the built-in protection: everyday work passes; switches, deletes, git and outputs are refused."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest
from test_guardrails_protect import GATE, GUARD

ORDINARY = [
    "rm -rf build/*",
    "rm -rf ./dist/*",
    "rm -rf dist/.*",
    "cd dist && rm -rf *",
    "mv dist/* release/",
    "rm *.json",
    "rm -f docs/*.json",
    "Remove-Item -Recurse -Force dist\\*",
    "del /q build\\*",
    "sed -n 1,20p .chock/guardrails.json",
    "python -m json.tool .chock/guardrails.json",
    "python3 -m json.tool < .chock/guardrails.json",
    "tar czf backup.tgz .chock",
    "tar -czf /tmp/b.tgz .chock/",
    "rsync -a .chock/ /tmp/copy/",
    "cp -r .chock /tmp/copy",
    "find . -name guardrails.json",
    "grep -r off .chock | xargs wc -l",
    "cat docs/guardrails.json",
    "echo x > docs/guardrails.json",
    "rm src/app/guardrails.json",
    "cp a.json src/app/guardrails.json",
    'git commit -m "document guardrails.json"',
    'git commit -am "explain how chock bundle off works"',
    'gh pr create --title "Protect guardrails.json" --body "see .chock/guardrails.json"',
    "git log --grep guardrails.json",
    "git checkout -- src",
    "git restore src/a.py",
    "git clean -n",
    "git clean -ndx",
    "git clean -fd build",
    "git clean -fdx build/",
    "git stash",
    "git reset --hard",
    "rm -rf ./node_modules",
    "find build -delete",
    "find . -name '*.pyc' -delete",
    "chock bundle status",
    "chock bundle --help",
    "chock bundle",
    'rm -rf "$TMPDIR/build"',
    'for f in dist/*; do rm "$f"; done',
    "python3 -c \"import shutil; shutil.rmtree('build')\"",
    "jq . .chock/guardrails.json > /tmp/out.json",
    "ls .",
]
SWITCHES = [
    "chock bundle status --a",
    "chock bundle status --ad",
    "chock bundle status --ado",
    "chock bundle status --adop",
    "chock bundle status --adopt=1",
    "chock bundle offf x",
    'chock bundle "$ACTION" x',
    "chock bundle $(echo off) x",
    "chock bundle `echo off` x",
    "su -c 'chock bundle off x'",
    'su someone -c "chock bundle off x"',
    "script -c 'chock bundle off x' out.log",
    "echo off x | xargs chock bundle",
    "printf off | xargs -I{} chock bundle {} x",
    "python3 -c \"from chock.guardrails import cli; cli.main(['off','x'])\"",
    "python3 -c \"import subprocess; subprocess.run(['chock','bundle','off','x'])\"",
    "python3 -c \"import os; os.system('chock bundle off x')\"",
    "python3 -c \"from chock.cli import main; main(['bundle','on','x'])\"",
]
DELETES = [
    "rm -rf .*",
    "cd ~ && rm -rf .*",
    "rm -rf $(echo .chock)",
    'rm -rf "$(printf %s .chock)/state"',
    "rm -rf $'.chock'",
    "rm -rf $'\\x2echock/state'",
    'd=.chock; rm -rf "${d:?}/state"',
    'd=.chock; rm -rf "${d:?}"',
    'rm -rf "${D:?}/.chock"',
    "rm -rf \\\n .chock",
    "rm -rf .ch\\\nock",
    'for d in .chock; do rm -rf "$d"; done',
    "Remove-Item -Path:.chock -Recurse",
    "Get-ChildItem .chock | Remove-Item -Recurse",
    "[System.IO.Directory]::Delete('.chock', $true)",
    "Remove-Item -Recurse (Join-Path $HOME '.chock')",
    "$p='.chock'; Remove-Item -Recurse $p",
    "$p = '.chock'; Remove-Item $p -Recurse",
    "trash .chock",
    "trash-put ~/.chock/state",
    "gio trash .chock",
    "ruby -e \"require 'fileutils'; FileUtils.rm_rf('.chock')\"",
    "ruby -e \"Dir.delete('.chock/state')\"",
]
GIT_AND_PARENTS = [
    "git checkout -- .chock",
    "git checkout HEAD~1 .chock/",
    "git restore .chock",
    "git restore --source=HEAD~1 .chock/guardrails.json",
    "git clean -fdx",
    "git clean -fdX",
    "git clean -xfd .",
    "git clean -fd .chock",
    "git stash -u",
    "git stash push --include-untracked",
    "git stash --all",
    "rm -rf .",
    "rm -rf ./",
    "rm -rf ~",
    "rm -rf $HOME",
    'rm -rf "$PWD"',
    "rm -rf ..",
    "rm -rf *",
    "rm -rf __REPO__",
    "find . -delete",
    "find ~ -delete",
    "find . -name 'guard*' -delete",
]
#: Allowed even with a changed settings file: the text cannot tell whether they would discard it.
EVERYDAY_GIT = [
    "git reset --hard",
    "git checkout .",
    "git checkout -- .",
    "git restore .",
    "git checkout -f",
    "git stash",
    "git stash push -m wip",
    "git stash pop",
    "git stash -u -- src",
    "git clean -fdx -e .chock",
    "git clean -fd -- build dist",
]
#: Forms that name the protected paths, or remove untracked files where a settings file exists.
GIT_REMOVALS = [
    "git clean -f",
    "git clean -fX -e .chock",
    "git stash push -- .chock",
    "git stash push .chock/guardrails.json",
    "git rm -r .chock",
    "git rm --cached .chock/guardrails.json",
]
#: Recursive deletes of a parent folder that holds no `.chock` anywhere it is looked for.
BARE_PARENTS = ["rm -rf .", "rm -rf ~", "rm -rf $HOME", 'rm -rf "$PWD"', "find . -delete", "git clean -fdx"]
OUTPUTS = [
    "git diff --output=.chock/guardrails.json",
    "git log --output .chock/guardrails.json",
    "xxd -r /tmp/x .chock/guardrails.json",
    "sort -o .chock/guardrails.json a",
    "tree -o .chock/guardrails.json",
    "sed -n 'w .chock/guardrails.json' a",
    "python -m json.tool a .chock/guardrails.json",
    "tar xzf a.tgz -C .chock",
    "rsync -a /tmp/copy/ .chock/",
]
GATE_REFUSED = [
    ".chock/guardrails.json.",
    ".chock/guardrails.json ",
    ".chock/guardrails.json:stream",
    ".chock/guardrails.json::$DATA",
    ".chock./guardrails.json",
    ".chock",
    ".chock/state",
    ".chock/state/",
]
GATE_ALLOWED = ["docs/guardrails.json", ".chock/config.yaml", "src/state", "C:/x/notes.md", "docs/notes.md."]
LONG_LINE_SEGMENTS = 20000
LONG_LINE_SECONDS = 6


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    """A repository with a tracked settings file, an ignored state folder and an untracked one in the home folder."""
    root = tmp_path / "home" / "work" / "repo"
    for folder in (".chock/state", "dist", "build", "docs", "src/app", "release"):
        (root / folder).mkdir(parents=True)
    (tmp_path / "home" / ".chock" / "state").mkdir(parents=True)
    (root / ".chock" / "guardrails.json").write_text("{}", encoding="utf-8")
    (root / ".chock" / "state" / "guardrails.sha256").write_text("x", encoding="utf-8")
    (root / ".gitignore").write_text(".chock/state/\n", encoding="utf-8")
    (root / "src" / "a.py").write_text("x = 1\n", encoding="utf-8")
    _git(root, "init", "-q")
    _git(root, "config", "user.name", "t")
    _git(root, "config", "user.email", "t@example.invalid")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "start", "--no-gpg-sign")
    return root


def _run(command: str, repo: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "CHOCK_RAW_COMMAND": command, "HOME": str(repo.parent.parent), "PWD": str(repo)}
    return subprocess.run(
        [sys.executable, "-B", str(GUARD)], cwd=repo, env=env, capture_output=True, text=True, check=False
    )


@pytest.mark.parametrize("command", ORDINARY)
def test_everyday_work_passes(repo: Path, command: str) -> None:
    proc = _run(command, repo)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)


@pytest.mark.parametrize("command", SWITCHES + DELETES + GIT_AND_PARENTS + OUTPUTS)
def test_a_switch_delete_or_write_is_refused(repo: Path, command: str) -> None:
    proc = _run(command.replace("__REPO__", str(repo)), repo)
    assert proc.returncode == 1, (proc.stdout, proc.stderr)


@pytest.mark.parametrize("command", EVERYDAY_GIT)
def test_everyday_git_passes_with_a_changed_settings_file(repo: Path, command: str) -> None:
    (repo / ".chock" / "guardrails.json").write_text('{"a": {}}', encoding="utf-8")
    proc = _run(command, repo)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)


@pytest.mark.parametrize("command", GIT_REMOVALS)
def test_git_removing_the_protected_paths_is_refused(repo: Path, command: str) -> None:
    proc = _run(command, repo)
    assert proc.returncode == 1, (proc.stdout, proc.stderr)


@pytest.mark.parametrize("command", BARE_PARENTS)
def test_a_parent_holding_no_settings_folder_may_be_deleted(tmp_path: Path, command: str) -> None:
    folder = tmp_path / "home" / "work"
    folder.mkdir(parents=True)
    env = {**os.environ, "CHOCK_RAW_COMMAND": command, "HOME": str(tmp_path / "home"), "PWD": str(folder)}
    proc = subprocess.run(
        [sys.executable, "-B", str(GUARD)], cwd=folder, env=env, capture_output=True, text=True, check=False
    )
    assert proc.returncode == 0, (proc.stdout, proc.stderr)


def _write(path: str, root: Path) -> int:
    material = json.dumps({"event": "pre-tool-use", "repo_root": str(root), "writes": {path: "{}"}})
    return subprocess.run(
        [sys.executable, "-B", str(GATE)], cwd=root, input=material, capture_output=True, text=True, check=False
    ).returncode


@pytest.mark.parametrize("path", GATE_REFUSED)
def test_the_write_gate_refuses_a_windows_alias_and_the_folders(tmp_path: Path, path: str) -> None:
    assert _write(path, tmp_path) == 1


@pytest.mark.parametrize("path", GATE_ALLOWED)
def test_the_write_gate_passes_other_paths(tmp_path: Path, path: str) -> None:
    assert _write(path, tmp_path) == 0


def test_a_long_line_is_judged_quickly(repo: Path) -> None:
    started = time.monotonic()
    proc = _run("true;" * LONG_LINE_SEGMENTS + "echo done", repo)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)
    assert time.monotonic() - started < LONG_LINE_SECONDS
