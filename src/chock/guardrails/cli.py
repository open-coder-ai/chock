"""`chock bundle on|off <policy-id>` and `chock bundle status`: the only writers and the reader of the toggle file."""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from chock.guardrails import choice, legacy, toggle
from chock.guardrails.installed import Installed, chosen, installed, older
from chock.guardrails.plugin import PROTECT_ID
from chock.guardrails.writer import (
    RESET,
    atomic,
    current,
    honours_records,
    record,
    refuse_unvouched,
    scope_path,
    write,
)
from chock.stop_common import person_only_refused

EXIT_USAGE = 2


def _bundle_for(policy_id: str, given: str | None, bundles: list[Installed]) -> str:
    if given:
        if not toggle.NAME_RE.fullmatch(given):
            msg = f"bundle name {given!r} must match {toggle.NAME_RE.pattern}"
            raise SystemExit(msg)
        if given not in {b.name for b in bundles}:
            print(f"warning: no installed chock bundle is named {given!r}; the setting waits for one")
        return given
    names = sorted({b.name for b in bundles if policy_id in {i for i, _ in b.members}})
    if len(names) == 1:
        return names[0]
    if not names:
        msg = f"no installed chock bundle carries {policy_id!r}; name it with --bundle <name>"
    else:
        msg = f"{policy_id!r} is in several bundles ({', '.join(names)}); name one with --bundle <name>"
    raise SystemExit(msg)


def _recorded_offs(path: Path) -> dict[str, set[str]]:
    """{bundle: members} the file switches off as 1.4 honoured it: valid, and as `chock bundle` last wrote it."""
    if not path.is_file() or toggle.drift(path):
        return {}
    try:
        return {b: {m for m, s in ms.items() if s == toggle.OFF} for b, ms in toggle.read(path).items()}
    except toggle.ToggleError:
        return {}


def keep_current(bundle: str | None) -> int:
    """Move each upgraded plugin to the new rules, in the user's own file whatever the current folder is.

    `on` for every member it kept on, except those that file itself switches off; then it forgets it was 1.4.
    """
    found = [b for b in installed() if b.upgraded and bundle in (None, b.name)]
    if not found:
        msg = "no installed chock bundle was rebuilt over a 1.4 plugin, so there is nothing to move"
        raise SystemExit(msg)
    for item in found:
        if item.damaged:
            msg = f"{item.folder}: the install marker is damaged, so every guardrail stays on; run `chock install` again"
            raise SystemExit(msg)
    path, offs = toggle.user_path(), _recorded_offs(toggle.user_path())
    keeping: dict[str, set[str]] = {}
    for item in found:
        keeping.setdefault(item.name, set()).update({i for i, _ in item.members} & set(item.upgraded))
    for name, ids in keeping.items():
        off = ids & offs.get(name, set())
        ids -= off
        print(f"{name}: to be written as on: {', '.join(sorted(ids)) or '(none)'}")
        print(f"{name}: left off: {', '.join(sorted(off)) or '(none)'}")
    print("Note: a repository with its own file may need the kept-off guards named there.")
    refuse_unvouched(path)
    try:
        with choice.locked(path.parent / "state"):
            toggles = current(path, None)
            for name, ids in keeping.items():
                toggles.setdefault(name, {}).update(dict.fromkeys(sorted(ids), toggle.ON))
            write(path, toggles)
    except choice.LockedError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"written to {path}.")
    for item in found:  # only now: a write that failed leaves every guardrail where it was
        marker = item.folder / choice.MARKER_NAME
        record_of = json.loads(marker.read_text(encoding="utf-8"))
        del record_of["marker"]["upgraded"]
        atomic(marker, json.dumps(record_of, indent=2, sort_keys=True) + "\n")
        print(f"{item.folder}: from now on only what a choice file says is on.")
    print("A client that keeps its own copy of the plugin keeps the earlier guardrails on until it updates that copy.")
    return 0


