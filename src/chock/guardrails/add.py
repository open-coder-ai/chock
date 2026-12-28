"""The add-only helper a merged plugin ships as `chock_on.py`: turns guardrails on, and does nothing else.

No code path here writes anything but an added `on`: an entry already in the file, `off` included, is left as it is.
Stdlib only.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import stat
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


class RefusedError(Exception):
    """Nothing was written."""


def _older_plugin(folders: list[str]) -> Path | None:
    """A chock-built plugin whose member list does not say `default: off`: it refuses a file it did not record."""
    for parent in (Path(folder).expanduser() for folder in folders):
        if not parent.is_dir():
            continue
        for found in sorted(
            p for p in parent.iterdir() if (p / choice.MARKER_NAME).is_file() and not p.name.startswith(".")
        ):
            try:
                listed = json.loads((found / "scripts" / choice.MEMBERS_NAME).read_text(encoding="utf-8"))
                older = listed.get("default") != choice.OFF_BY_DEFAULT
            except (OSError, ValueError, AttributeError, RecursionError):
                older = True
            if older:
                return found
    return None


def _target(scope: str) -> tuple[Path, Path | None]:
    if scope == "user":
        return choice.user_path(), None
    root = choice.repo_root(Path.cwd())
    if root is None:
        msg = "--scope repo needs a repository here"
        raise RefusedError(msg)
    return root / choice.FILENAME, root


def _existing(path: Path, root: Path | None) -> tuple[dict[str, dict[str, str]], str | None]:
    """(what the file says, the sha256 of the very bytes that said it); an unreadable or odd one is refused."""
    if os.path.lexists(path):
        if not path.is_file():
            msg = f"{path} is a folder or a special file, so it is left as it is"
            raise RefusedError(msg)
        try:
            data = path.read_bytes()
            return ts.parse_bytes(data), hashlib.sha256(data).hexdigest()
        except (OSError, ts.ToggleError) as exc:
            msg = f"{path} cannot be read, so it is left as it is: {exc}"
            raise RefusedError(msg) from exc
    try:
        return choice.seed(root) if root else {}, None  # a deleted working file is rebuilt from HEAD, not from nothing
    except (choice.GitError, ts.ToggleError) as exc:
        msg = f"what is committed cannot be read, so nothing is written: {exc}"
        raise RefusedError(msg) from exc


def _write(path: Path, bundles: dict[str, dict[str, str]]) -> str:
    """Write the file whole; returns the sha256 of what was written."""
    mode = stat.S_IMODE(path.stat().st_mode) if path.exists() else None
    scratch = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    text = json.dumps({"version": ts.VERSION, "bundles": bundles}, indent=2, sort_keys=True) + "\n"
    with open(scratch, "x", encoding="utf-8", newline="\n") as out:
        out.write(text)
    if mode is not None:
        os.chmod(scratch, mode)  # the file stays as closed as the person made it
    os.replace(scratch, path)
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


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
    with choice.locked(path.parent / "state"):
        bundles, read = _existing(path, root)
        entries = bundles.get(members.bundle, {})
        new = [i for i in dict.fromkeys(ids) if i not in entries]
        if new:
            bundles[members.bundle] = {**entries, **dict.fromkeys(new, ts.ON)}
            # Another plugin may honour an `off` only once recorded, so a record that matched is kept matching.
            vouched = read is not None and read == ts.recorded(path)
            written = _write(path, bundles)
            if vouched:
                ts.record_path(path).write_text(f"{written}\n", encoding="utf-8")
        return new, [i for i in dict.fromkeys(ids) if entries.get(i) == ts.OFF]


def _report(members: choice.Listing, ids: list[str], kept: list[str], target: Path) -> None:
    """Say what the files together turn on for the ids asked for, where that differs from the file written."""
    found = choice.chosen([Path.cwd()], members)
    for name in kept:
        if name in found.on:
            why = "another choice file or HEAD turns it on"
            if members.picked and name in found.uncommitted:
                why = "the off is not committed yet"
            if name in found.unread:
                why = "the off could not be read from git"
            sys.stderr.write(f"{name}: {target} says off, but it is on: {why}\n")
        else:
            sys.stderr.write(f"left off, only a person turns this on again (`chock bundle on`): {name}\n")
    for name in ids:
        if name in found.offs and name not in kept:
            sys.stdout.write(
                f"note: {found.offs[name]} says off for {name}; the files are added together, so it is on\n"
            )


def _listed() -> choice.Listing:
    """This plugin's members; refused where an older plugin would not take a file this helper wrote."""
    path = Path(__file__).with_name(choice.MEMBERS_NAME)
    members = choice.listing(path)
    older = _older_plugin(json.loads(path.read_text(encoding="utf-8")).get("plugin_folders", []))
    if older:
        msg = (
            f"an older chock plugin ({older}) would refuse a file this helper wrote, so turn it on "
            "with `chock bundle on <policy-id>` instead"
        )
        raise RefusedError(msg)
    return members


def main() -> int:
    parser = argparse.ArgumentParser(prog="chock_on", allow_abbrev=False, description="Turn chock guardrails on")
    parser.add_argument("ids", nargs="*")
    parser.add_argument("--recommended", action="store_true")
    parser.add_argument("--scope", choices=("user", "repo"), default="user")
    args = parser.parse_args()
    try:
        members = _listed()
        ids = args.ids + list(members.recommended if args.recommended else ())
        new, kept = add(members, ids, args.scope)
        sys.stdout.write(f"turned on: {', '.join(new)}\n" if new else "nothing to add\n")
        _report(members, list(dict.fromkeys(ids)), kept, _target(args.scope)[0])
    except (RefusedError, OSError, ValueError, KeyError, TypeError, RecursionError) as exc:
        sys.stderr.write(f"nothing changed: {exc}\n")
        return 1
    if args.scope == "repo" and new:
        sys.stdout.write(f"the team gets this once {choice.FILENAME} is committed\n")
    return 1 if kept else 0


if __name__ == "__main__":
    sys.exit(main())
