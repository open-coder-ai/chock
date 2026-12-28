"""Which members of a merged plugin are on: off unless a choice file says `on`. Stdlib only: shipped beside the wrapper.

The repository's file, the user's and HEAD's copy are added together; an invalid file adds the recommended set. In a
plugin `chock install` built, whose members a person picked, each is on unless an `off` counts (`_offs_at`).
Also the lock every writer of a choice file takes. What a session remembers is `memory`'s.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import os
import platform
import secrets
import time
from collections.abc import Iterator
from pathlib import Path
from typing import NamedTuple

try:  # beside the wrapper in a merged plugin; inside the chock package everywhere else
    import chock_bundle_state as ts
    from chock_bundle_log import GitError, head_blob, head_text
except ImportError:
    from chock.guardrails import toggle_state as ts
    from chock.guardrails.chock_bundle_log import GitError, head_blob, head_text

FILENAME = ".chock/guardrails.json"
MEMBERS_NAME = "chock_bundle.json"
#: The member list's `default` in a plugin whose members are off until chosen; an installed list without it is older.
OFF_BY_DEFAULT = "off"
#: `chock install`'s marker at the plugin's root.
MARKER_NAME = "chock.selection.json"
LOCK = "guardrails-add.lock"
#: For a lock with no live holder on this host: left behind once this old, or dated this far ahead.
LOCK_STALE_SECONDS = 10 * 60
#: How long a writer waits for the others, by the clock: a count of tries ran out early on a loaded machine.
LOCK_WAIT_SECONDS = 3
_LOCK_WAIT_MS = 50


class LockedError(OSError):
    """Another writer of a choice file holds the lock, or its folder cannot safely hold one."""


class Listing(NamedTuple):
    """The plugin's own member list."""

    bundle: str
    ids: tuple[str, ...]
    recommended: tuple[str, ...]
    #: Built by `chock install` from a selection: every member is on unless switched off.
    picked: bool = False


class Choice(NamedTuple):
    """What the files say now, before a session's own memory."""

    on: set[str]
    bad: list[str]
    #: member -> a file that says `off` for it.
    offs: dict[str, Path]
    #: On only because HEAD's copy says so: a removal there is not committed yet.
    uncommitted: set[str]
    #: Entries naming a member or a plugin this one does not have.
    unknown: int = 0
    #: Why HEAD could not be read, and the members on for this call only because of it.
    failed: tuple[str, ...] = ()
    forced: frozenset[str] = frozenset()
    #: In a picked plugin: a repository `off` HEAD could not confirm, and each `off` an `on` elsewhere overrides.
    unread: frozenset[str] = frozenset()
    overridden: tuple[tuple[str, Path], ...] = ()


def listing(path: Path) -> Listing:
    """The member list at `path`; raises on one it cannot read or that is damaged, so every member stays on."""
    doc = json.loads(path.read_text(encoding="utf-8"))
    if doc.get("default") != OFF_BY_DEFAULT:  # every list this code ships beside says so
        msg = "the member list does not say its members are off by default"
        raise ValueError(msg)
    members = doc["members"]
    ids = tuple(m["id"] for m in members)
    if not ids or not all(isinstance(i, str) for i in ids):
        msg = "the member list names no member"
        raise ValueError(msg)
    marked = tuple(m["id"] for m in members if m.get("recommended") is True)
    return Listing(str(doc["bundle"]), ids, marked, doc.get("picked", False) is not False)


def user_path() -> Path:
    """The user-scope choice file."""
    return Path.home() / FILENAME


def repo_root(start: Path) -> Path | None:
    """The repository `start` is in: the nearest folder holding `.git`, or None outside one."""
    here = Path(start).absolute()
    return next((folder for folder in (here, *here.parents) if (folder / ".git").exists()), None)


def scopes(start: Path) -> list[Path]:
    """Every choice file that counts for work at `start`: the repository's, then the user's."""
    root = repo_root(start)
    return [*([root / FILENAME] if root else []), user_path()]


