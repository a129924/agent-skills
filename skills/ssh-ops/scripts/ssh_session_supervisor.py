"""One App-owned master, with separate local credential and Codex channels."""

from __future__ import annotations

import argparse
import asyncio
import fcntl
import json
import os
import secrets
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from ssh_connection import Master, Stop, known_host_pin, password_master_argv, private_directory, socket_id, watch_master, write_private
from ssh_download import destination_identity
from ssh_session_config import Snapshot
from ssh_session_protocol import BROKER, FRAME_LIMIT, RUNTIME, Request, decode, encode, peer_uid

SCRIPTS = Path(__file__).resolve().parent


async def message(reader: asyncio.StreamReader) -> dict[str, object]:
    try:
        return decode(await reader.readline())
    except ValueError:
        raise Stop("handoff", "local message exceeded its size limit") from None


async def send(writer: asyncio.StreamWriter, value: dict[str, object]) -> None:
    writer.write(encode(value))
    await asyncio.wait_for(writer.drain(), 5)


async def close_writer(writer: asyncio.StreamWriter) -> None:
    writer.close()
    try:
        await writer.wait_closed()
    except OSError:
        pass


async def stop_process(process: asyncio.subprocess.Process, *, eof: bool = False) -> bool:
    if process.stdin is not None:
        process.stdin.close()
    if eof:
        try:
            await asyncio.wait_for(process.wait(), 4)
            return True
        except asyncio.TimeoutError:
            pass
    for sig in (signal.SIGTERM, signal.SIGKILL):
        if process.returncode is not None:
            break
        try:
            os.killpg(process.pid, sig)
        except ProcessLookupError:
            pass
        try:
            await asyncio.wait_for(process.wait(), 2)
            break
        except asyncio.TimeoutError:
            continue
    return process.returncode is not None


def native_identity(helper: Path, pid: int) -> dict[str, object]:
    result = subprocess.run([str(helper), "--identity", str(pid)], stdin=subprocess.DEVNULL,
                            capture_output=True, check=False, timeout=2)
    if result.returncode:
        raise Stop("local", "could not verify a native process identity")
    identity = json.loads(result.stdout)
    if not isinstance(identity, dict) or identity.get("pid") != pid:
        raise Stop("local", "invalid native process identity")
    return identity


def require_same_python_runtime(helper: Path, pid: int) -> None:
    worker = native_identity(helper, pid)
    supervisor = native_identity(helper, os.getpid())
    # Framework Python can launch through a shim. Verify both actual process
    # images with the kernel instead of comparing an image with argv[0].
    executable = supervisor.get("path")
    if not isinstance(executable, str) or worker.get("path") != executable:
        raise Stop("worker", "managed operation process does not match the pinned Python runtime")


def owned_tree(path: Path) -> tuple[int, int]:
    info = private_directory(path).stat()
    return info.st_dev, info.st_ino


def clean_tree(path: Path, identity: tuple[int, int]) -> None:
    try:
        if owned_tree(path) == identity:
            shutil.rmtree(path)
    except FileNotFoundError:
        pass


def watch(lease: Path, deadline: float, argv: list[str]) -> int:
    private_directory(lease)
    if lease.parent != RUNTIME or not lease.name.startswith("lease-") or not argv or argv[0] != "/usr/bin/ssh":
        return 2
    return watch_master(private_directory(lease / "master"), deadline, argv)


def reap_on_owner_exit(deadline: float) -> int:
    lease = Path(tempfile.mkdtemp(prefix="lease-", dir=private_directory(RUNTIME)))
    identity = owned_tree(lease)
    try:
        print(lease.name, flush=True)
        select.select([sys.stdin], [], [], max(0, deadline - time.monotonic()))
        # The independent SSH watchdog receives EOF too and reaps its child.
        until = time.monotonic() + 2
        while (lease / "master" / "control").exists() and time.monotonic() < until:
            time.sleep(0.05)
    finally:
        clean_tree(lease, identity)
    return 0


