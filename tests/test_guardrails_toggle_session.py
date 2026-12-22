"""A removal waits for the next session: what a session saw on stays on until another one starts."""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace

import client_payloads
import pytest
from bundle_fixtures import BUNDLE_ID, GATE_ID, GUARD_ID
from guardrails_support import MERGED_CLIENTS, TOGGLE, any_refused, build, outcomes, set_toggles, shell

from chock.gate.session_log import session_id_of
from chock.guardrails import toggle, toggle_state
from chock.guardrails.plugin import WRAPPER_STATE

RM = "rm -rf /"
START = "--session-start"
ON = {BUNDLE_ID: {GUARD_ID: "on"}}
NONE = {BUNDLE_ID: {}}


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


def _start(commands: list[str], plugin: Path, repo: Path, home: Path, session: str, source: str = "startup"):
    (command,) = [c for c in commands if START in c]
    payload = {"hook_event_name": "SessionStart", "session_id": session, "cwd": str(repo), "source": source}
    (proc,) = outcomes([command], plugin, repo, payload, home)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)
    return proc


@pytest.mark.parametrize("client", MERGED_CLIENTS)
def test_a_removal_written_during_the_session_waits_for_the_next_session(
    tmp_path: Path, home: Path, client: str
) -> None:
    plugin, repo, commands = build(tmp_path, client)
    mine = client_payloads.in_session(shell(client, repo, RM), "one")
    set_toggles(repo, ON)
    assert any_refused(commands, plugin, repo, mine, home)
    set_toggles(repo, NONE)
    assert any_refused(commands, plugin, repo, mine, home), "the session that saw it on stays on"
    assert not any_refused(commands, plugin, repo, client_payloads.in_session(mine, "two"), home), (
        "the next session honours it"
    )


def test_a_session_keeps_every_member_it_saw_on_through_later_edits(tmp_path: Path, home: Path) -> None:
    plugin, repo, commands = build(tmp_path, "claude")
    mine = client_payloads.in_session(shell("claude", repo, RM), "one")
    assert not any_refused(commands, plugin, repo, mine, home), "nothing chosen"
    set_toggles(repo, ON)
    assert any_refused(commands, plugin, repo, mine, home), "an on applies at once"
    set_toggles(repo, {BUNDLE_ID: {GUARD_ID: "off", GATE_ID: "on"}})
    assert any_refused(commands, plugin, repo, mine, home)
    assert not any_refused(commands, plugin, repo, client_payloads.in_session(mine, "two"), home)


def test_the_user_file_is_held_the_same_way(tmp_path: Path, home: Path) -> None:
    plugin, repo, commands = build(tmp_path, "claude")
    outside = tmp_path / "scratch"
    outside.mkdir()
    mine = client_payloads.in_session(shell("claude", outside, RM), "one")
    set_toggles(home, ON)
    assert any_refused(commands, plugin, outside, mine, home)
    set_toggles(home, NONE)
    assert any_refused(commands, plugin, outside, mine, home)
    assert not any_refused(commands, plugin, outside, client_payloads.in_session(mine, "two"), home)


def _notice(commands, plugin, repo, home, session, source: str = "startup") -> str:
    out = json.loads(_start(commands, plugin, repo, home, session, source).stdout)
    return out["hookSpecificOutput"]["additionalContext"]


def test_a_session_start_lists_every_member_that_is_on_from_both_files(tmp_path: Path, home: Path) -> None:
    plugin, repo, commands = build(tmp_path, "claude")
    assert "0 of 2 guardrails on" in _notice(commands, plugin, repo, home, "quiet")
    set_toggles(repo, ON)
    set_toggles(home, {BUNDLE_ID: {GATE_ID: "on"}})
    assert f"2 of 2 guardrails on: {GUARD_ID}, {GATE_ID}." in _notice(commands, plugin, repo, home, "one")


def test_a_session_start_says_an_uncommitted_removal_is_still_on(tmp_path: Path, home: Path) -> None:
    plugin, repo, commands = build(tmp_path, "claude")
    set_toggles(repo, ON)
    set_toggles(repo, NONE, committed=False)
    out = _notice(commands, plugin, repo, home, "one")
    assert f"on until the removal is committed: {GUARD_ID}." in out


def test_neither_a_compaction_nor_a_resume_of_the_session_starts_again(tmp_path: Path, home: Path) -> None:
    plugin, repo, commands = build(tmp_path, "claude")
    mine = client_payloads.in_session(shell("claude", repo, RM), "one")
    set_toggles(repo, ON)
    _start(commands, plugin, repo, home, "one")
    set_toggles(repo, NONE)
    _start(commands, plugin, repo, home, "one", source="compact")
    assert any_refused(commands, plugin, repo, mine, home), "a compaction is not a new session"
    _start(commands, plugin, repo, home, "one", source="resume")
    assert any_refused(commands, plugin, repo, mine, home), "a resume keeps its id, so it keeps what it saw"
    assert not any_refused(commands, plugin, repo, client_payloads.in_session(mine, "two"), home)


def test_calls_without_a_session_id_share_one_note_that_only_grows(tmp_path: Path, home: Path) -> None:
    plugin, repo, commands = build(tmp_path, "claude")
    nameless = shell("claude", repo, RM)
    set_toggles(repo, ON)
    _start(commands, plugin, repo, home, "")
    set_toggles(repo, NONE)
    assert any_refused(commands, plugin, repo, nameless, home), "held since the session start"
    _start(commands, plugin, repo, home, "")
    assert any_refused(commands, plugin, repo, nameless, home), "a second start drops nothing"
    (note,) = (home / ".chock/state").glob("guardrails-session-on-*")
    then = note.stat().st_mtime - 91 * 24 * 3600
    os.utime(note, (then, then))
    assert not any_refused(commands, plugin, repo, nameless, home), "the shared note runs out"


@pytest.mark.parametrize(
    "raw",
    [
        {"session_id": "abc-1"},
        {"session_id": "../../etc/x"},
        {"session_id": ".hidden"},
        {"session_id": "x" * 300},
        {"session_id": ""},
        {},
    ],
)
def test_the_session_id_is_the_one_the_session_log_keeps(raw: dict) -> None:
    event = SimpleNamespace(session_id=raw.get("session_id"), raw=raw)
    assert toggle.session_id(json.dumps(raw).encode()) == session_id_of(event)


def test_a_change_of_directory_does_not_drop_what_the_session_saw(tmp_path: Path, home: Path) -> None:
    plugin, repo, commands = build(tmp_path, "claude")
    outside = tmp_path / "scratch"
    outside.mkdir()
    set_toggles(repo, ON)
    assert any_refused(commands, plugin, repo, client_payloads.in_session(shell("claude", repo, RM), "one"), home)
    (repo / TOGGLE).unlink()
    assert any_refused(commands, plugin, outside, client_payloads.in_session(shell("claude", outside, RM), "one"), home)


def test_the_plugin_carries_the_state_module_beside_its_wrapper(tmp_path: Path) -> None:
    plugin, _repo, _commands = build(tmp_path, "claude")
    shipped = (plugin / WRAPPER_STATE).read_text(encoding="utf-8")
    assert shipped == Path(toggle_state.__file__).read_text(encoding="utf-8")
