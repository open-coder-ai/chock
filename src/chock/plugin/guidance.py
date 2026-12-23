"""`chock-guidance`: the advice policies as text, one skill per group. No hooks, gate, scripts or runtime."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from chock import __version__
from chock.plugin import build, bundle_build, bundle_grade, codex, one_skill
from chock.plugin.bundle_build import Member
from chock.plugin.clients import CLIENTS

_TEMPLATE = Path(__file__).resolve().parent / "data" / "guidance-skill.md.tmpl"
_SKILL = "skills/{name}/SKILL.md"
#: The Agent Plugins format, which no client row describes.
_PLAIN = "agent-plugins"
#: A skill description's limit (agentskills.io specification, `description` field).
_DESCRIPTION_MAX = 1024
#: Hex digits of the content hash in the version, as the other merged plugins use.
_DIGEST_LEN = 12
_NEEDS = "add a top-level guidance_groups list of {name, description, ids} to the membership file to build it"


class GroupsError(ValueError):
    """Guidance groups the plugin cannot be built from."""


@dataclass(frozen=True)
class Group:
    name: str
    description: str
    ids: tuple[str, ...]


def _group(entry: Any, problems: list[str]) -> Group | None:
    if not (isinstance(entry, dict) and isinstance(entry.get("name"), str) and isinstance(entry.get("ids"), list)):
        problems.append(f"a group needs a name, a description and ids: {entry!r}")
        return None
    name, text = entry["name"], str(entry.get("description") or "").strip()
    try:
        build.plugin_name(name)
    except build.PluginNameError:
        problems.append(f"group name {name!r} is not a skill name")
    if not 0 < len(text) <= _DESCRIPTION_MAX:
        problems.append(f"group {name} needs a description of 1 to {_DESCRIPTION_MAX} characters")
    return Group(name, text, tuple(str(i) for i in entry["ids"]))


def groups(raw: Any, ids: tuple[str, ...]) -> list[Group]:
    """The groups, each of `ids` in exactly one; every problem is named at once."""
    if not isinstance(raw, list) or not raw:
        raise GroupsError(_NEEDS)
    problems: list[str] = []
    found = [g for g in (_group(entry, problems) for entry in raw) if g is not None]
    names = [g.name for g in found]
    problems += [f"group {n} is listed twice" for n in sorted({n for n in names if names.count(n) > 1})]
    held = [i for g in found for i in g.ids]
    problems += [f"{i} is in no group" for i in ids if i not in held]
    problems += [f"{i} is in more than one group" for i in ids if held.count(i) > 1]
    problems += [f"{i} is grouped but not a member" for i in sorted(set(held) - set(ids))]
    if problems:
        raise GroupsError("; ".join(problems))
    return found


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def _text(member: Member, repo_root: Path) -> tuple[str, dict[Path, str]]:
    """(the member's text as its own skill says it, its other files by `<id>/<path>`)."""
    skill_rel = Path(_SKILL.format(name=member.id))
    files = {skill_rel: build.build_skill(member.policy_dir, member.manifest, repo_root)}
    files.update({skill_rel.parent / rel: c for rel, c in build.skill_assets(member.policy_dir).items()})
    return one_skill.take(member.id, files, skill_rel)


def _group_files(group: Group, found: dict[str, tuple[Member, str]], repo_root: Path) -> dict[Path, str]:
    base = Path(_SKILL.format(name=group.name)).parent
    files: dict[Path, str] = {}
    rows = []
    for member_id in group.ids:
        member, status = found[member_id]
        section, kept = _text(member, repo_root)
        rel = Path("references", f"{member_id}.md")
        files[base / rel] = section
        files.update({base / "references" / path: content for path, content in kept.items()})
        about = _cell(str(member.manifest.get("description") or ""))
        rows.append(f"| `{member_id}` | {status} | {about} | `{rel.as_posix()}` |")
    skill = _TEMPLATE.read_text(encoding="utf-8")
    for token, value in (
        ("__DESCRIPTION__", json.dumps(group.description)),
        ("__NAME__", group.name),
        ("__ROWS__", "\n".join(rows)),
    ):
        skill = skill.replace(token, value)
    files[base / "SKILL.md"] = skill
    return files


def _manifest(fmt: str, record: dict[str, Any], members: list[Member]) -> tuple[Path | None, dict[str, Any] | None]:
    """The client's own manifest, its description the plugin's one line with no posture suffix."""
    synthetic = bundle_build._synthetic_manifest(record, members, record["description"], bundle_grade.ADVISORY)
    name = Path(record["id"])
    if fmt == _PLAIN:
        return Path("plugin.json"), build.build_manifest(synthetic, name)
    client = CLIENTS[fmt]
    rel = client.layout()[0]
    if rel is None or client.manifest is None:
        return None, None
    data = client.manifest(synthetic, name, enforced=False, gate=False, guard=False)
    data["description"] = record["description"]
    return Path(rel), data


def files(
    fmt: str, record: dict[str, Any], chosen: list[Group], found: dict[str, tuple[Member, str]], repo_root: Path
) -> dict[Path, str]:
    """The plugin's files for `fmt`: skills, their texts, a manifest where the client has one, and the licence.

    `found` is each member id with its member and its production or draft label.
    """
    members = [member for member, _status in found.values()]
    out: dict[Path, str] = {}
    for group in chosen:
        out.update(_group_files(group, found, repo_root))
    rel, manifest = _manifest(fmt, record, members)
    if manifest is not None and "interface" in manifest:  # codex names an icon inside the plugin
        out[codex.ICON_REL] = codex.icon_svg()
    out = bundle_build._with_licence(out, record, members)
    if manifest is not None:
        if "version" in manifest:
            seed = json.dumps([[p.as_posix(), c] for p, c in sorted(out.items())] + [manifest])
            manifest["version"] = f"{__version__}+{hashlib.sha256(seed.encode('utf-8')).hexdigest()[:_DIGEST_LEN]}"
        out[rel] = json.dumps(manifest, indent=2) + "\n"
    return dict(sorted(out.items()))
