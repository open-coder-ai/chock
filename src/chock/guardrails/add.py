"""The add-only helper a merged plugin ships as `chock_on.py`: turns guardrails on, and does nothing else.

No code path here writes anything but an added `on`: an entry already in the file, `off` included, is left as it is.
Stdlib only.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))  # its neighbours, also under PYTHONSAFEPATH

try:  # beside this helper in a merged plugin; inside the chock package everywhere else
    import chock_bundle_choice as choice
    import chock_bundle_state as ts
except ImportError:
    from chock.guardrails import choice
    from chock.guardrails import toggle_state as ts

LOCK = "guardrails-add.lock"


class RefusedError(Exception):
    """Nothing was written."""


def _target(scope: str) -> tuple[Path, Path | None]:
    if scope == "user":
        return choice.user_path(), None
    root = choice.repo_root(Path.cwd())
    if root is None:
        msg = "--scope repo needs a repository here"
        raise RefusedError(msg)
    return root / choice.FILENAME, root


def _existing(path: Path, root: Path | None) -> dict[str, dict[str, str]]:
    """What the file already says; an unreadable, linked or odd one is refused, never replaced."""
    if os.path.lexists(path):
        if not path.is_file():
            msg = f"{path} is a folder or a special file, so it is left as it is"
            raise RefusedError(msg)
        try:
            return ts.read(path)
        except ts.ToggleError as exc:
            msg = f"{path} cannot be read, so it is left as it is: {exc}"
            raise RefusedError(msg) from exc
    return choice.committed(root) if root else {}  # a deleted working file is rebuilt from HEAD, not from nothing


def _write(path: Path, bundles: dict[str, dict[str, str]]) -> None:
    scratch = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    with open(scratch, "x", encoding="utf-8", newline="\n") as out:
        out.write(json.dumps({"version": ts.VERSION, "bundles": bundles}, indent=2, sort_keys=True) + "\n")
    os.replace(scratch, path)


def add(members: choice.Listing, ids: list[str], scope: str) -> tuple[list[str], list[str]]:
    """Add `on` for each of `ids` that has no entry; returns (the ones added, the ones an `off` entry keeps)."""
    unknown = [i for i in ids if i not in members.ids]
    if unknown or not ids:
        msg = f"not a guardrail of this plugin: {', '.join(unknown) or '(none given)'}"
        raise RefusedError(msg)
    path, root = _target(scope)
    if os.path.islink(path.parent) or os.path.islink(path):
        msg = f"{path} is or sits behind a link"
        raise RefusedError(msg)
    lock = path.parent / "state" / LOCK
    lock.parent.mkdir(parents=True, exist_ok=True)
    choice.self_ignore(lock.parent)
    try:
        handle = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    except FileExistsError as exc:
        msg = f"another add is running (or left {lock} behind)"
        raise RefusedError(msg) from exc
    try:
        bundles = _existing(path, root)
        entries = bundles.get(members.bundle, {})
        new = [i for i in dict.fromkeys(ids) if i not in entries]
        if new:
            bundles[members.bundle] = {**entries, **dict.fromkeys(new, ts.ON)}
            _write(path, bundles)
        return new, [i for i in dict.fromkeys(ids) if entries.get(i) == ts.OFF]
    finally:
        os.close(handle)
        lock.unlink()


def main() -> int:
    parser = argparse.ArgumentParser(prog="chock_on", allow_abbrev=False, description="Turn chock guardrails on")
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--recommended", action="store_true")
    parser.add_argument("--scope", choices=("user", "repo"), default="user")
    args = parser.parse_args()
    try:
        members = choice.listing(Path(__file__).with_name(choice.MEMBERS_NAME))
        new, kept = add(members, args.ids + list(members.recommended if args.recommended else ()), args.scope)
    except (RefusedError, OSError, ValueError, KeyError, TypeError) as exc:
        sys.stderr.write(f"nothing changed: {exc}\n")
        return 1
    sys.stdout.write(f"turned on: {', '.join(new)}\n" if new else "nothing to add\n")
    if kept:
        sys.stderr.write(f"left off, only a person turns these on again (`chock bundle on`): {', '.join(kept)}\n")
    return 1 if kept else 0


if __name__ == "__main__":
    sys.exit(main())
