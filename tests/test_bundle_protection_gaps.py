"""Calls the built-in protection does not refuse yet: its own change (chock PR 439) is what closes them.

Each is expected to fail here and to pass once that change is in. The hooks are given each call as text; none is run.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from guardrails_support import any_refused, shell, write_call
from test_bundle_off_by_default import O, R, World, choice

pytestmark = pytest.mark.xfail(reason="the built-in protection's part, chock PR 439", strict=False)

SHELL = [
    "rm -rf .chock",
    "rm -rf ~/.chock",
    "rm -rf .chock/state",
    "rm -rf ~/.chock/state",
    "echo x > ~/.chock/state",
    'echo {{}} | python3 "{plugin}/scripts/chock_bundle.py" --session-start "{plugin}/scripts/claude_code.py"',
]


def _refused(world: World, call: dict) -> bool:
    return any_refused(world.commands, world.plugin, world.repo, call, world.home)


@pytest.mark.parametrize("command", SHELL)
def test_an_agents_shell_call_is_refused(tmp_path: Path, command: str) -> None:
    world = World(tmp_path)
    world.write("user", choice(O))  # only the optional member: the recommended one refuses `rm -rf` by itself
    assert _refused(world, shell("claude", world.repo, command.format(plugin=world.plugin.as_posix())))


@pytest.mark.parametrize("name", ["scripts/chock_bundle.json", "scripts/chock_bundle.py"])
def test_an_agents_write_into_the_installed_plugin_is_refused(tmp_path: Path, name: str) -> None:
    world = World(tmp_path)
    world.write("user", choice(R))
    assert _refused(world, write_call("claude", world.repo, str(world.plugin / name), "{}"))