def committed(root: Path) -> dict[str, dict[str, str]]:
    """The choices HEAD holds for the repository at `root`; none when HEAD has no valid copy or git fails."""
    try:
        return ts.parse(head_text(root, FILENAME) or "")
    except ts.ToggleError:
        return {}


def seed(root: Path) -> dict[str, dict[str, str]]:
    """What a writer rebuilds a deleted repository file from; GitError or ToggleError when HEAD cannot be read."""
    blob = head_blob(root, FILENAME)
    return {} if blob is None else ts.parse_bytes(blob)


class _Found:
    """What the sources read so far say."""

    def __init__(self, members: Listing) -> None:
        self.members = members
        self.on: set[str] = set()
        self.offs: dict[str, Path] = {}
        self.unknown: set[tuple[str, str]] = set()

    def read(self, toggles: dict[str, dict[str, str]], path: Path | None) -> set[str]:
        """The members `toggles` turns on; its `off` entries are kept for `path`, a working file."""
        for bundle, entries in toggles.items():
            self.unknown |= {(bundle, m) for m in entries if bundle != self.members.bundle or m not in self.members.ids}
        entries = toggles.get(self.members.bundle, {})
        if path is not None:
            self.offs.update({m: path for m, state in entries.items() if state == ts.OFF})
        return {m for m, state in entries.items() if state == ts.ON} & set(self.members.ids)


def _working(path: Path) -> tuple[dict[str, dict[str, str]] | None, str | None]:
    """(what the file says, why it says nothing): (None, None) when there is no file."""
    if not os.path.lexists(path):
        return None, None
    if not path.is_file():  # a folder, a broken link or a special file is never opened
        return None, f"{path}: not a regular file"
    try:
        return ts.read(path), None
    except ts.ToggleError as exc:
        return None, f"{path}: {exc}"


def _offs(toggles: dict[str, dict[str, str]], bundle: str) -> set[str]:
    return {m for m, state in toggles.get(bundle, {}).items() if state == ts.OFF}


def _offs_at(start: Path, bundle: str, heads: dict[Path, dict]) -> tuple[dict[str, Path], set[str], set[str]]:
    """(member -> the file whose `off` counts at `start`, offs HEAD does not hold, offs HEAD could not be read for).

    The user's file counts as written; the repository's only for what HEAD's copy, in `heads`, says too.
    """
    user = user_path()
    counted = dict.fromkeys(_offs(_working(user)[0] or {}, bundle), user)
    root = repo_root(start)
    if root is None or root / FILENAME == user:
        return counted, set(), set()
    wanted = _offs(_working(root / FILENAME)[0] or {}, bundle)
    if root not in heads:
        return counted, set(), wanted
    held = wanted & _offs(heads[root], bundle)
    return {**counted, **dict.fromkeys(held, root / FILENAME)}, wanted - held, set()


def _picked(starts: list[Path], members: Listing, heads: dict[Path, dict], named: set[str], choice: Choice) -> Choice:
    """`choice` with the picked members on, but those every one of `starts` has off; `named` are on by an `on`."""
    said = [_offs_at(start, members.bundle, heads) for start in starts]
    off = {m: path for m, path in said[0][0].items() if all(m in counted for counted, _, _ in said)}
    rest = set(members.ids) - set(off) - named
    pending, unread = (set().union(*sets) for sets in list(zip(*said, strict=True))[1:])
    on = choice.on | rest
    forced = (choice.forced - rest) | (rest & unread)  # out of the note: only what is on BECAUSE HEAD was not read
    return choice._replace(
        on=on,
        offs={**choice.offs, **off},
        uncommitted=choice.uncommitted | ((pending & on) - named),
        forced=frozenset(forced),
        unread=frozenset(unread & on),
        overridden=tuple((m, off[m]) for m in sorted(set(off) & named)),
    )


