- A repository with only a Chock plugin no longer shows an untracked `.chock/`: the runtime writes a
  `.gitignore` holding `*` into `.chock/state/` and `.chock/log/`.
