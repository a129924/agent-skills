"""Local framing and the immutable input to one App-owned SSH task."""

from __future__ import annotations

import ctypes
import json
import os
import re
import socket
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from ssh_connection import Endpoint, Stop, checked_host, checked_target, private_directory, socket_id
from ssh_download import absolute_remote, destination_name, unique_object

FRAME_LIMIT = 1024 * 1024
OPERATIONS = {"login-check", "exec", "download-file", "download-directory"}
RUNTIME = Path(f"/private/tmp/ssh-session-{os.getuid()}")
BROKER = RUNTIME / "handoff"


def encode(value: dict[str, object]) -> bytes:
    frame = json.dumps(value, ensure_ascii=True, separators=(",", ":")).encode("ascii") + b"\n"
    if len(frame) > FRAME_LIMIT:
        raise Stop("handoff", "local message exceeded its size limit")
    return frame


def decode(frame: bytes) -> dict[str, object]:
    if len(frame) > FRAME_LIMIT or not frame.endswith(b"\n"):
        raise Stop("handoff", "local message was interrupted or exceeded its size limit")
    try:
        value = json.loads(frame, object_pairs_hook=unique_object)
        if not isinstance(value, dict):
            raise ValueError
        return value
    except (ValueError, RecursionError):
        raise Stop("handoff", "invalid local message") from None


def read(stream: BinaryIO) -> dict[str, object]:
    return decode(stream.readline(FRAME_LIMIT + 1))


def peer_uid(channel: socket.socket) -> int:
    uid, gid = ctypes.c_uint(), ctypes.c_uint()
    if ctypes.CDLL(None).getpeereid(channel.fileno(), ctypes.byref(uid), ctypes.byref(gid)):
        raise Stop("handoff", "unable to verify local peer identity")
    return uid.value


def connect(path: Path = BROKER) -> socket.socket:
    private_directory(path.parent)
    identity = socket_id(path)
    channel = socket.socket(socket.AF_UNIX)
    try:
        channel.settimeout(5)
        channel.connect(str(path))
        if peer_uid(channel) != os.getuid() or socket_id(path) != identity:
            raise Stop("handoff", "App socket identity changed")
        channel.settimeout(None)
        return channel
    except BaseException:
        channel.close()
        raise


def exact_string(value: object, limit: int = 4096) -> str:
    if not isinstance(value, str) or not value or len(value.encode("utf-8")) > limit:
        raise Stop("handoff", "invalid request text")
    if any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise Stop("handoff", "request text contains a control character")
    return value


def absolute_local(value: object) -> Path:
    path = Path(exact_string(value))
    if not path.is_absolute():
        raise Stop("path", "use an absolute local path")
    return path


@dataclass(frozen=True)
class Request:
    task: str
    target: str
    endpoint: Endpoint
    operation: str
    config: Path | None = None
    pin_key: Path | None = None
    fingerprint: str | None = None
    command: str | None = None
    remote: str | None = None
    parent: Path | None = None
    name: str | None = None

    @classmethod
    def parse(cls, item: object) -> Request:
        if not isinstance(item, dict):
            raise Stop("handoff", "expected one approved request")
        task = exact_string(item.get("task"), 64)
        if not re.fullmatch(r"[a-f0-9]{32}", task):
            raise Stop("handoff", "invalid task identifier")
        user = exact_string(item.get("user"), 256)
        host = checked_host(exact_string(item.get("host"), 256))
        port = item.get("port")
        if type(port) is not int or not 1 <= port <= 65535:
            raise Stop("target", "invalid approved port")
        checked_target(f"{user}@{host}")
        selector = checked_target(exact_string(item.get("target"), 512))
        operation = exact_string(item.get("operation"), 32)
        required = {"task", "target", "user", "host", "port", "operation"}
        accepted = required | {"config", "pin_key", "fingerprint"}
        if operation not in OPERATIONS:
            raise Stop("handoff", "unknown operation")
        if operation == "exec":
            required.add("command")
            accepted.add("command")
        if operation.startswith("download-"):
            required.update(("remote", "parent", "name"))
            accepted.update(("remote", "parent", "name"))
        if not required <= item.keys() <= accepted or ("pin_key" in item) != ("fingerprint" in item):
            raise Stop("handoff", "request fields do not match the operation")
        fingerprint = exact_string(item["fingerprint"], 96) if "fingerprint" in item else None
        if fingerprint and not re.fullmatch(r"SHA256:[A-Za-z0-9+/]{43}", fingerprint):
            raise Stop("trust", "invalid independently verified fingerprint")
        return cls(
            task, selector, {"user": user, "host": host, "port": port}, operation,
            absolute_local(item["config"]) if "config" in item else None,
            absolute_local(item["pin_key"]) if "pin_key" in item else None, fingerprint,
            exact_string(item["command"], 32768) if "command" in item else None,
            absolute_remote(exact_string(item["remote"])) if "remote" in item else None,
            private_directory(absolute_local(item["parent"])) if "parent" in item else None,
            destination_name(exact_string(item["name"], 255)) if "name" in item else None,
        )

    def wire(self) -> dict[str, object]:
        value: dict[str, object] = {"task": self.task, "target": self.target,
                                    **self.endpoint, "operation": self.operation}
        for key in ("config", "pin_key", "fingerprint", "command", "remote", "parent", "name"):
            field = getattr(self, key)
            if field is not None:
                value[key] = str(field)
        return value
