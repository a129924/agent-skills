"""Resolve SSH targets, verify masters, and supervise task-owned connections."""

from __future__ import annotations

import fcntl
import glob
import ipaddress
import json
import os
import re
import select
import shlex
import signal
import stat
import subprocess
import sys
import time
from argparse import Namespace
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import TypedDict

SSH = "/usr/bin/ssh"
KEYGEN = "/usr/bin/ssh-keygen"
FALSE = "/usr/bin/false"

USERNAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
HOSTNAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
SAFE_OPTIONS = {
    "CanonicalizeHostname": "no",
    "ClearAllForwardings": "yes",
    "ForwardAgent": "no",
    "ForwardX11": "no",
    "ForkAfterAuthentication": "no",
    "KnownHostsCommand": "none",
    "PermitLocalCommand": "no",
    "ProxyUseFdpass": "no",
    "RemoteCommand": "none",
    "Tunnel": "no",
}
EFFECTIVE_SAFETY = {
    "canonicalizehostname": "false",
    "clearallforwardings": "yes",
    "forwardagent": "no",
    "forwardx11": "no",
    "forkafterauthentication": "no",
    "permitlocalcommand": "no",
    "proxyusefdpass": "no",
    "requesttty": "false",
    "tunnel": "false",
}


class Stop(Exception):
    def __init__(self, phase: str, reason: str) -> None:
        super().__init__(reason)
        self.phase = phase


class Endpoint(TypedDict):
    host: str
    port: int
    user: str


MasterIdentity = tuple[int, int, int]


class LeaseBinding(TypedDict):
    identity: Sequence[int]
    endpoint: Endpoint
    target: str
    config: str
    deadline: float


def seconds_left(deadline: float) -> float:
    seconds = deadline - time.monotonic()
    if seconds <= 0:
        raise TimeoutError
    return seconds


def options(values: Mapping[str, str]) -> list[str]:
    return [flag for key, value in values.items() for flag in ("-o", f"{key}={value}")]


def checked_host(value: str) -> str:
    if HOSTNAME.fullmatch(value):
        return value
    try:
        return str(ipaddress.IPv6Address(value.removeprefix("[").removesuffix("]")))
    except ValueError:
        raise Stop("target", "invalid SSH host or alias") from None


def checked_target(target: str) -> str:
    user, at, host = target.rpartition("@")
    if at and not USERNAME.fullmatch(user):
        raise Stop("target", "invalid SSH account")
    return (f"{user}@" if at else "") + checked_host(host)


def inspect_configs(config: Path | None) -> None:
    """Inspect trust inputs before ssh -G, which can otherwise execute Match exec."""
    home = Path.home() / ".ssh"
    roots = [(config, home, True)] if config else [
        (home / "config", home, False),
        (Path("/etc/ssh/ssh_config"), Path("/etc/ssh"), False),
    ]
    seen: set[tuple[Path, Path]] = set()
    while roots:
        path, include_base, required = roots.pop()
        try:
            path = path.resolve(strict=True)
        except FileNotFoundError:
            if required:
                raise Stop("config", "trusted configuration file is missing") from None
            continue
        key = (path, include_base)
        if key in seen:
            continue
        seen.add(key)
        info = path.stat()
        if not stat.S_ISREG(info.st_mode) or info.st_uid not in (0, os.getuid()) or info.st_mode & 0o022:
            raise Stop("config", "configuration source is not an owned, protected regular file")
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.lstrip()
            if not line or line.startswith("#"):
                continue
            match = re.match(r"([A-Za-z]+)(?:[\s=]+|$)(.*)", line)
            if not match:
                raise Stop("config", "unable to inspect SSH configuration syntax")
            keyword, value = match[1].lower(), match[2]
            if keyword == "match" and re.search(r"(?<![A-Za-z])exec(?![A-Za-z])", value, re.I):
                raise Stop("config", "Match exec requires an equivalent configuration without the hook")
            if keyword == "include":
                try:
                    if "\\" in value or "#" in value:
                        raise ValueError
                    entries = shlex.split(value)
                except ValueError:
                    raise Stop("config", "unable to inspect SSH Include") from None
                for entry in entries:
                    if any(c in entry for c in "%$\\") or (entry.startswith("~") and not entry.startswith("~/")):
                        raise Stop("config", "cannot verify an expanded SSH Include")
                    candidate = Path(entry).expanduser()
                    if not candidate.is_absolute():
                        candidate = include_base / candidate
                    for included in glob.glob(str(candidate)):
                        roots.append((Path(included), include_base, True))


