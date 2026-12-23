"""Write, or check, the merged plugins beside the per-policy ones under `<out-dir>/<format>/`."""

from __future__ import annotations

from pathlib import Path

from chock.output import error
from chock.plugin import guidance, merged, store


def _built_for(plugin: merged.Plugin, fmt: str) -> bool:
    """A plugin with hooks needs a client row; text needs none."""
    return plugin.text_only or fmt in merged.settings()["clients"]


def _store(fmt: str) -> str:
    """The store whose owned folders `fmt` shares; the plain format has none of its own."""
    return "claude" if fmt == "agent-plugins" else fmt


def emit(
    plugins: list[merged.Plugin], formats: list[str], repo_root: Path, out_root: Path, *, check: bool
) -> tuple[list[str], list[str], bool]:
    """One merged plugin per name and format: (differences when `check`, lines to say, whether one was not built).

    A plugin that cannot be built is reported here, once; the others are still built.
    """
    differences: list[str] = []
    said: list[str] = []
    failed: dict[str, None] = {}
    for fmt in formats:
        for plugin in (p for p in plugins if _built_for(p, fmt)):
            try:
                files, left_out = merged.plugin_files(fmt, plugin, repo_root)
            except guidance.GroupsError as exc:
                failed[f"{plugin.name}: {exc}"] = None
                continue
            said.extend(f"  {fmt}/{plugin.name}: left out {line}" for line in left_out)
            if not files:
                continue
            target = out_root / fmt / plugin.name
            act = store.store_plugin_differences if check else store.build_store_plugin
            found = act(
                _store(fmt), lambda *_, built=files: built, Path(plugin.name), {"id": plugin.name}, repo_root, target
            )
            if check:
                differences.extend(found)
            else:
                said.append(f"  {fmt}/{plugin.name}: {len(files)} files")
    if failed:
        error("; ".join(failed))
    return differences, said, bool(failed)


def names(plugins: list[merged.Plugin], fmt: str) -> set[str]:
    """The folder names the merged plugins own under `<out-dir>/<fmt>/`."""
    return {p.name for p in plugins if _built_for(p, fmt)}
