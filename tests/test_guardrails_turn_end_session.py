"""The turn-end check refuses a Stop in a session during which a member it saw on stopped being chosen."""

from __future__ import annotations

from pathlib import Path

import pytest
from bundle_fixtures import GATE_ID, GUARD_ID
from guardrails_support import MERGED_CLIENTS
from test_guardrails_turn_end import _at_turn_end, _switch


@pytest.fixture
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    monkeypatch.setenv("HOME", str(path))
    monkeypatch.setenv("USERPROFILE", str(path))
    return path


@pytest.mark.parametrize("client", MERGED_CLIENTS)
def test_a_removal_during_the_session_refuses_its_turn_end(
    tmp_path: Path, home: Path, client: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    repo, judge, hook = _at_turn_end(client, tmp_path, home)
    _switch(repo, monkeypatch, "on", GUARD_ID)
    hook("s1")
    assert judge() == "allowed"
    _switch(repo, monkeypatch, "off", GUARD_ID)
    assert judge() == "refused", "this session saw it on"
    assert judge("s2") == "allowed", "a session that began after the change"
    _switch(repo, monkeypatch, "on", GATE_ID)
    hook("s2")
    assert judge("s2") == "allowed", "turning one on removes nothing"
    _switch(repo, monkeypatch, "off", GATE_ID)
    assert judge("s2") == "refused"
