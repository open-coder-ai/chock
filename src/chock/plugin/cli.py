"""`chock plugin` -- package policies as installable plugin directories."""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

from chock.compile.compiler import _load_manifest
from chock.manifest import CANONICAL_MANIFEST
from chock.output import error
from chock.plugin import merged, merged_build
from chock.plugin.antigravity import antigravity_plugin_differences, build_antigravity_plugin
from chock.plugin.build import (
    NAMESPACE,
    PluginNameError,
    build_plugin,
    plugin_differences,
    plugin_name,
)
from chock.plugin.bundles import BundleError
from chock.plugin.claude import build_claude_plugin, claude_plugin_differences
from chock.plugin.codex import build_codex_plugin, codex_plugin_differences
from chock.plugin.copilot import build_copilot_plugin, copilot_plugin_differences
from chock.plugin.cursor import build_cursor_plugin, cursor_plugin_differences
from chock.plugin.devin import build_devin_plugin, devin_plugin_differences
from chock.plugin.factory_droid import build_droid_plugin, droid_plugin_differences
from chock.plugin.goose import build_goose_plugin, goose_plugin_differences
from chock.plugin.grok import build_grok_plugin, grok_plugin_differences
from chock.plugin.kimi_code import build_kimi_plugin, kimi_plugin_differences
from chock.plugin.openhands import build_openhands_plugin, openhands_plugin_differences
from chock.scaffold.recompile import discover_policy_dirs

FORMATS = (
    "agent-plugins",
    "claude",
    "copilot",
    "cursor",
    "codex",
    "devin",
    "goose",
    "grok",
    "antigravity",
    "openhands",
    "kimi",
    "droid",
)

HOOK_FORMATS = frozenset(FORMATS) - {"agent-plugins"}

HOOK_EMITTERS = {
    "claude": (claude_plugin_differences, build_claude_plugin),
    "copilot": (copilot_plugin_differences, build_copilot_plugin),
    "cursor": (cursor_plugin_differences, build_cursor_plugin),
    "codex": (codex_plugin_differences, build_codex_plugin),
    "devin": (devin_plugin_differences, build_devin_plugin),
    "goose": (goose_plugin_differences, build_goose_plugin),
    "grok": (grok_plugin_differences, build_grok_plugin),
    "antigravity": (antigravity_plugin_differences, build_antigravity_plugin),
    "openhands": (openhands_plugin_differences, build_openhands_plugin),
    "kimi": (kimi_plugin_differences, build_kimi_plugin),
    "droid": (droid_plugin_differences, build_droid_plugin),
}


def resolve_policy_dirs(repo_root: Path, policies_dir: str | None) -> list[Path]:
    """Policy directories to package."""
    if policies_dir is None:
        return discover_policy_dirs(repo_root)
    root = repo_root / policies_dir
    if not root.is_dir():
        return []
    return sorted(p.parent for p in root.glob(f"*/{CANONICAL_MANIFEST}"))


