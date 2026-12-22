"""Emit an OpenAI Codex plugin (`.codex-plugin/`) from a policy directory."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agentseam import packaging

from chock.compile.emitters.in_agent_hooks import hooks_map_file
from chock.hooks import stop_check
from chock.plugin import deprecation, gate_package, guard_gate, multi_plugin, posture, store
from chock.plugin.build import (
    _author,
    _keywords,
    _one_line,
    advisory_note,
    build_skill,
    plugin_name,
    skill_assets,
)
from chock.plugin.claude import POSTURE_ADVISORY, _interpreter, _runtime_files
from chock.plugin.listing import ICON_REL, LICENSE_REL, homepage, icon_svg, interface_block, license_text
from chock.plugin.store import SCRIPTS_TEMPLATE as _SCRIPTS_TEMPLATE

_LAYOUT = packaging.layout("codex_cli")
PLUGIN_ROOT = packaging.plugin_root("codex_cli")
HOOKS_REL = packaging.supports("codex_cli", packaging.HOOKS)
SKILLS_REL = _LAYOUT["declares"][packaging.SKILL][1]

MANIFEST_KEYS = (
    "name",
    "version",
    "description",
    "author",
    "homepage",
    "repository",
    "license",
    "keywords",
    "interface",
    "skills",
    "hooks",
)

POSTURE_ENFORCED_CODEX = posture.enforced_codex()

_ENFORCED_NOTE_CODEX = (
    "This policy is enforced in Codex by the PreToolUse hook shipped with this plugin, "
    "once its one-time trust review is approved (until then it is advisory, and a plugin "
    "update voids the trust until re-approved). Subject to the fail conditions in "
    "the plugin description. Repo-wide enforcement across every commit and in CI still "
    "needs `chock sync`. See https://github.com/open-coder-ai/chock"
)


def _hook_command(script: str) -> str:
    """One interpreter invocation against the plugin's own bundled copies."""
    adapter = packaging.executable_ref("codex_cli", _SCRIPTS_TEMPLATE.format(name="codex_cli.py"))
    guard = packaging.executable_ref("codex_cli", _SCRIPTS_TEMPLATE.format(name=script))
    return f'{_interpreter("codex_cli")} "{adapter}" --guard "{guard}"'


POSTURE_GATE_CODEX = gate_package.gate_posture(
    "codex_cli",
    "Codex requires a one-time trust review per hook -- the plugin is ADVISORY until you approve its hook, and a plugin update voids that trust until re-approved.",
)
#: Beside the guard, whose posture already states the per-hook trust review, the gate's is bare.
_POSTURE_GATE_BESIDE_GUARD = gate_package.gate_posture("codex_cli")


def _gate_command() -> str:
    """The same adapter, handed the packaged gate instead of a guard."""
    adapter = packaging.executable_ref("codex_cli", _SCRIPTS_TEMPLATE.format(name="codex_cli.py"))
    gate = packaging.executable_ref("codex_cli", _SCRIPTS_TEMPLATE.format(name="gate.json"))
    return f'{_interpreter("codex_cli")} "{adapter}" --gate "{gate}"'


def manifest_posture(*, enforced: bool, gate: bool = False, guard: bool = False) -> str:
    """The posture sentence a package's description ends with; `guard` with `gate` states both halves."""
    if not enforced:
        return POSTURE_ADVISORY
    gate_text = _POSTURE_GATE_BESIDE_GUARD if guard else POSTURE_GATE_CODEX
    return guard_gate.posture(POSTURE_ENFORCED_CODEX, gate_text, guard=guard or not gate, gate=gate)


