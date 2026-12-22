"""More spellings of `chock bundle` changing something, added to the floor's (stdlib only)."""

from __future__ import annotations

import re

from .reads import is_read
from .shell import basename, segments, unwrapped

#: `chock` as a runner or installer spells it: bare, or with a version, extra or source after it.
_CHOCK = re.compile(r"chock(?:[@=<>~!\[\s].*)?$")
_CHOCK_MODULE = re.compile(r"-[a-z]*mchock(?:\..*)?$")
_ADOPT = "--adopt"
_SHORTEST = len("--a")
_IMPORTS = re.compile(r"chock\.(?:guardrails|cli)|from\s+chock(?:\.\w+)*\s+import")
_WRITERS = re.compile(r"\b(?:adopt|switch|set_member|write_toggle|record)\s*\(")
_INTERPRETERS = re.compile(r"(?:python|pypy|node|bun|deno|ruby|perl|php|py)[\d.]*")
#: The command found at run time, or through an alias made on the line.
_FOUND = re.compile(
    r"(?:\$\(\s*(?:which|command\s+-v)\s+chock\s*\)|`\s*which\s+chock\s*`)[\"']?\s*bundle\s+(?!status\b)\w"
)
_ALIAS = re.compile(r"""\balias\s+(\w+)=['"]?chock\b""")
_SWITCH_TEXT = re.compile(r"chock[^|;&\n]*\bbundle\s+(?!status\b|--help\b)\w")
_PIPED_SHELL = re.compile(r"\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\s*(?:$|[;&|])")
_LITERALS = (re.compile(r"'([^'\n]*)'"), re.compile(r'"([^"\n]*)"'))


def literals(command: str) -> list[str]:
    """Quoted texts, each quote kind read on its own so that one nested in the other is found."""
    return [text for pattern in _LITERALS for text in pattern.findall(command)]


def is_interpreter(name: str) -> bool:
    return bool(_INTERPRETERS.fullmatch(name))


def _adopts(flag: str) -> bool:
    name = flag.split("=", 1)[0]
    return name.startswith(_ADOPT) or (len(name) >= _SHORTEST and _ADOPT.startswith(name))


def _after_chock(words: list[str]) -> list[str] | None:
    """What follows `bundle` when the words run chock, wherever its global options sit."""
    for i, word in enumerate(words):
        module = i > 0 and words[i - 1].endswith("m") and word.startswith("chock.")
        if not (module or _CHOCK.match(basename(word)) or _CHOCK_MODULE.match(word)):
            continue
        if module and word.startswith("chock.guardrails"):
            return words[i + 1 :]
        if "bundle" in words[i + 1 :]:
            return words[words.index("bundle", i + 1) + 1 :]
    return None


def _switches(words: list[str], *, fed: bool) -> bool:
    """Whether the words are a `chock bundle` other than plain `status` or help; `fed` by `xargs` adds more."""
    rest = _after_chock(words)
    if rest is None:
        return False
    action = next((w for w in rest if not w.startswith("-")), None)
    if fed:
        return True
    return action is not None and (action != "status" or any(_adopts(w) for w in rest if w.startswith("-")))


def _code_switches(command: str) -> bool:
    """A one-liner that calls the CLI, or runs it as a subprocess."""
    found = [text.lower() for text in literals(command)]
    listed = [text for text in found if " " not in text]
    if any(_switches(text.split(), fed=False) for text in found if " " in text) or _switches(listed, fed=False):
        return True
    if not _IMPORTS.search(command):
        return False
    return any(t in ("on", "off") or _adopts(t) for t in listed) or bool(_WRITERS.search(command))


def refused(command: str) -> bool:
    """Whether a reading of the line switches a member or adopts a changed toggle file."""
    lines = segments(command)
    for words in lines:
        fed = unwrapped(words)[2]
        if not is_read(words) and _switches([w.replace("\\", "/").lower() for w in words], fed=fed):
            return True
    lowered = command.lower()
    if _FOUND.search(lowered) or (_PIPED_SHELL.search(lowered) and _SWITCH_TEXT.search(lowered)):
        return True
    alias = _ALIAS.search(lowered)
    if alias and re.search(rf"\b{alias.group(1)}\s+bundle\s+(?!status\b)\w", lowered):
        return True
    return any(is_interpreter(unwrapped(s)[0]) for s in lines) and _code_switches(command)
