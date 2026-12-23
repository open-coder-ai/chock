"""Tree-generic marketplace logic: index files, the lockfile, and the catalog page.

Split out of marketplace.py to keep both files under the 300-line review budget. Never
imports marketplace_devin, so devin's own import of this module stays acyclic.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agentseam import packaging

from chock.guardrails.plugin import MEMBERS
from chock.lock import compute_pack_hash, pack_hash_matches
from chock.plugin import merged, store
from chock.vendors import CHOCK_AGENT

OWNER = {"name": "open-coder-ai", "url": "https://github.com/open-coder-ai"}

TREES: dict[str, dict[str, Any]] = {
    "claude": {
        "index_paths": (Path(".claude-plugin/marketplace.json"), Path(".github/plugin/marketplace.json")),
        "style": "claude",
    },
    "codex": {
        "index_paths": (Path(".claude-plugin/marketplace.json"),),
        "style": "claude",
    },
    "cursor": {
        "index_paths": (Path(".cursor-plugin/marketplace.json"),),
        "style": "cursor",
    },
    # Devin has no index-file format: the vendor's own template (CognitionAI/team-marketplace-
    # template) is a repo whose root .devin-plugin/plugin.json IS the marketplace, a meta-plugin
    # whose optionalPlugins point git-subdir entries at each plugin's own folder. index_paths
    # stays empty; marketplace.main() routes "devin" to marketplace_devin instead.
    "devin": {"index_paths": (), "style": "devin"},
}

CLAUDE_TREE = "claude"
INDEX_PATHS = TREES["claude"]["index_paths"]


def _manifest_rel(tree: str) -> str:
    """This tree's plugin manifest path: chock's store data where it records one (droid), else agentseam's packaging."""
    own = store.layout(tree)
    return own["manifest"] if own is not None else packaging.layout(CHOCK_AGENT[tree])["manifest"]


def _package_dir(manifest_path: Path, manifest_rel: str) -> Path:
    return manifest_path.parent.parent if manifest_rel.count("/") else manifest_path.parent


def is_merged(package_dir: Path) -> bool:
    """Whether a built package is a merged plugin: it carries a member list, or is the one that is text only."""
    return (package_dir / MEMBERS).is_file() or package_dir.name == merged.settings()["text_only"]


def manifests(dist_root: Path, tree: str) -> list[Path]:
    """The tree's plugin manifests: the merged plugins first in their own order, then the rest by directory name."""
    manifest_rel = _manifest_rel(tree)
    order = list(merged.settings()["plugins"])

    def key(path: Path) -> tuple[int, str]:
        package_dir = _package_dir(path, manifest_rel)
        name = package_dir.name
        return (order.index(name) if name in order and is_merged(package_dir) else len(order), name)

    return sorted(Path(dist_root).glob(f"{tree}/*/{manifest_rel}"), key=key)


def collect_entries(dist_root: Path, tree: str = CLAUDE_TREE) -> list[dict[str, Any]]:
    """Index entries from the built plugin manifests, in `manifests` order."""
    manifest_rel = _manifest_rel(tree)
    entries: list[dict[str, Any]] = []
    for manifest_path in manifests(dist_root, tree):
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        package_dir = _package_dir(manifest_path, manifest_rel)
        entry: dict[str, Any] = {
            "name": data["name"],
            "source": f"./{tree}/{package_dir.name}",
            "description": data.get("description", ""),
        }
        if data.get("version"):
            entry["version"] = data["version"]
        entries.append(entry)
    return entries


DESCRIPTION = (
    "Blocks your coding agent's wrong moves before they land. Generated from the chock-catalog; "
    "each plugin states whether it enforces in this client or is advisory."
)


def build_index(dist_root: Path, name: str, tree: str = CLAUDE_TREE) -> dict[str, Any]:
    entries = collect_entries(dist_root, tree)
    if TREES.get(tree, {}).get("style") == "cursor":
        return {
            "name": name,
            "owner": {"name": OWNER["name"]},
            "metadata": {"description": DESCRIPTION},
            "plugins": [{k: e[k] for k in ("name", "source", "description")} for e in entries],
        }
    return {
        "name": name,
        "owner": OWNER,
        "description": DESCRIPTION,
        "plugins": entries,
    }


LOCKFILE_NAME = "chock-market.lock"
LOCKFILE_VERSION = 2
_V1 = 1

NEWLINE = chr(10)


def build_lock(dist_root: Path) -> dict[str, Any]:
    """Hash every plugin directory in every format tree, sorted for a stable diff."""
    dist_root = Path(dist_root)
    plugins: dict[str, str] = {}
    for manifest in sorted(dist_root.glob("*/*/")):
        if not manifest.is_dir() or manifest.parts[-2].startswith("."):
            continue
        rel = manifest.relative_to(dist_root).as_posix()
        plugins[rel] = compute_pack_hash(manifest)
    return {"lockfile_version": LOCKFILE_VERSION, "plugins": plugins}


def _old_lock_matches(dist_root: Path, text: str) -> bool:
    """A version 1 lockfile still holds while every listed plugin directory matches under `pack_hash_matches`."""
    try:
        old = json.loads(text)
    except json.JSONDecodeError:
        return False
    plugins = old.get("plugins") if isinstance(old, dict) else None
    if not isinstance(plugins, dict) or old.get("lockfile_version") != _V1:
        return False
    want = build_lock(dist_root)["plugins"]
    return set(plugins) == set(want) and all(pack_hash_matches(Path(dist_root) / rel, h) for rel, h in plugins.items())


def lock_differences(dist_root: Path) -> list[str]:
    """Report where the on-disk lockfile disagrees with the tree it describes."""
    content = json.dumps(build_lock(dist_root), indent=2, sort_keys=True) + NEWLINE
    dest = Path(dist_root) / LOCKFILE_NAME
    if not dest.exists():
        return [f"missing: {LOCKFILE_NAME}"]
    found = dest.read_text(encoding="utf-8")
    return [] if found == content or _old_lock_matches(dist_root, found) else [f"differs: {LOCKFILE_NAME}"]


def index_differences(dist_root: Path, name: str, tree: str = CLAUDE_TREE) -> list[str]:
    """Report where the on-disk index files disagree with the plugin tree."""
    content = json.dumps(build_index(dist_root, name, tree), indent=2) + "\n"
    differences: list[str] = []
    for rel in TREES[tree]["index_paths"]:
        dest = Path(dist_root) / rel
        if not dest.exists():
            differences.append(f"missing: {rel.as_posix()}")
        elif dest.read_text(encoding="utf-8") != content:
            differences.append(f"differs: {rel.as_posix()}")
    return differences
