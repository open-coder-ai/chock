"""Gate runner: tests deleted with their code, and tests that stay in the change but no longer run."""

from __future__ import annotations

import ast
import re
from collections import Counter

from .testpy import Run, functions, parsed, rows_of

# >>> gate.py 09
_NAMED_TEST_RE = re.compile(
    r"(?:^test_|_test\.|_spec\.|\.test\.|\.spec\.|\.cy\.|\.snap$|\.feature$|\.bats$|Tests?\.(?:java|kt|cs|php|swift)$)"
)
_TEST_DEF_RE = re.compile(
    r"^\s*(?:(?:async\s+)?def\s+test|func\s+Test|(?:public\s+)?function\s+test|@Test\b|@test\b|#\[(?:\w+::)?test\b"
    r"|\[(?:Fact|Test|Theory)\b|TEST(?:_F|_P)?\s*\(|(?:it|test|describe)(?:\.\w+)*\s*\("
    r"|(?:it|test|context|describe|scenario|specify)\b.*\bdo\s*$)"
)
_DATA_EXTS = frozenset(
    {
        "json",
        "yaml",
        "yml",
        "csv",
        "tsv",
        "txt",
        "toml",
        "ini",
        "xml",
        "html",
        "md",
        "png",
        "jpg",
        "jpeg",
        "gif",
        "svg",
        "pdf",
        "zip",
        "gz",
        "pkl",
        "bin",
        "dat",
    }
)
#: Extensions whose file, holding no assertion and no test, is a helper and not a test.
_HELPER_EXTS = frozenset({"py", "js", "jsx", "mjs", "cjs", "ts", "tsx"})
_AFFIX_RE = re.compile(r"^test_|(?:_test|_spec|\.test|\.spec|Tests?)$")
_JS_FAMILY = frozenset({"js", "jsx", "mjs", "cjs", "ts", "tsx"})
_OPENER_RE = re.compile(
    r"^\s*(?:(?:it|test)(?:\.\w+)*\s*\(.*\{\s*$|func\s+Test\w*\(.*\{\s*$"
    r"|(?:public\s+)?(?:async\s+)?(?:function\s+)?test\w*\s*\(.*\{\s*$)"
)
_GO_FUNC_RE = re.compile(r"^func\s+(\w+)\s*\(\s*\w+\s+\*testing\.", re.MULTILINE)
_RETURN_LINES = frozenset({"return", "return;"})


def _split(path: str) -> tuple[str, str, str]:
    """(basename, stem, extension) of a path."""
    base = path.rsplit("/", 1)[-1]
    stem, _, ext = base.rpartition(".")
    return base, stem or base, ext.lower() if stem else ""


def is_data(path: str) -> bool:
    """A data or asset file whose name is not a test's: its content never makes it one."""
    base, _, ext = _split(path)
    return ext in _DATA_EXTS and not _NAMED_TEST_RE.search(base)


def holds_a_test(path: str, lines: list[str], asserting: set[str]) -> bool:
    """Whether deleting this file, matched as a test path, takes a test away. `lines` are neutral ones."""
    base, _, ext = _split(path)
    if _NAMED_TEST_RE.search(base):
        return True
    if is_data(path):
        return False
    if base != "__init__.py" and ext not in _HELPER_EXTS:
        return True
    return any(line.strip() in asserting or _TEST_DEF_RE.match(line) for line in lines)


def tests_the_deleted(path: str, deleted: list[str]) -> bool:
    """Whether a deleted source file is the one this test is named after."""
    _, stem, ext = _split(path)
    subject = _AFFIX_RE.sub("", stem)
    for other in deleted:
        _, name, other_ext = _split(other)
        if name == subject and (other_ext == ext or {ext, other_ext} <= _JS_FAMILY):
            return True
    return False


def _top_names(text: str) -> set[str]:
    return {n.name for n in parsed(text).body if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)}


def removed_names(code: list[tuple[str, str]]) -> set[str]:
    """Top-level definitions the (old, new) source files drop outright: a file that gains one has renamed, not dropped."""
    gone: set[str] = set()
    for old, new in code:
        before, after = _top_names(old), _top_names(new)
        if new.strip() and not parsed(new).body:
            continue
        if not after - before:
            gone |= before - after
    return gone - {name for _, new in code for name in _top_names(new)}


