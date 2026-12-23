"""Gate runner: at a merge commit, the paths this change only takes from origin's default branch."""

from __future__ import annotations

import os
import re
import subprocess
import tempfile
from pathlib import Path

from .context import _GIT, GateContext
from .gitparse import ListingError

# >>> gate.py 31
#: The server's default branch, `master` only where there is no `main`. Never a local branch, and never origin/HEAD:
#: a local branch can carry commits no hook saw, and `git remote set-head` points origin/HEAD anywhere.
_DEFAULT_REFS = ("refs/remotes/origin/main", "refs/remotes/origin/master")
#: A full object id; anything else in MERGE_HEAD is not read.
_OBJECT_ID_RE = re.compile(r"(?:[0-9a-f]{40}|[0-9a-f]{64})")
#: git names each side of a merge it is about to commit itself: MERGE_HEAD is not written yet there.
_GITHEAD = "GITHEAD_"
_NO_REPLACE = "--no-replace-objects"
#: Above these, no three-way result is computed and the files are judged as before.
_MERGE_FILES = 100
_MERGE_CHARS = 200_000


def _commit_id(ctx: GateContext, ref: str) -> str:
    return ctx._git(_NO_REPLACE, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}").strip()


def _default_commit(ctx: GateContext) -> str:
    """The commit of the first default ref that exists, by its exact name: `rev-parse` would also take a local
    branch or tag spelled like it."""
    for ref in _DEFAULT_REFS:
        found = ctx._git("show-ref", "--verify", "--hash", ref).strip()
        if found:
            return _commit_id(ctx, found)
    return ""


def _merge_heads(ctx: GateContext) -> list[str]:
    """The other parents of the merge being committed; none when there is no merge or any entry is unreadable."""
    where = ctx._git("rev-parse", "--git-path", "MERGE_HEAD").strip()
    if not where:
        return []
    try:
        heads = Path(ctx.repo_root, where).read_text(encoding="ascii").split()
    except FileNotFoundError:
        heads = [name.removeprefix(_GITHEAD) for name in os.environ if name.startswith(_GITHEAD)]
    except (OSError, UnicodeDecodeError):
        return []
    if all(_OBJECT_ID_RE.fullmatch(head) and _commit_id(ctx, head) == head for head in heads):
        return heads
    return []


def _differs(ctx: GateContext, *revs: str) -> set[str]:
    """Paths that differ between two revisions, or between one and the index (`--cached`)."""
    return set(ctx._listing("diff", *revs, "--name-only", "--no-renames", options=(_NO_REPLACE,)))


def _run(ctx: GateContext, *args: str) -> bytes | None:
    """git's output as bytes; None when it does not exit 0."""
    try:
        proc = subprocess.run(  # noqa: S603 -- reading blobs and merging copies of them
            [_GIT, _NO_REPLACE, *args], cwd=str(ctx.repo_root), capture_output=True, check=False
        )
    except OSError:
        return None
    return proc.stdout if proc.returncode == 0 else None


def _clean_merge(ctx: GateContext, path: str, base: str, head: str) -> bool:
    """Whether the index holds exactly git's own conflict-free three-way result: nothing was edited by hand."""
    names = ("HEAD", base, head, ":0")
    blobs = [_run(ctx, "cat-file", "blob", f"{rev}:{path}") for rev in names]
    if any(blob is None or len(blob) > _MERGE_CHARS for blob in blobs):
        return False
    with tempfile.TemporaryDirectory(prefix="chock-merge-") as scratch:
        sides = [Path(scratch, side) for side in ("ours", "base", "theirs")]
        for side, blob in zip(sides, blobs, strict=False):
            side.write_bytes(blob)
        return _run(ctx, "merge-file", "-p", "-q", *map(str, sides)) == blobs[-1]


def _taken_from(ctx: GateContext, head: str, default: str, wanted: set[str]) -> set[str]:
    """Paths `head` changed whose index entry is what the merge alone gives and `default` still holds.

    This branch did not touch them, or (one merge base, a `wanted` path) the index is the clean three-way result.
    """
    bases = ctx._git(_NO_REPLACE, "merge-base", "--all", "HEAD", head).split()
    if not bases:
        return set()
    theirs = [_differs(ctx, base, head) for base in bases]
    ours = [_differs(ctx, base, "HEAD") for base in bases]
    one_sided = set.intersection(*(t - o for t, o in zip(theirs, ours, strict=True)))
    taken = one_sided - _differs(ctx, "--cached", head) - _differs(ctx, "--cached", default)
    both = wanted & theirs[0] & ours[0] - _differs(ctx, head, default) if len(bases) == 1 else set()
    if len(both) <= _MERGE_FILES:
        taken |= {path for path in both if _clean_merge(ctx, path, bases[0], head)}
    return taken


def _hiding(ctx: GateContext, taken: set[str]) -> set[str]:
    """Those of `taken` git pairs with a file that is not: setting one aside would take that file's deletion with it."""
    listed = ctx._listing("diff", "--cached", "-M", "--name-status", "--diff-filter=R", options=(_NO_REPLACE,))
    return {new for old, new in zip(listed[1::3], listed[2::3], strict=True) if old not in taken}


def merged_from_default(ctx: GateContext, wanted: set[str]) -> set[str]:
    """Paths whose whole change is the merge bringing in what origin's default branch already holds.

    `wanted` bounds the files both sides changed that are worth merging again to see.
    """
    try:
        default = _default_commit(ctx)
        taken: set[str] = set()
        for head in _merge_heads(ctx) if default else []:
            if ctx._git(_NO_REPLACE, "merge-base", head, default).strip() == head:
                taken |= _taken_from(ctx, head, default, wanted)
        return taken - _hiding(ctx, taken) if taken else taken
    except (ListingError, OSError):
        return set()
