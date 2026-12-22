"""How a merged plugin built before off-by-default reads the choice file, for `chock bundle` to report it truly.

Such a plugin carries its own wrapper: every member is on unless the governing file (the repository's, else the
user's) says `off`, matches its record and, in a repository, HEAD's copy says so too.
"""

from __future__ import annotations

import os
from pathlib import Path

from chock.guardrails import choice
from chock.guardrails import toggle_state as ts
from chock.guardrails.chock_bundle_log import vouched

REPO, USER = "repo", "user"
UNCOMMITTED = "is off in the working file but not in HEAD's, so it stays on until that change is committed"


def source(start: Path) -> tuple[Path | None, str | None]:
    """(the file that governs at `start`, its scope); a broken link or a folder governs too, read as all on."""
    root = choice.repo_root(start)
    if root is not None and os.path.lexists(root / choice.FILENAME):
        return root / choice.FILENAME, REPO
    user = choice.user_path()
    return (user, USER) if os.path.lexists(user) else (None, None)


def load(start: Path) -> tuple[Path | None, str | None, dict[str, dict[str, str]], str | None]:
    """(governing file, scope, toggles, warning). An invalid file yields no toggles: all on, plus the warning."""
    path, scope = source(start)
    if path is None:
        return None, None, {}, None
    if ts.drift(path):
        return path, scope, {}, f"{path}: {ts.DRIFTED}"
    try:
        toggles = ts.read(path)
    except ts.ToggleError as exc:
        return path, scope, {}, f"{path} is ignored, every guardrail stays on: {exc}"
    head = choice.committed(path.parent.parent) if scope == REPO else None
    toggles, dropped = vouched(toggles, head) if head is not None else (toggles, [])
    return path, scope, toggles, f"{path}: {', '.join(dropped)} {UNCOMMITTED}" if dropped else None


def state(toggles: dict[str, dict[str, str]], bundle: str, member: str) -> str:
    """A member's state: off only when its own entry says so."""
    return ts.OFF if toggles.get(bundle, {}).get(member) == ts.OFF else ts.ON


def handed_to_user() -> str | None:
    """Why a deleted repo file loosens: the user file that now governs switches members off, or is unvouched for."""
    user = choice.user_path()
    if not os.path.lexists(user):
        return None
    if ts.drift(user):
        return f"deleting it hands control to {user}, which `chock bundle` did not write"
    try:
        off = sorted(f"{b}/{i}" for b, members in ts.read(user).items() for i, s in members.items() if s == ts.OFF)
    except ts.ToggleError:
        return None
    return f"deleting it hands control to {user}, which switches {', '.join(off)} off" if off else None