def _select_policy_dirs(policy_dirs: list[Path], wanted: list[str]) -> tuple[list[Path], list[str]]:
    """`policy_dirs` narrowed to those matching a wanted manifest id or directory name.

    Same match rule as `toggles._find_policy_manifest`: id first, directory name second.
    Returns the narrowed list plus any wanted id that matched nothing.
    """
    remaining = list(wanted)
    selected: list[Path] = []
    for policy_dir in policy_dirs:
        manifest = _load_manifest(policy_dir)
        policy_id = str(manifest.get("id") or policy_dir.name) if manifest else policy_dir.name
        if policy_id not in remaining and policy_dir.name not in remaining:
            continue
        selected.append(policy_dir)
        for match in (policy_id, policy_dir.name):
            if match in remaining:
                remaining.remove(match)
    return selected, remaining


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="chock plugin",
        description="Package policies as installable plugin directories",
    )
    parser.add_argument("action", choices=["build"], help="build: render each policy's plugin files")
    parser.add_argument("--repo", default=".", help="Repo root")
    parser.add_argument(
        "--policies-dir",
        default=None,
        help="Directory of policy folders relative to --repo (default: discover .agents/policies)",
    )
    parser.add_argument(
        "--format",
        choices=[*FORMATS, "all"],
        default="agent-plugins",
        help="Plugin format to emit (default: agent-plugins)",
    )
    parser.add_argument(
        "--out-dir",
        default=None,
        help="Distribution root: plugins are written to <out-dir>/<format>/<id>/ (required for every hook-carrying format)",
    )
    parser.add_argument(
        "--policy",
        dest="policies",
        action="append",
        default=None,
        metavar="ID",
        help="Package only this policy (manifest id or directory name); repeat for more than one",
    )
    parser.add_argument(
        "--out",
        default=None,
        help="Write the selected policy's plugin directly to this path, instead of <out-dir>/<format>/<id>/. "
        "Requires exactly one --policy.",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="Report policies whose packaged output is missing or stale, and exit non-zero. Writes nothing.",
    )
    args = parser.parse_args(argv)

    if args.out is not None and len(args.policies or []) != 1:
        parser.error("--out requires exactly one --policy")

    formats = list(FORMATS) if args.format == "all" else [args.format]
    hook_formats = sorted(HOOK_FORMATS.intersection(formats))
    if hook_formats and args.out_dir is None and args.out is None:
        print(
            f"--format {hook_formats[0]} requires --out-dir (or --out); see `chock plugin --help` for why "
            "in-place is refused.",
            file=sys.stderr,
        )
        return 2

    repo_root = Path(args.repo).resolve()
    out_root = Path(args.out_dir).resolve() if args.out_dir else None
    explicit_out = Path(args.out).resolve() if args.out else None
    policy_dirs = resolve_policy_dirs(repo_root, args.policies_dir)
    if args.policies:
        policy_dirs, missing = _select_policy_dirs(policy_dirs, args.policies)
        if missing:
            print(f"Unknown --policy id(s): {', '.join(missing)}", file=sys.stderr)
            return 2
    if not policy_dirs:
        print("No policies found to package.")
        return 0

    plugins: list[merged.Plugin] = []
    if args.out_dir is not None and not args.policies:
        try:
            plugins = merged.load(repo_root) or []
            wrong = merged.mismatches(plugins) if plugins else []
        except merged.MembershipError as exc:
            error(str(exc))
            return 2
        if wrong:
            error("the deprecation notices and the membership file disagree:\n  " + "\n  ".join(wrong))
            return 2

    differences: list[str] = []
    written = 0
    seen: dict[str, Path] = {}
    for policy_dir in policy_dirs:
        manifest = _load_manifest(policy_dir)
        if not manifest:
            continue
        try:
            policy_id = str(manifest.get("id") or policy_dir.name)
            name = plugin_name(policy_id)
            if name in seen:
                print(
                    f"[ERROR] duplicate policy id {policy_id!r}: {seen[name]} and {policy_dir} "
                    f"would package into the same directory. Give them distinct ids.",
                    file=sys.stderr,
                )
                return 2
            seen[name] = policy_dir
            for fmt in formats:
                if explicit_out is not None:
                    target = explicit_out
                elif out_root is not None:
                    target = out_root / fmt / name
                else:
                    target = None
                if fmt == "agent-plugins":
                    if args.check:
                        differences.extend(plugin_differences(policy_dir, manifest, repo_root, target))
                    else:
                        build_plugin(policy_dir, manifest, repo_root, out_dir=target)
                else:
                    assert target is not None  # noqa: S101 -- hook_formats requiring --out-dir/--out was checked above
                    differ, build = HOOK_EMITTERS[fmt]
                    if args.check:
                        differences.extend(differ(policy_dir, manifest, repo_root, target))
                    else:
                        build(policy_dir, manifest, repo_root, target)
            if not args.check:
                written += 1
        except PluginNameError as exc:
            error(f"{policy_dir}: {exc}")
            return 2

    if out_root is not None and not args.policies:
        # Staleness can only be judged against the full policy set; a --policy-narrowed
        # run has not seen every policy that should still exist under out_root, so it
        # must not treat the ones it skipped as removed.
        for fmt in formats:
            tree = out_root / fmt
            if not tree.is_dir():
                continue
            owned = merged_build.names(plugins, fmt)
            if owned & set(seen):
                error(f"a policy and a merged plugin would share a folder: {', '.join(sorted(owned & set(seen)))}")
                return 2
            for stale_dir in sorted(d for d in tree.iterdir() if d.is_dir() and d.name not in seen.keys() | owned):
                if args.check:
                    differences.append(f"stale: {fmt}/{stale_dir.name} (no policy produces it)")
                else:
                    shutil.rmtree(stale_dir)
                    print(f"  removed {fmt}/{stale_dir.name}: no policy produces it any more")

    if plugins and out_root is not None:
        try:
            found, said = merged_build.emit(plugins, formats, repo_root, out_root, check=args.check)
        except (merged.MembershipError, BundleError) as exc:
            error(str(exc))
            return 2
        differences.extend(found)
        print("\n".join(said), end="\n" if said else "")

    if args.check:
        if differences:
            print(f"Plugin output is out of date ({len(differences)} difference(s)):")
            for line in differences:
                print(f"  {line}")
            print("Run `chock plugin build` with the same arguments and commit the result.")
            return 1
        print(f"Plugin output matches manifests ({len(policy_dirs)} policies, format: {args.format}).")
        return 0

    print(f"Packaged {written} policies (format: {args.format})")
    if "agent-plugins" in formats:
        print(f"  plugin.json + skills/<id>/SKILL.md per policy; enforcement metadata under {NAMESPACE}")
    if "claude" in formats:
        print(
            "  .claude-plugin/plugin.json + hooks/ + scripts/ per guard policy and per policy gating tool_use "
            "(PreToolUse on write tools + Stop); fail posture stated in each description"
        )
    if "copilot" in formats:
        print(
            "  root plugin.json + com.github.copilot/hooks/ per guard policy and per gate (Stop); same posture discipline"
        )
    if "cursor" in formats:
        print(
            "  .cursor-plugin/plugin.json + hooks/ (beforeShellExecution per guard policy; preToolUse on the write and stop per gate)"
        )
    if "codex" in formats:
        print("  .codex-plugin/plugin.json + hooks/ (PreToolUse per guard policy; Stop per gate)")
    if "devin" in formats:
        print("  .devin-plugin/plugin.json + hooks.json (PreToolUse per guard policy; Stop per gate; best-effort)")
    if "goose" in formats:
        print(
            "  hooks/hooks.json, no manifest (PreToolUse per guard policy, on_failure: block; write and Stop per gate)"
        )
    if "grok" in formats:
        print("  hooks/hooks.json, no manifest (PreToolUse per guard policy; fails open by the vendor's design)")
    if "antigravity" in formats:
        print(
            "  plugin.json + hooks.json (PreToolUse per guard policy; Stop per gate; hooks name the folder by absolute path)"
        )
    if "openhands" in formats:
        print(
            "  .plugin/plugin.json + hooks/hooks.json (PreToolUse per guard policy; write and Stop per gate; "
            "hooks name the folder by absolute path)"
        )
    if "kimi" in formats:
        print("  kimi.plugin.json with its hooks array (PreToolUse per guard policy; Stop per gate)")
    if "droid" in formats:
        print("  .factory-plugin/plugin.json + hooks/hooks.json (PreToolUse per guard policy; write and Stop per gate)")
    if HOOK_FORMATS.intersection(formats):
        print("  A policy with both a guard and a tool_use gate ships both, where the client runs the gate.")
    print("  Skills are advisory in any client. Repo-level enforcement still needs `chock sync`.")
    return 0
