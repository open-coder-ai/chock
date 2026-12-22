"""test_integrity allows ordinary changes that only look like a weakened test."""

from __future__ import annotations

from pathlib import Path

import pytest
from integrity_support import verdict_of

T = "tests/test_add.py"
ADD = "def add(a, b):\n    return a + b\n"
ONE = "def test_a():\n    assert add(1, 2) == 3\n"

THREE = (
    "def test_one():\n    assert add(1, 2) == 3\n\n\n"
    "def test_two():\n    assert add(2, 2) == 4\n\n\n"
    "def test_three():\n    assert add(3, 3) == 6\n"
)
MERGED = (
    "import pytest\n\n\n"
    '@pytest.mark.parametrize("a, b, total", [(1, 2, 3), (2, 2, 4), (3, 3, 6)])\n'
    "def test_add(a, b, total):\n    assert add(a, b) == total\n"
)
REPEATED = (
    "def test_one():\n    r = run(1)\n    assert r.ok\n\n\n"
    "def test_two():\n    r = run(2)\n    assert r.ok\n\n\n"
    "def test_three():\n    r = run(3)\n    assert r.ok\n"
)
HELPED = (
    "def check(n):\n    r = run(n)\n    assert r.ok\n\n\n"
    "def test_one():\n    check(1)\n\n\ndef test_two():\n    check(2)\n\n\ndef test_three():\n    check(3)\n"
)
TWO_FUNCS = ADD + "\n\ndef sub(a, b):\n    return a - b\n"
TWO_TESTS = ONE + "\n\ndef test_sub():\n    assert sub(3, 1) == 2\n"

ORDINARY = {
    "comment_removed": ({T: "# we assert that add works\n" + ONE}, {T: ONE}),
    "trailing_comment_removed": (
        {T: "def test_a():\n    x = 1  # expect one\n    assert x\n"},
        {T: "def test_a():\n    x = 1\n    assert x\n"},
    ),
    "docstring_removed": ({T: 'def test_a():\n    """It should."""\n    assert add(1, 2) == 3\n'}, {T: ONE}),
    "module_docstring_removed": ({T: '"""What we expect:\nadd should work."""\n\n' + ONE}, {T: ONE}),
    "js_comment_removed": (
        {"tests/a.test.js": "// we expect add to work\n/*\n * should hold\n */\nit('a', () => { f(); });\n"},
        {"tests/a.test.js": "it('a', () => { f(); });\n"},
    ),
    "require_resolve_to_import": (
        {"tests/a.test.js": "const p = require.resolve('./a');\nit('a', () => { f(p); });\n"},
        {"tests/a.test.js": "import p from './a?url';\nit('a', () => { f(p); });\n"},
    ),
    "import_of_expect_removed": (
        {"tests/a.test.js": "const { expect } = require('chai');\nit('a', () => { f(); });\n"},
        {"tests/a.test.js": "it('a', () => { f(); });\n"},
    ),
    "package_marker_deleted": ({"tests/__init__.py": "", T: ONE}, {"tests/__init__.py": None}),
    "helper_without_tests_deleted": (
        {"tests/util.py": "def make():\n    return 1\n", T: ONE},
        {"tests/util.py": None},
    ),
}

#: Ordinary too, but the change cannot prove it from its text: a person is asked.
ASKED = {
    "merged_into_parametrize": ({T: THREE}, {T: MERGED}),
    "moved_to_helper": ({T: REPEATED}, {T: HELPED}),
    "moved_to_helper_file": (
        {T: REPEATED},
        {
            "tests/helpers.py": "def check(n):\n    r = run(n)\n    assert r.ok\n",
            T: "from helpers import check\n\n\n" + HELPED.split("\n\n\n", 1)[1],
        },
    ),
    "test_deleted_with_its_code": ({"src/add.py": ADD, T: ONE}, {"src/add.py": None, T: None}),
    "one_test_deleted_with_its_function": (
        {"src/calc.py": TWO_FUNCS, T: TWO_TESTS},
        {"src/calc.py": ADD, T: ONE},
    ),
}


@pytest.mark.parametrize("name", list(ORDINARY))
def test_an_ordinary_change_is_allowed(tmp_path: Path, name: str) -> None:
    before, after = ORDINARY[name]
    assert verdict_of(tmp_path, before, after) == "allow"


@pytest.mark.parametrize("name", list(ASKED))
def test_an_unproven_ordinary_change_is_asked(tmp_path: Path, name: str) -> None:
    before, after = ASKED[name]
    assert verdict_of(tmp_path, before, after) == "ask"
