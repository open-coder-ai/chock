"""Windows reserved worktree filenames remain subject to Stop gates."""

import json
import os
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import init_repo
from runtime_support import write_runtime
from test_write_gate_handler import _installed

from chock.gate.repo_names import repo_paths
from chock.gate.worktree_read import _worktree_io_path, worktree_text
from chock.gate.write_gate import writes_from_worktree

WINDOWS = os.name == "nt"
RESERVED_NAMES = ["CON", "PRN", "AUX", "NUL", *[f"COM{i}" for i in range(1, 10)], *[f"LPT{i}" for i in range(1, 10)]]
RESERVED_FILES = [form for name in RESERVED_NAMES for form in (name, name.lower() + ".txt", name.title() + ".TXT")]
RESERVED_WINDOWS = pytest.mark.skipif(not WINDOWS, reason="DOS reserved filenames require the Windows filesystem")


@pytest.fixture
def reserved_file(request, tmp_path: Path):
    target = tmp_path / request.param
    extended = Path("\\\\?\\" + str(target)) if WINDOWS else target
    extended.write_bytes(b"known text\n")
    try:
        yield target, extended
    finally:
        extended.unlink()


@RESERVED_WINDOWS
@pytest.mark.parametrize("reserved_file", RESERVED_FILES, indirect=True)
def test_a_reserved_filename_is_read_as_a_regular_file(reserved_file, monkeypatch: pytest.MonkeyPatch) -> None:
    target, extended = reserved_file
    assert worktree_text(target) == ("known text\n", None)
    assert worktree_text(extended) == ("known text\n", None)
    monkeypatch.chdir(target.parent)
    assert worktree_text(target.name) == ("known text\n", None)


@RESERVED_WINDOWS
@pytest.mark.parametrize("name", RESERVED_FILES)
def test_a_missing_reserved_filename_is_gone(tmp_path: Path, name: str) -> None:
    assert worktree_text(tmp_path / name) == ("", None)


@RESERVED_WINDOWS
@pytest.mark.parametrize(
    ("target", "expected"),
    [(r"\\server\share\NUL", r"\\?\UNC\server\share\NUL"), (r"\\?\UNC\server\share\NUL", r"\\?\UNC\server\share\NUL")],
)
def test_extended_unc_paths_do_not_use_the_dos_namespace(target: str, expected: str) -> None:
    assert _worktree_io_path(target) == expected


def test_an_ordinary_worktree_file_and_a_missing_file_read_as_before(tmp_path: Path) -> None:
    target = tmp_path / "ordinary.txt"
    target.write_bytes(b"ordinary text\n")
    assert worktree_text(target) == ("ordinary text\n", None)
    target.unlink()
    assert worktree_text(target) == ("", None)


@pytest.mark.skipif(os.name == "nt", reason="FIFOs are a POSIX file kind")
def test_a_worktree_fifo_keeps_its_refusal_reason(tmp_path: Path) -> None:
    target = tmp_path / "pipe"
    os.mkfifo(target)
    assert worktree_text(target) == (None, f"{target} is neither a file nor a link")


@pytest.mark.parametrize("reserved_file", ["ordinary.txt", pytest.param("NUL", marks=RESERVED_WINDOWS)], indirect=True)
@pytest.mark.parametrize("text", ["clean text\n", "FORBIDDEN\n"])
def test_a_stop_judges_an_untracked_worktree_file(reserved_file, text: str) -> None:
    target, extended = reserved_file
    root = target.parent
    init_repo(root)
    gate = _installed(root)
    spec = json.loads(gate.read_text(encoding="utf-8"))
    spec["params"]["content_pattern"] = "FORBIDDEN"
    gate.write_text(json.dumps(spec), encoding="utf-8")
    runtime = write_runtime(root / "runtime" / "claude_code.py", "claude_code")
    extended.write_text(text, encoding="utf-8")
    status = subprocess.run(["git", "status", "--porcelain"], cwd=root, check=True, capture_output=True, text=True)
    assert f"?? {target.name}" in status.stdout
    done = subprocess.run(
        [sys.executable, str(runtime), "--gate", str(gate)],
        cwd=root,
        input=json.dumps({"hook_event_name": "Stop", "cwd": str(root), "session_id": "reserved-file"}),
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    assert done.returncode == 0, done.stderr
    body = json.loads(done.stdout or "{}")
    assert (body.get("decision") == "block") == (text == "FORBIDDEN\n"), (done.stdout, done.stderr)
    assert "could not check this write" not in done.stdout + done.stderr


@RESERVED_WINDOWS
def test_absolute_reserved_paths_keep_the_repository(tmp_path: Path) -> None:
    target = tmp_path / "NUL"
    assert _worktree_io_path(target) == "\\\\?\\" + str(target)


@RESERVED_WINDOWS
@pytest.mark.parametrize("device", [r"\\.\NUL", r"\\?\GLOBALROOT\Device\Null"])
def test_device_paths_are_refused(device: str) -> None:
    text, why = worktree_text(device)
    assert text is None
    assert why


@RESERVED_WINDOWS
@pytest.mark.parametrize("reserved_file", ["NUL"], indirect=True)
def test_stop_collection_keeps_reserved_content_and_names(reserved_file) -> None:
    target, _extended = reserved_file
    init_repo(target.parent)
    why = []
    assert writes_from_worktree(target.parent, why=why) == {"NUL": "known text\n"}, why
    assert repo_paths("NUL", target.parent) == ("NUL",)


def test_an_opened_device_is_refused(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    target = tmp_path / "ordinary.txt"
    target.write_bytes(b"")
    with monkeypatch.context() as patch:
        patch.setattr(os, "fstat", lambda _fd: SimpleNamespace(st_mode=0o020000))
        result = worktree_text(target)
    assert result == (None, f"{target} is neither a file nor a link")
