"""The hook wrapper every merged plugin carries: each member is off unless a choice file says `on`. Stdlib only.

`.chock/guardrails.json` in the repository, its copy at HEAD and `~/.chock/guardrails.json` are added together
(`choice`). `--bundle <b> --member <id> <adapter> [args...]`: off runs the adapter with no args.
`--verify <adapter>`: a Stop is refused while a member this session saw on is no longer chosen, or a file is invalid.
`--session-start <adapter>`: notes what is on and says it.

This is not a security boundary against an agent running as the person: it can write the files and delete the notes.
"""

from __future__ import annotations

import importlib.util
import io
import json
import runpy
import sys
from pathlib import Path

try:  # beside this wrapper in a merged plugin; inside the chock package everywhere else
    import chock_bundle_choice as choice
    import chock_bundle_memory as memory
    import chock_bundle_state as ts
    from chock_bundle_log import log_off
except ImportError:
    from chock.guardrails import choice, memory
    from chock.guardrails import toggle_state as ts
    from chock.guardrails.chock_bundle_log import log_off

PROTECT_ID, ToggleError = ts.PROTECT_ID, ts.ToggleError
NAME_RE, OFF, ON, STATES, VERSION = ts.NAME_RE, ts.OFF, ts.ON, ts.STATES, ts.VERSION
digest, drift, has_off, parse, read = ts.digest, ts.drift, ts.has_off, ts.parse, ts.read
DELETED, DRIFTED = ts.DELETED, ts.DRIFTED
record_path, recorded, session_id = ts.record_path, ts.recorded, ts.session_id
FILENAME, repo_root, scopes, user_path = choice.FILENAME, choice.repo_root, choice.scopes, choice.user_path

REPO, USER = "repo", "user"
HELPER_NAME = "chock_on.py"
_ARGC = 5
VERIFY = "--verify"
MEMBERS_FLAG = "--members"
SESSION_START = "--session-start"
SOURCE_COMPACT = "compact"
_VERDICT_DENY = "deny"
_BLOCKING_EXIT = 2  # the launcher's refusal too: the wrapper speaks no client's dialect
_BAD = "a choice file is invalid, so the recommended guardrails and whatever was already chosen are on: "
_NO_LIST = "the plugin's member list is damaged or cannot be read, so every guardrail is on"
_NO_HEAD = "git could not read HEAD's copy, so what was committed may be missing: "
_ALL_ON = (
    ": every guardrail is on because of it. Fix the folder's permissions, or delete that one file to clear this "
    "session's memory"
)
_NO_ID = (
    "chock: this client sends no session id, so nothing is remembered: a removal from your own file counts at once."
)
_KEPT = "sessions already started, resumed ones included, keep it on until they end"
_NO_TEXT = "the session-start text could not be built"
PICKED = (
    "chock: this plugin's guardrails are on because they were picked when it was built; a person switches one off with "
    "`chock bundle off <policy-id>` in their own shell."
)
_TURN_ON = "To turn one on again, a person runs `chock bundle on <policy-id>` in their own shell."


def _members() -> choice.Listing:
    return choice.listing(Path(__file__).with_name(choice.MEMBERS_NAME))


def _wheres(payload: bytes) -> list[Path]:
    """Where the agent works: `cwd` (goose: `working_dir`), then each workspace root (Cursor's `/C:/x` is `C:/x`)."""
    try:
        raw = json.loads(payload.decode("utf-8-sig"))
        roots = [r for k in ("workspace_roots", "workspacePaths") if isinstance(raw.get(k), list) for r in raw[k]]
        named = [raw.get("cwd") or raw.get("working_dir"), *roots]
    except Exception:  # noqa: BLE001 -- an unreadable payload is the adapter's to refuse
        named = []
    folders = [t[1:] if t[:1] == "/" and t[2:3] == ":" and t[1:2].isalpha() else t for t in named if isinstance(t, str)]
    return [Path(folder) for folder in folders if folder] or [Path.cwd()]


