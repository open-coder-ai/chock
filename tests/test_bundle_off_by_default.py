"""D-9: every member of a merged plugin is off unless a settings file says `on`.

Each rule and each attack is judged by what the built plugin's own hooks refuse. R is the recommended member
(the shell guard, `rm -rf /`), O the optional one (the write gate). Attacks change files directly.
"""

from __future__ import annotations

import json
import re
import shutil
from pathlib import Path

import client_payloads
import pytest
from bundle_fixtures import BUNDLE_ID, GATE_ID, GUARD_ID
from guardrails_support import MERGED_CLIENTS, TOGGLE, any_refused, build, commit_toggles, outcomes, shell, write_call

from chock.guardrails import cli, toggle
from chock.guardrails.plugin import MEMBERS, WRAPPER
from chock.install import package, place, selection

R, ON_BOTH = GUARD_ID, {GUARD_ID, GATE_ID}
O = GATE_ID  # noqa: E741 -- the optional member, as DR3 names it
RM = "rm -rf /"


def choice(*ids: str, off: tuple[str, ...] = ()) -> str:
    return json.dumps({"version": 1, "bundles": {BUNDLE_ID: {**dict.fromkeys(ids, "on"), **dict.fromkeys(off, "off")}}})


class World:
    """A built plugin, a repository and a home folder, driven through the plugin's own hook commands."""

    def __init__(self, tmp_path: Path, client: str = "claude", recommended: tuple[str, ...] = (GUARD_ID,)) -> None:
        self.client = client
        self.plugin, self.repo, self.commands = self.built(tmp_path, recommended)
        self.home = tmp_path / "home"
        self.home.mkdir()

    def built(self, tmp_path: Path, recommended: tuple[str, ...]) -> tuple[Path, Path, list[str]]:
        """(plugin folder, project repo, hook commands) of the plugin this world drives."""
        return build(tmp_path, self.client, recommended)

    def path(self, scope: str) -> Path:
        return (self.repo if scope == "repo" else self.home) / TOGGLE

    def write(self, scope: str, text: str) -> Path:
        path = self.path(scope)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def commit(self) -> None:
        commit_toggles(self.repo)

    def on(self, session: str) -> set[str]:
        """The members whose own refusal is seen in `session`."""
        calls = {R: shell(self.client, self.repo, RM), O: write_call(self.client, self.repo, str(self.repo / "a.java"))}
        return {
            member
            for member, payload in calls.items()
            if any_refused(
                self.commands, self.plugin, self.repo, client_payloads.in_session(payload, session), self.home
            )
        }

    def _one(self, flag: str, payload: dict):
        (command,) = [c for c in self.commands if f'{WRAPPER}" {flag}' in c]
        (proc,) = outcomes([command], self.plugin, self.repo, payload, self.home)
        return proc

    def start(self, session: str, source: str = "startup") -> str:
        payload = {"hook_event_name": "SessionStart", "session_id": session, "cwd": str(self.repo), "source": source}
        proc = self._one(toggle.SESSION_START, payload)
        assert proc.returncode == 0, (proc.stdout, proc.stderr)
        return json.loads(proc.stdout)["hookSpecificOutput"]["additionalContext"]

    def _stop(self, session: str):
        payload = {"hook_event_name": "Stop", "stop_hook_active": False, "cwd": str(self.repo), "session_id": session}
        return self._one(toggle.VERIFY, payload)

    def stop_refused(self, session: str) -> bool:
        proc = self._stop(session)
        return proc.returncode == 2 or '"block"' in proc.stdout

    def stop_message(self, session: str) -> str:
        proc = self._stop(session)
        return proc.stdout + proc.stderr


@pytest.fixture
def world(tmp_path: Path) -> World:
    return World(tmp_path)


# --- the rules ---


@pytest.mark.parametrize("client", MERGED_CLIENTS)
def test_a_fresh_install_has_every_member_off(tmp_path: Path, client: str) -> None:
    assert World(tmp_path, client).on("s1") == set()


@pytest.mark.parametrize("client", MERGED_CLIENTS)
def test_a_file_written_by_hand_counts_with_no_record(tmp_path: Path, client: str) -> None:
    world = World(tmp_path, client)
    assert world.on("s1") == set()
    world.write("user", choice(R, O))
    assert world.on("s1") >= {R}, "the same session"
    assert world.on("s2") >= {R}
    assert not toggle.record_path(world.path("user")).exists()


def test_the_repository_and_user_files_are_added_together(world: World) -> None:
    world.write("user", choice(R, O))
    world.write("repo", choice(R))
    world.commit()
    assert world.on("s1") == ON_BOTH


def test_an_off_entry_does_not_hide_the_other_scopes_on(world: World) -> None:
    world.write("user", choice(O))
    world.write("repo", choice(R, off=(O,)))
    world.commit()
    assert world.on("s1") == ON_BOTH


def test_a_committed_on_survives_a_deleted_working_file(world: World) -> None:
    world.write("repo", choice(R, O))
    world.commit()
    world.path("repo").unlink()
    assert world.on("s1") == ON_BOTH


def test_a_removal_counts_in_a_repository_only_once_committed(world: World) -> None:
    world.write("repo", choice(R, O))
    world.commit()
    world.write("repo", choice(R))
    assert world.on("s1") == ON_BOTH, "uncommitted: still on in the next session"
    world.commit()
    assert world.on("s2") == {R}


@pytest.mark.parametrize("text", ["", choice(R, O)[:40], '{"version": 1}', "[]"])
def test_an_invalid_file_turns_on_the_recommended_set_and_says_so(world: World, text: str) -> None:
    world.write("user", text)
    assert world.on("s1") == {R}
    assert "a choice file is invalid" in world.start("s2")


