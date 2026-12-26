"""`sync --committed` arms a clone and changes nothing tracked, whichever chock wrote the committed files."""

from __future__ import annotations

import importlib.util
import io
import json
import shutil
import subprocess
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import init_repo

from chock import cli
from chock.gate.runner.headread import _head_forget
from chock.gate.sessionstart import _armed
from chock.scaffold import arm

FRAMEWORK_ROOT = Path(__file__).resolve().parents[1]
POLICY = "protect-main-branch"
AGENT, PERSON = {"CLAUDECODE": "1"}, {}
OTHER_VERSION_LINE = "a person runs `chock sync`"


def _git(root: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    identity = ["-c", "user.name=t", "-c", "user.email=t@example.invalid"]
    return subprocess.run(["git", "-C", str(root), *identity, *args], check=check, capture_output=True, text=True)


def _commit_all(root: Path) -> None:
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "synced", "--no-verify")
    _head_forget()


def _status(root: Path) -> str:
    return _git(root, "status", "--porcelain", "--untracked-files=all").stdout


@pytest.fixture
def origin(tmp_path: Path) -> Path:
    """A repository a person synced and committed, holding one policy with git hooks."""
    (tmp_path / "origin").mkdir()
    root = init_repo(tmp_path / "origin")
    assert cli.main(["init", str(root), "--skip-hooks"]) == 0
    shutil.copytree(FRAMEWORK_ROOT / ".agents" / "policies" / POLICY, root / ".agents" / "policies" / POLICY)
    assert cli.main(["sync", "--repo", str(root)]) == 0
    _commit_all(root)
    return root


def _clone(origin: Path) -> Path:
    clone = origin.parent / "clone"
    subprocess.run(["git", "clone", "-q", str(origin), str(clone)], check=True, capture_output=True)
    _head_forget()
    return clone


def _arm(root: Path, monkeypatch: pytest.MonkeyPatch, env: dict[str, str] = AGENT) -> int:
    for name, value in env.items():
        monkeypatch.setenv(name, value)
    return cli.main(["sync", "--committed", "--repo", str(root)])


def _commit_on_main_is_blocked(root: Path) -> bool:
    (root / "change.txt").write_text("x\n", encoding="utf-8")
    _git(root, "add", "change.txt")
    done = _git(root, "commit", "-qm", "on main", check=False)
    return done.returncode != 0 and "protected branch" in (done.stdout + done.stderr).lower()


def _as_another_version(root: Path) -> None:
    """What a different chock would have committed: a compiled file, a runtime file and the lock's engine."""
    gate = root / ".chock" / "compiled" / POLICY / "git-hook" / "gate.json"
    gate.write_text(gate.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    runner = root / ".chock" / "bin" / "gate.py"
    runner.write_text(runner.read_text(encoding="utf-8") + "# another version\n", encoding="utf-8")
    lock = root / "chock.lock"
    data = json.loads(lock.read_text(encoding="utf-8"))
    data["engine"] = ">=99.0,<100"
    lock.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


@pytest.mark.parametrize("env", [AGENT, PERSON], ids=["agent", "person"])
def test_another_versions_files_are_left_as_committed(
    origin: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], env: dict
) -> None:
    _as_another_version(origin)
    _commit_all(origin)
    clone = _clone(origin)
    assert not _armed(clone)
    capsys.readouterr()

    assert _arm(clone, monkeypatch, env) == 0

    assert _status(clone) == ""
    assert _armed(clone)
    said = [line for line in capsys.readouterr().out.splitlines() if OTHER_VERSION_LINE in line]
    assert len(said) == 1 and ">=99.0,<100" in said[0]
    assert _commit_on_main_is_blocked(clone)


