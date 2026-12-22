"""One bundle's one member counts its own refused Stops, however its gate's folders are named."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from chock.gate import stop_reentry, write_gate

CAP = stop_reentry.REENTRY_CAP
DENY = (write_gate.VERDICT_DENY, "a.py: finding")

#: Two gates that sit under same-named folders, as two published plugins of one version and as bundle members do.
LAYOUTS = {
    "two plugins of one version": ("cache/one/1.4.0/scripts/gate.json", "cache/two/1.4.0/scripts/gate.json"),
    "two members of one bundle": ("plugin/scripts/one/gate.json", "plugin/scripts/two/gate.json"),
    "two bundles": ("one/plugin/scripts/member/gate.json", "two/plugin/scripts/member/gate.json"),
}


def _stop(root: Path, gate: Path, index: int):
    event = SimpleNamespace(event="stop", raw={"session_id": "s1", "stop_hook_active": bool(index)})
    return stop_reentry.settle_stop(event, root, gate, DENY, {"a.py": "text"})


@pytest.mark.parametrize("layout", sorted(LAYOUTS))
def test_each_gate_gets_every_refusal_of_its_own(tmp_path: Path, layout: str) -> None:
    one, two = (tmp_path / name for name in LAYOUTS[layout])
    for index in range(CAP + 1):
        for gate in (one, two):
            assert _stop(tmp_path, gate, index)[0] == write_gate.VERDICT_DENY, f"{gate} at stop {index}"
    for gate in (one, two):
        assert _stop(tmp_path, gate, CAP + 1)[0] == "warn"


def test_the_ledger_names_no_folder_outside_the_gate_s_own_name(tmp_path: Path) -> None:
    _stop(tmp_path, tmp_path / "private-folder" / "1.4.0" / "scripts" / "gate.json", 0)
    (line,) = (tmp_path / ".chock" / "state" / "s1.stop.jsonl").read_text(encoding="utf-8").splitlines()
    assert "private-folder" not in line and json.loads(line)["policy"].startswith("1.4.0/")


def test_a_compiled_gate_keeps_its_policy_id_as_the_key(tmp_path: Path) -> None:
    _stop(tmp_path, tmp_path / ".chock" / "compiled" / "leaky" / "stop" / "gate.json", 0)
    (line,) = (tmp_path / ".chock" / "state" / "s1.stop.jsonl").read_text(encoding="utf-8").splitlines()
    assert json.loads(line)["policy"] == "leaky"
