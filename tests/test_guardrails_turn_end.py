"""The turn-end check: a member the session saw on and no file chooses now refuses the Stop, in every format."""

from __future__ import annotations

import json
import os
from pathlib import Path

import client_payloads
import pytest
from bundle_fixtures import ALL_ROOTS, BUNDLE_ID, GATE_ID, GUARD_ID
from conftest import init_repo, run_hook_command
from guardrails_support import MERGED_CLIENTS, TOGGLE, build, commit_toggles, outcomes, set_toggles, shell

from chock.guardrails import cli, legacy, toggle
from chock.guardrails.plugin import WRAPPER

REFUSAL = "a guardrail choice was removed or cannot be read"
ON = {"version": 1, "bundles": {BUNDLE_ID: {GUARD_ID: "on"}}}


def _stop(client: str, repo: Path) -> dict:
    native = client_payloads.stop(client, repo)
    if native is not None:
        return native
    if client == "cursor":
        return {
            "conversation_id": "c",
            "generation_id": "g",
            "workspace_roots": [str(repo)],
            "cwd": str(repo),
            "hook_event_name": "stop",
            "status": "completed",
            "loop_count": 0,
        }
    return {"hook_event_name": "Stop", "stop_hook_active": False, "cwd": str(repo), "session_id": "s1"}


def _verdict(proc) -> str:
    out = proc.stdout.lower()
    if proc.returncode == 2 or '"block"' in out or '"deny"' in out or "followup_message" in out or '"continue"' in out:
        return "refused" if REFUSAL in (proc.stdout + proc.stderr) else f"other: {proc}"
    assert proc.returncode == 0, (proc.returncode, proc.stdout, proc.stderr)
    return "allowed"


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("HOME", str(path))
    monkeypatch.setenv("USERPROFILE", str(path))
    return path


def _at_turn_end(client: str, tmp_path: Path, home: Path):
    """(the repository, the turn-end verdict in a session, a tool call that lets that session see what is on)."""
    if not client_payloads.has_stop(client):
        pytest.skip(f"{client}: agentseam records no blocking Stop, so no turn-end check is installed")
    plugin, repo, commands = build(tmp_path, client)
    verify = [c for c in commands if f'{WRAPPER}" {toggle.VERIFY}' in c]
    assert len(verify) == 1, commands

    def judge(session: str = "s1") -> str:
        (proc,) = outcomes(verify, plugin, repo, client_payloads.in_session(_stop(client, repo), session), home)
        return _verdict(proc)

    def hook(session: str = "s1") -> None:
        outcomes(commands, plugin, repo, client_payloads.in_session(shell(client, repo, "ls"), session), home)

    return repo, judge, hook


def _switch(repo: Path, monkeypatch: pytest.MonkeyPatch, *args: str) -> None:
    monkeypatch.chdir(repo)
    named = ["--bundle", BUNDLE_ID] if args[0] in toggle.STATES else []
    assert cli.main([*args, *named]) == 0


