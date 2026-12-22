"""`.chock/state/` and `.chock/log/` ignore themselves, so a repo with only a plugin stays clean."""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_stop_install import POLICY_ID, SECRET, _repo

from chock.gate import session_log, stop_reentry
from chock.gate.runner import journal
from chock.hooks.in_agent_install import install_hooks


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, check=True).stdout


def _new_repo(path: Path) -> Path:
    path.mkdir()
    _git(path, "init", "-q")
    return path


def _plugin(tmp_path: Path) -> Path:
    """The runtime and a stop gate outside any user repository, as a plugin ships them."""
    source = _repo(tmp_path)
    install_hooks(source, "claude_code")
    scripts = tmp_path / "plugin" / "scripts"
    shutil.copytree(source / ".chock" / "bin", scripts)
    shutil.copy(source / ".chock" / "compiled" / POLICY_ID / "stop" / "gate.json", scripts / "gate.json")
    return scripts


@pytest.mark.parametrize(
    ("extra", "answer", "folder"),
    [({}, '"block"', "state"), ({"stop_hook_active": True, "loop_count": 4}, "still on disk", "log")],
    ids=["refused-stop-ledger", "past-the-cap-gate-log"],
)
def test_a_stop_with_findings_leaves_git_status_clean(tmp_path: Path, extra: dict, answer: str, folder: str) -> None:
    scripts = _plugin(tmp_path)
    user = _new_repo(tmp_path / "user")
    (user / "leak.py").write_text(f'aws = "{SECRET}"\n', encoding="utf-8")
    _git(user, "add", "leak.py")
    before = _git(user, "status", "--porcelain", "--untracked-files=all")
    payload = {"hook_event_name": "Stop", "session_id": "s1", "cwd": str(user), **extra}
    done = subprocess.run(
        [sys.executable, str(scripts / "claude_code.py"), "--gate", str(scripts / "gate.json")],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=user,
        check=False,
    )
    assert answer in done.stdout, done
    assert (user / ".chock" / folder).is_dir()
    assert _git(user, "status", "--porcelain", "--untracked-files=all") == before


def _session_write(root: Path) -> Path:
    session_log.session_record(root, SimpleNamespace(raw={}, session_id="s1", tool="Read"), "pre")
    return root / ".chock" / "state"


def _stop_write(root: Path) -> Path:
    stop_reentry._stop_append(stop_reentry.stop_ledger_path(root, "s1"), [], {"phase": "stop"})
    return root / ".chock" / "state"


def _log_write(root: Path) -> Path:
    journal.log_append(root / ".chock" / "log" / "gate-events.jsonl", {"policy_id": "p"})
    return root / ".chock" / "log"


def _claim_write(root: Path) -> Path:
    journal.log_claim(root / ".chock" / "log" / "gate-events.jsonl", {"session_id": "s1"}, "call-1")
    return root / ".chock" / "log"


WRITERS = [_session_write, _stop_write, _log_write, _claim_write]


@pytest.mark.parametrize("write", WRITERS)
def test_a_new_folder_ignores_itself_and_leaves_the_repo_rules_alone(tmp_path: Path, write) -> None:
    repo = _new_repo(tmp_path / "repo")
    folder = write(repo)
    assert (folder / ".gitignore").read_bytes() == b"*\n"
    assert _git(repo, "status", "--porcelain", "--untracked-files=all") == ""
    assert not (repo / ".gitignore").exists()
    exclude = repo / ".git" / "info" / "exclude"
    assert not exclude.exists() or ".chock" not in exclude.read_text(encoding="utf-8")


@pytest.mark.parametrize("write", WRITERS)
def test_a_folder_made_by_an_older_version_gets_the_file_at_the_next_write(tmp_path: Path, write) -> None:
    for name in ("state", "log"):
        (tmp_path / ".chock" / name).mkdir(parents=True)
    folder = write(tmp_path)
    assert (folder / ".gitignore").read_bytes() == b"*\n"


@pytest.mark.parametrize("write", WRITERS)
def test_an_existing_gitignore_is_left_alone(tmp_path: Path, write) -> None:
    for name in ("state", "log"):
        (tmp_path / ".chock" / name).mkdir(parents=True)
        (tmp_path / ".chock" / name / ".gitignore").write_bytes(b"mine\n")
    folder = write(tmp_path)
    assert (folder / ".gitignore").read_bytes() == b"mine\n"


@pytest.mark.parametrize("write", WRITERS)
@pytest.mark.parametrize("target_exists", [True, False], ids=["to-a-file", "dangling"])
def test_a_symlink_at_the_gitignore_path_is_not_followed(tmp_path: Path, write, target_exists: bool) -> None:
    target = tmp_path / "elsewhere"
    if target_exists:
        target.write_bytes(b"keep\n")
    for name in ("state", "log"):
        (tmp_path / ".chock" / name).mkdir(parents=True)
        (tmp_path / ".chock" / name / ".gitignore").symlink_to(target)
    write(tmp_path)
    assert target.read_bytes() == b"keep\n" if target_exists else not target.exists()


@pytest.mark.parametrize("write", WRITERS)
@pytest.mark.parametrize("linked", [".chock", "folder"])
def test_a_symlinked_folder_gets_no_file(tmp_path: Path, write, linked: str) -> None:
    repo, outside = tmp_path / "repo", tmp_path / "outside"
    repo.mkdir()
    for name in ("state", "log"):
        (outside / name).mkdir(parents=True)
    if linked == ".chock":
        (repo / ".chock").symlink_to(outside, target_is_directory=True)
    else:
        (repo / ".chock").mkdir()
        for name in ("state", "log"):
            (repo / ".chock" / name).symlink_to(outside / name, target_is_directory=True)
    with contextlib.suppress(OSError):  # the gate-log writer refuses the folder itself and says so to its caller
        write(repo)
    assert not list(outside.rglob(".gitignore"))


@pytest.mark.parametrize("folder", ["logs/gate-events.jsonl", "log/gate-events.jsonl", ".chock/gate-events.jsonl"])
def test_a_log_outside_the_runtime_folders_gets_no_file(tmp_path: Path, folder: str) -> None:
    journal.log_append(tmp_path / folder, {"policy_id": "p"})
    assert not list(tmp_path.rglob(".gitignore"))


@pytest.mark.skipif(
    not hasattr(os, "geteuid") or os.geteuid() == 0, reason="needs a POSIX user a read-only folder binds"
)
@pytest.mark.parametrize("write", WRITERS)
def test_a_read_only_folder_never_raises(tmp_path: Path, write) -> None:
    folders = [tmp_path / ".chock" / name for name in ("state", "log")]
    for folder in folders:
        folder.mkdir(parents=True)
        folder.chmod(0o500)
    try:
        write(tmp_path)
    except OSError:  # only the gate-log append raises, as it did before
        assert write is _log_write
    finally:
        for folder in folders:
            folder.chmod(0o700)
    assert not list(tmp_path.rglob(".gitignore"))


@pytest.mark.parametrize("write", WRITERS)
def test_a_failure_to_write_the_file_does_not_stop_the_write(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, write
) -> None:
    real = os.open

    def refuse(path, *args, **kwargs):
        if str(path).endswith(".gitignore"):
            raise PermissionError(13, "read-only", str(path))
        return real(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", refuse)
    folder = write(tmp_path)
    assert list(folder.iterdir())
    assert not (folder / ".gitignore").exists()
