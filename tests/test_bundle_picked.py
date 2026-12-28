"""A plugin `chock install` built: every member was picked, so each is on until a person switches it off.

`chock install` runs for real, and the built plugin's own hooks judge. R is the shell guard, O the write gate.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from bundle_fixtures import BUNDLE_ID
from guardrails_support import any_refused, shell, write_call
from test_bundle_off_by_default import ON_BOTH, O, R, choice
from upgrade_world import CLIENT, Rebuilt

from chock.guardrails import cli
from chock.guardrails.plugin import MEMBERS
from chock.install import cli as install_cli
from chock.install import package

NAMED = ["--bundle", BUNDLE_ID]


@pytest.fixture
def picked(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Rebuilt:
    world = Rebuilt(tmp_path, monkeypatch)
    world.install()
    return world


# --- on from the start ---


def test_every_picked_member_is_on_from_the_first_session_and_over_a_rebuild(picked: Rebuilt) -> None:
    assert picked.on("s1") == ON_BOTH
    picked.install()
    assert picked.on("s2") == ON_BOTH


def test_a_second_machine_has_them_on_too(picked: Rebuilt, monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    other = tmp_path / "other-home"
    other.mkdir()
    for variable in ("HOME", "USERPROFILE"):
        monkeypatch.setenv(variable, str(other))
    picked.home = other
    assert picked.on("s1") == ON_BOTH


def test_the_session_start_says_why_they_are_on(picked: Rebuilt) -> None:
    said = picked.start("s1")
    assert "picked" in said and "chock bundle off" in said
    assert "2 of 2 guardrails on" in said
    assert "switched off" not in said and "1.4" not in said


# --- what a person switches off stays off ---


@pytest.mark.parametrize("scope", ["user", "repo"])
def test_chock_bundle_off_switches_one_off(picked: Rebuilt, scope: str) -> None:
    assert cli.main(["off", O, *NAMED, "--scope", scope]) == 0
    if scope == "repo":
        assert picked.on("s1") == ON_BOTH, "not committed yet"
        picked.commit()
    assert picked.on("s2") == {R}
    picked.install()
    assert picked.on("s3") == {R}, "over a rebuild"


def test_a_committed_off_counts_though_no_command_wrote_it(picked: Rebuilt) -> None:
    picked.write("repo", choice(off=(O,)))
    picked.commit()
    assert picked.on("s1") == {R}


def test_a_hand_written_off_in_the_user_file_counts(picked: Rebuilt) -> None:
    picked.write("user", choice(off=(O,)))
    assert picked.on("s1") == {R}


def test_a_user_off_beside_a_repository_file_counts(picked: Rebuilt) -> None:
    picked.write("repo", choice(R))
    picked.commit()
    picked.write("user", choice(off=(O,)))
    assert picked.on("s1") == {R}


def test_an_on_in_any_file_wins(picked: Rebuilt) -> None:
    picked.write("repo", choice(off=(O,)))
    picked.commit()
    picked.write("user", choice(O))
    assert picked.on("s1") == ON_BOTH


def test_an_uncommitted_repository_off_switches_nothing_off(picked: Rebuilt) -> None:
    cli.record(picked.write("repo", choice(off=(O,))))
    assert picked.on("s1") == ON_BOTH
    said = picked.start("s2")
    assert f"on until the removal is committed: {O}" in said and "switched off" not in said


def test_an_off_no_longer_in_the_working_file_is_not_honoured(picked: Rebuilt) -> None:
    picked.write("repo", choice(off=(O,)))
    picked.commit()
    picked.path("repo").unlink()
    assert picked.on("s1") == ON_BOTH


def test_an_invalid_file_switches_nothing_off(picked: Rebuilt) -> None:
    picked.write("user", "{half")
    assert picked.on("s1") == ON_BOTH
    assert "a choice file is invalid" in picked.start("s2")


# --- never silently ---


@pytest.mark.parametrize("scope", ["user", "repo"])
def test_every_session_start_names_what_is_off_and_the_file_that_says_so(picked: Rebuilt, scope: str) -> None:
    picked.write(scope, choice(off=(O,)))
    if scope == "repo":
        picked.commit()
    for session in ("s1", "s2"):
        assert f"switched off: {O} ({picked.path(scope)})" in picked.start(session)


def test_an_off_made_during_a_session_waits_for_the_next(picked: Rebuilt) -> None:
    picked.start("s1")
    assert not picked.stop_refused("s1")
    picked.write("user", choice(off=(O,)))
    assert picked.on("s1") == ON_BOTH
    assert f"no longer chosen: {O}" in picked.stop_message("s1")
    assert f"switched off: {O}" in picked.start("s2")
    assert picked.on("s2") == {R}


def test_with_every_one_off_the_session_says_how_a_person_turns_one_on(picked: Rebuilt) -> None:
    picked.write("user", choice(off=(R, O)))
    said = picked.start("s1")
    assert "0 of 2 guardrails on" in said and "chock bundle on" in said
    assert "chock_on.py" not in said, "the helper leaves an off alone"


# --- the agent still may not switch one off ---


def test_the_built_in_guard_refuses_an_agent_both_choice_files_and_the_member_list(picked: Rebuilt) -> None:
    calls = [shell(picked.client, picked.repo, f"chock bundle off {O}")]
    for target in (picked.path("user"), picked.path("repo"), picked.plugin / MEMBERS):
        calls.append(shell(picked.client, picked.repo, f'rm "{target}"'))
        calls.append(write_call(picked.client, picked.repo, str(target), choice(off=(O,))))
    for call in calls:
        assert any_refused(picked.commands, picked.plugin, picked.repo, call, picked.home), call


@pytest.mark.parametrize("text", [None, "{half", '{"bundle": "demo-bundle"}'])
def test_a_damaged_or_missing_member_list_keeps_every_member_on(picked: Rebuilt, text: str | None) -> None:
    picked.write("user", choice(off=(O,)))
    listing = picked.plugin / MEMBERS
    listing.unlink()
    if text is not None:
        listing.write_text(text, encoding="utf-8")
    assert picked.on("s1") == ON_BOTH


def test_a_lost_install_marker_switches_nothing_off(picked: Rebuilt) -> None:
    (picked.plugin / package.MARKER).unlink()
    assert picked.on("s1") == ON_BOTH


# --- what a person reads ---


def test_status_shows_them_on_and_says_why(picked: Rebuilt, capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main(["status"]) == 0
    out = capsys.readouterr().out
    assert "picked" in out and "off unless one says on" not in out


def test_the_skill_says_they_are_on_until_switched_off(picked: Rebuilt) -> None:
    skill = next(picked.plugin.rglob("customize-guardrails/SKILL.md")).read_text(encoding="utf-8")
    assert "picked" in skill and "off until a choice file says" not in skill
    assert "__" not in skill


def test_the_install_output_ends_with_what_is_on_and_how_to_switch_one_off(
    picked: Rebuilt, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    chosen = {
        "schema": 2,
        "client": CLIENT,
        "bundle": {"name": BUNDLE_ID, "version": "0.1.0"},
        "policies": [{"from": "local", "id": m.id, "path": m.id} for m in picked.members],
    }
    monkeypatch.setattr(install_cli.selection, "load", lambda _arg: chosen)
    monkeypatch.setattr(install_cli, "install", lambda *_args: ([package.Label(R, "block", "x", "y")], []))
    assert install_cli.main(["--selection", "x"]) == 0
    last = capsys.readouterr().out.rstrip("\n").splitlines()[-1]
    assert "is on" in last and "chock bundle off" in last and "~/.chock/guardrails.json" in last
    assert "once committed" in last and "--scope user" in last
    written = json.loads(last[last.index("{") : last.rindex("}") + 1])
    assert written == {"version": 1, "bundles": {BUNDLE_ID: {"<policy-id>": "off"}}}