class Session:
    def __init__(self, app: asyncio.StreamWriter, client: asyncio.StreamWriter,
                 launcher: Path, helper: Path, request: Request) -> None:
        self.app = app
        self.client = client
        self.launcher = launcher
        self.helper = helper
        self.request = request
        self.lease: Path | None = None
        self.lease_identity: tuple[int, int] | None = None
        self.reaper: asyncio.subprocess.Process | None = None
        self.deadline = time.monotonic() + 900
        self.login_deadline = min(self.deadline, time.monotonic() + 90)
        self.approval: asyncio.Queue[dict[str, object]] = asyncio.Queue(maxsize=1)
        self.codes: asyncio.Queue[dict[str, object]] = asyncio.Queue(maxsize=1)
        self.stop = asyncio.Event()
        self.credential_request = False
        self.credential_failed = False
        self.dispatched = False
        self.watcher: asyncio.subprocess.Process | None = None
        self.worker: asyncio.subprocess.Process | None = None
        self.worker_pid: int | None = None
        self.ssh: dict[str, object] | None = None
        self.ssh_started = asyncio.Event()
        self.prompt_finished = asyncio.Event()
        self.credential_listener: asyncio.AbstractServer | None = None
        self.credential_task: asyncio.Task[None] | None = None
        self.snapshot: Snapshot | None = None
        self.credential_channel: asyncio.StreamWriter | None = None
        self.phase = "approval"

    async def start_lease(self) -> None:
        self.reaper = await asyncio.create_subprocess_exec(
            sys.executable, str(Path(__file__).resolve()), "--reap", str(self.deadline),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, start_new_session=True)
        assert self.reaper.stdout is not None
        leaf = (await self.guard(self.reaper.stdout.readline(), self.login_deadline)).decode().strip()
        if not leaf.startswith("lease-") or Path(leaf).name != leaf:
            raise Stop("local", "runtime owner did not provide a private lease")
        self.lease = RUNTIME / leaf
        self.lease_identity = owned_tree(self.lease)

    async def app_event(self, state: str, **fields: object) -> None:
        await send(self.app, {"kind": "status", "state": state, **fields})

    async def guard(self, work, deadline: float):
        action = asyncio.ensure_future(work)
        stopped = asyncio.create_task(self.stop.wait())
        try:
            done, _ = await asyncio.wait((action, stopped), timeout=max(0, deadline - time.monotonic()),
                                         return_when=asyncio.FIRST_COMPLETED)
            if stopped in done or self.stop.is_set():
                raise Stop(self.phase, "local task stopped")
            if action not in done:
                raise Stop(self.phase, "task deadline elapsed")
            return action.result()
        finally:
            for task in (action, stopped):
                if not task.done():
                    task.cancel()
            await asyncio.gather(action, stopped, return_exceptions=True)

    async def validate(self, operation, deadline: float, *args):
        # Validation can touch many files. Keep Stop and client EOF processing
        # live, and wait for owned writes before releasing the lease on cancel.
        check = asyncio.create_task(asyncio.to_thread(operation, *args))
        try:
            return await self.guard(asyncio.shield(check), deadline)
        finally:
            await asyncio.gather(check, return_exceptions=True)

    async def verify_inputs(self, deadline: float) -> None:
        assert self.snapshot is not None
        await self.validate(self.snapshot.check, deadline)

    def app_message(self, frame: dict[str, object]) -> None:
        kind = frame.get("kind")
        if kind == "stop" and set(frame) == {"kind"}:
            self.stop.set()
        elif kind == "approve" and set(frame) == {"kind"} and self.phase == "approval":
            self.approval.put_nowait(frame)
        elif kind == "password" and set(frame) == {"kind", "value"} and self.phase == "password":
            self.approval.put_nowait(frame)
        else:
            self.stop.set()

    async def monitor_client(self, reader: asyncio.StreamReader) -> None:
        try:
            while True:
                frame = await message(reader)
                if self.phase != "handoff" or self.codes.full():
                    break
                self.codes.put_nowait(frame)
        except (OSError, Stop):
            pass
        self.stop.set()

    async def launch_master(self, snapshot: Snapshot) -> Master:
        assert self.lease is not None
        credential_path = self.lease / "prompt"
        master_dir = self.lease / "master"
        master_dir.mkdir(mode=0o700)
        self.credential_listener = await asyncio.start_unix_server(
            self.accept_credential, str(credential_path), limit=FRAME_LIMIT)
        credential_path.chmod(0o600)
        master_path = master_dir / "control"
        request = self.request
        pin = known_host_pin(snapshot.target, argparse.Namespace(pin_key=snapshot.pin_key,
                             fingerprint=request.fingerprint), master_dir, self.login_deadline)
        argv = password_master_argv(snapshot.target, master_path, self.login_deadline,
                                    {"NoHostAuthenticationForLocalhost": "no", **pin})
        supervisor = native_identity(self.helper, os.getpid())
        env = {**os.environ, "SSH_ASKPASS": str(self.helper), "SSH_ASKPASS_REQUIRE": "force",
               "SSH_SESSION_PROMPT": str(credential_path), "SSH_SESSION_PARENT": json.dumps(supervisor)}
        self.watcher = await asyncio.create_subprocess_exec(
            sys.executable, str(Path(__file__).resolve()), "--watch", str(self.lease),
            str(self.deadline), *argv, "--", snapshot.target.selector,
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, env=env, start_new_session=True)
        assert self.watcher.stdout is not None
        child = await self.guard(self.watcher.stdout.readline(), self.login_deadline)
        if not child.strip().isdigit():
            raise Stop("login", "SSH did not start")
        self.ssh = native_identity(self.helper, int(child))
        if self.ssh.get("parent") != self.watcher.pid or self.ssh.get("path") != os.path.realpath("/usr/bin/ssh"):
            raise Stop("master", "SSH process is not owned by this watchdog")
        self.ssh_started.set()
        loop = asyncio.get_running_loop()
        while not master_path.is_socket():
            if self.watcher.returncode is not None:
                raise Stop("password" if self.prompt_finished.is_set() else "trust",
                           "SSH stopped during authentication" if self.prompt_finished.is_set()
                           else "SSH stopped before a verified password prompt")
            await self.guard(asyncio.sleep(0.05), self.login_deadline)
        if not self.prompt_finished.is_set():
            raise Stop("login", "SSH did not complete the bound password exchange")
        master = await loop.run_in_executor(None, Master, snapshot.target, master_path, self.login_deadline)
        identity = await loop.run_in_executor(None, master.identity)
        if identity[2] != self.ssh["pid"]:
            raise Stop("master", "control socket belongs to a different process")
        master.bound_identity = identity
        return master

    async def check_credential_peer(self, writer: asyncio.StreamWriter) -> None:
        await asyncio.wait_for(self.ssh_started.wait(), 3)
        assert self.ssh is not None
        peer = writer.get_extra_info("socket")
        if peer is None:
            raise Stop("password", "credential channel has no socket")
        fd = peer.fileno()
        verifier = await asyncio.create_subprocess_exec(
            str(self.helper), "--check-child", str(fd), json.dumps(self.ssh),
            stdin=asyncio.subprocess.DEVNULL, stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL, pass_fds=(fd,))
        if await asyncio.wait_for(verifier.wait(), 3):
            raise Stop("password", "credential peer does not belong to this OpenSSH process")

    async def accept_credential(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        accepted = False
        try:
            await self.check_credential_peer(writer)
            if self.credential_request or self.phase != "trust" or self.stop.is_set():
                return
            accepted = True
            self.credential_request = True
            self.credential_channel = writer
            self.credential_task = asyncio.current_task()
            if await self.guard(message(reader), self.login_deadline) != {"kind": "password"}:
                raise Stop("password", "invalid credential request")
            assert self.snapshot is not None
            await self.verify_inputs(self.login_deadline)
            self.phase = "password"
            await self.app_event("password")
            frame = await self.guard(self.approval.get(), self.login_deadline)
            password = frame.get("value")
            if (frame.get("kind") != "password" or not isinstance(password, str)
                    or not password or len(password.encode("utf-8")) > 4096
                    or any(char in password for char in "\x00\r\n")):
                raise Stop("password", "invalid password entry")
            await self.verify_inputs(self.login_deadline)
            await self.check_credential_peer(writer)
            if self.stop.is_set():
                raise Stop("password", "local task stopped")
            await send(writer, {"kind": "password", "value": password})
            del password, frame
            self.prompt_finished.set()
            self.phase = "authentication"
            await self.app_event("authenticating")
        except (OSError, Stop, asyncio.TimeoutError):
            if accepted:
                self.credential_failed = True
                self.stop.set()
        finally:
            # Failed askpass holds its output closed until its owner stops SSH.
            await close_writer(writer)

    async def execute(self, master: Master, snapshot: Snapshot, destination: tuple[int, int] | None) -> dict[str, object]:
        request = self.request
        argv = [str(self.launcher), "sandbox", "--permission-profile", "ssh-session-once",
                "--include-managed-config", "-c", 'permissions.ssh-session-once.extends=":read-only"',
                "-c", "permissions.ssh-session-once.network.enabled=false", "--allow-unix-socket", str(master.path)]
        if request.parent:
            path = json.dumps(str(request.parent), ensure_ascii=False)
            argv += ["-c", f'permissions.ssh-session-once.filesystem={{ {path} = "write" }}']
        self.worker = await asyncio.create_subprocess_exec(
            *argv, "--", sys.executable, str(SCRIPTS / "ssh_session_worker.py"),
            stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, start_new_session=True, limit=FRAME_LIMIT, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
        assert self.worker.stdout is not None and self.worker.stdin is not None
        self.worker.stdin.write(encode({"request": request.wire(), "config": str(snapshot.target.config),
                                       "socket": str(master.path), "identity": master.bound_identity,
                                       "deadline": self.deadline, "destination": destination}))
        await self.guard(self.worker.stdin.drain(), self.deadline)
        prepared = await self.guard(message(self.worker.stdout), min(self.deadline, time.monotonic() + 15))
        pid = prepared.get("pid")
        if set(prepared) != {"kind", "pid"} or prepared["kind"] != "prepared" or type(pid) is not int:
            raise Stop("worker", "managed operation was not prepared")
        if os.getpgid(pid) != self.worker.pid:
            raise Stop("worker", "managed operation is outside the owned process group")
        await self.validate(require_same_python_runtime, self.deadline, self.helper, pid)
        self.worker_pid = pid
        await self.verify_inputs(self.deadline)
        # Only this event-loop turn can release the worker. No asynchronous
        # work remains between checking Stop and writing the dispatch frame.
        if self.stop.is_set() or time.monotonic() >= self.deadline:
            raise Stop("worker", "local task stopped before dispatch")
        self.dispatched = True
        self.worker.stdin.write(encode({"kind": "dispatch"}))
        self.phase = "operation"
        await self.app_event("attached")
        await self.guard(self.worker.stdin.drain(), self.deadline)
        outcome = await self.guard(message(self.worker.stdout), self.deadline)
        if outcome.get("kind") != "result" or not isinstance(outcome.get("result"), dict):
            raise Stop("worker", "no reliable operation result")
        return outcome["result"]

    async def run(self, reader: asyncio.StreamReader) -> None:
        monitor = asyncio.create_task(self.monitor_client(reader))
        result: dict[str, object] | None = None
        error: dict[str, object] = {}
        try:
            await self.start_lease()
            assert self.lease is not None
            directory = self.lease / "snapshot"
            directory.mkdir(mode=0o700)
            self.snapshot = await self.validate(Snapshot, self.login_deadline, directory, self.request, self.login_deadline)
            destination = destination_identity(self.request.parent) if self.request.parent else None
            await self.app_event("approval", request=self.request.wire())
            await self.guard(self.approval.get(), self.login_deadline)
            self.phase = "trust"
            await self.verify_inputs(self.login_deadline)
            await self.app_event("verifying-host")
            master = await self.launch_master(self.snapshot)
            await self.verify_inputs(self.login_deadline)
            code = secrets.token_hex(8).upper()
            self.phase = "handoff"
            expires = min(self.deadline, time.monotonic() + 120)
            await self.app_event("ready", code=code)
            await send(self.client, {"kind": "enter-code", "expires_seconds": int(expires - time.monotonic())})
            reply = await self.guard(self.codes.get(), expires)
            if reply != {"kind": "redeem", "task": self.request.task, "code": code}:
                raise Stop("handoff", "handoff code was rejected")
            self.phase = "worker"
            write_private(self.lease / "consumed", self.request.task)
            await self.verify_inputs(self.deadline)
            if self.stop.is_set():
                raise Stop("handoff", "task was stopped before dispatch")
            result = await self.execute(master, self.snapshot, destination)
        except (OSError, Stop, TimeoutError, asyncio.TimeoutError, ValueError, subprocess.SubprocessError) as exc:
            error = {"phase": exc.phase if isinstance(exc, Stop) else self.phase,
                     "reason": str(exc) if isinstance(exc, Stop) else "local session stopped"}
        finally:
            monitor.cancel()
            await asyncio.gather(monitor, return_exceptions=True)
            try:
                await self.app_event("closing")
            except (OSError, asyncio.TimeoutError):
                pass
            finally:
                closed = await self.cleanup()
        outcome = result.get("status") if result is not None else "unknown" if self.dispatched else "stopped"
        if result is None and self.dispatched and self.request.parent:
            error["delivery"] = "unknown"
        summary = {"kind": "closed", "state": "closed" if closed else "closure-unconfirmed",
                   "outcome": outcome, **error}
        if result is not None:
            summary["result"] = result
        try:
            await send(self.client, summary)
        except (OSError, asyncio.TimeoutError):
            pass
        try:
            await self.app_event(str(summary["state"]), outcome=outcome, **error)
        except (OSError, asyncio.TimeoutError):
            pass

    async def cleanup(self) -> bool:
        worker_closed = self.worker is None or await stop_process(self.worker, eof=True)
        if self.worker is not None:
            try:
                os.killpg(self.worker.pid, 0)
            except ProcessLookupError:
                pass
            else:
                # The launcher can exit while a child still holds an operation.
                worker_closed = False
        if self.credential_listener:
            self.credential_listener.close()
        master_closed = self.watcher is None or await stop_process(self.watcher, eof=True)
        if self.credential_channel:
            await close_writer(self.credential_channel)
        if self.credential_task and not self.credential_task.done():
            self.credential_task.cancel()
            await asyncio.gather(self.credential_task, return_exceptions=True)
        if self.credential_listener:
            await self.credential_listener.wait_closed()
        if self.ssh is not None:
            # Check that the exact process has gone, even after a forced stop.
            try:
                observed = await asyncio.to_thread(native_identity, self.helper, int(self.ssh["pid"]))
                master_closed = master_closed and observed != self.ssh
            except (Stop, OSError, ValueError, subprocess.SubprocessError):
                try:
                    os.kill(int(self.ssh["pid"]), 0)
                except ProcessLookupError:
                    pass
                else:
                    master_closed = False
        reaped = self.reaper is None or await stop_process(self.reaper, eof=True)
        if self.lease is None:
            return worker_closed and master_closed and reaped
        if worker_closed and master_closed and self.lease_identity is not None:
            try:
                clean_tree(self.lease, self.lease_identity)
            except (OSError, Stop):
                return False
        return worker_closed and master_closed and reaped and not self.lease.exists()


async def serve(launcher: Path, helper: Path, version: str) -> None:
    if launcher != launcher.resolve(strict=True) or helper != helper.resolve(strict=True):
        raise Stop("local", "use the pinned native launcher and askpass paths")
    check = subprocess.run([str(launcher), "--version"], stdin=subprocess.DEVNULL,
                           capture_output=True, check=False, timeout=5)
    if check.returncode or check.stdout.decode().strip() != version:
        raise Stop("local", "the pinned Codex launcher version changed")
    app_reader, app = await asyncio.open_connection(sock=socket.socket(fileno=os.dup(0)), limit=FRAME_LIMIT)
    RUNTIME.mkdir(mode=0o700, exist_ok=True)
    private_directory(RUNTIME)
    lock = os.open(RUNTIME / ".lock", os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    socket_identity = None
    active: Session | None = None
    closing = False
    tasks: set[asyncio.Task[None]] = set()

    async def client_connected(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        nonlocal active
        task = asyncio.current_task()
        assert task is not None
        tasks.add(task)
        session = None
        try:
            peer = writer.get_extra_info("socket")
            if closing or peer is None or peer_uid(peer) != os.getuid() or active is not None:
                raise Stop("handoff", "another App task is active or local peer could not be verified")
            start = await asyncio.wait_for(message(reader), 5)
            if set(start) != {"kind", "version", "request"} or start["kind"] != "start" or start["version"] != 1:
                raise Stop("handoff", "invalid App handoff negotiation")
            if closing or active is not None:
                raise Stop("handoff", "another App task is active")
            session = Session(app, writer, launcher, helper, Request.parse(start["request"]))
            active = session
            await session.run(reader)
        except (Stop, asyncio.TimeoutError, OSError, ValueError):
            try:
                await send(writer, {"kind": "closed", "state": "closed", "outcome": "stopped",
                                    "phase": "handoff", "reason": "App could not accept this task"})
            except OSError:
                pass
        finally:
            if active is session:
                active = None
            await close_writer(writer)
            tasks.discard(task)

    server = None
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if BROKER.exists() or BROKER.is_symlink():
            previous = socket_id(BROKER)
            with socket.socket(socket.AF_UNIX) as channel:
                channel.settimeout(1)
                try:
                    channel.connect(str(BROKER))
                except ConnectionRefusedError:
                    if socket_id(BROKER) == previous:
                        BROKER.unlink()
                else:
                    raise Stop("local", "an App handoff socket is already active")
        server = await asyncio.start_unix_server(client_connected, str(BROKER), limit=FRAME_LIMIT)
        BROKER.chmod(0o600)
        socket_identity = socket_id(BROKER)
        await send(app, {"kind": "status", "state": "waiting"})
        while True:
            request = await message(app_reader)
            if request == {"kind": "quit"}:
                break
            if active is not None:
                try:
                    active.app_message(request)
                except asyncio.QueueFull:
                    active.stop.set()
    except (Stop, OSError):
        pass
    finally:
        closing = True
        if server:
            server.close()
        if active:
            active.stop.set()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        if server:
            await server.wait_closed()
        if socket_identity and BROKER.exists() and socket_id(BROKER) == socket_identity:
            BROKER.unlink()
        os.close(lock)
        await close_writer(app)


def main() -> int:
    os.umask(0o077)
    if len(sys.argv) == 3 and sys.argv[1] == "--reap":
        return reap_on_owner_exit(float(sys.argv[2]))
    if len(sys.argv) > 5 and sys.argv[1] == "--watch":
        return watch(Path(sys.argv[2]), float(sys.argv[3]), sys.argv[4:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--launcher", required=True, type=Path)
    parser.add_argument("--askpass", required=True, type=Path)
    parser.add_argument("--version", required=True)
    args = parser.parse_args()
    try:
        asyncio.run(serve(args.launcher, args.askpass, args.version))
        return 0
    except (OSError, Stop, TimeoutError, asyncio.TimeoutError, ValueError, subprocess.SubprocessError):
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
