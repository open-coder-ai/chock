"""The permission-mode rows are what the README line and docs/beside-a-sandbox.md claim, and no more."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from chock import evidence

ROOT = Path(__file__).resolve().parents[1]
PAGE = (ROOT / "docs" / "beside-a-sandbox.md").read_text(encoding="utf-8")
ROW = {
    "agent": "claude_code",
    "client": "Claude Code",
    "version": "2.1.330",
    "platform": "Windows",
    "mode": "auto mode",
    "tier": "block",
    "outcome": "refused",
    "date": "2026-11-20",
    "detail": "refused, no prompt",
    "record": "witness/permission-modes/x.md",
}


def test_every_mode_has_a_block_and_an_ask_with_the_outcome_its_tier_allows() -> None:
    rows = evidence.permission_modes()
    assert {(r.mode, r.tier) for r in rows} == {
        (m, t) for m in ("auto mode", "manual mode", "bypass permissions") for t in ("block", "ask")
    }
    assert {r.outcome for r in rows if r.tier == "block"} == {"refused"}
    assert {r.outcome for r in rows if r.tier == "ask"} == {"prompted"}


@pytest.mark.parametrize("field", sorted(ROW))
def test_a_row_missing_a_field_is_refused(field: str) -> None:
    with pytest.raises(evidence.EvidenceError):
        evidence.parse_permission_modes([{k: v for k, v in ROW.items() if k != field}])


@pytest.mark.parametrize(
    "bad",
    [
        {**ROW, "outcome": "prompted"},
        {**ROW, "tier": "warn"},
        {**ROW, "date": "last week"},
        {**ROW, "agent": "no-such-vendor"},
    ],
)
def test_a_row_that_overstates_or_misnames_is_refused(bad: dict) -> None:
    with pytest.raises(evidence.EvidenceError):
        evidence.parse_permission_modes([bad])


def test_a_mode_and_tier_recorded_twice_is_refused() -> None:
    with pytest.raises(evidence.EvidenceError):
        evidence.parse_permission_modes([ROW, {**ROW, "version": "2.1.331"}])


def test_the_page_carries_each_rows_mode_version_and_record() -> None:
    for row in evidence.permission_modes():
        assert f"| {row.mode} | {row.version} |" in PAGE
        assert row.record.replace("witness/permission-modes/", "") in PAGE


def test_the_page_marks_unwitnessed_clients_unmeasured_and_links_the_unattended_row() -> None:
    assert "Codex CLI full-auto and Cursor auto-run" in PAGE
    assert "| unmeasured |" in PAGE
    assert "concepts.md#what-an-ask-does-where-nobody-can-answer" in PAGE


def test_the_readme_line_names_no_other_client() -> None:
    text = (ROOT / "README.md").read_text(encoding="utf-8")
    block = re.search(r"<!-- derive:permission_modes -->(.*?)<!-- /derive:permission_modes -->", text, re.DOTALL)
    assert block, "the README lost its permission_modes block"
    assert "Claude Code" in block[1]
    assert "Codex" not in block[1] and "Cursor" not in block[1]
