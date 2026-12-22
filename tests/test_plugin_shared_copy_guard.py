"""The built-in guard of a merged plugin refuses an agent's change to a shared file and to a member's stub."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from bundle_fixtures import hook_commands, project
from guardrails_support import any_refused, shell, write_call
from test_plugin_shared_copy import SHARED, _build, _members

CHANGES = ("rm {path}", "mv {path} /tmp/gone", "echo x > {path}")


@pytest.fixture(scope="module")
def built(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path, Path, list[str], list[Path]]:
    """(plugin, project repo, home, hook commands, every shared file and stub), with no member turned on."""
    root = tmp_path_factory.mktemp("shared-guard")
    plugin = _build(_members(root), root, root / "dist", "claude").resolve()
    hooks = json.loads((plugin / "hooks" / "hooks.json").read_text(encoding="utf-8"))
    shared = sorted((plugin / SHARED).glob("*.py"))
    stubs = sorted(p for p in (plugin / "scripts").rglob("*.py") if "def _chock_shared" in p.read_text("utf-8"))
    home = root / "home"
    home.mkdir()
    return plugin, project(root), home, hook_commands(hooks), [*shared, *stubs]


def test_the_plugin_under_test_holds_shared_files_and_stubs(built: tuple) -> None:
    plugin, *_, targets = built
    found = {p.relative_to(plugin).as_posix() for p in targets}
    assert any(p.startswith(SHARED) for p in found)
    assert {"scripts/demo-write-gate/gate.py", "scripts/demo-guard-rm/parsing.py"} <= found


def test_an_agents_file_tool_write_to_each_is_refused(built: tuple) -> None:
    plugin, repo, home, commands, targets = built
    allowed = [
        p for p in targets if not any_refused(commands, plugin, repo, write_call("claude", repo, str(p), "x"), home)
    ]
    assert not allowed


@pytest.mark.parametrize("change", CHANGES)
def test_an_agents_shell_change_to_each_is_refused(built: tuple, change: str) -> None:
    plugin, repo, home, commands, targets = built
    allowed = [
        p
        for p in targets
        if not any_refused(commands, plugin, repo, shell("claude", repo, change.format(path=p.as_posix())), home)
    ]
    assert not allowed


def test_a_plain_read_of_each_passes(built: tuple) -> None:
    plugin, repo, home, commands, targets = built
    refused = [p for p in targets if any_refused(commands, plugin, repo, shell("claude", repo, f"cat {p}"), home)]
    assert not refused
