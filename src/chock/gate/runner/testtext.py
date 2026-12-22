"""Gate runner: what a line of a test file says once comments, docstrings, imports or literals are set aside."""

from __future__ import annotations

import ast
import io
import re
import tokenize

# >>> gate.py 07
_HASH_EXTS = frozenset({"rb", "sh", "bash", "ex", "exs", "pl", "ps1", "yaml", "yml", "r", "bats"})
_SLASH_EXTS = frozenset(
    {"js", "jsx", "mjs", "cjs", "ts", "tsx", "mts", "cts", "go", "java", "kt", "cs", "rs", "swift", "c", "cc", "cpp"}
    | {"h", "hpp", "php", "scala", "dart", "groovy"}
)
_JS_EXTS = frozenset({"js", "jsx", "mjs", "cjs", "ts", "tsx", "mts", "cts"})
_IMPORT_RES = {
    "py": re.compile(r"^(?:from\s+[\w.]+\s+import\s+[\w.*,\s()]+|import\s+[\w.,\s]+)$"),
    "js": re.compile(
        r"""^(?:import\s+(?:[\w*{},\s$]+\s+from\s+)?['"][^'"]*['"]"""
        r"""|(?:const|let|var)\s+[\w{}:,\s$]+=\s*require\(\s*['"][^'"]*['"]\s*\));?$"""
    ),
}
_NODE_REQUIRE_RE = re.compile(r"\brequire\.(?:resolve|cache|main|extensions|context)\b")
_LITERAL_RE = re.compile(
    r""""(?:\\.|[^"\\])*"|'(?:\\.|[^'\\])*'|`(?:\\.|[^`\\])*`"""
    r"""|(?:(?<![\w)\]])-)?\b\d[\w.]*|\b(?:True|False|None|true|false|null|nil|undefined)\b"""
)


def _ext(path: str) -> str:
    return path.rsplit("/", 1)[-1].rsplit(".", 1)[-1].lower()


def _py_blanked(text: str) -> list[str] | None:
    """`text`'s lines without comments and docstrings; None when it does not parse."""
    try:
        tree = ast.parse(text)
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (SyntaxError, ValueError, tokenize.TokenError, RecursionError):
        return None
    lines = text.split("\n")
    for token in tokens:
        if token.type == tokenize.COMMENT:
            row, col = token.start
            lines[row - 1] = lines[row - 1][:col]
    for node in ast.walk(tree):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            last = node.end_lineno or node.lineno
            before = lines[node.lineno - 1].encode()[: node.col_offset]
            after = lines[last - 1].encode()[node.end_col_offset :]
            if not before.strip() and not after.strip():
                lines[node.lineno - 1 : last] = [""] * (last - node.lineno + 1)
    return lines


def _slash_blanked(text: str) -> list[str]:
    """Blank whole-line `//` and `/* */` comments; a comment opening after code is left alone."""
    lines, inside = [], False
    for line in text.split("\n"):
        bare = line.strip()
        if inside or bare.startswith("/*"):
            end = bare.find("*/", 0 if inside else 2)
            inside = end < 0
            lines.append("" if inside else bare[end + 2 :])
        else:
            lines.append("" if bare.startswith("//") else line)
    return lines


def _blanked(path: str, text: str) -> list[str]:
    ext, lines = _ext(path), None
    if ext == "py":
        lines = _py_blanked(text)
    elif ext in _SLASH_EXTS:
        lines = _slash_blanked(text)
    elif ext in _HASH_EXTS:
        lines = ["" if line.lstrip().startswith("#") else line for line in text.split("\n")]
    return text.split("\n") if lines is None else lines


def _plain(path: str, line: str) -> str:
    """`line` stripped, with an import or a Node `require.` lookup taken out."""
    bare, lang = line.strip(), "js" if _ext(path) in _JS_EXTS else _ext(path)
    if lang in _IMPORT_RES and _IMPORT_RES[lang].match(bare):
        return ""
    return _NODE_REQUIRE_RE.sub("_", bare) if lang == "js" else bare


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
    return _LITERAL_RE.sub("~", line.strip())
