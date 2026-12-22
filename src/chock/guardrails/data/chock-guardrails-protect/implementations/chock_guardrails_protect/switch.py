"""Which commands run `chock bundle` to change something: only a person does that (stdlib only)."""

from __future__ import annotations

import re

from .deletes import INTERPRETERS, literals
from .shell import EXE, segments, unwrapped

#: `chock` as a runner or installer spells it: bare, or with a version, extra or source after it.
_CHOCK = re.compile(r"chock(?:[@=<>~!\[\s].*)?$")
_CHOCK_MODULE = re.compile(r"-[a-z]*mchock(?:\..*)?$")
_BUNDLE_MODULE = "chock.guardrails"
_ADOPT = "--adopt"
_SHORTEST = len("--a")
_IMPORTS = re.compile(r"chock\.(?:guardrails|cli)|from\s+chock(?:\.\w+)*\s+import")
_WRITERS = re.compile(r"\b(?:adopt|switch|set_member|write_toggle|record)\s*\(")


def _adopts(flag: str) -> bool:
    name = flag.split("=", 1)[0]
    return name.startswith(_ADOPT) or (len(name) >= _SHORTEST and _ADOPT.startswith(name))


def _after_chock(words: list[str]) -> list[list[str]]:
    """What follows `bundle` each time the words run `chock bundle`, however chock is spelled."""
    found = []
    for i, word in enumerate(words):
        base = word.rsplit("/", 1)[-1].removesuffix(EXE)
        module = i > 0 and words[i - 1].endswith("m") and word.startswith("chock.")
        if not (module or _CHOCK.match(base) or _CHOCK_MODULE.match(word)):
            continue
        if module and word.startswith(_BUNDLE_MODULE):
            found.append(words[i + 1 :])
            continue
        j = i + 1
        while j < len(words) and words[j].startswith("-"):
            j += 1
        if words[j : j + 1] == ["bundle"]:
            found.append(words[j + 1 :])
    return found


def _switches(words: list[str], *, fed: bool) -> bool:
    """Whether the words are a `chock bundle` other than plain `status` or help; `fed` by `xargs` adds more."""
    for rest in _after_chock(words):
        if fed:
            return True
        action = next((w for w in rest if not w.startswith("-")), None)
        if action is None:
            continue
        if action != "status" or any(_adopts(w) for w in rest if w.startswith("-")):
            return True
    return False


def _code_switches(command: str) -> bool:
    """A one-liner that calls the CLI, or runs it as a subprocess."""
    found = [text.lower() for text in literals(command)]
    if any(_switches(text.split(), fed=False) for text in found if " " in text):
        return True
    listed = [text for text in found if " " not in text]
    if _switches(listed, fed=False):
        return True
    if not _IMPORTS.search(command):
        return False
    return any(t in ("on", "off") or _adopts(t) for t in listed) or bool(_WRITERS.search(command))


def refused(command: str) -> bool:
    """Whether a reading of the line switches a member or adopts a changed toggle file."""
    lines = segments(command)
    for words in lines:
        fed = unwrapped(words)[2]
        if _switches([w.replace("\\", "/").lower() for w in words], fed=fed):
            return True
    return any(unwrapped(s)[0] in INTERPRETERS for s in lines) and _code_switches(command)
