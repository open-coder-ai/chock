"""A repository with a base commit and a staged change, judged by the baseline test_integrity gate."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from conftest import baseline_policy, build_test_gate_json, init_repo

from chock.gate.runner import judge, run

ASK_PARAM = "ask_on_changed_expected"


def put(repo: Path, files: dict[str, str | None]) -> None:
    for rel, text in files.items():
        path = repo / rel
        if text is None:
            path.unlink()
            continue
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True)


def committed(tmp_path: Path, files: dict[str, str | None]) -> Path:
    repo = tmp_path / "repo"
    repo.mkdir()
    init_repo(repo)
    put(repo, files)
    git(repo, "add", "-A")
    git(repo, "commit", "-qm", "base", "--allow-empty")
    return repo


def gate(tmp_path: Path, **params: object) -> Path:
    built = build_test_gate_json(tmp_path, baseline_policy("test-integrity"))
    spec = json.loads(built.read_text(encoding="utf-8"))
    spec["params"].update(params)
    built.write_text(json.dumps(spec), encoding="utf-8")
    return built


def _staged(tmp_path: Path, before: dict, after: dict) -> Path:
    repo = committed(tmp_path, before)
    put(repo, after)
    git(repo, "add", "-A")
    return repo


def judge_change(tmp_path: Path, before: dict, after: dict, **params: object) -> int:
    """The gate's exit at commit for `after` staged over `before`: 0 allow, 1 block or ask."""
    repo = _staged(tmp_path, before, after)
    return run(gate(tmp_path, **params), "pre-commit", None, repo)


def verdict_of(tmp_path: Path, before: dict, after: dict, **params: object) -> str:
    """`allow`, `ask` or `block` at commit."""
    repo = _staged(tmp_path, before, after)
    return judge(gate(tmp_path, **params), "pre-commit", None, repo)[1]
