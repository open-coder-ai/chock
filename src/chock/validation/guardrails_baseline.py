"""A guardrails member switched off in the repo's `.chock/guardrails.json` against the base: a loosening.

The file is read with the runtime's own parser (`chock.guardrails.toggle`), so the check and the hook agree. A
member loses when the base's `on` is gone (a plugin's members are off unless chosen) or when an `off` appears (an
older plugin's are on unless switched). Deleting a committed file is a loosening too, whatever the base said.
"""

from __future__ import annotations

from pathlib import Path

from chock.guardrails import toggle
from chock.guardrails.installed import installed
from chock.validation.report import Finding, Report
from chock.validation.selection_baseline import Kind, SelectionInvalidError
from chock.validation.selection_source import NOT_COMPARED, selection_text

GUARDRAILS = Kind(
    toggle.FILENAME,
    frozenset({toggle.VERSION}),
    frozenset(toggle.STATES),
    toggle.ON,
    verdict_ends_rules=False,
    lenient=False,
    fallback="deleting the repo file removes what it turns on, and hands an older plugin's switches to ~/.chock",
)
_CATEGORY = "policy_baseline"


def _toggles(text: str | None) -> dict[str, dict[str, str]]:
    """What the runtime reads from `text`: no file, or an invalid one, switches nothing off."""
    if text is None:
        return {}
    try:
        return toggle.parse(text)
    except toggle.ToggleError:
        return {}


def switched_off(base_text: str | None, head_text: str | None, older: frozenset[str] | set = frozenset()) -> list[str]:
    """Each member the head switches off that the base did not, as `<bundle>/<policy-id>: on -> off`.

    A bundle in `older` reads an absent entry as on, so an `on` that goes away loses nothing there.
    """
    if base_text is not None and head_text is None:
        return [str(GUARDRAILS.fallback)]
    base, head = _toggles(base_text), _toggles(head_text)
    added_off = {
        (bundle, policy_id)
        for bundle, members in head.items()
        for policy_id, state in members.items()
        if state == toggle.OFF and base.get(bundle, {}).get(policy_id) != toggle.OFF
    }
    lost_on = {
        (bundle, policy_id)
        for bundle, members in base.items()
        for policy_id, state in members.items()
        if bundle not in older and state == toggle.ON and head.get(bundle, {}).get(policy_id) != toggle.ON
    }
    return [f"{bundle}/{policy_id}: on -> off" for bundle, policy_id in sorted(added_off | lost_on)]


def _older_bundles() -> set[str]:
    """The names installed here only as older plugins; none where nothing is installed, as in CI."""
    found = installed()
    return {b.name for b in found if not b.off_by_default} - {b.name for b in found if b.off_by_default}


def check_guardrails(repo_root: Path, base: str, report: Report) -> None:
    """One error per member `.chock/guardrails.json` switches off against `base`, or a file that cannot be compared."""
    path = str(Path(repo_root) / GUARDRAILS.filename)
    try:
        found = switched_off(
            selection_text(repo_root, GUARDRAILS, base), selection_text(repo_root, GUARDRAILS, None), _older_bundles()
        )
    except (SelectionInvalidError, OSError, UnicodeDecodeError) as exc:
        report.add(Finding(path, _CATEGORY, "error", f"{exc}{NOT_COMPARED}"))
        return
    for item in found:
        msg = (
            f"{GUARDRAILS.filename}: {item} -- looser than {base}. A guardrail is switched off in a pull request "
            "a human approves, never as a side effect of the change that needed it gone."
        )
        report.add(Finding(path, _CATEGORY, "error", msg))
