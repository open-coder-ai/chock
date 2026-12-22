"""Write, or check, the merged plugins beside the per-policy ones under `<out-dir>/<format>/`."""

from __future__ import annotations

from pathlib import Path

from chock.plugin import merged, store


def emit(
    plugins: list[merged.Plugin], formats: list[str], repo_root: Path, out_root: Path, *, check: bool
) -> tuple[list[str], list[str]]:
    """One merged plugin per name and client format: (differences when `check`, which writes nothing; lines to say)."""
    differences: list[str] = []
    said: list[str] = []
    for fmt in formats:
        if fmt not in merged.settings()["clients"]:
            continue
        for plugin in plugins:
            files, left_out = merged.plugin_files(fmt, plugin, repo_root)
            said.extend(f"  {fmt}/{plugin.name}: left out {line}" for line in left_out)
            if not files:
                continue
            target = out_root / fmt / plugin.name
            act = store.store_plugin_differences if check else store.build_store_plugin
            found = act(fmt, lambda *_, built=files: built, Path(plugin.name), {"id": plugin.name}, repo_root, target)
            if check:
                differences.extend(found)
            else:
                said.append(f"  {fmt}/{plugin.name}: {len(files)} files")
    return differences, said


def names(plugins: list[merged.Plugin], fmt: str) -> set[str]:
    """The folder names the merged plugins own under `<out-dir>/<fmt>/`."""
    return {p.name for p in plugins} if fmt in merged.settings()["clients"] else set()
