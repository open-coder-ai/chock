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


def _said(client: str, plugin: Path, project: Path, command: str, path_first: str = "", cwd: str = "") -> set[str]:
    """What each shell hook of `plugin` answers, started where `client` starts it.

    cursor starts in the plugin's folder and names workspace roots; claude may too, and documents the
    project variable; the others name neither, so their hook starts in the project.
    """
    env = {**os.environ, **dict.fromkeys(ROOT_VARS, str(plugin)), "CHOCK_GATE_LOG": "0"}
    for name in ("CHOCK_AGENT_COMMIT", "CLAUDECODE", "AI_AGENT"):
        env.pop(name, None)
    if client == "claude":
        env["CLAUDE_PROJECT_DIR"] = str(project)
    start = plugin if client in ("claude", "cursor") or not project.is_dir() else project
    if path_first:
        env["PATH"] = path_first + os.pathsep + env["PATH"]
    doc = json.loads((plugin / STORES[client][2]).read_text(encoding="utf-8"))
    said = set()
    for _event, matcher, hook in hook_entries(doc):
        if _kind(hook, plugin) != "shell":
            continue
        payload = json.loads(_payload(client, "shell", project, command, matcher).lstrip("\ufeff"))
        proc = subprocess.run(
            [bash_executable(), "-c", hook],
            cwd=start,
            env=env,
            input=json.dumps({**payload, **({"cwd": cwd} if cwd else {})}),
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


@pytest.fixture
def places(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """A project with a folder, a nested repository and a submodule, a folder outside, and a plugin's folder.

    The process stands in the folder outside, which is no repository."""
    for name in ("project/sub", "project/nested/.git", "project/module", "outside", "project/plugin/scripts"):
        (tmp_path / name).mkdir(parents=True)
    (tmp_path / "project" / ".git").mkdir()
    (tmp_path / "project" / "module" / ".git").write_text("gitdir: ../.git/modules/module\n", encoding="utf-8")
    monkeypatch.chdir(tmp_path / "outside")
    monkeypatch.setattr(roots, "__file__", str(tmp_path / "installed" / "scripts" / "_chock_runtime.py"))
    names = ("project", "project/sub", "project/nested", "project/module", "outside", "project/plugin")
    return {name.rsplit("/", 1)[-1]: str(tmp_path / name) for name in names}


def test_a_folder_inside_the_projects_own_repository_is_used(places: dict) -> None:
    assert roots.command_folder(_event(places["sub"], places["project"])) == places["sub"]


@pytest.mark.parametrize("where", ["nested", "module", "outside"])
def test_elsewhere_the_guard_runs_at_the_projects_root(places: dict, where: str) -> None:
    assert roots.command_folder(_event(places[where], places["project"])) == places["project"]


def test_an_unusable_folder_falls_to_the_projects_root(places: dict, tmp_path: Path) -> None:
    for unusable in (None, "", "relative/dir", str(tmp_path / "gone"), str(tmp_path / "a\0b")):
        assert roots.command_folder(_event(unusable, places["project"])) == places["project"]
        assert roots.command_folder(_event(unusable)) is None


def test_the_workspace_root_holding_the_folder_is_the_project(places: dict) -> None:
    assert roots.command_folder(_event(places["sub"], places["outside"], places["project"])) == places["sub"]


@pytest.mark.parametrize("variable", roots.PROJECT_ENV)
def test_the_clients_variable_names_the_project(places: dict, variable: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(variable, places["project"])
    assert roots.command_folder(_event(places["outside"])) == places["project"]


def test_the_repository_the_hook_starts_in_is_the_last_word(places: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    assert roots.command_folder(_event(places["sub"])) is None
    monkeypatch.chdir(places["sub"])
    assert roots.command_folder(_event(places["outside"])) == places["project"]


def test_a_plugins_own_folder_is_never_the_project(places: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    plugin = places["plugin"]
    monkeypatch.chdir(plugin)
    monkeypatch.setattr(roots, "__file__", str(Path(plugin) / "scripts" / "_chock_runtime.py"))
    assert roots.command_folder(_event(plugin, plugin)) is None
    monkeypatch.setattr(roots, "__file__", str(Path(places["outside"]) / "scripts" / "x.py"))
    monkeypatch.setenv("CURSOR_PLUGIN_ROOT", plugin)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", plugin)
    assert roots.command_folder(_event(plugin, plugin)) is None


@pytest.mark.parametrize("variable", roots.PROJECT_ENV)
def test_the_project_holding_the_folder_beats_a_variable_naming_another(
    places: dict, variable: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", places["outside"])
    monkeypatch.setenv(variable, places["outside"])
    monkeypatch.chdir(places["project"])
    assert roots.command_folder(_event(places["sub"])) == places["sub"]
    monkeypatch.chdir(places["outside"])
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", places["outside"])
    monkeypatch.setenv("GEMINI_PROJECT_DIR", places["project"])
    assert roots.command_folder(_event(places["sub"])) == places["sub"]


def test_without_a_repository_the_projects_root_is_used(places: dict, tmp_path: Path) -> None:
    bare = tmp_path / "bare" / "sub"
    bare.mkdir(parents=True)
    assert roots.command_folder(_event(str(bare), str(bare.parent))) == str(bare.parent)


@pytest.mark.parametrize("cwd", [None, "gone"])
def test_the_repository_a_plugin_hook_starts_in_beats_other_candidates(
    places: dict, cwd: str | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", places["outside"])
    monkeypatch.chdir(places["project"])
    assert roots.command_folder(_event(cwd, places["outside"], places["project"])) == places["project"]


@pytest.fixture
def installed(places: dict, monkeypatch: pytest.MonkeyPatch) -> dict[str, str]:
    """A hook installed in the project: its runtime is under `.chock/bin`, and it starts in the project."""
    monkeypatch.setattr(roots, "__file__", str(Path(places["project"]) / ".chock" / "bin" / "_chock_runtime.py"))
    monkeypatch.chdir(places["project"])
    return places


@pytest.mark.parametrize("where", ["nested", "module", "outside", "project"])
def test_an_installed_hook_keeps_its_folder_outside_its_repository(
    installed: dict, where: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", installed["outside"])
    moved = roots.command_folder(_event(installed[where], installed["outside"], installed["project"]))
    assert moved == (installed["project"] if where == "project" else None)


def test_an_installed_hook_follows_into_a_folder_of_its_repository(
    installed: dict, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", installed["outside"])
    assert roots.command_folder(_event(installed["sub"], installed["outside"])) == installed["sub"]
    for nowhere in (None, "gone"):
        assert roots.command_folder(_event(nowhere, installed["project"])) is None


def test_a_relative_only_path_keeps_the_hooks_folder_and_environment(tmp_path: Path) -> None:
    for path in (".", "::", "bin"):
        env = {"PATH": path, "BASH_ENV": "x"}
        kept = roots.placed("sh", tmp_path / "g.sh", env, str(tmp_path))
        assert kept == ("sh", tmp_path / "g.sh", env, None)


@pytest.mark.parametrize("client", ["claude", "cursor"])
def test_from_a_nested_repository_the_projects_state_is_judged(client: str, tmp_path: Path) -> None:
    plugin, project = _fixture_plugin(client, tmp_path), _project(tmp_path)
    nested = project / "nested"
    nested.mkdir()
    init_repo(nested)
    (project / "notes.txt").write_text("x", encoding="utf-8")
    assert "allow" not in _said(client, plugin, project, "rm notes.txt", cwd=str(nested))


def test_a_windows_root_spelling_is_read_as_a_drive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(roots.os.path, "isabs", lambda path: path.startswith("C:"))
    monkeypatch.setattr(roots.os.path, "isdir", lambda path: path == "C:/x")
    monkeypatch.setattr(roots.os, "access", lambda *_: True)
    monkeypatch.setattr(roots, "__file__", "/installed/scripts/_chock_runtime.py")
    assert roots.command_folder(_event(None, "/C:/x")) == "C:/x"
