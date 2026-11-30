"""Stream, verify, and exclusively install authorized SSH downloads."""

from __future__ import annotations

import ctypes
import hashlib
import json
import os
import re
import shlex
import secrets
import stat
import subprocess
import sys
import threading
import time
from collections.abc import Iterator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import IO, Literal, Protocol, TypedDict, Union

from ssh_connection import MasterIdentity, Stop, seconds_left

HEADER_LIMIT = 65536
CHUNK = 65536
DIGEST = re.compile(r"[0-9a-f]{64}")


class DownloadMaster(Protocol):
    @property
    def deadline(self) -> float: ...

    def command(self, command: str) -> list[str]: ...

    def require_same(self, identity: MasterIdentity) -> None: ...


class FileResult(TypedDict):
    status: Literal["ok"]
    path: str
    bytes: int
    sha256: str
    mode: str


class DirectoryResult(TypedDict):
    status: Literal["ok"]
    path: str
    files: int
    bytes: int
    verified: str


RelativePath = tuple[str, ...]
TreeEntry = Union[tuple[()], tuple[int, str]]
Manifest = dict[RelativePath, TreeEntry]


@dataclass(frozen=True)
class DirectoryFrame:
    path: RelativePath
    size: int | None = None
    sha256: str | None = None


@contextmanager
def remote_stream(master: DownloadMaster, command: str) -> Iterator[IO[bytes]]:
    process = subprocess.Popen(master.command(command), stdin=subprocess.DEVNULL,
                               stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=False)
    assert process.stdout is not None
    expired = threading.Event()

    def stop() -> None:
        expired.set()
        process.kill()

    timer = threading.Timer(max(0, master.deadline - time.monotonic()), stop)
    timer.start()
    try:
        yield process.stdout
        if process.wait(timeout=seconds_left(master.deadline)):
            raise Stop("transfer", "remote probe or transfer failed")
    except (TimeoutError, subprocess.TimeoutExpired):
        raise Stop("transfer", "transfer deadline elapsed") from None
    except Stop:
        if expired.is_set():
            raise Stop("transfer", "transfer deadline elapsed") from None
        raise
    finally:
        timer.cancel()
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdout.close()
        timer.join()


def absolute_remote(path: str) -> str:
    if not path or not path.startswith("/") or any(ord(c) < 32 or ord(c) == 127 for c in path):
        raise Stop("source", "expected an absolute remote path without control characters")
    if path != "/" and any(part in ("", ".", "..") for part in path.split("/")[1:]):
        raise Stop("source", "use the canonical remote path")
    return path


def destination_name(name: str) -> str:
    if not name or name in (".", "..") or "/" in name or "\x00" in name:
        raise Stop("destination", "expected a single new local basename")
    return name


def copy_bytes(source: IO[bytes], sink: IO[bytes], count: int | None = None) -> tuple[int, str]:
    digest, size = hashlib.sha256(), 0
    while count is None or size < count:
        block = source.read(CHUNK if count is None else min(CHUNK, count - size))
        if not block:
            if count is not None:
                raise Stop("integrity", "short framed file")
            break
        sink.write(block)
        digest.update(block)
        size += len(block)
    return size, digest.hexdigest()


def destination_identity(parent: Path) -> tuple[int, int]:
    info = os.stat(parent, follow_symlinks=False)
    if (not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid()
            or info.st_mode & 0o077 or parent.resolve() != parent):
        raise Stop("destination", "destination must be a resolved private directory")
    return info.st_dev, info.st_ino