def test_an_invalid_file_keeps_what_the_committed_file_holds(world: World) -> None:
    world.write("repo", choice(O))
    world.commit()
    world.write("repo", "{half")
    assert world.on("s1") == ON_BOTH


def test_an_invalid_file_keeps_what_the_session_holds(world: World) -> None:
    world.write("user", choice(O))
    assert world.on("s1") == {O}
    world.write("user", "{half")
    assert world.on("s1") == ON_BOTH
    assert world.on("s2") == {R}


def test_a_folder_where_the_file_should_be_is_invalid(world: World) -> None:
    world.path("repo").mkdir(parents=True)
    assert world.on("s1") == {R}


@pytest.mark.parametrize("text", [None, "{half", '{"bundle": "demo-bundle"}', '{"members": [1]}'])
def test_an_unreadable_member_list_turns_everything_on(world: World, text: str | None) -> None:
    listing = world.plugin / MEMBERS
    listing.unlink()
    if text is not None:
        listing.write_text(text, encoding="utf-8")
    assert world.on("s1") == ON_BOTH


def test_the_member_list_marks_the_default_and_the_recommended_ones(world: World) -> None:
    listed = json.loads((world.plugin / MEMBERS).read_text(encoding="utf-8"))
    assert listed["default"] == "off"
    assert {m["id"]: m["recommended"] for m in listed["members"]} == {R: True, O: False}


# --- every session start says what is on ---


def test_a_session_with_nothing_on_offers_the_recommended_set_every_time(world: World) -> None:
    for session in ("s1", "s2"):
        said = world.start(session)
        assert "0 of 2 guardrails on" in said
        assert R in said and O not in said
        assert "chock_on.py" in said and "--recommended" in said


def test_a_session_start_names_every_member_that_is_on(world: World) -> None:
    world.write("user", choice(O))
    said = world.start("s1")
    assert f"1 of 2 guardrails on: {O}" in said
    assert "--recommended" not in said


# --- a turn end after a removal ---


def test_a_turn_end_passes_when_nothing_was_removed(world: World) -> None:
    world.write("user", choice(R))
    world.start("s1")
    world.write("user", choice(R, O))
    assert world.on("s1") == ON_BOTH
    assert not world.stop_refused("s1")


def test_no_later_start_of_a_session_drops_what_it_saw_on(world: World) -> None:
    world.write("user", choice(R, O))
    world.start("s1")
    world.write("user", choice(R))
    for source in ("compact", "resume", "startup", "clear"):
        world.start("s1", source=source)
        assert world.on("s1") == ON_BOTH, source
    assert world.on("s2") == {R}, "another session starts from the files"


# --- turning on needs no person ---


@pytest.mark.parametrize("client", MERGED_CLIENTS)
def test_the_hooks_let_an_agent_run_the_helper(tmp_path: Path, client: str) -> None:
    world = World(tmp_path, client)
    world.write("user", choice(R, O))
    call = shell(client, world.repo, f'python3 "{world.plugin / "scripts/chock_on.py"}" --recommended')
    assert not any_refused(world.commands, world.plugin, world.repo, call, world.home)


# --- the selection marks the recommended set ---


def test_a_selection_marks_recommended_members_and_none_is_on_for_it() -> None:
    entry = {"from": "catalog", "version": "1.0.0", "sha256": "a" * 64}
    plain = {
        "schema": 2,
        "client": "claude-code",
        "bundle": {"version": "1.0.0"},
        "catalog": {"source": "s", "ref": "b" * 40},
        "policies": [{**entry, "id": "one-policy"}, {**entry, "id": "two-policy"}],
    }
    marked = {**plain, "policies": [{**plain["policies"][0], "recommended": True}, plain["policies"][1]]}
    assert selection.recommended(selection.check(plain)) == []
    assert selection.recommended(selection.check(marked)) == ["one-policy"]
    assert selection.digest(marked) != selection.digest(plain), "a new mark is a new plugin version"


# --- a person's commands write the same file ---


def test_status_reads_a_new_plugin_as_off_until_chosen(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("HOME", str(world.home))
    monkeypatch.setenv("USERPROFILE", str(world.home))
    monkeypatch.chdir(world.repo)
    shutil.copytree(world.plugin, place.plugin_dir("claude-code", place.default_dest("claude-code"), BUNDLE_ID))
    marker = {"schema": 2, "client": "claude-code", "bundle": {"name": BUNDLE_ID}, "policies": []}
    (place.plugin_dir("claude-code", place.default_dest("claude-code"), BUNDLE_ID) / package.MARKER).write_text(
        json.dumps(marker), encoding="utf-8"
    )
    world.write("user", choice(O))
    assert cli.main(["status"]) == 0
    out = capsys.readouterr().out
    assert re.search(rf"{R} +off .*\(recommended\)", out) and re.search(rf"{O} +on ", out)
    assert "every member is on" not in out


def test_chock_bundle_off_and_on_work_on_a_hand_written_file(
    world: World, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("HOME", str(world.home))
    monkeypatch.setenv("USERPROFILE", str(world.home))
    monkeypatch.chdir(world.repo)
    world.write("user", choice(R, O))
    named = ["--bundle", BUNDLE_ID, "--scope", "user"]
    assert cli.main(["off", O, *named]) == 0
    assert world.on("s1") == {R}
    assert cli.main(["on", O, *named]) == 0
    assert world.on("s2") == ON_BOTH
