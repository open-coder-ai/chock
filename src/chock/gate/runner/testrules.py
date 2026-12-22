"""Gate runner: which deletions and removals are explained, and tests that stay but no longer run."""

from __future__ import annotations

import ast
import re
from collections import Counter

from .testpy import functions, parametrized, parsed

# >>> gate.py 09
_NAMED_TEST_RE = re.compile(
    r"(?:^test_|_test\.|_spec\.|\.test\.|\.spec\.|\.cy\.|\.snap$|\.feature$|\.bats$|Tests?\.(?:java|kt|cs|php|swift)$)"
)
_TEST_DEF_RE = re.compile(
    r"\s*(?:(?:async )?def test|func Test|(?:public )?function test|@Test\b|@test\b|#\[(?:\w+::)?test\b"
    r"|\[(?:Fact|Test|Theory)\b|TEST(?:_F|_P)?\(|(?:it|test|describe|context|specify|scenario)\b)"
)
#: A file that can hold no test: code, not named for test setup, with nothing that checks, hooks or tabulates.
_HELPER_EXTS = frozenset({"py", "js", "jsx", "mjs", "cjs", "ts", "tsx"})
_SETUP_RE = re.compile(r"conftest|setup|fixture", re.IGNORECASE)
_CHECKS_RE = re.compile(
    r"assert|expect|should|raise|throw|fail|fixture|beforeeach|aftereach|beforeall|afterall|test|\bit\(|describe",
    re.IGNORECASE,
)
_TABLE_RE = re.compile(r"^(?:(?:export|const|let|var) )*[\w.]+ ?(?::[^=\n]*)?= ?[\[{(]", re.MULTILINE)
_DEFINES_RE = re.compile(r"\s*(?:export )?(?:async )?(?:def|class|function|func) (\w+)")
_WORD_RE = re.compile(r"\w+")
_AFFIX_RE = re.compile(r"^test_|(?:_test|_spec|\.test|\.spec|Tests?)$")
_JS_FAMILY = frozenset({"js", "jsx", "mjs", "cjs", "ts", "tsx"})
_TEST_DIRS = frozenset({"tests", "test", "spec", "__tests__"})
_SOURCE_DIRS = frozenset({"src", "lib"})
_OPENER_RE = re.compile(r"(?:(?:it|test)(?:\.\w+)*\(|func Test|(?:public )?(?:async )?(?:function )?test\w*\().*\{")
_GO_FUNC_RE = re.compile(r"^func (\w+)\(\w+ \*testing\.", re.MULTILINE)
_RETURN_LINES = frozenset({"return", "return;"})


def _split(path: str) -> tuple[str, str, str]:
    """(basename, stem, extension) of a path."""
    base = path.rsplit("/", 1)[-1]
    stem, _, ext = base.rpartition(".")
    return base, stem or base, ext.lower() if stem else ""


def holds_no_test(path: str, text: str) -> bool:
    """Certain from the text alone that deleting this file under a test path takes no test or setup away."""
    base, _, ext = _split(path)
    if _NAMED_TEST_RE.search(base) or _SETUP_RE.search(path):
        return False
    if base == "__init__.py" and not text.strip():
        return True
    return bool(
        ext in _HELPER_EXTS
        and any(_DEFINES_RE.match(line) for line in text.split("\n"))
        and not _CHECKS_RE.search(text)
        and not _TABLE_RE.search(text)
    )


def deleted_subject(path: str, deleted: list[str]) -> str | None:
    """The deleted source file in the mirrored place this test is named after."""
    _, stem, ext = _split(path)
    subject = _AFFIX_RE.sub("", stem)
    where = [part for part in path.split("/")[:-1] if part not in _TEST_DIRS]
    for other in deleted:
        _, name, other_ext = _split(other)
        same = name == subject and (other_ext == ext or {ext, other_ext} <= _JS_FAMILY)
        if same and [part for part in other.split("/")[:-1] if part not in _SOURCE_DIRS] == where:
            return other
    return None


def seen_restructure(
    added: list[str], gained: list[str], lost: list[str], product: list[str], deleted: list[str]
) -> str | None:
    """What in the change could account for fewer assertions, for a person to check; None when nothing could.

    `added` is the test files' new lines, `gained` and `lost` their assertions, `product` the lines removed elsewhere.
    """
    if gained and any("parametrize" in line or ".each" in line for line in added):
        return "tests look merged into a parametrized test"
    if gained and any((found := _DEFINES_RE.match(line)) and not found[1].startswith("test") for line in added):
        return "assertions look moved into a helper"
    words = {word for line in lost for word in _WORD_RE.findall(line)}
    gone = {found[1] for line in product if (found := _DEFINES_RE.match(line))} | {_split(p)[1] for p in deleted}
    named = sorted(words & gone)
    return f"code the removed assertions name was removed too: {', '.join(named[:3])}" if named else None


