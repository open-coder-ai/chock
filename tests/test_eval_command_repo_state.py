"""A command eval case can declare the repo state the guard reads."""

from __future__ import annotations

from pathlib import Path

from test_eval_replay import POLICY_ID, _policy, _run

_ASK_IF_DIRTY = (
    "import subprocess, sys\n"
    "out = subprocess.run(['git', 'status', '--porcelain'], capture_output=True, text=True).stdout\n"
    "if out.strip():\n"
    "    print(out.strip(), file=sys.stderr)\n"
    "    raise SystemExit(3)\n"
)
_ASK_IF_STATUS = (
    "import subprocess, sys\n"
    "out = subprocess.run(['git', 'status', '--porcelain'], capture_output=True, text=True).stdout\n"
    "print(out, file=sys.stderr)\n"
    "raise SystemExit(3 if sys.argv[1] in out else 0)\n"
)


def _dirty_guard_policy(tmp_path: Path, script: str = _ASK_IF_DIRTY) -> None:
    _policy(tmp_path, files={f"{POLICY_ID}.py": script})


def test_a_command_case_with_repo_files_runs_the_guard_in_a_dirty_repo(tmp_path: Path) -> None:
    _dirty_guard_policy(tmp_path)
    assert _run(tmp_path, {"command": "x", "repo_files": {"x": "y"}, "expect": "ask"})[0] == "pass"


def test_a_command_case_with_no_state_fields_still_runs_in_an_empty_repo(tmp_path: Path) -> None:
    _dirty_guard_policy(tmp_path)
    assert _run(tmp_path, {"command": "x", "expect": "allow"})[0] == "pass"


def test_a_head_file_modified_through_repo_files_is_seen_as_modified(tmp_path: Path) -> None:
    _dirty_guard_policy(tmp_path, _ASK_IF_STATUS)
    execute = {"command": " M", "head_files": {"a.txt": "one\n"}, "repo_files": {"a.txt": "two\n"}, "expect": "ask"}
    assert _run(tmp_path, execute)[0] == "pass"
    clean = {"command": " M", "head_files": {"a.txt": "one\n"}, "expect": "allow"}
    assert _run(tmp_path, clean)[0] == "pass"


def test_a_staged_files_entry_is_seen_as_staged(tmp_path: Path) -> None:
    _dirty_guard_policy(tmp_path, _ASK_IF_STATUS)
    assert _run(tmp_path, {"command": "A ", "files": {"s.txt": "x\n"}, "expect": "ask"})[0] == "pass"


def test_a_branch_field_checks_out_that_branch(tmp_path: Path) -> None:
    script = (
        "import subprocess, sys\n"
        "b = subprocess.run(['git', 'branch', '--show-current'], capture_output=True, text=True).stdout.strip()\n"
        "print(b, file=sys.stderr)\n"
        "raise SystemExit(3 if b == 'feature' else 0)\n"
    )
    _dirty_guard_policy(tmp_path, script)
    assert _run(tmp_path, {"command": "x", "branch": "feature", "expect": "ask"})[0] == "pass"
