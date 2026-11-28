"""A loading skill's inline shell (Claude Code's PreSkillShellCommand) is judged as any shell command."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from runtime_support import write_runtime

from chock import vendors
from chock.compile.emitters import in_agent
from chock.hooks.in_agent_merged import MERGED
from chock.plugin import hook_dir

ROOT = Path(__file__).resolve().parent.parent
GUARD = ROOT / ".agents" / "policies" / "block-no-verify" / "implementations" / "block-no-verify.py"
ASK = 'echo "confirm first"; exit 3'

#: Docs-shaped, not live-captured: built from the fields Claude Code's hooks reference lists for the event.
SKILL_PAYLOAD = {
    "hook_event_name": "PreSkillShellCommand",
    "session_id": "s",
    "cwd": ".",
    "tool_name": "Bash",
    "tool_use_id": "t",
    "command_name": "witness",
    "command_source": "project",
    "invoked_by": "model",
}


def _payload(command: str, event: str = "PreSkillShellCommand") -> dict:
    return {**SKILL_PAYLOAD, "hook_event_name": event, "tool_input": {"command": command}}


def _run(guard: Path, payload: dict, tmp_path: Path) -> subprocess.CompletedProcess[str]:
    runtime = tmp_path / "claude_code.py"
    write_runtime(runtime, "claude_code")
    return subprocess.run(  # noqa: S603 -- the bundled runtime under test
        [sys.executable, str(runtime), "--guard", str(guard)],
        input=json.dumps(payload),
        capture_output=True,
        text=True,
        cwd=tmp_path,
        env=os.environ.copy(),
        check=False,
    )


def test_block_no_verify_refuses_no_verify_at_skill_shell(tmp_path) -> None:
    done = _run(GUARD, _payload("git commit --allow-empty --no-verify -m x"), tmp_path)

    assert done.returncode == 0, done.stderr
    assert json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_the_same_command_is_refused_at_pre_tool(tmp_path) -> None:
    done = _run(GUARD, _payload("git commit --no-verify -m x", "PreToolUse"), tmp_path)

    assert json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_a_harmless_command_passes_at_skill_shell(tmp_path) -> None:
    done = _run(GUARD, _payload("git status"), tmp_path)

    assert done.returncode == 0
    assert done.stdout.strip() == ""


def test_an_ask_guard_refuses_at_skill_shell(tmp_path) -> None:
    guard = tmp_path / "ask.sh"
    guard.write_text(f"#!/usr/bin/env bash\n{ASK}\n", encoding="utf-8", newline="\n")
    guard.chmod(0o755)

    done = _run(guard, _payload("ls"), tmp_path)

    assert json.loads(done.stdout)["hookSpecificOutput"]["permissionDecision"] == "deny"


def test_only_claude_code_maps_the_event() -> None:
    assert vendors.skill_shell_event("claude_code") == "PreSkillShellCommand"
    assert [v for v in vendors.in_agent_vendors() if vendors.skill_shell_event(v)] == ["claude_code"]


def test_the_shell_guard_fragment_is_emitted_for_the_event(tmp_path) -> None:
    policy = ROOT / ".agents" / "policies" / "block-no-verify"
    out = tmp_path / ".chock" / "compiled" / "block-no-verify" / "pre-tool-use"

    out.mkdir(parents=True)
    written = in_agent._guard_fragments(policy, "block-no-verify.py", out)

    fragment = json.loads((out / in_agent.SKILL_SHELL_FRAGMENT).read_text(encoding="utf-8"))
    assert out / in_agent.SKILL_SHELL_FRAGMENT in written
    assert fragment["matcher"] == vendors.shell_matcher("claude_code")
    shell = json.loads((out / "pretooluse.json").read_text(encoding="utf-8"))
    assert fragment == shell


def test_the_installer_wires_the_event_from_that_fragment() -> None:
    wired = {w.event: w for w in MERGED["claude_code"].wirings}

    assert wired["PreSkillShellCommand"].fragment_glob == f"*/pre-tool-use/{in_agent.SKILL_SHELL_FRAGMENT}"
    assert wired["PreSkillShellCommand"].multi


def test_a_plugin_guard_is_wired_at_both_events() -> None:
    hooks = hook_dir.guard_doc("claude_code", "run-guard")["hooks"]

    assert set(hooks) == {"PreToolUse", "PreSkillShellCommand"}
    assert hooks["PreSkillShellCommand"][0]["matcher"] == "Bash|PowerShell"


@pytest.mark.parametrize("agent", ["codex_cli", "gemini_cli", "cursor"])
def test_a_vendor_without_the_event_gets_no_extra_wiring(agent) -> None:
    doc = hook_dir.guard_doc(agent, "run-guard")

    assert "PreSkillShellCommand" not in json.dumps(doc)