def ssh_effective(argv: Sequence[str], target: str, deadline: float) -> dict[str, str]:
    result = subprocess.run(
        [*argv, "-G", "--", target], stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        timeout=min(10, seconds_left(deadline)), check=False,
    )
    if result.returncode:
        raise Stop("config", "OpenSSH could not resolve the effective configuration")
    return dict(line.split(" ", 1) for line in result.stdout.decode().splitlines() if " " in line)


def endpoint(effective: Mapping[str, str]) -> Endpoint:
    try:
        user = effective["user"]
        port = int(effective["port"])
        if not USERNAME.fullmatch(user) or not 1 <= port <= 65535:
            raise ValueError
        return {"host": checked_host(effective["hostname"]), "port": port, "user": user}
    except (KeyError, ValueError):
        raise Stop("target", "unable to verify effective SSH endpoint") from None


class Target:
    def __init__(self, args: Namespace, deadline: float) -> None:
        self.selector = checked_target(args.target)
        if args.config and not args.config.is_absolute():
            raise Stop("config", "specify the absolute path to the trusted configuration")
        self.config = args.config.resolve(strict=True) if args.config else None
        inspect_configs(self.config)
        self.base = [SSH, *([] if self.config is None else ["-F", str(self.config)]), "-nT"]
        self.effective = ssh_effective(
            [*self.base, *options({"CanonicalizeHostname": "no"})], self.selector, deadline
        )
        self.endpoint = endpoint(self.effective)
        expected = getattr(args, "expect", None)
        if expected:
            expected_user, expected_host, expected_port = expected
            if not expected_port.isdecimal():
                raise Stop("target", "expected port must be numeric")
            if self.endpoint != {"host": checked_host(expected_host),
                                 "port": int(expected_port), "user": expected_user}:
                raise Stop("target", "effective endpoint differs from the approved endpoint")

    def verified_argv(
        self, socket_path: Path, deadline: float, extra: Mapping[str, str],
        effective: Mapping[str, str],
    ) -> list[str]:
        inspect_configs(self.config)
        argv = [
            *self.base, "-S", str(socket_path),
            "-l", self.endpoint["user"], "-p", str(self.endpoint["port"]),
            *options({"HostName": self.endpoint["host"], **SAFE_OPTIONS, **extra}),
        ]
        observed = ssh_effective(argv, self.selector, deadline)
        expected = {**EFFECTIVE_SAFETY, **effective}
        if endpoint(observed) != self.endpoint or any(
            observed.get(key, "none") != value for key, value in expected.items()
        ):
            raise Stop("config", "OpenSSH does not enforce the required settings")
        return argv


def private_directory(path: Path) -> Path:
    if not path.is_absolute() or path != path.resolve():
        raise Stop("path", "use the absolute, resolved private directory")
    info = path.stat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise Stop("path", "directory must be private and owned by the current user")
    return path