@contextmanager
def open_destination(parent: Path, expected: Sequence[int] | None) -> Iterator[tuple[int, tuple[int, int]]]:
    identity = destination_identity(parent)
    if expected is not None and tuple(expected) != identity:
        raise Stop("destination", "approved destination changed")
    fd = os.open(parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        info = os.fstat(fd)
        if ((info.st_dev, info.st_ino) != identity or info.st_uid != os.getuid()
                or info.st_mode & 0o077):
            raise Stop("destination", "approved destination changed")
        yield fd, identity
    finally:
        os.close(fd)


def require_destination(parent: Path, identity: tuple[int, int]) -> None:
    if destination_identity(parent) != identity:
        raise Stop("destination", "approved destination changed")


def download_file(
    master: DownloadMaster, identity: MasterIdentity, remote: str, parent: Path, name: str,
    expected_parent: Sequence[int] | None = None,
) -> FileResult:
    folder, base = remote.rsplit("/", 1)
    if not base:
        raise Stop("source", "expected a regular file path")
    folder = folder or "/"
    quoted_dir, file_arg = shlex.quote(folder), shlex.quote("./" + base)
    preflight = (f'cd -P {quoted_dir} && [ "$(pwd -P)" = {quoted_dir} ] && '
                 f'[ ! -L {file_arg} ] && [ -f {file_arg} ] && [ -r {file_arg} ]')
    with open_destination(parent, expected_parent) as (parent_fd, observed):
        temporary = ".ssh-file-" + secrets.token_hex(12)
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                     0o600, dir_fd=parent_fd)
        try:
            with os.fdopen(fd, "wb") as sink:
                with remote_stream(master, f"{preflight} && cat < {file_arg}") as source:
                    size, actual = copy_bytes(source, sink)
            with remote_stream(master, f"{preflight} && sha256sum < {file_arg}") as source:
                result = source.read(72)
                if not re.fullmatch(rb"[0-9a-f]{64}  -\n", result) or source.read(1):
                    raise Stop("integrity", "expected exactly one valid remote SHA-256 digest")
            if actual != result[:64].decode():
                raise Stop("integrity", "single-file SHA-256 mismatch")
            master.require_same(identity)
            require_destination(parent, observed)
            try:
                os.link(temporary, name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd,
                        follow_symlinks=False)
            except OSError:
                raise Stop("install", "exclusive file install failed") from None
        finally:
            os.unlink(temporary, dir_fd=parent_fd)
    return {"status": "ok", "path": str(parent / name), "bytes": size, "sha256": actual, "mode": "0600"}


def unique_object(pairs: list[tuple[str, object]]) -> dict[str, object]:
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("duplicate field")
    return result


def frame(line: bytes, manifest: bool) -> DirectoryFrame:
    if len(line) > HEADER_LIMIT or not line.endswith(b"\n"):
        raise Stop("integrity", "directory frame exceeded header limit or is truncated")
    try:
        value: object = json.loads(line.decode("utf-8"), object_pairs_hook=unique_object)
        if not isinstance(value, dict):
            raise ValueError
        path = value["path"]
        if not isinstance(path, list) or not all(isinstance(item, str) for item in path):
            raise ValueError
        for item in path:
            destination_name(item)
            item.encode("utf-8")
        parts = tuple(path)
        fields = {"type", "path"}
        kind = value["type"]
        if kind == "dir" and set(value) == fields:
            return DirectoryFrame(parts)
        if kind != "file" or not parts:
            raise ValueError
        size = value["size"]
        if type(size) is not int or size < 0:
            raise ValueError
        fields.add("size")
        digest = None
        if manifest:
            fields.add("sha256")
            digest = value["sha256"]
            if not isinstance(digest, str) or not DIGEST.fullmatch(digest):
                raise ValueError
        if set(value) != fields:
            raise ValueError
        return DirectoryFrame(parts, size, digest)
    except (KeyError, ValueError, TypeError, Stop):
        raise Stop("integrity", "invalid directory frame") from None


