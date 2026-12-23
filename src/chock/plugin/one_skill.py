"""One skill's references hold what each member's own skill said, so a merged plugin need not carry them all."""

from __future__ import annotations

import re
from pathlib import Path

#: The reference file of the skill that stands for the members, beside its SKILL.md.
REFERENCE = Path("references", "policies.md")
_FENCE = "```"
_HEADING = re.compile(r"(#+)( .*)")
#: A member's own headings sit below its `## <id>` section.
_TOP, _DEEPEST = 3, 6
#: A fence no member's Markdown is expected to use, so a quoted file cannot end early.
_QUOTE = "~~~~"


def _nested(body: str) -> str:
    """`body` with every heading outside a code fence moved one level down, never above `###`."""
    lines, fenced = [], False
    for line in body.splitlines():
        fenced ^= line.lstrip().startswith(_FENCE)
        found = None if fenced else _HEADING.fullmatch(line)
        level = min(_DEEPEST, max(_TOP, len(found.group(1)) + 1)) if found else 0
        lines.append(f"{'#' * level}{found.group(2)}" if found else line)
    return "\n".join(lines)


def body_of(skill: str) -> str:
    """A rendered SKILL.md without its frontmatter and title."""
    text = skill.split("---\n", 2)[2] if skill.startswith("---\n") else skill
    text = text.lstrip("\n")
    return text.split("\n", 1)[1].strip("\n") if text.startswith("# ") else text.strip("\n")


def _inlined(name: str, content: str) -> str:
    """One Markdown file of the member's skill, verbatim, under its own path."""
    return f"### File `{name}`\n\n{_QUOTE}\n{content.rstrip(chr(10))}\n{_QUOTE}"


def take(member_id: str, files: dict[Path, str], skill_rel: Path) -> tuple[str, dict[Path, str]]:
    """Remove the member's skill from `files`: (its `## <id>` section, the files kept as files by `<id>/<path>`).

    Markdown goes into the section, so the plugin carries fewer files; anything else stays a file.
    """
    own = skill_rel.parent
    parts = [f"## {member_id}", _nested(body_of(files.pop(skill_rel)))]
    kept = {}
    for rel in sorted(r for r in files if own in r.parents):
        inside = rel.relative_to(own)
        if inside.suffix == ".md":
            parts.append(_inlined(inside.as_posix(), files.pop(rel)))
        else:
            kept[Path(member_id) / inside] = files.pop(rel)
    if kept:
        parts.append(f"Its other files, beside this one: {', '.join(f'`{r.as_posix()}`' for r in kept)}.")
    return "\n\n".join(parts) + "\n", kept


def reference(sections: list[str], heading: str) -> str:
    """The whole reference file: what it is, then one section per folded member."""
    return "\n".join([f"# {heading}\n", *sections])
