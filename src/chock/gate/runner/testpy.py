"""Gate runner: a Python test file's collected functions and the rows they are parametrized over."""

from __future__ import annotations

import ast
import warnings
from collections import Counter
from collections.abc import Iterator


# >>> gate.py 08
def parsed(text: str) -> ast.Module:
    """The module, or an empty one when the parser gives up on `text`."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(text)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return ast.Module(body=[], type_ignores=[])


def functions(tree: ast.Module) -> Iterator[tuple[str, ast.FunctionDef, bool]]:
    """(class name or "", function, whether a runner collects it) for module functions and methods."""
    for node in tree.body:
        owner, body = (node.name, node.body) if isinstance(node, ast.ClassDef) else ("", [node])
        for item in body:
            if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                collected = item.name.startswith("test") and (not owner or owner.startswith("Test"))
                yield owner, item, collected


def _constants(tree: ast.Module) -> dict[str, ast.expr]:
    return {
        node.targets[0].id: node.value
        for node in tree.body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }


def _table(decorator: ast.Call, named: dict) -> list[ast.expr] | None:
    """A `parametrize` decorator's rows; None when they cannot be read."""
    if len(decorator.args) < 2:  # noqa: PLR2004 -- names, then rows
        return None
    table = decorator.args[1]
    table = named.get(table.id, table) if isinstance(table, ast.Name) else table
    return table.elts if isinstance(table, ast.List | ast.Tuple) else None


def parametrized(sources: list[tuple[str, str]]) -> tuple[Counter[tuple[str, str]], set[tuple[str, str]]]:
    """Rows per (class, test) over every source, and the tests whose tables cannot all be read."""
    trees = [parsed(text) for _, text in sources]
    shared = {name: value for tree in trees for name, value in _constants(tree).items()}
    rows: Counter[tuple[str, str]] = Counter()
    unread: set[tuple[str, str]] = set()
    for tree in trees:
        named = shared | _constants(tree)
        for owner, func, collected in functions(tree):
            if not collected:
                continue
            key = (owner, func.name)
            rows[key] += 0
            for dec in func.decorator_list:
                if not (isinstance(dec, ast.Call) and getattr(dec.func, "attr", "") == "parametrize"):
                    continue
                table = _table(dec, named)
                if table is None:
                    unread.add(key)
                else:
                    rows[key] += len(table)
    return rows, unread
