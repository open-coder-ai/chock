"""A rebuild over a 1.4 plugin keeps its guards on when the rebuilt plugin runs them from shared files."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_plugin_shared_copy import GATES, GUARDS, SHARED, _members, _payload, _refused, _run
from upgrade_world import Rebuilt

from chock.guardrails.plugin import MEMBERS


def test_a_rebuild_over_1_4_keeps_every_member_judging_through_shared_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    world = Rebuilt(tmp_path, monkeypatch)
    world.members = _members(tmp_path / "shared-members")
    ids = sorted((*GATES, *GUARDS))
    world.install()
    world.as_1_4(*ids)
    world.install()
    assert json.loads((world.plugin / MEMBERS).read_text(encoding="utf-8"))["picked"] is True
    assert (world.plugin / SHARED).is_dir()
    assert "def _chock_shared" in (world.plugin / "scripts" / "demo-guard-rm" / "parsing.py").read_text("utf-8")
    for member_id in ids:
        for bad in (True, False):
            procs = _run(world.plugin, world.repo, _payload("claude", world.repo, member_id, bad=bad))
            assert _refused(procs) == bad, (member_id, bad, [p.stdout + p.stderr for p in procs])
