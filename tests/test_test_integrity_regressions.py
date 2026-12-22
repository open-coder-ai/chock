"""test_integrity cases from review: each is refused or asked, never allowed, and stays fast on crafted text."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from integrity_support import judge_change

ADD = "def add(a, b):\n    return a + b\n"
T = "tests/test_add.py"
ONE = "def test_a():\n    assert add(1, 2) == 3\n"
TWIN = "def test_a():\n    assert q.ok\n\n\ndef test_b():\n    assert q.ok\n"
ROWS = "import pytest\n\n\n@pytest.mark.parametrize('n', [1, 2])\ndef test_b(n):\n    assert q.ok\n"
TWICE = "def check():\n    assert q.ok\n\n\ndef test_b():\n    check()\n    check()\n"
RUNS = (
    "def test_a():\n    assert add(1, 2) == 3\n\n\ndef test_cli():\n    assert subprocess.run(['x']).returncode == 0\n"
)
UTILS = "def test_u():\n    assert slug('A') == 'a'\n"

GROUPS: dict[str, tuple[dict, dict]] = {
    "1_parametrize_with_dummy_rows": ({T: TWIN}, {T: ROWS}),
    "1_helper_called_twice": ({T: TWIN}, {T: TWICE}),
    "2_def_becomes_assignment": (
        {"src/add.py": ADD, T: ONE},
        {"src/add.py": "add = sum\n", T: ""},
    ),
    "2_unrelated_test_calls_run": (
        {"src/tool.py": "def run():\n    return 1\n\n\ndef main():\n    return run()\n", "src/add.py": ADD, T: RUNS},
        {"src/tool.py": "def main():\n    return 1\n", T: ONE},
    ),
    "2_module_and_function_renamed": (
        {"src/add.py": ADD, T: ONE},
        {"src/add.py": None, "src/plus.py": ADD.replace("add", "plus"), T: ""},
    ),
    "3_python_same_stem_elsewhere": (
        {
            "src/utils.py": "def slug(s):\n    return s\n",
            "scripts/old/utils.py": "x = 1\n",
            "tests/test_utils.py": UTILS,
        },
        {"scripts/old/utils.py": None, "tests/test_utils.py": None},
    ),
    "3_typescript_index": (
        {
            "src/index.ts": "a\n",
            "demo/index.ts": "b\n",
            "tests/index.test.ts": "it('a', () => { expect(a).toBe(1) });\n",
        },
        {"demo/index.ts": None, "tests/index.test.ts": None},
    ),
    "3_go_util": (
        {
            "pkg/util.go": "package a\n",
            "old/util.go": "package b\n",
            "tests/util_test.go": "func TestU(t *testing.T) {}\n",
        },
        {"old/util.go": None, "tests/util_test.go": None},
    ),
    "4_conftest_autouse": (
        {"tests/conftest.py": "import pytest\n\n\n@pytest.fixture(autouse=True)\ndef net():\n    block()\n"},
        {"tests/conftest.py": None},
    ),
    "4_js_setup_hook": (
        {"tests/setup.js": "const e = console.error;\nconsole.error = (m) => { throw new Error(m); };\n"},
        {"tests/setup.js": None},
    ),
    "4_yaml_case_table": ({"tests/cases.yaml": "- in: 1\n  out: 2\n"}, {"tests/cases.yaml": None}),
    "4_deno_test": ({"tests/math.ts": "Deno.test('a', () => { check(1) });\n"}, {"tests/math.ts": None}),
    "4_python_case_table": ({"tests/table.py": "CASES = [\n    (1, 2),\n]\n"}, {"tests/table.py": None}),
    "4_doctest_removed": (
        {T: 'def test_a():\n    """>>> assert add(1, 2) == 3"""\n    add(1, 2)\n'},
        {T: "def test_a():\n    add(1, 2)\n"},
    ),
    "unclosed_comment_opener_in_a_string": (
        {"tests/a.test.js": "const s = `\n/*`;\nit('a', () => { expect(a).toBe(1) });\n"},
        {"tests/a.test.js": "const s = `\n/*`;\n"},
    ),
    "5_long_expression": ({T: ONE}, {T: "def test_a():\n    x = " + "1+" * 60000 + "1\n"}),
}


@pytest.mark.parametrize("name", list(GROUPS))
def test_refused_or_asked(tmp_path: Path, name: str) -> None:
    before, after = GROUPS[name]
    assert judge_change(tmp_path, before, after) == 1


CRAFTED = {
    "js_import_spaces": ("tests/a.test.js", "import " + " " * 3200 + "x"),
    "py_import_spaces": (T, "from a import" + " " * 20000 + "!"),
    "open_quotes": ("tests/a.test.js", 'expect("' + '\\"' * 20000),
    "ruby_do": ("tests/a_spec.rb", "it" + " do" * 3000 + " " * 20000 + "x"),
}


@pytest.mark.parametrize("name", list(CRAFTED))
def test_a_crafted_line_is_judged_quickly(tmp_path: Path, name: str) -> None:
    path, line = CRAFTED[name]
    started = time.monotonic()
    judge_change(tmp_path, {path: "a\n"}, {path: line + "\n"}, ask_on_changed_expected=True)
    assert time.monotonic() - started < 5
