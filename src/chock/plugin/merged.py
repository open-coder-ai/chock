"""The three merged plugins `chock plugin build` adds when the catalog holds `plugins/membership.yaml`."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from chock import __version__, yamlio
from chock.compile.compiler import _load_manifest
from chock.install import package
from chock.plugin import bundle_build, deprecation
from chock.plugin.bundle_build import Member
from chock.plugin.clients import CLIENTS
from chock.scaffold.add import locate

_DATA = Path(__file__).resolve().parent / "data" / "merged.json"
_SCHEMA = 1
#: Hex digits of the content hash in a merged plugin's version, as `chock install` uses.
_DIGEST_LEN = 12


class MembershipError(ValueError):
    """A membership file that cannot be built from, or that the deprecation notices contradict."""


def settings() -> dict[str, Any]:
    return json.loads(_DATA.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class Plugin:
    """One merged plugin as the membership file names it: member ids in order, and the recommended ones."""

    name: str
    ids: tuple[str, ...]
    recommended: tuple[str, ...]


def _plugin(doc: dict[str, Any], name: str) -> Plugin:
    entries = doc.get(name)
    if not isinstance(entries, list) or not all(isinstance(e, dict) and isinstance(e.get("id"), str) for e in entries):
        msg = f"the membership file needs a list of entries with an id under {name!r}"
        raise MembershipError(msg)
    ids = tuple(e["id"] for e in entries)
    if len(set(ids)) != len(ids):
        msg = f"the membership file lists a member of {name!r} twice"
        raise MembershipError(msg)
    return Plugin(name, ids, tuple(e["id"] for e in entries if e.get("recommended") is True))


def load(repo_root: Path) -> list[Plugin] | None:
    """The plugins the catalog's membership file names, in listing order; None for a repo without the file."""
    data = settings()
    path = Path(repo_root) / data["membership"]
    if not path.is_file():
        return None
    doc = yamlio.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(doc, dict) or doc.get("schema") != _SCHEMA:
        msg = f"{data['membership']}: not a schema {_SCHEMA} membership file"
        raise MembershipError(msg)
    return [_plugin(doc, name) for name in data["plugins"]]


def mismatches(plugins: list[Plugin]) -> list[str]:
    """Every deprecation notice naming a new plugin, or a member to turn on there, that `plugins` do not have."""
    members = {p.name: set(p.ids) for p in plugins}
    named = set(settings()["plugins"])
    found = []
    for policy_id, (group, turn_on) in sorted(deprecation.replacements().items()):
        if group not in named and not turn_on:
            continue
        if group not in members:
            found.append(f"{policy_id}: names the plugin {group!r}, which the membership file does not have")
        elif turn_on and turn_on not in members[group]:
            found.append(f"{policy_id}: says to turn on {turn_on!r} in {group!r}, which does not list it")
    return found


def consistent(repo_root: Path) -> list[Plugin]:
    """The plugins to build (none without a membership file), refused when the deprecation notices contradict it."""
    plugins = load(repo_root)
    if plugins is None:
        return []
    if wrong := mismatches(plugins):
        msg = "the deprecation notices and the membership file disagree:\n  " + "\n  ".join(wrong)
        raise MembershipError(msg)
    return plugins


def members(repo_root: Path, plugin: Plugin) -> list[Member]:
    """Each id of `plugin` from anywhere in the catalog, not only the folder the per-policy build packages."""
    found = []
    for policy_id in plugin.ids:
        try:
            src, _area = locate(Path(repo_root), policy_id)
        except FileNotFoundError as exc:
            msg = f"{plugin.name}: {exc}"
            raise MembershipError(msg) from exc
        if src.is_symlink() or any(path.is_symlink() for path in src.rglob("*")):
            msg = f"{plugin.name}: {policy_id} holds a symlink"
            raise MembershipError(msg)
        manifest = _load_manifest(src)
        if not manifest or manifest.get("id") != policy_id:
            msg = f"{plugin.name}: {policy_id} has no manifest.yaml with that id"
            raise MembershipError(msg)
        found.append(Member(src, manifest))
    return found


def _status(member: Member) -> str:
    words = settings()["status"]
    status = (member.manifest.get("lifecycle") or {}).get("status")
    return words["production"] if status == "production" else words["other"]


def _buildable(fmt: str, found: list[Member], repo_root: Path) -> tuple[list[Member], list[str]]:
    """(members the client's packager accepts, one line for each it refuses)."""
    kept, left_out = [], []
    for member in found:
        try:
            CLIENTS[fmt].files(member.policy_dir, member.manifest, repo_root, folded=False)
        except ValueError as exc:
            left_out.append(f"{member.id}: {exc}")
        else:
            kept.append(member)
    return kept, left_out


def _versioned(files: dict[Path, str], fmt: str) -> dict[Path, str]:
    """`files` with a version that changes with any byte of them: a client keeps its copy of an unchanged version."""
    manifest_rel = Path(str(CLIENTS[fmt].layout()[0]))
    digest = hashlib.sha256(json.dumps([[p.as_posix(), c] for p, c in files.items()]).encode("utf-8")).hexdigest()
    manifest = json.loads(files[manifest_rel])
    manifest["version"] = f"{__version__}+{digest[:_DIGEST_LEN]}"
    return {**files, manifest_rel: json.dumps(manifest, indent=2) + "\n"}


def plugin_files(fmt: str, plugin: Plugin, repo_root: Path) -> tuple[dict[Path, str], list[str]]:
    """(the merged plugin's files for `fmt`, members left out); no files when no member can be built."""
    kept, left_out = _buildable(fmt, members(repo_root, plugin), repo_root)
    if not kept:
        return {}, left_out
    record = package.bundle(kept, plugin.name, __version__, list(plugin.recommended))
    record["description"] = settings()["plugins"][plugin.name]
    labels = package.labels(kept, repo_root, settings()["clients"][fmt])
    record["labels"] = {m.id: f"{_status(m)}; {label.text()}" for m, label in zip(kept, labels, strict=True)}
    files = bundle_build.merged_files(fmt, record, kept, repo_root, aggregate=False)
    return _versioned(files, fmt), left_out
