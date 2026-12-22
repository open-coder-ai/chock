"""Past these a line is refused unread, so that no line can outlast the hook's time."""

from __future__ import annotations

import re

MAX_CHARS, MAX_COMMANDS, LONGEST_BRACED = 50_000, 2_000, 4_096
TOO_LONG = " The line is too long to check: split it."
_COMMAND_END = re.compile(r"\$\(|[()]\s|[;&|\n\r]+")


def too_long(command: str) -> bool:
    """Too many characters or commands, or a word too long to expand its brace list."""
    if len(command) > MAX_CHARS or len(_COMMAND_END.split(command)) > MAX_COMMANDS:
        return True
    return any(len(word) > LONGEST_BRACED and "{" in word for word in command.split())
