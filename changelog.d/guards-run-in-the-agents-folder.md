- A command guard now runs in the folder the agent works in: the payload's own, else the workspace root. A plugin hook
  that a client starts in the plugin's folder judged relative paths and git state there. Nothing in the project can
  be imported by a Python guard, and a relative `PATH` entry picks no program from it.