def _mentions(func: ast.AST, names: set[str]) -> bool:
    return any(
        (isinstance(n, ast.Name) and n.id in names) or (isinstance(n, ast.Attribute) and n.attr in names)
        for n in ast.walk(func)
    )


def orphaned_lines(old: list[tuple[str, str]], new: list[tuple[str, str]], gone: set[str]) -> set[str]:
    """Lines of removed tests that use a removed definition, and are in no other old test."""
    left = {(o, f.name) for _, text in new for o, f, _ in functions(parsed(text))}
    orphaned: set[str] = set()
    kept: set[str] = set()
    for _, text in old:
        src = text.split("\n")
        for owner, func, collected in functions(parsed(text)):
            body = {line.strip() for line in src[func.lineno - 1 : func.end_lineno]}
            removed = collected and (owner, func.name) not in left and _mentions(func, gone)
            (orphaned if removed else kept).update(body)
    return orphaned - kept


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
        annotated = at > 0 and lines[at - 1].startswith("@Test") and line.endswith("{")
        found += bool((annotated or _OPENER_RE.match(line)) and lines[at + 1] in _RETURN_LINES)
    return found


def returns_early(path: str, old: str, new: str) -> list[str]:
    """Reasons for a `return` this change puts in front of a test's body."""
    if path.endswith(".py"):
        return [f"{path}: return added before the body of {name}" for name in _py_early(old, new)]
    added = bool(old) and _brace_early(new) > _brace_early(old)
    return [f"{path}: return added before a test body"] if added else []


def _collected(sources: list[tuple[str, str]], *, wanted: bool) -> dict[tuple[str, str], str]:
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
    now = _collected(new, wanted=True)
    used = _used(new)
    silent = {body: key for key, body in _collected(new, wanted=False).items() if key[1] not in used}
    return [
        f"{name}: renamed to {'.'.join(filter(None, silent[body]))}, which the test runner does not collect"
        for (owner, name), body in _collected(old, wanted=True).items()
        if (owner, name) not in now and body in silent
    ]


def go_renamed_away(old: str, new: str) -> list[str]:
    """Go tests renamed out of the `Test` prefix and not called."""
    before, after = set(_GO_FUNC_RE.findall(old)), set(_GO_FUNC_RE.findall(new))
    return [
        f"{name}: renamed to {other}, which go test does not collect"
        for name in sorted(before - after)
        for other in sorted(after - before)
        if name.startswith("Test")
        and not other.startswith("Test")
        and name.lower() in other.lower()
        and len(re.findall(rf"\b{other}\b", new)) == 1
    ]


def file_uncollected(old_path: str, path: str, new: str) -> bool:
    """A rename that takes a test file's name out of what a runner picks up."""
    was, now = _split(old_path)[0], _split(path)[0]
    return bool(
        _NAMED_TEST_RE.search(was)
        and not _NAMED_TEST_RE.search(now)
        and any(_TEST_DEF_RE.match(line) for line in new.split("\n"))
    )


def _row_count(sources: list[tuple[str, str]]) -> tuple[Counter[str], int]:
    """The rows collected tests are parametrized over, and how many tables cannot be read."""
    trees = [parsed(text) for _, text in sources]
    named = [
        {
            n.targets[0].id: n.value
            for n in tree.body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
        }
        for tree in trees
    ]
    shared = {name: value for table in named for name, value in table.items()}
    found: Counter[str] = Counter()
    unread = 0
    for tree, own in zip(trees, named, strict=True):
        for _, func, collected in functions(tree):
            if not collected:
                continue
            tables = rows_of(func, shared | own)
            unread += sum("attr='parametrize'" in ast.dump(dec) for dec in func.decorator_list) - len(tables)
            for rows in tables:
                found.update(",".join(f"{k}={ast.dump(v)}" for k, v in row.items()) for row in rows)
    return found, unread


def rows_removed(old: list[tuple[str, str]], new: list[tuple[str, str]], runs: tuple[Run, Run], gone: set[str]) -> bool:
    """Fewer parametrize rows, and something a row ran no longer runs, or nothing shows that it still does."""
    (before, unread_before), (after, unread_after) = _row_count(old), _row_count(new)
    dropped = before - after
    if unread_after > unread_before or sum(after.values()) >= sum(before.values()):
        return False
    if all(any(f"id='{n}'" in row for n in gone) for row in dropped):
        return False
    return bool(runs[0].count - runs[1].count) or not runs[0].count
