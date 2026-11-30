"""Run inside the exact-socket Codex invocation and keep one original handoff."""

from __future__ import annotations

import argparse
import json
import os
import re
import select
import sys
import time

from ssh_connection import Stop, seconds_left
from ssh_session_protocol import FRAME_LIMIT, Request, connect, decode, encode

CODE_LINE_LENGTH = 17  # 16 hexadecimal characters and a newline


def run(request: Request) -> int:
    deadline = time.monotonic() + 900
    pending = bytearray()
    code_line = bytearray()
    awaiting_code = False
    with connect() as channel:
        channel.sendall(encode({"kind": "start", "version": 1, "request": request.wire()}))
        while True:
            inputs = [channel.fileno(), sys.stdin.fileno()] if awaiting_code else [channel.fileno()]
            readable, _, _ = select.select(inputs, [], [], seconds_left(deadline))
            if not readable:
                raise TimeoutError
            if channel.fileno() in readable:
                block = channel.recv(65536)
                if not block:
                    raise Stop("handoff", "App closed the original task connection")
                pending.extend(block)
                while (end := pending.find(b"\n")) >= 0:
                    frame = decode(bytes(pending[:end + 1]))
                    del pending[:end + 1]
                    print(json.dumps(frame, ensure_ascii=True), flush=True)
                    kind = frame.get("kind")
                    if kind == "enter-code":
                        awaiting_code = True
                    elif kind == "closed":
                        return 0 if frame.get("outcome") == "ok" and frame.get("state") == "closed" else 1
                if len(pending) > FRAME_LIMIT:
                    raise Stop("handoff", "App message exceeded its size limit")
            if awaiting_code and sys.stdin.fileno() in readable:
                chunk = os.read(sys.stdin.fileno(), CODE_LINE_LENGTH + 1 - len(code_line))
                code_line.extend(chunk)
                if chunk and b"\n" not in code_line and len(code_line) < CODE_LINE_LENGTH:
                    continue
                if not chunk or len(code_line) != CODE_LINE_LENGTH or not re.fullmatch(rb"[A-F0-9]+\n", code_line):
                    raise Stop("handoff", "expected the code on its own line from the original conversation")
                channel.sendall(encode({"kind": "redeem", "task": request.task, "code": code_line[:-1].decode()}))
                code_line.clear()
                awaiting_code = False


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--request", required=True, help="JSON containing the exact approved non-secret intent")
    args = parser.parse_args()
    try:
        if len(args.request.encode("utf-8")) >= FRAME_LIMIT:
            raise ValueError
        return run(Request.parse(decode(args.request.encode("utf-8") + b"\n")))
    except (OSError, ValueError, Stop, KeyboardInterrupt) as exc:
        phase = exc.phase if isinstance(exc, Stop) else "handoff"
        print(json.dumps({"kind": "stopped", "phase": phase,
                          "reason": str(exc) if isinstance(exc, Stop) else "local handoff stopped"}), flush=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
