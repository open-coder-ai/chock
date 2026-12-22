"""A pool of two check workers for a multi-policy hook. Stdlib only; never imports chock.

A check gets an answer line from a worker or it is refused: the worker's exit code is never read. Any fault raises
RuntimeError, which the member turns into a deny. Functions only: the shared runtime extracts nothing else.
"""

from __future__ import annotations

import contextlib
import contextvars
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time

from .budget import ISOLATED_START, kill_tree, track_tree, tree_spawn_options, untrack_tree

POOL_SIZE = 2
#: Where a plugin's worker sits, relative to its root; every pooled index member pins its bytes.
WORKER_PATH = "scripts/chock_worker.py"
#: The pool this member's checks go to; unset, each check is its own process.
POOL_ROUTE = contextvars.ContextVar("chock_pool_route", default=None)

#: `[python, -I, -B, -X, utf8, -c, ISOLATED_START, script, ...]`, as `isolated_child` writes it.
_START_AT = 6
_SCRIPT_AT = 7


def open_pool(worker):
    """A pool whose workers start on first use: a slot holds None or one running worker."""
    pool = {"worker": str(worker), "slots": queue.Queue(), "busy": {}, "jobs": []}
    for _ in range(POOL_SIZE):
        pool["slots"].put(None)
    return pool


def _pump_answers(proc, answers):
    with contextlib.suppress(OSError, ValueError):
        for line in proc.stdout:
            answers.put(line)
    answers.put(None)


def _start_worker(pool):
    proc = subprocess.Popen(  # noqa: S603 -- the plugin's own worker, whose bytes the pinned index verified
        [sys.executable, "-I", "-B", "-X", "utf8", pool["worker"]],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
        encoding="utf-8",
        **tree_spawn_options(),
    )
    track_tree(proc)
    answers = queue.Queue()
    threading.Thread(target=_pump_answers, args=(proc, answers), daemon=True).start()
    return proc, answers


def _descendants(pid):
    """Every process under `pid`, whatever group it moved to. POSIX; Windows `taskkill /T` walks the tree itself."""
    if os.name == "nt":
        return []
    try:
        listed = subprocess.run(["ps", "-A", "-o", "pid=,ppid="], capture_output=True, text=True, check=False)  # noqa: S607
    except OSError:
        return []
    children = {}
    for line in listed.stdout.split("\n"):
        fields = line.split()
        if len(fields) == 2:  # noqa: PLR2004 -- the two columns asked for
            children.setdefault(int(fields[1]), []).append(int(fields[0]))
    found, todo = [], [pid]
    while todo:
        for child in children.get(todo.pop(), []):
            found.append(child)
            todo.append(child)
    return found


def _end_worker(proc):
    """Kill the worker and everything it started. The walk comes first: a dead parent's children are unfindable."""
    under = _descendants(proc.pid)
    kill_tree(proc)
    for pid in under:
        with contextlib.suppress(OSError):
            os.kill(pid, signal.SIGKILL)
    with contextlib.suppress(OSError, subprocess.SubprocessError):
        proc.wait(timeout=1)
    untrack_tree(proc)


def _answer(line, job_id):
    """The verdict in one answer line, or a RuntimeError naming why there is none."""
    if line is None:
        msg = "its worker ended without an answer"
        raise RuntimeError(msg)
    try:
        said = json.loads(line)
        if said["id"] == job_id and "error" not in said and type(said["rc"]) is int:
            return said["rc"], str(said["out"]), str(said["err"])
        why = said.get("error") or "its worker answered another question"
    except (ValueError, KeyError, TypeError, AttributeError):
        why = "its worker's answer cannot be read"
    raise RuntimeError(why)


def _ask(pool, job, seconds):
    """(exit code, stdout, stderr) of `job` from a worker within `seconds`, the wait for a free one included."""
    deadline = time.monotonic() + seconds
    try:
        worker = pool["slots"].get(timeout=seconds)
    except queue.Empty:
        msg = f"no worker was free within {seconds:.1f}s"
        raise RuntimeError(msg) from None
    healthy = None  # the slot goes back whatever happens: a healthy worker, or empty for a fresh one
    try:
        proc, answers = worker or _start_worker(pool)
        pool["busy"][job["id"]] = proc
        try:
            proc.stdin.write(json.dumps(job) + "\n")
            proc.stdin.flush()
            result = _answer(answers.get(timeout=max(deadline - time.monotonic(), 0.0)), job["id"])
        except BaseException:
            _end_worker(proc)
            raise
        healthy = proc, answers
    except queue.Empty:
        msg = f"it gave no verdict within {seconds:.1f}s"
        raise RuntimeError(msg) from None
    except (OSError, ValueError) as exc:
        msg = f"its worker could not be used ({type(exc).__name__})"
        raise RuntimeError(msg) from exc
    else:
        return result
    finally:
        pool["busy"].pop(job["id"], None)
        pool["slots"].put(healthy)


def close_pool(pool):
    """End every worker: a busy one with everything under it, an idle one by its group."""
    for proc in list(pool["busy"].values()):
        _end_worker(proc)
    while not pool["slots"].empty():
        worker = pool["slots"].get()
        if worker is not None:
            kill_tree(worker[0])
            untrack_tree(worker[0])


def child_run(own_process, argv, **options):
    """`own_process` (the caller's `run_tree`), except that an isolated Python check goes to this member's pool."""
    pool = POOL_ROUTE.get()
    if pool is None or len(argv) <= _SCRIPT_AT or argv[_START_AT] != ISOLATED_START:
        return own_process(argv, **options)
    pool["jobs"].append(None)
    number = len(pool["jobs"])
    job = {
        "id": f"{number}-{threading.get_ident()}",
        "script": str(argv[_SCRIPT_AT]),
        "args": [str(a) for a in argv[_SCRIPT_AT + 1 :]],
        "stdin": options.get("input") or "",
        "env": dict(options["env"] if options.get("env") is not None else os.environ),
        "cwd": str(options.get("cwd") or os.getcwd()),
    }
    code, out, err = _ask(pool, job, options["timeout"])
    return subprocess.CompletedProcess(argv, code, out, err)
