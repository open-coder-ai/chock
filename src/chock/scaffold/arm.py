"""`chock sync --committed`: arm this clone from what is committed, writing no file git tracks."""

from __future__ import annotations

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from chock import __version__
from chock.config import agents_from_config
from chock.display import inert
from chock.gate import runtime_bundle
from chock.gate.build import CatastrophicPatternError, vendor_runner
from chock.hooks.installers import NOT_A_GIT_REPO, get_hooks_dir, install_policy_hooks, is_git_repo
from chock.hooks.runtime_vendor import vendor_runtime
from chock.lock import read_lock
from chock.lock_engine import engine_constraint
from chock.output import error
from chock.scaffold.recompile import _compile_all, compiled_differences, wired_vendors

_COMPILED = ".chock/compiled/"
_RUNNER = ".chock/bin/gate.py"


def _git(repo_root: Path, *args: str, stdin: str = "") -> subprocess.CompletedProcess[bytes]:
    return subprocess.run(  # noqa: S603 -- fixed argv: git reading this clone's own index and ignore rules
        ["git", "-C", str(repo_root), *args],  # noqa: S607 -- git on PATH is the repo route's premise
        input=stdin.encode("utf-8", "surrogateescape"),
        capture_output=True,
        check=False,
        timeout=60,
    )


def _paths(output: bytes) -> set[str]:
    return set(output.decode("utf-8", "surrogateescape").split("\0")) - {""}


def _tracked(repo_root: Path) -> set[str]:
    done = _git(repo_root, "ls-files", "-z", "--", ".chock")
    if done.returncode != 0:
        msg = "git could not list the tracked files, so nothing was written"
        raise OSError(msg)
    return _paths(done.stdout)


def _stage(repo_root: Path, agents: list[str], staged: Path) -> None:
    """What a sync would compile and vendor for `agents`, written under `staged` instead of the repository."""
    _compile_all(repo_root, agents, staged / ".chock" / "compiled")
    vendor_runner(staged / ".chock")
    for vendor in wired_vendors(agents):
        if vendor in runtime_bundle.RUNTIME_AGENTS:
            vendor_runtime(staged, vendor)


def _place(repo_root: Path, staged: Path) -> None:
    """Copy from `staged` only what arming needs and git does not track.

    An ignored file is made again. So is one that is neither tracked nor ignored, when it is the gate runner or
    belongs to a policy with no committed compiled file: whatever lies there was never committed, so it is not armed.
    """
    tracked = _tracked(repo_root)
    files = {p.relative_to(staged).as_posix(): p for p in (staged / ".chock").rglob("*") if p.is_file()}
    untracked = sorted(rel for rel in set(files) - tracked if rel.startswith((_COMPILED, ".chock/bin/")))
    ignored = _paths(_git(repo_root, "check-ignore", "-z", "--stdin", stdin="\0".join(untracked)).stdout)
    synced = {rel.split("/")[2] for rel in tracked if rel.startswith(_COMPILED)}
    for rel in untracked:
        dest = repo_root / rel
        unsynced = rel == _RUNNER or (rel.startswith(_COMPILED) and rel.split("/")[2] not in synced)
        # A path through a link would write somewhere else, a tracked file included.
        if dest.resolve() != dest or not (rel in ignored or unsynced):
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(files[rel], dest)


def _say_other_version(repo_root: Path, agents: list[str]) -> None:
    """One line when a sync by this chock would change committed files."""
    diffs = compiled_differences(repo_root, agents)
    if not _git(repo_root, "ls-files", "--", ".chock/coverage.json").stdout:
        diffs = [diff for diff in diffs if diff != "differs: coverage.json"]
    engine = read_lock(repo_root).get("engine")
    if diffs or engine != engine_constraint():
        sys.stdout.write(
            f"chock: armed with the files as they are; chock {__version__} would write other tracked files than these "
            f"(chock.lock says engine {inert(engine)}). To update them, a person runs `chock sync`.\n"
        )


def arm_main(repo: str) -> int:
    """Install the git hooks from the committed files; 0 once armed."""
    repo_root = Path(repo).resolve()
    if not is_git_repo(repo_root):
        error(NOT_A_GIT_REPO.format(root=repo_root))
        return 1
    hooks_dir = get_hooks_dir(repo_root)
    try:
        if _git(repo_root, "ls-files", "--", str(hooks_dir)).stdout:
            error(f"not armed: git tracks the hooks in {hooks_dir}; a person runs `chock sync`")
            return 1
        agents = agents_from_config(repo_root)
        with tempfile.TemporaryDirectory(prefix="chock-arm-") as tmp:
            _stage(repo_root, agents, Path(tmp))
            _place(repo_root, Path(tmp))
        install_policy_hooks(repo_root, hooks_dir, as_committed=True)
        _say_other_version(repo_root, agents)
    except (CatastrophicPatternError, OSError, ValueError, subprocess.SubprocessError) as exc:
        error(f"not armed: {exc}")
        return 1
    return 0