def socket_id(path: Path) -> tuple[int, int]:
    if not path.is_absolute() or str(path) != os.path.realpath(path) or any(c in str(path) for c in "%$\n\r"):
        raise Stop("master", "use the exact resolved controller socket path")
    info = path.lstat()
    if not stat.S_ISSOCK(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise Stop("master", "controller must be an owned, private Unix socket")
    return info.st_dev, info.st_ino


class Master:
    def __init__(self, target: Target, path: Path, deadline: float) -> None:
        self.path = path
        self.target = target
        self.deadline = deadline
        self.bound_identity: MasterIdentity | None = None
        self.argv = target.verified_argv(
            path, deadline,
            {"ControlMaster": "no", "ControlPersist": "no", "BatchMode": "yes",
             "ProxyCommand": FALSE, "SessionType": "default"},
            {"controlmaster": "false", "controlpersist": "no", "batchmode": "yes",
             "proxycommand": FALSE, "sessiontype": "default"},
        )

    def identity(self) -> MasterIdentity:
        try:
            before = socket_id(self.path)
            check = subprocess.run(
                [*self.argv, "-O", "check", "--", self.target.selector],
                stdin=subprocess.DEVNULL, capture_output=True,
                timeout=min(5, seconds_left(self.deadline)), check=False,
            )
            match = re.search(rb"Master running \(pid=([1-9][0-9]*)\)", check.stderr + check.stdout)
            if check.returncode != 0 or not match or before != socket_id(self.path):
                raise Stop("master", "controller is unavailable or changed")
        except FileNotFoundError:
            raise Stop("master", "controller socket is unavailable") from None
        return (*before, int(match[1]))

    def require_same(self, identity: MasterIdentity) -> None:
        if self.identity() != identity:
            raise Stop("master", "controller changed during this operation")

    def command(self, command: str) -> list[str]:
        if self.bound_identity is not None:
            self.require_same(self.bound_identity)
        return [*self.argv, "--", self.target.selector, command]

    def close(self, identity: MasterIdentity) -> bool:
        try:
            self.require_same(identity)
        except (Stop, TimeoutError, subprocess.TimeoutExpired):
            return False
        result = subprocess.run(
            [*self.argv, "-O", "exit", "--", self.target.selector],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            timeout=min(5, seconds_left(self.deadline)), check=False,
        )
        return result.returncode == 0


def write_private(path: Path, data: str) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="ascii") as stream:
        stream.write(data)


def known_host_pin(
    target: Target, args: Namespace, directory: Path, deadline: float,
) -> dict[str, str]:
    if not args.pin_key:
        return {}
    lines = args.pin_key.read_text(encoding="ascii").strip().splitlines()
    fields = lines[0].split(maxsplit=2) if len(lines) == 1 else []
    if (len(fields) < 2 or not re.fullmatch(r"(ssh|ecdsa|sk)-[A-Za-z0-9@._+-]+", fields[0])
            or not re.fullmatch(r"[A-Za-z0-9+/]+={0,2}", fields[1])):
        raise Stop("trust", "candidate must be a single OpenSSH public host key")
    candidate = f"{fields[0]} {fields[1]}\n"
    check = subprocess.run(
        [KEYGEN, "-E", "sha256", "-lf", "-"], input=candidate.encode("ascii"),
        capture_output=True, timeout=min(5, seconds_left(deadline)), check=False,
    )
    fingerprint = check.stdout.split()
    if check.returncode or len(fingerprint) < 2 or fingerprint[1].decode() != args.fingerprint:
        raise Stop("trust", "candidate does not match the independently verified fingerprint")
    host, port = target.endpoint["host"], target.endpoint["port"]
    token = target.effective.get("hostkeyalias") or (host if port == 22 else f"[{host}]:{port}")
    if not re.fullmatch(r"[A-Za-z0-9_.:\[\]%-]+", token) or "%" in token:
        raise Stop("trust", "unable to pin the effective host-key name")
    user_files = shlex.split(target.effective.get("userknownhostsfile", ""))
    global_files = shlex.split(target.effective.get("globalknownhostsfile", ""))
    for name in user_files + global_files:
        if name == "none":
            continue
        if not Path(name).is_absolute() or any(ch in name for ch in '"\\%$'):
            raise Stop("trust", "cannot verify the configured host-key files")
        try:
            Path(name).stat()
        except FileNotFoundError:
            continue
        probe = subprocess.run(
            [KEYGEN, "-F", token, "-f", name], stdin=subprocess.DEVNULL, capture_output=True,
            timeout=min(5, seconds_left(deadline)), check=False,
        )
        if probe.returncode == 0:
            raise Stop("trust", "host already has a trust record; use its existing strict verification")
        if probe.returncode != 1 or probe.stderr:
            raise Stop("trust", "cannot verify the configured host-key files")
    pin = directory / "known_hosts"
    write_private(pin, f"{token} {candidate}")
    return {"UserKnownHostsFile": " ".join(f'"{p}"' for p in [pin, *[n for n in user_files if n != "none"]])}


