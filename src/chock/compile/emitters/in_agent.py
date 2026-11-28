"""The one in-agent emitter: hook fragments for every wired vendor, wire facts from vendor config."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

from chock import vendors
from chock.compile.emitters import GUARD_SUFFIXES, policy_rel_path
from chock.compile.emitters import in_agent_tool_call as tool_call
from chock.compile.emitters.advisory import repo_root_from_output
from chock.compile.emitters.in_agent_hooks import adapter_rel as _adapter_rel
from chock.compile.emitters.in_agent_hooks import (
    copilot_entry,
    cursor_entry,
    generic_hooks_file,
    generic_pre_tool_config,
    generic_stop_config,
    hook_entry,
)
from chock.emit import write_generated_json
from chock.gate.build import build_gate_json, vendor_runner
from chock.gate.runner import WRITE_PATH_KINDS
from chock.hooks.launch import hook_command
from chock.yamlio import safe_load

GUARD_SCRIPTS = {
    "block-destructive-commands": "block-destructive.sh",
    "block-no-verify": "block-no-verify.sh",
}


def _gate_script(policy_dir: Path) -> str | None:
    """The file name of the script gate's program, which reads JSON on stdin and is never a command guard."""
    try:
        doc = safe_load((policy_dir / "manifest.yaml").read_text(encoding="utf-8"))
        gate = doc["hook"]["gate"]
        return Path(str(gate["params"]["script"])).name if gate["kind"] == "script" else None
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _guard_script(policy_dir: Path, policy_id: str) -> str | None:
    """The policy's guard script name, by convention first, legacy map second."""
    impl = policy_dir / "implementations"
    gate_script = _gate_script(policy_dir)
    for suffix in GUARD_SUFFIXES:
        name = f"{policy_id}{suffix}"
        if name != gate_script and (impl / name).exists():
            return name
    legacy = GUARD_SCRIPTS.get(policy_id)
    if legacy and (impl / legacy).exists():
        return legacy
    return None


#: claude_code's own recorded shell vocabulary, used for its claude-plugin hooks file.
MATCHER = vendors.shell_matcher("claude_code")
assert MATCHER is not None  # noqa: S101 -- import-time upstream-data invariant, not request handling

# Witnessed overrides: chock's agent-hooks file speaks `preToolUse` with bash/powershell/
# timeoutSec entry keys (live deny, data/witnesses.json: vscode_copilot x agent-hooks);
# agentseam records `PreToolUse`, and since 0.3.5 bash/powershell but no timeoutSec. The facts
# stay here until upstream ingests the witnessed shape; tests/test_vendor_wire_facts.py
# pins the disagreement so its resolution surfaces loudly.
AGENT_HOOKS_EVENT = "preToolUse"
AGENT_HOOKS_ENVELOPE = {"version": 1}
SHELL_MATCHER = "bash|powershell|pwsh|sh|shell"
#: The file-writing tool names witnessed in VS Code Copilot Chat agent mode (2026-09-28): an edit
#: of an existing file is `Edit`, creating one is `Write`. agentseam records no write vocabulary.
COPILOT_WRITE_MATCHER = "Edit|Write"
#: A content gate's write-gate entries, by Copilot event, beside its gate.
GATE_HOOKS_FILE = "gate-hooks.json"

#: The content fragment claude_code's installer merges, named apart from the shell one so a
#: policy carrying both never has one overwrite the other.
WRITE_FRAGMENT = "pretooluse-write.json"
#: claude_code's shell guard again, for the event a loading skill's inline shell fires.
SKILL_SHELL_FRAGMENT = "skillshell.json"


def _compiled_rel(policy_id: str) -> str:
    """Where this policy's pre-tool-use artifacts land, from chock's own compiled layout."""
    return f".chock/compiled/{policy_id}/pre-tool-use"


#: Vendors wired through hand-shaped fragments that predate the derivation (claude/cursor
#: entry shapes, the witnessed agent-hooks override). Everyone else the membership
#: predicate admits renders through agentseam's own hook_config -- no per-vendor emitter.
BESPOKE_VENDORS = ("claude_code", "cursor", "vscode_copilot")

GENERIC_VENDORS = tuple(v for v in vendors.in_agent_vendors() if v not in BESPOKE_VENDORS)


GATE_FILE = "gate.json"

#: A gate reaches this surface only when the policy asked for this event by name.
TOOL_USE = "tool_use"


def tool_use_gate_spec(policy_dir: Path, repo_root: Path) -> dict[str, Any] | None:
    """The compiled gate this policy wants run at tool use, or None when it wants none.

    Three ways to want none, each the policy's own statement rather than a judgement made
    here: no declarative gate at all, tool_use not among its declared events, or a kind
    asking a question a write cannot answer. The runner refuses that last case anyway, so
    emitting a hook certain to refuse would be installing noise.
    """
    spec = build_gate_json(policy_dir, repo_root)
    if spec is None or TOOL_USE not in spec.get("on", []):
        return None
    return spec if spec.get("kind") in WRITE_PATH_KINDS else None