@pytest.mark.parametrize("client", MERGED_CLIENTS)
def test_the_persons_change_before_the_session_passes_and_a_later_removal_is_refused(
    tmp_path: Path, home: Path, client: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, judge, hook = _at_turn_end(client, tmp_path, home)
    assert judge() == "allowed", "no file"
    _switch(repo, monkeypatch, "on", GUARD_ID)
    hook("s2")
    assert judge("s2") == "allowed"
    # A write the best-effort shell guard missed: the entry is gone.
    (repo / TOGGLE).write_text(json.dumps({"version": 1, "bundles": {BUNDLE_ID: {GATE_ID: "on"}}}), encoding="utf-8")
    assert judge("s2") == "refused"
    hook("s3")
    assert judge("s3") == "allowed", "a session that began after the change"


@pytest.mark.parametrize("client", MERGED_CLIENTS)
def test_a_deletion_is_refused_until_the_next_session(
    tmp_path: Path, home: Path, client: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A member is off unless chosen, so a deletion loosens."""
    repo, judge, hook = _at_turn_end(client, tmp_path, home)
    _switch(repo, monkeypatch, "on", GUARD_ID)
    hook()
    (repo / TOGGLE).unlink()
    assert judge() == "refused"
    hook("s2")
    assert judge("s2") == "allowed"


def _changed(path: Path) -> None:
    path.write_text(json.dumps({**ON, "bundles": {BUNDLE_ID: {GUARD_ID: "on", GATE_ID: "on"}}}), encoding="utf-8")


def _unreadable(path: Path) -> None:
    path.unlink()
    path.mkdir()


def _linked(path: Path) -> None:
    other = path.with_name("other.json")
    _changed(other)
    path.unlink()
    path.symlink_to(other)


def _dangling(path: Path) -> None:
    path.unlink()
    path.symlink_to(path.with_name("gone.json"))


@pytest.mark.parametrize(
    ("change", "verdict"),
    [(_changed, "allowed"), (_unreadable, "refused"), (_linked, "allowed"), (_dangling, "refused")],
)
def test_a_change_is_refused_only_when_it_removes_or_cannot_be_read(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch, change, verdict: str
) -> None:
    repo, judge, hook = _at_turn_end("claude", tmp_path, home)
    _switch(repo, monkeypatch, "on", GUARD_ID)
    hook()
    change(repo / TOGGLE)
    assert judge() == verdict


def test_a_deleted_user_file_is_refused_too(tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _repo, judge, hook = _at_turn_end("claude", tmp_path, home)
    set_toggles(home, ON["bundles"], recorded=False)
    hook()
    assert judge() == "allowed"
    (home / TOGGLE).unlink()
    assert judge() == "refused"


@pytest.mark.parametrize(("committed", "verdict"), [(True, "allowed"), (False, "refused")])
def test_a_repo_deletion_is_covered_only_by_a_committed_choice(
    tmp_path: Path, home: Path, committed: bool, verdict: str
) -> None:
    repo, judge, hook = _at_turn_end("claude", tmp_path, home)
    set_toggles(repo, ON["bundles"], recorded=False, committed=committed)
    hook()
    (repo / TOGGLE).unlink()
    assert judge() == verdict


def test_the_refusal_names_the_member_that_was_removed(tmp_path: Path, home: Path) -> None:
    plugin, repo, commands = build(tmp_path, "claude")
    (verify,) = [c for c in commands if f'{WRAPPER}" {toggle.VERIFY}' in c]
    set_toggles(home, ON["bundles"], recorded=False)
    outcomes(commands, plugin, repo, client_payloads.in_session(shell("claude", repo, "ls"), "s1"), home)
    (home / TOGGLE).unlink()
    (proc,) = outcomes([verify], plugin, repo, _stop("claude", repo), home)
    assert f"no longer chosen: {GUARD_ID}; sessions already started, resumed ones included" in proc.stdout


def _two_roots(tmp_path: Path, home: Path):
    """A Cursor Stop naming two workspace roots and no `cwd`, its hook started outside both."""
    plugin, repo, commands = build(tmp_path, "cursor")
    (verify,) = [c for c in commands if f'{WRAPPER}" {toggle.VERIFY}' in c]
    first = tmp_path / "first"
    first.mkdir()
    init_repo(first)
    payload = {**_stop("cursor", repo), "workspace_roots": [str(first), str(repo)]}
    del payload["cwd"]
    call = {**shell("cursor", repo, "ls"), "workspace_roots": payload["workspace_roots"]}
    del call["cwd"]

    def hook() -> None:
        outcomes(commands, plugin, tmp_path, call, home)

    def judge() -> tuple[str, str]:
        (proc,) = outcomes([verify], plugin, tmp_path, payload, home)
        return _verdict(proc), proc.stdout + proc.stderr

    return first, repo, hook, judge


def test_of_several_workspace_roots_each_is_checked(tmp_path: Path, home: Path) -> None:
    first, repo, hook, judge = _two_roots(tmp_path, home)
    set_toggles(repo, ON["bundles"], recorded=False, committed=False)
    hook()
    assert judge()[0] == "allowed"
    _unreadable(repo / TOGGLE)
    verdict, said = judge()
    assert verdict == "refused", "the bad file is in the second root"
    assert str(repo / TOGGLE) in said and str(first / TOGGLE) not in said
    set_toggles(first, "{half", recorded=False)
    _verdict_both, said = judge()
    assert str(repo / TOGGLE) in said and str(first / TOGGLE) in said, "each root's finding, under its own file"


def test_a_deletion_in_a_second_workspace_root_is_refused(tmp_path: Path, home: Path) -> None:
    _first, repo, hook, judge = _two_roots(tmp_path, home)
    set_toggles(repo, ON["bundles"], recorded=False, committed=False)
    hook()
    (repo / TOGGLE).unlink()
    assert judge()[0] == "refused"


def test_an_older_plugin_reads_a_file_that_differs_from_its_record_as_all_on(tmp_path: Path, home: Path) -> None:
    (tmp_path / "r").mkdir()
    repo = init_repo(tmp_path / "r")
    set_toggles(repo, {BUNDLE_ID: {GUARD_ID: "off"}}, recorded=False)
    _path, _scope, toggles, warning = legacy.load(repo)
    assert toggles == {} and toggle.DRIFTED in (warning or "")
    set_toggles(repo, {BUNDLE_ID: {GUARD_ID: "off"}})
    _path, _scope, toggles, warning = legacy.load(repo)
    assert legacy.state(toggles, BUNDLE_ID, GUARD_ID) == toggle.OFF and warning is None


def test_the_cli_refuses_to_record_an_off_it_did_not_write(
    tmp_path: Path, home: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo = tmp_path / "r"
    (repo / ".git").mkdir(parents=True)
    commit_toggles(repo)
    (repo / ".chock").mkdir()
    (repo / TOGGLE).write_text(json.dumps({"version": 1, "bundles": {BUNDLE_ID: {GATE_ID: "off"}}}))
    monkeypatch.chdir(repo)
    assert cli.main(["off", GUARD_ID, "--bundle", BUNDLE_ID]) == cli.EXIT_USAGE
    assert cli.main(["status", "--adopt"]) == 0
    assert cli.main(["off", GUARD_ID, "--bundle", BUNDLE_ID]) == 0


@pytest.mark.parametrize("client", MERGED_CLIENTS)
def test_an_unreadable_stop_is_refused_by_the_turn_end_check(tmp_path: Path, home: Path, client: str) -> None:
    if not client_payloads.has_stop(client):
        pytest.skip(f"{client}: agentseam records no blocking Stop, so no turn-end check is installed")
    plugin, repo, commands = build(tmp_path, client)
    (verify,) = [c for c in commands if f'{WRAPPER}" {toggle.VERIFY}' in c]
    env = {**os.environ, **dict.fromkeys(ALL_ROOTS, plugin.as_posix()), "HOME": str(home)}
    proc = run_hook_command(verify, repo, "not json", env=env)
    assert "could not read" in proc.stderr + proc.stdout, (proc.returncode, proc.stdout, proc.stderr)
