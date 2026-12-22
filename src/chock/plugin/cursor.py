"""Emit a Cursor plugin (`.cursor-plugin/`) from a policy directory."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agentseam import packaging

from chock.compile.emitters.in_agent_hooks import cursor_hooks_file
from chock.hooks import stop_check
from chock.plugin import deprecation, gate_package, guard_gate, multi_plugin, posture, store
from chock.plugin.build import (
    LICENSE_REL,
    _author,
    _keywords,
    _one_line,
    advisory_note,
    build_skill,
    license_text,
    plugin_name,
    skill_assets,
)
from chock.plugin.claude import POSTURE_ADVISORY, _interpreter, _runtime_files
from chock.plugin.listing import homepage
from chock.plugin.store import SCRIPTS_TEMPLATE as _SCRIPTS_TEMPLATE

_LAYOUT = packaging.layout("cursor")
PLUGIN_ROOT = packaging.plugin_root("cursor")
HOOKS_REL = packaging.supports("cursor", packaging.HOOKS)
SKILLS_REL = _LAYOUT["declares"][packaging.SKILL][1]

MANIFEST_KEYS = (
    "name",
    "displayName",
    "description",
    "version",
    "author",
    "homepage",
    "repository",
    "license",
    "keywords",
    "category",
    "skills",
    "hooks",
)

POSTURE_ENFORCED_CURSOR = posture.enforced_cursor()

_ENFORCED_NOTE_CURSOR = (
    "This policy is enforced in Cursor by the beforeShellExecution hook shipped with this "
    "plugin, subject to the fail conditions stated in the plugin description. "
    "Repo-wide enforcement across every commit and in CI still needs `chock sync`. "
    "See https://github.com/open-coder-ai/chock"
)


def _hook_command(script: str) -> str:
    """One interpreter invocation against the plugin's own bundled copies."""
    adapter = packaging.executable_ref("cursor", _SCRIPTS_TEMPLATE.format(name="cursor.py"))
    guard = packaging.executable_ref("cursor", _SCRIPTS_TEMPLATE.format(name=script))
    return f'{_interpreter("cursor")} "{adapter}" --guard "{guard}"'


POSTURE_GATE_CURSOR = gate_package.gate_posture(
    "cursor",
    "In Cursor the turn's end is not held: a refusal there is handed back to the agent as a "
    "follow-up message, once, and a hook that fails to answer lets the turn end.",
)


def _gate_command() -> str:
    """The same adapter, handed the packaged gate instead of a guard."""
    adapter = packaging.executable_ref("cursor", _SCRIPTS_TEMPLATE.format(name="cursor.py"))
    gate = packaging.executable_ref("cursor", _SCRIPTS_TEMPLATE.format(name="gate.json"))
    return f'{_interpreter("cursor")} "{adapter}" --gate "{gate}"'


def manifest_posture(*, enforced: bool, gate: bool = False, guard: bool = False) -> str:
    """The posture sentence a package's description ends with; `guard` with `gate` states both halves."""
    if not enforced:
        return POSTURE_ADVISORY
    return guard_gate.posture(POSTURE_ENFORCED_CURSOR, POSTURE_GATE_CURSOR, guard=guard or not gate, gate=gate)


def build_cursor_manifest(
    manifest: dict[str, Any], policy_dir: Path, *, enforced: bool, gate: bool = False, guard: bool = False
) -> dict[str, Any]:
    """Derive `.cursor-plugin/plugin.json` from a policy manifest."""
    policy_id = str(manifest.get("id") or Path(policy_dir).name)
    provenance = manifest.get("provenance") or {}
    posture = manifest_posture(enforced=enforced, gate=gate, guard=guard)

    data: dict[str, Any] = {
        "name": plugin_name(policy_id),
        "displayName": _one_line(manifest.get("name")) or policy_id,
        "description": f"{_one_line(manifest.get('description'))} [{posture}]".strip(),
        "keywords": _keywords(manifest),
        "category": "developer-tools",
        "skills": SKILLS_REL,
    }
    if manifest.get("version"):
        data["version"] = str(manifest["version"])
    author = _author(provenance)
    if author:
        data["author"] = author
    data["homepage"] = homepage()
    if provenance.get("license"):
        data["license"] = str(provenance["license"])
    if provenance.get("source_repo"):
        data["repository"] = str(provenance["source_repo"])
    if enforced:
        data["hooks"] = f"./{HOOKS_REL}"
    return {key: data[key] for key in MANIFEST_KEYS if key in data}


