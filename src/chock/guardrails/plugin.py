"""What every merged plugin carries for its toggle: the hook wrapper, the member list, the skill and self-protection."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

import yaml

from chock.gate.runner import chain, journal
from chock.gate.write_gate import STOP_FLAG
from chock.guardrails import add, chock_bundle_log, choice, memory, session_text, toggle, toggle_state
from chock.plugin.store import SCRIPTS_TEMPLATE
from chock.resources import package_data_dir

_DATA = Path(__file__).resolve().parent / "data"
PROTECT_ID = toggle.PROTECT_ID
SKILL_NAME = "customize-guardrails"
WRAPPER = SCRIPTS_TEMPLATE.format(name="chock_bundle.py")
#: The wrapper's log line and the gate's journal it writes through, beside it: no chock need be installed.
WRAPPER_LOG = SCRIPTS_TEMPLATE.format(name="chock_bundle_log.py")
WRAPPER_STATE = SCRIPTS_TEMPLATE.format(name="chock_bundle_state.py")
WRAPPER_JOURNAL = SCRIPTS_TEMPLATE.format(name="chock_journal.py")
WRAPPER_CHAIN = SCRIPTS_TEMPLATE.format(name="chock_chain.py")
WRAPPER_CHOICE = SCRIPTS_TEMPLATE.format(name="chock_bundle_choice.py")
WRAPPER_MEMORY = SCRIPTS_TEMPLATE.format(name="chock_bundle_memory.py")
WRAPPER_START = SCRIPTS_TEMPLATE.format(name="chock_bundle_start.py")
START_FIELDS = SCRIPTS_TEMPLATE.format(name="chock_bundle_start.json")
HELPER = SCRIPTS_TEMPLATE.format(name=toggle.HELPER_NAME)
_CHAIN_IMPORT = "from .chain import "
_WINDOWS_COPIES = ("commandWindows", "windows")
MEMBERS = SCRIPTS_TEMPLATE.format(name=choice.MEMBERS_NAME)


class WrapError(ValueError):
    """A member's hook command does not run the client's adapter once, so its toggle cannot be wired."""


def protect_dir() -> Path:
    """The built-in self-protection policy every merged plugin carries; never a catalog member, never toggled."""
    return _DATA / PROTECT_ID


def protect_manifest() -> dict[str, Any]:
    return yaml.safe_load((protect_dir() / "manifest.yaml").read_text(encoding="utf-8"))


def _quote(command: str) -> str:
    """How `command` quotes its paths: `"`, or nothing in a quote-free command (cmd.exe on Windows, hook_dir.quote_free)."""
    return '"' if '"' in command else ""


def wrap(command: str, agent: str, bundle: str, member: str) -> str:
    """`command` with the toggle wrapper put in front of the client's adapter, so the member checks its own entry first."""
    if not (toggle.NAME_RE.fullmatch(bundle) and toggle.NAME_RE.fullmatch(member)):
        msg = f"bundle {bundle!r} and member {member!r} must match {toggle.NAME_RE.pattern} to sit in a hook command"
        raise WrapError(msg)
    adapter = re.escape(SCRIPTS_TEMPLATE.format(name=f"{agent}.py"))
    q = _quote(command)
    pattern = re.compile(rf'{q}([^"\s]*){adapter}{q}(?= --(?:guard|gate) )')
    found = pattern.findall(command)
    if len(found) != 1:
        msg = f"hook command for {member} runs the {agent} adapter {len(found)} times, not once: {command!r}"
        raise WrapError(msg)
    return pattern.sub(
        lambda m: f"{q}{m.group(1)}{WRAPPER}{q} --bundle {bundle} --member {member} {m.group(0)}", command
    )


def wrap_doc(doc: Any, agent: str, bundle: str, member: str) -> Any:
    """A hooks document with every command wrapped for `member`."""
    if isinstance(doc, dict):
        return {
            k: wrap(v, agent, bundle, member)
            if k == "command" and isinstance(v, str)
            else wrap_doc(v, agent, bundle, member)
            for k, v in doc.items()
        }
    return [wrap_doc(v, agent, bundle, member) for v in doc] if isinstance(doc, list) else doc


def verify_at_stop(doc: Any, agent: str) -> Any:
    """The built-in protection's hooks with its Stop gate run as the turn-end check of the toggle files' records.

    The adapter keeps its `--gate ... --stop` arguments, so an unreadable Stop payload is still refused in its grammar.
    """
    adapter = re.escape(SCRIPTS_TEMPLATE.format(name=f"{agent}.py"))

    def swap(command: str) -> str:
        q = _quote(command)
        pattern = re.compile(rf'{q}([^"\s]*)({adapter}{q} --gate {q}[^"]*{q} {re.escape(STOP_FLAG)})$')
        return pattern.sub(
            lambda m: f"{q}{m.group(1)}{WRAPPER}{q} {toggle.VERIFY} {q}{m.group(1)}{m.group(2)}", command
        )

    if isinstance(doc, dict):
        return {
            k: swap(v) if k == "command" and isinstance(v, str) else verify_at_stop(v, agent) for k, v in doc.items()
        }
    return [verify_at_stop(v, agent) for v in doc] if isinstance(doc, list) else doc


