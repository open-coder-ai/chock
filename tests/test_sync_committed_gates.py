"""`sync --committed` for an agent: a changed gate file refuses, and SessionStart claims armed only when it is."""

from __future__ import annotations

import importlib.util
import io
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_sync_committed_arms import GATE, HOOK, RUNNER, _arm, _clone, _git, _modify, origin

from chock import cli
from chock.gate.sessionstart import _armed

__all__ = ["origin"]  # the shared fixture: a synced, committed repository


def _delete(root: Path, rel: str) -> None:
    (root / rel).unlink()


def _stage_change(root: Path, rel: str) -> None:
    _modify(root, rel)
    _git(root, "add", rel)


@pytest.mark.parametrize(
    ("change", "rel"),
    [(_delete, HOOK), (_modify, GATE), (_stage_change, GATE), (_delete, RUNNER)],
    ids=["deleted-hook", "modified-hook", "staged-change", "deleted-runner"],
)
def test_an_agent_is_refused_when_a_committed_gate_file_is_changed(
    origin: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], change, rel: str
) -> None:
    clone = _clone(origin)
    change(clone, rel)
    assert _arm(clone, monkeypatch) == 1
    err = capsys.readouterr().err
    assert "a person runs `chock sync` from their own shell" in err and rel in err
    assert not _armed(clone)


def _session_start(clone: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[str, list[int]]:
    """The committed SessionStart handler, its `chock sync --committed` subprocess answered in this process."""
    spec = importlib.util.spec_from_file_location("chock_arm_runtime", clone / ".chock" / "bin" / "claude_code.py")
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    codes: list[int] = []

    def run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        if "chock" not in argv:
            return subprocess.run(argv, **{"check": False, **kwargs})
        codes.append(cli.main(argv[argv.index("chock") + 1 :]))
        return subprocess.CompletedProcess(argv, codes[-1], "", "")

    stub = SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired)
    monkeypatch.setattr(runtime, "_chock_subprocess", stub)
    monkeypatch.setattr(runtime, "_chock_importable", lambda: True)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(clone))
    monkeypatch.setenv("CLAUDECODE", "1")
    payload = {"hook_event_name": "SessionStart", "session_id": "s", "transcript_path": "/t"}
    out = io.StringIO()
    assert runtime.main(stdin=io.StringIO(json.dumps(payload)), stdout=out, exit=False) == 0
    return out.getvalue(), codes


@pytest.mark.parametrize("changed", [False, True], ids=["clean", "changed-gate"])
def test_the_session_start_hook_claims_armed_only_when_it_is(
    origin: Path, monkeypatch: pytest.MonkeyPatch, changed: bool
) -> None:
    clone = _clone(origin)
    if changed:
        _modify(clone, GATE)

    said, codes = _session_start(clone, monkeypatch)

    assert codes == [int(changed)]
    assert ("NOT installed" in said) is changed
    assert ("armed them now" in said) is not changed
    assert _armed(clone) is not changed