def chosen(starts: list[Path], members: Listing) -> Choice:
    """The members the files of every one of `starts` turn on, and what is wrong with any of them."""
    found, bad, readable = _Found(members), [], set()
    for path in dict.fromkeys(path for start in starts for path in scopes(start)):
        toggles, why = _working(path)
        bad += [why] if why else []
        if toggles is not None:
            readable.add(path)
            found.on |= found.read(toggles, path)
    held: set[str] = set()
    failed: list[str] = []
    everything = False
    heads: dict[Path, dict] = {}
    for root in dict.fromkeys(filter(None, map(repo_root, starts))):
        try:
            blob = head_blob(root, FILENAME)
            heads[root] = {} if blob is None else ts.parse_bytes(blob)
            held |= found.read(heads[root], None)
        except ts.ToggleError as exc:
            bad.append(f"HEAD's {FILENAME} in {root}: {exc}")
        except GitError as exc:
            failed.append(f"{root}: {exc}")
            everything = everything or root / FILENAME not in readable  # nothing left to say what was committed
    on = found.on | held | (set(members.recommended) & set(members.ids) if bad else set())
    forced = frozenset(set(members.ids) - on) if everything else frozenset()
    choice = Choice(on | forced, bad, found.offs, held - found.on, len(found.unknown), tuple(failed), forced)
    return _picked(starts, members, heads, found.on | held, choice) if members.picked else choice


def self_ignore(state: Path) -> None:
    """Give a real `.chock/state` folder a `.gitignore` of `*`, leaving one that is there alone. Never raises."""
    if state.name != "state" or state.parent.name != ".chock":
        return
    if os.path.islink(state) or os.path.islink(state.parent) or not os.path.isdir(state):
        return
    with contextlib.suppress(OSError), open(state / ".gitignore", "x", encoding="utf-8", newline="\n") as out:
        out.write("*\n")


def _host() -> str:
    return hashlib.sha256(platform.node().encode("utf-8", "surrogatepass")).hexdigest()[:8]


def _running(pid: int) -> bool:
    if os.name == "nt":  # signal 0 is Ctrl-C there, so the process is opened instead
        import ctypes  # noqa: PLC0415 -- Windows only

        handle = ctypes.windll.kernel32.OpenProcess(0x1000, 0, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
        if handle:
            ctypes.windll.kernel32.CloseHandle(handle)
        return bool(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _live(lock: Path) -> bool:
    """Whether another writer may still hold `lock`, a `guardrails-add.lock.<host>.<pid>.<random>`."""
    owner = lock.name[len(LOCK) + 1 :].split(".")
    if len(owner) > 1 and owner[0] == _host() and owner[1].isdigit() and int(owner[1]) and _running(int(owner[1])):
        return True
    try:
        return abs(time.time() - lock.stat().st_mtime) <= LOCK_STALE_SECONDS
    except OSError:
        return False


def _take(state: Path) -> Path:
    """This writer's own lock file, held while no other live one is there.

    Each writer creates its own name and only then looks for others, so of any two the later one sees the earlier and
    steps back: nothing is ever taken over.
    """
    deadline = time.monotonic() + LOCK_WAIT_SECONDS
    while True:
        mine = state / f"{LOCK}.{_host()}.{os.getpid()}.{secrets.token_hex(8)}"
        os.close(os.open(mine, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
        others = [state / name for name in os.listdir(state) if name.startswith(LOCK) and name != mine.name]
        if not any(map(_live, others)):
            for left in others:
                with contextlib.suppress(OSError):
                    left.unlink()
            return mine
        with contextlib.suppress(OSError):
            mine.unlink()
        if time.monotonic() >= deadline:
            break
        time.sleep(secrets.randbelow(_LOCK_WAIT_MS) / 1000)
    msg = f"another change to a choice file is running (or left a {LOCK} file in {state} within the last minute)"
    raise LockedError(msg)


@contextlib.contextmanager
def locked(state: Path) -> Iterator[None]:
    """Hold the lock every writer of the choice file beside `state` takes, from its read to its write."""
    if os.path.islink(state):
        msg = f"{state} is a link"
        raise LockedError(msg)
    state.mkdir(parents=True, exist_ok=True)
    self_ignore(state)
    lock = _take(state)
    try:
        yield
    finally:
        with contextlib.suppress(OSError):
            lock.unlink()