def _tool_use_gate(policy_dir: Path, output_dir: Path) -> dict[str, Any] | None:
    return tool_use_gate_spec(policy_dir, repo_root_from_output(output_dir))


def _guard_fragments(policy_dir: Path, script: str, output_dir: Path) -> list[Path]:
    """The shell-command fragments, one per wired vendor. Behaviour unchanged."""
    guard = f"{policy_rel_path(policy_dir)}/implementations/{script}"
    written: list[Path] = []
    for vendor, name, build in (
        ("claude_code", "pretooluse.json", lambda cmd: hook_entry(cmd, matcher=MATCHER)),
        (
            "cursor",
            "cursor-hooks.json",
            lambda cmd: {vendors.shell_gate_event("cursor"): [cursor_entry(cmd, fail_closed=True)]},
        ),
    ):
        command = hook_command(_adapter_rel(vendor), "--guard", guard)
        dest = output_dir / name
        write_generated_json(dest, build(command))
        written.append(dest)
    skill_shell = output_dir / SKILL_SHELL_FRAGMENT
    command = hook_command(_adapter_rel("claude_code"), "--guard", guard)
    write_generated_json(skill_shell, hook_entry(command, matcher=MATCHER))
    written.append(skill_shell)
    for vendor in GENERIC_VENDORS:
        command = hook_command(_adapter_rel(vendor), "--guard", guard)
        dest = output_dir / f"{vendor}-hooks.json"
        write_generated_json(dest, generic_hooks_file(vendor, command))
        written.append(dest)
    return written


def _write_gate(spec: dict[str, Any], output_dir: Path) -> Path:
    """Write the gate file and vendor the runner it needs: a tool_use-only gate has no git hook to do it."""
    gate = output_dir / GATE_FILE
    write_generated_json(gate, spec)
    vendor_runner(output_dir.parents[2])
    return gate


def _gate_fragments(policy_id: str, spec: dict[str, Any], output_dir: Path) -> list[Path]:
    """The content fragments, for the vendors whose write vocabulary is actually recorded.

    Most vendors record no `tools.write`, and a pre-tool hook needs a matcher. Inventing one
    would gate a tool name nobody verified the vendor uses, so those vendors get no fragment
    and the coverage they are credited with stays exactly what it was.
    """
    written: list[Path] = [_write_gate(spec, output_dir)]

    reference = f"{_compiled_rel(policy_id)}/{GATE_FILE}"
    for vendor in sorted(vendors.in_agent_vendors()):
        matcher = vendors.write_matcher(vendor)
        if matcher is None:
            continue
        command = hook_command(_adapter_rel(vendor), "--gate", reference)
        name = WRITE_FRAGMENT if vendor == "claude_code" else f"{vendor}-write-hooks.json"
        dest = output_dir / name
        if vendors.hook_entry_flat(vendor):
            # A flat entry carries no matcher: the runtime answers every tool under the event
            # and judges only a write it recognises; an unmatched tool is allowed unremarked.
            doc: dict[str, Any] = {vendors.pre_tool_event(vendor): [cursor_entry(command, fail_closed=True)]}
        elif vendor in GENERIC_VENDORS:
            # The generic installer merges whole config documents; a bare entry was never merged,
            # so a vendor with a recorded write vocabulary (gemini_cli) got no write gate at all.
            doc = generic_pre_tool_config(vendor, command, matcher)
        else:
            doc = hook_entry(command, matcher=matcher)
        write_generated_json(dest, doc)
        written.append(dest)
    return written


#: The claude fragment the stop installer merges, named apart from the two pre-tool ones
#: because it lands under a different event key in the same settings file.
STOP_FRAGMENT = "stop.json"


def _agent_hooks_rel(policy_id: str) -> str:
    """Where this policy's agent-hooks artifacts land, from chock's own compiled layout."""
    return f".chock/compiled/{policy_id}/agent-hooks"


def _stop_rel(policy_id: str) -> str:
    """Where this policy's stop artifacts land, from chock's own compiled layout."""
    return f".chock/compiled/{policy_id}/stop"


