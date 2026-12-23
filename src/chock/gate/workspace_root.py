"""Which workspace root an event is judged in, from the client's own `workspace_roots`. Stdlib only; never imports chock.

Cursor sends no `cwd` and spells a Windows root `/C:/x`. Measured live: Cursor 3.22.12 on Windows, 2026-10-06.
"""

from __future__ import annotations

import os
import shutil
from pathlib import Path, PurePosixPath, PureWindowsPath

_PARENT = ".."
#: A Windows root is spelled with a drive (`C:`), which a POSIX root never is.
_DRIVE_COLON = ":"
_ROOTS_KEY = "workspace_roots"


def _folded(pure):
    """`pure` with `..` folded lexically; an absolute path never climbs above its anchor."""
    parts = []
    for part in pure.parts:
        if part != _PARENT:
            parts.append(part)
        elif len(parts) > 1:
            parts.pop()
    return type(pure)(*parts)


def _workspace_root(text):
    """A workspace root as a path: `/C:/x` is `C:/x`; anything else as given."""
    if text[:1] == "/" and text[2:3] == _DRIVE_COLON and text[1:2].isalpha() and text[3:4] in ("", "/", "\\"):
        return text[1:]
    return text


def _holds(root, path):
    """Whether `path`, absolute or relative, lies under `root`, compared the way `root` is spelled."""
    flavour = PureWindowsPath if root[1:2] == _DRIVE_COLON else PurePosixPath
    try:
        _folded(flavour(root) / str(path)).relative_to(flavour(root))
    except ValueError:
        return False
    return True


def workspace_roots(event):
    """The folders the client says the agent works in, normalised; [] when it names none."""
    raw = getattr(event, "raw", None)
    roots = raw.get(_ROOTS_KEY) if isinstance(raw, dict) else None
    if not isinstance(roots, list):
        return []
    return [_workspace_root(root) for root in roots if isinstance(root, str) and root]


def workspace_root(event):
    """The workspace root holding the event's path, else the first one; None when the client names none."""
    roots = workspace_roots(event)
    path = getattr(event, "path", None)
    return next((root for root in roots if path and _holds(root, path)), roots[0] if roots else None)


#: Startup files bash reads by path: a relative one would be read from the folder the guard moves to.
_BASH_STARTUP = ("BASH_ENV", "ENV")


def placed(interpreter, guard, env, folder):
    """(interpreter, guard, env, cwd) to start a guard in `folder` with nothing picked out of that folder.

    No folder, or an interpreter only a relative PATH entry holds, keeps the hook's own folder.
    """
    if folder is None:
        return interpreter, guard, env, None
    moved = {k: v for k, v in env.items() if k not in _BASH_STARTUP or os.path.isabs(v)}
    if "PATH" in moved:
        moved["PATH"] = os.pathsep.join(p for p in moved["PATH"].split(os.pathsep) if os.path.isabs(p))
    if os.name == "nt":  # CreateProcess and `which` look in the current folder first without this
        moved["NoDefaultCurrentDirectoryInExePath"] = "1"
    found = shutil.which(interpreter, path=moved.get("PATH"))
    if found is None or moved.get("PATH") == "":
        return interpreter, guard, env, None
    # abspath, not resolve: a guard reached through a link still finds the files beside the link.
    return os.path.abspath(found), Path(os.path.abspath(guard)), moved, folder


#: The variables a client documents its session's project root in.
PROJECT_ENV = ("CLAUDE_PROJECT_DIR", "GEMINI_PROJECT_DIR", "OPENHANDS_PROJECT_DIR")
#: The variables a client names an installed plugin's folder in.
_PLUGIN_ROOT_ENV = ("CLAUDE_PLUGIN_ROOT", "CURSOR_PLUGIN_ROOT", "PLUGIN_ROOT", "DEVIN_PLUGIN_ROOT")
#: Where a plugin keeps the runtime, under its own folder.
_PLUGIN_SCRIPTS = "scripts"


def _entered(named):
    """`named` as a path when it is an absolute folder that can be entered, else ""."""
    folder = _workspace_root(named) if isinstance(named, str) else ""
    usable = os.path.isabs(folder) and os.path.isdir(folder) and os.access(folder, os.X_OK)
    return folder if usable else ""


def _inside(path, folder):
    """Whether `path` is `folder` or under it, links followed."""
    path, folder = (os.path.normcase(os.path.realpath(each)) for each in (path, folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def _project(named):
    """`named` as a project folder: one that can be entered and is in no plugin's own folder."""
    folder = _entered(named)
    plugins = [value for name in _PLUGIN_ROOT_ENV if os.path.isabs(value := os.environ.get(name, ""))]
    scripts = os.path.dirname(os.path.abspath(__file__))
    if os.path.basename(scripts) == _PLUGIN_SCRIPTS:
        plugins.append(os.path.dirname(scripts))
    return folder if folder and not any(_inside(folder, plugin) for plugin in plugins) else ""


def _git_home(folder):
    """The nearest folder at or above `folder` holding `.git`, links followed; None outside a repository."""
    here = Path(os.path.realpath(folder))
    return next((each for each in (here, *here.parents) if (each / ".git").exists()), None)


def _plugin_hook():
    """Whether this runtime is a plugin's: one installed in a repository runs from its `.chock/bin`."""
    return os.path.basename(os.path.dirname(os.path.abspath(__file__))) == _PLUGIN_SCRIPTS


def _project_root(event, own):
    """A plugin's project: of the payload's workspace root, the client's variables and the repository of the folder
    the hook starts in, the first that holds `own`; else that repository, else the first of the others."""
    start = _project(os.getcwd())
    home = _git_home(start) if start else None
    started = _project(str(home)) if home else ""
    named = [*workspace_roots(event), *map(os.environ.get, PROJECT_ENV), started]
    found = [root for root in map(_project, named) if root]
    holding = [root for root in found if own and _inside(own, root)]
    return next(iter(holding or ([started] if started else found)), None)


def command_folder(event):
    """The folder a command guard runs in; None keeps the hook's own, as when no project is known.

    A hook installed in a repository belongs to it, whatever the payload or a variable names: it only follows the
    agent into a folder of that repository. A plugin's guard takes the agent's folder only inside the project and in
    its repository, else runs at the project's root, where the project's allowlists are.
    """
    own = _entered(getattr(event, "cwd", None))
    if not _plugin_hook():
        home = _git_home(os.getcwd())
        return own if own and home and _git_home(own) == home else None
    root = _project_root(event, own)
    if root is None:
        return None
    home = _git_home(root)
    return own if own and home and _inside(own, root) and _git_home(own) == home else root
