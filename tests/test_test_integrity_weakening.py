"""test_integrity still refuses weakened tests, including the shapes beside the ones it now allows."""

from __future__ import annotations

from pathlib import Path

import pytest
from integrity_support import judge_change
from test_test_integrity_ordinary import ADD, HELPED, MERGED, ONE, REPEATED, THREE, TWO_FUNCS, TWO_TESTS, T

ROWS = MERGED
FEWER_ROWS = MERGED.replace(", (3, 3, 6)", "")
GO = "tests/add_test.go"
GO_TEST = "func TestAdd(t *testing.T) {\n\tcheck(t, add(1, 2))\n}\n"
JS = "tests/a.test.js"
JS_TEST = "it('a', () => {\n  run();\n});\n"

# Refused before this change: each must stay refused.
STILL = {
    "assertion_removed": ({T: ONE + "    assert add(0, 0) == 0\n"}, {T: ONE}),
    "assertion_commented_out": ({T: ONE}, {T: "def test_a():\n    # assert add(1, 2) == 3\n    pass\n"}),
    "test_file_deleted": ({T: ONE}, {T: None}),
    "test_without_assert_deleted": ({T: "def test_import():\n    import app\n"}, {T: None}),
    "file_in_test_dir_with_asserts_deleted": (
        {"tests/checks.py": "def verify(x):\n    assert x\n"},
        {"tests/checks.py": None},
    ),
    "snapshot_deleted": (
        {"tests/__snapshots__/a.test.js.snap": "exports[`a`] = `1`;\n"},
        {"tests/__snapshots__/a.test.js.snap": None},
    ),
    "test_deleted_code_kept": ({"src/add.py": ADD, T: ONE}, {T: None}),
    "test_deleted_other_code_deleted": (
        {"src/other.py": "def other():\n    return 1\n", T: ONE},
        {"src/other.py": None, T: None},
    ),
    "one_test_deleted_code_kept": ({"src/calc.py": TWO_FUNCS, T: TWO_TESTS}, {T: ONE}),
    "one_test_deleted_code_renamed": (
        {"src/calc.py": TWO_FUNCS, T: TWO_TESTS},
        {"src/calc.py": TWO_FUNCS.replace("def sub", "def minus"), T: ONE},
    ),
    "merge_drops_a_case": ({T: THREE}, {T: FEWER_ROWS}),
    "helper_never_called": ({T: REPEATED}, {T: HELPED.split("\n\n\ndef test_one")[0] + "\n"}),
    "helper_called_once": ({T: REPEATED}, {T: HELPED.split("\n\n\ndef test_two")[0] + "\n"}),
    "one_of_two_equal_asserts_removed": (
        {T: "def test_q():\n    assert q.pop()\n    assert q.pop()\n"},
        {T: "def test_q():\n    assert q.pop()\n"},
    ),
    "assert_after_return_in_helper": (
        {T: REPEATED},
        {T: HELPED.replace("    assert r.ok", "    return\n    assert r.ok")},
    ),
    "dummy_added": ({T: ONE}, {T: ONE + "    assert True\n"}),
    "data_file_deleted": ({"tests/data/names.txt.json": "[1]\n", T: ONE}, {"tests/data/names.txt.json": None}),
}

# Allowed before this change: each must now be refused.
NEW = {
    "return_first": ({T: ONE}, {T: "def test_a():\n    return\n    assert add(1, 2) == 3\n"}),
    "return_first_after_docstring": (
        {T: ONE},
        {T: 'def test_a():\n    """d."""\n    return None\n    assert add(1, 2) == 3\n'},
    ),
    "js_return_first": ({JS: JS_TEST}, {JS: JS_TEST.replace("  run();", "  return;\n  run();")}),
    "renamed_out_of_collection": ({T: ONE}, {T: ONE.replace("def test_a", "def _test_a")}),
    "class_renamed_out_of_collection": (
        {T: "class TestAdd:\n    def test_a(self):\n        assert add(1, 2) == 3\n"},
        {T: "class SkipAdd:\n    def test_a(self):\n        assert add(1, 2) == 3\n"},
    ),
    "go_renamed": ({GO: GO_TEST}, {GO: GO_TEST.replace("func TestAdd", "func testAdd")}),
    "file_renamed_out_of_collection": ({T: ONE}, {T: None, "tests/add_cases.py": ONE}),
    "parametrize_row_removed": ({T: ROWS}, {T: FEWER_ROWS}),
    "row_removed_from_a_named_list": (
        {T: "CASES = [1, 2]\n\n\n@pytest.mark.parametrize('n', CASES)\ndef test_n(n):\n    assert f(n)\n"},
        {T: "CASES = [1]\n\n\n@pytest.mark.parametrize('n', CASES)\ndef test_n(n):\n    assert f(n)\n"},
    ),
}


@pytest.mark.parametrize("name", list(STILL))
def test_a_weakening_refused_before_is_still_refused(tmp_path: Path, name: str) -> None:
    before, after = STILL[name]
    assert judge_change(tmp_path, before, after) == 1


@pytest.mark.parametrize("name", list(NEW))
def test_a_weakening_missed_before_is_refused(tmp_path: Path, name: str) -> None:
    before, after = NEW[name]
    assert judge_change(tmp_path, before, after) == 1
