"""How `chock bundle` writes a choice file and its record, and when it refuses to."""

from __future__ import annotations

import json
import os
import stat
import tempfile
from pathlib import Path

from chock.guardrails import choice, legacy, toggle
from chock.guardrails.installed import Installed, older

RESET = "chock bundle status --adopt --reset"


def scope_path(scope: str | None) -> tuple[Path, str]:
    """(the choice file of `scope`, the scope): the repository's by default inside one."""
    root = toggle.repo_root(Path.cwd())
    scope = scope or (toggle.REPO if root else toggle.USER)
    if scope == toggle.USER:
        return toggle.user_path(), scope
    if root is None:
        msg = "--scope repo needs a repository here; run it inside one, or use --scope user"
        raise SystemExit(msg)
    return root / toggle.FILENAME, scope


def current(path: Path, root: Path | None) -> dict[str, dict[str, str]]:
    """The file's toggles before the change; a link, a folder or an invalid file is refused, never overwritten.

    A deleted repository file is rebuilt from the `on` entries HEAD holds, so committing the change removes no other.
    """
    if not os.path.lexists(path):
        try:
            head = choice.seed(root) if root else {}
        except (choice.GitError, toggle.ToggleError) as exc:
            msg = f"what is committed cannot be read, so nothing is written: {exc}"
            raise SystemExit(msg) from exc
        return {b: {m: s for m, s in members.items() if s == toggle.ON} for b, members in head.items()}
    if path.is_symlink() or not path.is_file():
        msg = f"{path} is a link or not a regular file; replace it with a plain file first"
        raise SystemExit(msg)
    try:
        return toggle.read(path)
    except toggle.ToggleError as exc:
        msg = f"{path} is invalid: {exc}. Fix it, or run `{RESET}` to rewrite it empty."
        raise SystemExit(msg) from exc


def atomic(path: Path, text: str) -> None:
    """Replace `path` with `text` in one rename, keeping its mode."""
    path.parent.mkdir(parents=True, exist_ok=True)
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else None
    fd, tmp = tempfile.mkstemp(prefix=f".{path.name}-", dir=path.parent)
    with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    if mode is not None:
        os.chmod(tmp, mode)
    Path(tmp).replace(path)


def record(path: Path) -> None:
    """Record the sha256 of the toggle file as it now is, or drop the record when there is no file."""
    now = toggle.digest(path)
    if now is None:
        toggle.record_path(path).unlink(missing_ok=True)
    else:
        atomic(toggle.record_path(path), now + "\n")
        choice.self_ignore(toggle.record_path(path).parent)


def write(path: Path, toggles: dict[str, dict[str, str]]) -> None:
    """Write the choice file, then record it."""
    document = {"version": toggle.VERSION, "bundles": toggles}
    atomic(path, json.dumps(document, indent=2, sort_keys=True) + "\n")
    record(path)


def honours_records(bundles: list[Installed]) -> bool:
    """Whether a plugin that acts on an `off` only once it is recorded may be there: an older or an upgraded one."""
    return older(bundles) or any(b.upgraded for b in bundles)


def refuse_unvouched(path: Path) -> None:
    """Refuse to write a file whose record would then vouch, for such a plugin, for an `off` nobody showed."""
    why = toggle.drift(path)
    if why == toggle.DELETED and (path == toggle.user_path() or legacy.handed_to_user() is None):
        why = None  # a deletion that only tightens: the record written next replaces the stale one
    if why and (why == toggle.DELETED or toggle.has_off(path) or not path.is_file()):
        msg = f"{path}: {why}. Review it, then run `chock bundle status --adopt` before switching anything."
        raise SystemExit(msg)
