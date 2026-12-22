"""Known wrong refusals: ordinary work the guard refuses, each with its reason. A later improvement fails here."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from guardrails_support import build
from test_guardrails_protect import GUARD

SCRIPTS = "scripts/chock-guardrails-protect/implementations"

#: main's floor: a program that is not a known reader, on a line that names a settings file or folder.
NOT_A_READER = "floor: a settings file or folder named beside a program that is not a known reader"
RUN_TEXT = "floor: a settings file named beside text another program runs (a shell, an interpreter, a substitution)"
NOT_SIMPLE = "floor: a read on a line that is not simple (a variable, a redirection, a loop or a condition)"
ANY_GLOB = "floor: a glob that could match a settings file, where the folder holds `.chock` or the line is not simple"
PROSE = "floor or here-document rule: the name is only text in a message or a document"
UNTRACKED = "added: `git clean` with -x, or removing untracked files with no exclude for `.chock`"
IN_FOLDER = "added: a delete or write inside `.chock`, whatever the file"
PLUGIN_COPY = "added: a program that is not a reader, naming the installed plugin"

WRONG = [
    ("Copy-Item .chock/guardrails.json -Destination /tmp/copy.json", NOT_A_READER),
    ("cp a.json src/app/guardrails.json", NOT_A_READER),
    ("tar czf backup.tgz .chock", NOT_A_READER),
    ("tar -czf /tmp/b.tgz .chock/", NOT_A_READER),
    ("rsync -a .chock/ /tmp/copy/", NOT_A_READER),
    ("cp -r .chock /tmp/copy", NOT_A_READER),
    ("find . -name guardrails.json", NOT_A_READER),
    ("echo x > docs/guardrails.json", NOT_A_READER),
    ("cat .chock/guardrails.json | python3 -c 'import json,sys; print(json.load(sys.stdin))'", RUN_TEXT),
    ('pwsh -c "Get-Content .chock/guardrails.json"', RUN_TEXT),
    ('powershell -c "Get-Content .chock/guardrails.json"', RUN_TEXT),
    ("bash -c 'cat .chock/guardrails.json'", RUN_TEXT),
    ("sh -c 'cat .chock/guardrails.json'", RUN_TEXT),
    ("zsh -c 'cat .chock/guardrails.json'", RUN_TEXT),
    ("dash -c 'cat .chock/guardrails.json'", RUN_TEXT),
    ("bash -c 'gh pr view 1; cat .chock/guardrails.json'", RUN_TEXT),
    ('echo "$(cat .chock/guardrails.json)"', RUN_TEXT),
    ('echo "$(git log -1 -- .chock/guardrails.json)"', RUN_TEXT),
    ("python3 -c \"import json; print(json.load(open('.chock/guardrails.json')))\"", RUN_TEXT),
    ("python -m json.tool .chock/guardrails.json", RUN_TEXT),
    ("python3 -m json.tool < .chock/guardrails.json", RUN_TEXT),
    ("if [ -f .chock/guardrails.json ]; then cat .chock/guardrails.json; fi", NOT_SIMPLE),
    ('cd "$REPO" && cat .chock/guardrails.json', NOT_SIMPLE),
    ('for f in .chock/guardrails.json; do cat "$f"; done', NOT_SIMPLE),
    ("rm *.json", ANY_GLOB),
    ("cd dist && rm -rf *", ANY_GLOB),
    ('for f in dist/*; do rm "$f"; done', ANY_GLOB),
    ('gh pr create --title="About guardrails.json" --body="chock bundle off stays a person\'s step"', PROSE),
    ('gh pr create --title "Protect guardrails.json" --body "see .chock/guardrails.json"', PROSE),
    ("gh release create v1 --notes 'rm -rf .chock is refused now'", PROSE),
    ("git commit -m \"$(cat <<'EOF'\nExplain guardrails.json and chock bundle off\nEOF\n)\"", PROSE),
    (
        "cat <<'EOF' > docs/notes.md\nThe file .chock/guardrails.json switches members; rm -rf .chock removes them.\nEOF",
        PROSE,
    ),
    ("gh pr create --title x --body-file - <<'EOF'\nAbout .chock/guardrails.json\nEOF", PROSE),
    ("git clean -fd build", UNTRACKED),
    ("git clean -fdx build/", UNTRACKED),
    ("git clean -fd -- build dist", UNTRACKED),
    ("git clean -fdx -e .chock", UNTRACKED),
    ("git stash -u -- src", UNTRACKED),
    ("rm .chock/log/old.log", IN_FOLDER),
    ("touch .chock/notes.txt", IN_FOLDER),
    ("grep -r off .chock | xargs wc -l", IN_FOLDER),
]
#: `__PLUGIN__` is where the plugin is installed.
WRONG_INSTALLED = [("cp -r __PLUGIN__ /tmp/copy", PLUGIN_COPY)]


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "home" / "repo"
    for folder in (".chock/state", ".chock/log", "dist", "build", "docs", "src/app", "plugin"):
        (root / folder).mkdir(parents=True)
    (root / ".chock" / "guardrails.json").write_text("{}", encoding="utf-8")
    return root


def _run(guard: Path, command: str, cwd: Path, home: Path) -> int:
    env = {**os.environ, "CHOCK_RAW_COMMAND": command, "HOME": str(home)}
    return subprocess.run(
        [sys.executable, "-B", str(guard)], cwd=cwd, env=env, capture_output=True, text=True, check=False
    ).returncode


@pytest.mark.parametrize(("command", "reason"), WRONG)
def test_a_known_wrong_refusal(repo: Path, command: str, reason: str) -> None:
    assert _run(GUARD, command, repo, repo.parent) == 1, f"now allowed, so drop it from the table ({reason})"


@pytest.mark.parametrize(("command", "reason"), WRONG_INSTALLED)
def test_a_known_wrong_refusal_of_an_installed_plugin(tmp_path: Path, command: str, reason: str) -> None:
    plugin, repo, _ = build(tmp_path, "claude")
    home = tmp_path / "home"
    home.mkdir()
    guard = plugin / SCRIPTS / "chock-guardrails-protect.py"
    refused = _run(guard, command.replace("__PLUGIN__", plugin.resolve().as_posix()), repo, home)
    assert refused == 1, f"now allowed, so drop it from the table ({reason})"
