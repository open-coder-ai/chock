"""A merged plugin's session-start text, put in the field each client documents. Stdlib only."""

from __future__ import annotations

import json
from pathlib import Path

#: Beside this module in a merged plugin, and under `data/` inside the chock package.
_PLUGIN_NAME, _PACKAGE_NAME = "chock_bundle_start.json", "data/session-start.json"


def fields(agent: str) -> dict | None:
    """Where `agent` reads session-start text, or None for a client the data file does not name."""
    here = Path(__file__)
    found = here.with_name(_PLUGIN_NAME)
    path = found if found.is_file() else here.parent / _PACKAGE_NAME
    return json.loads(path.read_text(encoding="utf-8")).get(agent)


def person_line(on: int, total: int, *, recommended: bool) -> str:
    """The one sentence shown to the person, where the client documents a field for them."""
    offer = " and offer the recommended set" if recommended else ""
    return f"Chock has {on} of {total} guardrails on; the agent can list them{offer}."


def body(found: dict, text: str, person: str | None) -> str:
    """The hook's stdout: `text` for the agent, at `also` too where named, and `person` where `found` has a field."""
    *outer, key = found["context"]
    out: dict = {}
    if outer:
        out[outer[0]] = {"hookEventName": "SessionStart", key: text}
    else:
        out[key] = text
    if "also" in found:  # a second reader of the same plugin; the first one ignores the field
        out[found["also"]] = text
    if person and "person" in found:
        out[found["person"]] = person
    return json.dumps(out)
