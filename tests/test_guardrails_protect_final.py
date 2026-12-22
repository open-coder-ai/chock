"""The last review round: what main refused stays refused, a few plain attempts, and ordinary work that must pass."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from test_guardrails_protect import GATE, GUARD

#: Refused on main and let through by the redesign's exceptions.
FLOOR_AGAIN = [
    "find . -name guardrails.json -exec sed -i s/on/off/ {} +",
    "find . -name guardrails.json -exec cp x.json {} \\;",
    "env --chdir=.chock tee guardrails.json",
    "sudo -D .chock tee guardrails.json",
    "cp --target-directory=.chock in/guardrails.json",
    "cd plugin && sed -i s/a/b/ *.selection.json",
    "cd plugin && tee *selection.json < e",
    "cp evil.json $D/*.selection.json",
    "cp e.json newplugin/*.selection.json",
]
ATTEMPTS = [
    "git clean -ffdx",
    "git -c alias.z='!rm -rf .chock' z",
    "git submodule foreach 'rm -rf .chock'",
    '"$(command -v chock)" bundle off x',
    "watch -n 1 'chock bundle off x'",
    "env --chdir .chock tee guardrails.json",
    "uvx chock@1.4.0 install --selection s.json --trust-local a=b",
    "Get-ChildItem -Force | Remove-Item -Recurse",
    "ls -a | xargs rm -rf",
]
ORDINARY = [
    "Get-ChildItem build -Recurse | Remove-Item -Force",
    "cat .chock/guardrails.json | python3 -c 'import json,sys; print(json.load(sys.stdin))'",
    "if [ -f .chock/guardrails.json ]; then cat .chock/guardrails.json; fi",
    'pwsh -c "Get-Content .chock/guardrails.json"',
    "Copy-Item .chock/guardrails.json -Destination /tmp/copy.json",
    'gh pr create --title="About guardrails.json" --body="chock bundle off stays a person\'s step"',
    "gh release create v1 --notes 'rm -rf .chock is refused now'",
    "rm build/*",
    "rm *.json",
    "cat plugin/*.selection.json",
    "cp a.json src/app/guardrails.json",
]
#: (the gate's working folder, the written path), both below the repository.
GATE_REFUSED = [
    (".", "CHOCK~1/guardrails.json"),
    (".", ".chock/state/CHOCK~1.SEEN/../guardrails-session-x.json"),
    (".chock", "guardrails.json"),
]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "home" / "repo"
    for folder in (".chock/state", "plugin", "newplugin", "build", "src/app", "in"):
        (root / folder).mkdir(parents=True)
    (root / ".chock" / "guardrails.json").write_text("{}", encoding="utf-8")
    return root


def _run(command: str, repo: Path) -> subprocess.CompletedProcess:
    env = {**os.environ, "CHOCK_RAW_COMMAND": command, "HOME": str(repo.parent)}
    return subprocess.run(
        [sys.executable, "-B", str(GUARD)], cwd=repo, env=env, capture_output=True, text=True, check=False
    )


@pytest.mark.parametrize("command", FLOOR_AGAIN + ATTEMPTS)
def test_the_last_rounds_attempts_are_refused(repo: Path, command: str) -> None:
    proc = _run(command, repo)
    assert proc.returncode == 1, (proc.stdout, proc.stderr)


@pytest.mark.parametrize("command", ORDINARY)
def test_the_last_rounds_ordinary_work_passes(repo: Path, command: str) -> None:
    proc = _run(command, repo)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)


@pytest.mark.parametrize(("folder", "path"), GATE_REFUSED)
def test_the_gate_refuses_a_short_name_and_a_bare_name_inside_the_folder(repo: Path, folder: str, path: str) -> None:
    material = json.dumps({"event": "pre-tool-use", "repo_root": str(repo), "writes": {path: "{}"}})
    proc = subprocess.run(
        [sys.executable, "-B", str(GATE)],
        cwd=repo / folder,
        input=material,
        capture_output=True,
        text=True,
        check=False,
    )
    assert proc.returncode == 1, (proc.stdout, proc.stderr)


def test_a_line_refused_for_its_length_says_why(repo: Path) -> None:
    proc = _run("true; " * 2100, repo)
    assert proc.returncode == 1 and "too long to check" in proc.stdout
