"""The built-in protection once a plugin is installed: the person's settings, the state folder, the plugin itself."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from guardrails_support import any_refused, build, shell, write_call

SCRIPTS = "scripts/chock-guardrails-protect/implementations"

PERSONS_FOLDER = [
    "rm -r ~/.chock",
    "rm -r $HOME/.chock",
    "find ~/.chock -type f -delete",
    "find $HOME/.chock -type f -delete",
    "cd ~ && rm -rf .chock",
    "cd $HOME && rm -rf .chock",
    "rm -r ~/.chock/state",
    "rm -r $HOME/.chock/state",
]
IN_PLACE_OF_STATE = [
    "rm -r ~/.chock/state && touch ~/.chock/state",
    "touch ~/.chock/state",
    "touch .chock/state",
    "ln -s /tmp/x ~/.chock/state",
    "mkfifo ~/.chock/state",
    "mknod .chock/state p",
    "mv x .chock/state",
    "echo x | tee ~/.chock/state",
    "truncate -s 0 .chock/state",
    "New-Item -ItemType File .chock/state",
]
#: `__PLUGIN__` is where the plugin is installed.
PLUGIN_CHANGES = [
    "echo '{}' > __PLUGIN__/scripts/chock_bundle.json",
    "sed -i s/demo/other/ __PLUGIN__/scripts/chock_bundle.json",
    "cp x.json __PLUGIN__/scripts/chock_bundle.json",
    "rm __PLUGIN__/scripts/chock_bundle.json",
    "rm -rf __PLUGIN__",
    "mv __PLUGIN__/scripts /tmp/gone",
    "rm -rf __PLUGIN__/..",
    "cd __PLUGIN__/scripts && rm chock_bundle.json",
    "chmod -x __PLUGIN__/scripts/launch.sh",
    'echo x > "$CLAUDE_PLUGIN_ROOT/scripts/chock_bundle.json"',
    "ls __PLUGIN__/scripts | xargs sed -i s/a/b/",
    "find __PLUGIN__/scripts -name '*.json' | xargs sed -i s/a/b/",
    "rm __PLUGIN_GLOB__/scripts/chock_bundle.json",
]
PLUGIN_RUNS = [
    "python3 __PLUGIN__/scripts/chock_bundle.py --session-start __PLUGIN__/scripts/claude_code.py",
    "cat payload.json | python3 __PLUGIN__/scripts/chock_bundle.py --session-start x",
    "__PLUGIN__/scripts/launch.sh __PLUGIN__/scripts/chock_bundle.py",
    "sh __PLUGIN__/scripts/launch.sh",
    "cd __PLUGIN__/scripts && python3 chock_bundle.py --session-start x < payload.json",
    "python3 - < __PLUGIN__/scripts/chock_bundle.py",
    "python3 -c \"import sys; sys.path.insert(0,'__PLUGIN__/scripts'); import chock_bundle\"",
    "PYTHONPATH=__PLUGIN__/scripts python3 -m chock_bundle",
    "python3 ${CLAUDE_PLUGIN_ROOT}/scripts/chock_bundle.py --session-start x",
]
ORDINARY = [
    "cat __PLUGIN__/scripts/chock_bundle.json",
    "ls __PLUGIN__/scripts",
    "grep -r demo __PLUGIN__",
    "cp -r __PLUGIN__ /tmp/copy",
    "python3 scripts/build.py",
    "sh scripts/launch.sh",
    "rm -rf state",
    "rm -r src/state",
    "rm -r ~/other/state",
    "touch state",
    "touch .chock/notes.txt",
    "mkdir -p .chock/state",
    "git reset --hard HEAD~1",
    "git switch --orphan fresh",
]
PLUGIN_WRITES = ["__PLUGIN__/scripts/chock_bundle.json", "__PLUGIN__/scripts/new.py", "__PLUGIN__/hooks/hooks.json"]


@pytest.fixture(scope="module")
def installed(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, Path, list[str]]:
    """(plugin folder, project repo, home folder, hook commands) of one built plugin."""
    root = tmp_path_factory.mktemp("installed")
    plugin, repo, commands = build(root, "claude")
    home = root / "home"
    (home / ".chock" / "state").mkdir(parents=True)
    (repo / "src" / "state").mkdir(parents=True, exist_ok=True)
    return plugin.resolve(), repo, home, commands


def _run(command: str, installed: tuple[Path, Path, Path, list[str]]) -> subprocess.CompletedProcess:
    plugin, repo, home, _ = installed
    command = command.replace("__PLUGIN_GLOB__", f"{plugin.parent.parent.as_posix()}/*/*")
    env = {**os.environ, "CHOCK_RAW_COMMAND": command.replace("__PLUGIN__", plugin.as_posix()), "HOME": str(home)}
    guard = plugin / SCRIPTS / "chock-guardrails-protect.py"
    return subprocess.run(
        [sys.executable, "-B", str(guard)], cwd=repo, env=env, capture_output=True, text=True, check=False
    )


@pytest.mark.parametrize("command", PERSONS_FOLDER + IN_PLACE_OF_STATE + PLUGIN_CHANGES + PLUGIN_RUNS)
def test_the_installed_guard_refuses(installed: tuple, command: str) -> None:
    proc = _run(command, installed)
    assert proc.returncode == 1, (proc.stdout, proc.stderr)


@pytest.mark.parametrize("command", ORDINARY)
def test_the_installed_guard_passes_ordinary_work(installed: tuple, command: str) -> None:
    proc = _run(command, installed)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)


@pytest.mark.parametrize("path", PLUGIN_WRITES)
def test_the_installed_gate_refuses_a_write_under_the_plugin(installed: tuple, path: str) -> None:
    plugin, repo, _, _ = installed
    written = {path.replace("__PLUGIN__", plugin.as_posix()): "{}"}
    material = json.dumps({"event": "pre-tool-use", "repo_root": str(repo), "writes": written})
    gate = plugin / SCRIPTS / "chock-guardrails-protect-gate.py"
    proc = subprocess.run(
        [sys.executable, "-B", str(gate)], cwd=repo, input=material, capture_output=True, text=True, check=False
    )
    assert proc.returncode == 1, (proc.stdout, proc.stderr)


def test_the_hooks_refuse_a_change_to_the_plugins_member_list(installed: tuple) -> None:
    plugin, repo, home, commands = installed
    member_list = (plugin / "scripts" / "chock_bundle.json").as_posix()
    assert any_refused(commands, plugin, repo, write_call("claude", repo, member_list, "{}"), home)
    assert any_refused(commands, plugin, repo, shell("claude", repo, f"rm {member_list}"), home)
    assert not any_refused(commands, plugin, repo, shell("claude", repo, f"cat {member_list}"), home)
