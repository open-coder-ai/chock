- A command guard now runs in the folder the agent works in. A hook installed in a repository follows the agent only
  into folders of that repository. A plugin's guard takes that folder when it is in the project's repository, else the
  project's root; a plugin hook started in the plugin's folder judged relative paths and git state there, and still
  does where no project is named. Nothing in the project can be imported by a Python guard, and a relative `PATH`
  entry picks no program from it.
