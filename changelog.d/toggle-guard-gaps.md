- The built-in protection of the toggle files (1.3.0) also refuses deleting or moving a `.chock` or
  `.chock/state` folder, one-shot runner spellings of the switch, and a protected name put together
  on the command line. It judges the paths a command writes or deletes, so globs, same-named files
  elsewhere and reads pass. It never runs git, and its description lists what it cannot see.
