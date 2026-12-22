"""test_integrity downgrades to an ask only where an ask stops the change or reaches a person."""

from __future__ import annotations

from pathlib import Path

import pytest
from integrity_support import committed, gate, git, put
from test_test_integrity_ordinary import MERGED, THREE, T

from chock.gate.runner import judge


@pytest.mark.parametrize(("event", "verdict"), [("pre-commit", "ask"), ("ci", "block"), ("stop", "block")])
def test_a_merge_into_rows(tmp_path: Path, event: str, verdict: str) -> None:
    repo = committed(tmp_path, {T: THREE})
    put(repo, {T: MERGED})
    git(repo, "add", "-A")
    built = gate(tmp_path)
    built.write_text(built.read_text(encoding="utf-8").replace('["commit"]', '["commit", "tool_use"]'), "utf-8")
    base = "HEAD" if event == "ci" else None
    if event == "ci":
        git(repo, "commit", "-qm", "change")
        base = "HEAD~1"
    writes = {T: MERGED} if event == "stop" else None
    if event == "stop":
        git(repo, "reset", "-q")
    assert judge(built, event, None, repo, base=base, writes=writes)[1] == verdict
