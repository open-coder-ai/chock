"""W1-C: `chock doctor --since before.json` says per concern still applies, stopped or unknown."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_doctor import AGENT, CLIENT, _sync_repo, home  # noqa: F401  (home is a fixture)

from chock.doctor import cli, since
from chock.doctor.live import ALLOWS, REFUSES
from chock.hooks import launch

HOOK_ROWS = ("hooks", "launcher", "engine")
UNREAD = ("permission mode", "sandbox", "network rules")


def _row(status: str, name: str) -> dict:
    return {"status": status, "name": name, "detail": "", "fix": ""}


def _target(statuses: dict[str, str], *, root: str = "/r", version: str | None = None) -> dict:
    target = {"client": CLIENT, "agent": AGENT, "route": "sync", "root": root, "armed": "no"}
    target["checks"] = [_row(s, n) for n, s in statuses.items()]
    if version:
        target["client_version"] = version
    return target


def _verdicts(before: dict, now: dict | None) -> dict[str, since.Verdict]:
    [report] = since.compare([before], [now] if now else [])
    return {v.concern: v for v in report["concerns"]}


def _all(status: str) -> dict[str, str]:
    return {n: status for n in (*HOOK_ROWS, REFUSES, ALLOWS)}


@pytest.mark.parametrize(
    ("concern", "rows"),
    [("hooks", HOOK_ROWS), ("tool filters", (REFUSES, ALLOWS))],
)
def test_a_read_concern_has_all_three_verdicts(concern, rows):
    good = _target(_all("PASS"))
    assert _verdicts(good, _target(_all("PASS")))[concern].verdict == since.APPLIES
    broken = _all("PASS") | {rows[0]: "FAIL"}
    assert _verdicts(good, _target(broken))[concern].verdict == since.STOPPED
    gone = {n: s for n, s in _all("PASS").items() if n != rows[0]}
    stopped = _verdicts(good, _target(gone))[concern]
    assert stopped.verdict == since.STOPPED
    assert "missing" in stopped.reason
    warned = _all("PASS") | {rows[0]: "WARN"}
    assert _verdicts(good, _target(warned))[concern].verdict == since.UNKNOWN
    assert _verdicts(_target(_all("FAIL")), _target(_all("FAIL")))[concern].verdict == since.UNKNOWN


@pytest.mark.parametrize("concern", UNREAD)
def test_a_concern_no_row_reads_is_unknown_even_when_every_row_fails(concern):
    for now in (_target(_all("PASS")), _target(_all("FAIL"))):
        found = _verdicts(_target(_all("PASS")), now)[concern]
        assert found.verdict == since.UNKNOWN
        assert found.reason == f"chock does not read {concern} for {CLIENT}"


def test_tool_filters_are_unknown_when_live_was_not_run():
    plain = _target({n: "PASS" for n in HOOK_ROWS})
    found = _verdicts(plain, plain)["tool filters"]
    assert found.verdict == since.UNKNOWN
    assert "--live" in found.reason


def test_a_missing_target_stops_what_was_pass_and_a_new_target_has_no_verdict():
    before = _target(_all("PASS"), root="/old")
    [gone] = since.compare([before], [])
    assert gone["note"].startswith("target is gone")
    assert {v.concern: v.verdict for v in gone["concerns"]}["hooks"] == since.STOPPED
    reports = since.compare([before], [_target(_all("PASS"), root="/old"), _target(_all("PASS"), root="/new")])
    assert [r["note"] for r in reports] == ["", "new since before.json"]
    assert reports[1]["concerns"] == []


def test_a_moved_repo_pairs_the_lone_target_of_the_same_client_and_route():
    [report] = since.compare([_target(_all("PASS"), root="/a")], [_target(_all("PASS"), root="/b")])
    assert report["note"] == ""
    assert {v.concern: v.verdict for v in report["concerns"]}["hooks"] == since.APPLIES


@pytest.mark.parametrize(
    "content",
    [
        "not json\n",
        "[1, 2]\n",
        '{"client": "x"}\n',
        "",
        json.dumps({"client": "c", "agent": "a", "route": "r", "root": "/", "checks": "no"}),
    ],
)
def test_a_file_that_is_not_doctor_json_is_a_usage_error_naming_it(tmp_path, capsys, content):
    saved = tmp_path / "before.json"
    saved.write_text(content, encoding="utf-8")
    with pytest.raises(SystemExit) as stop:
        cli.main(["--repo", str(tmp_path), "--since", str(saved)])
    assert stop.value.code == 2
    assert str(saved) in capsys.readouterr().err


def test_a_missing_before_file_is_a_usage_error_naming_it(tmp_path, capsys):
    with pytest.raises(SystemExit) as stop:
        cli.main(["--repo", str(tmp_path), "--since", str(tmp_path / "nope.json")])
    assert stop.value.code == 2
    assert "nope.json" in capsys.readouterr().err


def _save(tmp_path: Path, repo: Path, capsys, *extra: str) -> Path:
    cli.main(["--repo", str(repo), "--json", *extra])
    saved = tmp_path / "before.json"
    saved.write_text(capsys.readouterr().out, encoding="utf-8")
    return saved


def test_end_to_end_unchanged_repo_exits_zero_and_names_each_concern(tmp_path, home, capsys):  # noqa: F811
    repo = _sync_repo(tmp_path)
    saved = _save(tmp_path, repo, capsys, "--client-version", "1.0.0")
    assert cli.main(["--repo", str(repo), "--since", str(saved), "--client-version", "1.1.0"]) == 0
    out = capsys.readouterr().out
    assert "client version: before 1.0.0, now 1.1.0" in out
    assert "still applies  hooks" in out
    for concern in UNREAD:
        assert f"unknown        {concern}: chock does not read {concern} for {AGENT}" in out


def test_end_to_end_a_hook_that_stopped_exits_one(tmp_path, home, capsys):  # noqa: F811
    repo = _sync_repo(tmp_path)
    saved = _save(tmp_path, repo, capsys)
    (repo / launch.LAUNCHER_REL).unlink()
    assert cli.main(["--repo", str(repo), "--since", str(saved)]) == 1
    out = capsys.readouterr().out
    assert "stopped        hooks: launcher was PASS, now FAIL" in out
    assert "before unrecorded" not in out


def test_since_json_prints_one_object_per_target(tmp_path, home, capsys):  # noqa: F811
    repo = _sync_repo(tmp_path)
    saved = _save(tmp_path, repo, capsys)
    assert cli.main(["--repo", str(repo), "--since", str(saved), "--json"]) == 0
    [report] = [json.loads(line) for line in capsys.readouterr().out.splitlines()]
    assert {c["concern"]: c["verdict"] for c in report["concerns"]}["hooks"] == since.APPLIES
