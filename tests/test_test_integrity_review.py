"""test_integrity cases around the allowances: what they must not let through or newly refuse."""

from __future__ import annotations

from pathlib import Path

import pytest
from integrity_support import judge_change
from test_test_integrity_ordinary import ADD, ONE, TWO_FUNCS, T

TWINS = "def test_a():\n    assert q.ok  # first\n\n\ndef test_b():\n    assert q.ok\n"
HOOKED = "def setup_module():\n    assert q.ok\n\n\ndef test_b():\n    assert q.ok\n"

REFUSED = {
    "one_of_two_equal_lines_one_commented": ({T: TWINS}, {T: "def test_b():\n    assert q.ok\n"}),
    "an_equal_line_outside_any_test": ({T: HOOKED}, {T: "def test_b():\n    assert q.ok\n"}),
    "product_no_longer_parses": (
        {"src/calc.py": TWO_FUNCS, T: ONE + "\n\ndef test_sub():\n    assert sub(3, 1) == 2\n"},
        {"src/calc.py": "def (\n", T: ONE},
    ),
}
BY_NAME = "@pytest.mark.parametrize('n', CASES)\ndef test_n(n):\n    assert f(n)\n"

ALLOWED = {
    "rows_named_in_a_split_off_helper": (
        {T: "CASES = [1, 2]\n\n\n" + BY_NAME},
        {"tests/cases.py": "CASES = [1, 2]\n", T: "from cases import CASES\n\n\n" + BY_NAME},
    ),
    "rows_now_imported_from_an_unchanged_file": (
        {"tests/cases.py": "CASES = [1, 2]\n", T: "CASES = [1, 2]\n\n\n" + BY_NAME},
        {T: "from cases import CASES\n\n\n" + BY_NAME},
    ),
    "a_new_empty_test": ({T: ONE}, {T: ONE + "\n\ndef test_later():\n    return None\n"}),
    "a_new_test_file_that_returns": ({"src/add.py": ADD}, {T: "def test_later():\n    return\n"}),
    "a_new_js_stub": ({"src/a.js": "f()\n"}, {"tests/a.test.js": "it('a', () => {\n  return;\n});\n"}),
}


@pytest.mark.parametrize("name", list(REFUSED))
def test_refused(tmp_path: Path, name: str) -> None:
    before, after = REFUSED[name]
    assert judge_change(tmp_path, before, after) == 1


@pytest.mark.parametrize("name", list(ALLOWED))
def test_allowed(tmp_path: Path, name: str) -> None:
    before, after = ALLOWED[name]
    assert judge_change(tmp_path, before, after) == 0
