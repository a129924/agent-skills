"""Bounded macOS SSH actions. Bootstrap and socket reuse have separate permissions."""

from __future__ import annotations

import argparse
import json
import os
import selectors
import signal
import subprocess
import sys
import time
from collections.abc import Mapping, Sequence
from pathlib import Path
from types import FrameType
from typing import Literal, TypedDict

from ssh_connection import (
    SSH,
    Endpoint,
    Master,
    MasterIdentity,
    Stop,
    Target,
    bootstrap,
    operation_master,
    private_directory,
    seconds_left,
    watch_master,
)
from ssh_download import (
    DirectoryResult,
    FileResult,
    absolute_remote,
    destination_name,
    download_directory,
    download_file,
)

OUTPUT_LIMIT = 65536
CHUNK = 65536


class LoginResult(Endpoint):
    status: Literal["ok"]


class CommandResult(TypedDict):
    status: Literal["ok", "remote-nonzero", "unknown"]
    ssh_exit_code: int | None
    truncated: dict[str, bool]
    stdout: str
    stderr: str


def emit(data: Mapping[str, object]) -> None:
    print(json.dumps(data, ensure_ascii=True), flush=True)


def capture_command(argv: Sequence[str], deadline: float) -> CommandResult:
    output = {"stdout": bytearray(), "stderr": bytearray()}
    truncated = {name: False for name in output}
    with subprocess.Popen(argv, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE) as process, selectors.DefaultSelector() as selector:
        assert process.stdout is not None and process.stderr is not None
        selector.register(process.stdout, selectors.EVENT_READ, "stdout")
        selector.register(process.stderr, selectors.EVENT_READ, "stderr")
        try:
            while selector.get_map():
                events = selector.select(seconds_left(deadline))
                if not events:
                    raise TimeoutError
                for key, _ in events:
                    block = os.read(key.fd, CHUNK)
                    if not block:
                        selector.unregister(key.fileobj)
                        continue
                    data = output[key.data]
                    remaining = OUTPUT_LIMIT - len(data)
                    data.extend(block[:remaining])
                    truncated[key.data] |= len(block) > remaining
            ssh_code = process.wait(timeout=seconds_left(deadline))
        except (TimeoutError, subprocess.TimeoutExpired):
            process.kill()
            process.wait()
            ssh_code = None
        finally:
            if process.poll() is None:
                process.kill()
    status: Literal["ok", "remote-nonzero", "unknown"]
    if ssh_code == 0:
        status = "ok"
    elif ssh_code is None or ssh_code == 255 or ssh_code < 0:
        status = "unknown"
    else:
        status = "remote-nonzero"
    return {
        "status": status,
        "ssh_exit_code": ssh_code,
        "truncated": truncated,
        "stdout": output["stdout"].decode("utf-8", errors="replace"),
        "stderr": output["stderr"].decode("utf-8", errors="replace"),
    }


def execute_operation(
    args: argparse.Namespace, master: Master, identity: MasterIdentity,
) -> LoginResult | CommandResult | FileResult | DirectoryResult:
    if args.operation == "login-check":
        return {"status": "ok", **master.target.endpoint}
    if args.operation == "exec":
        if not args.command or "\x00" in args.command:
            raise Stop("command", "a single approved remote command is required")
        result = capture_command(master.command(args.command), master.deadline)
        if result["status"] != "unknown":
            try:
                master.require_same(identity)
            except (Stop, TimeoutError, subprocess.TimeoutExpired):
                result["status"] = "unknown"
        return result
    if args.remote is None or args.parent is None or args.name is None:
        raise Stop("download", "specify the approved source, local parent directory and new name")
    parent = private_directory(args.parent)
    name = destination_name(args.name)
    if os.path.lexists(parent / name):
        raise Stop("destination", "the final path already exists")
    remote = absolute_remote(args.remote)
    transfer = download_file if args.operation == "download-file" else download_directory
    return transfer(master, identity, remote, parent, name, getattr(args, 'destination', None))


def run_operation(args: argparse.Namespace) -> LoginResult | CommandResult | FileResult | DirectoryResult:
    with operation_master(args, emit) as (master, identity):
        return execute_operation(args, master, identity)


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    inspect = commands.add_parser("inspect", help="resolve a target without connecting")
    connect = commands.add_parser("bootstrap", help="supervise one new password-authenticated master")
    run = commands.add_parser("run", help="perform one authorized operation via the exact socket")
    for sub in (inspect, connect, run):
        sub.add_argument("--target", required=True)
        sub.add_argument("-F", "--config", type=Path)
    for sub in (connect, run):
        sub.add_argument("--expect", nargs=3, required=True, metavar=("USER", "HOST", "PORT"))
        sub.add_argument("--seconds", type=int)
    connect.add_argument("--lease", required=True, type=Path)
    connect.add_argument("--task-seconds", type=int, default=900)
    connect.add_argument("--pin-key", type=Path)
    connect.add_argument("--fingerprint")
    connection = run.add_mutually_exclusive_group(required=True)
    connection.add_argument("--lease", type=Path)
    connection.add_argument("--socket", type=Path)
    run.add_argument("--command")
    run.add_argument("--remote")
    run.add_argument("--parent", type=Path)
    run.add_argument("--name")
    run.add_argument("operation", choices=("login-check", "exec", "download-file", "download-directory"))
    args = parser.parse_args(argv)
    if args.action == "bootstrap":
        args.seconds = 90 if args.seconds is None else args.seconds
        if not 0 < args.seconds <= args.task_seconds <= 1800:
            parser.error("login and task deadlines must be positive and task at most 1800 seconds")
        if bool(args.pin_key) != bool(args.fingerprint):
            parser.error("a first-use public key and its independently verified fingerprint are both required")
    if args.action == "run":
        if args.seconds is None:
            args.seconds = 600 if args.operation.startswith("download-") else 120
        if not 0 < args.seconds <= 1800:
            parser.error("operation deadline must be between 1 and 1800 seconds")
    return args


def interrupt(_signum: int, _frame: FrameType | None) -> None:
    raise KeyboardInterrupt


def main() -> int:
    signal.signal(signal.SIGTERM, interrupt)
    if sys.argv[1:2] == ["_watch"]:
        if len(sys.argv) < 5 or sys.argv[4] != SSH:
            return 2
        return watch_master(private_directory(Path(sys.argv[2])), float(sys.argv[3]), sys.argv[4:])
    args = parse_args()
    try:
        if args.action == "inspect":
            target = Target(args, time.monotonic() + 15)
            emit({**target.endpoint, "target": target.selector, "config": str(target.config or "default")})
        elif args.action == "bootstrap":
            bootstrap(args, Path(__file__).resolve(), emit)
        else:
            result = run_operation(args)
            emit(result)
            return 0 if result["status"] == "ok" else 1
    except Stop as exc:
        emit({"status": "stopped", "phase": exc.phase, "reason": str(exc)})
        return 1
    except (TimeoutError, subprocess.TimeoutExpired):
        emit({"status": "stopped", "phase": "preflight", "reason": "deadline elapsed"})
        return 1
    except (OSError, ValueError, KeyError, TypeError):
        emit({"status": "stopped", "phase": "local", "reason": "required local path, permission or data is unavailable"})
        return 1
    except KeyboardInterrupt:
        emit({"status": "stopped", "phase": "canceled", "reason": "operation canceled; a dispatched command may have run"})
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
