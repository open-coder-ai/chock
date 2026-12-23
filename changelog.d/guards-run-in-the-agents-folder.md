- A command guard now runs in the folder the agent works in when that folder is in the project's repository, else at
  the project's root (the payload's workspace root, else the client's project variable, else the repository the hook
  starts in). A plugin hook started in the plugin's folder judged relative paths and git state there; where no project
  is named, it still does. Nothing in the project can be imported by a Python guard, and a relative `PATH` entry picks
  no program from it.
