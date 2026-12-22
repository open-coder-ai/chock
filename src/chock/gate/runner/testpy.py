"""Gate runner: a Python test file's collected functions and the rows they are parametrized over."""

from __future__ import annotations

import ast
import warnings
from collections.abc import Iterator
from dataclasses import dataclass, field
from functools import lru_cache

# >>> gate.py 08
#: Above this many characters a file is not analysed: its lines are counted as written.
_ANALYSIS_LIMIT = 200_000


@lru_cache(maxsize=256)
def _parse(text: str) -> tuple[ast.Module | None, bool]:
    """(module or None, whether it was nested too deeply to parse), once per text."""
    if len(text) > _ANALYSIS_LIMIT:
        return None, False
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(text), False
    except (SyntaxError, ValueError):
        return None, False
    except (RecursionError, MemoryError):
        return None, True


def parsed(text: str) -> ast.Module | None:
    """The module; None when it is too large or the parser gives up."""
    return _parse(text)[0]


def too_deep(text: str) -> bool:
    """Nested past what the parser reads."""
    return _parse(text)[1]


def functions(tree: ast.Module | None) -> Iterator[tuple[str, ast.FunctionDef, bool]]:
    """(class name or "", function, whether a runner collects it) for module functions and methods."""
    for node in tree.body if tree else ():
        owner, body = (node.name, node.body) if isinstance(node, ast.ClassDef) else ("", [node])
        for item in body:
            if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                collected = item.name.startswith("test") and (not owner or owner.startswith("Test"))
                yield owner, item, collected


def _constants(tree: ast.Module | None) -> dict[str, ast.expr]:
    return {
        node.targets[0].id: node.value
        for node in (tree.body if tree else ())
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }


def _table(decorator: ast.Call, named: dict) -> list[ast.expr] | None:
    """A `parametrize` decorator's rows; None when they cannot be read."""
    if len(decorator.args) < 2:  # noqa: PLR2004 -- names, then rows
        return None
    table = decorator.args[1]
    table = named.get(table.id, table) if isinstance(table, ast.Name) else table
    return table.elts if isinstance(table, ast.List | ast.Tuple) else None


def _shape(row: ast.expr) -> str:
    """A row as text to compare; one too deep to write out equals no other."""
    try:
        return ast.dump(row)
    except RecursionError:
        return f"unwritable {id(row)}"


def _has_params(func: ast.FunctionDef) -> bool:
    """A fixture that runs its test once per value."""
    return any(
        isinstance(dec, ast.Call)
        and getattr(dec.func, "attr", getattr(dec.func, "id", "")) == "fixture"
        and any(keyword.arg == "params" for keyword in dec.keywords)
        for dec in func.decorator_list
    )


@dataclass
class Rows:
    """What the tests of one side are run over."""

    #: (class, test) -> the row shapes of each readable parametrize table, shared by the tests that use it.
    of: dict[tuple[str, str], list[tuple[str, ...]]] = field(default_factory=dict)
    unread: set[tuple[str, str]] = field(default_factory=set)
    #: Tests that take a fixture with `params=`.
    fixtured: set[tuple[str, str]] = field(default_factory=set)


def parametrized(sources: list[tuple[str, str]]) -> Rows:
    """The rows of every collected test over `sources`."""
    trees = [parsed(text) for _, text in sources]
    shared = {name: value for tree in trees for name, value in _constants(tree).items()}
    fixtures = {func.name for tree in trees for _, func, _ in functions(tree) if _has_params(func)}
    rows = Rows()
    shapes: dict[int, tuple[str, ...]] = {}
    for tree in trees:
        named = shared | _constants(tree)
        for owner, func, collected in functions(tree):
            if not collected:
                continue
            key = (owner, func.name)
            found = rows.of.setdefault(key, [])
            if fixtures & {arg.arg for arg in func.args.args}:
                rows.fixtured.add(key)
            for dec in func.decorator_list:
                if not (isinstance(dec, ast.Call) and getattr(dec.func, "attr", "") == "parametrize"):
                    continue
                table = _table(dec, named)
                if table is None:
                    rows.unread.add(key)
                    continue
                if id(table) not in shapes:
                    shapes[id(table)] = tuple(_shape(row) for row in table)
                found.append(shapes[id(table)])
    return rows