def switch(policy_id: str, state: str, bundle: str | None, scope: str | None) -> int:
    """Set one member's state in the toggle file of `scope`."""
    if not toggle.NAME_RE.fullmatch(policy_id):
        msg = f"policy id {policy_id!r} must match {toggle.NAME_RE.pattern}"
        raise SystemExit(msg)
    if policy_id == PROTECT_ID:
        msg = f"{PROTECT_ID} is built into every bundle and cannot be switched"
        raise SystemExit(msg)
    bundles = installed()
    name = _bundle_for(policy_id, bundle, bundles)
    path, scope = scope_path(scope)
    strict = honours_records(bundles)
    if strict:
        refuse_unvouched(path)
    try:
        with choice.locked(path.parent / "state"):  # the add-only helper takes the same lock
            toggles = current(path, toggle.repo_root(Path.cwd()) if scope == toggle.REPO else None)
            toggles.setdefault(name, {})[policy_id] = state
            write(path, toggles)
    except choice.LockedError as exc:
        raise SystemExit(str(exc)) from exc
    print(f"{policy_id} in {name} is now {state} at {scope} scope ({path}).")
    root = toggle.repo_root(Path.cwd())
    if strict and scope == toggle.USER and root is not None and os.path.lexists(root / toggle.FILENAME):
        print(f"note: {root / toggle.FILENAME} governs this repository; the user file applies only outside it.")
    if state == toggle.OFF:
        _still_on(policy_id, name, bundles)
    if scope == toggle.REPO and state == toggle.OFF:
        print("Commit it: a policy is off in a repository only once HEAD's copy says so, and")
        print("`chock check --only baseline` reports a policy switched off against the base as a loosening.")
        print(f"This applies only once {toggle.FILENAME} is committed, and from the next session.")
    return 0


def _still_on(policy_id: str, name: str, bundles: list[Installed]) -> None:
    """Say when an `off` just written does not turn the member off: the files are added together."""
    item = next((b for b in bundles if b.name == name and b.off_by_default), None)
    if not item:
        return
    print("Sessions already started, resumed ones included, keep it on until they end.")
    print("A client that sends no session id remembers nothing: there an `off` in your own file counts at once.")
    if policy_id in chosen(item).on:
        print(f"note: {policy_id} is still on here: another choice file, or HEAD's copy, turns it on.")


def _unadoptable(path: Path) -> str | None:
    """Why a present toggle file cannot be vouched for as it is, or None when it is a valid plain file."""
    if not os.path.lexists(path):
        return None
    if path.is_symlink() or not path.is_file():
        return "it is a link or not a regular file"
    try:
        toggle.read(path)
    except toggle.ToggleError as exc:
        return str(exc)
    return None


def _reset(path: Path) -> None:
    """Rewrite `path` as a valid file with no entry, and record it."""
    path.unlink(missing_ok=True)
    write(path, {})
    print(f"{path}: reset to an empty file (no member is named on or off).")


def adopt(*, reset: bool = False) -> int:
    """Show each toggle file in scope, then record it as the one `chock bundle` vouches for: a person's explicit step.

    An invalid file is refused, never recorded; `reset` rewrites it all on instead.
    """
    paths = toggle.scopes(Path.cwd())
    invalid = {path: why for path in paths if (why := _unadoptable(path))}
    if invalid and not reset:
        lines = [f"{path} is invalid: {why}." for path, why in invalid.items()]
        msg = "\n".join([*lines, f"Nothing was adopted. Fix it by hand, or run `{RESET}` to rewrite it empty."])
        raise SystemExit(msg)
    odd = [str(path) for path in invalid if not path.is_symlink() and not path.is_file()]
    if odd:
        msg = f"{', '.join(odd)}: a folder or special file, never removed by chock; move it aside, then run `{RESET}`"
        raise SystemExit(msg)
    for path in paths:
        if path in invalid:
            _reset(path)
            continue
        why = toggle.drift(path)
        if why is None:
            continue
        if toggle.digest(path) is None:
            print(f"{path}: absent; its record is dropped.")
        else:
            print(f"{path} ({why}), adopted as it is now:")
            print(path.read_text(encoding="utf-8", errors="replace"))
        record(path)
    print("Every toggle file in scope now matches its record.")
    return 0


def _drift_lines() -> None:
    for path in toggle.scopes(Path.cwd()):
        why = toggle.drift(path)
        if why == toggle.DELETED and path != toggle.user_path():
            why = legacy.handed_to_user() or why
        if why == toggle.DELETED:
            print(f"note: {path}: {why}; every member is on, and the next switch there drops its record")
        elif why:
            print(
                f"warning: {path}: {why}; turn ends refuse until a person re-applies it or runs `chock bundle status --adopt`"
            )


