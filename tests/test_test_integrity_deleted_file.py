"""A deleted test file has no line for a waiver, so a person confirms it through `CHOCK_ALLOW`."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from conftest import baseline_policy, build_test_gate_json
from integrity_support import committed, git, put

from chock.gate.runner import KINDS, GateContext, judge

TEST_A = "def test_a():\n    assert a() == 1\n    assert a() != 2\n"
TEST_B = "def test_b():\n    assert b() == 1\n    assert b() != 2\n"
A, B = "tests/test_a.py", "tests/test_b.py"
POLICY = "test-integrity"


def installed_gate(tmp_path: Path) -> Path:
    """The gate where a sync puts it: the policy id an override names is read from that path."""
    folder = tmp_path / ".chock" / "compiled" / POLICY / "git-hook"
    folder.mkdir(parents=True)
    return build_test_gate_json(folder, baseline_policy(POLICY))


def changed(tmp_path: Path, after: dict) -> Path:
    repo = committed(tmp_path, {A: TEST_A, B: TEST_B})
    put(repo, after)
    git(repo, "add", "-A")
    return repo


def judged(tmp_path: Path, after: dict, event: str = "pre-commit", **options: object) -> tuple[int, str]:
    return judge(installed_gate(tmp_path), event, None, changed(tmp_path, after), **options)


def test_a_person_is_told_how_to_confirm_a_deleted_file(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    assert judged(tmp_path, {A: None}) == (1, "block")
    said = capsys.readouterr().err
    assert f"CHOCK_ALLOW={POLICY}" in said
    assert f"{A}: test file deleted" in said
    assert "chock: test-removal-reviewed" not in said


def test_a_persons_confirmation_allows_deleted_files(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHOCK_ALLOW", POLICY)
    assert judged(tmp_path, {A: None, B: None}) == (0, "allow")


def test_an_agent_cannot_confirm_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    monkeypatch.setenv("CLAUDECODE", "1")
    monkeypatch.setenv("CHOCK_ALLOW", POLICY)
    assert judged(tmp_path, {A: None})[0] == 1
    assert "CHOCK_ALLOW" not in capsys.readouterr().err


@pytest.mark.parametrize(
    "other",
    [
        {B: "def test_b():\n    b()\n"},
        {B: TEST_B + "    assert True\n"},
        {B: TEST_B.replace("def test_b():\n", "def test_b():\n    return\n")},
    ],
    ids=["weakened", "vacuous", "returns-early"],
)
def test_any_other_refusal_stays_a_block(tmp_path: Path, other: dict, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHOCK_ALLOW", POLICY)
    assert judged(tmp_path, {A: None, **other}) == (1, "block")


@pytest.mark.parametrize(("event", "confirmable"), [("commit", True), ("agent-commit", True), ("tool_use", False)])
def test_only_a_git_event_can_be_confirmed(tmp_path: Path, event: str, confirmable: bool) -> None:
    spec = json.loads(installed_gate(tmp_path).read_text(encoding="utf-8"))
    result = KINDS["test_integrity"](GateContext(changed(tmp_path, {A: None})), spec["params"], event)
    assert (result.allowed, result.confirmable) == (False, confirmable)


def test_ci_has_nobody_to_ask(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("CHOCK_ALLOW", POLICY)
    repo = changed(tmp_path, {A: None})
    git(repo, "commit", "-qm", "delete")
    assert judge(installed_gate(tmp_path), "ci", None, repo, base="HEAD~1") == (1, "block")
