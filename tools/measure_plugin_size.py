"""Files, bytes and repeated bytes of each merged plugin under a `chock plugin build --out-dir` folder.

A repeated byte is one in a file whose exact content the same plugin already holds.

    for f in claude codex copilot cursor devin; do
        chock plugin build --repo <catalog> --format "$f" --out-dir <dist>
    done
    python tools/measure_plugin_size.py <dist>
"""

from __future__ import annotations

import sys
from pathlib import Path

from chock.plugin import merged


def measure(plugin: Path) -> tuple[int, int, int]:
    """(files, bytes, repeated bytes) of one plugin folder."""
    contents = [p.read_bytes() for p in sorted(plugin.rglob("*")) if p.is_file()]
    total = sum(map(len, contents))
    return len(contents), total, total - sum(map(len, set(contents)))


def main(argv: list[str]) -> int:
    rows = ["format plugin files bytes repeated"]
    for fmt in sorted(p for p in Path(argv[0]).iterdir() if p.is_dir()):
        for name in merged.settings()["plugins"]:
            if (fmt / name).is_dir():
                rows.append(" ".join(map(str, (fmt.name, name, *measure(fmt / name)))))
    sys.stdout.write("\n".join(rows) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
