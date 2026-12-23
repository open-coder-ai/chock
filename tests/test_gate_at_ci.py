"""`at_ci: block` beside `action: ask`: people are asked while they work, and `ci` fails the check."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml
from conftest import init_repo, stage
from test_gate_logging import compiled_gate, read_log

from chock.gate.build import build_gate_json
from chock.gate.runner import GATE_LOG_ENV, judge
from chock.gate.runner.headread import _head_forget
from chock.validation.checks_gate_shape import _validate_gate
from chock.validation.report import Report

MARKER = "found-value"
HINT = "a made-up value is replaced with a placeholder"
BASE = {"on": ["commit", "tool_use"], "action": "ask", "message": "looks like a secret"}
REGEX = {**BASE, "kind": "content_regex", "params": {"content_pattern": MARKER}}
SCRIPT = {**BASE, "kind": "script", "params": {"script": "scan.py"}}
#: Exits with the code the file's text names, so one script covers a block, an ask and a warn.
SCAN = """import json, sys
text = "".join(json.load(sys.stdin)["writes"].values())
if "found-value" not in text:
    sys.exit(0)
print("found it", file=sys.stderr)
sys.exit(4 if "gently" in text else 3 if "asking" in text else 1)
"""


def _repo(tmp_path: Path, text: str = f"x = '{MARKER}'\n") -> Path:
    init_repo(tmp_path)
    (tmp_path / "scan.py").write_text(SCAN, encoding="utf-8")
    stage(tmp_path, "base.txt", "base\n")
    stage(tmp_path, "scan.py", SCAN)
    _commit(tmp_path)
    stage(tmp_path, "app.py", text)
    return tmp_path


def _commit(repo: Path) -> None:
    import subprocess

    subprocess.run(["git", "commit", "-qm", "c"], cwd=repo, check=True)
    _head_forget()


def _ci(repo: Path, spec: dict) -> tuple[int, str]:
    _commit(repo)
    return judge(compiled_gate(repo, "scan", spec), "ci", None, repo, base="HEAD~1")


@pytest.mark.parametrize("spec", [REGEX, SCRIPT], ids=["content_regex", "script"])
def test_ci_fails_only_with_the_field(tmp_path: Path, spec: dict, capsys: pytest.CaptureFixture) -> None:
    repo = _repo(tmp_path)
    assert _ci(repo, {**spec, "at_ci": "block"}) == (1, "block")
    said = capsys.readouterr()
    assert HINT in said.err
    assert "CHOCK_ALLOW" not in said.err + said.out
    assert judge(compiled_gate(repo, "scan", spec), "ci", None, repo, base="HEAD~1") == (0, "ask")
    said = capsys.readouterr()
    assert "::warning title=chock scan::" in said.out
    assert HINT not in said.out + said.err


@pytest.mark.parametrize(("text", "verdict"), [("asking", (1, "block")), ("gently", (0, "warn"))])
def test_a_scripts_own_ask_fails_ci_and_its_warn_does_not(tmp_path: Path, text: str, verdict: tuple) -> None:
    assert _ci(_repo(tmp_path, f"{MARKER} {text}\n"), {**SCRIPT, "at_ci": "block"}) == verdict


@pytest.mark.parametrize("spec", [REGEX, SCRIPT], ids=["content_regex", "script"])
@pytest.mark.parametrize("event", ["pre-commit", "pre-tool-use", "stop"])
def test_no_other_surface_changes(tmp_path: Path, spec: dict, event: str, capsys: pytest.CaptureFixture) -> None:
    repo = _repo(tmp_path)
    writes = None if event == "pre-commit" else {"app.py": f"{MARKER}\n"}
    said = []
    for gate in (spec, {**spec, "at_ci": "block"}):
        outcome = judge(compiled_gate(repo, "scan", gate), event, None, repo, writes=writes)
        said.append((outcome, capsys.readouterr().err))
    assert said[0] == said[1]
    assert said[0][0][1] == "ask"


@pytest.mark.parametrize(("level", "verdict"), [("ask", (0, "ask")), ("observe", (0, "warn"))])
def test_a_rollout_level_lowers_it_as_it_lowers_a_block(tmp_path: Path, level: str, verdict: tuple) -> None:
    repo = _repo(tmp_path)
    (repo / ".chock").mkdir(exist_ok=True)
    stage(repo, ".chock/config.yaml", f"rollout: {level}\n")
    _commit(repo)
    stage(repo, "app.py", f"y = '{MARKER}'\nz = 1\n")
    assert _ci(repo, {**REGEX, "at_ci": "block"}) == verdict


def test_the_log_records_what_ci_did(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(GATE_LOG_ENV, raising=False)
    repo = _repo(tmp_path)
    _ci(repo, {**REGEX, "at_ci": "block"})
    assert [record["verdict"] for record in read_log(repo)] == ["block"]


@pytest.mark.parametrize("action", ["block", "warn"])
def test_the_field_does_nothing_beside_another_action(tmp_path: Path, action: str) -> None:
    repo = _repo(tmp_path)
    without = _ci(repo, {**REGEX, "action": action})
    assert judge(compiled_gate(repo, "scan", {**REGEX, "action": action, "at_ci": "block"}), "ci", None, repo,
                 base="HEAD~1") == without  # fmt: skip


def _policy(tmp_path: Path, **gate: object) -> Path:
    pack = tmp_path / "pack"
    pack.mkdir()
    manifest = {"id": "pack", "name": "pack", "version": "0.0.1", "description": "d", "artifact": "hook"}
    manifest["hook"] = {"gate": {**REGEX, **gate}}
    (pack / "manifest.yaml").write_text(yaml.safe_dump(manifest), encoding="utf-8")
    return pack


def test_the_compiled_gate_carries_it_only_when_declared(tmp_path: Path) -> None:
    built = build_gate_json(_policy(tmp_path, at_ci="block"), tmp_path)
    assert built["at_ci"] == "block"
    (tmp_path / "other").mkdir()
    plain = build_gate_json(_policy(tmp_path / "other"), tmp_path)
    assert json.dumps(plain) == json.dumps({k: v for k, v in built.items() if k != "at_ci"})


@pytest.mark.parametrize(
    "gate",
    [{"at_ci": "ask"}, {"at_ci": "warn"}, {"at_ci": True}, {"at_ci": "block", "action": "block"},
     {"at_ci": "block", "action": "warn"}],
    ids=["ask", "warn", "bool", "beside-block", "beside-warn"],
)  # fmt: skip
def test_validation_refuses_every_other_shape(gate: dict) -> None:
    report = Report()
    _validate_gate({**REGEX, **gate}, "gate", report, tool_use_allowed=True)
    assert any("at_ci" in finding.message for finding in report.errors)


def test_validation_takes_the_field_beside_ask() -> None:
    report = Report()
    _validate_gate({**REGEX, "at_ci": "block"}, "gate", report, tool_use_allowed=True)
    assert not report.errors
