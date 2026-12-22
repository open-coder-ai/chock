"""Past these a line is refused unread, so that no line can outlast the hook's time."""

from __future__ import annotations

import re

MAX_CHARS, MAX_COMMANDS, LONGEST_BRACED = 50_000, 2_000, 4_096
TOO_LONG = " The line is too long to check: split it."
_COMMAND_END = re.compile(r"\$\(|[()]\s|[;&|\n\r]+")


def unread(command: str) -> str:
    """Why a line is refused unread ("" when it is read): too long for the time it has, or holding a NUL byte."""
    if "\0" in command:
        return " The line holds a NUL byte."
    long = len(command) > MAX_CHARS or len(_COMMAND_END.split(command)) > MAX_COMMANDS
    if long or any(len(word) > LONGEST_BRACED and "{" in word for word in command.split()):
        return TOO_LONG
    return ""
