"""One pool worker: runs one Python check at a time inside this interpreter. Stdlib only; shipped as a file.

A job line is {"id", "script", "args", "stdin", "env", "cwd"}; the answer line is {"id", "rc", "out", "err"}, or
{"id", "error"} when the check could not be run to a verdict. Nothing else ever reaches the answer channel.
A script is loaded by the import system (a SourceFileLoader, as the hook's own runtime is), compiled once per
worker and per content, and runs as a fresh `__main__` module.
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import tempfile
import traceback
from importlib.machinery import SourceFileLoader
from importlib.util import module_from_spec, spec_from_loader

#: Above any pid a platform hands out, so a hosted child is never mistaken for a process that can be signalled.
_NO_PID = 1 << 30
_POPEN = subprocess.Popen
_CODE: dict = {}
#: `[python, -I, -B, -X, utf8, -c, <start>, script, ...]`, the form an isolated check is started in.
_ISOLATED_FLAGS = ["-I", "-B", "-X", "utf8", "-c"]
_START_AT, _SCRIPT_AT = 6, 7


class _Cached(SourceFileLoader):
    """The import system's own loader, handing it the code this worker already compiled from these bytes."""

    def get_code(self, fullname):  # noqa: ARG002 -- the loader's own signature
        source = self.get_data(self.path)
        if source not in _CODE:  # every policy carries the same gate.py: compile it once, named without its folder
            _CODE[source] = compile(source, os.path.basename(self.path), "exec", dont_inherit=True)
        return _CODE[source]


def _load_as_main(script):
    loader = _Cached("__main__", script)
    module = module_from_spec(spec_from_loader("__main__", loader, origin=script))
    module.__file__ = script
    sys.modules["__main__"] = module
    loader.exec_module(module)


def _exit_code(exc):
    """What the interpreter would exit with for `exc`, printing what it would print."""
    if exc.code is None or isinstance(exc.code, int):
        return exc.code or 0
    sys.stderr.write(f"{exc.code}\n")
    return 1


@contextlib.contextmanager
def _streams(stdin_text):
    """File descriptors 0, 1 and 2 (so children inherit them too) and sys's streams, on temporary files."""
    saved_fds = [os.dup(fd) for fd in (0, 1, 2)]
    saved = sys.stdin, sys.stdout, sys.stderr
    files = [tempfile.TemporaryFile() for _ in range(3)]  # noqa: SIM115 -- closed below
    result = ["", ""]
    try:
        files[0].write(stdin_text.encode("utf-8", "surrogateescape"))
        files[0].seek(0)
        for fd, handle in enumerate(files):
            os.dup2(handle.fileno(), fd)
        sys.stdin = open(0, encoding="utf-8", errors="surrogateescape", closefd=False)  # noqa: SIM115
        sys.stdout = open(1, "w", encoding="utf-8", errors="surrogateescape", closefd=False)  # noqa: SIM115
        sys.stderr = open(2, "w", encoding="utf-8", errors="backslashreplace", buffering=1, closefd=False)  # noqa: SIM115
        yield result
    finally:
        for stream in (sys.stdout, sys.stderr):
            with contextlib.suppress(OSError, ValueError):
                stream.flush()
        sys.stdin, sys.stdout, sys.stderr = saved
        for fd, kept in enumerate(saved_fds):
            os.dup2(kept, fd)
            os.close(kept)
        for index, handle in enumerate(files[1:]):
            handle.seek(0)
            result[index] = handle.read().decode("utf-8", "replace")
        for handle in files:
            handle.close()


def _run(job, *, nested):
    """(exit code, stdout, stderr) of the script, run as `__main__`; restores what it may have changed.

    An uncaught error in a nested script is that child's exit 1, as a real child's would be. In the check itself it
    is raised: the caller answers "error", which is a refusal.
    """
    script = os.path.abspath(os.path.join(job["cwd"], job["script"]))
    folder = os.path.dirname(script)
    argv, path, cwd, environ = sys.argv, list(sys.path), os.getcwd(), dict(os.environ)
    main, loaded = sys.modules["__main__"], set(sys.modules)
    try:
        with _streams(job["stdin"]) as result:
            os.environ.clear()
            os.environ.update(job["env"])
            os.chdir(job["cwd"])
            sys.argv = [job["script"], *job["args"]]
            sys.path.insert(0, folder)
            try:
                _load_as_main(script)
                code = 0
            except SystemExit as exc:
                code = _exit_code(exc)
            except Exception:
                if not nested:
                    raise
                traceback.print_exc()
                code = 1
        return code, result[0], result[1]
    finally:
        sys.argv, sys.path[:], sys.modules["__main__"] = argv, path, main
        os.chdir(cwd)
        os.environ.clear()
        os.environ.update(environ)
        for name in set(sys.modules) - loaded:
            if str(getattr(sys.modules[name], "__file__", "") or "").startswith(folder + os.sep):
                del sys.modules[name]


class _Hosted:
    """Stands in for Popen when a check starts another Python script: it runs here, when asked for its output."""

    def __init__(self, argv, job):
        self.args, self.job, self.returncode, self.pid = argv, job, None, _NO_PID
        self.stdin = self.stdout = self.stderr = None

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def communicate(self, input=None, timeout=None):  # noqa: A002, ARG002 -- Popen's own names
        self.returncode, out, err = _run({**self.job, "stdin": input or ""}, nested=True)
        return out, err

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):  # noqa: ARG002
        return self.returncode

    def kill(self):
        """Nothing to kill: the job's time limit is on this whole worker."""


def _script_of(argv):
    """(script, args) when `argv` starts a Python script with this interpreter and nothing else, else None."""
    if not isinstance(argv, list) or argv[:1] != [sys.executable]:
        return None
    if argv[1:6] == _ISOLATED_FLAGS and len(argv) > _SCRIPT_AT:
        return str(argv[_SCRIPT_AT]), argv[_SCRIPT_AT + 1 :]
    if len(argv) > 1 and str(argv[1]).endswith(".py"):
        return str(argv[1]), argv[2:]
    return None


def _popen(argv, *args, **options):
    found = None if args else _script_of(argv)
    captured = options.get("stdout") == options.get("stderr") == subprocess.PIPE
    if found is None or not captured or not (options.get("text") or options.get("encoding")):
        return _POPEN(argv, *args, **options)
    job = {
        "script": found[0],
        "args": [str(a) for a in found[1]],
        "env": dict(os.environ if options.get("env") is None else options["env"]),
        "cwd": str(options.get("cwd") or os.getcwd()),
    }
    return _Hosted(argv, job)


def main():
    """Answer one line per job line until the supervisor closes the channel."""
    jobs = os.fdopen(os.dup(0), "r", encoding="utf-8")
    answers = os.fdopen(os.dup(1), "w", encoding="utf-8")
    with tempfile.TemporaryFile() as sink:  # between jobs nothing a stray thread writes reaches a channel
        os.dup2(sink.fileno(), 0)
        os.dup2(sink.fileno(), 1)
    subprocess.Popen = _popen
    for line in jobs:
        job = json.loads(line)
        try:
            code, out, err = _run(job, nested=False)
            said = {"id": job["id"], "rc": code, "out": out, "err": err}
        except (Exception, SystemExit) as exc:  # noqa: BLE001 -- say what failed; anything else ends the worker
            said = {"id": job["id"], "error": f"it failed ({type(exc).__name__}: {exc})"}
        answers.write(json.dumps(said) + "\n")
        answers.flush()


if __name__ == "__main__":
    main()
