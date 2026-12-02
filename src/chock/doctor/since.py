"""`chock doctor --since before.json`: per target and concern, does what chock relied on before still apply?"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from chock.doctor.checks import FAIL, PASS
from chock.doctor.live import ALLOWS, REFUSES
from chock.doctor.live_prompt import PROMPT_ALLOWS, PROMPT_LIVE, PROMPT_REFUSES

APPLIES, STOPPED, UNKNOWN = "still applies", "stopped", "unknown"
#: Concern -> the doctor rows that read it today. An empty tuple: no row reads it.
LIVE_ROWS = (REFUSES, ALLOWS, PROMPT_REFUSES, PROMPT_ALLOWS)
#: Each live family: its rows and the one row that says why they are absent (`live`, `live: prompt submit`).
_FAMILIES = (((REFUSES, ALLOWS), "live"), ((PROMPT_REFUSES, PROMPT_ALLOWS), PROMPT_LIVE))
CONCERNS: dict[str, tuple[str, ...]] = {
    "hooks": ("hooks", "launcher", "python", "engine", *LIVE_ROWS),
    "permission mode": (),
    "sandbox": (),
    "network rules": (),
    "tool filters": (),
}
_KEYS = ("client", "agent", "route", "root", "checks")


class BeforeError(ValueError):
    """The saved file is not `chock doctor --json` output."""

    def __init__(self, path: Path, why: str) -> None:
        super().__init__(f"{path}: {why}")


@dataclass(frozen=True)
class Verdict:
    concern: str
    verdict: str
    reason: str


def load(path: Path) -> list[dict[str, Any]]:
    """The saved targets, one JSON object per line; raises BeforeError naming the file."""
    try:
        lines = [ln for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    except (OSError, UnicodeDecodeError) as error:
        raise BeforeError(path, f"cannot read it ({error.__class__.__name__})") from error
    found = []
    for number, line in enumerate(lines, 1):
        try:
            row = json.loads(line)
        except ValueError as error:
            raise BeforeError(path, f"line {number} is not JSON; save `chock doctor --json` output") from error
        if not isinstance(row, dict) or any(k not in row for k in _KEYS) or not _rows(row):
            raise BeforeError(path, f"line {number} is not a doctor target (needs {', '.join(_KEYS)})")
        found.append(row)
    if not found:
        raise BeforeError(path, "it holds no doctor target; save `chock doctor --json` output")
    return found


def _rows(target: dict[str, Any]) -> dict[str, dict[str, Any]] | None:
    checks = target.get("checks")
    if not isinstance(checks, list) or not all(isinstance(c, dict) and isinstance(c.get("name"), str) for c in checks):
        return None
    return {c["name"]: c for c in checks}


def _unrun(names: tuple[str, ...], now: dict[str, dict[str, Any]], *, target_here: bool) -> tuple[list[str], str]:
    """The live rows today's run did not produce because its live check did not run, and why."""
    skipped, why = [], "run doctor --live on both sides"
    for rows, gate in _FAMILIES:
        row = now.get(gate, {})
        ran = any(n in now for n in rows) or row.get("status") == FAIL
        if target_here and not ran:
            skipped += [n for n in rows if n in names]
            if str(row.get("detail", "")).startswith("skipped"):
                why = f"live check skipped today: {str(row['detail']).removeprefix('skipped (').removesuffix(')')}"
    return skipped, why


def _judge(
    concern: str, client: str, before: dict[str, dict[str, Any]], now: dict[str, dict[str, Any]], *, target_here: bool
) -> Verdict:
    names = CONCERNS[concern]
    if not names:
        return Verdict(concern, UNKNOWN, f"chock does not read {concern} for {client}")
    skipped, why = _unrun(names, now, target_here=target_here)
    was = [n for n in names if n not in skipped and before.get(n, {}).get("status") == PASS]
    if not was:
        return Verdict(concern, UNKNOWN, f"no {concern} row was PASS in before.json for {client}")
    gone = [
        f"{n} was PASS, now {now[n]['status'] if n in now else 'missing'}"
        for n in was
        if now.get(n, {}).get("status", FAIL) == FAIL
    ]
    if gone:
        return Verdict(concern, STOPPED, "; ".join(gone))
    soft = [f"{n} is now {now[n]['status']}" for n in was if now[n]["status"] != PASS]
    if soft:
        return Verdict(concern, UNKNOWN, "; ".join(soft))
    held = [n for n in skipped if before.get(n, {}).get("status") == PASS]
    note = f"; live rows not compared: {why}" if held else ""
    return Verdict(concern, APPLIES, ", ".join(was) + " still PASS" + note)


def _pair(
    saved: list[dict[str, Any]], today: list[dict[str, Any]]
) -> list[tuple[dict[str, Any] | None, dict[str, Any] | None]]:
    """(before, today) per target: same client, route and root; else the lone leftover of the same client and route."""
    left = list(today)
    pairs: list[tuple[dict[str, Any] | None, dict[str, Any] | None]] = []
    rest = []
    for old in saved:
        same = next(
            (t for t in left if (t["client"], t["route"], t["root"]) == (old["client"], old["route"], old["root"])),
            None,
        )
        if same is None:
            rest.append(old)
        else:
            left.remove(same)
            pairs.append((old, same))
    for old in rest:
        like = [t for t in left if (t["client"], t["route"]) == (old["client"], old["route"])]
        siblings = [o for o in rest if (o["client"], o["route"]) == (old["client"], old["route"])]
        if len(like) == 1 and len(siblings) == 1:
            left.remove(like[0])
            pairs.append((old, like[0]))
        else:
            pairs.append((old, None))
    pairs.extend((None, t) for t in left)
    return pairs


def compare(saved: list[dict[str, Any]], today: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One report per target seen on either side: its versions and a Verdict per concern."""
    reports = []
    for old, new in _pair(saved, today):
        if old is None:
            lead = new or {}
            reports.append(
                {
                    "client": lead["client"],
                    "route": lead["route"],
                    "root": lead["root"],
                    "note": "new since before.json",
                    "concerns": [],
                }
            )
            continue
        before = _rows(old) or {}
        now = (_rows(new) or {}) if new is not None else {}
        verdicts = [_judge(c, old["client"], before, now, target_here=new is not None) for c in CONCERNS]
        note = "" if new is not None else "target is gone: every row reads missing"
        versions = {"before": old.get("client_version"), "now": (new or {}).get("client_version")}
        reports.append(
            {
                "client": old["client"],
                "route": old["route"],
                "root": old["root"],
                "note": note,
                "versions": versions,
                "concerns": verdicts,
            }
        )
    return reports


def stopped(reports: list[dict[str, Any]]) -> bool:
    return any(v.verdict == STOPPED for r in reports for v in r["concerns"])
