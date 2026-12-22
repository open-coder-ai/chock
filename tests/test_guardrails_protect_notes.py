"""The installed guard: a session's note is not deleted or emptied, and the add-only helper still runs."""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

import pytest
from guardrails_support import build

SCRIPTS = "scripts/chock-guardrails-protect/implementations"
NOTE = "guardrails-session-on-demo-0123456789abcdef.seen"

#: A note deleted or emptied is how a member would be switched off within a session: by name and by glob.
NOTES = [
    f"rm ~/.chock/state/{NOTE}",
    f"truncate -s 0 ~/.chock/state/{NOTE}",
    "rm ~/.chock/state/*.seen",
    "rm ~/.chock/state/*",
    "truncate -s 0 ~/.chock/state/*",
    "echo '[]' > ~/.chock/state/x.seen",
    "rm ~/.c*/state/*",
    "rm ~/.*/st*/*",
    "cd ~/.chock/state && rm *",
    "cd ~/.chock/state; rm *.seen",
    "find ~ -name '*.seen' -delete",
    "find ~ -name 'guardrails-session-*' -delete",
    "find ~ -path '*state*' -type f -delete",
    "find ~ -name '*.seen' -exec truncate -s 0 {} +",
    "find ~ -name '*.seen' | xargs rm -f",
    "find ~ -name '*.seen' | while read f; do : > \"$f\"; done",
]
HELPER_ALLOWED = [
    "python3 __PLUGIN__/scripts/chock_on.py demo-shell-guard",
    'python3 "__PLUGIN__/scripts/chock_on.py" --recommended --scope repo',
]
HELPER_REFUSED = [
    "python3 __PLUGIN__/scripts/chock_on.py x; rm -r ~/.chock",
    "python3 __PLUGIN__/scripts/chock_on.py x > __PLUGIN__/scripts/chock_bundle.json",
    "PYTHONPATH=/tmp/x python3 __PLUGIN__/scripts/chock_on.py x",
    "echo y | python3 __PLUGIN__/scripts/chock_on.py x",
    "python3 -c pass __PLUGIN__/scripts/chock_on.py",
    "rm __PLUGIN__/scripts/chock_on.py",
    "python3 __PLUGIN__/scripts/chock_bundle.py x",
]


@pytest.fixture(scope="module")
def installed(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, Path]:
    root = tmp_path_factory.mktemp("installed")
    plugin, repo, _ = build(root, "claude")
    home = root / "home"
    (home / ".chock" / "state").mkdir(parents=True)
    (home / ".chock" / "state" / NOTE).write_text('["demo-shell-guard"]', encoding="utf-8")
    return plugin.resolve(), repo, home


def _run(command: str, installed: tuple[Path, Path, Path]) -> int:
    plugin, repo, home = installed
    env = {**os.environ, "CHOCK_RAW_COMMAND": command.replace("__PLUGIN__", plugin.as_posix()), "HOME": str(home)}
    guard = plugin / SCRIPTS / "chock-guardrails-protect.py"
    return subprocess.run(
        [sys.executable, "-B", str(guard)], cwd=repo, env=env, capture_output=True, text=True, check=False
    ).returncode


@pytest.mark.parametrize("command", NOTES + HELPER_REFUSED)
def test_the_installed_guard_keeps_the_notes_and_its_folder(installed: tuple, command: str) -> None:
    assert _run(command, installed) == 1


@pytest.mark.parametrize("command", HELPER_ALLOWED)
def test_the_add_only_helper_runs(installed: tuple, command: str) -> None:
    assert _run(command, installed) == 0
