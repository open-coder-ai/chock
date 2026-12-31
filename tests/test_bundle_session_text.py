"""The session-start text of a merged plugin leaves in each client's documented field, and only there."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from bundle_fixtures import BUNDLE_ID, GUARD_ID
from guardrails_support import MERGED_CLIENTS, any_refused, build, outcomes, set_toggles, shell

from chock.guardrails import session_text

#: client -> (adapter, path to the agent's text, the person's field or None, a session-start payload's own keys)
CLIENT_FIELDS = {
    "claude": ("claude_code", ("hookSpecificOutput", "additionalContext"), "systemMessage", {}),
    "codex": (
        "codex_cli",
        ("hookSpecificOutput", "additionalContext"),
        "systemMessage",
        {"transcript_path": "t", "model": "m", "permission_mode": "default"},
    ),
    "cursor": ("cursor", ("additional_context",), None, {"hook_event_name": "sessionStart", "conversation_id": "s1"}),
    "copilot": ("vscode_copilot", ("additionalContext",), None, {}),
    "devin": ("devin", ("hookSpecificOutput", "additionalContext"), None, {"prompt_id": "p"}),
}
#: The Claude-format plugin is also installed by Copilot, which reads the text at the top level only.
ALSO_FIELDS = {"claude": "additionalContext"}
COMMAND_KEYS = ("command", "commandWindows", "windows", "bash", "powershell")


@pytest.fixture
def home(tmp_path: Path) -> Path:
    path = tmp_path / "home"
    path.mkdir()
    return path


def _payload(client: str, repo: Path) -> dict[str, Any]:
    base = {"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(repo), "source": "startup"}
    return {**base, **CLIENT_FIELDS[client][3]}


def _start(client: str, tmp_path: Path, home: Path, recommended: tuple[str, ...] = (GUARD_ID,), *, on: bool = False):
    plugin, repo, commands = build(tmp_path, client, recommended)
    if on:
        set_toggles(repo, {BUNDLE_ID: {GUARD_ID: "on"}})
    command = [c for c in commands if "--session-start" in c]
    (proc,) = outcomes(command, plugin, repo, _payload(client, repo), home)
    return plugin, repo, command, proc


def _at(body: dict[str, Any], path: tuple[str, ...]) -> Any:
    for key in path:
        body = body[key]
    return body


@pytest.mark.parametrize("client", CLIENT_FIELDS)
def test_the_agent_gets_the_text_in_the_documented_field(tmp_path: Path, home: Path, client: str) -> None:
    _adapter, path, person, _extra = CLIENT_FIELDS[client]
    _plugin, _repo, _command, proc = _start(client, tmp_path, home)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)
    body = json.loads(proc.stdout)
    text = _at(body, path)
    assert "0 of 2 guardrails on" in text
    assert "Recommended set (1)" in text
    also = ALSO_FIELDS.get(client)
    assert set(body) == {path[0], *filter(None, (person, also))}, "no field that no reader of this plugin documents"
    if also:
        assert body[also] == text
    if path[0] == "hookSpecificOutput":
        assert body[path[0]]["hookEventName"] == "SessionStart"


@pytest.mark.parametrize("client", ["claude", "codex"])
def test_the_person_gets_one_sentence_that_the_agents_text_does_not_repeat(
    tmp_path: Path, home: Path, client: str
) -> None:
    _plugin, _repo, _command, proc = _start(client, tmp_path, home, on=True)
    body = json.loads(proc.stdout)
    said = body["systemMessage"]
    assert said == "Chock has 1 of 2 guardrails on; the agent can list them and offer the recommended set."
    assert said not in body["hookSpecificOutput"]["additionalContext"]


def test_a_bundle_with_no_recommended_set_offers_none(tmp_path: Path, home: Path) -> None:
    _plugin, _repo, _command, proc = _start("claude", tmp_path, home, recommended=())
    assert json.loads(proc.stdout)["systemMessage"] == "Chock has 0 of 2 guardrails on; the agent can list them."


@pytest.mark.parametrize("client", CLIENT_FIELDS)
def test_text_that_cannot_be_built_says_nothing_and_blocks_nothing(tmp_path: Path, home: Path, client: str) -> None:
    plugin, repo, command, _proc = _start(client, tmp_path, home)
    (module,) = plugin.rglob("chock_bundle_start.py")
    module.write_text("raise RuntimeError('broken')\n", encoding="utf-8")
    (proc,) = outcomes(command, plugin, repo, _payload(client, repo), home)
    assert (proc.returncode, proc.stdout) == (0, ""), proc.stderr


def test_a_damaged_field_file_says_nothing_and_blocks_nothing(tmp_path: Path, home: Path) -> None:
    plugin, repo, command, _proc = _start("claude", tmp_path, home)
    (fields,) = plugin.rglob("chock_bundle_start.json")
    fields.write_text("{", encoding="utf-8")
    (proc,) = outcomes(command, plugin, repo, _payload("claude", repo), home)
    assert (proc.returncode, proc.stdout) == (0, ""), proc.stderr


def test_a_broken_module_leaves_the_guards_working(tmp_path: Path, home: Path) -> None:
    plugin, repo, commands = build(tmp_path, "claude")
    set_toggles(repo, {BUNDLE_ID: {GUARD_ID: "on"}})
    (module,) = plugin.rglob("chock_bundle_start.py")
    module.write_text("raise RuntimeError('broken')\n", encoding="utf-8")
    assert any_refused(commands, plugin, repo, shell("claude", repo, "rm -rf /"), home)
    assert not any_refused(commands, plugin, repo, shell("claude", repo, "ls"), home)


def test_a_nameless_copilot_session_start_still_gets_the_text(tmp_path: Path, home: Path) -> None:
    plugin, repo, commands = build(tmp_path, "copilot")
    command = [c for c in commands if "--session-start" in c]
    payload = {"sessionId": "s1", "timestamp": 1798131600000, "cwd": str(repo), "source": "new"}
    (proc,) = outcomes(command, plugin, repo, payload, home)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)
    assert "0 of 2 guardrails on" in json.loads(proc.stdout)["additionalContext"]


@pytest.mark.parametrize(
    "payload",
    [
        {"hook_event_name": "SessionStart", "session_id": "s1", "timestamp": "2026-12-30T20:05:04Z", "source": "new"},
        {"hook_event_name": "SessionStart", "session_id": "s1", "transcript_path": "t", "source": "startup"},
    ],
    ids=["copilot", "claude_code"],
)
def test_the_claude_format_plugin_answers_each_of_its_readers(
    tmp_path: Path, home: Path, payload: dict[str, str]
) -> None:
    plugin, repo, commands = build(tmp_path, "claude")
    command = [c for c in commands if "--session-start" in c]
    (proc,) = outcomes(command, plugin, repo, {**payload, "cwd": str(repo)}, home)
    assert proc.returncode == 0, (proc.stdout, proc.stderr)
    body = json.loads(proc.stdout)
    nested = body["hookSpecificOutput"]
    assert "0 of 2 guardrails on" in body["additionalContext"]
    assert nested == {"hookEventName": "SessionStart", "additionalContext": body["additionalContext"]}
    assert body["systemMessage"] not in body["additionalContext"]


def _command_lines(node: Any) -> list[tuple[str, str]]:
    """(key, value) for every key a client may run a hook by, at any depth."""
    if isinstance(node, dict):
        own = [(k, v) for k, v in node.items() if k in COMMAND_KEYS and isinstance(v, str)]
        return own + [found for v in node.values() for found in _command_lines(v)]
    return [found for v in node for found in _command_lines(v)] if isinstance(node, list) else []


@pytest.mark.parametrize("client", MERGED_CLIENTS)
def test_every_command_key_of_every_hook_goes_through_the_wrapper(tmp_path: Path, client: str) -> None:
    """A client that picks another key (Codex on Windows: `commandWindows`) must not skip the toggle wrapper."""
    plugin, _repo, _commands = build(tmp_path, client)
    documents = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(plugin.rglob("*.json"))]
    lines = [found for doc in documents for found in _command_lines(doc)]
    judged = [(key, line) for key, line in lines if "--stop-check" not in line]  # `chock stop` is never toggled
    assert judged, "no hook command found"
    assert [(key, line) for key, line in judged if "chock_bundle.py" not in line] == []


@pytest.mark.parametrize("client", CLIENT_FIELDS)
def test_every_field_names_its_documentation_and_claims_no_live_witness(client: str) -> None:
    fields = session_text.fields(CLIENT_FIELDS[client][0])
    assert fields is not None
    assert fields["url"].startswith("https://")
    assert fields["witnessed"] is False


def test_a_client_outside_the_file_keeps_its_adapters_answer() -> None:
    assert session_text.fields("goose") is None
