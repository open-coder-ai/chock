"""Gate runner: which assertions Python tests run, through parametrize rows and helper calls."""

from __future__ import annotations

import ast
import copy
import itertools
import warnings
from collections import Counter
from collections.abc import Iterator

from .testtext import neutral_map

# >>> gate.py 08
_ROW_CAP = 200
_HELPER_DEPTH = 3
_DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)


def parsed(text: str) -> ast.Module:
    """The module, or an empty one when `text` is not readable Python."""
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            return ast.parse(text)
    except (SyntaxError, ValueError, RecursionError):
        return ast.Module(body=[], type_ignores=[])


def _skipped(func: ast.FunctionDef) -> bool:
    names = [ast.dump(d.func if isinstance(d, ast.Call) else d) for d in func.decorator_list]
    return any("skip" in name or "xfail" in name for name in names)


def functions(tree: ast.Module) -> Iterator[tuple[str, ast.FunctionDef, bool]]:
    """(class name or "", function, whether a runner collects it) for module functions and methods."""
    for node in tree.body:
        owner, body = (node.name, node.body) if isinstance(node, ast.ClassDef) else ("", [node])
        for item in body:
            if isinstance(item, _DEFS):
                collected = item.name.startswith("test") and (not owner or owner.startswith("Test"))
                yield owner, item, collected


def _constants(tree: ast.Module) -> dict[str, ast.expr]:
    return {
        node.targets[0].id: node.value
        for node in tree.body
        if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
    }


def _decorator_rows(call: ast.Call, named: dict) -> list[dict[str, ast.expr]] | None:
    """One `parametrize` decorator's rows as {argument: value}; None when they cannot be read."""
    if len(call.args) < 2:  # noqa: PLR2004 -- names, then rows
        return None
    spec, table = call.args[0], call.args[1]
    table = named.get(table.id, table) if isinstance(table, ast.Name) else table
    if isinstance(spec, ast.Constant):
        names = [name.strip() for name in str(spec.value).split(",") if name.strip()]
    else:
        names = [item.value for item in getattr(spec, "elts", []) if isinstance(item, ast.Constant)]
    if not names or not isinstance(table, ast.List | ast.Tuple):
        return None
    rows = []
    for row in table.elts:
        if isinstance(row, ast.Call) and getattr(row.func, "attr", "") == "param":
            values = row.args
        else:
            values = [row] if len(names) == 1 else getattr(row, "elts", [])
        rows.append(dict(zip(names, values, strict=False)))
    return rows


def rows_of(func: ast.FunctionDef, named: dict) -> list[list[dict[str, ast.expr]]]:
    """Each readable `parametrize` decorator's rows."""
    found = [
        _decorator_rows(dec, named)
        for dec in func.decorator_list
        if isinstance(dec, ast.Call) and getattr(dec.func, "attr", "") == "parametrize"
    ]
    return [rows for rows in found if rows is not None]


class _Bind(ast.NodeTransformer):
    def __init__(self, env: dict[str, ast.expr]) -> None:
        self.env = env

    def visit_Name(self, node: ast.Name) -> ast.AST:
        return self.env.get(node.id, node)


class Run:
    """The assertions one side's collected tests run: a count per assertion, and the lines that state each."""

    def __init__(self, sources: list[tuple[str, str]], asserting: set[str]) -> None:
        self.asserting = asserting
        self.count: Counter[str] = Counter()
        self.lines: dict[str, set[str]] = {}
        self.of_line: dict[str, set[str]] = {}
        #: Every line of every source, and the (file, row) of those a collected test ran.
        self.stated: Counter[str] = Counter()
        self.ran: dict[str, set[tuple[int, int]]] = {}
        trees = []
        for path, text in sources:
            known, raw = neutral_map(path, text), text.split("\n")
            src = [known.get(line.strip(), line.strip()) for line in raw]
            self.stated.update(src)
            trees.append((parsed(text), src))
        self.helpers = {
            func.name: (func, src)
            for tree, src in trees
            for owner, func, collected in functions(tree)
            if not owner and not collected
        }
        shared = {name: value for tree, _ in trees for name, value in _constants(tree).items()}
        for tree, src in trees:
            named = shared | _constants(tree)
            for _, func, collected in functions(tree):
                if not collected or _skipped(func):
                    continue
                tables = rows_of(func, named)
                for combo in itertools.islice(itertools.product(*tables), _ROW_CAP):
                    env = {name: value for row in combo for name, value in row.items()}
                    self._body(func.body, env, src, 0)

    def _body(self, body: list, env: dict, src: list[str], depth: int) -> None:
        for stmt in body:
            if isinstance(stmt, ast.Return):
                return
            if isinstance(stmt, ast.If) and isinstance(stmt.test, ast.Constant) and not stmt.test.value:
                self._body(stmt.orelse, env, src, depth)
                continue
            blocks = [getattr(stmt, part, []) for part in ("body", "orelse", "finalbody")]
            if any(blocks):
                for block in (*blocks, *(handler.body for handler in getattr(stmt, "handlers", []))):
                    self._body(block, env, src, depth)
                continue
            self._record(stmt, env, src)
            self._calls(stmt, env, depth)

    def _record(self, stmt: ast.stmt, env: dict, src: list[str]) -> None:
        rows = range(stmt.lineno - 1, stmt.end_lineno or stmt.lineno)
        texts = {src[row] for row in rows}
        if not texts & self.asserting:
            return
        key = ast.dump(_Bind(env).visit(copy.deepcopy(stmt)))
        self.count[key] += 1
        self.lines.setdefault(key, set()).update(texts)
        for row in rows:
            self.ran.setdefault(src[row], set()).add((id(src), row))
        for text in texts:
            self.of_line.setdefault(text, set()).add(key)

    def _calls(self, stmt: ast.stmt, env: dict, depth: int) -> None:
        for node in ast.walk(stmt):
            if depth >= _HELPER_DEPTH or not isinstance(node, ast.Call):
                continue
            if not isinstance(node.func, ast.Name) or node.func.id not in self.helpers:
                continue
            func, src = self.helpers[node.func.id]
            params = [arg.arg for arg in (*func.args.posonlyargs, *func.args.args)]
            values = [_Bind(env).visit(copy.deepcopy(arg)) for arg in node.args]
            bound = dict(zip(params, values, strict=False))
            bound.update({k.arg: _Bind(env).visit(copy.deepcopy(k.value)) for k in node.keywords if k.arg})
            self._body(func.body, bound, src, depth + 1)


def forgiven(old: Run, new: Run) -> set[str]:
    """Assertion lines of `old`, all run by tests, whose every assertion still runs at least as often in `new`."""
    return {
        line
        for line, keys in old.of_line.items()
        if len(old.ran[line]) == old.stated[line] and all(0 < old.count[key] <= new.count[key] for key in keys)
    }


def standing_in(old: Run, new: Run, lines: set[str]) -> set[str]:
    """Lines of `new` that state the assertions forgiven for `lines`: they replace, so they offset nothing else."""
    return {text for line in lines for key in old.of_line[line] for text in new.lines.get(key, ())}
