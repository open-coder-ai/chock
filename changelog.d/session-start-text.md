- A merged plugin's session-start text is now sent in the field each client documents. Claude Code and
  Codex also get one sentence for the person (`systemMessage`). For Codex, Cursor, Copilot and Devin the text is
  sent in the documented field; not yet seen in the live client. VS Code's own output shape is not confirmed.
- A session start whose text cannot be built now says nothing and exits 0.
