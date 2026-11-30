"""One checked operation inside the existing exact-mux Codex sandbox."""

from __future__ import annotations

import os
import select
import signal
import sys
import threading
import time
from argparse import Namespace
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from ssh_connection import Master, Stop, Target
from ssh_ops import execute_operation
from ssh_session_protocol import Request, encode, read


def send(name: str, **values: object) -> None:
    sys.stdout.buffer.write(encode({"kind": name, **values}))
    sys.stdout.buffer.flush()


def terminate(_number, _frame) -> None:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    raise KeyboardInterrupt


@contextmanager
def watch_dispatcher(dispatcher: int) -> Iterator[None]:
    finished, notify = os.pipe()

    def wait_for_stop() -> None:
        # The supervisor closes its input pipe to cancel. Readiness also
        # catches unexpected input without sharing a buffered Python stream.
        ready, _, _ = select.select([dispatcher, finished], [], [])
        if finished not in ready:
            os.kill(os.getpid(), signal.SIGTERM)

    watcher = threading.Thread(target=wait_for_stop, name="ssh-dispatcher")
    try:
        watcher.start()
        yield
    finally:
        # EOF on the private pipe releases the watcher before Python shutdown,
        # even while the supervisor still holds its end of stdin open.
        os.close(notify)
        try:
            if watcher.ident is not None:
                watcher.join()
        finally:
            os.close(finished)


def run() -> None:
    setup = read(sys.stdin.buffer)
    request = Request.parse(setup["request"])
    if set(setup) != {"request", "config", "socket", "identity", "deadline", "destination"}:
        raise Stop("worker", "invalid local operation setup")
    deadline = float(setup["deadline"])
    args = Namespace(target=request.target, config=Path(setup["config"]),
                     expect=[request.endpoint["user"], request.endpoint["host"], str(request.endpoint["port"])],
                     operation=request.operation, command=request.command, remote=request.remote,
                     parent=request.parent, name=request.name, destination=setup["destination"])
    target = Target(args, deadline)
    master = Master(target, Path(setup["socket"]), deadline)
    observed = master.identity()
    if list(observed) != setup["identity"]:
        raise Stop("master", "controller does not belong to this task")
    master.bound_identity = observed
    send("prepared", pid=os.getpid())
    if read(sys.stdin.buffer) != {"kind": "dispatch"}:
        raise Stop("worker", "operation was not released")

    with watch_dispatcher(sys.stdin.fileno()):
        budget = 600 if request.operation.startswith("download-") else 120
        master.deadline = min(deadline, time.monotonic() + budget)
        master.require_same(observed)
        result = execute_operation(args, master, observed)
    send("result", result=result)


def main() -> int:
    signal.signal(signal.SIGTERM, terminate)
    try:
        run()
        return 0
    except Stop as exc:
        send("failed", phase=exc.phase, reason=str(exc))
    except (KeyError, TypeError, ValueError, OSError):
        send("failed", phase="worker", reason="local worker could not enforce the approved operation")
    except (KeyboardInterrupt, TimeoutError):
        pass
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
