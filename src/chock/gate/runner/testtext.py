"""Gate runner: what a line of a test file says once comments, docstrings, imports or literals are set aside."""

from __future__ import annotations

import ast
import io
import re
import tokenize
from functools import lru_cache

from .testpy import _ANALYSIS_LIMIT, parsed

# >>> gate.py 07
#: A longer line is taken as written: nothing is set aside from it, which only ever refuses more.
_SHORT = 500
_HASH_EXTS = frozenset({"rb", "sh", "bash", "ex", "exs", "pl", "ps1", "yaml", "yml", "r", "bats"})
_SLASH_EXTS = frozenset(
    # Not Rust: its doc comments hold assertions that run.
    {"js", "jsx", "mjs", "cjs", "ts", "tsx", "mts", "cts", "go", "java", "kt", "cs", "swift", "c", "cc", "cpp"}
    | {"h", "hpp", "php", "scala", "dart", "groovy"}
)
_JS_EXTS = frozenset({"js", "jsx", "mjs", "cjs", "ts", "tsx", "mts", "cts"})
#: Each is linear: no two neighbouring parts can take the same character.
_PY_IMPORT_RE = re.compile(r"(?:from [\w.]+ )?import [\w.,*() ]+")
_JS_IMPORT_RE = re.compile(r"""import [^;=()'"]*['"][^'"();]*['"];?""")
_JS_REQUIRE_RE = re.compile(r"""(?:const|let|var) [^;=()'"]*=[ ]?require\(['"][^'"();]*['"]\);?""")
_RELATIVE_RE = re.compile(
    r"""(?:^[ \t]*(?:import\b[^'"\n;()]*?|\}[ \t]*from[ \t]*)|\b(?:require|import)\([ \t]*)['"](\.[^'"\n]*)['"]""",
    re.MULTILINE,
)
_NODE_REQUIRE_RE = re.compile(r"\brequire\.(?:resolve|cache|main|extensions|context)\b")
_LITERAL_RE = re.compile(
    r""""(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`"""
    r"""|(?:(?<![\w)\]])-)?\b\d[\w.]*|\b(?:True|False|None|true|false|null|nil|undefined)\b"""
)


def _ext(path: str) -> str:
    return path.rsplit("/", 1)[-1].rsplit(".", 1)[-1].lower()


def _is_docstring(node: ast.AST) -> bool:
    """A string standing alone, unless it holds a doctest."""
    if not (isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant)):
        return False
    return isinstance(node.value.value, str) and ">>>" not in node.value.value


@lru_cache(maxsize=256)
def _py_blanked(text: str) -> list[str] | None:
    """`text`'s lines without comments and docstrings; None when the parser gives up or counts lines otherwise."""
    tree = parsed(text)
    try:
        return None if tree is None else _without_prose(tree, text)
    except (SyntaxError, ValueError, IndexError, tokenize.TokenError):
        return None


def _without_prose(tree: ast.Module, text: str) -> list[str]:
    lines = text.split("\n")
    for token in tokenize.generate_tokens(io.StringIO(text).readline):
        if token.type == tokenize.COMMENT:
            row, col = token.start
            lines[row - 1] = lines[row - 1][:col]
    for node in filter(_is_docstring, ast.walk(tree)):
        first, last = node.lineno - 1, (node.end_lineno or node.lineno) - 1
        if len(lines[first]) > _SHORT or len(lines[last]) > _SHORT:
            continue
        before = lines[first].encode()[: node.col_offset]
        after = lines[last].encode()[node.end_col_offset :]
        if not before.strip() and not after.strip():
            lines[first : last + 1] = [""] * (last - first + 1)
    return lines


def _acts(comment: str) -> bool:
    """A comment a tool reads: a TypeScript directive, or the output a Go example expects."""
    return comment.lstrip("/ *!").lower().startswith(("@ts-", "output:", "unordered output:"))


def _line_comments_blanked(lines: list[str]) -> list[str]:
    """`lines` without whole-line `//` comments, keeping the ones a tool reads and what follows an expected output."""
    found, output = [], False
    for line in lines:
        bare = line.strip()
        comment = bare.startswith("//")
        output = comment and (output or (_acts(bare) and "@ts-" not in bare.lower()))
        found.append("" if comment and not (output or _acts(bare)) else line)
    return found


def _slash_blanked(text: str) -> list[str]:
    """Blank whole-line `//` and `/* */` comments; a comment opening after code is left alone."""
    lines = _line_comments_blanked(text.split("\n"))
    opened = None
    for at, line in enumerate(lines):
        bare = line.strip()
        if opened is None and not bare.startswith("/*"):
            continue
        end = bare.find("*/", 2 if opened is None else 0)
        opened = at if opened is None else opened
        # A block is a comment only when it closes and every line after the first is starred.
        if at > opened and not bare.startswith("*"):
            opened = None
        elif end >= 0:
            if not any(_acts(found.strip()) for found in lines[opened : at + 1]):
                lines[opened : at + 1] = [""] * (at - opened) + [bare[end + 2 :]]
            opened = None
    return lines


def _blanked(path: str, text: str) -> list[str]:
    ext, lines = _ext(path), None
    if len(text) > _ANALYSIS_LIMIT:
        pass
    elif ext == "py":
        lines = _py_blanked(text)
    elif ext in _SLASH_EXTS:
        lines = _slash_blanked(text)
    elif ext in _HASH_EXTS:
        # `#{` opening a line is interpolation inside a string, not a comment.
        lines = ["" if line.lstrip()[:2] != "#{" and line.lstrip()[:1] == "#" else line for line in text.split("\n")]
    return text.split("\n") if lines is None else lines


def relative_imports(path: str, text: str) -> set[str]:
    """The relative paths a JavaScript file imports or requires: a module loaded so may register tests."""
    if _ext(path) not in _JS_EXTS:
        return set()
    return set(_RELATIVE_RE.findall("\n".join(_blanked(path, text))))


def _plain(path: str, line: str) -> str:
    """`line` stripped, with an import or a Node `require.` lookup taken out."""
    bare, ext = line.strip(), _ext(path)
    if len(bare) > _SHORT:
        return bare
    if ext == "py":
        return "" if _PY_IMPORT_RE.fullmatch(bare) else bare
    if ext not in _JS_EXTS:
        return bare
    if _JS_IMPORT_RE.fullmatch(bare) or _JS_REQUIRE_RE.fullmatch(bare):
        return ""
    return _NODE_REQUIRE_RE.sub("_", bare)


def neutral_map(path: str, text: str) -> dict[str, str]:
    """{stripped line: what it asserts with}, only for lines every occurrence of which agrees."""
    seen: dict[str, set[str]] = {}
    for raw, blank in zip(text.split("\n"), _blanked(path, text), strict=False):
        seen.setdefault(raw.strip(), set()).add(_plain(path, blank))
    return {raw: next(iter(found)) for raw, found in seen.items() if len(found) == 1}


def neutral(path: str, lines: list[str], known: dict[str, str]) -> list[str]:
    return [known.get(line.strip(), _plain(path, line)) for line in lines]


def masked(line: str) -> str:
    """`line` with every literal replaced, so two lines differing only in values compare equal."""
    bare = line.strip()
    return bare if len(bare) > _SHORT else _LITERAL_RE.sub("~", bare)
