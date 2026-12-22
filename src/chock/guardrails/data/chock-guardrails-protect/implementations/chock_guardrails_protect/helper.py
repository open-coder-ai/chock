"""The one run under the plugin that passes: the add-only helper, in the shape the session-start notice prints."""

from __future__ import annotations

import os
import re

#: An interpreter, the helper, `--recommended` or ids, and optionally `--scope user|repo`. Nothing else, on one line.
_LINE = re.compile(
    r'[ \t]*(?:&[ \t]+)?(?:python3?|py|"(?P<python>[^"$`\r\n]+)")[ \t]+'
    r"""(?:"(?P<quoted>[^"$`\r\n]+)"|(?P<plain>[^\s"'$`;&|<>()]+))"""
    r"(?:[ \t]+--recommended|(?:[ \t]+[a-z0-9][a-z0-9_-]*)+)(?:[ \t]+--scope[ \t]+(?:user|repo))?\s*"
)
_DRIVE = re.compile(r"[A-Za-z]:[\\/]")


def _spelled(path: str) -> str:
    """A path as compared: a Windows one with forward slashes."""
    return path.replace("\\", "/") if _DRIVE.match(path) else path


def adds_only(command: str, roots: list[str], interpreter: str) -> bool:
    """Whether a line only runs `<root>/scripts/chock_on.py`, by its own path, with the hook's Python."""
    found = _LINE.fullmatch(command)
    if not found or (found["python"] and _spelled(found["python"]) != _spelled(interpreter)):
        return False
    helper = found["quoted"] or os.path.expanduser(found["plain"])
    return _spelled(helper) in {_spelled(f"{root}/scripts/chock_on.py") for root in roots if root}
