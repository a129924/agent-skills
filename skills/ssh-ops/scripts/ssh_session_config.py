"""Freeze the approved OpenSSH inputs before the App can ask for a password."""

from __future__ import annotations

import glob
import hashlib
import os
import re
import shlex
import stat
import subprocess
from argparse import Namespace
from pathlib import Path

from ssh_connection import SSH, Stop, Target, options, seconds_left
from ssh_session_protocol import Request

LIMIT = 4 * 1024 * 1024


def roots(config: Path | None) -> list[tuple[Path, Path, bool]]:
    home = Path.home() / ".ssh"
    if config:
        return [(config, home, True)]
    return [(home / "config", home, False),
            (Path("/etc/ssh/ssh_config"), Path("/etc/ssh"), False)]


def read_protected(path: Path) -> tuple[Path, tuple[int, int, int, int, int], bytes]:
    physical = path.resolve(strict=True)
    fd = os.open(physical, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as handle:
        before = os.fstat(handle.fileno())
        if not stat.S_ISREG(before.st_mode) or before.st_uid not in (0, os.getuid()) or before.st_mode & 0o022:
            raise Stop("config", "SSH source must be a protected regular file")
        data = handle.read(LIMIT + 1)
        after = os.fstat(handle.fileno())
    def stamp(info: os.stat_result) -> tuple[int, int, int, int, int]:
        return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns
    if len(data) > LIMIT or stamp(before) != stamp(after):
        raise Stop("config", "SSH source changed during preflight or exceeded its size limit")
    return physical, stamp(after), data


def safe_path(path: Path) -> str:
    name = str(path)
    if not path.is_absolute() or any(char in name for char in ('"', "\\", "%", "$", "\n", "\r")):
        raise Stop("config", "unable to freeze the configured SSH path")
    return '"' + name + '"'


class Snapshot:
    def __init__(self, folder: Path, request: Request, deadline: float) -> None:
        self.folder = folder
        self.sources: dict[Path, tuple[Path, tuple[int, ...], str] | None] = {}
        self.patterns: dict[str, list[str]] = {}
        self.mapped: dict[Path, Path] = {}
        self.request = request

        chunks = []
        for path, base, required in roots(request.config):
            frozen = self.config_file(path, base, required, ())
            if frozen:
                chunks.append("Host *\nInclude " + safe_path(frozen) + "\n")
        body = "".join(chunks)
        initial = self.write("inputs", body.encode())
        args = Namespace(target=request.target, config=initial,
                         expect=[request.endpoint["user"], request.endpoint["host"],
                                 str(request.endpoint["port"])])
        candidate = Target(args, deadline)
        if any(candidate.effective.get(key, "none") != "none"
               for key in ("proxyjump", "proxycommand", "knownhostscommand")):
            raise Stop("config", "the App requires a direct password-authenticated SSH configuration")

        trust: dict[str, str] = {}
        for key in ("UserKnownHostsFile", "GlobalKnownHostsFile", "RevokedHostKeys"):
            observed = candidate.effective.get(key.lower(), "none")
            items = shlex.split(observed)
            if key == "RevokedHostKeys" and len(items) > 1:
                raise Stop("trust", "invalid configured revocation path")
            frozen_names = []
            for raw in items:
                if raw == "none":
                    continue
                source = Path(raw).expanduser()
                safe_path(source)
                data = self.capture(source, required=key == "RevokedHostKeys")
                frozen = self.write(f"trust-{len(self.mapped)}", data if data is not None else b"")
                self.mapped[frozen] = source
                frozen_names.append(safe_path(frozen))
            if frozen_names:
                trust[key] = " ".join(frozen_names)
        if request.pin_key:
            pin = self.capture(request.pin_key, required=True)
            assert pin is not None
            self.pin_key = self.write("candidate", pin)
        else:
            self.pin_key = None

        header = "Host *\nUpdateHostKeys no\n" + "".join(f"{key} {value}\n" for key, value in trust.items())
        args.config = self.write("config", (header + body).encode())
        self.check()
        # Compare the captured configuration before and after the trust-path
        # substitutions. Never execute ssh -G against the mutable sources.
        original = self.effective(initial, deadline)
        frozen = self.effective(args.config, deadline)
        self.check()
        if original != frozen:
            raise Stop("config", "private snapshot changes effective OpenSSH settings")
        self.target = Target(args, deadline)

    def capture(self, path: Path, required: bool) -> bytes | None:
        try:
            physical, identity, data = read_protected(path)
        except FileNotFoundError:
            if required:
                raise Stop("config", "a required SSH input is missing") from None
            previous = self.sources.setdefault(path, None)
            if previous is not None:
                raise Stop("config", "an SSH input disappeared")
            return None
        stamp = (physical, identity, hashlib.sha256(data).hexdigest())
        if self.sources.setdefault(path, stamp) != stamp:
            raise Stop("config", "an SSH input changed during snapshot")
        if len(self.sources) > 128:
            raise Stop("config", "too many SSH configuration or trust files")
        return data

    def write(self, name: str, data: bytes) -> Path:
        path = self.folder / name
        with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o400), "wb") as handle:
            handle.write(data)
        return path

    def config_file(self, path: Path, base: Path, required: bool, ancestors: tuple[Path, ...]) -> Path | None:
        if len(ancestors) >= 16 or path.resolve() in ancestors:
            raise Stop("config", "recursive or excessively deep SSH Include")
        data = self.capture(path, required)
        if data is None:
            return None
        lines = []
        for line in data.decode("utf-8").splitlines():
            stripped = line.lstrip()
            if not stripped or stripped.startswith("#"):
                lines.append(line)
                continue
            match = re.fullmatch(r"([A-Za-z]+)(?:[\s=]+|$)(.*)", stripped)
            if not match:
                raise Stop("config", "unsupported SSH configuration syntax")
            key, value = match[1].lower(), match[2]
            if key == "match" and re.search(r"\bexec\b", value, re.I):
                raise Stop("config", "Match exec is unavailable for App sessions")
            if key != "include":
                lines.append(line)
                continue
            if "\\" in value or "#" in value:
                raise Stop("config", "unsupported SSH Include syntax")
            for token in shlex.split(value):
                if any(char in token for char in "%$\\") or (token.startswith("~") and not token.startswith("~/")):
                    raise Stop("config", "unsupported SSH Include expansion")
                candidate = Path(token).expanduser()
                pattern = str(candidate if candidate.is_absolute() else base / candidate)
                names = sorted(glob.glob(pattern), key=os.fsencode)
                if self.patterns.setdefault(pattern, names) != names:
                    raise Stop("config", "SSH Include expansion changed")
                for name in names:
                    child = self.config_file(Path(name), base, True, (*ancestors, path.resolve()))
                    assert child is not None
                    lines.append("Include " + safe_path(child))
        # Different source trees may include the same file in different contexts.
        destination = self.write(f"config-{sum(1 for entry in self.folder.iterdir() if entry.name.startswith('config-'))}",
                                 ("\n".join(lines) + "\n").encode())
        return destination

    def effective(self, config: Path | None, deadline: float) -> list[str]:
        argv = [SSH, "-nT", *([] if config is None else ["-F", str(config)]),
                *options({"CanonicalizeHostname": "no", "UpdateHostKeys": "no"}),
                "-G", "--", self.request.target]
        result = subprocess.run(argv, stdin=subprocess.DEVNULL, capture_output=True, check=False,
                                timeout=min(8, seconds_left(deadline)))
        if result.returncode:
            raise Stop("config", "could not check effective SSH snapshot")
        lines = result.stdout.decode().splitlines()
        normalized = []
        for line in lines:
            key, sep, value = line.partition(" ")
            if key in {"userknownhostsfile", "globalknownhostsfile", "revokedhostkeys"}:
                value = " ".join(str(self.mapped.get(Path(item), Path(item).expanduser()))
                                 for item in shlex.split(value))
            normalized.append(key + sep + value)
        # A named configuration may emit rows in a different order. Keep the
        # order and multiplicity of repeated values for each option.
        return sorted(normalized, key=lambda line: line.split(" ", 1)[0])

    def check(self) -> None:
        for pattern, expected in self.patterns.items():
            if sorted(glob.glob(pattern), key=os.fsencode) != expected:
                raise Stop("config", "SSH Include expansion changed")
        for path, expected_stamp in self.sources.items():
            self.capture(path, required=expected_stamp is not None)
