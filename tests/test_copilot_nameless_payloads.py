"""Copilot's nameless camelCase payloads and its ask, through the rendered runtime."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import pytest
from decision_log_support import hook_env, settings
from prompt_submit_support import GATE, RECORDED_PROMPT, prompt_gate
from runtime_support import write_runtime
from tool_call_support import make_repo

from chock.hooks.runtime_vendor import vendor_runtime

VENDOR = "vscode_copilot"
BASE = {"sessionId": "s1", "timestamp": 1798131600000}
#: Shapes from GitHub's hooks reference, as agentseam reads them; documentation shapes, not captures.
LIFECYCLE = {
    "userPromptSubmitted": {"prompt": RECORDED_PROMPT},
    "sessionStart": {"source": "new"},
    "sessionEnd": {"reason": "complete"},
}
SUBAGENT = {
    "SubagentStart": {"agentName": "explorer"},
    "subagentStop": {"agentName": "explorer", "stopReason": "end_turn"},
}


def _run(repo: Path, argv: list[str], extra: dict[str, Any]) -> subprocess.CompletedProcess[str]:
    vendor_runtime(repo, VENDOR)
    runtime = repo / ".chock" / "bin" / f"{VENDOR}.py"
    payload = {**BASE, "cwd": str(repo), **extra}
    env = hook_env(repo.parent / "home")
    return subprocess.run(
        [sys.executable, str(runtime), *argv],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=repo,
        env=env,
        check=False,
    )


def test_a_nameless_prompt_reaches_the_prompt_gate(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, prompt_gate())
    done = _run(repo, ["--prompt-submit", GATE], LIFECYCLE["userPromptSubmitted"])
    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["decision"] == "block"


def test_a_nameless_session_start_writes_the_heartbeat_and_answers_nothing(tmp_path: Path) -> None:
    repo = make_repo(tmp_path, prompt_gate())
    settings(repo, level="info")
    done = _run(repo, [], LIFECYCLE["sessionStart"])
    assert (done.returncode, done.stdout) == (0, ""), done.stderr
    log = repo / ".chock" / "log" / "gate-events.jsonl"
    assert [json.loads(line)["event"] for line in log.read_text("utf-8").splitlines()] == ["session_start"]


@pytest.mark.parametrize("name", ["sessionEnd", *SUBAGENT])
def test_the_other_nameless_events_are_silent(tmp_path: Path, name: str) -> None:
    repo = make_repo(tmp_path, prompt_gate())
    done = _run(repo, [], {**LIFECYCLE, **SUBAGENT}[name])
    assert (done.returncode, done.stdout) == (0, ""), done.stderr


def test_an_ask_is_answered_at_the_top_level_and_nested(tmp_path: Path) -> None:
    runtime = write_runtime(tmp_path / f"{VENDOR}.py", VENDOR)
    guard = tmp_path / "ask.sh"
    guard.write_text('#!/usr/bin/env bash\necho "confirm first"; exit 3\n', encoding="utf-8", newline="\n")
    guard.chmod(0o755)
    payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "tool_input": {"command": "ls"}}
    done = subprocess.run(
        [sys.executable, str(runtime), "--guard", str(guard)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=hook_env(tmp_path / "home"),
        check=False,
    )
    body = json.loads(done.stdout)
    assert body["permissionDecision"] == "ask"
    assert body["permissionDecisionReason"] == body["hookSpecificOutput"]["permissionDecisionReason"]
