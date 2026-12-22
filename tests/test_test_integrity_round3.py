"""test_integrity cases from the third review: what is set aside, what an ask exits with, and time."""

from __future__ import annotations

import time
from pathlib import Path

import pytest
from integrity_support import committed, gate, git, put, verdict_of
from test_test_integrity_ordinary import MERGED, THREE

from chock.gate.runner import judge

T = "tests/test_a.py"
JS = "tests/a.test.ts"
CALL = "it('a', () => {\n  reject(1);\n});\n"
DIRECTIVE = CALL.replace("  reject", "  // @ts-expect-error\n  reject")
GO = "tests/a_test.go"
EXAMPLE = "func ExampleAdd() {\n\tfmt.Println(add(1, 2))\n\t// Output:\n\t// should be 3\n}\n"
ROWS = "@pytest.mark.parametrize('n', [1, 2, 3])\ndef test_n(n):\n    assert f(n)\n"

CASES: dict[str, tuple[str, dict, dict]] = {
    "1_expect_error_removed": ("block", {JS: DIRECTIVE}, {JS: CALL}),
    "1_expect_error_becomes_ignore": ("block", {JS: DIRECTIVE}, {JS: DIRECTIVE.replace("expect-error", "ignore")}),
    "1_block_directive_removed": (
        "block",
        {JS: DIRECTIVE.replace("// @ts-expect-error", "/* @ts-expect-error */")},
        {JS: CALL},
    ),
    "2_side_effect_import": ("ask", {JS: "import './auth/should-reject.js';\n" + CALL}, {JS: CALL}),
    "2_require_of_checks": ("ask", {JS: "const a = require('./expect-login');\n" + CALL}, {JS: CALL}),
    "2_import_without_a_word": ("ask", {JS: "import './guards';\n" + CALL}, {JS: CALL}),
    "4_rust_to_js": (
        "block",
        {"tests/lib.rs": "/// assert!(add(1, 2) == 3);\npub fn add() {}\n// a\n// b\n// c\n"},
        {"tests/lib.rs": None, "tests/lib.js": "pub fn add() {}\n// a\n// b\n// c\n"},
    ),
    "5_go_output": ("block", {GO: EXAMPLE}, {GO: EXAMPLE.replace("\t// should be 3\n", "")}),
    "5_go_unordered_output": (
        "block",
        {GO: EXAMPLE.replace("// Output:", "// Unordered output:")},
        {GO: "func ExampleAdd() {\n\tfmt.Println(add(1, 2))\n}\n"},
    ),
    "6_ruby_interpolation": (
        "block",
        {"tests/a_spec.rb": 'x = "a\n#{expect(y).to eq(1)}\n"\n'},
        {"tests/a_spec.rb": 'x = "a\n"\n'},
    ),
    "7_row_dropped_with_a_product_edit": (
        "ask",
        {T: ROWS, "src/f.py": "def f(n):\n    return n\n"},
        {T: ROWS.replace(", 3]", "]"), "src/f.py": "def f(n):\n    return n + 1\n"},
    ),
}


@pytest.mark.parametrize("name", list(CASES))
def test_the_verdict(tmp_path: Path, name: str) -> None:
    verdict, before, after = CASES[name]
    assert verdict_of(tmp_path, before, after) == verdict


def test_a_kept_import_rewritten_is_not_asked(tmp_path: Path) -> None:
    before = {JS: "const a = require('./a');\n" + CALL}
    assert verdict_of(tmp_path, before, {JS: "import a from './a';\n" + CALL}) == "allow"


EVENTS = ["pre-commit", "commit-msg", "pre-push", "commit", "push", "pre-tool-use", "tool_use", "stop", "ci"]


@pytest.mark.parametrize("event", EVENTS)
def test_an_ask_never_exits_zero(tmp_path: Path, event: str) -> None:
    repo = committed(tmp_path, {T: THREE})
    put(repo, {T: MERGED})
    git(repo, "add", "-A")
    built = gate(tmp_path)
    built.write_text(built.read_text(encoding="utf-8").replace('["commit"]', '["commit", "push", "tool_use"]'), "utf-8")
    base = None
    if event == "ci":
        git(repo, "commit", "-qm", "change")
        base = "HEAD~1"
    writes = {T: MERGED} if event in {"pre-tool-use", "stop"} else None
    if event in {"pre-tool-use", "stop"}:
        git(repo, "reset", "-q")
        if event == "pre-tool-use":
            put(repo, {T: THREE})
    code, verdict = judge(built, event, None, repo, base=base, writes=writes)
    assert verdict in {"ask", "block"}
    assert code != 0


def _quickly(tmp_path: Path, before: dict, after: dict, seconds: float) -> str:
    repo = committed(tmp_path, before)
    put(repo, after)
    git(repo, "add", "-A")
    built = gate(tmp_path)
    started = time.monotonic()
    verdict = judge(built, "pre-commit", None, repo)[1]
    assert time.monotonic() - started < seconds
    return verdict


def test_one_large_table_over_many_tests(tmp_path: Path) -> None:
    table = "CASES = [\n" + "".join(f"    ({n}, {n}),\n" for n in range(5000)) + "]\n"
    tests = "".join(
        f"@pytest.mark.parametrize('a, b', CASES)\ndef test_{n}(a, b):\n    assert a\n" for n in range(1000)
    )
    assert _quickly(tmp_path, {T: table + tests}, {T: table + tests + "\n# more\n"}, 5) == "allow"


def test_many_product_files_with_an_assertion_removed(tmp_path: Path) -> None:
    product = {f"src/m{n}.py": "x = 1\n" for n in range(2000)}
    before = {**product, T: "def test_a():\n    assert x\n    assert y\n"}
    after = {**{path: "x = 2\n" for path in product}, T: "def test_a():\n    assert x\n"}
    assert _quickly(tmp_path, before, after, 5) == "block"
