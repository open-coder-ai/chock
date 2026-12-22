"""test_integrity cases from the second review: none is allowed, each stays in time."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from integrity_support import ASK_PARAM, committed, gate, git, put, verdict_of

from chock.gate.runner import judge

T = "tests/test_a.py"
ONE = "def test_a():\n    assert add(1, 2) == 3\n"
KEPT = {T: ONE}
ROWS = "@pytest.mark.parametrize('n', [1, 2, 3])\ndef test_n(n):\n    assert f(n)\n"
DEEP = "\n\ndef test_deep():\n    x = " + "1+" * 3000 + "1\n    assert x\n"
#: Past the parser's depth on every supported version, and far under the size limit.
DEEPER = DEEP.replace("1+" * 3000, "1+" * 20_000)
BY_CALL = "from rows import rows\n\n\n@pytest.mark.parametrize('n', rows())\ndef test_n(n):\n    assert f(n)\n"
BY_ATTR = "from rows import Rows\n\n\n@pytest.mark.parametrize('n', Rows.ALL)\ndef test_n(n):\n    assert f(n)\n"
ONE_ROW = "@pytest.mark.parametrize('n', [1])\ndef test_n(n):\n    assert f(n)\n"


def _deleted(path: str, text: str) -> tuple[dict, dict]:
    return ({path: text, **KEPT}, {path: None})


CASES: dict[str, tuple[str, dict, dict]] = {
    "1_node_smoke": (
        "ask",
        *_deleted("tests/smoke.js", "function main() {\n  if (run() !== 1) process.exit(1);\n}\nmain();\n"),
    ),
    "1_python_check": (
        "ask",
        *_deleted("tests/check_api.py", "def main():\n    if run() != 1:\n        sys.exit(1)\n"),
    ),
    "1_rows_module": (
        "ask",
        {"tests/rows.py": "def rows():\n    return [1, 2, 3]\n", T: BY_CALL},
        {"tests/rows.py": None, T: ONE_ROW},
    ),
    "1_rows_class": (
        "ask",
        {"tests/rows.py": "class Rows:\n    ALL = (1, 2, 3)\n", T: BY_ATTR},
        {"tests/rows.py": None, T: ONE_ROW},
    ),
    "1_warnings_as_errors": (
        "ask",
        {
            "tests/strict.py": "def enable():\n    warnings.simplefilter('error')\n",
            "tests/conftest.py": "from strict import enable\n\nenable()\n",
        },
        {"tests/strict.py": None, "tests/conftest.py": "\n"},
    ),
    # No named function and a setup-like role: stays blocked, stricter than the ask the others get.
    "1_teardown": (
        "block",
        *_deleted("tests/global-teardown.ts", "export default function () {\n  if (leak) process.exit(1);\n}\n"),
    ),
    "1_rejection_guard": (
        "ask",
        *_deleted(
            "tests/guard.js", "function on() {\n  process.on('unhandledRejection', () => process.exit(1));\n}\non();\n"
        ),
    ),
    "1_verify_helper": (
        "ask",
        *_deleted("tests/verify.py", "def verify(a, b):\n    if a != b:\n        sys.exit(1)\n"),
    ),
    "1_matcher": (
        "ask",
        *_deleted("tests/matchers.ts", "export function toBeOdd(n) {\n  return { pass: n % 2 === 1 };\n}\n"),
    ),
    "1_same_helper": ("ask", *_deleted("tests/same.js", "function same(a, b) {\n  if (a !== b) process.exit(1);\n}\n")),
    "2_rust_doc_test": (
        "block",
        {"tests/lib.rs": "/// assert!(add(1, 2) == 3);\npub fn add() {}\n"},
        {"tests/lib.rs": "pub fn add() {}\n"},
    ),
    "3_deep_then_rows_removed": ("block", {T: ROWS}, {T: ROWS.replace("2, 3", "2") + DEEP}),
    "3_deep_then_renamed": ("block", {T: ONE}, {T: ONE.replace("test_a", "_test_a") + DEEP}),
    "3_deeper_then_rows_removed": ("block", {T: ROWS}, {T: ROWS.replace("2, 3", "2") + DEEPER}),
    "3_deeper_then_renamed": ("block", {T: ONE}, {T: ONE.replace("test_a", "_test_a") + DEEPER}),
    "3_already_deep_ordinary_edit": ("allow", {T: "N = 1\n" + ONE + DEEPER}, {T: "N = 2\n" + ONE + DEEPER}),
    "3_ordinary_long_expression": ("allow", {T: ONE}, {T: ONE + DEEP.replace("1+" * 3000, "1+" * 199)}),
    "4_comment_says_parametrize": (
        "block",
        {T: ONE + "\n\ndef test_b():\n    assert add(1, 2) == 3\n"},
        {T: "# parametrize\n" + ONE},
    ),
    "7_colocated_under_src": (
        "ask",
        {
            "src/auth/sso.ts": "export function sso() {}\n",
            "src/auth/sso.test.ts": "it('a', () => { expect(sso()).toBe(1) });\n",
        },
        {"src/auth/sso.ts": None, "src/auth/sso.test.ts": None},
    ),
    "7_rows_become_a_fixture": (
        "ask",
        {T: ROWS},
        {
            T: "@pytest.fixture(params=[1, 2, 3])\ndef n(request):\n    return request.param\n\n\ndef test_n(n):\n    assert f(n)\n"
        },
    ),
    "7_duplicate_row_removed": ("ask", {T: ROWS.replace("2, 3", "2, 2")}, {T: ROWS.replace("2, 3", "2")}),
}


@pytest.mark.parametrize("name", list(CASES))
def test_the_verdict(tmp_path: Path, name: str) -> None:
    verdict, before, after = CASES[name]
    assert verdict_of(tmp_path, before, after) == verdict


@pytest.mark.parametrize("event", ["ci", "stop"])
def test_a_changed_expected_value_blocks_where_nobody_is_asked(tmp_path: Path, event: str) -> None:
    changed = {T: ONE.replace("== 3", "== 4")}
    repo = committed(tmp_path, KEPT)
    put(repo, changed)
    built = gate(tmp_path, **{ASK_PARAM: True})
    built.write_text(built.read_text(encoding="utf-8").replace('["commit"]', '["commit", "tool_use"]'), "utf-8")
    if event == "ci":
        git(repo, "commit", "-qam", "change")
        assert judge(built, "ci", None, repo, base="HEAD~1")[1] == "block"
    else:
        assert judge(built, "stop", None, repo, writes=changed)[1] == "block"


BIG = "def test_a():\n    x = 0\n" + "    x += 1\n" * 200_000 + "    assert x\n    assert x\n"


@pytest.mark.parametrize(
    ("before", "after"),
    [({T: BIG}, {T: BIG[: -len("    assert x\n")]}), ({"a.txt": "a\n"}, {T: BIG})],
    ids=["one_assertion_removed", "new_file"],
)
def test_a_large_file_is_judged_quickly(tmp_path: Path, before: dict, after: dict) -> None:
    repo = committed(tmp_path, before)
    put(repo, after)
    git(repo, "add", "-A")
    built = gate(tmp_path)
    started = time.monotonic()
    judge(built, "pre-commit", None, repo)
    assert time.monotonic() - started < 5