@contextmanager
def local_dir(root: int, parts: Sequence[str]) -> Iterator[int]:
    fd = os.dup(root)
    try:
        for name in parts:
            child = os.open(name, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def directory_entries(
    stream: IO[bytes], *, expected: Manifest | None = None, local: int | None = None,
) -> Manifest:
    found: Manifest = {}
    while line := stream.readline(HEADER_LIMIT + 1):
        record = frame(line, expected is None)
        path, size = record.path, record.size
        if path in found or (path and found.get(path[:-1]) != ()):
            raise Stop("integrity", "duplicate path or missing directory parent")
        entry: TreeEntry = ()
        if expected is None:
            if size is not None:
                assert record.sha256 is not None
                entry = size, record.sha256
        else:
            if path not in expected or (size is not None and expected[path][:1] != (size,)):
                raise Stop("integrity", "framed entry differs from the preflight manifest")
            if path:
                assert local is not None
                with local_dir(local, path[:-1]) as parent:
                    if size is None:
                        os.mkdir(path[-1], 0o700, dir_fd=parent)
                    else:
                        fd = os.open(path[-1], os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW,
                                     0o600, dir_fd=parent)
                        with os.fdopen(fd, "wb") as sink:
                            entry = copy_bytes(stream, sink, size)
            if entry != expected[path]:
                raise Stop("integrity", "directory entry size or SHA-256 mismatch")
        found[path] = entry
    if found.get(()) != () or (expected is not None and found != expected):
        raise Stop("integrity", "directory stream is incomplete")
    return found


def exclusive_rename(parent: int, temporary: str, name: str) -> None:
    if sys.platform != "darwin":
        raise Stop("install", "macOS exclusive rename is unavailable")
    try:
        rename = ctypes.CDLL(None, use_errno=True).renameatx_np
    except AttributeError:
        raise Stop("install", "macOS exclusive rename is unavailable") from None
    rename.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_int, ctypes.c_char_p, ctypes.c_uint]
    rename.restype = ctypes.c_int
    rename_exclusive = 0x00000004
    if rename(parent, os.fsencode(temporary), parent, os.fsencode(name), rename_exclusive):
        raise Stop("install", "exclusive directory install failed")


def remove_staging_tree(parent: int, name: str) -> None:
    with local_dir(parent, (name,)) as folder:
        for child in os.listdir(folder):
            info = os.stat(child, dir_fd=folder, follow_symlinks=False)
            if stat.S_ISDIR(info.st_mode):
                remove_staging_tree(folder, child)
            else:
                os.unlink(child, dir_fd=folder)
    os.rmdir(name, dir_fd=parent)


def download_directory(
    master: DownloadMaster, identity: MasterIdentity, remote: str, parent: Path, name: str,
    expected_parent: Sequence[int] | None = None,
) -> DirectoryResult:
    walker = Path(__file__).with_name("ssh_directory.py").read_text(encoding="utf-8")
    prefix = "python3 -I -c " + shlex.quote(walker)

    def remote_mode(mode: Literal["probe", "manifest", "data"]) -> AbstractContextManager[IO[bytes]]:
        return remote_stream(master, f"{prefix} {mode} {shlex.quote(remote)}")

    with open_destination(parent, expected_parent) as (parent_fd, approved):
        with remote_mode("probe") as stream:
            if stream.read(22) != b"ssh-ops-directory-v1\n" or stream.read(1):
                raise Stop("source", "remote Python capability probe failed")
        with remote_mode("manifest") as stream:
            before = directory_entries(stream)
        master.require_same(identity)
        stage = ".ssh-tree-" + secrets.token_hex(12)
        os.mkdir(stage, 0o700, dir_fd=parent_fd)
        try:
            with local_dir(parent_fd, [stage]) as local:
                with remote_mode("data") as stream:
                    try:
                        observed = directory_entries(stream, expected=before, local=local)
                    except FileExistsError:
                        raise Stop("destination", "local filesystem name collision") from None
            with remote_mode("manifest") as stream:
                after = directory_entries(stream)
            if before != after:
                raise Stop("integrity", "remote directory changed during transfer")
            master.require_same(identity)
            require_destination(parent, approved)
            exclusive_rename(parent_fd, stage, name)
        finally:
            try:
                remove_staging_tree(parent_fd, stage)
            except FileNotFoundError:
                pass
    files = [entry[0] for entry in observed.values() if len(entry) == 2]
    return {"status": "ok", "path": str(parent / name), "files": len(files),
            "bytes": sum(files), "verified": "sha256"}