def _older_header() -> dict[str, dict[str, str]]:
    """Print the one file that governs a plugin reading an absent entry as on, and return what it switches."""
    path, scope, toggles, warning = legacy.load(Path.cwd())
    _drift_lines()
    print(f"Toggle file: {path} ({scope} scope)" if path else "Toggle file: none, so every member is on")
    if warning:
        print(f"warning: {warning}")
    if scope == toggle.REPO and os.path.lexists(toggle.user_path()):
        print(f"note: {toggle.user_path()} is not read here: the repository governs itself.")
    return toggles


def _choice_header() -> None:
    print("Choice files, added together; a member is off unless one says on:")
    for path in toggle.scopes(Path.cwd()):
        there = os.path.lexists(path)
        print(f"  {path}" if there else f"  {path} (absent)")
        if toggle.drift(path) == toggle.DELETED:
            print(f"  warning: {path}: {toggle.DELETED}")
        if not there and path != toggle.user_path() and choice.committed(path.parent.parent):
            print(f"  warning: {path}: HEAD's copy still turns on what it names until the deletion is committed")


def status() -> int:
    """Every installed chock bundle, each member's state where you stand, and its label."""
    bundles = installed()
    toggles: dict[str, dict[str, str]] = {}
    if older(bundles):
        toggles = _older_header()
    if any(b.off_by_default for b in bundles):
        _choice_header()
    if not bundles:
        print("No chock bundle is installed in any client's default folder.")
    for item in bundles:
        print(f"\n{item.name} ({item.client}, {item.folder})")
        if item.damaged:
            print("  warning: the install marker is damaged, so every guardrail is on; run `chock install` again")
        elif item.upgraded:
            print(toggle.UPGRADED)
        width = max((len(i) for i, _ in item.members), default=0)
        found = chosen(item) if item.off_by_default and not item.damaged else None
        for line in found.bad if found else []:
            print(f"  warning: {line}: the recommended set and whatever HEAD holds are on")
        for policy_id, label in item.members:
            if item.damaged:
                state = toggle.ON
            elif found is None:
                state = legacy.state(toggles, item.name, policy_id)
            else:
                state = toggle.ON if policy_id in found.on else toggle.OFF
            mark = " (recommended)" if policy_id in item.recommended else ""
            print(f"  {policy_id:{width}}  {state:3}  {label}{mark}")
    print(f"\n{PROTECT_ID} is built into every bundle and always on.")
    print("Switch one in your own shell: chock bundle off|on <policy-id> [--bundle <name>] [--scope repo|user]")
    return 0


def _on_or_off(args: argparse.Namespace) -> int:
    keeping = getattr(args, "keep_current", False)
    if keeping == (args.policy_id is not None):
        msg = "name one policy id" + (", or use --keep-current" if args.action == toggle.ON else "")
        raise SystemExit(msg)
    if keeping and args.scope:
        msg = "--keep-current writes your own file only, so it takes no --scope"
        raise SystemExit(msg)
    if keeping:
        return keep_current(args.bundle)
    return switch(args.policy_id, args.action, args.bundle, args.scope)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="chock bundle", description="Switch a member of an installed bundle.")
    sub = parser.add_subparsers(dest="action", required=True)
    for state in toggle.STATES:
        one = sub.add_parser(state, help=f"switch one policy {state}")
        one.add_argument("policy_id", nargs="?" if state == toggle.ON else None)
        if state == toggle.ON:
            one.add_argument(
                "--keep-current",
                action="store_true",
                help="for a plugin rebuilt over a 1.4 one: write what is on now as on, then follow only what is written",
            )
        one.add_argument("--bundle", help="bundle.name; needed when the policy is in several bundles")
        one.add_argument("--scope", choices=(toggle.REPO, toggle.USER), help="default: repo inside one, else user")
    shown = sub.add_parser("status", help="every installed bundle, each member's state and label")
    shown.add_argument(
        "--adopt", action="store_true", help="record each toggle file in scope as it is, after showing it"
    )
    shown.add_argument("--reset", action="store_true", help="with --adopt: rewrite an invalid toggle file all on")
    args = parser.parse_args(argv)
    if (args.action != "status" or args.adopt) and person_only_refused(
        toggle.repo_root(Path.cwd()) or Path.cwd(), "bundle"
    ):
        return 1
    try:
        if args.action == "status":
            if args.reset and not args.adopt:
                parser.error("--reset needs --adopt")
            return adopt(reset=args.reset) if args.adopt else status()
        return _on_or_off(args)
    except SystemExit as exc:
        if isinstance(exc.code, str):
            print(f"chock bundle: {exc.code}", file=sys.stderr)
            return EXIT_USAGE
        raise
