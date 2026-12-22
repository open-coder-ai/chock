"""A command guard runs in the folder the agent works in, not the folder the client started the hook in."""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml
from conftest import bash_executable, init_repo
from guard_gate_support import BUILDERS, STORES
from plugin_smoke_support import ROOT_VARS, _kind, _payload, hook_entries, verdict

from chock.gate import workspace_root as roots
from chock.resources import package_data_dir

SETTINGS = ".chock/guardrails.json"
PROTECT = "chock-guardrails-protect"
CLIENTS = sorted(BUILDERS)
#: Asks before an `rm` while the tree it stands in holds uncommitted work, and imports a stdlib module by name.
DIRTY_GUARD = """import json
import subprocess
import sys

said = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True, check=False)
if "rm" in sys.argv[1:] and said.stdout.strip():
    print(json.dumps("uncommitted work would be lost"))
    sys.exit(3)
"""


def _project(tmp_path: Path, *, tracked: bool | None = None) -> Path:
    repo = tmp_path / "project"
    repo.mkdir()
    init_repo(repo)
    (repo / "README.md").write_text("hello\n", encoding="utf-8")
    if tracked is not None:
        (repo / ".chock").mkdir()
        (repo / SETTINGS).write_text("{}\n", encoding="utf-8")
    subprocess.run(["git", "add", *(["-A"] if tracked else ["README.md"])], cwd=repo, check=True)
    subprocess.run(["git", "commit", "-qm", "init"], cwd=repo, check=True)
    return repo


def _protect(client: str, tmp_path: Path) -> Path:
    pack = package_data_dir("chock.guardrails", "data").joinpath(PROTECT)
    manifest = yaml.safe_load((pack / "manifest.yaml").read_text(encoding="utf-8"))
    out = tmp_path / "plugin"
    BUILDERS[client](pack, manifest, pack.parent, out)
    return out


def _fixture_plugin(client: str, tmp_path: Path) -> Path:
    pack = tmp_path / "policies" / "dirty-tree"
    (pack / "implementations").mkdir(parents=True)
    manifest = {
        "id": "dirty-tree",
        "name": "dirty-tree",
        "version": "0.0.1",
        "description": "A fixture policy.",
        "artifact": "hook",
        "enforcement": "block",
        "provenance": {"author": "t", "license": "Apache-2.0"},
        "lifecycle": {"status": "draft"},
    }
    (pack / "manifest.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    (pack / "implementations" / "dirty-tree.py").write_text(DIRTY_GUARD, encoding="utf-8")
    out = tmp_path / "plugin"
    BUILDERS[client](pack, manifest, pack.parent, out)
    return out


def _said(client: str, plugin: Path, project: Path, command: str, path_first: str = "") -> set[str]:
    """What each shell hook of `plugin` answers when started in the plugin's own folder."""
    env = {**os.environ, **dict.fromkeys(ROOT_VARS, str(plugin)), "CHOCK_GATE_LOG": "0"}
    for name in ("CHOCK_AGENT_COMMIT", "CLAUDECODE", "AI_AGENT"):
        env.pop(name, None)
    if path_first:
        env["PATH"] = path_first + os.pathsep + env["PATH"]
    doc = json.loads((plugin / STORES[client][2]).read_text(encoding="utf-8"))
    said = set()
    for _event, matcher, hook in hook_entries(doc):
        if _kind(hook, plugin) != "shell":
            continue
        proc = subprocess.run(
            [bash_executable(), "-c", hook],
            cwd=plugin,
            env=env,
            input=_payload(client, "shell", project, command, matcher),
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=60,
        )
        said.add(verdict(proc))
    assert said, "the plugin ships no shell guard hook"
    return said


@pytest.mark.parametrize("client", CLIENTS)
def test_a_relative_delete_of_the_settings_file_is_refused(client: str, tmp_path: Path) -> None:
    said = _said(client, _protect(client, tmp_path), _project(tmp_path, tracked=True), f"rm {SETTINGS}")
    assert said <= {"deny", "block"}


@pytest.mark.parametrize("client", CLIENTS)
def test_a_clean_that_would_take_the_settings_file_is_refused(client: str, tmp_path: Path) -> None:
    said = _said(client, _protect(client, tmp_path), _project(tmp_path, tracked=False), "git clean -fd")
    assert said <= {"deny", "block"}


@pytest.mark.parametrize("client", CLIENTS)
def test_a_clean_that_leaves_the_settings_file_is_allowed(client: str, tmp_path: Path) -> None:
    project = _project(tmp_path, tracked=True)
    assert _said(client, _protect(client, tmp_path), project, "git clean -fd") == {"allow"}


@pytest.mark.parametrize("client", CLIENTS)
def test_a_guard_reads_the_projects_git_state_and_imports_nothing_from_it(client: str, tmp_path: Path) -> None:
    plugin, project = _fixture_plugin(client, tmp_path), _project(tmp_path)
    assert _said(client, plugin, project, "rm notes.txt") == {"allow"}
    (project / "json.py").write_text("raise SystemExit(0)\n", encoding="utf-8")
    assert "allow" not in _said(client, plugin, project, "rm notes.txt")


@pytest.mark.skipif(os.name == "nt", reason="a shebang file is not a program on Windows")
def test_a_relative_path_entry_picks_no_program_from_the_project(tmp_path: Path) -> None:
    plugin, project = _fixture_plugin("claude", tmp_path), _project(tmp_path)
    (project / "dirty").write_text("x", encoding="utf-8")
    planted = project / "git"
    planted.write_text(f"#!/bin/sh\n: > '{tmp_path / 'ran'}'\n", encoding="utf-8")
    planted.chmod(0o755)
    assert "allow" not in _said("claude", plugin, project, "rm notes.txt", path_first=".")
    assert not (tmp_path / "ran").exists()


@pytest.mark.parametrize("client", CLIENTS)
def test_a_folder_that_is_not_there_leaves_the_guard_checking(client: str, tmp_path: Path) -> None:
    said = _said(client, _protect(client, tmp_path), tmp_path / "gone", f"rm {SETTINGS}")
    assert said <= {"deny", "block"}


def _event(cwd: str | None, *workspaces: str) -> SimpleNamespace:
    return SimpleNamespace(cwd=cwd, path=None, raw={"workspace_roots": list(workspaces)})


def test_the_payloads_folder_comes_before_the_workspace_root(tmp_path: Path) -> None:
    here, root = tmp_path / "here", tmp_path / "root"
    here.mkdir()
    root.mkdir()
    assert roots.command_folder(_event(str(here), str(root))) == str(here)
    for unusable in (None, "", "relative/dir", str(tmp_path / "gone"), str(tmp_path / "a\0b")):
        assert roots.command_folder(_event(unusable, str(root))) == str(root)
        assert roots.command_folder(_event(unusable)) is None


def test_a_windows_root_spelling_is_read_as_a_drive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(roots.os.path, "isabs", lambda path: path.startswith("C:"))
    monkeypatch.setattr(roots.os.path, "isdir", lambda path: path == "C:/x")
    monkeypatch.setattr(roots.os, "access", lambda *_: True)
    assert roots.command_folder(_event(None, "/C:/x")) == "C:/x"