def terminate_group(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is None:
        try:
            os.killpg(process.pid, signal.SIGTERM)
            process.wait(timeout=2)
        except ProcessLookupError:
            pass
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
    process.wait()
    # The child may have exited before its askpass descendants.
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass


def clean_lease(directory: Path) -> None:
    for name in ("control", "lease.new", "lease.json", "known_hosts", "prompt"):
        (directory / name).unlink(missing_ok=True)
    try:
        directory.rmdir()
    except FileNotFoundError:
        pass


def watch_master(directory: Path, deadline: float, argv: Sequence[str]) -> int:
    """Internal watchdog. Parent pipe EOF cancels the connection on supervisor crash."""
    if os.getpid() != os.getsid(0):
        raise Stop("login", "watchdog requires a dedicated local process group")
    process = None
    try:
        process = subprocess.Popen(
            argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        print(process.pid, flush=True)
        while (returncode := process.poll()) is None:
            remaining = max(0, deadline - time.monotonic())
            if remaining == 0:
                return 124
            if select.select([sys.stdin], [], [], min(0.1, remaining))[0]:
                return 0
        return returncode
    finally:
        if process is not None:
            # The group includes SSH and the prompt, but excludes the supervisor.
            signal.signal(signal.SIGTERM, signal.SIG_IGN)
            os.killpg(os.getpgrp(), signal.SIGTERM)
            try:
                process.wait(timeout=2)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        clean_lease(directory)


def password_master_argv(
    target: Target, path: Path, login_deadline: float, trust: Mapping[str, str],
) -> list[str]:
    """Share strict password-only OpenSSH options across the two login routes."""
    return target.verified_argv(
        path, login_deadline,
        {"ControlMaster": "yes", "ControlPersist": "no", "BatchMode": "no",
         "ProxyCommand": "none", "SessionType": "none", "StrictHostKeyChecking": "yes",
         "VerifyHostKeyDNS": "no", "UpdateHostKeys": "no", "CheckHostIP": "no",
         "PreferredAuthentications": "password", "PasswordAuthentication": "yes",
         "PubkeyAuthentication": "no", "KbdInteractiveAuthentication": "no",
         "GSSAPIAuthentication": "no", "HostbasedAuthentication": "no",
         "PKCS11Provider": "none", "SecurityKeyProvider": "internal",
         "IdentityAgent": "none", "AddKeysToAgent": "no", "UseKeychain": "no",
         "NumberOfPasswordPrompts": "1", **trust},
        {"controlmaster": "true", "controlpersist": "no", "batchmode": "no",
         "sessiontype": "none", "proxycommand": "none", "stricthostkeychecking": "true",
         "preferredauthentications": "password", "pubkeyauthentication": "false",
         "passwordauthentication": "yes", "kbdinteractiveauthentication": "no",
         "gssapiauthentication": "no", "hostbasedauthentication": "no",
         "verifyhostkeydns": "false", "updatehostkeys": "false",
         "identityagent": "none", "pkcs11provider": "none", "numberofpasswordprompts": "1"},
    )


def bootstrap(
    args: Namespace, entrypoint: Path, emit: Callable[[Mapping[str, object]], None],
) -> None:
    start = time.monotonic()
    task_deadline, login_deadline = start + args.task_seconds, start + args.seconds
    directory = private_directory(args.lease)
    if list(directory.iterdir()) or any(ch in str(directory) for ch in '%$"\\\r\n'):
        raise Stop("login", "use a fresh empty private lease directory")
    path, state, status = (directory / name for name in ("control", "lease.json", "prompt"))
    if len(os.fsencode(path)) > 90:
        raise Stop("login", "lease directory path is too long for an OpenSSH socket")
    process = None
    try:
        target = Target(args, login_deadline)
        askpass = Path(__file__).with_name("ssh_askpass.py").resolve()
        if sys.platform != "darwin" or not os.access(askpass, os.X_OK):
            raise Stop("gui-unavailable", "macOS askpass is unavailable; use a user-owned Terminal master")
        if (any(target.effective.get(k, "none") != "none" for k in
                ("proxyjump", "proxycommand", "knownhostscommand"))):
            raise Stop("gui-unavailable", "use a user-owned Terminal master for this SSH configuration")
        pin = known_host_pin(target, args, directory, login_deadline)
        write_private(status, "")
        argv = password_master_argv(target, path, login_deadline, pin)
        env = {**os.environ, "SSH_ASKPASS": str(askpass), "SSH_ASKPASS_REQUIRE": "force",
               "SSH_OPS_PROMPT_STATUS": str(status),
               "SSH_OPS_PROMPT_TARGET": "{user}@{host}:{port}".format(**target.endpoint),
               "SSH_OPS_PROMPT_SECONDS": str(max(1, int(seconds_left(login_deadline))))}
        process = subprocess.Popen(
            [sys.executable, str(entrypoint), "_watch", str(directory), str(task_deadline),
             *argv, "--", target.selector],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            env=env, start_new_session=True,
        )
        assert process.stdout is not None
        if not select.select([process.stdout], [], [], seconds_left(login_deadline))[0]:
            raise TimeoutError
        try:
            ssh_pid = int(process.stdout.readline(32))
        except ValueError:
            raise Stop("login", "SSH lease process failed to start") from None
        while not path.is_socket():
            if process.poll() is not None:
                raise Stop("login", "SSH stopped before authentication completed; check host trust and credentials")
            try:
                prompt = status.read_text(encoding="ascii").strip()
            except FileNotFoundError:
                raise Stop("login", "SSH stopped before authentication completed; check host trust and credentials") from None
            if prompt == "unavailable":
                raise Stop("gui-unavailable", "masked window cannot open; use a user-owned Terminal master")
            if prompt in ("canceled", "timeout", "invalid"):
                raise Stop("login", f"password prompt {prompt}")
            time.sleep(min(0.05, seconds_left(login_deadline)))
        master = Master(target, path, login_deadline)
        identity = master.identity()
        if identity[2] != ssh_pid:
            raise Stop("master", "controller does not belong to this supervisor")
        binding: LeaseBinding = {
            "identity": identity,
            "endpoint": target.endpoint,
            "target": target.selector,
            "config": str(target.config or ""),
            "deadline": task_deadline,
        }
        # Publish a complete lease before announcing readiness.
        write_private(directory / "lease.new", json.dumps(binding))
        (directory / "lease.new").rename(state)
        emit({"status": "ready", "socket": str(path), **target.endpoint})
        if process.wait(timeout=max(0, task_deadline - time.monotonic()) + 3) == 124:
            emit({"status": "expired", "phase": "master"})
    except (TimeoutError, subprocess.TimeoutExpired):
        raise Stop("login", "login deadline elapsed") from None
    finally:
        if process is not None:
            assert process.stdin is not None and process.stdout is not None
            process.stdin.close()
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                pass
            finally:
                terminate_group(process)
                process.stdout.close()
        clean_lease(directory)


@contextmanager
def task_binding(directory: Path | None) -> Iterator[LeaseBinding | None]:
    if directory is None:
        yield None
        return
    directory = private_directory(directory)
    fd = os.open(directory / "lease.json", os.O_RDONLY | os.O_NOFOLLOW)
    with os.fdopen(fd, encoding="ascii") as stream:
        try:
            fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise Stop("master", "another operation is using this task lease") from None
        binding: LeaseBinding = json.load(stream)
        yield binding


@contextmanager
def operation_master(
    args: Namespace, emit: Callable[[Mapping[str, object]], None],
) -> Iterator[tuple[Master, MasterIdentity]]:
    """Lock a task lease and clean up its master when the caller finishes."""
    with task_binding(args.lease) as binding:
        deadline = time.monotonic() + args.seconds
        target = Target(args, deadline)
        if binding:
            if (binding["endpoint"] != target.endpoint or binding["target"] != target.selector
                    or binding["config"] != str(target.config or "")):
                raise Stop("master", "lease does not belong to the approved target")
            deadline = min(deadline, binding["deadline"])
            path = args.lease / "control"
        else:
            path = args.socket
        master = Master(target, path, deadline)
        identity = master.identity()
        if binding and tuple(binding["identity"]) != identity:
            raise Stop("master", "lease controller identity changed")
        master.bound_identity = identity
        try:
            yield master, identity
        finally:
            if binding:
                # A separate short cleanup window also applies when the operation timed out.
                master.deadline = time.monotonic() + 5
                try:
                    closed = master.close(identity)
                except (Stop, OSError, TimeoutError, subprocess.TimeoutExpired):
                    closed = False
                if not closed and path.exists():
                    emit({"status": "pending", "phase": "cleanup", "reason": "await supervisor termination"})
