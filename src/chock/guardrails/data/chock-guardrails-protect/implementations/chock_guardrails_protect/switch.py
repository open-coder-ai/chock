"""`chock bundle` changing something, and `--trust-local`, however chock is started (stdlib only)."""

from __future__ import annotations

import functools
import re

from .names import braces, glob_is
from .words import UNRESOLVED, basename, lex, program, segments

_CHOCK = re.compile(r"chock(?:[@=<>~!\[\s].*)?|-[a-z]*mchock(?:\..*)?|chock\.(?:cli|guardrails)(?:\..*)?")
_READ_ACTIONS = ("status", "help")
#: Options whose value is the next word, so that word is not the action.
_VALUED = ("--root", "--repo", "--scope", "-c")
#: Programs that run a quoted text of theirs as a command.
SHELLS = frozenset(
    {
        "sh", "bash", "zsh", "dash", "ksh", "fish", "eval", "su", "script", "watch", "xargs", "ssh", "pwsh",
        "powershell", "cmd", "parallel", "iex", "invoke-expression",
    }
)  # fmt: skip
INTERPRETERS = re.compile(r"(?:python|pypy|node|bun|deno|ruby|perl|php|py)[\d.]*")
_CODE = re.compile(r"""['"](?:on|off|--adopt)\w*['"]|\bbundle\b['"]?\s*(?:,\s*)?['"]?(?!status\b|help\b|-)[a-z$]""")
_FOUND = re.compile(r"(?:\$\(|`)\s*(?:which|command\s+-v|type\s+-p)\s+chock\s*[)`]")
_BRACED = re.compile(r"\{([^{}\s]*)\}")
_DEFINES = re.compile(r"\balias\s+\w+=|\bfunction\s+\w+|\(\s*\)\s*\{")
_DEPTH = 2


def reworded(command: str) -> str:
    """The line with `$(which chock)` and a brace list that spells the words written out."""
    return _BRACED.sub(
        lambda m: m[1].replace(",", " ") if "chock" in m[1] or "bundle" in m[1] else m[0],
        _FOUND.sub("chock", command),
    )


@functools.lru_cache(maxsize=65536)
def _is_chock(word: str) -> bool:
    for spelling in braces(word.lower()):
        name = basename(spelling).rsplit("#", 1)[-1]  # `nixpkgs#chock`
        if _CHOCK.fullmatch(name) or glob_is(name, "chock"):
            return True
    return False


def _after_bundle(rest: list[str]) -> bool:
    """Whether what follows `bundle` is anything but `status` or help."""
    lowered = [w.lower() for w in rest]
    if any(w.startswith("--a") and "--adopt".startswith(w.split("=", 1)[0][:7]) for w in lowered):
        return True
    actions = [w for i, w in enumerate(lowered) if not w.startswith("-") and (i == 0 or lowered[i - 1] not in _VALUED)]
    words = [w for w in lowered if not w.startswith("-")]
    return bool(actions) and (actions[0] not in _READ_ACTIONS or "on" in words or "off" in words)


def _switches(words: list[str]) -> bool:
    """chock switching a member or trusting code; fed by `xargs`, or with its action not spelled, it may."""
    start = next((i for i, w in enumerate(words) if _is_chock(w)), None)
    if start is None:
        return False
    rest = words[start + 1 :]
    named = [w for i, w in enumerate(rest) if not w.startswith("-") and (i == 0 or rest[i - 1].lower() not in _VALUED)]
    if any(basename(w) == "xargs" for w in words[:start]) or (named and UNRESOLVED.search(named[0])):
        return True
    if any(w.lower().startswith("--trust") for w in rest):
        return True
    at = next((i for i, w in enumerate(rest) if "bundle" in braces(w.lower())), None)
    return at is not None and _after_bundle(rest[at + 1 :])


def switches(found: list[tuple[list[str], list[str]]], command: str, depth: int = 0) -> bool:
    """Whether a segment, or a text a shell or interpreter would run, changes a member."""
    shell = any(program(words)[0] in SHELLS for words, _ in found)
    for words, _ in found:
        if _switches(words):
            return True
        text = " ".join(words).lower()
        if INTERPRETERS.fullmatch(program(words)[0]) and "chock" in text and _CODE.search(text):
            return True
        if shell and depth < _DEPTH:
            inner = [w for w in words if any(c.isspace() for c in w)]
            if any(switches(segments(lex(w)), w, depth + 1) for w in inner):
                return True
    if depth == 0 and "chock" in command and _DEFINES.search(command):
        words = [w for s in found for w in s[0]]
        return any(w == "bundle" and _after_bundle(words[i + 1 : i + 3]) for i, w in enumerate(words))
    return False