def _stop_fragments(policy_id: str, spec: dict[str, Any], output_dir: Path) -> list[Path]:
    """One fragment per stop vendor, plus the gate they all run.

    Every vendor `stop_vendors` admits gets one. A turn-end hook carries no tool to match
    on, so nothing here depends on a write vocabulary -- the reason this surface reaches
    seven vendors where the write path reaches three.
    """
    written: list[Path] = [_write_gate(spec, output_dir)]

    for vendor in vendors.stop_vendors():
        command = hook_command(_adapter_rel(vendor), "--gate", f"{_stop_rel(policy_id)}/{GATE_FILE}")
        if vendor == "claude_code":
            dest, doc = output_dir / STOP_FRAGMENT, hook_entry(command)
        elif vendors.hook_entry_flat(vendor):
            # Cursor's fragment is the event's entry list, the shape its merged installer reads.
            dest, doc = output_dir / f"{vendor}-hooks.json", {vendors.stop_event(vendor): [cursor_entry(command)]}
        elif vendor in vendors.AGENT_HOOKS_VENDORS:
            # chock's own hooks file: the same witnessed entry keys its guard entries carry.
            dest, doc = output_dir / f"{vendor}-hooks.json", {vendors.stop_event(vendor): [copilot_entry(command)]}
        else:
            dest, doc = output_dir / f"{vendor}-hooks.json", generic_stop_config(vendor, command)
        write_generated_json(dest, doc)
        written.append(dest)
    return written


def emit_stop(policy_dir: Path, output_dir: Path, manifest: dict[str, Any]) -> list[Path]:
    """Write the end-of-turn fragments for a policy whose gate can judge what a turn wrote.

    Gate-only, deliberately: the shell half of `pre-tool-use` judges a command, and a
    finished turn has none to judge. A policy carrying only a guard script emits nothing
    here rather than a hook that would have nothing to look at.
    """
    policy_id = str(manifest.get("id", policy_dir.name))
    spec = _tool_use_gate(policy_dir, output_dir)
    if spec is None:
        return []
    output_dir.mkdir(parents=True, exist_ok=True)
    return _stop_fragments(policy_id, spec, output_dir)


def emit_pre_tool_use(policy_dir: Path, output_dir: Path, manifest: dict[str, Any]) -> list[Path]:
    """Write the pre-tool-use fragments: a shell guard's, a content gate's, or both."""
    policy_id = manifest.get("id", policy_dir.name)
    script = _guard_script(policy_dir, policy_id)
    spec = _tool_use_gate(policy_dir, output_dir)
    call = tool_call.spec_for(policy_dir, output_dir)
    if not script and spec is None and call is None:
        return []

    output_dir.mkdir(parents=True, exist_ok=True)
    written = _guard_fragments(policy_dir, script, output_dir) if script else []
    if spec is not None:
        written += _gate_fragments(str(policy_id), spec, output_dir)
    if call is not None:
        written += tool_call.emit_pre_tool_use(str(policy_id), call, output_dir)
    return written


def build_entry(policy_dir: Path, manifest: dict[str, Any]) -> dict[str, Any] | None:
    """The single agent-hooks entry for one policy, or None when it has no guard script."""
    policy_id = manifest.get("id", policy_dir.name)
    script = _guard_script(policy_dir, policy_id)
    if not script:
        return None
    bash = hook_command(
        _adapter_rel("vscode_copilot"), "--guard", f"{policy_rel_path(policy_dir)}/implementations/{script}"
    )
    return copilot_entry(bash, matcher=SHELL_MATCHER)


def build_gate_entries(policy_id: str) -> dict[str, list[dict[str, Any]]]:
    """A content gate's write-gate entries by Copilot event; its end-of-turn entry is the stop surface's."""
    reference = f"{_agent_hooks_rel(policy_id)}/{GATE_FILE}"
    command = hook_command(_adapter_rel("vscode_copilot"), "--gate", reference)
    return {vendors.pre_tool_event("vscode_copilot"): [copilot_entry(command, matcher=COPILOT_WRITE_MATCHER)]}


def emit_agent_hooks(policy_dir: Path, output_dir: Path, manifest: dict[str, Any]) -> list[Path]:
    """Write the per-policy entries; the installer aggregates them into .github/hooks/chock.json."""
    entry = build_entry(policy_dir, manifest)
    spec = _tool_use_gate(policy_dir, output_dir)
    call = tool_call.spec_for(policy_dir, output_dir)
    if entry is None and spec is None and call is None:
        return []
    output_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    if entry is not None:
        written.append(output_dir / "agent-hooks.json")
        write_generated_json(written[-1], entry)
    if spec is not None:
        gate, dest = output_dir / GATE_FILE, output_dir / GATE_HOOKS_FILE
        write_generated_json(gate, spec)
        write_generated_json(dest, build_gate_entries(str(manifest.get("id", policy_dir.name))))
        written += [gate, dest]
    if call is not None:
        written += tool_call.emit_agent_hooks(str(manifest.get("id", policy_dir.name)), call, output_dir)
    return written


pre_tool_use = SimpleNamespace(emit=emit_pre_tool_use)
stop = SimpleNamespace(emit=emit_stop)
agent_hooks = SimpleNamespace(emit=emit_agent_hooks)
