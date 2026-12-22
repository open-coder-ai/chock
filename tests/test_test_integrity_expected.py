"""`ask_on_changed_expected`: an expected value changed with no product edit asks, only when a gate sets it."""

from __future__ import annotations

from pathlib import Path

import pytest
from integrity_support import ASK_PARAM, committed, gate, judge_change, put
from test_test_integrity_ordinary import ADD, ONE, T

from chock.gate.runner import EXIT_ASK, run

CHANGED = ONE.replace("== 3", "== 4")
JS = "tests/a.test.js"
BASE = {"src/add.py": ADD, T: ONE, "README.md": "r\n"}

ASKED = {
    "number": (BASE, {T: CHANGED}),
    "string": ({T: "def test_a():\n    assert name() == 'a'\n"}, {T: "def test_a():\n    assert name() == 'b'\n"}),
    "boolean": ({T: "def test_a():\n    assert ok() is True\n"}, {T: "def test_a():\n    assert ok() is False\n"}),
    "js": ({JS: "expect(add(1, 2)).toBe(3);\n"}, {JS: "expect(add(1, 2)).toBe(-3);\n"}),
    "with_a_doc_edit": (BASE, {T: CHANGED, "README.md": "new\n"}),
}
SILENT = {
    "with_a_product_edit": (BASE, {T: CHANGED, "src/add.py": ADD + "\n"}),
    "with_a_new_product_file": (BASE, {T: CHANGED, "src/new.py": "x = 1\n"}),
    "with_a_product_deletion": (BASE, {T: CHANGED, "src/add.py": None}),
    "call_changed_too": (BASE, {T: ONE.replace("add(1, 2) == 3", "total(1, 2) == 4")}),
    "new_assertion": (BASE, {T: ONE + "    assert add(2, 2) == 4\n"}),
    "setup_value_changed": ({T: ONE + "    n = 1\n"}, {T: ONE + "    n = 2\n"}),
}


@pytest.mark.parametrize("name", list(ASKED))
def test_a_changed_expected_value_is_refused_at_a_hook(tmp_path: Path, name: str) -> None:
    before, after = ASKED[name]
    assert judge_change(tmp_path, before, after, **{ASK_PARAM: True}) == 1


@pytest.mark.parametrize("name", list(ASKED))
def test_it_is_off_unless_the_gate_sets_it(tmp_path: Path, name: str) -> None:
    before, after = ASKED[name]
    assert judge_change(tmp_path, before, after) == 0


@pytest.mark.parametrize("name", list(SILENT))
def test_it_stays_silent(tmp_path: Path, name: str) -> None:
    before, after = SILENT[name]
    assert judge_change(tmp_path, before, after, **{ASK_PARAM: True}) == 0


def _tool_use(tmp_path: Path, files: dict, writes: dict) -> tuple[Path, int]:
    repo = committed(tmp_path, BASE)
    put(repo, files)
    built = gate(tmp_path, **{ASK_PARAM: True})
    built.write_text(built.read_text(encoding="utf-8").replace('["commit"]', '["commit", "tool_use"]'), "utf-8")
    return repo, run(built, "pre-tool-use", None, repo, writes=writes)


def test_at_tool_use_it_is_an_ask_that_names_the_way_out(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    _, code = _tool_use(tmp_path, {}, {T: CHANGED})
    assert code == EXIT_ASK
    assert "Any product edit" in capsys.readouterr().err


def test_a_product_edit_already_on_disk_silences_it_at_tool_use(tmp_path: Path) -> None:
    _, code = _tool_use(tmp_path, {"src/add.py": ADD + "\n"}, {T: CHANGED})
    assert code == 0