def build_codex_manifest(
    manifest: dict[str, Any], policy_dir: Path, *, enforced: bool, gate: bool = False, guard: bool = False
) -> dict[str, Any]:
    """Derive `.codex-plugin/plugin.json` from a policy manifest."""
    policy_id = str(manifest.get("id") or Path(policy_dir).name)
    provenance = manifest.get("provenance") or {}
    posture = manifest_posture(enforced=enforced, gate=gate, guard=guard)

    description = _one_line(manifest.get("description"))

    data: dict[str, Any] = {
        "name": plugin_name(policy_id),
        "description": f"{description} [{posture}]".strip(),
        "keywords": _keywords(manifest),
        "interface": interface_block(manifest, policy_id, description),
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


def codex_plugin_files(
    policy_dir: Path, manifest: dict[str, Any], repo_root: Path, *, folded: bool = True
) -> dict[Path, str]:
    """The Codex plugin's files as {relative path: content}, writing nothing."""
    policy_dir = Path(policy_dir)
    policy_id = str(manifest.get("id") or policy_dir.name)
    name = plugin_name(policy_id)
    parts = guard_gate.halves("codex_cli", policy_dir, str(policy_id), Path(repo_root))
    script, gate, enforced = parts.script, parts.gate, parts.enforced

    skill = build_skill(policy_dir, manifest, Path(repo_root), hooks=HOOKS_REL if enforced else None)
    generic = advisory_note(policy_dir, manifest)
    note = guard_gate.skill_note(
        _ENFORCED_NOTE_CODEX if script else None,
        gate_package.gate_skill_note("codex_cli", gate.get("action")) if gate else None,
    )
    if note:
        skill = skill.replace(generic, note)

    files: dict[Path, str] = {
        Path(_LAYOUT["manifest"]): json.dumps(
            build_codex_manifest(
                manifest, policy_dir, enforced=enforced, gate=gate is not None, guard=script is not None
            ),
            indent=2,
        )
        + "\n",
        Path(packaging.supports("codex_cli", packaging.SKILL).format(name=name)): skill,
        ICON_REL: icon_svg(),
    }
    for rel, content in skill_assets(policy_dir).items():
        files[Path(packaging.supports("codex_cli", packaging.SKILL).format(name=name)).parent / rel] = content
    licence = license_text(manifest)
    if licence:
        files[LICENSE_REL] = licence
    hooks = guard_gate.merge_hooks(
        hooks_map_file("codex_cli", _hook_command(script)) if script else None,
        gate_package.gate_hooks_file("codex_cli", _gate_command()) if gate else None,
    )
    if hooks is not None:
        hooks = guard_gate.merge_hooks(hooks, stop_check.plugin_doc("codex_cli", hooks, generic=False))
        files[Path(HOOKS_REL)] = json.dumps(hooks, indent=2) + "\n"
        files.update(_runtime_files("codex_cli"))
    if script:
        guard_gate.place(files, store.guard_files(policy_dir, script))
    if gate:
        guard_gate.place(files, gate_package.packaged_gate_files(policy_dir, gate, _SCRIPTS_TEMPLATE))
    if not folded:
        return files
    files = multi_plugin.fold_files(files, Path(HOOKS_REL), "codex_cli")
    return deprecation.mark(files, "codex_cli", str(policy_id), manifest_rel=_LAYOUT["manifest"])


def stale_codex_files(policy_dir: Path, manifest: dict[str, Any], repo_root: Path, out_dir: Path) -> list[Path]:
    """Files under this package that the current manifest would no longer produce."""
    return store.stale_store_files("codex", codex_plugin_files, policy_dir, manifest, repo_root, out_dir)


def build_codex_plugin(policy_dir: Path, manifest: dict[str, Any], repo_root: Path, out_dir: Path) -> list[Path]:
    """Write the Codex package for one policy into a distribution directory."""
    return store.build_store_plugin("codex", codex_plugin_files, policy_dir, manifest, repo_root, out_dir)


def codex_plugin_differences(policy_dir: Path, manifest: dict[str, Any], repo_root: Path, out_dir: Path) -> list[str]:
    """Report where the on-disk Codex plugin disagrees with what the manifest would produce."""
    return store.store_plugin_differences("codex", codex_plugin_files, policy_dir, manifest, repo_root, out_dir)