def at_session_start(doc: Any, agent: str) -> Any:
    """The session-start heartbeat run through the toggle wrapper, which binds the session and lists what is off.

    A heartbeat command is the launcher and the adapter with no flags, so the adapter is the command's last word.
    A Windows copy of it is dropped: a client takes it instead of `command`, past the wrapper.
    """
    adapter = re.escape(SCRIPTS_TEMPLATE.format(name=f"{agent}.py"))

    def swap(command: str) -> str:
        q = _quote(command)
        pattern = re.compile(rf'{q}([^"\s]*)({adapter}{q})$')
        return pattern.sub(
            lambda m: f"{q}{m.group(1)}{WRAPPER}{q} {toggle.SESSION_START} {q}{m.group(1)}{m.group(2)}", command
        )

    if isinstance(doc, dict):
        return {
            k: swap(v) if k == "command" and isinstance(v, str) else at_session_start(v, agent)
            for k, v in doc.items()
            if k not in _WINDOWS_COPIES
        }
    return [at_session_start(v, agent) for v in doc] if isinstance(doc, list) else doc


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("|", "\\|")


def skill(
    bundle: str, rows: list[tuple[str, str]], recommended: frozenset[str] = frozenset(), *, picked: bool = False
) -> str:
    """The bundle's own "customize guardrails" skill, listing each member, its label and whether it is recommended."""
    said = json.loads((_DATA / SKILL_NAME / "words.json").read_text(encoding="utf-8"))
    words = said["picked" if picked else "chosen"]
    table = "\n".join(
        f"| `{policy_id}` | {_cell(label)} | {'yes' if policy_id in recommended else ''} |" for policy_id, label in rows
    )
    template = (_DATA / SKILL_NAME / "SKILL.md.tmpl").read_text(encoding="utf-8")
    for name, text in words.items():
        template = template.replace(f"__{name}__", text)
    return template.replace("__MEMBERS__", table).replace("__BUNDLE__", bundle)


def wrapper_journal() -> str:
    """The gate's journal as the wrapper carries it: beside `chock_chain.py`, not inside the chock package."""
    text = Path(journal.__file__).read_text(encoding="utf-8")
    if _CHAIN_IMPORT not in text:
        msg = f"the journal no longer imports its chain as {_CHAIN_IMPORT!r}: the wrapper's copy would not run"
        raise WrapError(msg)
    return text.replace(_CHAIN_IMPORT, "from chock_chain import ")


def _plugin_folders() -> list[str]:
    """Where `chock install` puts each client's merged plugins, so the helper can see an older one beside it."""
    text = package_data_dir("chock.install", "data").joinpath("install.json").read_text(encoding="utf-8")
    return sorted(
        f"{c['dest']}/{c['format']}" if c["layout"] == "marketplace" else c["dest"]
        for c in json.loads(text)["clients"].values()
    )


def files(
    bundle: str,
    rows: list[tuple[str, str]],
    skill_template: str,
    recommended: frozenset[str] = frozenset(),
    *,
    picked: bool = False,
) -> dict[Path, str]:
    """The wrapper, the helper, the member list `chock bundle status` reads, and the skill, by path inside the plugin."""
    members = {
        "bundle": bundle,
        "default": choice.OFF_BY_DEFAULT,
        **({"picked": True} if picked else {}),
        "plugin_folders": _plugin_folders(),
        "members": [{"id": i, "label": label, "recommended": i in recommended} for i, label in rows],
    }
    return {
        Path(WRAPPER): Path(toggle.__file__).read_text(encoding="utf-8"),
        Path(WRAPPER_CHOICE): Path(choice.__file__).read_text(encoding="utf-8"),
        Path(WRAPPER_MEMORY): Path(memory.__file__).read_text(encoding="utf-8"),
        Path(HELPER): Path(add.__file__).read_text(encoding="utf-8"),
        Path(WRAPPER_START): Path(session_text.__file__).read_text(encoding="utf-8"),
        Path(START_FIELDS): (_DATA / "session-start.json").read_text(encoding="utf-8"),
        Path(WRAPPER_LOG): Path(chock_bundle_log.__file__).read_text(encoding="utf-8"),
        Path(WRAPPER_STATE): Path(toggle_state.__file__).read_text(encoding="utf-8"),
        Path(WRAPPER_JOURNAL): wrapper_journal(),
        Path(WRAPPER_CHAIN): Path(chain.__file__).read_text(encoding="utf-8"),
        Path(MEMBERS): json.dumps(members, indent=2) + "\n",
        Path(skill_template.format(name=SKILL_NAME)): skill(bundle, rows, recommended, picked=picked),
    }
