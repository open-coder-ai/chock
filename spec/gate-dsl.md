# Gate DSL Reference

For `artifact: hook` policies, and for `artifact: rule` policies that keep their rule text, the gate
is declared under `hook.gate` in `manifest.yaml`. A hook may also carry a `hook.script`
(`spec/script-backed-gates.md`) beside it, provided the two do not both run at one git event.
`chock compile` flattens it into `.chock/compiled/<id>/git-hook/gate.json`.

## `hook.gate` object

| field | required | type | notes |
|-------|----------|------|-------|
| `kind` | yes | string | `content_regex`, `forbidden_ref`, `dependency_allowlist`, `test_integrity`, `script`, or `egress_allowlist` (gateway-only) |
| `on` | yes | list | events: `commit`, `push`, `tool_use`, `tool_call`, `prompt_submit` ([`prompt-submit.md`](prompt-submit.md)). The key must be quoted `"on"` in YAML. |
| `action` | no | string | `block` (default), `ask`, or `warn`: what a violation does, see [Actions](#actions). `verify` is a value of `enforcement`, not of `action`, and is refused |
| `at_ci` | no | string | `block`, the only value, beside `action: ask`: at `ci` a violation (a script's own `ask` included, its `warn` not) fails as a block and is logged as one; a rollout level lowers it as it lowers a block. Needs `commit` in `on` |
| `message` | yes | string | the reason: printed to stderr when the gate blocks, asks or warns |
| `params` | yes | object | kind-specific parameters |
| `outside_repo` | no | list | globs of files outside the repository whose writes this gate may judge (see [Writes outside the repository](#writes-outside-the-repository)); needs `tool_use` in `on` |

## Actions

`action` is what the runner does with a violation. It never changes what counts as one.

| surface | `block` | `ask` | `warn` |
|---------|---------|-------|--------|
| `commit`, `push` | refuse, exit 1 | refuse, exit 1, unless `CHOCK_ALLOW` names the policy and the command is not an agent's (below) | reason on stderr, exit 0 |
| `ci` | fail, exit 1 | `::warning title=chock <id>::<reason>` annotation, exit 0; with `at_ci: block`, fail, exit 1 | the same annotation, exit 0 |
| `tool_use`, at PreToolUse | deny | ask the person: `permissionDecision: ask` with the reason, on vendors that honour an ask; every other vendor denies | allow; Claude Code gets the reason as PreToolUse `additionalContext` (no `permissionDecision`, so the user's own permission prompt is untouched); every other vendor gets stderr and the gate log only, as none has a verified channel |
| `tool_use`, at Stop | block; a re-entered Stop is refused again while findings remain, then warns (`spec/session-log.md`, Stop ledger) | a warning: nobody can be asked at the turn's end | a warning: Claude Code, Codex and VS Code Copilot show the reason to the user as `systemMessage`; never a block |
| mcp-gateway | error to the client | block: a proxy has no person to ask | pass through, reason on stderr |

Every outcome is a record in the gate log: `verdict` is `allow`, `block`, `ask` or `warn`, and an
`ask` a person answered is `allow` with `override: CHOCK_ALLOW`.

**Exit codes of `gate.py run`.** `0` allow (a warn at a git event or ci is an allow), `1` refuse,
`2` the gate could not judge. At the agent events (`--event pre-tool-use|stop`) two more, the
command-guard contract's own: `3` ask and `4` warn, which the vendored runtimes turn into their
vendor's dialect. `gate.py script-verdict --policy <id> --event <hook> --exit 3|4` settles a
script-backed hook's ask or warn the same way (see `spec/script-backed-gates.md`).

**`ask` at a hook.** A hook cannot prompt, so an ask refuses until a person answers out of band:
`CHOCK_ALLOW=<policy-id>[,<policy-id>...]` in the environment of that one command, and the
command is not an agent's. The ids are exact (no wildcard), `CHOCK_ALLOW` overrides nothing but
an `ask` (and `test_integrity`'s deleted files, below), and an agent commit ignores it. A refusal prints the reason, then the override to run.

**Agent commits.** A commit or push is an agent's when `CHOCK_AGENT_COMMIT` is truthy, or
`CLAUDECODE=1`, or `AI_AGENT` is non-empty, or any variable named under `agent_commit_env:` in
`.chock/config.yaml` is non-empty. `CHOCK_AGENT_COMMIT` set to `0`, `false`, `no` or `off` unsets
that one variable and clears no vendor marker (an agent can set it too): a person runs git from
their own shell, which has none. The markers are defaults, not an authenticated identity, and
`CHOCK_ALLOW` is typed as easily; what backs them is the separate guards on an agent's own commands
and review, not the hook. A refused `ask` tells a person the `CHOCK_ALLOW` line to run and tells
an agent to ask the person, naming no override. An agent commit is judged at `agent-commit`: a
waiver it adds is not honoured. Only Claude Code's markers are witnessed (a git hook run by the
Bash tool saw both, `src/chock/data/witnesses.json`, surface `git-hook-env`); Codex, Cursor and
Copilot markers are unverified and are added per repository under `agent_commit_env:`.

```yaml
# .chock/config.yaml
agent_commit_env: [CODEX_SANDBOX, CURSOR_TRACE_ID]   # or a block list of `- NAME` lines
```

The runner is stdlib-only and reads only that key, only as an inline list, one name, or a block
list; anything else names no variable.

**Coverage.** A policy whose only mechanism warns is not credited as enforcing: the gate's
`git-hook`, `ci-gate`, `stop`, `pre-tool-use` and `agent-hooks` surfaces are withheld, so its
grade is what it also ships (an ambient rule reads `advisory`). An `ask` counts: a person decides,
and at a hook that is a refusal until they do. A shell guard shipped beside a warn gate keeps its own
pre-tool credit.

### `kind: content_regex`

| param | required | type | notes |
|-------|----------|------|-------|
| `content_pattern` | yes | string | regex matched against each line or the blob. Every pattern param runs in a child the engine kills after `PATTERN_SECONDS` (10 s per judgement), and the gate then refuses naming itself; `chock validate` and the compile step refuse a pattern whose nested repeats can run into each other (`^(a+)+$`) |
| `scan` | no | string | `added_lines` (default) or `staged_blob` |
| `forbidden_path_regex` | no | string | regex applied to staged file paths |
| `allowlist_pragma` | no | string | regex matched on lines/blobs; matching content is ignored at commit, push and ci. On an agent commit (see [Actions](#actions)), and at `tool_use`, only a waiver already in HEAD is honoured |

**At the mcp-gateway** (when `"on"` includes `tool_use`): the gate is emitted to the
`mcp-gateway` surface and evaluated against each `tools/call` argument string. Only
`content_pattern` applies there; `scan`, `forbidden_path_regex`, and `allowlist_pragma`
are git-diff concepts and are **not** honored by the gateway (the argument is live,
attacker-controlled text with no reviewer, so a match always blocks). A gate with no
`tool_use` in `"on"` is not emitted to the gateway at all.

**In the agent** (`"on"` includes `tool_use`): the gate runs at PreToolUse on a write (the
file as it would be after it) and at Stop (what the turn left on disk). `content_regex`,
`script`, `dependency_allowlist` and `test_integrity` run there; `forbidden_ref` cannot (no branch
in a tool call) and refuses. Each kind reads the change against a baseline: at PreToolUse the file
on disk before the write, at Stop `HEAD` (absent in HEAD: every line is new). `added_lines` is an
edit's own text, else the diff against that baseline, so lines already there -- a whole-file
Write's unchanged lines, an old violation in a touched file -- are never scanned (`scan:
staged_blob` still reads the whole file). `allowlist_pragma` is honoured at `tool_use` only on a
line already in HEAD; a waiver the write or turn adds is not.

### Event `tool_call`: a gate by tool name

`"on": [tool_call]` runs the gate at **PreToolUse for any tool**, chosen by tool name. It needs
`params.tools`: a list of globs over the tool's name (`*` any run, `?` one character, names
case-sensitive and matched whole): `mcp__Firecrawl__*`, `WebFetch`, `mcp__*`. Only `content_regex`
and `script` can judge a call (a call carries no file and no branch); `chock check` refuses the
others, a `tool_call` gate with no `tools`, and `tools` without `tool_call`. A script speaks the
same exit codes as at every other event (`0` allow, `1` block, `3` ask, `4` warn), and the gate's
`action` is a ceiling on what it and any refusal can do, as in [Actions](#actions).

| kind | reads | verdict |
|------|-------|---------|
| `content_regex` | `content_pattern` searched in the tool input serialised as JSON (sorted keys, non-ASCII kept). `scan`, `forbidden_path_regex` and `allowlist_pragma` do not apply, and no waiver is honoured: the input is live text | a match blocks, with the gate's `message` |
| `script` | JSON on stdin: `{"event": "tool_call", "repo_root": "...", "tool": "<name>", "input": {<tool input>}, "session": {"id", "log_path", "tool_use_id"}}` | exit `0` allows, `1` blocks, `3` asks, `4` warns, each with the script's stderr; anything else (crash, timeout, missing script) takes the declared `action` |

`session` is the handle to the per-session log ([`session-log.md`](session-log.md)); the helper
the vendored helper `chock_session.py` reads it. A `script` gate's hook is installed with no matcher, so it
sees every tool call and the log is complete; the runtime applies the tool globs.

The gate runs in the agent only, on the vendors that record a tool vocabulary in their vendor
facts: Claude Code, Codex CLI, Cursor, Gemini CLI, and VS Code Copilot Chat / Copilot CLI (chock's
own hooks file, whose `PreToolUse` was witnessed). Claude Code, Codex and Gemini get a matcher
(`^(?:glob|glob)$`) for a `content_regex` gate; Cursor and Copilot record no matcher semantics, so
their entry has none and the runtime filters. Antigravity, Devin, Grok, Tabnine and Windsurf record
no tool vocabulary and get no `tool_call` entry; a policy reads as installed there only through its
other surfaces, so coverage never credits `tool_call` where it is not emitted. It is not evaluated
at the mcp-gateway, at commit, or at Stop.

### Writes outside the repository

A write gate judges repo-relative paths. A gate that declares `outside_repo` also receives writes
whose path lies outside the repository, but only those matching one of its globs; every other
outside write stays ignored. Globs are absolute or start with `~` (`~/.claude/memory/*`,
`C:\Users\*\.claude\memory\*`), `~` is expanded when the hook runs, and on Windows backslashes,
drive letters and letter case compare the way Windows does. A matching write reaches the gate under
its absolute, slash-separated path (a `script` gate finds it as a key of `writes`; `applies_to.paths`
does not filter it, as those globs are repo-relative), judged against the file on disk as its
baseline.

**PreToolUse only.** The Stop hook reads the worktree through git, which cannot see a file outside
the repository, so an outside write is judged before it happens or not at all. A write made by a
shell command (`echo > ~/x`) carries no file argument and is not seen.

### `kind: forbidden_ref`

| param | required | type | notes |
|-------|----------|------|-------|
| `refs` | yes* | list | branch names like `main`, `master`; required unless resolved from `config_key` |
| `config_key` | no | string | dot-separated key into `.chock/config.yaml` whose list value supplies `refs` |

On `commit` the current branch is checked; on `push` the pushed refs from `stdin` are checked.

### `kind: egress_allowlist`

Gateway-only: evaluated by the mcp-gateway proxy against MCP tool-call arguments; it has
no commit/push runtime, so `"on"` must not list commit or push (validated).

| param | required | type | notes |
|-------|----------|------|-------|
| `allowed_hosts` | yes | list | hostnames; a listed host also allows its subdomains |

Host detection is scheme-agnostic (any `scheme://host`, scheme-relative `//host`) and also
recognizes a string argument that is *itself* a bare endpoint (`evil.io/x`, `127.0.0.1:8000`,
`[::1]:8000`, `localhost:8000`), across the raw and percent-decoded text, with userinfo and
FQDN root-dot normalized. An empty or stripped allowlist fails closed.

Best-effort by design: this is regex-based host extraction over free-form tool arguments,
not a full URL parser. Known gaps include IDN/punycode and alternate IP encodings (decimal
or octal IPv4). Treat it as friction on an MCP fetch/egress tool, not an airtight boundary
— pair it with a network-level control where the threat model requires one.

### `kind: dependency_allowlist`

| param | required | type | notes |
|-------|----------|------|-------|
| `manifests` | yes | list | which manifest formats to watch; each entry must be one of `requirements.txt`, `pyproject.toml`, `package.json`, `go.mod` |
| `allowlist_file` | yes | string | path to a line-delimited allowlist of dependency names |

Each format has a dedicated extractor that parses the **whole staged file**, so section
context is available:

| format | source of names |
|--------|-----------------|
| `requirements.txt` | one requirement per line; `#` comments and `-` options ignored |
| `pyproject.toml` | `project.dependencies`, `project.optional-dependencies`, `tool.poetry.dependencies` (excluding `python`) |
| `package.json` | `dependencies`, `devDependencies`, `peerDependencies`, `optionalDependencies` — metadata keys such as `name` and `scripts` are not dependencies |
| `go.mod` | `require` blocks and single-line `require` directives |

Only dependencies this commit **adds** are checked: the staged file's names minus the
`HEAD` version's names. Touching a manifest that already contains an unlisted package does
not block the commit. A manifest with no committed version is treated as all-new.

A format with no extractor is rejected by `chock check`, so a policy cannot claim
a format the runtime would silently ignore. A file that fails to parse yields no names —
a parse error is never converted into a block.

Extracted names are lowercased and compared against a lowercased allowlist.

### `kind: test_integrity`

| param | required | type | notes |
|-------|----------|------|-------|
| `test_path_regex` | yes | string | regex matched against staged paths to identify test files |
| `assertion_pattern` | yes | string | regex matched against a line to count it as an assertion |
| `dummy_assertion_pattern` | no | string | regex for a vacuous assertion (`assert True`, `expect(true)`); matched only on added lines |
| `allowlist_pragma` | no | string | regex matched on a line; a match on an added line skips that file's counting entirely; on an agent commit and at `tool_use`, only a waiver already in HEAD is honoured |
| `ask_on_changed_expected` | no | boolean | off unless set; asks (never blocks) when an assertion changes only in its literals and the change holds no non-test, non-doc file |

Blocks a deleted test file, a **net** loss of assertions (matching lines in test files), a vacuous assertion, a `return` put first in a test, a test renamed out of collection and dropped `parametrize` rows. Comments, docstrings, imports and a deleted empty file do not count. Tests merged, moved or deleted
with their code, and helper files, ask at commit, push and `tool_use`; at `ci` and Stop these and expected values block. A file over 200,000 characters, or over 100 test files, is only counted. When deleted test files are the only finding, the block at a git hook takes a person's `CHOCK_ALLOW` (above). At a merge's commit a file is not judged when the branch left it as the merge base has it, the other parent changed it, the index takes that parent's version, and `origin/main` or `origin/master` holds both the parent and that version (parents: `MERGE_HEAD`, or `GITHEAD_<sha>` before a clean merge's own commit). A file both sides changed is set aside only when the index is git's own clean three-way result; else, with one merge base, a line that parent itself removed is not counted as lost. Only counts are compared, so in a hand-resolved file keeping a test main removed while dropping one with identical assertions passes. A squash merge and a repository without that ref are judged as before. Limit: that remote-tracking ref can be rewritten locally (`git update-ref`) and the commit gate believes it; `ci` judges `base...HEAD` and does not read it.
Still misses: a comment-like line in a multi-line string, template literal or YAML block scalar; a block comment closed on a `//` line; code in a docstring without `>>>`; skip markers,
`if False:`, `or True`, widened `raises`, runner ignore settings, a NUL byte, rewritten snapshots, a test renamed and edited at once, multi-line expected values.

### `kind: script`

| param | required | type | notes |
|-------|----------|------|-------|
| `script` | yes | string | a file name under the policy's `implementations/` directory: bare (no `/`, so nothing outside that directory) and `.py`, run by the runner's own interpreter |

For a check no declarative kind can hold -- one that has to parse, follow a value through a
method body, or read a rule table too large for `params`. The runner hands the policy's own
program the same material every kind above reads, as JSON on stdin:

```json
{"event": "tool_use", "repo_root": "/path/to/repo", "writes": {"src/App.java": "<file text>"}, "session": {"id": "s1", "log_path": "/path/to/repo/.chock/state/s1.jsonl", "tool_use_id": null}}
```

A compiled gate may carry `script_base: gate` beside `params`, which the runner reads as "the
script lives beside this gate file" instead of "under the repository root". Only a packaged
plugin writes it: there the gate, the runner and the script travel together and no repository
holds them.

Script payload contract **v2** (v1 was unnumbered; v2 adds `ci-floor`, from `chock check --floor`, and nothing elsewhere). `event` is `commit`, `push`, `tool_use`, `ci-floor` or (see above) `tool_call`. `session` is present only at the agent events. At `ci-floor` the payload adds `deleted` (sorted deleted paths; a deletion-only range still runs the script), the environment is only `PATH`, `HOME`, `SYSTEMROOT`, the script is the base's copy, a waiver counts only on a line unchanged in base and head, and `ask` refuses. `writes` is the staged blobs at `commit` and
`push`, and the write itself at `tool_use` -- the file a tool call is about to write, or what
the turn left on disk at its end -- so one script serves every surface, and it reaches the
write path and the turn's end exactly as `content_regex` does. The script answers with its
exit code: `0` allows; `1` refuses, `3` asks, `4` warns, each with its own words on stderr, which
become the reason shown (the gate's `message` is not printed for a script that spoke). The
declared `action` is a ceiling: a script may choose a gentler verdict than the gate declares, never
a harsher one (`block` + exit 4 warns; `warn` + exit 1 or 3 warns; `ask` + exit 1 asks). Any other
outcome -- a missing script, an exit 1 with no words or with a crash signature (`Traceback`,
`syntax error`, `SyntaxError`, `unexpected EOF`), any other exit code, a timeout (30s) -- is
undecided, and an undecided gate takes its declared action in the runner's words: `block`
refuses, `ask` asks, `warn` warns. A gate that reaches no decision never reports an allow it never
established. `3` and `0`/`1` are the command-guard contract's; `4` exists only for script gates
and script-backed hooks (a command guard's exit 4 is still "not checked").

#### New findings only

A script that judges files whole blocks a change for a violation the file already had. It may
instead print, on stdout, one JSON object, and the runner then judges only what the change
introduces:

```json
{"findings": [{"key": "sql-inject|UserDao.find|query(sql + id)", "path": "src/UserDao.java", "line": 42, "message": "unsanitized query"}]}
```

- `key` (string) is a fingerprint stable under line shifts. The engine treats it as opaque; the
  script owns its scope. Recommended: rule id + enclosing scope + the normalized flagged line,
  never a line number. `path` is the file the finding belongs to; `line` (integer) and `message`
  are for display. An optional `"new": true` makes the finding count as new whatever the
  baseline holds, for a script that already compared with HEAD itself. An optional `rule` (string,
  `[A-Za-z0-9][A-Za-z0-9 ._:/-]{0,63}`) names the rule for the gate log; a missing or malformed
  `rule` is ignored and never invalidates the document. An optional `tier` (`block`, `ask` or `warn`)
  is the verdict this finding warrants (see Verdict); any other value is ignored.
- A document is valid only when `findings` is a list of objects each carrying string `key`, `path`
  and `message`, an integer `line`, and a boolean `new` if present. Anything else on stdout is not
  a document, and the script keeps the exit-code contract above exactly (one run).
- **Baseline run.** When the change-run prints a valid document with at least one finding, the
  runner runs the script once more: same event, same stdin shape, plus `"baseline": true`, with
  `writes` holding the baseline text of each path in the change-run's `writes` that has one (a
  new file has none and is omitted). A change-run with no findings allows with no second run.
  The script must apply the same logic in both runs, waivers included: skipping waiver handling
  when `baseline` is true lets a copy of a waived line pass as new.
- **New findings.** Per `path`, each baseline finding cancels one change-run finding with the
  same `key`, so a finding is new when its key occurs more often in the change-run than in the
  baseline; a second copy of an old violation is new.
- **Verdict.** No new findings allows, whatever the change-run's exit code. Otherwise, when every new
  finding carries a `tier`, the highest (`block` over `ask` over `warn`) decides, so an old block-tier
  finding cannot turn a new ask-tier one into a block; if any lacks one, the change-run's exit code
  decides (codes as above). The declared `action` caps either; the reason lists only the new
  findings as `path:line: message`, not the script's stderr. No `tier` anywhere: exactly as before.
- **Baseline text** is the file before the change: `commit`, HEAD; `push` and `ci`, the base of
  the range; `tool_use` before the write (PreToolUse), the file on disk, and at the turn's end
  (Stop), HEAD. A write outside the repository has the file on disk before the write, or no
  baseline when absent. HEAD is read from `repo_root` (`git show HEAD:./<path>`), which may sit
  below the git top-level.
- **A rename's baseline** (a path git reports as renamed, `-M`) is its old content under its OLD path, mapped back to the new path: a finding whose `key` names the new path is new.
- **Baseline failure** (crash, timeout, non-zero exit without a document, non-JSON stdout, no
  git, no HEAD) leaves the baseline findings empty, which errs toward blocking. Both runs share the 30s timeout; the baseline run gets what the change-run left.
- The gate log records `new_findings`, `baseline_findings` and, per declared `rule`, `rules`
  (rule to count of new findings). `tool_call` scripts and the `hook.script` event scripts are unchanged.

`chock compile` rewrites `script` to the file's path from the repository root, which is all
the runner has; the ambient line an agent reads keeps the bare name, so the packaged `SKILL.md`
is the same wherever the policy sits. `chock check` refuses a name that is not a bare `.py` file
name, and a script the policy does not ship. The script is deterministic code under
`implementations/`, so SEC-2 applies to it, and `chock check --only evals` copies that directory
into the throwaway repository a staged-files case is replayed in, where the compiled gate names it.

## Runtime note

The emitted git-hook shim probes for a working Python 3 interpreter in the order `python3`, `python`, `py` and then calls `.chock/bin/gate.py`. This makes enforcement work on stock Windows as well as POSIX without `pip install`.
