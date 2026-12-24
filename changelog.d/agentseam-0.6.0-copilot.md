- Chock now builds on agentseam 0.6.0. For Copilot: an ask and a deny at `PreToolUse` and a refusal at `Stop` are
  answered at the top level as well as nested (agentseam writes both, so Chock no longer adds its own copy), and the
  nameless camelCase `userPromptSubmitted`, `sessionStart`, `sessionEnd`, `subagentStart` and `subagentStop` payloads
  are read as those events. Chock's own `.github/hooks/chock.json` already said `"version": 1` and is unchanged. The
  new top-level ask and the nameless shapes have not been seen in a live Copilot client.
