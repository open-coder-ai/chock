"""`chock doctor [--client X] [--repo .] [--live]`: each client's hooks on each route, PASS/WARN/FAIL with a fix."""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Any

from chock.display import inert
from chock.doctor import armed, checks, live, live_prompt, since
from chock.doctor.targets import plugin_targets, sync_targets
from chock.stop_everywhere import everywhere_line


def _say(line: str) -> None:
    sys.stdout.write(inert(line) + "\n")


_LIVE_HELP = (
    "also run chock's own hook commands, only those byte-equal to what this engine renders and only when "
    "the launcher and runtime are this engine's, as the client's config file writes them, from the repo: pre-tool "
    "once on the first refusing eval case of the first policy they run (it must refuse) and once on "
    f"`{live.HARMLESS}` (it must allow); prompt-submit likewise on a policy's refusing eval prompt and "
    f"`{live_prompt.HARMLESS_PROMPT}`. Any other hook command is counted, never run, and a plugin's are never run. The "
    "installed policies' guard code runs, as it does in `chock check` evals. It starts no client, sends nothing "
    "anywhere and logs nothing. Every target ends with an `armed` row, yes, no or unknown: yes needs these probes "
    "and the heartbeat, which proves the client calls the hook"
)


_SINCE_HELP = (
    "compare today's rows with a saved `chock doctor --json` and print, per target and concern (hooks, permission "
    "mode, sandbox, network rules, tool filters), still applies, stopped or unknown; exit 1 when any is stopped. "
    "A concern no row reads is unknown"
)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="chock doctor", description=__doc__)
    parser.add_argument("--repo", default=".", help="the repository whose `chock sync` hooks to check")
    parser.add_argument("--client", help="one client: an install client id (claude-code) or agent id (claude_code)")
    parser.add_argument("--client-version", help="the client's version, compared with what agentseam witnessed")
    parser.add_argument("--sessions", type=int, default=checks.SESSIONS, help="sessions the heartbeat check covers")
    parser.add_argument("--json", action="store_true", help="one JSON object per target")
    parser.add_argument("--live", action="store_true", help=_LIVE_HELP)
    parser.add_argument("--since", type=Path, metavar="before.json", help=_SINCE_HELP)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    saved = None
    if args.since is not None:
        try:
            saved = since.load(args.since)
        except since.BeforeError as error:
            parser.error(str(error))
    repo = Path(args.repo).resolve()
    stopped = everywhere_line()
    if stopped:
        (sys.stderr if args.json else sys.stdout).write(inert(stopped) + "\n")
    targets = [t for t in (*sync_targets(repo), *plugin_targets()) if args.client in (None, t.client, t.agent)]
    if not targets and saved is None:
        who = f" for {args.client}" if args.client else ""
        _say(f"FAIL  no chock hooks found{who} in {repo} or a client's plugin folder")
        _say("      fix: run `chock sync --repo .` or `chock install --selection <file>`")
        return 1
    failed = False
    today: list[dict[str, Any]] = []
    for target in targets:
        found = checks.run(target, repo, max(1, args.sessions), args.client_version)
        if args.live:
            found += live.run(target, repo)
        verdict, row_armed = armed.answer(found)
        found.append(row_armed)
        failed = failed or any(c.status == checks.FAIL for c in found)
        row = {"client": target.client, "agent": target.agent, "route": target.route, "root": str(target.root)}
        row["armed"] = verdict
        if args.client_version:
            row["client_version"] = args.client_version
        row["checks"] = [asdict(c) for c in found]
        if saved is not None:
            today.append(row)
        else:
            _print_target(target, found, row, as_json=args.json)
    if saved is not None:
        return _report_since(since.compare(saved, today), as_json=args.json)
    return 1 if failed else 0


def _print_target(target: Any, found: list[checks.Check], row: dict[str, Any], *, as_json: bool) -> None:
    if as_json:
        _say(json.dumps(row))
        return
    _say(f"{target.client} [{target.route}] {target.root}")
    for check in found:
        _say(f"  {check.status:4}  {check.name}: {check.detail}")
        if check.fix and check.status != checks.PASS:
            _say(f"        fix: {check.fix}")


def _report_since(reports: list[dict[str, Any]], *, as_json: bool) -> int:
    for report in reports:
        if as_json:
            concerns = [asdict(v) for v in report["concerns"]]
            _say(json.dumps({**{k: report[k] for k in ("client", "route", "root", "note")}, "concerns": concerns}))
            continue
        _say(
            f"{report['client']} [{report['route']}] {report['root']}"
            + (f": {report['note']}" if report["note"] else "")
        )
        versions = report.get("versions") or {}
        if versions.get("before") or versions.get("now"):
            _say(
                f"  client version: before {versions.get('before') or 'unrecorded'}, now {versions.get('now') or 'unrecorded'}"
            )
        for v in report["concerns"]:
            _say(f"  {v.verdict:14} {v.concern}: {v.reason}")
    return 1 if since.stopped(reports) else 0