def cursor_plugin_files(
    policy_dir: Path, manifest: dict[str, Any], repo_root: Path, *, folded: bool = True
) -> dict[Path, str]:
    """The Cursor plugin's files as {relative path: content}, writing nothing."""
    policy_dir = Path(policy_dir)
    policy_id = str(manifest.get("id") or policy_dir.name)
    name = plugin_name(policy_id)
    parts = guard_gate.halves("cursor", policy_dir, str(policy_id), Path(repo_root))
    script, gate, enforced = parts.script, parts.gate, parts.enforced

    skill = build_skill(policy_dir, manifest, Path(repo_root), hooks=HOOKS_REL if enforced else None)
    generic = advisory_note(policy_dir, manifest)
    note = guard_gate.skill_note(
        _ENFORCED_NOTE_CURSOR if script else None,
        gate_package.gate_skill_note("cursor", gate.get("action")) if gate else None,
    )
    if note:
        skill = skill.replace(generic, note)

    files: dict[Path, str] = {
        Path(_LAYOUT["manifest"]): json.dumps(
            build_cursor_manifest(
                manifest, policy_dir, enforced=enforced, gate=gate is not None, guard=script is not None
            ),
            indent=2,
        )
        + "\n",
        Path(packaging.supports("cursor", packaging.SKILL).format(name=name)): skill,
    }
    for rel, content in skill_assets(policy_dir).items():
        files[Path(packaging.supports("cursor", packaging.SKILL).format(name=name)).parent / rel] = content
    licence = license_text(manifest)
    if licence:
        files[LICENSE_REL] = licence
    hooks = guard_gate.merge_hooks(
        cursor_hooks_file(_hook_command(script)) if script else None,
        gate_package.gate_hooks_file("cursor", _gate_command()) if gate else None,
    )
    if hooks is not None:
        hooks = guard_gate.merge_hooks(hooks, stop_check.plugin_doc("cursor", hooks, generic=False))
        files[Path(HOOKS_REL)] = json.dumps(hooks, indent=2) + "\n"
        files.update(_runtime_files("cursor"))
    if script:
        guard_gate.place(files, store.guard_files(policy_dir, script))
    if gate:
        guard_gate.place(files, gate_package.packaged_gate_files(policy_dir, gate, _SCRIPTS_TEMPLATE))
    if not folded:
        return files
    files = multi_plugin.fold_files(files, Path(HOOKS_REL), "cursor")
    return deprecation.mark(files, "cursor", str(policy_id), manifest_rel=_LAYOUT["manifest"])


def stale_cursor_files(policy_dir: Path, manifest: dict[str, Any], repo_root: Path, out_dir: Path) -> list[Path]:
    """Files under this package that the current manifest would no longer produce."""
    return store.stale_store_files("cursor", cursor_plugin_files, policy_dir, manifest, repo_root, out_dir)


def build_cursor_plugin(policy_dir: Path, manifest: dict[str, Any], repo_root: Path, out_dir: Path) -> list[Path]:
    """Write the Cursor package for one policy into a distribution directory."""
    return store.build_store_plugin("cursor", cursor_plugin_files, policy_dir, manifest, repo_root, out_dir)


def cursor_plugin_differences(policy_dir: Path, manifest: dict[str, Any], repo_root: Path, out_dir: Path) -> list[str]:
    """Report where the on-disk Cursor plugin disagrees with what the manifest would produce."""
    return store.store_plugin_differences("cursor", cursor_plugin_files, policy_dir, manifest, repo_root, out_dir)
