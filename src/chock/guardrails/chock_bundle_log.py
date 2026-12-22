"""The toggle wrapper's log line and HEAD lookup. Stdlib only: shipped beside the wrapper in every merged plugin."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

try:  # beside the wrapper in a merged plugin; inside the chock package everywhere else
    from chock_journal import LOG_INFO, LOG_OFF, log_append, log_settings
except ImportError:
    from chock.gate.runner.journal import LOG_INFO, LOG_OFF, log_append, log_settings

_LOG_PARTS = ("log", "gate-events.jsonl")
_GIT_SECONDS = 5


class GitError(RuntimeError):
    """git could not say what HEAD holds: not the same as HEAD not holding it."""


def _git(root: Path, *args: str) -> subprocess.CompletedProcess:
    argv = ["git", "-C", str(root), *args]
    try:
        return subprocess.run(argv, capture_output=True, timeout=_GIT_SECONDS, check=False)  # noqa: S603
    except (OSError, subprocess.SubprocessError) as exc:
        msg = f"git did not answer ({type(exc).__name__})"
        raise GitError(msg) from exc


def _failed(proc: subprocess.CompletedProcess) -> GitError:
    return GitError(f"git failed: {proc.stderr.decode('utf-8', 'replace').strip()}")


def _unborn(root: Path) -> bool:
    """Whether HEAD names a branch that has no ref anywhere, loose or packed: there is no commit yet."""
    head = _git(root, "symbolic-ref", "--quiet", "HEAD")
    common = _git(root, "rev-parse", "--git-common-dir")
    if head.returncode or common.returncode:
        return False
    ref = head.stdout.decode("utf-8", "surrogateescape").strip()
    folder = root / common.stdout.decode("utf-8", "surrogateescape").strip()
    if os.path.lexists(folder / ref):  # a ref that is there and does not resolve is broken
        return False
    try:
        packed = (folder / "packed-refs").read_bytes()
    except FileNotFoundError:
        return True
    except OSError:
        return False
    return f" {ref}\n".encode("utf-8", "surrogateescape") not in packed.replace(b"\r", b"")


def head_blob(root: Path, name: str) -> bytes | None:
    """`name` as HEAD of the repository at `root` holds it; None when HEAD's tree has no such path.

    An object that is named but cannot be read is a GitError, not an absent file.
    """
    listed = _git(root, "ls-tree", "-z", "--full-tree", "HEAD", "--", name)
    if listed.returncode:
        if _unborn(root):
            return None
        raise _failed(listed)
    if not listed.stdout:
        return None
    _mode, kind, oid = listed.stdout.split(b"\t", 1)[0].split()
    if kind != b"blob":
        return b""
    shown = _git(root, "cat-file", "blob", oid.decode("ascii"))
    if shown.returncode:
        raise _failed(shown)
    return shown.stdout


def head_text(root: Path, name: str) -> str | None:
    """`head_blob` as text for a caller that reads a failure, or a file that is not UTF-8, as no copy."""
    try:
        blob = head_blob(root, name)
        return None if blob is None else blob.decode("utf-8")
    except (GitError, UnicodeDecodeError):
        return None


def vouched(toggles: dict[str, dict[str, str]], head: dict[str, dict[str, str]]) -> tuple[dict, list[str]]:
    """(`toggles` keeping only the offs `head` also has, the `bundle/member` offs it dropped)."""
    dropped = [
        f"{b}/{m}" for b, ms in toggles.items() for m, s in ms.items() if s == "off" and head.get(b, {}).get(m) != "off"
    ]
    return {b: {m: s for m, s in ms.items() if f"{b}/{m}" not in dropped} for b, ms in toggles.items()}, dropped


def _repo(start: Path) -> Path | None:
    here = Path(start).absolute()
    return next((folder for folder in (here, *here.parents) if (folder / ".git").exists()), None)


def log_off(governing: Path, bundle: str, member: str) -> None:
    """One info line in chock's log beside the governing file, unless the level is off. Best effort: never raises."""
    try:
        level, size = log_settings(_repo(Path.cwd()))
        if level == LOG_OFF:
            return
        record = {"route": "plugin", "level": LOG_INFO, "policy_id": member, "surface": "plugin", "event": "toggle"}
        record |= {"kind": "guardrails-off", "bundle": bundle, "verdict": "off"}
        log_append(governing.parent.joinpath(*_LOG_PARTS), record, size)
    except Exception:  # noqa: BLE001 -- a log line must never change the verdict
        return