def _returns_first(func: ast.FunctionDef) -> bool:
    body = func.body
    if len(body) > 1 and isinstance(body[0], ast.Expr) and isinstance(body[0].value, ast.Constant):
        body = body[1:]
    return isinstance(body[0], ast.Return) and isinstance(body[0].value, ast.Constant | None)


def _py_early(old: str, new: str) -> list[str]:
    before = {(o, f.name) for o, f, _ in functions(parsed(old)) if not _returns_first(f)}
    return [
        f.name
        for o, f, collected in functions(parsed(new))
        if collected and _returns_first(f) and (o, f.name) in before
    ]


def _brace_early(text: str) -> int:
    """Test openers whose first statement is a bare return."""
    lines = [line.strip() for line in text.split("\n")]
    lines = [line for line in lines if line and not line.startswith(("//", "/*", "*"))]
    found = 0
    for at, line in enumerate(lines[:-1]):
        if lines[at + 1] not in _RETURN_LINES or not line.endswith("{"):
            continue
        found += bool((at and lines[at - 1].startswith("@Test")) or _OPENER_RE.match(line))
    return found


def returns_early(path: str, old: str, new: str) -> list[str]:
    """Reasons for a `return` this change puts in front of a test's body."""
    if path.endswith(".py"):
        return [f"{path}: return added before the body of {name}" for name in _py_early(old, new)]
    added = bool(old) and _brace_early(new) > _brace_early(old)
    return [f"{path}: return added before a test body"] if added else []


def _bodies(sources: list[tuple[str, str]], *, wanted: bool) -> dict[tuple[str, str], str]:
    return {
        (owner, func.name): "".join(ast.dump(stmt) for stmt in func.body)
        for _, text in sources
        for owner, func, collected in functions(parsed(text))
        if collected is wanted
    }


def _used(sources: list[tuple[str, str]]) -> set[str]:
    nodes = [n for _, text in sources for n in ast.walk(parsed(text))]
    return {n.id for n in nodes if isinstance(n, ast.Name)} | {n.attr for n in nodes if isinstance(n, ast.Attribute)}


def renamed_away(old: list[tuple[str, str]], new: list[tuple[str, str]]) -> list[str]:
    """Python tests whose unchanged body now sits under a name no runner collects and nothing calls."""
    now = _bodies(new, wanted=True)
    used = _used(new)
    silent = {body: key for key, body in _bodies(new, wanted=False).items() if key[1] not in used}
    return [
        f"{name}: renamed to {'.'.join(filter(None, silent[body]))}, which the test runner does not collect"
        for (owner, name), body in _bodies(old, wanted=True).items()
        if (owner, name) not in now and body in silent
    ]


def go_renamed_away(old: str, new: str) -> list[str]:
    """Go tests renamed out of the `Test` prefix and not called."""
    before, after = set(_GO_FUNC_RE.findall(old)), set(_GO_FUNC_RE.findall(new))
    uses = Counter(_WORD_RE.findall(new))
    quiet = {n.lower().lstrip("_"): n for n in after - before if not n.startswith("Test") and uses[n] == 1}
    return [
        f"{name}: renamed to {quiet[name.lower()]}, which go test does not collect"
        for name in sorted(before - after)
        if name.startswith("Test") and name.lower() in quiet
    ]


def file_uncollected(old_path: str, path: str, new: str) -> bool:
    """A rename that takes a test file's name out of what a runner picks up."""
    was, now = _split(old_path)[0], _split(path)[0]
    return bool(
        _NAMED_TEST_RE.search(was)
        and not _NAMED_TEST_RE.search(now)
        and any(_TEST_DEF_RE.match(line) for line in new.split("\n"))
    )


def rows_removed(old: list[tuple[str, str]], new: list[tuple[str, str]]) -> list[str]:
    """Tests still there, under fewer parametrize rows than before."""
    (before, _), (after, unread) = parametrized(old), parametrized(new)
    return [
        f"{'.'.join(filter(None, key))}: parametrize rows removed, {before[key]} before, {after[key]} now"
        for key in sorted(before)
        if key in after and key not in unread and after[key] < before[key]
    ]
