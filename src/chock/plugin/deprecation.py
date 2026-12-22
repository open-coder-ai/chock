"""Mark the published per-policy plugins deprecated: in every description, and at session start where it is seen."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agentseam import packaging

from chock.compile.emitters.in_agent_hooks import hook_entry

_DATA = Path(__file__).resolve().parent / "data"

NOTICE_REL = "notice/notice.sh"

_SESSION_START = "SessionStart"
_STARTS = "startup|resume"

#: git's sh runs the script under bash, PowerShell and cmd.exe alike; a missing one is not a failure.
_COMMAND = "git -c 'alias.chock-note=!set -f; IFS=; test -f $1 || exit 0; sh' chock-note \"__SCRIPT__\""


def _data() -> dict[str, Any]:
    return json.loads((_DATA / "deprecation.json").read_text(encoding="utf-8"))


def replacements() -> dict[str, list[str]]:
    """{published policy id: [the new plugin, the policy to turn on there]} as the notices name them."""
    return _data()["policies"]


def _quoted(value: str) -> str:
    """`value` as a single-quoted sh word the script can splice into a JSON string unescaped."""
    if "'" in value or '"' in value or "\\" in value.replace("\\n", ""):
        msg = f"a notice word may hold no quote, and no backslash but in \\n: {value!r}"
        raise ValueError(msg)
    return f"'{value}'"


def _script(words: dict[str, str], client: str, policy_id: str, group: str, turn_on: str) -> str:
    settings = {"client": client, "name": policy_id, "group": group, "turn_on": turn_on}
    settings.update({f"word_{key.removeprefix('chock-')}": text for key, text in words.items()})
    lines = "\n".join(f"{key}={_quoted(value)}" for key, value in settings.items())
    return (_DATA / "deprecation-notice.sh").read_text(encoding="utf-8").replace("__SETTINGS__", lines)


def _next_patch(version: str) -> str:
    """The version after `version`: a client keeps its installed copy of a plugin whose version did not change."""
    head, dot, patch = version.rpartition(".")
    return f"{head}{dot}{int(patch) + 1}" if patch.isdigit() else version


def mark(files: dict[Path, str], agent: str, policy_id: str, *, manifest_rel: str) -> dict[Path, str]:
    """`files` marked deprecated, or unchanged for a policy that was never a published per-policy plugin."""
    data = _data()
    if policy_id not in data["policies"]:
        return files
    group, turn_on = data["policies"][policy_id]
    out = dict(files)
    manifest = json.loads(out[Path(manifest_rel)])
    lead = data["descriptions"][group].replace("__POLICY__", turn_on)
    manifest["description"] = lead + manifest["description"]
    if "interface" in manifest:
        manifest["interface"]["shortDescription"] = lead.strip()
    if "version" in manifest:
        manifest["version"] = _next_patch(manifest["version"])
    words = data["notice"].get(agent)
    if words is not None:
        _add_notice(out, manifest, agent, _script(words, agent, policy_id, group, turn_on))
    out[Path(manifest_rel)] = json.dumps(manifest, indent=2) + "\n"
    return out


def _add_notice(files: dict[Path, str], manifest: dict[str, Any], agent: str, script: str) -> None:
    """The script, and a session-start entry beside whatever hooks the package already has."""
    hooks_rel = packaging.supports(agent, packaging.HOOKS)
    command = _COMMAND.replace("__SCRIPT__", str(packaging.executable_ref(agent, NOTICE_REL)))
    path = Path(hooks_rel)
    doc = json.loads(files[path]) if path in files else {"hooks": {}}
    doc["hooks"].setdefault(_SESSION_START, []).append(hook_entry(command, matcher=_STARTS))
    files[path] = json.dumps(doc, indent=2) + "\n"
    files[Path(NOTICE_REL)] = script
    # Claude Code finds hooks/hooks.json by itself; Codex reads only what the manifest names.
    if agent == "codex_cli":
        manifest["hooks"] = f"./{hooks_rel}"


def enforces(hooks_path: Path) -> bool:
    """Whether a published hooks file holds anything besides the deprecation notice."""
    if not hooks_path.exists():
        return False
    doc = json.loads(hooks_path.read_text(encoding="utf-8"))
    events = doc.get("hooks", doc)
    if set(events) != {_SESSION_START}:
        return True
    return any(NOTICE_REL not in hook.get("command", "") for entry in events[_SESSION_START] for hook in entry["hooks"])