def test_the_same_version_says_nothing_about_a_sync(
    origin: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    clone = _clone(origin)
    capsys.readouterr()
    assert _arm(clone, monkeypatch) == 0
    assert OTHER_VERSION_LINE not in capsys.readouterr().out
    assert _status(clone) == ""


def test_an_ignored_compiled_tree_is_made(origin: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    rules = origin / ".gitignore"
    rules.write_text(rules.read_text(encoding="utf-8") + ".chock/compiled/\n", encoding="utf-8")
    _git(origin, "rm", "-r", "-q", "--cached", ".chock/compiled")
    _commit_all(origin)
    clone = _clone(origin)
    assert not (clone / ".chock" / "compiled").exists()

    assert _arm(clone, monkeypatch) == 0

    assert _status(clone) == ""
    assert _commit_on_main_is_blocked(clone)


def test_an_ignored_compiled_file_left_by_an_older_sync_is_remade(
    origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rules = origin / ".gitignore"
    rules.write_text(rules.read_text(encoding="utf-8") + ".chock/compiled/\n", encoding="utf-8")
    _git(origin, "rm", "-r", "-q", "--cached", ".chock/compiled")
    _commit_all(origin)
    gate = origin / ".chock" / "compiled" / POLICY / "git-hook" / "gate.json"
    fresh = gate.read_bytes()
    gate.write_text("{}", encoding="utf-8")

    assert _arm(origin, monkeypatch) == 0

    assert gate.read_bytes() == fresh


def test_a_clone_without_a_compiled_tree_is_armed_with_tracked_files_untouched(
    origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _git(origin, "rm", "-r", "-q", "--cached", ".chock/compiled")
    shutil.rmtree(origin / ".chock" / "compiled")
    _commit_all(origin)
    clone = _clone(origin)

    assert _arm(clone, monkeypatch) == 0

    assert _git(clone, "diff", "HEAD", "--name-only").stdout == ""
    assert _commit_on_main_is_blocked(clone)


def test_uncommitted_changes_are_untouched(origin: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clone = _clone(origin)
    runner = clone / ".chock" / "bin" / "gate.py"
    runner.write_text(runner.read_text(encoding="utf-8") + "# mine\n", encoding="utf-8")
    (clone / "notes.txt").write_text("mine\n", encoding="utf-8")
    (clone / ".gitignore").unlink()
    (clone / ".chock" / "compiled" / POLICY / "git-hook" / "gate.json").unlink()
    before = _status(clone)

    assert _arm(clone, monkeypatch, PERSON) == 0

    assert _status(clone) == before
    assert runner.read_text(encoding="utf-8").endswith("# mine\n")


def test_a_worktree_is_armed_and_left_clean(origin: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    clone = _clone(origin)
    tree = clone.parent / "tree"
    _git(clone, "worktree", "add", "-q", "-b", "side", str(tree))
    _head_forget()

    assert _arm(tree, monkeypatch) == 0

    assert _status(tree) == "" and _status(clone) == ""
    assert _armed(tree) and _armed(clone)


def test_committed_hooks_in_the_tree_are_not_rewritten(
    origin: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    (origin / ".githooks").mkdir()
    (origin / ".githooks" / "pre-commit").write_text("#!/bin/sh\necho theirs\n", encoding="utf-8")
    _commit_all(origin)
    clone = _clone(origin)
    _git(clone, "config", "core.hooksPath", ".githooks")

    assert _arm(clone, monkeypatch) == 1

    assert _status(clone) == ""
    assert "a person runs `chock sync`" in capsys.readouterr().err


GATE = f".chock/compiled/{POLICY}/git-hook/gate.json"
HOOK = f".chock/compiled/{POLICY}/git-hook/git-pre-commit.sh"
RUNNER = ".chock/bin/gate.py"


def _delete(root: Path, rel: str) -> None:
    (root / rel).unlink()


def _modify(root: Path, rel: str) -> None:
    (root / rel).write_text("{}\n", encoding="utf-8")


def _stage_change(root: Path, rel: str) -> None:
    _modify(root, rel)
    _git(root, "add", rel)


@pytest.mark.parametrize(
    ("change", "rel"),
    [(_delete, HOOK), (_modify, GATE), (_stage_change, GATE), (_delete, RUNNER)],
    ids=["deleted-hook", "modified-hook", "staged-change", "deleted-runner"],
)
def test_an_agent_is_refused_when_a_committed_gate_file_is_changed(
    origin: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], change, rel: str
) -> None:
    clone = _clone(origin)
    change(clone, rel)
    assert _arm(clone, monkeypatch) == 1
    err = capsys.readouterr().err
    assert "a person runs `chock sync` from their own shell" in err and rel in err
    assert not _armed(clone)


def test_a_person_is_not_refused_for_a_changed_gate_file(
    origin: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    clone = _clone(origin)
    _modify(clone, GATE)
    capsys.readouterr()
    assert _arm(clone, monkeypatch, PERSON) == 0
    assert OTHER_VERSION_LINE in capsys.readouterr().out


def test_a_planted_file_in_a_clone_without_a_compiled_tree_is_remade(
    origin: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fresh = (origin / GATE).read_bytes()
    _git(origin, "rm", "-r", "-q", "--cached", ".chock/compiled")
    shutil.rmtree(origin / ".chock" / "compiled")
    _commit_all(origin)
    clone = _clone(origin)
    (clone / GATE).parent.mkdir(parents=True)
    (clone / GATE).write_text("{}\n", encoding="utf-8")

    assert _arm(clone, monkeypatch) == 0

    assert (clone / GATE).read_bytes() == fresh


def test_a_git_timeout_is_said_and_not_a_traceback(
    origin: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    clone = _clone(origin)

    def slow(*_args: object, **_kwargs: object) -> None:
        raise subprocess.TimeoutExpired("git", 60)

    monkeypatch.setattr(arm, "_git", slow)
    assert _arm(clone, monkeypatch) == 1
    assert "not armed:" in capsys.readouterr().err


def _session_start(clone: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[str, list[int]]:
    """The committed SessionStart handler, its `chock sync --committed` subprocess answered in this process."""
    spec = importlib.util.spec_from_file_location("chock_arm_runtime", clone / RUNNER.replace("gate", "claude_code"))
    runtime = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(runtime)
    codes: list[int] = []

    def run(argv: list[str], **kwargs: object) -> subprocess.CompletedProcess:
        if "chock" not in argv:
            return subprocess.run(argv, **{"check": False, **kwargs})
        codes.append(cli.main(argv[argv.index("chock") + 1 :]))
        return subprocess.CompletedProcess(argv, codes[-1], "", "")

    stub = SimpleNamespace(run=run, TimeoutExpired=subprocess.TimeoutExpired)
    monkeypatch.setattr(runtime, "_chock_subprocess", stub)
    monkeypatch.setattr(runtime, "_chock_importable", lambda: True)
    monkeypatch.setenv("CLAUDE_PROJECT_DIR", str(clone))
    monkeypatch.setenv("CLAUDECODE", "1")
    payload = {"hook_event_name": "SessionStart", "session_id": "s", "transcript_path": "/t"}
    out = io.StringIO()
    assert runtime.main(stdin=io.StringIO(json.dumps(payload)), stdout=out, exit=False) == 0
    return out.getvalue(), codes


@pytest.mark.parametrize("changed", [False, True], ids=["clean", "changed-gate"])
def test_the_session_start_hook_claims_armed_only_when_it_is(
    origin: Path, monkeypatch: pytest.MonkeyPatch, changed: bool
) -> None:
    clone = _clone(origin)
    if changed:
        _modify(clone, GATE)

    said, codes = _session_start(clone, monkeypatch)

    assert codes == [int(changed)]
    assert ("NOT installed" in said) is changed
    assert ("armed them now" in said) is not changed
    assert _armed(clone) is not changed