def _adapter(path: str):
    """The client's adapter loaded as a module, its `main` not yet run."""
    spec = importlib.util.spec_from_file_location("chock_adapter", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load the adapter at {path}"
        raise SystemExit(msg)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _removed(wheres: list[Path], session: str) -> list[str]:
    """What a turn end refuses: a member seen on that no file chooses now, and every invalid file."""
    try:
        members = _members()
    except Exception:  # noqa: BLE001 -- every member is on then, so nothing was removed
        return []
    found = choice.chosen(wheres, members)
    lines = [*found.bad]
    try:
        seen = memory.held(session, members)
    except memory.NoteError:
        seen = set()  # `effective` says why
    _on, trouble = memory.effective(found, members, session, fresh=False)
    if trouble:
        lines.append(f"{trouble}{_ALL_ON}")
    gone = sorted(seen - found.on)
    return lines + ([f"no longer chosen: {', '.join(gone)}; {_KEPT}"] if gone else [])


def verify(argv: list[str], payload: bytes) -> None:
    """Turn-end check: the adapter (`argv`: it, `--gate <gate> --stop`) refuses a Stop after a removal."""
    adapter, gate = _adapter(argv[0]), Path(argv[argv.index("--gate") + 1])
    wheres, session = _wheres(payload), session_id(payload)
    ledger = next((root for root in map(repo_root, wheres) if root), wheres[0])
    refuse = adapter.handle  # an entry whose shared runtime failed to load refuses every event itself

    def handle(event):
        if getattr(adapter, "_CHOCK_RUNTIME_FAULT", None) is not None:
            return refuse(event)
        lines = _removed(wheres, session) if getattr(event, "event", "") == "stop" else []
        refusal = (
            f"chock: a guardrail choice was removed or cannot be read: {'; '.join(lines)}. Tell the person. Only a "
            "person removes a guardrail (`chock bundle off <policy-id>`); the agent does not repair the file."
        )
        decision = adapter.settle_stop(event, ledger, gate, (_VERDICT_DENY, refusal), {}) if lines else None
        return adapter._spoken(decision) if decision else None

    adapter.handle = handle
    sys.argv = list(argv)
    adapter.main()


def _picked_lines(members: choice.Listing, on: set[str], found: choice.Choice) -> list[str]:
    """What a picked plugin's session start adds: why they are on, and every `off` there is."""
    off = [f"{member} ({found.offs.get(member)})" for member in sorted(set(members.ids) - on)]
    over = [f"{member} (off in {path})" for member, path in found.overridden]
    lines = [PICKED]
    if off:
        lines.append(f"chock: switched off: {', '.join(off)}.")
    if over:
        lines.append(f"chock: on although a file says off, because another says on: {', '.join(over)}.")
    if found.unread:
        lines.append(f"chock: an off could not be read from git, so these stay on: {', '.join(sorted(found.unread))}.")
    return lines


def notice(members: choice.Listing, on: set[str], found: choice.Choice, trouble: str | None = None) -> str:
    """The session-start text: always what is on; the offer of the recommended set while nothing is."""
    lines = [f"chock: {_BAD}{'; '.join(found.bad)}."] if found.bad else []
    remembered = sorted(on - found.on - found.forced)
    if trouble:
        lines.append(f"chock: {trouble}{_ALL_ON}.")
    elif remembered:
        lines.append(f"chock: on only because this session saw it on earlier: {', '.join(remembered)}; {_KEPT}.")
    if found.failed:
        lines.append(f"chock: {_NO_HEAD}{'; '.join(found.failed)}.")
    if found.unknown:
        lines.append(
            f"chock: {found.unknown} entries in the choice files name no member of this plugin, so it ignores them."
        )
    if found.uncommitted:
        lines.append(f"chock: on until the removal is committed: {', '.join(sorted(found.uncommitted))}.")
    if members.picked:
        lines += _picked_lines(members, on, found)
    total = len(members.ids)
    if on:
        lines.append(f"chock: {len(on)} of {total} guardrails on: {', '.join(sorted(on))}.")
        return "\n".join(lines)
    lines.append(f"chock: 0 of {total} guardrails on. None of this plugin's guardrails is checking this session.")
    helper = f'"{sys.executable}" "{Path(__file__).with_name(HELPER_NAME)}"'
    if members.picked:  # the helper leaves an `off` alone, so it has nothing to offer
        lines.append(_TURN_ON)
    elif members.recommended:
        lines.append(f"Recommended set ({len(members.recommended)}): {', '.join(members.recommended)}.")
        lines.append(
            f'To turn it on in one step, say "turn on the chock recommended set"; the agent runs: {helper} --recommended'
        )
    else:
        lines.append(f"To turn one on, name it; the agent runs: {helper} <policy-id>")
    return "\n".join(lines)


def _session_text():
    """Loaded at session start only, so that a fault in it never reaches a member's check."""
    try:
        import chock_bundle_start as module  # noqa: PLC0415 -- see the docstring
    except ImportError:
        from chock.guardrails import session_text as module  # noqa: PLC0415
    return module


def _said(speech, wheres: list[Path], session: str, *, fresh: bool) -> tuple[str, str | None]:
    """The agent's session-start text, and the person's sentence when the members could be listed."""
    try:
        members = _members()
        found = choice.chosen(wheres, members)
        on, trouble = memory.effective(found, members, session, fresh=fresh)
    except Exception as exc:  # noqa: BLE001 -- the member checks keep every member on, and this says why
        return f"chock: {_NO_LIST} ({type(exc).__name__}).", None
    said = notice(members, on, found, trouble)
    offer = bool(members.recommended) and not members.picked
    person = speech.person_line(len(on), len(members.ids), recommended=offer)
    return f"{said}\n{_NO_ID}" if session == ts.SESSION_UNKNOWN else said, person


def start(argv: list[str], payload: bytes) -> None:
    """Session start: the adapter (`argv`: it) logs its heartbeat; the session notes what is on and is told.

    The text leaves in the client's documented field (`session_text`): most adapters drop a session start's context.
    """
    adapter, wheres, session = _adapter(argv[0]), _wheres(payload), session_id(payload)
    heartbeat, respond = adapter.handle, adapter.respond
    fresh = ts.document(payload).get("source") != SOURCE_COMPACT  # a compaction continues the session it is in
    spoken: list[str] = []

    def handle(event):
        decision = heartbeat(event)
        if decision is not None or getattr(event, "event", "") != "session_start":
            return decision
        try:
            speech = _session_text()
            text, person = _said(speech, wheres, session, fresh=fresh)
            found = speech.fields(adapter.AGENT)
            if found:
                spoken.append(speech.body(found, text, person))
        except Exception as exc:  # noqa: BLE001 -- a session start says nothing rather than refusing
            sys.stderr.write(f"chock: {_NO_TEXT} ({type(exc).__name__}).\n")
            return None
        return adapter.Decision.allow(context=text)

    adapter.handle = handle
    adapter.respond = lambda decision, event: (spoken[0], 0) if spoken else respond(decision, event)
    sys.argv = list(argv)
    adapter.main()


def wrapped(argv: list[str], payload: bytes) -> list[str]:
    """The adapter argv this member runs with: its own when on, none when off. Any doubt about the list is on."""
    many = argv[2:3] == [MEMBERS_FLAG]
    if len(argv) < _ARGC - many or argv[0] != "--bundle" or argv[2] not in ("--member", MEMBERS_FLAG):
        msg = "usage: chock_bundle.py --bundle <name> (--member <id> | --members) <adapter> [args...]"
        raise SystemExit(msg)
    bundle, member, adapter, rest = argv[1], None if many else argv[3], argv[4 - many], argv[5 - many :]
    off: set[str] = set()
    offs: dict[str, Path] = {}
    try:
        members = _members()
        found = choice.chosen(_wheres(payload), members)
        on, trouble = memory.effective(found, members, session_id(payload), fresh=False)
        off, offs = set(members.ids) - on, found.offs
        if trouble:
            sys.stderr.write(f"chock: {trouble}{_ALL_ON}\n")
        for line in found.bad:
            sys.stderr.write(f"chock: {_BAD}{line}\n")
        for line in found.failed:
            sys.stderr.write(f"chock: {_NO_HEAD}{line}\n")
    except Exception as exc:  # noqa: BLE001 -- a lookup that fails switches nothing off
        sys.stderr.write(f"chock: {_NO_LIST}: {exc}\n")
    if many:
        named = ts.off_in_index({bundle: dict.fromkeys(off, OFF)}, bundle, rest)
    else:
        named = [member] if member in off else []
    for name in named:
        if name in offs:  # only a person's own `off` is logged; a member never chosen is the default, not an event
            log_off(offs[name], bundle, name)
    if not many:
        return [adapter] if named else [adapter, *rest]
    return [adapter, *rest, "--off", ",".join(sorted(named))] if named else [adapter, *rest]


def main() -> None:
    """Hook entry: decide on or off, then run the client's adapter in this process on the same payload."""
    mode = sys.argv[1:2]
    try:
        payload = sys.stdin.buffer.read()
        sys.stdin = io.TextIOWrapper(io.BytesIO(payload), encoding="utf-8")
        if sys.argv[1:2] == [VERIFY]:
            verify(sys.argv[2:], payload)
            return
        if sys.argv[1:2] == [SESSION_START]:
            start(sys.argv[2:], payload)
            return
        sys.argv = wrapped(sys.argv[1:], payload)
        runpy.run_path(sys.argv[0], run_name="__main__")
    except (Exception, SystemExit) as exc:  # the adapter answers its own faults; these never answered
        if isinstance(exc, SystemExit) and isinstance(exc.code, (int, type(None))):
            raise
        if mode == [SESSION_START]:  # nothing is being judged, so there is nothing to refuse
            sys.stderr.write(f"chock: {_NO_TEXT} ({type(exc).__name__}).\n")
            return
        sys.stderr.write(f"chock: the guardrails wrapper failed ({type(exc).__name__}: {exc}), so it refuses.\n")
        sys.exit(_BLOCKING_EXIT)


if __name__ == "__main__":
    main()
